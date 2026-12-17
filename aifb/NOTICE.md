# Thông báo thay đổi và ghi nguồn (NOTICE)

Nhánh `aifb` của kho fork `LucDinhLe/vbhc-aifb` xây dựng trên nền kho gốc `nclamvn/vbhc-benchmark` tại commit `19481ff` (QĐ-55).

## 1. Nguồn gốc và tác giả gốc

- **Dự án gốc:** VBHC (Bộ dữ liệu, bộ đánh giá, mô hình và Bàn soạn thảo văn bản hành chính tiếng Việt) của tác giả **Nguyễn Cảnh Lâm** (`https://github.com/nclamvn/vbhc-benchmark`).
- **Bộ tinh chỉnh gốc trên Hugging Face:** `nclam/vbhc-v1-8b` (bản MLX, trùng `mo_hinh/vbhc_v1_8b/` trong kho).
- **Bộ dữ liệu gốc trên Hugging Face:** `nclam/vbhc`.
- **Mô hình nền:** Qwen3-8B của Alibaba Cloud (8,2 tỷ tham số, giấy phép Apache 2.0).

## 2. Phần do AI for Boss sửa trên tệp của tác giả gốc

Mọi chỉnh sửa trên tệp của kho gốc đều giữ nguyên giấy phép Apache 2.0:

- `scripts/chan_lap.py` (các commit S1, S1b, S1c): mở rộng bộ phát hiện lặp khối cho bản chạy lượng tử hoá Q4 trên `llama.cpp` (bắt lặp không có dòng trống, lặp xen kẽ, lặp đánh số, lặp khung, chặn lặp ngược); bổ sung điều kiện tránh cắt nhầm tiêu đề cột bảng lặp nhiều trang và câu đơn lặp ở các mục khác nhau.
- `ban_soan_thao/loi.py` (các commit S1b, S1c): bổ sung cơ chế viết tiếp phần còn thiếu sau khi bộ chặn lặp cắt giữa bài hoặc khi bản nháp bị cụt do chạm giới hạn token (`de_viet_tiep`, `viet_tiep_sau_cat`), khử dòng trùng đầu khi ghép, chạy lại `chan_lap.cat_lap` trên toàn văn ghép và giữ bước chốt "Nơi nhận" làm dự phòng.

## 3. Phần do AI for Boss thêm mới

Mọi tệp thêm mới dưới đây được phát hành theo giấy phép Apache 2.0 như kho gốc:

- `scripts/thu/thu_rang_chan_lap.py`: bộ phép thử không cần mô hình cho bộ chặn lặp mở rộng trong `scripts/chan_lap.py`.
- `scripts/thu/thu_rang_viet_tiep.py`: bộ phép thử không cần mô hình cho luồng viết tiếp sau cắt lặp và bản cụt token trong `ban_soan_thao/loi.py`.
- `aifb/may_llama.py`: lớp `MayLlama` kế thừa `ban_soan_thao/loi.py::May` để gọi `llama-server` qua `127.0.0.1` kèm khoá API, hỗ trợ `stream: true` cho cả soạn và trích, cờ dừng `threading.Event` với hạn socket 0,25 giây, cắt lặp dùng `max(len(tien_to), k)` và hàm `sua_dau_trang` sửa cứng Quốc hiệu, Tiêu ngữ ở phần đầu văn bản.
- `aifb/ma.py` và `aifb/MA.md`: bảng mã giao thức đầy đủ cho `TuChoi`, `canh_bao`, các mục kiểm, lý do `chua_kiem_duoc`, lỗi máy chạy, trích, xuất, worker và gói; kèm câu mẫu tiếng Việt và tiếng Anh.
- `aifb/kiem_lai.py`: bộ kiểm chỉ đọc trên văn bản hiện tại dựa trên các bộ kiểm của kho gốc, không sửa chữ văn bản, trả danh sách mục chuẩn giao thức kèm `mocDuLieu` đọc từ tệp dữ liệu trong gói.
- `aifb/khoi.py`: bản chuyển phần dựng cây khối của `ban_soan_thao/vb.js` sang Python thuần thư viện chuẩn để dựng cây khối gửi `ban_soan_thao/xuat_docx.py::tao_khoi()`.
- `aifb/worker.py`: worker Python chạy dưới cờ `-I -S -X utf8`, giao tiếp JSON từng dòng với tiến trình chính Electron, móc `sys.addaudithook` giới hạn kết nối mạng ở `127.0.0.1:<cổng llama-server>`, quản lý `llama-server` trong Windows Job Object `KILL_ON_JOB_CLOSE` (bằng ctypes thuần Win32) kèm lùi CPU khi lỗi GPU, và hỗ trợ dừng trên luồng đọc stdin riêng.
- `aifb/thu/`: bộ bài thử không cần mô hình thật (`thu_may_llama.py`, `thu_kiem_lai.py`, `thu_khoi.py`, `llama_gia.py`, `thu_worker.py`).
- `aifb/chuyen_lora_gguf.py`: công cụ chuyển bộ tinh chỉnh MLX sang định dạng LoRA GGUF v3 cho `llama.cpp`.
- `aifb/a0_kiem_nhanh.py`: tập lệnh đo A0 bước 1 (kiểm nhanh 3 đề soạn, 3 đề trích, đối chứng không LoRA).
- `aifb/a0_buoc2.py`: tập lệnh đo A0 bước 2 (cấu hình lịch sử m3, trích 150 đề m3, cấu hình phát hành m12 và tổng hợp cổng A0).
- `aifb/README.md` và `aifb/NOTICE.md`.

