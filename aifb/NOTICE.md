# Phần thêm của AI for Boss trên nhánh `aifb`

Nhánh này là bản fork có quản lý của [nclamvn/vbhc-benchmark](https://github.com/nclamvn/vbhc-benchmark) (tác giả anh Lâm), dùng cho tiện ích Soạn thảo văn bản hành chính chạy trên máy của AI for Boss. Mã giữ giấy phép Apache 2.0, dữ liệu giữ CC BY 4.0 như repo gốc. Nhánh `main` chỉ để khớp repo gốc.

## Đã thêm hoặc sửa so với repo gốc (commit `19481ff`)

- `scripts/chan_lap.py`: bộ chặn lặp bắt thêm lặp liền dòng, lặp xen kẽ, lặp đánh số, lặp khung; có ca âm chống cắt nhầm văn bản hành chính hợp lệ (`scripts/thu/thu_rang_chan_lap.py`).
- `ban_soan_thao/loi.py`: sau khi cắt lặp hoặc bản cụt vì hết token, viết tiếp đúng phần còn thiếu (các Điều, Nơi nhận, người ký) mà không lặp lại đoạn đã có (`scripts/thu/thu_rang_viet_tiep.py`).
- `aifb/a0/may_llama.py`: lớp `MayLlama` chạy mô hình qua `llama-server` (llama.cpp) thay cho MLX, để chạy trên Windows; sửa cứng Quốc hiệu và Tiêu ngữ ở phần đầu văn bản.
- `aifb/a0/chuyen_lora_gguf.py`: chuyển bộ tinh chỉnh MLX `mo_hinh/vbhc_v1_8b` sang LoRA GGUF (chỉ dùng thư viện chuẩn, kiểm SHA-256, alpha 320).
- `aifb/a0/a0_kiem_nhanh.py`, `aifb/a0/a0_buoc2.py`: bộ đo A0 trên Windows, so với kết quả Mac đã công bố.
- `aifb/a0/KET-QUA-BUOC-5-WINDOWS.md`: kết quả đo ngày 14 và 15/12/2026, Qwen3-8B Q4_K_M kèm bộ tinh chỉnh trên GPU tích hợp Intel Arc (Vulkan).

Các thay đổi do ChatGPT (Codex) và Gemini (Antigravity) làm theo phiếu, Claude kiểm và gộp, anh Lê Đình Lực duyệt.
