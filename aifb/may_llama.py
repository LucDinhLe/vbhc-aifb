"""Lớp gọi mô hình VBHC qua llama-server (Windows, Linux) cho AI for Boss.

Phần thêm của AI for Boss cho repo vbhc-benchmark, giấy phép Apache 2.0 như repo gốc.
Kế thừa lớp May của ban_soan_thao/loi.py: giữ nguyên đường soạn, viết tiếp "Nơi nhận", hậu kiểm, chọn ứng viên và trích.
Chỉ thay ba chỗ dùng mlx_lm:
  _loi              dựng lời nhắc theo mẫu chat Qwen3, tắt suy nghĩ (trùng apply_chat_template(..., enable_thinking=False))
  _sinh             sinh chữ qua /completion (stream: true), có chặn lặp khối như bản Mac, phạt lặp 1,1 trên 64 token
  trich_thong_tin   giải mã tham lam qua /completion (stream: true, gom chữ), không phạt lặp, tối đa 320 token
Hỗ trợ cờ dừng (threading.Event) và hạn socket 0,25 giây để dừng dưới 2 giây ở mọi pha.
Chỉ gọi 127.0.0.1 kèm khoá API do bên khởi chạy llama-server cấp.
"""
from __future__ import annotations

import json
import re
import socket
import threading
import time
import unicodedata


HAN_SOCKET = 0.25             # hạn đọc/ghi và mỗi lần thử mở kết nối (giây)
HAN_KET_NOI = 5.0             # tổng hạn thử mở kết nối (giây)
HAN_KHONG_TIEN_TRIEN = 120.0  # hạn tối đa không nhận thêm dữ liệu/token hữu ích từ llama-server (giây)
HAN_TONG_MAC_DINH = 600.0     # hạn tổng cho một lần gọi sinh/trích (giây)
GIOI_HAN_DONG_SSE = 1_048_576 # 1 MiB tối đa cho một dòng SSE
GIOI_HAN_TONG_BYTE_SSE = 4 * 1024 * 1024  # 4 MiB tối đa cho một luồng SSE


class DaDung(Exception):
    """Ném ra khi cờ dừng được bật trong lúc gọi llama-server."""

    def __init__(self, toan_van: str = ""):
        super().__init__("Đã dừng theo yêu cầu.")
        self.toan_van = toan_van


class QuaHanStream(TimeoutError):
    """Ném ra khi luồng HTTP/SSE không gửi/nhận token hữu ích trong hạn hoặc quá hạn tổng."""


class LoiPhanHoiStream(RuntimeError):
    """Ném ra khi luồng SSE trả JSON hỏng, kết thúc sớm trước stop/[DONE] hoặc vượt giới hạn byte."""


class _BoDemHan:
    """Bộ đếm hạn không tiến triển kèm trần tuyệt đối tùy chọn (R10)."""

    def __init__(
        self,
        khoang: float | None = None,
        han_tong: float | None = None,
        han_tuyet_doi: float | None = None,
    ) -> None:
        if khoang is not None:
            self.khoang: float | None = max(0.0, float(khoang))
            self.moc: float | None = time.monotonic() + self.khoang
        elif han_tong is not None:
            self.khoang = max(0.0, float(han_tong) - time.monotonic())
            self.moc = float(han_tong)
        else:
            self.khoang = None
            self.moc = None
        self.han_tuyet_doi: float | None = float(han_tuyet_doi) if han_tuyet_doi is not None else None

    def dat_lai(self) -> None:
        if self.khoang is not None:
            self.moc = time.monotonic() + self.khoang

    def da_het(self) -> bool:
        now = time.monotonic()
        if self.han_tuyet_doi is not None and now >= self.han_tuyet_doi:
            return True
        return self.moc is not None and now >= self.moc


_RE_DAU_VAI_QWEN = re.compile(r"<\|[^|\n]{0,40}\|>")
_RE_THE_THINK = re.compile(r"</?think>", re.I)


