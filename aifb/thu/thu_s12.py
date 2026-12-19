"""Bài thử cho các mục sửa lượt 12 (N05/R11-06, G03/R11-04, N11/R11-08) của worker VBHC.

Chạy bằng Python đi kèm bộ cài với cờ -I -S -B -X utf8:
  python -I -S -B -X utf8 aifb/thu/thu_s12.py
"""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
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

LLAMA_GIA_PY = GOC / "aifb" / "thu" / "llama_gia.py"


def _tien_trinh_con_song_win(pid: int) -> bool:
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        h = kernel.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return ctypes.get_last_error() != 87
        try:
            code = ctypes.c_ulong()
            if not kernel.GetExitCodeProcess(h, ctypes.byref(code)):
                return True
            return code.value == STILL_ACTIVE
        finally:
            kernel.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return True


def _cho_chet(pid: int, han: float = 3.0) -> bool:
    t0 = time.monotonic()
    while time.monotonic() - t0 < han:
        if not _tien_trinh_con_song_win(pid):
            return True
        time.sleep(0.04)
    return not _tien_trinh_con_song_win(pid)


class _SocketGiaPhanManh:
    """Socket giả trả từng mảnh hoặc TimeoutError theo kịch bản thời gian thực."""

    def __init__(self, buoc_recv: list[tuple[float, bytes | Exception]], buoc_send: list[tuple[float, int | Exception]] | None = None):
        self._buoc_recv = list(buoc_recv)
        self._buoc_send = list(buoc_send or [])
        self.da_dong = False

    def recv(self, _n: int) -> bytes:
        if not self._buoc_recv:
            return b""
        tre, ket = self._buoc_recv.pop(0)
        if tre > 0:
            time.sleep(tre)
        if isinstance(ket, Exception):
            raise ket
        return ket

    def send(self, data) -> int:
        if not self._buoc_send:
            return len(data)
        tre, ket = self._buoc_send.pop(0)
        if tre > 0:
            time.sleep(tre)
        if isinstance(ket, Exception):
            raise ket
        return ket

    def shutdown(self, _how: int) -> None:
        pass

    def close(self) -> None:
        self.da_dong = True


class _ProcGia:
    def __init__(self, pid: int = 999_991):
        self.pid = pid
        self._alive = True

    def poll(self):
        return None if self._alive else 0

    def terminate(self):
        pass

    def kill(self):
        pass

    def wait(self, timeout=None):
        raise subprocess.TimeoutExpired("fake", timeout or 0)


def _tao_goi_gia(goc_tam: Path) -> tuple[Path, Path]:
    goi = goc_tam / "goi-s12"
    tam = goc_tam / "tam"
    (goi / "mo-hinh").mkdir(parents=True)
    (goi / "may-chay").mkdir(parents=True)
    tam.mkdir(parents=True)
    (goi / "bang-ke.json").write_text(json.dumps({"phienBan": "43.12.0-thu"}), encoding="utf-8")
    (goi / "mo-hinh" / "Qwen3-8B-Q4_K_M.gguf").write_bytes(b"GGUF-GIA")
    (goi / "mo-hinh" / "vbhc-v1-8b-lora.gguf").write_bytes(b"LORA-GIA")
    return goi, tam


