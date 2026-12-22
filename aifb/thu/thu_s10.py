"""Bài thử cho các sửa lỗi lượt 10 (N05, N11, G03) của worker VBHC.

Chạy bằng Python đi kèm bộ cài với cờ -I -S -B -X utf8:
  python -I -S -B -X utf8 aifb/thu/thu_s10.py
"""
from __future__ import annotations

import ctypes
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent.parent
for p in (GOC, GOC / "aifb", GOC / "ban_soan_thao", GOC / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

os.environ["VBHC_TRA_CUU"] = "m11"
import loi
loi.SOT_BAN = "v1.1"
import khoi
import kiem_lai
import ma
import may_llama as ML
import worker as W
import xuat_docx

WORKER_PY = GOC / "aifb" / "worker.py"
LLAMA_GIA_PY = GOC / "aifb" / "thu" / "llama_gia.py"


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


class _MayChuTreo(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _tao_server_treo(che_do: dict):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n:
                self.rfile.read(n)
            mode = che_do.get("mode", "treo_stream")
            if mode == "treo_tieu_de":
                time.sleep(4.0)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                if mode == "treo_stream":
                    # Gửi 1 mảnh đầu rồi treo không gửi thêm byte nào
                    self.wfile.write(b'data: {"content":"dau ","stop":false}\n\n')
                    self.wfile.flush()
                    time.sleep(4.0)
                elif mode == "tien_trien_deu":
                    # Gửi đều mỗi 0.18s trong tổng ~0.9s (> han_khong_tien_trien=0.5s) -> phải thành công
                    for i in range(5):
                        time.sleep(0.18)
                        stop = (i == 4)
                        raw = f"data: {json.dumps({'content': f'p{i} ', 'stop': stop})}\n\n".encode("utf-8")
                        self.wfile.write(raw)
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

    sv = _MayChuTreo(("127.0.0.1", 0), Handler)
    cong = sv.server_address[1]
    threading.Thread(target=sv.serve_forever, daemon=True).start()
    return sv, cong


def _tao_goi_gia(goc_tam: Path) -> tuple[Path, Path, Path, Path]:
    goi = goc_tam / "goi-s10"
    tam = goc_tam / "tam"
    (goi / "mo-hinh").mkdir(parents=True)
    (goi / "may-chay").mkdir(parents=True)
    tam.mkdir(parents=True)
    (goi / "bang-ke.json").write_text(json.dumps({"phienBan": "43.10.0-thu"}), encoding="utf-8")
    mh = goi / "mo-hinh" / "Qwen3-8B-Q4_K_M.gguf"
    lora = goi / "mo-hinh" / "vbhc-v1-8b-lora.gguf"
    mh.write_bytes(b"GGUF-GIA")
    lora.write_bytes(b"LORA-GIA")
    cfg_tep = Path(str(mh) + ".cfg.json")
    pid_tep = tam / "llama.pid"
    return goi, tam, cfg_tep, pid_tep


class _KhachWorkerS10:
    def __init__(self, goi_dir: Path, tam_dir: Path, extra_args: list[str] | None = None) -> None:
        env = {
            "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
            "TEMP": str(tam_dir),
            "TMP": str(tam_dir),
            "PATH": os.environ.get("SystemRoot", r"C:\Windows") + r"\System32",
            "PYTHONUTF8": "1",
        }
        cmd = [
            sys.executable,
            "-I",
            "-S",
            "-B",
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
        ] + (extra_args or [])
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        self.hang: queue.Queue[dict | None] = queue.Queue()
        threading.Thread(target=self._doc_stdout, daemon=True).start()

    def _doc_stdout(self) -> None:
        assert self.proc.stdout is not None
        try:
            for raw in self.proc.stdout:
                dong = raw.decode("utf-8", errors="replace").strip()
                if dong:
                    self.hang.put(json.loads(dong))
        finally:
            self.hang.put(None)

    def gui(self, obj: dict) -> None:
        assert self.proc.stdin is not None
        line = (json.dumps({"giaoThuc": 2, **obj}, ensure_ascii=False) + "\n").encode("utf-8")
        self.proc.stdin.write(line)
        self.proc.stdin.flush()

    def nhan(self, han: float = 10.0) -> dict | None:
        try:
            return self.hang.get(timeout=han)
        except queue.Empty:
            return None

    def nhan_toi(self, loai_dich: set[str], job_id: str | None = None, han: float = 10.0) -> list[dict]:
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


def main() -> int:
    loi_dem = 0

    def kiem(ten: str, dk: bool):
        nonlocal loi_dem
        print(("ĐẠT " if dk else "HỎNG") + " " + ten)
        if not dk:
            loi_dem += 1

    goc_tam = Path(tempfile.mkdtemp(prefix="vbhc_thu_s10_"))
    try:
        # ------------------------------------------------------------------
        # 1. N05: Hạn không tiến triển của luồng stream (may_llama.py)
        # ------------------------------------------------------------------
        che_do = {"mode": "treo_stream"}
        sv, cong = _tao_server_treo(che_do)
        try:
            MayLlama = ML.tao_lop(loi)
            co_tham_so = False
            try:
                may = MayLlama(cong=cong, khoa="k", han_khong_tien_trien=0.5)
                co_tham_so = True
            except TypeError:
                may = MayLlama(cong=cong, khoa="k")

            kiem("N05: MayLlama nhận tham số han_khong_tien_trien", co_tham_so)

            if co_tham_so:
                # 1a. Treo giữa stream -> quá hạn trong < 1.5s
                t0 = time.monotonic()
                loi_bat: Exception | None = None
                try:
                    may._sinh("de", 100)
                except Exception as e:
                    loi_bat = e
                dt = time.monotonic() - t0
                kiem(
                    f"N05: stream đứng im ngắt bằng QuaHanStream trong {dt:.2f}s (< 1.5s), err={type(loi_bat).__name__}",
                    isinstance(loi_bat, TimeoutError) and dt < 1.5,
                )

                # 1b. Treo trước tiêu đề HTTP -> quá hạn trong < 1.5s
                che_do["mode"] = "treo_tieu_de"
                t0 = time.monotonic()
                loi_bat = None
                try:
                    may._sinh("de", 100)
                except Exception as e:
                    loi_bat = e
                dt = time.monotonic() - t0
                kiem(
                    f"N05: treo trước tiêu đề HTTP ngắt trong {dt:.2f}s (< 1.5s), err={type(loi_bat).__name__}",
                    isinstance(loi_bat, TimeoutError) and dt < 1.5,
                )

                # 1c. Stream có tiến triển đều -> không bị cắt nhầm dù tổng thời gian > han_khong_tien_trien
                che_do["mode"] = "tien_trien_deu"
                out_ok = may._sinh("de", 100)
                kiem(f"N05: stream tiến triển đều không bị cắt nhầm ({out_ok!r})", out_ok == "p0 p1 p2 p3 p4 ")
        finally:
            sv.shutdown()
            sv.server_close()

        # ------------------------------------------------------------------
        # 2. N05: Kiểm cờ dừng ở ranh giới pha (hậu kiểm, kiểm lại, dựng DOCX trước khi ghi)
        # ------------------------------------------------------------------
        goi, tam, cfg_tep, pid_tep = _tao_goi_gia(goc_tam)
        w = W.WorkerVBHC(goi, tam, GOC, loi, ML, kiem_lai, khoi, ma, xuat_docx)
        da_gui: list[dict] = []
        w._gui = lambda td: da_gui.append(td)

        # 2a. Dừng ở ranh giới hậu kiểm sau soan_theo_khung
        w.quan_ly_llama.dang_chay = lambda: True

        goc_soan_khung = w.than.soan_theo_khung

        def fake_soan_khung(*a, **kw):
            # Giả lập nhận lệnh dừng ngay khi soan_theo_khung vừa xong, trước pha hậu kiểm
            w.may.co_dung.set()
            return {"vanBan": "Văn bản đã sinh", "cachViet": "mo_hinh", "kiemThan": []}

        w.than.soan_theo_khung = fake_soan_khung
        da_gui.clear()
        try:
            w._xu_ly_soan({
                "jobId": "j-n05-haukiem",
                "loaiVanBan": "Công văn",
                "coQuan": "UBND tỉnh A",
                "soKyHieu": "12/UBND-TH",
                "ngay": "15/08/2025",
                "diaDanh": "Tỉnh A",
                "trichYeu": "Thử dừng pha hậu kiểm",
                "kinhGui": ["Các sở, ban, ngành"],
                "noiDungChinh": "Triển khai thực hiện nhiệm vụ theo kế hoạch của UBND tỉnh A trong năm 2025.",
                "chucVuKy": ["CHỦ TỊCH"],
            })
        finally:
            w.than.soan_theo_khung = goc_soan_khung
        kiem(
            f"N05: dừng ở ranh giới hậu kiểm trả da_dung, không trả ket_qua_soan ({da_gui})",
            len(da_gui) == 1 and da_gui[0].get("loai") == "da_dung" and da_gui[0].get("toanVan") == "Văn bản đã sinh",
        )

        # 2b. Dừng ở ranh giới kiểm lại
        goc_kl = kiem_lai.kiem_lai
        try:
            def fake_kiem_lai(*a, **kw):
                w.may.co_dung.set()
                return {"kiem": [], "mocDuLieu": {}}

            w.kiem_lai.kiem_lai = fake_kiem_lai
            da_gui.clear()
            w._xu_ly_kiem_lai({"jobId": "j-n05-kiem", "vanBan": "Nội dung kiểm"})
            kiem(
                f"N05: dừng ở ranh giới kiem_lai trả da_dung, không trả ket_qua_kiem ({da_gui})",
                len(da_gui) == 1 and da_gui[0].get("loai") == "da_dung",
            )
        finally:
            w.kiem_lai.kiem_lai = goc_kl

        # 2c. Dừng ở ranh giới dựng DOCX trước khi ghi tệp
        tep_docx_huy = goc_tam / "khong-duoc-ghi.docx"
        goc_tao_khoi = xuat_docx.tao_khoi
        try:
            def fake_tao_khoi(ds):
                w.may.co_dung.set()
                return goc_tao_khoi(ds)

            w.xuat_docx.tao_khoi = fake_tao_khoi
            da_gui.clear()
            w._xu_ly_xuat_docx({
                "jobId": "j-n05-docx",
                "vanBan": "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc\nNội dung.",
                "duongDan": str(tep_docx_huy),
            })
            kiem(
                f"N05: dừng trước khi ghi DOCX trả da_dung và không ghi tệp ({da_gui}, exists={tep_docx_huy.exists()})",
                len(da_gui) == 1 and da_gui[0].get("loai") == "da_dung" and not tep_docx_huy.exists(),
            )
        finally:
            w.xuat_docx.tao_khoi = goc_tao_khoi

        # ------------------------------------------------------------------
        # 3. N11: Câu báo ngày sai dạng dd/mm/yyyy
        # ------------------------------------------------------------------
        da_gui.clear()
        w._xu_ly_soan({
            "jobId": "j-n11-ngay",
            "loaiVanBan": "Công văn",
            "coQuan": "UBND tỉnh A",
            "soKyHieu": "12/UBND-TH",
            "ngay": "2025-08-15",
            "trichYeu": "Thử ngày sai dạng",
            "yChiDao": "",
        })
        kiem(
            f"N11: soan với ngày dạng YYYY-MM-DD bị từ chối bằng tu_choi.ngay_sai_dang ({da_gui})",
            len(da_gui) == 1
            and da_gui[0].get("loai") == "tu_choi"
            and da_gui[0].get("ma") == "tu_choi.ngay_sai_dang"
            and da_gui[0].get("thamSo", {}).get("ngay") == "2025-08-15",
        )
        src_worker = WORKER_PY.read_text(encoding="utf-8")
        kiem("N11: worker.py không còn câu báo ngày dạng YYYY-MM-DD", 'phải ở dạng YYYY-MM-DD' not in src_worker)

        # ------------------------------------------------------------------
        # 4. N05 (hạn không tiến triển end-to-end qua worker + EOF không chờ mã đồng bộ)
        #    + G03 (tat_may chờ chết thật + chết ở pha tạo tiến trình)
        # ------------------------------------------------------------------
        cfg_tep.write_text(
            json.dumps({"loi_gpu": False, "pid_tep": str(pid_tep), "che_do_soan": "cho_chu_dau"}),
            encoding="utf-8",
        )
        khach = _KhachWorkerS10(goi, tam, extra_args=["--han-khong-tien-trien", "0.6"])
        try:
            td0 = khach.nhan(han=20.0)
            assert td0 and td0.get("loai") == "san_sang"

            khach.gui({"loai": "khoi_dong", "chatLuong": "q4", "uuTienCpu": True})
            ds_tt = khach.nhan_toi({"may_trang_thai"}, han=15.0)
            while ds_tt and ds_tt[-1].get("trangThai") == "dang_nap":
                them = khach.nhan(15.0)
                if them is None:
                    break
                ds_tt.append(them)
            pid_1 = int(pid_tep.read_text(encoding="utf-8").strip())
            kiem("G03: llama-server sống trước tat_may", _tien_trinh_con_song(pid_1))

            # N05 end-to-end: llama_gia ở chế độ cho_chu_dau (8s) nhưng hạn không tiến triển là 0.6s -> loi may.qua_han_phan_hoi
            t0 = time.monotonic()
            khach.gui({
                "loai": "soan",
                "jobId": "j-n05-stream-timeout",
                "loaiVanBan": "Công văn",
                "coQuan": "UBND tỉnh A",
                "soKyHieu": "12/UBND-TH",
                "ngay": "15/08/2025",
                "diaDanh": "Tỉnh A",
                "trichYeu": "Thử quá hạn stream",
                "kinhGui": ["Các sở, ban, ngành"],
                "noiDungChinh": "Triển khai thực hiện nhiệm vụ theo kế hoạch của UBND tỉnh A trong năm 2025.",
                "chucVuKy": ["CHỦ TỊCH"],
            })
            ds_qh = khach.nhan_toi({"loi", "ket_qua_soan", "da_dung"}, job_id="j-n05-stream-timeout", han=5.0)
            dt_qh = time.monotonic() - t0
            kiem(
                f"N05: worker trả mã may.qua_han_phan_hoi khi stream đứng im trong {dt_qh:.2f}s (< 2.5s) ({ds_qh})",
                bool(ds_qh)
                and ds_qh[-1].get("loai") == "loi"
                and ds_qh[-1].get("ma") == "may.qua_han_phan_hoi"
                and dt_qh < 2.5,
            )

            # G03: tat_may chỉ trả da_tat sau khi llama-server chết thật (kiểm ngay không ngủ!)
            khach.gui({"loai": "tat_may"})
            ds_tat = khach.nhan_toi({"may_trang_thai"}, han=5.0)
            song_ngay_luc_bao = _tien_trinh_con_song(pid_1)
            kiem(
                f"G03: tat_may trả da_tat khi llama-server đã chết thật (song={song_ngay_luc_bao})",
                bool(ds_tat) and ds_tat[-1].get("trangThai") == "da_tat" and not song_ngay_luc_bao,
            )
        finally:
            if khach.proc.poll() is None:
                khach.proc.kill()
                khach.proc.wait(timeout=3.0)

        # G03: Ca chết ở pha tạo tiến trình (lỗi giữa Popen suspended và attach_and_resume -> không sót PID)
        if os.name == "nt" and W._WindowsJob is not None:
            ql = W.QuanLyLlama(goi, tam, llama_exe_ghi_de=LLAMA_GIA_PY, han_khoi_dong=5.0)
            goc_job_cls = W._WindowsJob
            pid_bi_treo: list[int] = []

            class _JobLoi(_WindowsJob := goc_job_cls):
                def attach_and_resume(self, process: subprocess.Popen) -> None:
                    pid_bi_treo.append(process.pid)
                    raise OSError("Giả lập lỗi AssignProcessToJobObject")

            W._WindowsJob = _JobLoi
            try:
                exe, mh, lora = ql._duong_dan_tep("q4")
                ok_tao, ma_loi, _ = ql._khoi_chay_mot_lan(exe, mh, lora, 0, threading.Event(), ML, ma)
                chet_ngay = bool(pid_bi_treo) and not _tien_trinh_con_song(pid_bi_treo[0])
                kiem(
                    f"G03: lỗi pha attach_and_resume giết và chờ tiến trình suspended chết thật (ok={ok_tao}, ma={ma_loi}, pids={pid_bi_treo}, chet_ngay={chet_ngay})",
                    not ok_tao and chet_ngay,
                )
            finally:
                W._WindowsJob = goc_job_cls

        # G03: Giết worker đột ngột khi llama-server đang ở pha nạp (chưa sẵn sàng /v1/models) -> không sót PID
        if os.name == "nt":
            pid_nap = tam / "llama-nap.pid"
            cfg_tep.write_text(
                json.dumps({"loi_gpu": False, "pid_tep": str(pid_nap), "tre_khoi_dong": 5.0}),
                encoding="utf-8",
            )
            khach_nap = _KhachWorkerS10(goi, tam)
            try:
                td0 = khach_nap.nhan(han=20.0)
                assert td0 and td0.get("loai") == "san_sang"
                khach_nap.gui({"loai": "khoi_dong", "chatLuong": "q4", "uuTienCpu": True})
                # Chờ llama_gia ghi PID lúc vừa tạo (trước khi mở HTTP)
                t0 = time.monotonic()
                while not pid_nap.is_file() and time.monotonic() - t0 < 5.0:
                    time.sleep(0.05)
                co_pid = pid_nap.is_file()
                pid_val = int(pid_nap.read_text(encoding="utf-8").strip()) if co_pid else -1
                khach_nap.proc.kill()
                khach_nap.proc.wait(timeout=5.0)
                chet_pha_nap = co_pid and _cho_chet(pid_val, 3.0)
                kiem(
                    f"G03: giết worker ở pha tạo/nạp -> Job Object dọn sạch llama-server (co_pid={co_pid}, pid={pid_val}, chet={chet_pha_nap})",
                    chet_pha_nap,
                )
            finally:
                if khach_nap.proc.poll() is None:
                    khach_nap.proc.kill()
                    khach_nap.proc.wait(timeout=3.0)

        # N05: EOF trong lúc luồng chính đang chạy mã đồng bộ lâu -> llama-server tắt ngay không chờ mã đồng bộ
        pid_eof = tam / "llama-eof.pid"
        cfg_tep.write_text(json.dumps({"loi_gpu": False, "pid_tep": str(pid_eof)}), encoding="utf-8")
        # Chạy worker qua script con làm chậm kiem_lai 4 giây để kiểm tra EOF không đợi mã đồng bộ
        code_eof = (
            "import sys, time\n"
            f"sys.path.insert(0, {str(GOC / 'aifb')!r})\n"
            "import worker, kiem_lai\n"
            "goc_kl = kiem_lai.kiem_lai\n"
            "def cham(*a, **kw):\n"
            "    time.sleep(4.0)\n"
            "    return goc_kl(*a, **kw)\n"
            "kiem_lai.kiem_lai = cham\n"
            f"raise SystemExit(worker.main(['--goi', {str(goi)!r}, '--tam', {str(tam)!r}, '--llama-exe', {str(LLAMA_GIA_PY)!r}, '--han-khoi-dong', '15']))\n"
        )
        env_eof = {
            "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
            "TEMP": str(tam),
            "TMP": str(tam),
            "PATH": os.environ.get("SystemRoot", r"C:\Windows") + r"\System32",
            "PYTHONUTF8": "1",
        }
        p_eof = subprocess.Popen(
            [sys.executable, "-I", "-S", "-B", "-X", "utf8", "-c", code_eof],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env_eof,
        )
        try:
            assert p_eof.stdout is not None and p_eof.stdin is not None
            dong0 = json.loads(p_eof.stdout.readline().decode("utf-8"))
            assert dong0.get("loai") == "san_sang"
            p_eof.stdin.write(b'{"giaoThuc":2,"loai":"khoi_dong","chatLuong":"q4","uuTienCpu":true}\n')
            p_eof.stdin.flush()
            while True:
                d = json.loads(p_eof.stdout.readline().decode("utf-8"))
                if d.get("loai") == "may_trang_thai" and d.get("trangThai") == "san_sang":
                    break
            pid_l = int(pid_eof.read_text(encoding="utf-8").strip())
            # Bắt đầu kiem_lai đồng bộ chậm 4 giây, chờ 0.2s rồi đóng stdin (EOF)
            p_eof.stdin.write(b'{"giaoThuc":2,"loai":"kiem_lai","jobId":"j-eof-sync","vanBan":"Noi dung thu"}\n')
            p_eof.stdin.flush()
            time.sleep(0.2)
            t0 = time.monotonic()
            p_eof.stdin.close()
            llama_chet_nhanh = _cho_chet(pid_l, 1.5)
            dt_eof = time.monotonic() - t0
            kiem(
                f"N05: EOF tắt llama-server ngay trong {dt_eof:.2f}s (< 1.5s) không chờ mã đồng bộ 4s",
                llama_chet_nhanh and dt_eof < 1.5,
            )
        finally:
            if p_eof.poll() is None:
                p_eof.kill()
                p_eof.wait(timeout=3.0)
    finally:
        shutil.rmtree(goc_tam, ignore_errors=True)

    print("TONG KET thu_s10:", "DAT" if loi_dem == 0 else f"HONG ({loi_dem})")
    return 1 if loi_dem else 0


if __name__ == "__main__":
    raise SystemExit(main())
