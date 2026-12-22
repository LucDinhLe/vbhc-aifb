"""Bài thử tích hợp cho aifb/worker.py không cần mô hình thật.

Chạy bằng Python 3.14 của bộ cài với cờ -I -S -X utf8:
  python -I -S -X utf8 aifb/thu/thu_worker.py

Các ca kiểm:
1. Khởi chạy worker với môi trường tối giản của Electron -> nhận san_sang.
2. khoi_dong với GPU lỗi Vulkan -> tự lùi -ngl 0 (CPU), kiểm đủ bộ cờ llama-server.
3. soan hoàn chỉnh (stream chu + ket_qua_soan + kiem + mocDuLieu + canhBao) và tu_choi loại ngoài phạm vi.
4. trich hoàn chỉnh (stream: true, trả đủ 5 khoá truong).
5. kiem_lai chỉ đọc (chạy được cả khi đã tat_may).
6. xuat_docx tạo tệp DOCX hợp lệ (đường dẫn có dấu tiếng Việt và dấu cách), không ghi đè tệp có sẵn.
7. dung trả da_dung dưới 2 giây ở cả ba pha: đang chờ chữ đầu, đang phát chữ, đang trích.
8. Audit hook chặn kết nối mạng ra ngoài và sai cổng localhost.
9. Không lọt chữ văn bản ra stderr của worker.
10. Đóng stdin (EOF) -> worker thoát và llama-server giả chết theo Job Object (Windows);
    cũng kiểm giết đột ngột worker -> llama-server giả vẫn chết theo Job Object.
"""
from __future__ import annotations

import ctypes
import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent.parent
WORKER_PY = GOC / "aifb" / "worker.py"
LLAMA_GIA_PY = GOC / "aifb" / "thu" / "llama_gia.py"
DAU_BI_MAT = "MA_BI_MAT_KHONG_DUOC_LOT_STDERR_987654"


def _tien_trinh_con_song(pid: int) -> bool:
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        h = kernel.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel.GetExitCodeProcess(h, ctypes.byref(code)):
                return False
            return code.value == STILL_ACTIVE
        finally:
            kernel.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _cho_chet(pid: int, han: float = 3.0) -> bool:
    t0 = time.monotonic()
    while time.monotonic() - t0 < han:
        if not _tien_trinh_con_song(pid):
            return True
        time.sleep(0.05)
    return not _tien_trinh_con_song(pid)


class _KhachWorker:
    def __init__(self, goi_dir: Path, tam_dir: Path) -> None:
        env = {
            "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
            "TEMP": str(tam_dir),
            "TMP": str(tam_dir),
            "PATH": os.environ.get("SystemRoot", r"C:\Windows") + r"\System32",
            "PYTHONUTF8": "1",
        }
        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-I",
                "-S",
                "-X",
                "utf8",
                str(WORKER_PY),
                "--goi",
                str(goi_dir),
                "--tam",
                str(tam_dir),
                "--llama-exe",
                str(LLAMA_GIA_PY),
                "--han-khoi-dong",
                "15",
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        self.hang: queue.Queue[dict | None] = queue.Queue()
        self.stderr_chu = bytearray()
        threading.Thread(target=self._doc_stdout, daemon=True).start()
        threading.Thread(target=self._doc_stderr, daemon=True).start()

    def _doc_stdout(self) -> None:
        assert self.proc.stdout is not None
        try:
            for raw in self.proc.stdout:
                dong = raw.decode("utf-8", errors="replace").strip()
                if dong:
                    self.hang.put(json.loads(dong))
        finally:
            self.hang.put(None)

    def _doc_stderr(self) -> None:
        assert self.proc.stderr is not None
        try:
            while True:
                m = self.proc.stderr.read(4096)
                if not m:
                    break
                self.stderr_chu.extend(m)
        except Exception:
            pass

    def gui(self, obj: dict) -> None:
        assert self.proc.stdin is not None
        td = {"giaoThuc": 2, **obj} if "giaoThuc" not in obj else obj
        line = (json.dumps(td, ensure_ascii=False) + "\n").encode("utf-8")
        self.proc.stdin.write(line)
        self.proc.stdin.flush()

    def nhan(self, han: float = 15.0) -> dict | None:
        try:
            return self.hang.get(timeout=han)
        except queue.Empty:
            return None

    def nhan_toi(self, loai_dich: set[str], job_id: str | None = None, han: float = 15.0) -> list[dict]:
        ket: list[dict] = []
        het = time.monotonic() + han
        while time.monotonic() < het:
            con = max(0.05, het - time.monotonic())
            td = self.nhan(con)
            if td is None:
                break
            ket.append(td)
            if td.get("loai") in loai_dich and (job_id is None or td.get("jobId") == job_id):
                return ket
        return ket