def main() -> int:
    loi_dem = 0

    def kiem(ten: str, dk: bool):
        nonlocal loi_dem
        print(("ĐẠT " if dk else "HỎNG") + " " + ten)
        if not dk:
            loi_dem += 1

    goc_tam = Path(tempfile.mkdtemp(prefix="vbhc_thu_s12_"))
    try:
        # ------------------------------------------------------------------
        # 1. R11 #8 (N05 / R11-06): Đặt lại hạn không tiến triển sau mỗi recv thành công
        # ------------------------------------------------------------------
        phien = ML._PhienHttp("127.0.0.1", 1, threading.Event(), han_socket=0.1)
        phien.sock = _SocketGiaPhanManh([
            (0.0, b"data: "),
            (0.35, b"{"),
            (0.25, TimeoutError("idle 0.25s < 0.5s")),
            (0.05, b'"content":"ok"}\n'),
        ])
        dong_kq = b""
        loi_r11_8: Exception | None = None
        try:
            dong_kq = phien.doc_dong(han_tong=time.monotonic() + 0.5)
        except Exception as e:
            loi_r11_8 = e
        kiem(
            f"R11 #8 (N05): doc_dong phân mảnh nhận byte lúc 0s, 0.35s rồi TimeoutError lúc 0.60s không quá hạn ({dong_kq!r}, err={loi_r11_8!r})",
            loi_r11_8 is None and dong_kq == b'data: {"content":"ok"}\n',
        )

        # 1b. Phân mảnh tiêu đề HTTP: mỗi mảnh nhận được đặt lại hạn tiêu đề
        phien_hdr = ML._PhienHttp("127.0.0.1", 1, threading.Event(), han_socket=0.1)
        phien_hdr.sock = _SocketGiaPhanManh([
            (0.0, b"HTTP/1.1 200 OK\r\n"),
            (0.35, b"Content-Type: text/event-stream\r\n"),
            (0.25, TimeoutError("idle 0.25s < 0.5s")),
            (0.05, b"\r\n"),
        ])
        loi_hdr: Exception | None = None
        try:
            phien_hdr._doc_tieu_de(han_tieu_de=0.5)
        except Exception as e:
            loi_hdr = e
        kiem(
            f"N05: _doc_tieu_de phân mảnh đặt lại hạn khi nhận thêm byte (status={phien_hdr.status}, err={loi_hdr!r})",
            loi_hdr is None and phien_hdr.status == 200,
        )

        # 1c. Đứng im thực sự sau mảnh đầu vẫn ngắt bằng QuaHanStream
        phien_im = ML._PhienHttp("127.0.0.1", 1, threading.Event(), han_socket=0.1)
        phien_im.sock = _SocketGiaPhanManh([
            (0.0, b"data: "),
            (0.2, TimeoutError("t1")),
            (0.2, TimeoutError("t2")),
            (0.2, TimeoutError("t3")),
        ])
        loi_im: Exception | None = None
        try:
            phien_im.doc_dong(han_tong=time.monotonic() + 0.45)
        except Exception as e:
            loi_im = e
        kiem(
            f"N05: doc_dong đứng im quá hạn sau mảnh đầu vẫn báo QuaHanStream ({type(loi_im).__name__})",
            isinstance(loi_im, ML.QuaHanStream),
        )

        # 1d. _gui_het phải có hạn khi socket liên tục TimeoutError
        phien_gui = ML._PhienHttp("127.0.0.1", 1, threading.Event(), han_socket=0.1, han_ket_noi=0.4)
        phien_gui.sock = _SocketGiaPhanManh(
            [],
            buoc_send=[(0.15, TimeoutError("send timeout")) for _ in range(10)],
        )
        t0 = time.monotonic()
        loi_gui: Exception | None = None
        try:
            phien_gui._gui_het(b"GET / HTTP/1.1\r\n\r\n", han_gui=0.35)
        except TypeError as e:
            loi_gui = e
        except Exception as e:
            loi_gui = e
        dt_gui = time.monotonic() - t0
        kiem(
            f"N05: _gui_het quá hạn bằng QuaHanStream trong {dt_gui:.2f}s thay vì treo vô hạn (err={type(loi_gui).__name__})",
            isinstance(loi_gui, ML.QuaHanStream) and dt_gui < 1.2,
        )

        # ------------------------------------------------------------------
        # 2. N05: Ranh giới hủy/hoàn tất khi xuất DOCX (dừng giữa lúc ghi đĩa)
        # ------------------------------------------------------------------
        goi, tam = _tao_goi_gia(goc_tam)
        w = W.WorkerVBHC(goi, tam, GOC, loi, ML, kiem_lai, khoi, ma, xuat_docx)
        da_gui: list[dict] = []
        w._gui = lambda td: da_gui.append(td)

        tep_dich_dung = goc_tam / "dung-giua-ghi.docx"
        goc_tao_khoi = xuat_docx.tao_khoi
        try:
            # Trả mảng byte đủ lớn để kiểm chứng dừng ngay giữa ghi đĩa (qua móc hoặc chia mảnh)
            du_lieu_docx_lon = goc_tao_khoi(
                khoi.khoi_docx("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc\nNội dung.")
            ) + (b"\x00" * 131072)
            w.xuat_docx.tao_khoi = lambda _ds: du_lieu_docx_lon

            goc_open = open

            class _TepKichDung:
                def __init__(self, f):
                    self._f = f
                    self._lan = 0

                def write(self, b):
                    self._lan += 1
                    n = self._f.write(b)
                    # Giả lập lệnh Dừng tới đúng ngay giữa lúc đang ghi xuống đĩa
                    if self._lan == 1:
                        w.may.co_dung.set()
                    return n

                def flush(self):
                    return self._f.flush()

                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return self._f.__exit__(*a)

            orig_open_in_worker = getattr(W, "_mo_tep_ghi_docx", None)
            if orig_open_in_worker is not None:
                W._mo_tep_ghi_docx = lambda p, mode="xb": _TepKichDung(goc_open(p, mode))
            try:
                da_gui.clear()
                w._xu_ly_xuat_docx({
                    "jobId": "j-n05-midwrite",
                    "vanBan": "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc\nNội dung.",
                    "duongDan": str(tep_dich_dung),
                })
                tap_tam_con = [p for p in goc_tam.iterdir() if p.name.startswith(".vbhc-tmp-")]
                kiem(
                    f"N05: dừng ngay giữa lúc ghi DOCX trả da_dung, không tạo tệp đích và dọn tệp tạm ({da_gui}, exists={tep_dich_dung.exists()}, tam={tap_tam_con})",
                    orig_open_in_worker is not None
                    and len(da_gui) == 1
                    and da_gui[0].get("loai") == "da_dung"
                    and not tep_dich_dung.exists()
                    and not tap_tam_con,
                )
            finally:
                if orig_open_in_worker is not None:
                    W._mo_tep_ghi_docx = orig_open_in_worker
        finally:
            w.xuat_docx.tao_khoi = goc_tao_khoi

        # ------------------------------------------------------------------
        # 3. R11 #9 (G03 / R11-04): Đường thất bại khi tat() phải giữ proc/job,
        #    không báo da_tat ở lần gọi thứ hai, và chặn khoi_dong() khi chưa nhả
        # ------------------------------------------------------------------
        ql = W.QuanLyLlama(goi, tam, llama_exe_ghi_de=LLAMA_GIA_PY, han_khoi_dong=5.0)
        proc_gia = _ProcGia()
        ql.proc = proc_gia
        so_lan_goi = [0]

        def diet_gia(p, _j):
            so_lan_goi[0] += 1
            return p is None

        ql._diet_va_cho_tien_trinh = diet_gia
        kq1 = ql.tat()
        kq2 = ql.tat()
        kiem(
            f"R11 #9 (G03): gọi tat() hai lần khi chưa nhả trả (False, False) và giữ proc (kq=({kq1}, {kq2}), proc_kept={ql.proc is proc_gia}, calls={so_lan_goi[0]})",
            kq1 is False and kq2 is False and ql.proc is proc_gia and so_lan_goi[0] == 2,
        )

        # 3b. _xu_ly_tat_may hai lần liên tiếp khi chưa nhả đều báo loi, không báo da_tat
        w2 = W.WorkerVBHC(goi, tam, GOC, loi, ML, kiem_lai, khoi, ma, xuat_docx, llama_exe_ghi_de=LLAMA_GIA_PY)
        tt_gui: list[dict] = []
        w2._gui = lambda td: tt_gui.append(td)
        w2.quan_ly_llama.proc = _ProcGia()
        w2.quan_ly_llama._diet_va_cho_tien_trinh = lambda p, _j: p is None
        w2._xu_ly_tat_may()
        w2._xu_ly_tat_may()
        kiem(
            f"G03: _xu_ly_tat_may không báo da_tat ở lần thứ hai khi tiến trình chưa nhả ({tt_gui})",
            len(tt_gui) == 2
            and tt_gui[0].get("trangThai") == "loi"
            and tt_gui[1].get("trangThai") == "loi",
        )

        # 3c. khoi_dong() không được tạo tiến trình mới nếu tiến trình cũ chưa nhả
        bi_goi_khoi_chay = [False]
        w2.quan_ly_llama._khoi_chay_mot_lan = lambda *a, **kw: (bi_goi_khoi_chay.__setitem__(0, True) or (True, "", None))
        tt_gui.clear()
        ok_kd, ma_kd = w2.quan_ly_llama.khoi_dong("q4", True, threading.Event(), ML, ma, w2._gui_trang_thai_may)
        kiem(
            f"G03: khoi_dong chặn tạo tiến trình mới khi tiến trình cũ chưa nhả (ok={ok_kd}, ma={ma_kd}, spawned={bi_goi_khoi_chay[0]})",
            not ok_kd and not bi_goi_khoi_chay[0],
        )

        # 3d. Lỗi truy vấn OpenProcess (ACCESS_DENIED=5) không được coi là tiến trình đã chết
        if os.name == "nt":
            has_tristate = hasattr(W, "_trang_thai_tien_trinh")
            kiem("G03: worker có hàm kiểm trạng thái ba nhánh _trang_thai_tien_trinh", has_tristate)
            if has_tristate:
                goc_windll = ctypes.WinDLL
                goc_get_last_error = ctypes.get_last_error

                class _FakeKernel:
                    def OpenProcess(self, *_a):
                        return 0

                try:
                    ctypes.WinDLL = lambda *_a, **_kw: _FakeKernel()
                    ctypes.get_last_error = lambda: 5  # ERROR_ACCESS_DENIED
                    st_denied = W._trang_thai_tien_trinh(4242)
                    song_denied = W._tien_trinh_con_song(4242)
                    ctypes.get_last_error = lambda: 87  # ERROR_INVALID_PARAMETER
                    st_dead = W._trang_thai_tien_trinh(4242)
                    song_dead = W._tien_trinh_con_song(4242)
                    kiem(
                        f"G03: phân biệt ACCESS_DENIED ({st_denied}/{song_denied}) với PID không tồn tại ({st_dead}/{song_dead})",
                        st_denied == "khong_ro" and song_denied is True and st_dead == "chet" and song_dead is False,
                    )
                finally:
                    ctypes.WinDLL = goc_windll
                    ctypes.get_last_error = goc_get_last_error

        # 3e. G03: Giết cưỡng bức worker ĐÚNG KHE giữa Popen(CREATE_SUSPENDED) và attach_and_resume -> không sót PID
        if os.name == "nt":
            pid_khe = tam / "llama-khe-truoc-attach.pid"
            code_khe = (
                "import sys, time\n"
                "from pathlib import Path\n"
                f"sys.path.insert(0, {str(GOC / 'aifb')!r})\n"
                "import worker\n"
                "goc_attach = worker._WindowsJob.attach_and_resume\n"
                "def attach_tre(self, process):\n"
                f"    Path({str(pid_khe)!r}).write_text(str(process.pid), encoding='utf-8')\n"
                "    time.sleep(10.0)\n"
                "    return goc_attach(self, process)\n"
                "worker._WindowsJob.attach_and_resume = attach_tre\n"
                f"raise SystemExit(worker.main(['--goi', {str(goi)!r}, '--tam', {str(tam)!r}, '--llama-exe', {str(LLAMA_GIA_PY)!r}, '--han-khoi-dong', '15']))\n"
            )
            env_khe = {
                "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
                "TEMP": str(tam),
                "TMP": str(tam),
                "PATH": os.environ.get("SystemRoot", r"C:\Windows") + r"\System32",
                "PYTHONUTF8": "1",
            }
            p_khe = subprocess.Popen(
                [sys.executable, "-I", "-S", "-B", "-X", "utf8", "-c", code_khe],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env_khe,
            )
            pid_con = -1
            try:
                assert p_khe.stdout is not None and p_khe.stdin is not None
                dong0 = json.loads(p_khe.stdout.readline().decode("utf-8"))
                assert dong0.get("loai") == "san_sang"
                p_khe.stdin.write(b'{"giaoThuc":1,"loai":"khoi_dong","chatLuong":"q4","uuTienCpu":true}\n')
                p_khe.stdin.flush()
                t0 = time.monotonic()
                while not pid_khe.is_file() and time.monotonic() - t0 < 5.0:
                    time.sleep(0.03)
                co_pid_khe = pid_khe.is_file()
                if co_pid_khe:
                    pid_con = int(pid_khe.read_text(encoding="utf-8").strip())
                # Giết cưỡng bức worker đúng lúc llama-server đang CREATE_SUSPENDED trước attach_and_resume
                p_khe.kill()
                p_khe.wait(timeout=5.0)
                chet_khe = co_pid_khe and _cho_chet(pid_con, 3.0)
                kiem(
                    f"G03: giết cưỡng bức worker ngay trước attach_and_resume vẫn dọn sạch tiến trình suspended (co_pid={co_pid_khe}, pid={pid_con}, chet={chet_khe})",
                    chet_khe,
                )
            finally:
                if p_khe.poll() is None:
                    p_khe.kill()
                    p_khe.wait(timeout=3.0)
                # Nếu bài thử đỏ (chưa sửa) để lại tiến trình con treo, dọn sạch để không rò PID trên máy
                if pid_con > 0 and _tien_trinh_con_song_win(pid_con):
                    subprocess.run(["taskkill", "/PID", str(pid_con), "/F"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # ------------------------------------------------------------------
        # 4. N11 / R11-08: Worker chỉ chấp nhận ngày đúng 2 chữ số dd/mm/yyyy (thống nhất với main và UI)
        # ------------------------------------------------------------------
        iso_1chu = W.chuyen_ngay_sang_iso("5/3/2026", chi_ddmmyyyy=True)
        iso_2chu = W.chuyen_ngay_sang_iso("05/03/2026", chi_ddmmyyyy=True)
        kiem(
            f"N11: chuyen_ngay_sang_iso từ chối '5/3/2026' ({iso_1chu!r}) và nhận '05/03/2026' ({iso_2chu!r})",
            iso_1chu == "" and iso_2chu == "2026-03-05",
        )

        da_gui.clear()
        w._xu_ly_soan({
            "jobId": "j-n11-1chu",
            "loaiVanBan": "Công văn",
            "coQuan": "UBND tỉnh A",
            "soKyHieu": "12/UBND-TH",
            "ngay": "5/3/2026",
            "trichYeu": "Thử ngày 1 chữ số",
            "yChiDao": "",
        })
        kiem(
            f"N11: _xu_ly_soan từ chối ngày '5/3/2026' bằng tu_choi.ngay_sai_dang ({da_gui})",
            len(da_gui) == 1
            and da_gui[0].get("loai") == "tu_choi"
            and da_gui[0].get("ma") == "tu_choi.ngay_sai_dang",
        )
    finally:
        shutil.rmtree(goc_tam, ignore_errors=True)

    print("TONG KET thu_s12:", "DAT" if loi_dem == 0 else f"HONG ({loi_dem})")
    return 1 if loi_dem else 0


if __name__ == "__main__":
    raise SystemExit(main())