def _vo_hieu_dau_vai(s: str) -> str:
    """Vô hiệu hóa thẻ chuyển vai Qwen3 trong đầu vào người dùng để chống prompt injection (R06)."""
    if "<|" not in s and "|>" not in s and "think>" not in s.lower():
        return s
    t = _RE_DAU_VAI_QWEN.sub(lambda m: m.group(0).replace("<|", "< |").replace("|>", "| >"), s)
    t = t.replace("<|", "< |").replace("|>", "| >")
    t = _RE_THE_THINK.sub(lambda m: m.group(0).replace("<", "< ").replace(">", " >"), t)
    return t


def mau_qwen3(he: str, de: str) -> str:
    de_an_toan = _vo_hieu_dau_vai(de or "")
    return (f"<|im_start|>system\n{he}<|im_end|>\n<|im_start|>user\n{de_an_toan}<|im_end|>\n"
            "<|im_start|>assistant\n<think>\n\n</think>\n\n")


QUOC_HIEU = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM"
TIEU_NGU = "Độc lập - Tự do - Hạnh phúc"
_RE_QH_GAN = re.compile(r"C\S{1,3}NG\s+H\S{1,3}\s+X\S{1,2}\s+H\S{1,3}\s+CH\S{1,2}\s+NGH\S{1,3}\s+VI\S{1,3}T\s+NAM")
_RE_TN_GAN = re.compile(r"Đ\S{1,2}c\s+l\S{1,2}p\s*[-–—]\s*T\S{1,2}\s+do\s*[-–—]\s*H\S{1,3}nh\s+ph\S{1,2}c")


def sua_dau_trang(van_ban: str, so_dong: int = 12) -> str:
    """Sửa cứng Quốc hiệu và Tiêu ngữ ở phần đầu văn bản (hai dòng cố định theo Nghị định 30/2020).

    Bản nén 4 bit trên Windows hay viết sai một dấu (ví dụ "XÃ HỌI"). Chỉ đụng các dòng đầu, chỉ thay
    cụm gần đúng bằng chữ chuẩn; phần còn lại của dòng (tên cơ quan bên trái) giữ nguyên.
    """
    dong = unicodedata.normalize("NFC", van_ban or "").split("\n")
    for i in range(min(so_dong, len(dong))):
        dong[i] = _RE_TN_GAN.sub(TIEU_NGU, _RE_QH_GAN.sub(QUOC_HIEU, dong[i]))
    return "\n".join(dong)


