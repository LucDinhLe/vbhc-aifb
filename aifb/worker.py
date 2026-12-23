r"""Worker Python cho tiện ích Văn bản hành chính (AI for Boss).

Chạy độc lập bằng Python đi kèm bộ cài với cờ cách ly:
  python.exe -I -S -X utf8 <goi>\vbhc\aifb\worker.py --goi <goi> --tam <tam>

Bám đúng giao thức JSON từng dòng (giaoThuc: 2) trong THIET-KE-SOAN-KHUNG.md và GIAO-THUC-WORKER-VBHC.md:
- Thiết lập sys.path, VBHC_TRA_CUU=m11, loi.SOT_BAN='v1.1'.
- Gắn sys.addaudithook chỉ cho phép kết nối tới 127.0.0.1:<cổng llama-server>.
- Quản lý llama-server bằng đường dẫn tuyệt đối, khoá API 32 byte, --alias ngẫu nhiên,
  gắn Job Object KILL_ON_JOB_CLOSE (Windows), kiểm sẵn sàng qua /v1/models, lùi CPU (-ngl 0)
  khi lỗi GPU (hạn 60 giây mỗi bên).
- Luồng riêng đọc stdin để nhận lệnh `dung` ngay cả khi đang soạn/trích; thoát khi stdin đóng (EOF).
- Không ghi chữ của văn bản ra stderr hoặc thamSo của thông điệp lỗi.
"""
from __future__ import annotations

import argparse
import ctypes
import datetime
import json
import os
import queue
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

GIAO_THUC = 2
GIOI_HAN_DONG_BYTE = 1_048_576  # 1 MB
HAN_KHOI_DONG_MAC_DINH = 60.0   # 60 giây cho mỗi bên GPU và CPU
SO_LAN_THU_CONG = 3
NOI_DUNG_CHINH_TOI_THIEU = 30
NOI_DUNG_CHINH_TOI_DA = 3000
DIEU_THI_HANH_TOI_DA = 1000
CO_QUAN_TOI_DA = 300
SO_KY_HIEU_TOI_DA = 100
DIA_DANH_TOI_DA = 120
TRICH_YEU_TOI_DA = 600
DON_VI_LUU_TOI_DA = 100
NGUOI_KY_TOI_DA = 150
KINH_GUI_TOI_DA_MUC = 30
CAN_CU_TOI_DA_MUC = 30
NOI_NHAN_TOI_DA_MUC = 40
CHUC_VU_KY_TOI_DA_MUC = 6
MUC_CHUOI_TOI_DA = 600
LORA_SCALE_MAC_DINH = 0.0

_RE_KY_TU_CAM_DAU_VAO = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff\ufffe\uffff\u202a-\u202e\u2066-\u2069\u200e\u200f]"
)
_RE_SURROGATE = re.compile(r"[\ud800-\udfff]")


class _LoiThongDiep(ValueError):
    """Ném ra khi kiểu dữ liệu hoặc mã hóa Unicode trên dây không đúng hợp đồng giao thức."""


def _chua_surrogate(obj) -> bool:
    if isinstance(obj, str):
        return bool(_RE_SURROGATE.search(obj))
    if isinstance(obj, list):
        return any(_chua_surrogate(x) for x in obj)
    if isinstance(obj, dict):
        return any(_chua_surrogate(k) or _chua_surrogate(v) for k, v in obj.items())
    return False


