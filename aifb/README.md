# Phần mở rộng AI for Boss (`aifb/`)

Thư mục này chứa lớp chạy mô hình VBHC v1 8B qua `llama-server` trên Windows và Linux, công cụ chuyển bộ tinh chỉnh MLX sang định dạng LoRA GGUF, và bộ đo cổng chất lượng A0 cho nhánh `aifb` của kho fork `LucDinhLe/vbhc-aifb`. Toàn bộ mã trong thư mục này chỉ dùng thư viện chuẩn của Python 3.11 trở lên và giữ giấy phép Apache 2.0 như kho gốc.

## Thành phần

| Tệp | Chức năng |
| --- | --- |
| `may_llama.py` | Lớp `MayLlama` kế thừa `ban_soan_thao/loi.py::May`, thay phần gọi `mlx_lm` bằng HTTP tới `llama-server` trên `127.0.0.1` kèm khoá API. Giữ nguyên đường soạn, chặn lặp khối, viết tiếp, hậu kiểm, điền căn cứ và trích thông tin. Bổ sung `sua_dau_trang` sửa cứng Quốc hiệu và Tiêu ngữ ở 12 dòng đầu văn bản. |
| `chuyen_lora_gguf.py` | Chuyển bộ tinh chỉnh MLX trong `mo_hinh/vbhc_v1_8b/` (`nclam/vbhc-v1-8b`) sang tệp LoRA GGUF v3 nạp được bởi `llama.cpp`, tự kiểm SHA-256 trước khi chuyển. |
| `a0_kiem_nhanh.py` | Bộ đo A0 bước 1: kiểm nhanh 3 đề soạn, 3 đề trích và lượt đối chứng không có LoRA để xác nhận tệp LoRA GGUF khớp bản MLX. |
| `a0_buoc2.py` | Bộ đo A0 bước 2: chạy độc lập từng pha `lich_su` (41 đề m3), `trich` (150 đề m3), `phat_hanh` (153 đề m12) và `tong_hop` xét cổng A0 so với kết quả Mac đã công bố. |
| `NOTICE.md` | Liệt kê phần AI for Boss thêm và sửa, ghi nguồn tác giả gốc, giấy phép mã nguồn, giấy phép dữ liệu và đánh dấu tệp LoRA GGUF đã chuyển đổi. |

## 1. Chuyển bộ tinh chỉnh MLX sang LoRA GGUF

Chạy từ thư mục gốc của kho (hoặc truyền đường dẫn qua tham số `--nguon`, `--ra`, hoặc biến môi trường `VBHC_LORA_NGUON`, `VBHC_LORA_RA`):

```bash
python aifb/chuyen_lora_gguf.py --nguon mo_hinh/vbhc_v1_8b --ra ./vbhc-v1-8b-lora.gguf
```

Tệp chuyển kiểm tra mã băm của `adapters.safetensors` với `SHA256SUMS`, chuyển vị 112 cặp ma trận LoRA của 16 lớp cuối (từ lớp 20 đến lớp 35), và ghi `adapter.lora.alpha = 320.0` để tỷ số `alpha / rank` bằng đúng hệ số `scale = 20` của MLX.

## 2. Chạy `llama-server` với `--lora`

Tải riêng mô hình gốc Qwen3-8B định dạng GGUF (đã đo với bản nén `Qwen3-8B-Q4_K_M.gguf`, Apache 2.0) và tệp chạy `llama-server` của `llama.cpp`. Khởi chạy máy chủ chỉ lắng nghe cục bộ kèm khoá API và bộ tinh chỉnh:

```bash
llama-server \
  -m /duong-dan/Qwen3-8B-Q4_K_M.gguf \
  --lora /duong-dan/vbhc-v1-8b-lora.gguf \
  --host 127.0.0.1 \
  --port 8080 \
  --api-key <khoa-ngau-nhien> \
  -c 8192 \
  -np 1 \
  -ngl 99
```

