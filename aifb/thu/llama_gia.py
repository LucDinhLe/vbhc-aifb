"""Máy chủ llama-server giả gọn nhẹ dùng cho bài thử worker (không cần mô hình thật).

Nhận đúng bộ cờ của llama-server:
  -m <mo_hinh> --lora <lora> --host 127.0.0.1 --port <cong> --api-key <khoa> --alias <alias>
  --no-webui -c 8192 -np 1 -ngl <so> --cache-ram 0

Đọc cấu hình bài thử từ <mo_hinh>.cfg.json (nếu có) để mô phỏng:
- lỗi Vulkan trên GPU (-ngl > 0) để thử lùi CPU (-ngl 0),
- phát chữ chậm dạng SSE (pha chờ chữ đầu, pha đang phát chữ, pha trích),
- ghi PID và đối số đã nhận để bài thử kiểm Job Object KILL_ON_JOB_CLOSE.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


VAN_BAN_MAU = (
    "ỦY BAN NHÂN DÂN TỈNH HƯNG YÊN\n"
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
    "Độc lập - Tự do - Hạnh phúc\n"
    "Số: 12/UBND-TH\n"
    "Hưng Yên, ngày 15 tháng 8 năm 2025\n"
    "V/v triển khai nhiệm vụ chuyển đổi số\n\n"
    "Kính gửi: Các sở, ban, ngành tỉnh.\n\n"
    "Căn cứ Nghị định số 30/2020/NĐ-CP ngày 05 tháng 3 năm 2020 của Chính phủ về công tác văn thư;\n"
    "Ủy ban nhân dân tỉnh đề nghị các cơ quan khẩn trương tổ chức thực hiện theo đúng tiến độ./.\n\n"
    "Nơi nhận:\n"
    "- Như trên;\n"
    "- Lưu: VT.\n"
    "CHỦ TỊCH\n"
    "Nguyễn Văn A"
)

THAN_JSON_MAU = json.dumps(
    {
        "mo_dau": "Thực hiện chỉ đạo của Ủy ban nhân dân tỉnh Hưng Yên, đề nghị các cơ quan triển khai:",
        "muc": [
            "Tổ chức rà soát, triển khai nhiệm vụ chuyển đổi số đúng tiến độ trước ngày 30/09/2025.",
            "Báo cáo kết quả thực hiện về Ủy ban nhân dân tỉnh Hưng Yên.",
        ],
        "ket": "Đề nghị các sở, ban, ngành tỉnh nghiêm túc thực hiện.",
    },
    ensure_ascii=False,
)

TRICH_MAU = json.dumps(
    {
        "so_ky_hieu": "12/UBND-TH",
        "ngay_ban_hanh": "2025-08-15",
        "loai_van_ban": "Công văn",
        "trich_yeu": "V/v triển khai nhiệm vụ chuyển đổi số",
    },
    ensure_ascii=False,
)


class _MayChuGia(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _doc_cau_hinh(mo_hinh: str) -> dict:
    p = Path(mo_hinh + ".cfg.json")
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-m", required=True)
    ap.add_argument("--lora", required=True)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--api-key", required=True)
    ap.add_argument("--alias", required=True)
    ap.add_argument("--no-webui", action="store_true")
    ap.add_argument("-c", type=int, default=8192)
    ap.add_argument("-np", type=int, default=1)
    ap.add_argument("-ngl", type=int, default=0)
    ap.add_argument("--cache-ram", type=int, default=0)
    args = ap.parse_args()

    cfg = _doc_cau_hinh(args.m)

    # Ghi nhật ký đối số và PID cho bài thử kiểm tra
    ghi_log = cfg.get("log_khoi_chay")
    if ghi_log:
        dong = json.dumps(
            {
                "pid": os.getpid(),
                "argv": sys.argv[1:],
                "ngl": args.ngl,
                "port": args.port,
                "alias": args.alias,
                "api_key_len": len(args.api_key),
                "cache_ram": args.cache_ram,
                "c": args.c,
                "np": args.np,
                "no_webui": args.no_webui,
            },
            ensure_ascii=False,
        )
        with open(ghi_log, "a", encoding="utf-8") as f:
            f.write(dong + "\n")

    if cfg.get("loi_gpu") and args.ngl > 0:
        sys.stderr.write("ggml_vulkan: Failed to initialize Vulkan (vulkan-1.dll)\n")
        sys.stderr.flush()
        return 1

    if cfg.get("pid_tep"):
        Path(cfg["pid_tep"]).write_text(str(os.getpid()), encoding="utf-8")

    tre_khoi_dong = float(cfg.get("tre_khoi_dong") or 0)
    if tre_khoi_dong > 0:
        time.sleep(tre_khoi_dong)

    khoa_dung = f"Bearer {args.api_key}"
    alias = args.alias
    mo_hinh_path = args.m

    class XuLy(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _kiem_khoa(self) -> bool:
            if self.headers.get("Authorization") != khoa_dung:
                self.send_response(401)
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                return False
            return True

        def do_GET(self):
            if not self._kiem_khoa():
                return
            if self.path == "/v1/models":
                nd = json.dumps({"object": "list", "data": [{"id": alias, "object": "model"}]}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(nd)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(nd)
                return
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.send_header("Connection", "close")
            self.end_headers()

        def do_POST(self):
            if not self._kiem_khoa():
                return
            if self.path != "/completion":
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                return

            n = int(self.headers.get("Content-Length") or 0)
            req = json.loads(self.rfile.read(n).decode("utf-8"))
            if req.get("stream") is not True:
                err = b'{"error":"yeu cau stream=true"}'
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(err)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(err)
                return

            # Đọc lại cấu hình động ở mỗi lần gọi để bài thử đổi pha không cần khởi động lại máy chủ
            cfg_now = _doc_cau_hinh(mo_hinh_path)
            prompt = str(req.get("prompt") or "")
            la_trich = "Đọc văn bản và trả về JSON với đúng bốn khóa" in prompt
            la_soan_json = isinstance(req.get("json_schema"), dict)

            if la_trich:
                che_do = cfg_now.get("che_do_trich", "nhanh")
            else:
                che_do = cfg_now.get("che_do_soan", "nhanh")

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "close")
            self.end_headers()

            def gui_sse(obj: dict):
                raw = f"data: {json.dumps(obj, ensure_ascii=False)}\n\n".encode("utf-8")
                self.wfile.write(f"{len(raw):x}\r\n".encode("ascii") + raw + b"\r\n")
                self.wfile.flush()

            try:
                if che_do == "cho_chu_dau":
                    # Chờ 8 giây không phát chữ (mô phỏng đọc lời nhắc lâu)
                    for _ in range(80):
                        time.sleep(0.1)
                    gui_sse({"content": "muon", "stop": True})
                elif che_do == "phat_cham":
                    chu_mau = TRICH_MAU if la_trich else (THAN_JSON_MAU if la_soan_json else VAN_BAN_MAU)
                    buoc = 8
                    for i in range(0, len(chu_mau), buoc):
                        manh = chu_mau[i:i + buoc]
                        gui_sse({"content": manh, "stop": False})
                        time.sleep(0.12)
                    gui_sse({"content": "", "stop": True})
                else:
                    chu_mau = TRICH_MAU if la_trich else (THAN_JSON_MAU if la_soan_json else VAN_BAN_MAU)
                    buoc = 40
                    for i in range(0, len(chu_mau), buoc):
                        manh = chu_mau[i:i + buoc]
                        het = (i + buoc >= len(chu_mau))
                        gui_sse({"content": manh, "stop": het, "timings": {"predicted_n": 20} if het else None})
                        time.sleep(0.01)
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass

    sv = _MayChuGia((args.host, args.port), XuLy)
    try:
        sv.serve_forever(poll_interval=0.1)
    except KeyboardInterrupt:
        pass
    finally:
        sv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