def _sach_surrogate_obj(obj):
    """Loại bỏ surrogate cô lập trước khi mã hóa UTF-8 ra stdout để không bao giờ sập worker (R12)."""
    if isinstance(obj, str):
        return _RE_SURROGATE.sub("", obj) if _RE_SURROGATE.search(obj) else obj
    if isinstance(obj, list):
        return [_sach_surrogate_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {_sach_surrogate_obj(k): _sach_surrogate_obj(v) for k, v in obj.items()}
    return obj


class ChanMangError(PermissionError):
    """Ném ra khi audit hook chặn kết nối mạng ra ngoài 127.0.0.1:<cổng llama-server>."""


# ======================================================================================
# 1. Windows Job Object (KILL_ON_JOB_CLOSE) bằng ctypes thuần Win32 (không import Hermes)
# ======================================================================================
_CREATE_NO_WINDOW = 0x08000000
_CREATE_SUSPENDED = 0x00000004
_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000

if os.name == "nt":
    from ctypes import wintypes

    class _BasicLimitInformation(ctypes.Structure):
        _fields_ = [
            ("per_process_user_time", ctypes.c_int64),
            ("per_job_user_time", ctypes.c_int64),
            ("limit_flags", wintypes.DWORD),
            ("minimum_working_set", ctypes.c_size_t),
            ("maximum_working_set", ctypes.c_size_t),
            ("active_process_limit", wintypes.DWORD),
            ("affinity", ctypes.c_size_t),
            ("priority_class", wintypes.DWORD),
            ("scheduling_class", wintypes.DWORD),
        ]

    class _ExtendedLimitInformation(ctypes.Structure):
        _fields_ = [
            ("basic_limits", _BasicLimitInformation),
            ("io_counters", ctypes.c_uint64 * 6),
            ("process_memory_limit", ctypes.c_size_t),
            ("job_memory_limit", ctypes.c_size_t),
            ("peak_process_memory", ctypes.c_size_t),
            ("peak_job_memory", ctypes.c_size_t),
        ]

    class _WindowsJob:
        def __init__(self) -> None:
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
            kernel.CreateJobObjectW.restype = wintypes.HANDLE
            kernel.SetInformationJobObject.argtypes = (
                wintypes.HANDLE,
                ctypes.c_int,
                ctypes.c_void_p,
                wintypes.DWORD,
            )
            kernel.SetInformationJobObject.restype = wintypes.BOOL
            kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
            kernel.AssignProcessToJobObject.restype = wintypes.BOOL
            kernel.GetCurrentProcess.argtypes = ()
            kernel.GetCurrentProcess.restype = wintypes.HANDLE
            kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
            kernel.CloseHandle.restype = wintypes.BOOL
            self._kernel = kernel
            self._handle = kernel.CreateJobObjectW(None, None)
            if not self._handle:
                raise ctypes.WinError(ctypes.get_last_error())
            limits = _ExtendedLimitInformation()
            limits.basic_limits.limit_flags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not kernel.SetInformationJobObject(
                self._handle,
                _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                ctypes.byref(limits),
                ctypes.sizeof(limits),
            ):
                err = ctypes.WinError(ctypes.get_last_error())
                self.close()
                raise err

        def assign_current_process(self) -> None:
            current = self._kernel.GetCurrentProcess()
            if not self._kernel.AssignProcessToJobObject(self._handle, current):
                raise ctypes.WinError(ctypes.get_last_error())

        def attach_and_resume(self, process: subprocess.Popen) -> None:
            handle = int(process._handle)
            if not self._kernel.AssignProcessToJobObject(self._handle, handle):
                raise ctypes.WinError(ctypes.get_last_error())
            resume = ctypes.WinDLL("ntdll").NtResumeProcess
            resume.argtypes = (wintypes.HANDLE,)
            resume.restype = wintypes.LONG
            status = resume(handle)
            if status < 0:
                raise OSError(f"NtResumeProcess: NTSTATUS 0x{status & 0xffffffff:08x}")

        def close(self) -> None:
            if self._handle:
                try:
                    self._kernel.CloseHandle(self._handle)
                finally:
                    self._handle = None
else:
    _WindowsJob = None


_WORKER_SELF_JOB = None


def _gan_job_bao_ve_worker() -> None:
    """Đưa chính tiến trình worker vào Job Object KILL_ON_JOB_CLOSE (Windows 8+ hỗ trợ Job lồng nhau).

    Mọi tiến trình con tạo bằng CreateProcess lập tức kế thừa Job này ở mức nhân Windows ngay khi
    được sinh ra, khép hoàn toàn khe hở giữa CreateProcess(CREATE_SUSPENDED) và AssignProcessToJobObject (G03).
    """
    global _WORKER_SELF_JOB
    if os.name != "nt" or _WindowsJob is None or _WORKER_SELF_JOB is not None:
        return
    job = _WindowsJob()
    try:
        job.assign_current_process()
    except OSError:
        job.close()
        return
    _WORKER_SELF_JOB = job


# ======================================================================================
# 2. Móc kiểm mạng (sys.addaudithook)
# ======================================================================================
_CONG_DUOC_PHEP: list[int | None] = [None]
_HOOK_DA_GAN = False


def gan_audit_hook() -> None:
    """Chặn mọi kết nối/phân giải mạng ngoài đúng 127.0.0.1:<cổng llama-server>."""
    global _HOOK_DA_GAN
    if _HOOK_DA_GAN:
        return

    def _hook(event: str, args: tuple) -> None:
        if event == "socket.connect":
            addr = args[1] if len(args) > 1 else None
            cong = _CONG_DUOC_PHEP[0]
            if not (isinstance(addr, tuple) and len(addr) >= 2 and addr[0] == "127.0.0.1" and cong is not None and addr[1] == cong):
                raise ChanMangError("Chặn kết nối ngoài 127.0.0.1:<cổng llama-server>.")
        elif event == "socket.sendto":
            addr = args[1] if len(args) > 1 else None
            cong = _CONG_DUOC_PHEP[0]
            if not (isinstance(addr, tuple) and len(addr) >= 2 and addr[0] == "127.0.0.1" and cong is not None and addr[1] == cong):
                raise ChanMangError("Chặn gửi gói mạng ngoài phạm vi cục bộ.")
        elif event == "socket.getaddrinfo":
            host = args[0] if len(args) > 0 else None
            port = args[1] if len(args) > 1 else None
            cong = _CONG_DUOC_PHEP[0]
            host_ok = host in ("127.0.0.1", b"127.0.0.1")
            port_ok = port in (0, None, "0") or (cong is not None and str(port) == str(cong))
            if not (host_ok and port_ok):
                raise ChanMangError("Chặn phân giải tên miền ra ngoài.")
        elif event in ("socket.gethostbyname", "socket.gethostbyname_ex", "socket.getnameinfo"):
            raise ChanMangError("Chặn phân giải mạng ra ngoài.")
        elif event == "socket.bind":
            addr = args[1] if len(args) > 1 else None
            if not (isinstance(addr, tuple) and len(addr) >= 2 and addr[0] == "127.0.0.1"):
                raise ChanMangError("Chỉ cho phép bind trên 127.0.0.1.")

    sys.addaudithook(_hook)
    _HOOK_DA_GAN = True


# ======================================================================================
# 3. Tiện ích đường dẫn, ngày tháng, phiên bản gói
# ======================================================================================
_RE_NGAY_VN = re.compile(r"\A(\d{2})/(\d{2})/(\d{4})\Z")
_RE_NGAY_ISO = re.compile(r"\A(\d{4})-(\d{2})-(\d{2})\Z")


def chuyen_ngay_sang_iso(ngay: str, *, chi_ddmmyyyy: bool = False) -> str:
    """Chuyển ngày giao thức (dd/mm/yyyy; hoặc cả YYYY-MM-DD nếu chi_ddmmyyyy=False) sang YYYY-MM-DD."""
    s = (ngay or "").strip()
    m = _RE_NGAY_VN.match(s)
    if m:
        try:
            return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            return ""
    if not chi_ddmmyyyy:
        m = _RE_NGAY_ISO.match(s)
        if m:
            try:
                return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
            except ValueError:
                return ""
    return ""


def _trang_thai_tien_trinh(pid: int, proc: subprocess.Popen | None = None) -> str:
    """Kiểm trạng thái tiến trình ở mức hệ điều hành: 'chet', 'song' hoặc 'khong_ro'.

    Chỉ trả về 'chet' khi hệ điều hành xác nhận tiến trình đã thoát hẳn; lỗi quyền hoặc lỗi truy vấn
    trả về 'khong_ro' để không báo nhả thành công giả (G03 / R11-04).
    """
    if pid <= 0:
        return "chet"
    if proc is not None:
        try:
            if proc.poll() is not None:
                return "chet"
        except Exception:
            pass
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        WAIT_OBJECT_0 = 0
        WAIT_TIMEOUT = 258
        ERROR_INVALID_PARAMETER = 87
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        if hasattr(kernel, "OpenProcess") and hasattr(kernel.OpenProcess, "restype"):
            kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
            kernel.OpenProcess.restype = wintypes.HANDLE
            kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
            kernel.GetExitCodeProcess.restype = wintypes.BOOL
            kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
            kernel.WaitForSingleObject.restype = wintypes.DWORD
            kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
            kernel.CloseHandle.restype = wintypes.BOOL
        if proc is not None and getattr(proc, "_handle", None):
            try:
                w = kernel.WaitForSingleObject(int(proc._handle), 0)
                if w == WAIT_OBJECT_0:
                    return "chet"
                if w == WAIT_TIMEOUT:
                    return "song"
            except Exception:
                pass
        h = kernel.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            err = ctypes.get_last_error()
            return "chet" if err == ERROR_INVALID_PARAMETER else "khong_ro"
        try:
            code = ctypes.c_ulong()
            if not kernel.GetExitCodeProcess(h, ctypes.byref(code)):
                return "khong_ro"
            if code.value != STILL_ACTIVE:
                return "chet"
            w = kernel.WaitForSingleObject(h, 0)
            if w == WAIT_OBJECT_0:
                return "chet"
            if w == WAIT_TIMEOUT:
                return "song"
            return "khong_ro"
        finally:
            kernel.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return "song"
    except ProcessLookupError:
        return "chet"
    except PermissionError:
        return "song"
    except OSError:
        return "khong_ro"


def _tien_trinh_con_song(pid: int, proc: subprocess.Popen | None = None) -> bool:
    return _trang_thai_tien_trinh(pid, proc) != "chet"


def _cho_pid_chet(pid: int, han: float = 2.0, proc: subprocess.Popen | None = None) -> bool:
    het = time.monotonic() + max(0.0, han)
    while time.monotonic() < het:
        if _trang_thai_tien_trinh(pid, proc) == "chet":
            return True
        time.sleep(0.03)
    return _trang_thai_tien_trinh(pid, proc) == "chet"


def _mo_tep_ghi_docx(duong_dan: str, mode: str = "xb"):
    return open(duong_dan, mode)


def chuyen_iso_sang_vn(iso: str) -> str:
    s = (iso or "").strip()
    m = _RE_NGAY_ISO.match(s)
    if not m:
        return s
    try:
        d = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return f"{d.day:02d}/{d.month:02d}/{d.year:04d}"
    except ValueError:
        return s


def doc_phien_ban_goi(goi_dir: Path) -> str:
    bang_ke = goi_dir / "bang-ke.json"
    if bang_ke.is_file():
        try:
            d = json.loads(bang_ke.read_text(encoding="utf-8"))
            pb = d.get("phienBan") or d.get("phienBanGoi") or d.get("version")
            if pb:
                return str(pb)
        except Exception:
            pass
    return goi_dir.name or "dev"


def chon_cong_trong() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def moi_truong_llama(tam_dir: Path) -> dict[str, str]:
    """Dựng môi trường tối giản cho llama-server: loại bỏ LLAMA_ARG_*, HF_*, biến proxy."""
    cam_tien_to = ("LLAMA_ARG_", "HF_", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY")
    env: dict[str, str] = {}
    for k, v in os.environ.items():
        ku = k.upper()
        if any(ku.startswith(p) for p in cam_tien_to):
            continue
        env[k] = v
    env["TEMP"] = str(tam_dir)
    env["TMP"] = str(tam_dir)
    return env


def _khop_alias(du_lieu: dict, alias: str) -> bool:
    ds = du_lieu.get("data")
    if isinstance(ds, list):
        for item in ds:
            if isinstance(item, dict) and item.get("id") == alias:
                return True
    ds2 = du_lieu.get("models")
    if isinstance(ds2, list):
        for item in ds2:
            if isinstance(item, dict) and (item.get("name") == alias or item.get("model") == alias):
                return True
    return False


# ======================================================================================
# 4. Quản lý tiến trình llama-server
# ======================================================================================
class QuanLyLlama:
    """Chủ tiến trình llama-server trong Job Object KILL_ON_JOB_CLOSE."""

    def __init__(
        self,
        goi_dir: Path,
        tam_dir: Path,
        *,
        llama_exe_ghi_de: Path | None = None,
        han_khoi_dong: float = HAN_KHOI_DONG_MAC_DINH,
    ) -> None:
        self.goi_dir = goi_dir
        self.tam_dir = tam_dir
        self.llama_exe_ghi_de = llama_exe_ghi_de
        self.han_khoi_dong = han_khoi_dong
        self.proc: subprocess.Popen | None = None
        self.job = None
        self.cong: int | None = None
        self.khoa: str = ""
        self.alias: str = ""
        self.thiet_bi: str = ""
        self.chat_luong: str = ""
        self._stderr_buf = bytearray()
        self._stderr_khoa = threading.Lock()
        self._khoa_tat = threading.RLock()

    def _duong_dan_tep(self, chat_luong: str) -> tuple[Path, Path, Path]:
        exe = self.llama_exe_ghi_de or (self.goi_dir / "may-chay" / "llama-server.exe")
        ten_mh = "Qwen3-8B-Q6_K.gguf" if chat_luong == "q6" else "Qwen3-8B-Q4_K_M.gguf"
        mo_hinh = self.goi_dir / "mo-hinh" / ten_mh
        lora = self.goi_dir / "mo-hinh" / "vbhc-v1-8b-lora.gguf"
        return exe.resolve(), mo_hinh.resolve(), lora.resolve()

    def dang_chay(self) -> bool:
        return self.proc is not None and self.proc.poll() is None and self.cong is not None

    def _doc_stderr_luong(self, pipe) -> None:
        """Hút stderr của llama-server vào bộ đệm 16 KB trong RAM, không in ra stderr của worker."""
        try:
            while True:
                manh = pipe.read(4096)
                if not manh:
                    break
                with self._stderr_khoa:
                    self._stderr_buf.extend(manh)
                    if len(self._stderr_buf) > 16384:
                        del self._stderr_buf[:len(self._stderr_buf) - 16384]
        except Exception:
            pass
        finally:
            try:
                pipe.close()
            except Exception:
                pass

    def _lay_stderr(self) -> str:
        with self._stderr_khoa:
            return self._stderr_buf.decode("utf-8", errors="replace")

    def _diet_va_cho_tien_trinh(self, proc: subprocess.Popen | None, job) -> bool:
        """Đóng Job Object và chờ tiến trình llama-server chết thật sự ở mức hệ điều hành (G03)."""
        if job is not None:
            try:
                job.close()
            except Exception:
                pass
        if proc is None:
            return True
        pid = proc.pid
        try:
            if proc.poll() is None:
                try:
                    proc.wait(timeout=1.5)
                except subprocess.TimeoutExpired:
                    try:
                        proc.terminate()
                    except OSError:
                        pass
                    try:
                        proc.wait(timeout=1.0)
                    except subprocess.TimeoutExpired:
                        try:
                            proc.kill()
                        except OSError:
                            pass
                        try:
                            proc.wait(timeout=2.0)
                        except subprocess.TimeoutExpired:
                            pass
        except Exception:
            pass
        return _cho_pid_chet(pid, han=2.0, proc=proc)

    def tat(self) -> bool:
        with self._khoa_tat:
            _CONG_DUOC_PHEP[0] = None
            self.cong = None
            self.khoa = ""
            self.alias = ""
            self.thiet_bi = ""
            self.chat_luong = ""
            proc = self.proc
            job = self.job
            if proc is None and job is None:
                return True
            da_nha = self._diet_va_cho_tien_trinh(proc, job)
            if da_nha:
                self.proc = None
                self.job = None
                return True
            # Giữ nguyên proc/job khi chưa xác nhận tiến trình chết để lần gọi sau không báo da_tat giả (G03).
            return False

    def _khoi_chay_mot_lan(
        self,
        exe: Path,
        mo_hinh: Path,
        lora: Path,
        ngl: int,
        co_thoat: threading.Event,
        may_llama_mod,
        ma_mod,
    ) -> tuple[bool, str, int | None]:
        """Khởi chạy llama-server với mức ngl cho trước, chờ /v1/models khớp alias trong han_khoi_dong giây."""
        dang_gpu = ngl > 0
        for lan_thu in range(SO_LAN_THU_CONG):
            if co_thoat.is_set():
                return False, "may.thoat_som", None
            cong = chon_cong_trong()
            khoa = secrets.token_hex(32)
            alias = f"vbhc-{secrets.token_hex(12)}"
            tham_so = [
                "-m", str(mo_hinh),
                "--lora", str(lora),
                "--host", "127.0.0.1",
                "--port", str(cong),
                "--api-key", khoa,
                "--alias", alias,
                "--no-webui",
                "-c", "8192",
                "-np", "1",
                "-ngl", str(ngl),
                "--cache-ram", "0",
            ]
            if exe.suffix.lower() == ".py":
                lenh = [sys.executable, "-I", "-S", "-X", "utf8", str(exe)] + tham_so
            else:
                lenh = [str(exe)] + tham_so

            with self._stderr_khoa:
                self._stderr_buf.clear()

            job = _WindowsJob() if _WindowsJob is not None else None
            proc = None
            try:
                os.makedirs(self.tam_dir, exist_ok=True)
                flags = (_CREATE_NO_WINDOW | _CREATE_SUSPENDED) if job is not None else 0
                proc = subprocess.Popen(
                    lenh,
                    cwd=str(exe.parent),
                    env=moi_truong_llama(self.tam_dir),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    creationflags=flags,
                    start_new_session=(job is None),
                )
                if job is not None:
                    job.attach_and_resume(proc)
            except FileNotFoundError:
                da_nha = self._diet_va_cho_tien_trinh(proc, job)
                if not da_nha and proc is not None:
                    with self._khoa_tat:
                        self.proc = proc
                        self.job = job
                return False, "may.thieu_tep", None
            except OSError as e:
                da_nha = self._diet_va_cho_tien_trinh(proc, job)
                if not da_nha and proc is not None:
                    with self._khoa_tat:
                        self.proc = proc
                        self.job = job
                winerr = getattr(e, "winerror", None)
                if winerr in (2, 3, 5, 225, 193):
                    return False, "may.thieu_tep", winerr
                return False, "may.thoat_som", winerr
            except BaseException:
                da_nha = self._diet_va_cho_tien_trinh(proc, job)
                if not da_nha and proc is not None:
                    with self._khoa_tat:
                        self.proc = proc
                        self.job = job
                raise

            with self._khoa_tat:
                if co_thoat.is_set():
                    da_nha = self._diet_va_cho_tien_trinh(proc, job)
                    if not da_nha:
                        self.proc = proc
                        self.job = job
                    return False, "may.thoat_som", None
                self.proc = proc
                self.job = job
                self.cong = cong
                self.khoa = khoa
                self.alias = alias
                _CONG_DUOC_PHEP[0] = cong

            if proc.stderr is not None:
                threading.Thread(target=self._doc_stderr_luong, args=(proc.stderr,), daemon=True).start()

            het_han = time.monotonic() + self.han_khoi_dong
            co_khong_dung = threading.Event()
            trung_cong = False

            while time.monotonic() < het_han:
                if co_thoat.is_set():
                    self.tat()
                    return False, "may.thoat_som", None
                rc = proc.poll()
                if rc is not None:
                    time.sleep(0.05)
                    err_txt = self._lay_stderr()
                    if not self.tat():
                        return False, "may.thoat_som", rc
                    low = err_txt.lower()
                    if lan_thu + 1 < SO_LAN_THU_CONG and any(k in low for k in ("address already in use", "failed to bind", "bind failed", "cannot bind")):
                        trung_cong = True
                        break
                    ma_loi = ma_mod.phan_loai_loi_may(rc, err_txt, dang_gpu=dang_gpu)
                    return False, ma_loi, rc

                phien = may_llama_mod._PhienHttp(
                    "127.0.0.1",
                    cong,
                    co_khong_dung,
                    han_socket=0.25,
                    han_ket_noi=0.25,
                )
                try:
                    phien.ket_noi()
                    phien.gui_yeu_cau("GET", "/v1/models", khoa, None, han_tieu_de=0.5)
                    if phien.status == 200:
                        noi = phien.doc_het(gioi_han=65536, han_tong=0.5)
                        d = json.loads(noi)
                        if _khop_alias(d, alias) and proc.poll() is None:
                            return True, "", None
                except Exception:
                    pass
                finally:
                    phien.dong()
                time.sleep(0.1)

            if trung_cong:
                continue

            # Hết hạn 60 giây
            self.tat()
            return False, "may.qua_han_khoi_dong", None

        return False, "may.thoat_som", None

    def khoi_dong(
        self,
        chat_luong: str,
        uu_tien_cpu: bool,
        co_thoat: threading.Event,
        may_llama_mod,
        ma_mod,
        gui_trang_thai,
    ) -> tuple[bool, str]:
        """Khởi động llama-server (thử GPU -ngl 99 rồi lùi CPU -ngl 0 khi lỗi GPU)."""
        cl = "q6" if chat_luong == "q6" else "q4"
        if self.dang_chay() and self.chat_luong == cl and (not uu_tien_cpu or self.thiet_bi == "cpu"):
            gui_trang_thai("san_sang", self.thiet_bi)
            return True, ""

        if self.proc is not None or self.job is not None:
            if not self.tat():
                tb = "cpu" if uu_tien_cpu else "gpu"
                gui_trang_thai("loi", tb, ma="may.thoat_som")
                return False, "may.thoat_som"

        exe, mo_hinh, lora = self._duong_dan_tep(cl)
        if not exe.is_file() or not mo_hinh.is_file() or not lora.is_file():
            tb = "cpu" if uu_tien_cpu else "gpu"
            gui_trang_thai("loi", tb, ma="may.thieu_tep")
            return False, "may.thieu_tep"

        if uu_tien_cpu:
            gui_trang_thai("dang_nap", "cpu")
            ok, ma_loi, _ = self._khoi_chay_mot_lan(exe, mo_hinh, lora, 0, co_thoat, may_llama_mod, ma_mod)
            if ok:
                self.thiet_bi = "cpu"
                self.chat_luong = cl
                gui_trang_thai("san_sang", "cpu")
                return True, ""
            gui_trang_thai("loi", "cpu", ma=ma_loi)
            return False, ma_loi

        # Thử GPU trước (-ngl 99)
        gui_trang_thai("dang_nap", "gpu")
        ok, ma_loi, _ = self._khoi_chay_mot_lan(exe, mo_hinh, lora, 99, co_thoat, may_llama_mod, ma_mod)
        if ok:
            self.thiet_bi = "gpu"
            self.chat_luong = cl
            gui_trang_thai("san_sang", "gpu")
            return True, ""

        # Không lùi CPU nếu thiếu tệp, tệp mô hình hỏng, đang thoát hoặc tiến trình cũ chưa nhả (G03)
        if ma_loi in ("may.thieu_tep", "may.khong_mo_duoc_mo_hinh") or co_thoat.is_set() or self.proc is not None:
            gui_trang_thai("loi", "gpu", ma=ma_loi)
            return False, ma_loi

        # Lùi sang CPU (-ngl 0), hạn chờ 60 giây riêng
        gui_trang_thai("dang_nap", "cpu")
        ok_cpu, ma_loi_cpu, _ = self._khoi_chay_mot_lan(exe, mo_hinh, lora, 0, co_thoat, may_llama_mod, ma_mod)
        if ok_cpu:
            self.thiet_bi = "cpu"
            self.chat_luong = cl
            gui_trang_thai("san_sang", "cpu")
            return True, ""

        gui_trang_thai("loi", "cpu", ma=ma_loi_cpu)
        return False, ma_loi_cpu


# ======================================================================================
# 5. Worker chính theo giao thức JSON từng dòng
# ======================================================================================
class WorkerVBHC:
    def __init__(
        self,
        goi_dir: Path,
        tam_dir: Path,
        vbhc_goc: Path,
        loi_mod,
        may_llama_mod,
        kiem_lai_mod,
        khoi_mod,
        ma_mod,
        xuat_docx_mod,
        *,
        than_mod=None,
        khung_mod=None,
        lora_mac_dinh: float = LORA_SCALE_MAC_DINH,
        llama_exe_ghi_de: Path | None = None,
        han_khoi_dong: float = HAN_KHOI_DONG_MAC_DINH,
        han_khong_tien_trien: float | None = None,
    ) -> None:
        self.goi_dir = goi_dir
        self.tam_dir = tam_dir
        self.vbhc_goc = vbhc_goc
        self.loi = loi_mod
        self.may_llama = may_llama_mod
        self.kiem_lai = kiem_lai_mod
        self.khoi = khoi_mod
        self.ma = ma_mod
        self.xuat_docx = xuat_docx_mod
        if than_mod is None:
            import than as _than
            than_mod = _than
        if khung_mod is None:
            import khung as _khung
            khung_mod = _khung
        self.than = than_mod
        self.khung = khung_mod
        self.lora_mac_dinh = float(lora_mac_dinh)

        MayLlama = may_llama_mod.tao_lop(loi_mod)
        han_stream = (
            han_khong_tien_trien
            if han_khong_tien_trien is not None
            else getattr(may_llama_mod, "HAN_KHONG_TIEN_TRIEN", 120.0)
        )
        self.may = MayLlama(cong=0, khoa="", may_chu="127.0.0.1", han_khong_tien_trien=han_stream)
        self.quan_ly_llama = QuanLyLlama(
            goi_dir,
            tam_dir,
            llama_exe_ghi_de=llama_exe_ghi_de,
            han_khoi_dong=han_khoi_dong,
        )

        self._khoa_xuat = threading.Lock()
        self._khoa_viec = threading.Lock()
        self._job_hien_tai: str | None = None
        self._tap_dung: set[str] = set()
        self._seq_theo_viec: dict[str, int] = {}
        self._co_thoat = threading.Event()
        self._hang_viec: queue.Queue[dict | None] = queue.Queue()

    def _gui(self, thong_diep: dict) -> None:
        thong_diep = _sach_surrogate_obj({"giaoThuc": GIAO_THUC, **thong_diep})
        chuoi = json.dumps(thong_diep, ensure_ascii=False, separators=(",", ":"))
        raw = (chuoi + "\n").encode("utf-8")
        if len(raw) > GIOI_HAN_DONG_BYTE:
            job_id = thong_diep.get("jobId")
            du_phong = {"giaoThuc": GIAO_THUC, "loai": "loi", "ma": "worker.thong_diep_khong_hop_le", "thamSo": {}}
            if job_id is not None:
                du_phong["jobId"] = job_id
                du_phong["seq"] = self._tang_seq(job_id)
            raw = (json.dumps(du_phong, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        with self._khoa_xuat:
            try:
                sys.stdout.buffer.write(raw)
                sys.stdout.buffer.flush()
            except (BrokenPipeError, OSError):
                pass

    def _tang_seq(self, job_id: str) -> int:
        s = self._seq_theo_viec.get(job_id, 0) + 1
        self._seq_theo_viec[job_id] = s
        return s

    def _gui_viec(self, job_id: str, loai: str, **truong) -> None:
        self._gui({"loai": loai, "jobId": job_id, "seq": self._tang_seq(job_id), **truong})

    def _gui_trang_thai_may(self, trang_thai: str, thiet_bi: str = "", ma: str = "") -> None:
        td: dict = {"loai": "may_trang_thai", "trangThai": trang_thai}
        if thiet_bi:
            td["thietBi"] = thiet_bi
        if ma:
            td["ma"] = ma
        self._gui(td)

    def _luong_doc_stdin(self) -> None:
        """Luồng riêng đọc từng dòng JSON từ stdin; xử lý `dung`, `thoat` và EOF ngay lập tức."""
        buf = sys.stdin.buffer
        while not self._co_thoat.is_set():
            try:
                raw = buf.readline(GIOI_HAN_DONG_BYTE + 1)
            except Exception:
                break
            if not raw:
                # stdin đóng (EOF) -> tắt llama-server ngay không chờ mã đồng bộ trên luồng chính (N05)
                self._co_thoat.set()
                self.may.dung()
                self._hang_viec.put(None)
                self.quan_ly_llama.tat()
                return
            if len(raw) > GIOI_HAN_DONG_BYTE:
                # Đọc bỏ phần còn lại của dòng quá khổ
                while raw and not raw.endswith(b"\n"):
                    raw = buf.readline(65536)
                self._gui({"loai": "loi", "ma": "worker.thong_diep_khong_hop_le", "thamSo": {}})
                continue
            dong = raw.decode("utf-8", errors="replace").strip()
            if not dong:
                continue
            try:
                td = json.loads(dong)
            except Exception:
                self._gui({"loai": "loi", "ma": "worker.thong_diep_khong_hop_le", "thamSo": {}})
                continue
            if not isinstance(td, dict) or td.get("giaoThuc") != GIAO_THUC or not isinstance(td.get("loai"), str) or _chua_surrogate(td):
                job_id = td.get("jobId") if isinstance(td, dict) and isinstance(td.get("jobId"), str) and not _chua_surrogate(td.get("jobId")) else None
                if job_id:
                    self._gui_viec(job_id, "loi", ma="worker.thong_diep_khong_hop_le", thamSo={})
                else:
                    self._gui({"loai": "loi", "ma": "worker.thong_diep_khong_hop_le", "thamSo": {}})
                continue

            loai = td["loai"]
            if loai == "dung":
                job_id = str(td.get("jobId") or "")
                if job_id:
                    with self._khoa_viec:
                        self._tap_dung.add(job_id)
                        if self._job_hien_tai == job_id:
                            self.may.dung()
                continue
            if loai == "thoat":
                self._co_thoat.set()
                with self._khoa_viec:
                    self.may.dung()
                self._hang_viec.put(None)
                self.quan_ly_llama.tat()
                return
            self._hang_viec.put(td)

    def _da_bi_dung(self, job_id: str) -> bool:
        if self._co_thoat.is_set() or self.may.co_dung.is_set():
            return True
        with self._khoa_viec:
            return job_id in self._tap_dung

    def _kiem_dung(self, job_id: str, toan_van: str = "") -> None:
        if self._da_bi_dung(job_id):
            raise self.may_llama.DaDung(toan_van)

    def _bat_dau_viec(self, job_id: str) -> bool:
        with self._khoa_viec:
            if self._co_thoat.is_set() or job_id in self._tap_dung:
                self._tap_dung.discard(job_id)
                if not self._co_thoat.is_set():
                    self._gui_viec(job_id, "da_dung", toanVan="")
                return False
            self._job_hien_tai = job_id
            self.may.xoa_co_dung()
            return True

    def _ket_thuc_viec(self, job_id: str) -> None:
        with self._khoa_viec:
            if self._job_hien_tai == job_id:
                self._job_hien_tai = None
            self._tap_dung.discard(job_id)
        self._seq_theo_viec.pop(job_id, None)

    def _xu_ly_khoi_dong(self, td: dict) -> None:
        chat_luong = str(td.get("chatLuong") or "q4").lower()
        uu_tien_cpu = bool(td.get("uuTienCpu", False))
        ok, _ = self.quan_ly_llama.khoi_dong(
            chat_luong,
            uu_tien_cpu,
            self._co_thoat,
            self.may_llama,
            self.ma,
            self._gui_trang_thai_may,
        )
        if ok and self.quan_ly_llama.cong is not None:
            self.may.cong = self.quan_ly_llama.cong
            self.may.khoa = self.quan_ly_llama.khoa

    def _xu_ly_tat_may(self) -> None:
        da_chet = self.quan_ly_llama.tat()
        self.may.cong = 0
        self.may.khoa = ""
        if da_chet:
            self._gui_trang_thai_may("da_tat")
        else:
            self._gui_trang_thai_may("loi", ma="may.thoat_som")

    def _xu_ly_soan(self, td: dict) -> None:
        job_id = str(td.get("jobId") or "")
        if not job_id:
            self._gui({"loai": "loi", "ma": "worker.thong_diep_khong_hop_le", "thamSo": {}})
            return
        if "giaoThuc" in td and td.get("giaoThuc") != GIAO_THUC:
            self._gui_viec(job_id, "loi", ma="worker.thong_diep_khong_hop_le", thamSo={})
            return
        if not self._bat_dau_viec(job_id):
            return
        toan_van_cuoi = [""]
        truong_khung: dict | None = None
        try:
            def _lay_chuoi(khoa: str, *, toi_da: int | None = None, cho_xuong_dong: bool = False) -> str:
                val = td.get(khoa)
                if val is None:
                    return ""
                if not isinstance(val, str):
                    raise _LoiThongDiep(f"Trường {khoa} phải là chuỗi.")
                if _RE_KY_TU_CAM_DAU_VAO.search(val):
                    raise self.loi.TuChoi("Đầu vào chứa ký tự điều khiển hoặc Unicode không hợp lệ.")
                s = val.replace("\r\n", "\n").replace("\r", "\n")
                if cho_xuong_dong:
                    s = re.sub(r"[ \t]+", " ", s).strip()
                else:
                    s = re.sub(r"\s+", " ", s).strip()
                if toi_da is not None and len(s) > toi_da:
                    raise self.loi.TuChoi(f"Trường {khoa} vượt quá giới hạn {toi_da} ký tự.")
                return s

            def _lay_mang(khoa: str, *, toi_da_muc: int, toi_da_chuoi: int = MUC_CHUOI_TOI_DA) -> list[str]:
                val = td.get(khoa)
                if val is None:
                    return []
                if not isinstance(val, list):
                    raise _LoiThongDiep(f"Trường {khoa} phải là mảng chuỗi.")
                ket: list[str] = []
                for x in val:
                    if not isinstance(x, str):
                        raise _LoiThongDiep(f"Phần tử trong {khoa} phải là chuỗi.")
                    if _RE_KY_TU_CAM_DAU_VAO.search(x):
                        raise self.loi.TuChoi("Đầu vào chứa ký tự điều khiển hoặc Unicode không hợp lệ.")
                    g = re.sub(r"\s+", " ", x).strip()
                    if len(g) > toi_da_chuoi:
                        raise self.loi.TuChoi(f"Mục trong {khoa} vượt quá giới hạn {toi_da_chuoi} ký tự.")
                    if g:
                        ket.append(g)
                if len(ket) > toi_da_muc:
                    raise self.loi.TuChoi(f"Số mục trong {khoa} vượt quá giới hạn {toi_da_muc}.")
                return ket

            loai_vb = _lay_chuoi("loaiVanBan", toi_da=100)
            co_quan = _lay_chuoi("coQuan", toi_da=CO_QUAN_TOI_DA, cho_xuong_dong=True)
            co_quan_chu_quan = _lay_chuoi("coQuanChuQuan", toi_da=CO_QUAN_TOI_DA)
            so_ky_hieu = _lay_chuoi("soKyHieu", toi_da=SO_KY_HIEU_TOI_DA)
            ngay_goc = _lay_chuoi("ngay", toi_da=40)
            trich_yeu = _lay_chuoi("trichYeu", toi_da=TRICH_YEU_TOI_DA)
            dia_danh = _lay_chuoi("diaDanh", toi_da=DIA_DANH_TOI_DA)
            noi_dung_chinh = _lay_chuoi("noiDungChinh", cho_xuong_dong=True)
            dieu_thi_hanh = _lay_chuoi("dieuThiHanh", cho_xuong_dong=True)
            don_vi_luu = _lay_chuoi("donViLuu", toi_da=DON_VI_LUU_TOI_DA)
            nguoi_ky = _lay_chuoi("nguoiKy", toi_da=NGUOI_KY_TOI_DA)

            kinh_gui = _lay_mang("kinhGui", toi_da_muc=KINH_GUI_TOI_DA_MUC)
            can_cu = _lay_mang("canCu", toi_da_muc=CAN_CU_TOI_DA_MUC)
            noi_nhan = _lay_mang("noiNhan", toi_da_muc=NOI_NHAN_TOI_DA_MUC)
            chuc_vu_ky = _lay_mang("chucVuKy", toi_da_muc=CHUC_VU_KY_TOI_DA_MUC, toi_da_chuoi=150)

            if not ngay_goc:
                raise self.loi.TuChoi('Thiếu trường "Ngày ban hành".')
            ngay_iso = chuyen_ngay_sang_iso(ngay_goc, chi_ddmmyyyy=True)
            if not ngay_iso:
                raise self.loi.TuChoi(f'Ngày "{ngay_goc}" phải ở dạng dd/mm/yyyy.')

            # Kiểm 5 trường cơ bản trước khi cần llama-server để từ chối loại ngoài phạm vi ngay
            truong_5, canh_bao_tho = self.loi.kiem_dau_vao(loai_vb, co_quan, so_ky_hieu, ngay_iso, trich_yeu)

            if not dia_danh:
                raise self.loi.TuChoi('Thiếu trường "Địa danh".')
            if loai_vb in ("Công văn", "Công điện") and not kinh_gui:
                raise self.loi.TuChoi('Thiếu trường "Kính gửi".')
            if loai_vb == "Quyết định (cá biệt)" and not can_cu:
                raise self.loi.TuChoi('Thiếu trường "Căn cứ".')
            if loai_vb == "Quyết định (cá biệt)" and not self.khung.lam_sach_dieu_thi_hanh(dieu_thi_hanh):
                raise self.loi.TuChoi('Thiếu trường "Điều thi hành".')
            if loai_vb == "Quyết định (cá biệt)" and len(dieu_thi_hanh) > DIEU_THI_HANH_TOI_DA:
                raise self.loi.TuChoi(f"Điều thi hành dài quá {DIEU_THI_HANH_TOI_DA} ký tự.")
            if not noi_dung_chinh:
                raise self.loi.TuChoi('Thiếu trường "Nội dung chính".')
            if len(noi_dung_chinh) < NOI_DUNG_CHINH_TOI_THIEU:
                raise self.loi.TuChoi(f"Nội dung chính ngắn dưới {NOI_DUNG_CHINH_TOI_THIEU} ký tự.")
            if len(noi_dung_chinh) > NOI_DUNG_CHINH_TOI_DA:
                raise self.loi.TuChoi(f"Nội dung chính dài quá {NOI_DUNG_CHINH_TOI_DA} ký tự.")
            if not chuc_vu_ky:
                raise self.loi.TuChoi('Thiếu trường "Chức vụ ký".')

            self._kiem_dung(job_id)

            if not self.quan_ly_llama.dang_chay():
                self._gui_viec(job_id, "loi", ma="may.chua_khoi_dong", thamSo={})
                return

            truong_khung = {
                "loaiVanBan": truong_5[0],
                # Giữ nguyên xuống dòng trong coQuan nếu người dùng nhập cơ quan chủ quản theo dòng (R15 KT2)
                "coQuan": co_quan if "\n" in co_quan else truong_5[1],
                "coQuanChuQuan": co_quan_chu_quan,
                "soKyHieu": truong_5[2],
                "ngay": ngay_goc,
                "diaDanh": dia_danh,
                "trichYeu": truong_5[4],
                "kinhGui": kinh_gui,
                "canCu": can_cu,
                "noiDungChinh": noi_dung_chinh,
                "dieuThiHanh": dieu_thi_hanh,
                "noiNhan": noi_nhan,
                "donViLuu": don_vi_luu,
                "chucVuKy": chuc_vu_ky,
                "nguoiKy": nguoi_ky,
            }

            # Mục 8 điểm 1: luôn tắt bộ tinh chỉnh (scale 0) khi soạn; lệnh trích giữ như cũ.
            lora_scale = 0.0

            def tien_do(s: str) -> None:
                toan_van_cuoi[0] = s
                if not self._da_bi_dung(job_id):
                    self._gui_viec(job_id, "chu", toanVan=s)

            def goi_sinh(prompt: str, schema: dict, scale: float | None, tien_do=None):
                self._kiem_dung(job_id, toan_van_cuoi[0])
                try:
                    return self.may.sinh_json(
                        self.than.HE_SOAN_THAN,
                        prompt,
                        schema,
                        max_tokens=1600,
                        lora_scale=scale,
                        tien_do=tien_do,
                    )
                except self.may_llama.LoiPhanHoiStream:
                    # R08: SSE JSON hỏng hoặc EOF sớm đi qua nhánh sinh lại -> dự phòng nguyên văn
                    return "", {"giay_chu_dau": None, "giay_xong": 0.0, "loi_stream": True}

            kq_khung = self.than.soan_theo_khung(
                truong_khung,
                goi_sinh,
                lora_scale=lora_scale,
                tien_do=tien_do,
            )
            ban_nhap_sinh = str(kq_khung.get("vanBan") or toan_van_cuoi[0])
            # R09: cập nhật bản hoàn chỉnh mới nhất trước pha hậu kiểm để Dừng không trả bản stream cũ
            toan_van_cuoi[0] = ban_nhap_sinh
            # Kiểm cờ dừng ở ranh giới trước pha hậu kiểm (N05)
            self._kiem_dung(job_id, ban_nhap_sinh)

            # Chạy bộ kiểm cũ (viện dẫn, bộ máy, thời điểm, thể thức) trên toàn văn
            kq_kiem = self.kiem_lai.kiem_lai(
                self.loi,
                self.may,
                ban_nhap_sinh,
                goc=self.vbhc_goc,
                kiem_dung=lambda: self._kiem_dung(job_id, ban_nhap_sinh),
            )
            ds_kiem = list(kq_kiem["kiem"]) + list(kq_khung.get("kiemThan") or [])

            # Bỏ canh_bao.ty_le_sach_2026 khỏi luồng soạn (mục 5 thiết kế)
            canh_bao = [
                cb_item
                for cb_item in (self.ma.ma_canh_bao(c, td) for c in canh_bao_tho)
                if cb_item.get("ma") != "canh_bao.ty_le_sach_2026"
            ]
            if kq_khung.get("cachViet") == "nguyen_van":
                canh_bao.append({"ma": "canh_bao.dung_nguyen_van", "thamSo": {}})

            # R09 / N05: chốt nguyên tử ranh giới Dừng/hoàn tất ngay trước khi gửi ket_qua_soan
            with self._khoa_viec:
                if self._co_thoat.is_set() or self.may.co_dung.is_set() or job_id in self._tap_dung:
                    raise self.may_llama.DaDung(ban_nhap_sinh)
                if self._job_hien_tai == job_id:
                    self._job_hien_tai = None
                self._tap_dung.discard(job_id)

            self._gui_viec(
                job_id,
                "ket_qua_soan",
                vanBan=ban_nhap_sinh,
                cachViet=kq_khung["cachViet"],
                kiem=ds_kiem,
                mocDuLieu=kq_kiem["mocDuLieu"],
                canhBao=canh_bao,
            )
        except self.may_llama.DaDung as e:
            if not self._co_thoat.is_set():
                # R09: ưu tiên e.toan_van mới nhất (đã dựng khung hoặc đang stream) thay vì ảnh chụp stream cũ
                van = ""
                if e.toan_van:
                    if truong_khung is not None and e.toan_van.lstrip().startswith("{"):
                        than_do = self.than.doc_json_do(e.toan_van, truong_khung["loaiVanBan"])
                        van = self.khung.dung_van_ban(truong_khung, than_do, dang_sinh=True)
                    else:
                        van = e.toan_van
                if not van:
                    van = toan_van_cuoi[0]
                self._gui_viec(job_id, "da_dung", toanVan=van)
        except _LoiThongDiep:
            self._gui_viec(job_id, "loi", ma="worker.thong_diep_khong_hop_le", thamSo={})
        except self.loi.TuChoi as e:
            ma_tc, tham_so = self.ma.ma_tu_choi(str(e), td)
            self._gui_viec(job_id, "tu_choi", ma=ma_tc, thamSo=tham_so)
        except ChanMangError:
            self._gui_viec(job_id, "loi", ma="worker.chan_mang", thamSo={})
        except self.may_llama.QuaHanStream:
            self._gui_viec(job_id, "loi", ma="may.qua_han_phan_hoi", thamSo={})
        except (ConnectionError, TimeoutError, OSError):
            self._gui_viec(job_id, "loi", ma="may.loi_ket_noi", thamSo={})
        except RuntimeError:
            self._gui_viec(job_id, "loi", ma="may.loi_phan_hoi", thamSo={})
        except Exception as e:
            self._gui_viec(job_id, "loi", ma="worker.loi_noi_bo", thamSo={"lop": type(e).__name__})
        finally:
            self._ket_thuc_viec(job_id)

    def _xu_ly_trich(self, td: dict) -> None:
        job_id = str(td.get("jobId") or "")
        if not job_id:
            self._gui({"loai": "loi", "ma": "worker.thong_diep_khong_hop_le", "thamSo": {}})
            return
        if not self._bat_dau_viec(job_id):
            return
        try:
            van_ban = str(td.get("vanBan") or "")
            if not van_ban.strip():
                raise self.loi.TuChoi("Văn bản rỗng.")
            if len(van_ban) > 200_000:
                raise self.loi.TuChoi("Văn bản quá dài (trên 200.000 ký tự).")
            if not self.quan_ly_llama.dang_chay():
                self._gui_viec(job_id, "loi", ma="may.chua_khoi_dong", thamSo={})
                return

            self._kiem_dung(job_id)
            kq = self.may.trich_thong_tin(van_ban)
            self._kiem_dung(job_id)
            tr = kq.get("truong")
            if not isinstance(tr, dict):
                self._gui_viec(job_id, "loi", ma="trich.khong_du_truong", thamSo={})
                return

            co_quan = ""
            dau_k = self.khoi.tach_dau(van_ban)
            if dau_k and dau_k.get("cq"):
                co_quan = " ".join(x["chu"] for x in dau_k["cq"])
            if not co_quan:
                pd = self.loi.tach_phan_dau(van_ban)
                if pd and pd.get("co_quan"):
                    co_quan = " ".join(pd["co_quan"])
            if not co_quan:
                # Dự phòng cho văn bản một cột đặt tên cơ quan ở 1–2 dòng ngay trên Quốc hiệu
                dong_dau = van_ban.split("\n")[:8]
                idx_qh = next((i for i, d in enumerate(dong_dau) if self.khoi.RE_QH.search(d)), -1)
                if idx_qh > 0:
                    cq_dong = [d.strip() for d in dong_dau[:idx_qh] if d.strip() and self.khoi.hoa_het(d.strip())]
                    if 1 <= len(cq_dong) <= 3:
                        co_quan = " ".join(cq_dong)
            truong_chuan = {
                "loai": str(tr.get("loai_van_ban") or ""),
                "coQuan": co_quan,
                "soKyHieu": str(tr.get("so_ky_hieu") or ""),
                "ngay": chuyen_iso_sang_vn(str(tr.get("ngay_ban_hanh") or "")),
                "trichYeu": str(tr.get("trich_yeu") or ""),
            }
            self._kiem_dung(job_id)
            self._gui_viec(job_id, "ket_qua_trich", truong=truong_chuan)
        except self.may_llama.DaDung:
            if not self._co_thoat.is_set():
                self._gui_viec(job_id, "da_dung", toanVan="")
        except self.loi.TuChoi as e:
            ma_tc, tham_so = self.ma.ma_tu_choi(str(e), td)
            self._gui_viec(job_id, "tu_choi", ma=ma_tc, thamSo=tham_so)
        except ChanMangError:
            self._gui_viec(job_id, "loi", ma="worker.chan_mang", thamSo={})
        except self.may_llama.QuaHanStream:
            self._gui_viec(job_id, "loi", ma="may.qua_han_phan_hoi", thamSo={})
        except (ConnectionError, TimeoutError, OSError):
            self._gui_viec(job_id, "loi", ma="may.loi_ket_noi", thamSo={})
        except RuntimeError:
            self._gui_viec(job_id, "loi", ma="may.loi_phan_hoi", thamSo={})
        except Exception as e:
            self._gui_viec(job_id, "loi", ma="worker.loi_noi_bo", thamSo={"lop": type(e).__name__})
        finally:
            self._ket_thuc_viec(job_id)

    def _xu_ly_kiem_lai(self, td: dict) -> None:
        job_id = str(td.get("jobId") or "")
        if not job_id:
            self._gui({"loai": "loi", "ma": "worker.thong_diep_khong_hop_le", "thamSo": {}})
            return
        if not self._bat_dau_viec(job_id):
            return
        try:
            self._kiem_dung(job_id)
            van_ban = str(td.get("vanBan") or "")
            kq = self.kiem_lai.kiem_lai(
                self.loi,
                self.may,
                van_ban,
                goc=self.vbhc_goc,
                kiem_dung=lambda: self._kiem_dung(job_id),
            )
            self._kiem_dung(job_id)
            self._gui_viec(job_id, "ket_qua_kiem", kiem=kq["kiem"], mocDuLieu=kq["mocDuLieu"])
        except self.may_llama.DaDung:
            if not self._co_thoat.is_set():
                self._gui_viec(job_id, "da_dung", toanVan="")
        except self.loi.TuChoi as e:
            ma_tc, tham_so = self.ma.ma_tu_choi(str(e), td)
            self._gui_viec(job_id, "tu_choi", ma=ma_tc, thamSo=tham_so)
        except Exception as e:
            self._gui_viec(job_id, "loi", ma="worker.loi_noi_bo", thamSo={"lop": type(e).__name__})
        finally:
            self._ket_thuc_viec(job_id)

    def _xu_ly_xuat_docx(self, td: dict) -> None:
        job_id = str(td.get("jobId") or "")
        if not job_id:
            self._gui({"loai": "loi", "ma": "worker.thong_diep_khong_hop_le", "thamSo": {}})
            return
        if not self._bat_dau_viec(job_id):
            return
        try:
            self._kiem_dung(job_id)
            van_ban = str(td.get("vanBan") or "")
            duong_dan = str(td.get("duongDan") or "")
            if not van_ban.strip():
                raise self.loi.TuChoi("Văn bản rỗng.")
            if not duong_dan or not os.path.isabs(duong_dan):
                self._gui_viec(job_id, "loi", ma="xuat.loi_ghi_tep", thamSo={})
                return

            ds_khoi = self.khoi.khoi_docx(van_ban)
            self._kiem_dung(job_id)
            if not self.xuat_docx.kiem_khoi(ds_khoi):
                self._gui_viec(job_id, "loi", ma="xuat.cay_khoi_khong_hop_le", thamSo={})
                return
            them = "".join(str(b.get("khan", "")) for b in ds_khoi if isinstance(b, dict))
            if not self.xuat_docx.khop_nguon(ds_khoi, van_ban, them):
                self._gui_viec(job_id, "loi", ma="xuat.lech_chu", thamSo={})
                return
            self._kiem_dung(job_id)

            docx_bytes = self.xuat_docx.tao_khoi(ds_khoi)
            # Kiểm cờ dừng và ghi vào tệp tạm theo từng khối để có thể huỷ ngay giữa lúc ghi đĩa (N05)
            self._kiem_dung(job_id)
            thu_muc_dich = os.path.dirname(duong_dan)
            tam_tep = os.path.join(thu_muc_dich, f".vbhc-tmp-{secrets.token_hex(8)}.docx")
            try:
                with _mo_tep_ghi_docx(tam_tep, "xb") as f:
                    buoc = 32768
                    for vi_tri in range(0, len(docx_bytes), buoc):
                        self._kiem_dung(job_id)
                        f.write(docx_bytes[vi_tri:vi_tri + buoc])
                    f.flush()
                self._kiem_dung(job_id)

                # Chốt nguyên tử ranh giới huỷ/hoàn tất dưới _khoa_viec (N05):
                # hoặc huỷ sạch (không có tệp đích, trả da_dung), hoặc công bố xong (trả da_xuat).
                with self._khoa_viec:
                    if self._co_thoat.is_set() or self.may.co_dung.is_set() or job_id in self._tap_dung:
                        raise self.may_llama.DaDung("")
                    try:
                        os.link(tam_tep, duong_dan)
                    except FileExistsError:
                        raise
                    except OSError:
                        # Dự phòng trên hệ tệp không hỗ trợ hardlink: vẫn ghi không ghi đè ('xb') dưới khoá chốt
                        with _mo_tep_ghi_docx(duong_dan, "xb") as f_dich:
                            f_dich.write(docx_bytes)
                    if self._job_hien_tai == job_id:
                        self._job_hien_tai = None
                    self._tap_dung.discard(job_id)
            except self.may_llama.DaDung:
                raise
            except FileExistsError as e:
                self._gui_viec(job_id, "loi", ma="xuat.loi_ghi_tep", thamSo={"lop": type(e).__name__})
                return
            except OSError as e:
                self._gui_viec(job_id, "loi", ma="xuat.loi_ghi_tep", thamSo={"lop": type(e).__name__})
                return
            finally:
                try:
                    if os.path.exists(tam_tep):
                        os.remove(tam_tep)
                except OSError:
                    pass

            self._gui_viec(job_id, "da_xuat", duongDan=duong_dan, soByte=len(docx_bytes))
        except self.may_llama.DaDung:
            if not self._co_thoat.is_set():
                self._gui_viec(job_id, "da_dung", toanVan="")
        except self.loi.TuChoi as e:
            ma_tc, tham_so = self.ma.ma_tu_choi(str(e), td)
            self._gui_viec(job_id, "tu_choi", ma=ma_tc, thamSo=tham_so)
        except Exception as e:
            self._gui_viec(job_id, "loi", ma="worker.loi_noi_bo", thamSo={"lop": type(e).__name__})
        finally:
            self._ket_thuc_viec(job_id)

    def chay(self) -> int:
        _gan_job_bao_ve_worker()
        luong_stdin = threading.Thread(target=self._luong_doc_stdin, name="vbhc-stdin", daemon=True)
        luong_stdin.start()
        self._gui({"loai": "san_sang", "phienBanGoi": doc_phien_ban_goi(self.goi_dir)})
        try:
            while not self._co_thoat.is_set():
                try:
                    td = self._hang_viec.get(timeout=0.2)
                except queue.Empty:
                    continue
                if td is None:
                    break
                loai = td.get("loai")
                if loai == "khoi_dong":
                    self._xu_ly_khoi_dong(td)
                elif loai == "soan":
                    self._xu_ly_soan(td)
                elif loai == "trich":
                    self._xu_ly_trich(td)
                elif loai == "kiem_lai":
                    self._xu_ly_kiem_lai(td)
                elif loai == "xuat_docx":
                    self._xu_ly_xuat_docx(td)
                elif loai == "tat_may":
                    self._xu_ly_tat_may()
                else:
                    job_id = td.get("jobId")
                    if job_id:
                        self._gui_viec(str(job_id), "loi", ma="worker.lenh_khong_ho_tro", thamSo={"loai": str(loai)[:40]})
                    else:
                        self._gui({"loai": "loi", "ma": "worker.lenh_khong_ho_tro", "thamSo": {"loai": str(loai)[:40]}})
        finally:
            self._co_thoat.set()
            self.may.dung()
            self.quan_ly_llama.tat()
        return 0


def khoi_tao_duong_dan(vbhc_goc: Path) -> None:
    for p in (vbhc_goc, vbhc_goc / "aifb", vbhc_goc / "ban_soan_thao", vbhc_goc / "scripts"):
        s = str(p)
        if s not in sys.path:
            sys.path.insert(0, s)


def main(argv: list[str] | None = None) -> int:
    vbhc_goc_mac_dinh = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Worker Python tiện ích Văn bản hành chính (AI for Boss).")
    ap.add_argument("--goi", default=str(vbhc_goc_mac_dinh.parent), help="Thư mục gói tiện ích")
    ap.add_argument("--tam", default="", help="Thư mục tệp tạm")
    ap.add_argument("--llama-exe", default="", help="Đường dẫn llama-server (ghi đè cho bài thử)")
    ap.add_argument("--han-khoi-dong", type=float, default=HAN_KHOI_DONG_MAC_DINH, help="Hạn chờ sẵn sàng mỗi bên (giây)")
    ap.add_argument("--han-khong-tien-trien", type=float, default=None, help="Hạn không tiến triển của luồng stream (giây)")
    ap.add_argument("--lora-scale", type=float, default=LORA_SCALE_MAC_DINH, help="Hệ số LoRA mặc định (0 hoặc 1)")
    args = ap.parse_args(argv)

    # Giải đường dẫn tuyệt đối trước khi nạp loi (loi tự os.chdir về gốc vbhc)
    goi_dir = Path(args.goi).resolve()
    tam_dir = Path(args.tam).resolve() if args.tam else (goi_dir / ".." / ".." / "tam").resolve()
    llama_exe = Path(args.llama_exe).resolve() if args.llama_exe else None
    vbhc_goc = (goi_dir / "vbhc").resolve() if (goi_dir / "vbhc" / "ban_soan_thao" / "loi.py").is_file() else vbhc_goc_mac_dinh

    khoi_tao_duong_dan(vbhc_goc)
    gan_audit_hook()

    os.environ["VBHC_TRA_CUU"] = "m11"
    import loi
    loi.SOT_BAN = "v1.1"
    import khoi
    import khung
    import kiem_lai
    import ma
    import may_llama
    import than
    import xuat_docx

    worker = WorkerVBHC(
        goi_dir,
        tam_dir,
        vbhc_goc,
        loi,
        may_llama,
        kiem_lai,
        khoi,
        ma,
        xuat_docx,
        than_mod=than,
        khung_mod=khung,
        lora_mac_dinh=args.lora_scale,
        llama_exe_ghi_de=llama_exe,
        han_khoi_dong=args.han_khoi_dong,
        han_khong_tien_trien=args.han_khong_tien_trien,
    )
    return worker.chay()


if __name__ == "__main__":
    raise SystemExit(main())