def _kiem_audit_hook() -> tuple[bool, str]:
    """Chạy tiến trình con độc lập (-I -S) kiểm tra gan_audit_hook chặn mọi kết nối ngoài phạm vi."""
    code = (
        "import socket, sys\n"
        f"sys.path.insert(0, {str(GOC / 'aifb')!r})\n"
        "import worker\n"
        "worker.gan_audit_hook()\n"
        "worker._CONG_DUOC_PHEP[0] = 54321\n"
        "ket = []\n"
        "for ten, fn in [\n"
        "  ('ngoai_ip', lambda: socket.socket().connect(('1.1.1.1', 80))),\n"
        "  ('sai_cong_local', lambda: socket.socket().connect(('127.0.0.1', 80))),\n"
        "  ('udp_ngoai', lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b'x', ('8.8.8.8', 53))),\n"
        "  ('dns_ngoai', lambda: socket.getaddrinfo('example.com', 80)),\n"
        "]:\n"
        "  try:\n"
        "    fn()\n"
        "    ket.append((ten, 'KHONG_CHAN'))\n"
        "  except worker.ChanMangError:\n"
        "    ket.append((ten, 'DA_CHAN'))\n"
        "  except Exception as e:\n"
        "    ket.append((ten, type(e).__name__))\n"
        "print(ket)\n"
        "assert all(st == 'DA_CHAN' for _, st in ket), ket\n"
    )
    r = subprocess.run(
        [sys.executable, "-I", "-S", "-X", "utf8", "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
    )
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def _tao_goi_gia(goc_tam: Path) -> tuple[Path, Path, Path, Path, Path]:
    goi = goc_tam / "gói thử 1.0.0"
    tam = goc_tam / "tam"
    (goi / "mo-hinh").mkdir(parents=True)
    (goi / "may-chay").mkdir(parents=True)
    tam.mkdir(parents=True)
    (goi / "bang-ke.json").write_text(json.dumps({"phienBan": "43.1.0-thu"}), encoding="utf-8")
    mh = goi / "mo-hinh" / "Qwen3-8B-Q4_K_M.gguf"
    lora = goi / "mo-hinh" / "vbhc-v1-8b-lora.gguf"
    mh.write_bytes(b"GGUF-GIA")
    lora.write_bytes(b"LORA-GIA")
    cfg_tep = Path(str(mh) + ".cfg.json")
    log_tep = tam / "khoi-chay.jsonl"
    pid_tep = tam / "llama.pid"
    return goi, tam, cfg_tep, log_tep, pid_tep


def main() -> int:
    loi_dem = 0

    def kiem(ten: str, dk: bool):
        nonlocal loi_dem
        print(("ĐẠT " if dk else "HỎNG") + " " + ten)
        if not dk:
            loi_dem += 1

    # 1. Kiểm audit hook độc lập
    ok_hook, chi_tiet_hook = _kiem_audit_hook()
    kiem(f"audit hook chặn đủ 4 ca mạng ra ngoài ({chi_tiet_hook})", ok_hook)

    goc_tam = Path(tempfile.mkdtemp(prefix="vbhc_thu_worker_"))
    try:
        goi, tam, cfg_tep, log_tep, pid_tep = _tao_goi_gia(goc_tam)
        cfg_tep.write_text(
            json.dumps({
                "loi_gpu": True,
                "log_khoi_chay": str(log_tep),
                "pid_tep": str(pid_tep),
                "che_do_soan": "nhanh",
                "che_do_trich": "nhanh",
            }),
            encoding="utf-8",
        )

        khach = _KhachWorker(goi, tam)
        try:
            # 2. san_sang
            td0 = khach.nhan(han=30.0)
            kiem(f"nhận san_sang đúng giaoThuc=2 và phienBanGoi ({td0})", td0 is not None and td0.get("giaoThuc") == 2 and td0.get("loai") == "san_sang" and td0.get("phienBanGoi") == "43.1.0-thu")

            # 2b. từ chối giaoThuc=1
            khach.gui({"giaoThuc": 1, "loai": "soan", "jobId": "j-gt1"})
            ds_gt1 = khach.nhan_toi({"loi"}, job_id="j-gt1", han=5.0)
            kiem("từ chối thông điệp giaoThuc=1 bằng worker.thong_diep_khong_hop_le", bool(ds_gt1) and ds_gt1[-1].get("loai") == "loi" and ds_gt1[-1].get("ma") == "worker.thong_diep_khong_hop_le")

            # 3. khoi_dong: lỗi GPU Vulkan -> tự lùi CPU (-ngl 0)
            khach.gui({"loai": "khoi_dong", "chatLuong": "q4", "uuTienCpu": False})
            ds_tt = khach.nhan_toi({"may_trang_thai"}, han=15.0)
            # Đọc tiếp tới khi san_sang hoặc loi
            while ds_tt and ds_tt[-1].get("trangThai") == "dang_nap":
                them = khach.nhan(15.0)
                if them is None:
                    break
                ds_tt.append(them)
            chuoi_tt = [(x.get("trangThai"), x.get("thietBi")) for x in ds_tt]
            kiem(
                f"lùi GPU -> CPU khi lỗi Vulkan ({chuoi_tt})",
                chuoi_tt == [("dang_nap", "gpu"), ("dang_nap", "cpu"), ("san_sang", "cpu")],
            )
            logs = [json.loads(l) for l in log_tep.read_text(encoding="utf-8").splitlines() if l.strip()]
            kiem(
                "đủ bộ cờ llama-server (-ngl 99 rồi -ngl 0, -c 8192, -np 1, --cache-ram 0, --no-webui, khoá 32 byte)",
                len(logs) == 2
                and logs[0]["ngl"] == 99
                and logs[1]["ngl"] == 0
                and logs[1]["c"] == 8192
                and logs[1]["np"] == 1
                and logs[1]["cache_ram"] == 0
                and logs[1]["no_webui"] is True
                and logs[1]["api_key_len"] == 64,
            )

            # 4. soan thành công (giaoThuc 2) + stream chu + ket_qua_soan (có cachViet, không có canh_bao.ty_le_sach_2026)
            khach.gui({
                "loai": "soan",
                "jobId": "j-soan-1",
                "loaiVanBan": "Công văn",
                "coQuan": "Ủy ban nhân dân tỉnh Hưng Yên",
                "soKyHieu": "12/UBND-TH",
                "ngay": "15/08/2026",
                "diaDanh": "Hưng Yên",
                "trichYeu": f"Triển khai nhiệm vụ {DAU_BI_MAT}",
                "kinhGui": ["Các sở, ban, ngành tỉnh"],
                "noiDungChinh": "Tổ chức rà soát, triển khai nhiệm vụ chuyển đổi số đúng tiến độ trước ngày 30/09/2025 và báo cáo kết quả thực hiện về Ủy ban nhân dân tỉnh Hưng Yên.",
                "noiNhan": [],
                "donViLuu": "TH",
                "chucVuKy": ["CHỦ TỊCH"],
                "nguoiKy": "",
            })
            ds_soan = khach.nhan_toi({"ket_qua_soan", "loi", "tu_choi"}, job_id="j-soan-1")
            cuoi_s = ds_soan[-1] if ds_soan else {}
            seqs_s = [x.get("seq") for x in ds_soan]
            kiem("soan trả ket_qua_soan với seq tăng dần từ 1", cuoi_s.get("loai") == "ket_qua_soan" and seqs_s == list(range(1, len(seqs_s) + 1)))
            kiem(
                "ket_qua_soan có vanBan, cachViet, kiem (có kiem.ky.thieu_ten), mocDuLieu, canhBao không còn ty_le_sach_2026",
                bool(cuoi_s.get("vanBan"))
                and cuoi_s.get("cachViet") in ("mo_hinh", "nguyen_van")
                and isinstance(cuoi_s.get("kiem"), list)
                and any(x.get("ma") == "kiem.ky.thieu_ten" for x in cuoi_s.get("kiem") or [])
                and isinstance(cuoi_s.get("mocDuLieu"), dict)
                and isinstance(cuoi_s.get("canhBao"), list)
                and not any(x.get("ma") == "canh_bao.ty_le_sach_2026" for x in cuoi_s.get("canhBao") or []),
            )

            # 5. tu_choi loại ngoài phạm vi
            khach.gui({
                "loai": "soan",
                "jobId": "j-tc-1",
                "loaiVanBan": "Chỉ thị",
                "coQuan": "UBND tỉnh Hưng Yên",
                "soKyHieu": "05/CT-UBND",
                "ngay": "15/08/2025",
                "diaDanh": "Hưng Yên",
                "trichYeu": "Thử từ chối",
                "noiDungChinh": "Nội dung chính đủ ba mươi ký tự để thử từ chối loại Chỉ thị.",
                "chucVuKy": ["CHỦ TỊCH"],
            })
            ds_tc = khach.nhan_toi({"tu_choi", "loi"}, job_id="j-tc-1")
            kiem("từ chối loại Chỉ thị bằng mã tu_choi.loai_ngoai_pham_vi", bool(ds_tc) and ds_tc[-1].get("loai") == "tu_choi" and ds_tc[-1].get("ma") == "tu_choi.loai_ngoai_pham_vi")

            # 6. trich thành công (stream: true)
            van_ban_soan = cuoi_s["vanBan"]
            khach.gui({"loai": "trich", "jobId": "j-trich-1", "vanBan": van_ban_soan})
            ds_tr = khach.nhan_toi({"ket_qua_trich", "loi"}, job_id="j-trich-1")
            tr = (ds_tr[-1] if ds_tr else {}).get("truong") or {}
            kiem(
                f"trich trả đủ 5 khoá truong ({tr})",
                bool(ds_tr)
                and ds_tr[-1].get("loai") == "ket_qua_trich"
                and tr.get("soKyHieu") == "12/UBND-TH"
                and tr.get("ngay") == "15/08/2025"
                and tr.get("loai") == "Công văn"
                and bool(tr.get("coQuan"))
                and bool(tr.get("trichYeu")),
            )

            # 7. Dừng dưới 2 giây ở 3 pha
            # Pha 1: đang chờ chữ đầu
            cfg_tep.write_text(json.dumps({"loi_gpu": False, "che_do_soan": "cho_chu_dau", "che_do_trich": "phat_cham"}), encoding="utf-8")
            khach.gui({
                "loai": "soan",
                "jobId": "j-dung-1",
                "loaiVanBan": "Công văn",
                "coQuan": "UBND tỉnh Hưng Yên",
                "soKyHieu": "13/UBND-TH",
                "ngay": "15/08/2025",
                "diaDanh": "Hưng Yên",
                "trichYeu": "Thử dừng pha chờ chữ đầu",
                "kinhGui": ["Các sở, ban, ngành tỉnh"],
                "noiDungChinh": "Triển khai nhiệm vụ chuyển đổi số trước ngày 30/09/2025 và báo cáo UBND tỉnh.",
                "chucVuKy": ["CHỦ TỊCH"],
            })
            time.sleep(0.25)
            t0 = time.monotonic()
            khach.gui({"loai": "dung", "jobId": "j-dung-1"})
            ds_d1 = khach.nhan_toi({"da_dung", "ket_qua_soan", "loi"}, job_id="j-dung-1", han=5.0)
            dt1 = time.monotonic() - t0
            kiem(f"dung pha 1 (chờ chữ đầu) trả da_dung trong {dt1:.2f}s (< 2s)", bool(ds_d1) and ds_d1[-1].get("loai") == "da_dung" and dt1 < 2.0)

            # Pha 2: đang phát chữ
            cfg_tep.write_text(json.dumps({"loi_gpu": False, "che_do_soan": "phat_cham", "che_do_trich": "phat_cham"}), encoding="utf-8")
            khach.gui({
                "loai": "soan",
                "jobId": "j-dung-2",
                "loaiVanBan": "Công văn",
                "coQuan": "UBND tỉnh Hưng Yên",
                "soKyHieu": "14/UBND-TH",
                "ngay": "15/08/2025",
                "diaDanh": "Hưng Yên",
                "trichYeu": "Thử dừng pha đang phát chữ",
                "kinhGui": ["Các sở, ban, ngành tỉnh"],
                "noiDungChinh": "Triển khai nhiệm vụ chuyển đổi số trước ngày 30/09/2025 và báo cáo UBND tỉnh.",
                "chucVuKy": ["CHỦ TỊCH"],
            })
            # Đợi nhận ít nhất 1 ảnh chụp chữ (hoặc 0.55s)
            time.sleep(0.55)
            t0 = time.monotonic()
            khach.gui({"loai": "dung", "jobId": "j-dung-2"})
            ds_d2 = khach.nhan_toi({"da_dung", "ket_qua_soan", "loi"}, job_id="j-dung-2", han=5.0)
            dt2 = time.monotonic() - t0
            van_d2 = (ds_d2[-1] if ds_d2 else {}).get("toanVan", "")
            kiem(f"dung pha 2 (đang phát chữ) trả da_dung trong {dt2:.2f}s (< 2s), có {len(van_d2)} ký tự", bool(ds_d2) and ds_d2[-1].get("loai") == "da_dung" and dt2 < 2.0 and len(van_d2) > 0)

            # Pha 3: đang trích
            khach.gui({"loai": "trich", "jobId": "j-dung-3", "vanBan": van_ban_soan})
            time.sleep(0.35)
            t0 = time.monotonic()
            khach.gui({"loai": "dung", "jobId": "j-dung-3"})
            ds_d3 = khach.nhan_toi({"da_dung", "ket_qua_trich", "loi"}, job_id="j-dung-3", han=5.0)
            dt3 = time.monotonic() - t0
            kiem(f"dung pha 3 (đang trích) trả da_dung trong {dt3:.2f}s (< 2s)", bool(ds_d3) and ds_d3[-1].get("loai") == "da_dung" and dt3 < 2.0)

            # 8. xuat_docx trên đường dẫn có dấu tiếng Việt và dấu cách + không ghi đè
            thu_muc_xuat = goc_tam / "Xuất bản tiếng Việt"
            thu_muc_xuat.mkdir(parents=True, exist_ok=True)
            tep_docx = thu_muc_xuat / "Công văn số 12.docx"
            khach.gui({"loai": "xuat_docx", "jobId": "j-xuat-1", "vanBan": van_ban_soan, "duongDan": str(tep_docx)})
            ds_x1 = khach.nhan_toi({"da_xuat", "loi"}, job_id="j-xuat-1")
            ok_zip = False
            if tep_docx.is_file():
                with zipfile.ZipFile(tep_docx, "r") as z:
                    ET.fromstring(z.read("word/document.xml"))
                    ok_zip = z.testzip() is None
            kiem("xuat_docx tạo DOCX hợp lệ tại đường dẫn Unicode có dấu cách", bool(ds_x1) and ds_x1[-1].get("loai") == "da_xuat" and ok_zip)

            # Không ghi đè tệp đã có
            khach.gui({"loai": "xuat_docx", "jobId": "j-xuat-2", "vanBan": van_ban_soan, "duongDan": str(tep_docx)})
            ds_x2 = khach.nhan_toi({"da_xuat", "loi"}, job_id="j-xuat-2")
            kiem("xuat_docx từ chối ghi đè tệp đã tồn tại", bool(ds_x2) and ds_x2[-1].get("loai") == "loi" and ds_x2[-1].get("ma") == "xuat.loi_ghi_tep")

            # 9. tat_may -> llama-server chết, worker vẫn sống chạy kiem_lai
            pid_llama_1 = int(pid_tep.read_text(encoding="utf-8").strip())
            khach.gui({"loai": "tat_may"})
            ds_tat = khach.nhan_toi({"may_trang_thai"}, han=5.0)
            kiem("tat_may trả da_tat và tắt llama-server", bool(ds_tat) and ds_tat[-1].get("trangThai") == "da_tat" and _cho_chet(pid_llama_1, 3.0))

            khach.gui({"loai": "kiem_lai", "jobId": "j-kl-1", "vanBan": van_ban_soan})
            ds_kl = khach.nhan_toi({"ket_qua_kiem", "loi"}, job_id="j-kl-1")
            kiem("kiem_lai chạy được sau khi tat_may và trả mocDuLieu", bool(ds_kl) and ds_kl[-1].get("loai") == "ket_qua_kiem" and bool(ds_kl[-1].get("mocDuLieu", {}).get("m3")))

            # 10. Khởi động lại llama-server, rồi đóng stdin (EOF) -> worker thoát và llama-server chết theo
            cfg_tep.write_text(json.dumps({"loi_gpu": False, "pid_tep": str(pid_tep)}), encoding="utf-8")
            khach.gui({"loai": "khoi_dong", "chatLuong": "q4", "uuTienCpu": True})
            ds_tt2 = khach.nhan_toi({"may_trang_thai"}, han=15.0)
            while ds_tt2 and ds_tt2[-1].get("trangThai") == "dang_nap":
                them = khach.nhan(15.0)
                if them is None:
                    break
                ds_tt2.append(them)
            pid_llama_2 = int(pid_tep.read_text(encoding="utf-8").strip())
            kiem("llama-server giả lần 2 đang sống trước khi đóng stdin", _tien_trinh_con_song(pid_llama_2))

            assert khach.proc.stdin is not None
            khach.proc.stdin.close()
            rc_w = khach.proc.wait(timeout=5.0)
            llama_chet_eof = _cho_chet(pid_llama_2, 3.0)
            kiem(f"đóng stdin (EOF): worker thoát (rc={rc_w}) và llama-server chết theo", rc_w == 0 and llama_chet_eof)

            stderr_str = khach.stderr_chu.decode("utf-8", errors="replace")
            kiem("không lọt chữ văn bản ra stderr của worker", DAU_BI_MAT not in stderr_str and "ỦY BAN NHÂN DÂN" not in stderr_str)
        finally:
            if khach.proc.poll() is None:
                khach.proc.kill()
                khach.proc.wait(timeout=3.0)

        # 11. Kiểm cưỡng bức giết đột ngột worker (SIGKILL / TerminateProcess) -> Job Object KILL_ON_JOB_CLOSE tự giết llama-server!
        if os.name == "nt":
            khach2 = _KhachWorker(goi, tam)
            try:
                td = khach2.nhan(han=30.0)
                assert td and td.get("loai") == "san_sang"
                khach2.gui({"loai": "khoi_dong", "chatLuong": "q4", "uuTienCpu": True})
                ds_tt3 = khach2.nhan_toi({"may_trang_thai"}, han=15.0)
                while ds_tt3 and ds_tt3[-1].get("trangThai") == "dang_nap":
                    them = khach2.nhan(15.0)
                    if them is None:
                        break
                    ds_tt3.append(them)
                pid_llama_3 = int(pid_tep.read_text(encoding="utf-8").strip())
                song_truoc = _tien_trinh_con_song(pid_llama_3)
                khach2.proc.kill()
                khach2.proc.wait(timeout=5.0)
                chet_sau = _cho_chet(pid_llama_3, 3.0)
                kiem(f"giết đột ngột worker -> Windows Job Object KILL_ON_JOB_CLOSE giết ngay llama-server (PID {pid_llama_3})", song_truoc and chet_sau)
            finally:
                if khach2.proc.poll() is None:
                    khach2.proc.kill()
                    khach2.proc.wait(timeout=3.0)
    finally:
        shutil.rmtree(goc_tam, ignore_errors=True)

    print("TONG KET thu_worker:", "DAT" if loi_dem == 0 else f"HONG ({loi_dem})")
    return 1 if loi_dem else 0


if __name__ == "__main__":
    raise SystemExit(main())