class _PhienHttp:
    """Phiên HTTP/1.1 tối giản trên socket thô với hạn 0,25 giây và kiểm cờ dừng liên tục.

    Dùng socket trực tiếp thay cho http.client để chịu được TimeoutError lặp lại ở cả pha chờ
    tiêu đề HTTP (khi llama-server đang đọc lời nhắc) lẫn pha đọc luồng SSE mà không hỏng bộ đệm.
    """

    def __init__(
        self,
        may_chu: str,
        cong: int,
        co_dung: threading.Event,
        han_socket: float = HAN_SOCKET,
        han_ket_noi: float = HAN_KET_NOI,
        dang_ky_sock=None,
    ):
        self.may_chu = may_chu
        self.cong = cong
        self.co_dung = co_dung
        self.han_socket = han_socket
        self.han_ket_noi = han_ket_noi
        self._dang_ky_sock = dang_ky_sock
        self.sock: socket.socket | None = None
        self._buf = bytearray()
        self.status = 0
        self.headers: dict[str, str] = {}
        self._chunked = False
        self._content_length: int | None = None
        self._da_doc = 0
        self._chunk_con = 0
        self._chunk_het = False
        self._chunk_can_crlf = False
        self._than_buf = bytearray()

    def _kiem_dung(self):
        if self.co_dung.is_set():
            self.dong()
            raise DaDung()

    def ket_noi(self):
        self._kiem_dung()
        het_han = time.monotonic() + self.han_ket_noi
        loi_cuoi: Exception | None = None
        while True:
            self._kiem_dung()
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(self.han_socket)
            self.sock = s
            if self._dang_ky_sock:
                self._dang_ky_sock(s)
            try:
                s.connect((self.may_chu, self.cong))
                return
            except TimeoutError as e:
                loi_cuoi = e
                self._dong_rieng(s)
                self._kiem_dung()
                if time.monotonic() >= het_han:
                    raise TimeoutError(f"Quá hạn kết nối {self.may_chu}:{self.cong}") from loi_cuoi
            except OSError:
                self._dong_rieng(s)
                self._kiem_dung()
                raise

    def _dong_rieng(self, s: socket.socket | None):
        if s is not None:
            try:
                s.close()
            except OSError:
                pass
        if self.sock is s:
            self.sock = None
            if self._dang_ky_sock:
                self._dang_ky_sock(None)

    def dong(self):
        s = self.sock
        self.sock = None
        if self._dang_ky_sock:
            self._dang_ky_sock(None)
        if s is not None:
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                s.close()
            except OSError:
                pass

    def _gui_het(self, du_lieu: bytes, han_gui: float | None = None):
        bo_han = _BoDemHan(khoang=han_gui if han_gui is not None else max(5.0, self.han_ket_noi))
        view = memoryview(du_lieu)
        da_gui = 0
        tong = len(du_lieu)
        while da_gui < tong:
            self._kiem_dung()
            s = self.sock
            if s is None:
                self._kiem_dung()
                raise OSError("Socket đã đóng.")
            try:
                n = s.send(view[da_gui:])
                if n == 0:
                    raise ConnectionResetError("Kết nối bị đóng khi gửi yêu cầu.")
                da_gui += n
                bo_han.dat_lai()
            except TimeoutError:
                self._kiem_dung()
                if bo_han.da_het():
                    raise QuaHanStream("Hết hạn gửi yêu cầu tới llama-server.")
                continue
            except OSError:
                self._kiem_dung()
                raise

    def _nhan_them(self, han: _BoDemHan | float | None = None) -> bytes:
        bo_han = han if isinstance(han, _BoDemHan) else _BoDemHan(han_tong=han)
        while True:
            self._kiem_dung()
            s = self.sock
            if s is None:
                self._kiem_dung()
                return b""
            try:
                manh = s.recv(4096)
                if manh:
                    bo_han.dat_lai()
                return manh
            except TimeoutError:
                self._kiem_dung()
                if bo_han.da_het():
                    raise QuaHanStream("Hết hạn không nhận thêm dữ liệu từ llama-server.")
                continue
            except OSError:
                self._kiem_dung()
                raise

    def gui_yeu_cau(self, phuong_thuc: str, duong: str, khoa: str, than: dict | None = None, han_tieu_de: float | None = None):
        noi = b""
        dau = [
            f"{phuong_thuc} {duong} HTTP/1.1",
            f"Host: {self.may_chu}:{self.cong}",
            f"Authorization: Bearer {khoa}",
            "Connection: close",
        ]
        if than is not None:
            noi = json.dumps(than, ensure_ascii=False).encode("utf-8")
            dau.append("Content-Type: application/json")
            dau.append(f"Content-Length: {len(noi)}")
        else:
            dau.append("Content-Length: 0")
        yeu_cau = ("\r\n".join(dau) + "\r\n\r\n").encode("ascii") + noi
        self._gui_het(yeu_cau, han_gui=han_tieu_de)
        self._doc_tieu_de(han_tieu_de)

    def _doc_tieu_de(self, han_tieu_de: float | None = None):
        bo_han = _BoDemHan(khoang=han_tieu_de)
        while True:
            idx = self._buf.find(b"\r\n\r\n")
            if idx != -1:
                phan_dau = bytes(self._buf[:idx])
                del self._buf[:idx + 4]
                break
            manh = self._nhan_them(bo_han)
            if not manh:
                self._kiem_dung()
                raise ConnectionError("llama-server đóng kết nối trước khi gửi tiêu đề HTTP.")
            self._buf.extend(manh)
            if len(self._buf) > 65536:
                raise RuntimeError("Tiêu đề HTTP từ llama-server quá lớn.")

        dong = phan_dau.decode("iso-8859-1", errors="replace").split("\r\n")
        if not dong:
            raise RuntimeError("Phản hồi HTTP rỗng từ llama-server.")
        phan_trang_thai = dong[0].split(" ", 2)
        if len(phan_trang_thai) < 2 or not phan_trang_thai[1].isdigit():
            raise RuntimeError(f"Dòng trạng thái HTTP không hợp lệ: {dong[0]!r}")
        self.status = int(phan_trang_thai[1])
        self.headers = {}
        for d in dong[1:]:
            if ":" in d:
                k, v = d.split(":", 1)
                self.headers[k.strip().lower()] = v.strip()
        te = self.headers.get("transfer-encoding", "").lower()
        self._chunked = "chunked" in te
        cl = self.headers.get("content-length")
        self._content_length = int(cl) if (cl and cl.isdigit() and not self._chunked) else None

    def _giai_ma_chunk(self) -> bool:
        """Giải mã dữ liệu trong self._buf sang self._than_buf. Trả True nếu còn cần đọc thêm từ mạng."""
        while True:
            if self._chunk_het:
                return False
            if self._chunk_can_crlf:
                if len(self._buf) < 2:
                    return True
                if self._buf[:2] == b"\r\n":
                    del self._buf[:2]
                elif self._buf[:1] == b"\n":
                    del self._buf[:1]
                self._chunk_can_crlf = False
            if self._chunk_con > 0:
                if not self._buf:
                    return True
                lay = min(self._chunk_con, len(self._buf))
                self._than_buf.extend(self._buf[:lay])
                del self._buf[:lay]
                self._chunk_con -= lay
                if self._chunk_con == 0:
                    self._chunk_can_crlf = True
                continue
            nl = self._buf.find(b"\r\n")
            if nl == -1:
                return True
            dong_kich_thuoc = bytes(self._buf[:nl]).split(b";", 1)[0].strip()
            del self._buf[:nl + 2]
            if not dong_kich_thuoc:
                continue
            try:
                kich = int(dong_kich_thuoc, 16)
            except ValueError as e:
                raise RuntimeError(f"Kích thước chunk HTTP không hợp lệ: {dong_kich_thuoc!r}") from e
            if kich == 0:
                self._chunk_het = True
                return False
            self._chunk_con = kich

    def _nap_than(self, han: _BoDemHan | float | None = None) -> bool:
        """Nạp thêm byte thân đã giải mã vào self._than_buf. Trả False khi đã hết thân."""
        bo_han = han if isinstance(han, _BoDemHan) else _BoDemHan(han_tong=han)
        if self._chunked:
            if self._chunk_het:
                return False
            truoc = len(self._than_buf)
            can_them = self._giai_ma_chunk()
            if len(self._than_buf) > truoc:
                return True
            if not can_them:
                return False
            while len(self._than_buf) == truoc and not self._chunk_het:
                manh = self._nhan_them(bo_han)
                if not manh:
                    return False
                self._buf.extend(manh)
                self._giai_ma_chunk()
            return len(self._than_buf) > truoc

        # Không chunked
        if self._buf:
            if self._content_length is not None:
                con = self._content_length - self._da_doc
                if con <= 0:
                    return False
                lay = min(con, len(self._buf))
                self._than_buf.extend(self._buf[:lay])
                del self._buf[:lay]
                self._da_doc += lay
            else:
                self._than_buf.extend(self._buf)
                self._da_doc += len(self._buf)
                self._buf.clear()
            return True

        if self._content_length is not None and self._da_doc >= self._content_length:
            return False
        manh = self._nhan_them(bo_han)
        if not manh:
            return False
        if self._content_length is not None:
            con = self._content_length - self._da_doc
            manh = manh[:con]
        self._than_buf.extend(manh)
        self._da_doc += len(manh)
        return True

    def doc_dong(
        self,
        han_tong: float | None = None,
        *,
        han_khong_tien_trien: float | None = None,
        han_tuyet_doi: float | None = None,
        gioi_han_dong: int | None = None,
    ) -> bytes:
        """Đọc một dòng kết thúc bằng \\n (hoặc phần còn lại tới EOF), có hỗ trợ trần thời gian và trần byte."""
        bo_han = _BoDemHan(khoang=han_khong_tien_trien, han_tong=han_tong, han_tuyet_doi=han_tuyet_doi)
        while True:
            self._kiem_dung()
            if bo_han.da_het():
                raise QuaHanStream("Hết hạn đọc dòng dữ liệu từ llama-server.")
            idx = self._than_buf.find(b"\n")
            if idx != -1:
                if gioi_han_dong is not None and idx + 1 > gioi_han_dong:
                    raise LoiPhanHoiStream("Dòng SSE vượt quá giới hạn kích thước.")
                dong = bytes(self._than_buf[:idx + 1])
                del self._than_buf[:idx + 1]
                return dong
            if gioi_han_dong is not None and len(self._than_buf) > gioi_han_dong:
                raise LoiPhanHoiStream("Dòng SSE vượt quá giới hạn kích thước.")
            if not self._nap_than(bo_han):
                if self._than_buf:
                    dong = bytes(self._than_buf)
                    self._than_buf.clear()
                    return dong
                return b""

    def doc_het(self, gioi_han: int | None = None, han_tong: float | None = None, *, han_khong_tien_trien: float | None = None) -> bytes:
        bo_han = _BoDemHan(khoang=han_khong_tien_trien, han_tong=han_tong)
        while True:
            self._kiem_dung()
            if gioi_han is not None and len(self._than_buf) >= gioi_han:
                return bytes(self._than_buf[:gioi_han])
            if not self._nap_than(bo_han):
                return bytes(self._than_buf)


