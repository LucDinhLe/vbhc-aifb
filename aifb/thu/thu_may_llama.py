"""Bài thử đơn vị cho aifb/may_llama.py (stream, chunked, cờ dừng 0,25s, cắt lặp max(len(tien_to), k)).

Chạy bằng Python 3.14 với -I -S -X utf8:
  python -I -S -X utf8 aifb/thu/thu_may_llama.py
"""
from __future__ import annotations

import json
import os
import socket
import sys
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
import may_llama as ML

KHOA = "khoa-thu-may-llama-32-byte-0123456789abcdef"


class _MayChuThu(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _tao_server(luu_yeu_cau: list[dict], che_do: dict):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n).decode("utf-8"))
            luu_yeu_cau.append({
                "path": self.path,
                "auth": self.headers.get("Authorization"),
                "body": body,
            })
            mode = che_do.get("mode", "nhanh")
            if mode == "cho_tieu_de":
                time.sleep(5.0)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            chunked = bool(che_do.get("chunked", False))
            if chunked:
                self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()

            def gui_chunk(data: bytes):
                if chunked:
                    self.wfile.write(f"{len(data):x}\r\n".encode("ascii") + data + b"\r\n")
                else:
                    self.wfile.write(data)
                self.wfile.flush()

            try:
                if mode == "cho_chu_dau":
                    time.sleep(5.0)
                    return
                if mode == "phat_cham":
                    for i in range(40):
                        dong = f"data: {json.dumps({'content': f'tu{i} ', 'stop': False}, ensure_ascii=False)}\n\n".encode("utf-8")
                        gui_chunk(dong)
                        time.sleep(0.15)
                    return
                if mode == "lap_trong_tien_to":
                    # Trả về dòng mới kích hoạt chan_lap.khoi_lap trả k < len(tien_to)
                    gui_chunk(f"data: {json.dumps({'content': 'dong moi\n', 'stop': True}, ensure_ascii=False)}\n\n".encode("utf-8"))
                elif mode == "trich":
                    payload = json.dumps({
                        "so_ky_hieu": "12/UBND-TH",
                        "ngay_ban_hanh": "2026-05-10",
                        "loai_van_ban": "Công văn",
                        "trich_yeu": "V/v thử nghiệm trích",
                    }, ensure_ascii=False)
                    for i in range(0, len(payload), 12):
                        part = payload[i:i + 12]
                        stop = (i + 12 >= len(payload))
                        gui_chunk(f"data: {json.dumps({'content': part, 'stop': stop}, ensure_ascii=False)}\n\n".encode("utf-8"))
                elif mode == "chunk_cat_giua_dong":
                    # Tái hiện lỗi b01f5e4a: một dòng SSE chunked dài > 4096 byte bị tách giữa hai lần recv()
                    dem_lon = "x" * 5200
                    d1 = f"data: {json.dumps({'content': 'A', 'stop': False}, ensure_ascii=False)}\n\n".encode("utf-8")
                    d2 = f"data: {json.dumps({'content': 'B', 'stop': True, 'extra': dem_lon}, ensure_ascii=False)}\n\n".encode("utf-8")
                    # Gửi d1 đủ, rồi tách d2 làm hai mảnh chunk riêng (không có \n ở mảnh đầu)
                    gui_chunk(d1)
                    gui_chunk(d2[:2500])
                    time.sleep(0.05)
                    gui_chunk(d2[2500:])
                else:
                    for part, stop in (("Xin ", False), ("chào ", False), ("VBHC.\n", True)):
                        gui_chunk(f"data: {json.dumps({'content': part, 'stop': stop}, ensure_ascii=False)}\n\n".encode("utf-8"))
                if chunked:
                    self.wfile.write(b"0\r\n\r\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

    sv = _MayChuThu(("127.0.0.1", 0), Handler)
    cong = sv.server_address[1]
    t = threading.Thread(target=sv.serve_forever, daemon=True)
    t.start()
    return sv, cong


def main() -> int:
    loi_dem = 0

    def kiem(ten: str, dk: bool):
        nonlocal loi_dem
        print(("ĐẠT " if dk else "HỎNG") + " " + ten)
        if not dk:
            loi_dem += 1

    luu: list[dict] = []
    che_do: dict = {"mode": "nhanh", "chunked": True}
    sv, cong = _tao_server(luu, che_do)
    try:
        MayLlama = ML.tao_lop(loi)
        may = MayLlama(cong=cong, khoa=KHOA)

        # 1. Sinh chunked + tham số A0
        out = may._sinh("de thu", 1800)
        kiem("sinh chunked nhận đủ chữ", out == "Xin chào VBHC.\n")
        yc = luu[-1]
        b = yc["body"]
        kiem("gửi đúng Bearer token", yc["auth"] == f"Bearer {KHOA}")
        kiem(
            "giữ đúng bộ tham số A0 cho _sinh",
            b["stream"] is True
            and b["n_predict"] == 1800
            and b["repeat_penalty"] == 1.1
            and b["repeat_last_n"] == 64
            and b["temperature"] == 0.0
            and b["top_k"] == 1
            and b["cache_prompt"] is True,
        )

        # 2. Trích dùng stream: true + gom chữ + giữ tham số A0
        che_do.update(mode="trich", chunked=True)
        kq_tr = may.trich_thong_tin("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nSố: 12/UBND-TH\nV/v thử nghiệm trích")
        yc_tr = luu[-1]["body"]
        kiem("trich_thong_tin gửi stream=True", yc_tr["stream"] is True)
        kiem(
            "trich_thong_tin giữ tham số A0",
            yc_tr["n_predict"] == 320 and yc_tr["temperature"] == 0.0 and yc_tr["top_k"] == 1 and yc_tr["repeat_penalty"] == 1.0,
        )
        kiem("trich_thong_tin gom đủ 4 trường", kq_tr["truong"] is not None and kq_tr["truong"]["so_ky_hieu"] == "12/UBND-TH")

        # 3. Sửa chỗ cắt lặp dùng max(len(tien_to), k)
        che_do.update(mode="lap_trong_tien_to", chunked=False)
        goc_khoi_lap = loi.chan_lap.khoi_lap
        try:
            loi.chan_lap.khoi_lap = lambda s: 3  # cố tình trả k < len(tien_to)
            tien_to = "Đoạn tiền tố dài hơn 3 ký tự\n"
            tl = may._sinh("de", 260, tien_to=tien_to)
            kiem("cắt lặp với k < len(tien_to) không cắt ngược vào tiền tố (ra chuỗi rỗng, không lấy sai đuôi)", tl == "")
            kiem("bật cờ _cat_lap khi cắt lặp", getattr(may, "_cat_lap", False) is True)
        finally:
            loi.chan_lap.khoi_lap = goc_khoi_lap

        # 4. Dừng khi đang chờ tiêu đề HTTP (< 2s)
        che_do.update(mode="cho_tieu_de", chunked=False)
        may.xoa_co_dung()
        t_dung = threading.Timer(0.2, may.dung)
        t_dung.start()
        t0 = time.monotonic()
        bi_dung = False
        try:
            may._sinh("de", 100)
        except ML.DaDung:
            bi_dung = True
        dt = time.monotonic() - t0
        kiem(f"dừng ở pha chờ tiêu đề HTTP trong {dt:.2f}s (< 2s)", bi_dung and dt < 2.0)

        # 5. Dừng khi đang chờ chữ đầu (< 2s)
        che_do.update(mode="cho_chu_dau", chunked=False)
        may.xoa_co_dung()
        threading.Timer(0.2, may.dung).start()
        t0 = time.monotonic()
        bi_dung = False
        try:
            may._sinh("de", 100)
        except ML.DaDung:
            bi_dung = True
        dt = time.monotonic() - t0
        kiem(f"dừng ở pha chờ chữ đầu trong {dt:.2f}s (< 2s)", bi_dung and dt < 2.0)

        # 6. Dừng khi đang phát chữ (< 2s, giữ phần chữ đã nhận)
        che_do.update(mode="phat_cham", chunked=True)
        may.xoa_co_dung()
        threading.Timer(0.45, may.dung).start()
        t0 = time.monotonic()
        van_dung = ""
        bi_dung = False
        try:
            may._sinh("de", 100)
        except ML.DaDung as e:
            bi_dung = True
            van_dung = e.toan_van
        dt = time.monotonic() - t0
        kiem(f"dừng ở pha đang phát chữ trong {dt:.2f}s (< 2s), có chữ={van_dung!r}", bi_dung and dt < 2.0 and "tu0" in van_dung)

        # 7. Dừng bằng chỉ bật co_dung.set() (không đóng socket trực tiếp) -> vòng đọc 0.25s tự thoát < 1s
        che_do.update(mode="cho_chu_dau", chunked=False)
        may.xoa_co_dung()
        threading.Timer(0.15, may.co_dung.set).start()
        t0 = time.monotonic()
        bi_dung = False
        try:
            may._sinh("de", 100)
        except ML.DaDung:
            bi_dung = True
        dt = time.monotonic() - t0
        kiem(f"hạn đọc socket 0,25s tự kiểm cờ dừng thoát trong {dt:.2f}s (< 1s)", bi_dung and dt < 1.0)

        # 8. sua_dau_trang giữ nguyên
        s_sai = "CỌNG HÒA XÃ HỌI CHỦ NGHĨA VIỆT NAM\nĐộc lạp - Tự do - Hạnh phuc\nNội dung."
        s_sua = ML.sua_dau_trang(s_sai)
        kiem("sua_dau_trang sửa đúng Quốc hiệu, Tiêu ngữ", ML.QUOC_HIEU in s_sua and ML.TIEU_NGU in s_sua)

        # 9. Hồi quy lỗi b01f5e4a: chunked SSE bị cắt giữa dòng (> 4096 byte) không được quay vô hạn
        che_do.update(mode="chunk_cat_giua_dong", chunked=True)
        may.xoa_co_dung()
        t_ch = time.monotonic()
        ket_ch = [""]
        loi_ch = [None]

        def _chay_ch():
            try:
                ket_ch[0] = may._sinh("de", 100)
            except Exception as e:
                loi_ch[0] = e

        th = threading.Thread(target=_chay_ch, daemon=True)
        th.start()
        th.join(timeout=2.5)
        if th.is_alive():
            may.dung()
            th.join(timeout=1.0)
        dt_ch = time.monotonic() - t_ch
        kiem(
            f"chunked SSE cắt giữa dòng > 4096 byte không treo vô hạn (kq={ket_ch[0]!r}, dt={dt_ch:.2f}s, err={loi_ch[0]!r})",
            not th.is_alive() and loi_ch[0] is None and ket_ch[0] == "AB",
        )
    finally:
        sv.shutdown()
        sv.server_close()

    print("TONG KET thu_may_llama:", "DAT" if loi_dem == 0 else f"HONG ({loi_dem})")
    return 1 if loi_dem else 0


if __name__ == "__main__":
    raise SystemExit(main())
