"""Lớp gọi mô hình VBHC qua llama-server (Windows, Linux) cho AI for Boss.

Phần thêm của AI for Boss cho repo vbhc-benchmark, giấy phép Apache 2.0 như repo gốc.
Kế thừa lớp May của ban_soan_thao/loi.py: giữ nguyên đường soạn, viết tiếp "Nơi nhận", hậu kiểm, chọn ứng viên và trích.
Chỉ thay ba chỗ dùng mlx_lm:
  _loi              dựng lời nhắc theo mẫu chat Qwen3, tắt suy nghĩ (trùng apply_chat_template(..., enable_thinking=False))
  _sinh             sinh chữ qua /completion, có chặn lặp khối như bản Mac, phạt lặp 1,1 trên 64 token
  trich_thong_tin   giải mã tham lam, không phạt lặp, tối đa 320 token
Chỉ gọi 127.0.0.1 kèm khoá API do bên khởi chạy llama-server cấp.
"""
from __future__ import annotations

import http.client
import json
import re
import unicodedata
import time


def mau_qwen3(he: str, de: str) -> str:
    return (f"<|im_start|>system\n{he}<|im_end|>\n<|im_start|>user\n{de}<|im_end|>\n"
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


def tao_lop(loi):
    """Trả lớp MayLlama gắn với mô-đun loi đã nạp (loi tự đổi thư mục làm việc khi nạp, nên bên gọi nạp trước)."""

    class MayLlama(loi.May):
        def __init__(self, cong: int, khoa: str, may_chu: str = "127.0.0.1"):
            loi.Loi.__init__(self)
            self.may_chu, self.cong, self.khoa = may_chu, cong, khoa
            self.do: list[dict] = []   # số đo từng lần gọi mô hình

        # ---------- gọi llama-server
        def _mo(self, duong: str, than: dict | None = None):
            c = http.client.HTTPConnection(self.may_chu, self.cong, timeout=3600)
            dau = {"Authorization": f"Bearer {self.khoa}"}
            if than is None:
                c.request("GET", duong, headers=dau)
            else:
                dau["Content-Type"] = "application/json"
                c.request("POST", duong, body=json.dumps(than, ensure_ascii=False).encode("utf-8"), headers=dau)
            r = c.getresponse()
            return c, r

        def goi_json(self, duong: str, than: dict | None = None):
            c, r = self._mo(duong, than)
            try:
                noi = r.read()
                if r.status != 200:
                    raise RuntimeError(f"llama-server {duong} trả {r.status}: {noi[:300]!r}")
                return json.loads(noi)
            finally:
                c.close()

        # ---------- ba chỗ thay cho mlx_lm
        def _loi(self, de):
            return mau_qwen3(loi.HE, de)

        def _sinh(self, loi_yeu_cau, max_tokens, tien_do=None, tien_to="", nhiet_do=0.0, hat=0):
            than = {"prompt": self._loi(loi_yeu_cau) + tien_to, "n_predict": max_tokens, "stream": True,
                    "cache_prompt": True, "repeat_penalty": 1.1, "repeat_last_n": 64, "seed": hat}
            if nhiet_do > 0:
                than.update(temperature=nhiet_do, top_p=0.9, top_k=0, min_p=0.0)
            else:
                than.update(temperature=0.0, top_k=1)
            t0 = time.time()
            dau = None
            tl = ""
            lan = 0.0
            cat_lap = False
            thoi = {}
            c, r = self._mo("/completion", than)
            try:
                if r.status != 200:
                    raise RuntimeError(f"llama-server /completion trả {r.status}: {r.read()[:300]!r}")
                while True:
                    dong = r.readline()
                    if not dong:
                        break
                    dong = dong.strip()
                    if not dong.startswith(b"data:"):
                        continue
                    d = json.loads(dong[5:])
                    if "error" in d:
                        raise RuntimeError(f"llama-server báo lỗi: {d['error']}")
                    chu = d.get("content", "")
                    if chu and dau is None:
                        dau = time.time() - t0
                    tl += chu
                    if tien_do and chu and time.time() - lan > 0.3:
                        tien_do(tien_to + tl)
                        lan = time.time()
                    if "\n" in chu:
                        k = loi.chan_lap.khoi_lap(tien_to + tl)
                        if k is not None:
                            tl = (tien_to + tl)[:k][len(tien_to):]
                            cat_lap = True
                            break
                    if d.get("stop"):
                        thoi = d.get("timings") or {}
                        break
            finally:
                c.close()
            self.do.append({"viec": "sinh", "giay": round(time.time() - t0, 2),
                            "toi_chu_dau_giay": None if dau is None else round(dau, 2),
                            "cat_lap": cat_lap, "n_predict": max_tokens, "timings": thoi})
            return tl

        def hau_xu_ly(self, tho, cb):
            # Sửa Quốc hiệu, Tiêu ngữ trước khi repo kiểm và chấm (anh Lực duyệt 13/12/2026).
            return super().hau_xu_ly(sua_dau_trang(tho), cb)

        def trich_thong_tin(self, van_ban):
            if not (van_ban or "").strip():
                raise loi.TuChoi("Văn bản rỗng.")
            t0 = time.time()
            d = self.goi_json("/completion", {"prompt": self._loi(loi.de_trich(van_ban)), "n_predict": 320, "stream": False,
                                              "cache_prompt": True, "temperature": 0.0, "top_k": 1, "repeat_penalty": 1.0})
            tho = d.get("content", "")
            self.do.append({"viec": "trich", "giay": round(time.time() - t0, 2), "timings": d.get("timings") or {}})
            j = loi.cham_diem.lay_json(tho)
            khoa = ("so_ky_hieu", "ngay_ban_hanh", "loai_van_ban", "trich_yeu")
            du = isinstance(j, dict) and all(k in j for k in khoa)
            return {"tho": tho, "truong": {k: j[k] for k in khoa} if du else None, "giay": round(time.time() - t0, 1)}

    return MayLlama