def tao_lop(loi):
    """Trả lớp MayLlama gắn với mô-đun loi đã nạp (loi tự đổi thư mục làm việc khi nạp, nên bên gọi nạp trước)."""

    class MayLlama(loi.May):
        def __init__(
            self,
            cong: int,
            khoa: str,
            may_chu: str = "127.0.0.1",
            co_dung: threading.Event | None = None,
            han_socket: float = HAN_SOCKET,
            han_ket_noi: float = HAN_KET_NOI,
            han_khong_tien_trien: float = HAN_KHONG_TIEN_TRIEN,
            han_tong: float = HAN_TONG_MAC_DINH,
        ):
            loi.Loi.__init__(self)
            self.may_chu, self.cong, self.khoa = may_chu, cong, khoa
            self.co_dung = co_dung if co_dung is not None else threading.Event()
            self.han_socket = han_socket
            self.han_ket_noi = han_ket_noi
            self.han_khong_tien_trien = max(0.25, float(han_khong_tien_trien))
            self.han_tong = max(self.han_khong_tien_trien, float(han_tong))
            self._khoa_sock = threading.Lock()
            self._sock_hien_tai: socket.socket | None = None
            self.do: list[dict] = []   # số đo từng lần gọi mô hình

        def _dang_ky_sock(self, s: socket.socket | None):
            with self._khoa_sock:
                self._sock_hien_tai = s

        def xoa_co_dung(self):
            self.co_dung.clear()

        def dung(self):
            """Bật cờ dừng và đóng ngay socket đang mở để vòng đọc thoát ngay lập tức."""
            self.co_dung.set()
            with self._khoa_sock:
                s = self._sock_hien_tai
            if s is not None:
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
                try:
                    s.close()
                except OSError:
                    pass

        # ---------- gọi llama-server
        def _mo(self, duong: str, than: dict | None = None, han_tieu_de: float | None = None) -> _PhienHttp:
            phien = _PhienHttp(
                self.may_chu,
                self.cong,
                self.co_dung,
                han_socket=self.han_socket,
                han_ket_noi=self.han_ket_noi,
                dang_ky_sock=self._dang_ky_sock,
            )
            try:
                phien.ket_noi()
                phuong_thuc = "GET" if than is None else "POST"
                phien.gui_yeu_cau(phuong_thuc, duong, self.khoa, than, han_tieu_de=han_tieu_de)
                return phien
            except BaseException:
                phien.dong()
                raise

        def goi_json(self, duong: str, than: dict | None = None, han_tong: float | None = None):
            phien = self._mo(duong, than, han_tieu_de=han_tong)
            try:
                noi = phien.doc_het(han_khong_tien_trien=han_tong)
                if phien.status != 200:
                    raise RuntimeError(f"llama-server {duong} trả {phien.status}: {noi[:300]!r}")
                return json.loads(noi)
            finally:
                phien.dong()

        # ---------- ba chỗ thay cho mlx_lm
        def _loi(self, de):
            return mau_qwen3(loi.HE, de)

        def _sinh(self, loi_yeu_cau, max_tokens, tien_do=None, tien_to="", nhiet_do=0.0, hat=0):
            if self.co_dung.is_set():
                raise DaDung(tien_to)
            than = {"prompt": self._loi(loi_yeu_cau) + tien_to, "n_predict": max_tokens, "stream": True,
                    "cache_prompt": True, "repeat_penalty": 1.1, "repeat_last_n": 64, "seed": hat}
            if nhiet_do > 0:
                than.update(temperature=nhiet_do, top_p=0.9, top_k=0, min_p=0.0)
            else:
                than.update(temperature=0.0, top_k=1)
            self._cat_lap = False
            t0 = time.time()
            dau = None
            tl = ""
            lan = 0.0
            cat_lap = False
            thoi = {}
            phien = None
            try:
                phien = self._mo("/completion", than, han_tieu_de=self.han_khong_tien_trien)
                if phien.status != 200:
                    noi_loi = phien.doc_het(gioi_han=4096, han_khong_tien_trien=self.han_khong_tien_trien)
                    raise RuntimeError(f"llama-server /completion trả {phien.status}: {noi_loi[:300]!r}")
                moc_tong = time.monotonic() + self.han_tong
                moc_token = time.monotonic() + self.han_khong_tien_trien
                tong_byte = 0
                while True:
                    han_tran = min(moc_tong, moc_token)
                    dong = phien.doc_dong(
                        han_khong_tien_trien=self.han_khong_tien_trien,
                        han_tuyet_doi=han_tran,
                        gioi_han_dong=GIOI_HAN_DONG_SSE,
                    )
                    if not dong:
                        break
                    tong_byte += len(dong)
                    if tong_byte > GIOI_HAN_TONG_BYTE_SSE:
                        raise LoiPhanHoiStream("Luồng SSE vượt quá giới hạn tổng byte.")
                    dong = dong.strip()
                    if not dong.startswith(b"data:"):
                        if time.monotonic() >= min(moc_tong, moc_token):
                            raise QuaHanStream("Hết hạn chờ token hữu ích từ llama-server.")
                        continue
                    phan = dong[5:].strip()
                    if not phan or phan == b"[DONE]":
                        break
                    try:
                        d = json.loads(phan)
                    except (json.JSONDecodeError, ValueError) as e:
                        raise LoiPhanHoiStream("Dòng SSE chứa JSON không hợp lệ.") from e
                    if not isinstance(d, dict):
                        raise LoiPhanHoiStream("Dòng SSE không phải đối tượng JSON.")
                    if "error" in d:
                        raise RuntimeError(f"llama-server báo lỗi: {d['error']}")
                    chu = d.get("content", "")
                    if not isinstance(chu, str):
                        raise LoiPhanHoiStream("Trường content trong SSE không phải chuỗi.")
                    if chu:
                        moc_token = time.monotonic() + self.han_khong_tien_trien
                        if dau is None:
                            dau = time.time() - t0
                    tl += chu
                    if tien_do and chu and time.time() - lan > 0.3:
                        tien_do(tien_to + tl)
                        lan = time.time()
                    if "\n" in chu:
                        k = loi.chan_lap.khoi_lap(tien_to + tl)
                        if k is not None:
                            self._cat_lap = True
                            tl = (tien_to + tl)[:max(len(tien_to), k)][len(tien_to):]
                            cat_lap = True
                            break
                    if d.get("stop"):
                        thoi = d.get("timings") or {}
                        break
                    if not chu and time.monotonic() >= min(moc_tong, moc_token):
                        raise QuaHanStream("Hết hạn chờ token hữu ích từ llama-server.")
            except DaDung:
                if tien_do and tl:
                    try:
                        tien_do(tien_to + tl)
                    except Exception:
                        pass
                raise DaDung(tien_to + tl) from None
            finally:
                if phien is not None:
                    phien.dong()
            self.do.append({"viec": "sinh", "giay": round(time.time() - t0, 2),
                            "toi_chu_dau_giay": None if dau is None else round(dau, 2),
                            "cat_lap": cat_lap, "n_predict": max_tokens, "timings": thoi})
            return tl

        def sinh_json(
            self,
            he: str,
            de: str,
            json_schema: dict,
            *,
            max_tokens: int = 1600,
            lora_scale: float | None = None,
            tien_do=None,
        ) -> tuple[str, dict]:
            """Sinh chuỗi JSON theo json_schema (giải mã tham lam), chọn bật/tắt LoRA theo yêu cầu."""
            if self.co_dung.is_set():
                raise DaDung("")
            than = {
                "prompt": mau_qwen3(he, de),
                "n_predict": max_tokens,
                "stream": True,
                "cache_prompt": True,
                "temperature": 0.0,
                "top_k": 1,
                "repeat_penalty": 1.0,
                "json_schema": json_schema,
            }
            if lora_scale is not None:
                than["lora"] = [{"id": 0, "scale": float(lora_scale)}]
            t0 = time.monotonic()
            dau: float | None = None
            tl = ""
            lan = 0.0
            thoi: dict = {}
            phien = None
            try:
                phien = self._mo("/completion", than, han_tieu_de=self.han_khong_tien_trien)
                if phien.status != 200:
                    noi_loi = phien.doc_het(gioi_han=4096, han_khong_tien_trien=self.han_khong_tien_trien)
                    raise RuntimeError(f"llama-server /completion trả {phien.status}: {noi_loi[:300]!r}")
                moc_tong = time.monotonic() + self.han_tong
                moc_token = time.monotonic() + self.han_khong_tien_trien
                tong_byte = 0
                da_ket_thuc = False
                da_gui_len = 0
                while True:
                    han_tran = min(moc_tong, moc_token)
                    dong = phien.doc_dong(
                        han_khong_tien_trien=self.han_khong_tien_trien,
                        han_tuyet_doi=han_tran,
                        gioi_han_dong=GIOI_HAN_DONG_SSE,
                    )
                    if not dong:
                        break
                    tong_byte += len(dong)
                    if tong_byte > GIOI_HAN_TONG_BYTE_SSE:
                        raise LoiPhanHoiStream("Luồng SSE vượt quá giới hạn tổng byte.")
                    dong = dong.strip()
                    if not dong.startswith(b"data:"):
                        if time.monotonic() >= min(moc_tong, moc_token):
                            raise QuaHanStream("Hết hạn chờ token hữu ích từ llama-server.")
                        continue
                    phan = dong[5:].strip()
                    if not phan:
                        continue
                    if phan == b"[DONE]":
                        da_ket_thuc = True
                        break
                    try:
                        d = json.loads(phan)
                    except (json.JSONDecodeError, ValueError) as e:
                        raise LoiPhanHoiStream("Dòng SSE chứa JSON không hợp lệ.") from e
                    if not isinstance(d, dict):
                        raise LoiPhanHoiStream("Dòng SSE không phải đối tượng JSON.")
                    if "error" in d:
                        raise RuntimeError(f"llama-server báo lỗi: {d['error']}")
                    chu = d.get("content", "")
                    if not isinstance(chu, str):
                        raise LoiPhanHoiStream("Trường content trong SSE không phải chuỗi.")
                    if chu:
                        moc_token = time.monotonic() + self.han_khong_tien_trien
                        if dau is None:
                            dau = time.monotonic() - t0
                    tl += chu
                    if tien_do and chu and time.monotonic() - lan > 0.25:
                        tien_do(tl)
                        da_gui_len = len(tl)
                        lan = time.monotonic()
                    if d.get("stop"):
                        da_ket_thuc = True
                        thoi = d.get("timings") or {}
                        if tien_do and len(tl) > da_gui_len:
                            tien_do(tl)
                            da_gui_len = len(tl)
                        break
                    if not chu and time.monotonic() >= min(moc_tong, moc_token):
                        raise QuaHanStream("Hết hạn chờ token hữu ích từ llama-server.")
                if not da_ket_thuc:
                    raise LoiPhanHoiStream("Luồng SSE kết thúc sớm trước khi nhận stop/[DONE].")
            except DaDung:
                if tien_do and tl:
                    try:
                        tien_do(tl)
                    except Exception:
                        pass
                raise DaDung(tl) from None
            finally:
                if phien is not None:
                    phien.dong()
            giay_xong = round(time.monotonic() - t0, 3)
            giay_dau = None if dau is None else round(dau, 3)
            thong_so = {
                "viec": "sinh_json",
                "giay_chu_dau": giay_dau,
                "giay_xong": giay_xong,
                "lora_scale": lora_scale,
                "n_predict": max_tokens,
                "timings": thoi,
            }
            self.do.append(thong_so)
            return tl, thong_so

        def hau_xu_ly(self, tho, cb):
            if self.co_dung.is_set():
                raise DaDung(tho or "")
            # Sửa Quốc hiệu, Tiêu ngữ trước khi repo kiểm và chấm.
            return super().hau_xu_ly(sua_dau_trang(tho), cb)

        def trich_thong_tin(self, van_ban):
            if self.co_dung.is_set():
                raise DaDung("")
            if not (van_ban or "").strip():
                raise loi.TuChoi("Văn bản rỗng.")
            t0 = time.time()
            than = {"prompt": self._loi(loi.de_trich(van_ban)), "n_predict": 320, "stream": True,
                    "cache_prompt": True, "temperature": 0.0, "top_k": 1, "repeat_penalty": 1.0}
            tho = ""
            thoi = {}
            phien = None
            try:
                phien = self._mo("/completion", than, han_tieu_de=self.han_khong_tien_trien)
                if phien.status != 200:
                    noi_loi = phien.doc_het(gioi_han=4096, han_khong_tien_trien=self.han_khong_tien_trien)
                    raise RuntimeError(f"llama-server /completion trả {phien.status}: {noi_loi[:300]!r}")
                moc_tong = time.monotonic() + self.han_tong
                moc_token = time.monotonic() + self.han_khong_tien_trien
                tong_byte = 0
                while True:
                    han_tran = min(moc_tong, moc_token)
                    dong = phien.doc_dong(
                        han_khong_tien_trien=self.han_khong_tien_trien,
                        han_tuyet_doi=han_tran,
                        gioi_han_dong=GIOI_HAN_DONG_SSE,
                    )
                    if not dong:
                        break
                    tong_byte += len(dong)
                    if tong_byte > GIOI_HAN_TONG_BYTE_SSE:
                        raise LoiPhanHoiStream("Luồng SSE vượt quá giới hạn tổng byte.")
                    dong = dong.strip()
                    if not dong.startswith(b"data:"):
                        if time.monotonic() >= min(moc_tong, moc_token):
                            raise QuaHanStream("Hết hạn chờ token hữu ích từ llama-server.")
                        continue
                    phan = dong[5:].strip()
                    if not phan or phan == b"[DONE]":
                        break
                    try:
                        d = json.loads(phan)
                    except (json.JSONDecodeError, ValueError) as e:
                        raise LoiPhanHoiStream("Dòng SSE chứa JSON không hợp lệ.") from e
                    if not isinstance(d, dict):
                        raise LoiPhanHoiStream("Dòng SSE không phải đối tượng JSON.")
                    if "error" in d:
                        raise RuntimeError(f"llama-server báo lỗi: {d['error']}")
                    chu = d.get("content", "")
                    if not isinstance(chu, str):
                        raise LoiPhanHoiStream("Trường content trong SSE không phải chuỗi.")
                    if chu:
                        moc_token = time.monotonic() + self.han_khong_tien_trien
                    tho += chu
                    if d.get("stop"):
                        thoi = d.get("timings") or {}
                        break
                    if not chu and time.monotonic() >= min(moc_tong, moc_token):
                        raise QuaHanStream("Hết hạn chờ token hữu ích từ llama-server.")
            except DaDung:
                raise DaDung(tho) from None
            finally:
                if phien is not None:
                    phien.dong()
            self.do.append({"viec": "trich", "giay": round(time.time() - t0, 2), "timings": thoi})
            j = loi.cham_diem.lay_json(tho)
            khoa = ("so_ky_hieu", "ngay_ban_hanh", "loai_van_ban", "trich_yeu")
            du = isinstance(j, dict) and all(k in j for k in khoa)
            return {"tho": tho, "truong": {k: j[k] for k in khoa} if du else None, "giay": round(time.time() - t0, 1)}

    return MayLlama