Đặt `-ngl 0` để chạy hoàn toàn trên CPU, hoặc `-ngl 99` để đẩy toàn bộ lớp lên GPU (ví dụ bản `llama.cpp` biên dịch Vulkan trên Windows). Lớp `MayLlama` gọi `/completion` với `Authorization: Bearer <khoa>` và chỉ giao tiếp với địa chỉ cục bộ `127.0.0.1`.

## 3. Chạy bộ đo A0

Cả hai tập lệnh đo nhận đường dẫn qua tham số dòng lệnh hoặc biến môi trường (`VBHC_REPO`, `VBHC_LLAMA_SERVER`, `VBHC_MODEL_GOC`, `VBHC_LORA_GGUF`, `VBHC_KET_QUA`, `VBHC_TAM`). Khi chạy trong kho, `--repo` tự nhận thư mục gốc của kho; `--ra` và `--tam` có mặc định cục bộ.

**A0 bước 1 (kiểm nhanh):**

```bash
python aifb/a0_kiem_nhanh.py \
  --server /duong-dan/llama-server \
  --goc /duong-dan/Qwen3-8B-Q4_K_M.gguf \
  --lora /duong-dan/vbhc-v1-8b-lora.gguf \
  --ra ./ket-qua-a0-buoc-1 \
  --ngl 99
```

**A0 bước 2 (đo bộ đề lớn và xét cổng):**

Chạy từng pha theo thứ tự; mỗi đề xong được ghi ngay vào tệp JSONL nên dừng giữa chừng chạy lại sẽ tiếp tục từ đề còn thiếu.

```bash
python aifb/a0_buoc2.py lich_su   --server /duong-dan/llama-server --goc /duong-dan/Qwen3-8B-Q4_K_M.gguf --lora /duong-dan/vbhc-v1-8b-lora.gguf --ra ./ket-qua-a0-buoc-2 --ngl 99
python aifb/a0_buoc2.py trich     --server /duong-dan/llama-server --goc /duong-dan/Qwen3-8B-Q4_K_M.gguf --lora /duong-dan/vbhc-v1-8b-lora.gguf --ra ./ket-qua-a0-buoc-2 --ngl 99
python aifb/a0_buoc2.py phat_hanh --server /duong-dan/llama-server --goc /duong-dan/Qwen3-8B-Q4_K_M.gguf --lora /duong-dan/vbhc-v1-8b-lora.gguf --ra ./ket-qua-a0-buoc-2 --ngl 99
python aifb/a0_buoc2.py tong_hop  --ra ./ket-qua-a0-buoc-2
```

## 4. Kết quả cổng A0 (bước 5)

**Kết luận:** Cổng A0 **QUA** (6/6 tiêu chí soạn đều đạt).

**Điều kiện đo:**
- Ngày đo: bắt đầu 14/12/2026 18:10, hoàn tất tổng hợp ngày 15/12/2026 00:58 (UTC+7).
- Máy đo: Windows 10/11 x86_64 (`Windows-10-10.0.26300-SP0`), CPU `Intel64 Family 6 Model 170 Stepping 4, GenuineIntel` (22 luồng logic), RAM 31,4 GB.
- Cấu hình chạy: `llama-server` bản Vulkan build 13101 (`commit 882eca0e0`, Clang 22.1.8, Windows x86_64), `-ngl 99`, mô hình `Qwen3-8B-Q4_K_M.gguf`, bộ tinh chỉnh `vbhc-v1-8b-lora.gguf`, bộ chặn lặp S1c và `sua_dau_trang`.

**Các tiêu chí cổng A0 đã đạt:**
- Đạt: Bài sạch cấu hình lịch sử (4 loại) không dưới mốc Mac
- Đạt: Điểm thể thức T1 không thấp hơn Mac quá 2 điểm
- Đạt: Quốc hiệu, tiêu ngữ sai không nhiều hơn Mac quá 1 bài
- Đạt: Lặp nặng không nhiều hơn Mac quá 1 bài
- Đạt: Thời gian lượt nóng: trung vị dưới 3 phút
- Đạt: Thời gian lượt nóng: 9/10 bài dưới 4 phút