## 4. Đánh dấu tệp LoRA GGUF đã chuyển đổi

Tệp LoRA GGUF tạo ra bằng `aifb/chuyen_lora_gguf.py` (ví dụ `vbhc-v1-8b-lora.gguf`) là **tệp đã chuyển đổi** (converted artifact) từ bộ tinh chỉnh MLX gốc `nclam/vbhc-v1-8b` (`mo_hinh/vbhc_v1_8b/adapters.safetensors`, SHA-256 `85853165274940347d555724e8afc76290c77e6cdb79679b7baff322b6c649eb`).

- Thay đổi khi chuyển đổi: chuyển vị trọng số `lora_a`, `lora_b` từ bố cục MLX sang bố cục GGUF v3 cho `llama.cpp`, giữ kiểu dữ liệu F32, đặt `adapter.lora.alpha = 320.0` (tương ứng `scale * rank = 20 * 16`), ghi siêu dữ liệu nguồn trong phần đầu tệp GGUF.
- Giấy phép của tệp đã chuyển đổi: **Apache 2.0**, giữ nguyên giấy phép và ghi nguồn của `nclam/vbhc-v1-8b` và mô hình nền Qwen3-8B.
- Kho mã nguồn này không lưu trữ tệp `.gguf` hay mô hình nhị phân.

## 5. Giấy phép mã nguồn, dữ liệu và thành phần bên thứ ba

### Mã nguồn
Toàn bộ mã nguồn trong kho gốc và phần mở rộng của AI for Boss tuân theo giấy phép **Apache License, Version 2.0** (toàn văn ở tệp `LICENSE` tại thư mục gốc của kho).

### Dữ liệu
Dữ liệu do dự án VBHC tạo ra tuân theo giấy phép **Creative Commons Attribution 4.0 International (CC BY 4.0)** (toàn văn và quy định chi tiết ở tệp `LICENSE-DATA.md` tại thư mục gốc của kho). Khi sử dụng lại dữ liệu, giữ đầy đủ ghi nguồn sau:

- Dự án VBHC: "Bộ dữ liệu văn bản hành chính VBHC (Nguyễn Cảnh Lâm, 2026), CC BY 4.0".
- Các cổng thông tin nguồn theo quy chế từng cổng:
  - `vanban.chinhphu.vn`, `datafiles.chinhphu.vn`: "Nguồn: Cổng Thông tin điện tử Chính phủ" hoặc "www.chinhphu.vn".
  - `thainguyen.gov.vn`: "Nguồn: Cổng Thông tin điện tử tỉnh Thái Nguyên".
  - `hungyen.gov.vn`: "Nguồn: Cổng Thông tin điện tử tỉnh Hưng Yên".
  - `tracuuvanban.quangtri.gov.vn`: "Nguồn: Hệ thống tra cứu văn bản tỉnh Quảng Trị".
- Chỉ mục viện dẫn mở rộng (`m11/`): sử dụng dữ liệu từ `th1nhng0/vietnamese-legal-documents` (Thịnh Ngô, nguồn `vbpl.vn` của Bộ Tư pháp), giấy phép CC BY 4.0.
- Quy định về thông tin cá nhân: toàn văn công khai đã được che thông tin cá nhân của người dân; người dùng lại không được tìm cách khôi phục thông tin đã che.

### Bộ chạy bên thứ ba (ngoài kho)
`llama-server` thuộc dự án `llama.cpp`, phát hành theo giấy phép **MIT**, được tải và chạy riêng ngoài kho này.