### Cấu hình lịch sử, 40 đề bốn loại hỗ trợ

| Chỉ số | Windows | Mac |
| --- | --- | --- |
| Bài sạch | 34/40 | 34/40 |
| Điểm T1 (máy chấm) | 97.5 | 97.8 |
| Điểm thể thức T1 | 95.8 | 89.5 |
| Quốc hiệu sai | 0 | 0 |
| Tiêu ngữ sai | 0 | 0 |
| Lặp nặng (trên 20% dòng) | 0 | 5 |

Thời gian lượt nóng: trung vị 109.2 giây, 9/10 dưới 183.9 giây, lâu nhất 249.7 giây; dưới 3 phút 35/39, dưới 4 phút 38/39. Sinh 9.82 token/giây, chờ chữ đầu 7.7 giây. Viết tiếp "Nơi nhận": 16 bài.

### Cấu hình phát hành, bộ đề m12 (153 đề)

| Chỉ số | Windows | Mac |
| --- | --- | --- |
| Bài sạch | 134/153 | 141/153 |
| Điểm T1 (máy chấm) | 96.7 | 98.3 |
| Điểm thể thức T1 | 96.9 | 94.3 |
| Quốc hiệu sai | 2 | 0 |
| Tiêu ngữ sai | 2 | 0 |
| Lặp nặng (trên 20% dòng) | 1 | 9 |

Thời gian lượt nóng: trung vị 110.7 giây, 9/10 dưới 214.7 giây, lâu nhất 372.3 giây; dưới 3 phút 128/152, dưới 4 phút 139/152. Sinh 6.3 token/giây, chờ chữ đầu 11.0 giây. Viết tiếp "Nơi nhận": 51 bài.

Ghi chú về pha trích: bước 5 chỉ chạy lại hai pha soạn vì S1c và `sua_dau_trang` chỉ tác động vào phần soạn. Pha trích 150 đề đã đo trước đó ngày 13/12/2026 trên cùng máy và cùng bộ tệp Q4_K_M kèm LoRA GGUF, đạt 135/150 trùng từng ký tự bản Mac, đủ 4 trường 150/150, đúng cả 4 trường 119/150, điểm T3 99.5 (bằng Mac 99.5), trung vị 27.7 giây mỗi lần trích.

## 5. Giới hạn

- **Phạm vi năm của bộ kiểm trung thực:** `scripts/kiem_trung_thuc.py` chỉ xét viện dẫn văn bản ban hành từ năm 2020 đến năm 2026 (`2020 <= nam_xet <= 2026`). Mọi viện dẫn ngoài khoảng này, bao gồm văn bản từ năm 2027 trở đi, đều bị đánh dấu `khong_kiem_duoc` để người soạn tự tra cứu. Dữ liệu bộ máy hành chính trong `sot/` cũng dừng ở cuối năm 2026.
- **Loại văn bản hỗ trợ:** mô hình v6 chỉ học bốn loại văn bản (Công văn, Thông báo, Quyết định cá biệt, Công điện). Các loại khác bị lõi `Loi` từ chối ở chế độ mặc định.
- **Sai khác lượng tử hoá:** bộ tinh chỉnh học trên nền MLX 4-bit và được nạp trên nền GGUF `Q4_K_M` của `llama.cpp`, nên từng ký tự đầu ra khác bản Mac dù giữ mức điểm và độ sạch tương đương.
- **Chất lượng trên văn bản năm 2026 và cần người rà soát:** lõi `Loi` cảnh báo tỷ lệ sạch thấp hơn đối với văn bản từ năm 2026 trở đi. Mọi bản nháp đều cần người có thẩm quyền rà soát, chỉnh sửa và chịu trách nhiệm trước khi ký ban hành.
