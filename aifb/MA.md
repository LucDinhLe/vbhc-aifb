# Bảng mã tiện ích Văn bản hành chính (`aifb/MA.md`)

Tài liệu khai báo đầy đủ mã trả về từ worker Python (`vbhc/aifb/worker.py`) theo mục 5 của `GIAO-THUC-WORKER-VBHC.md`. Giao diện đặt khoá dịch `vbhc.ma.<mã>` (và `vbhc.lyDo.<lý do>` cho `thamSo.lyDo` ở mục `chua_kiem_duoc`). Mã lạ chưa có trong bảng dịch hiện câu chung theo ngôn ngữ giao diện.

## 1. Từ chối đầu vào (`tu_choi.*`)

| Mã | `thamSo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- | --- |
| `tu_choi.loai_ngoai_pham_vi` | `loai` | Loại văn bản "{loai}" nằm ngoài bốn loại được hỗ trợ (Công văn, Thông báo, Quyết định (cá biệt), Công điện). | Document type "{loai}" is outside the four supported types (Official Letter, Notice, Individual Decision, Official Telegram). |
| `tu_choi.thieu_truong` | `truong` | Thiếu thông tin bắt buộc ở trường "{truong}". | Missing required field "{truong}". |
| `tu_choi.so_ky_hieu_sai_dang` | `soKyHieu` | Số, ký hiệu "{soKyHieu}" chưa đúng dạng `<số>/<ký hiệu>` (ví dụ 145/TB-UBND). | Document number "{soKyHieu}" does not match `<number>/<code-agency>` format (e.g. 145/TB-UBND). |
| `tu_choi.ngay_sai_dang` | `ngay` | Ngày ban hành "{ngay}" không hợp lệ (cần đúng dạng dd/mm/yyyy). | Issue date "{ngay}" is invalid (expected dd/mm/yyyy). |
| `tu_choi.ngay_truoc_nd30` | `moc` | Ngày ban hành trước 05/03/2020: Nghị định 30/2020/NĐ-CP chưa có hiệu lực, nằm ngoài phạm vi dữ liệu. | Issue date is before 05/03/2020: Decree 30/2020/ND-CP was not yet in effect and is outside data scope. |
| `tu_choi.y_chi_dao_qua_dai` | `toiDa` | Ô ý chỉ đạo vượt quá {toiDa} ký tự; hãy rút gọn, giữ số liệu, ngày tháng, cơ quan và việc giao. | Directive notes exceed {toiDa} characters; shorten them while keeping figures, dates, agencies, and tasks. |
| `tu_choi.noi_dung_chinh_qua_ngan` | `toiThieu` | Ô nội dung chính cần ít nhất {toiThieu} ký tự để soạn phần thân văn bản. | Main content must be at least {toiThieu} characters long to draft the document body. |
| `tu_choi.noi_dung_chinh_qua_dai` | `toiDa` | Ô nội dung chính vượt quá {toiDa} ký tự; hãy rút gọn, giữ số liệu, ngày tháng, cơ quan và việc giao. | Main content exceeds {toiDa} characters; shorten it while keeping figures, dates, agencies, and tasks. |
| `tu_choi.dieu_thi_hanh_qua_dai` | `toiDa` | Ô điều thi hành vượt quá {toiDa} ký tự; hãy rút gọn phần hiệu lực và trách nhiệm thi hành. | Execution clause exceeds {toiDa} characters; shorten the effectiveness and implementation terms. |
| `tu_choi.van_ban_rong` | *(trống)* | Văn bản đang trống. | Document text is empty. |
| `tu_choi.van_ban_qua_dai` | `toiDa` | Văn bản vượt quá giới hạn {toiDa} ký tự. | Document text exceeds the {toiDa}-character limit. |
| `tu_choi.khong_hop_le` | *(trống)* | Đầu vào không hợp lệ hoặc nằm ngoài phạm vi hỗ trợ. | Input is invalid or outside the supported scope. |

## 2. Cảnh báo đầu vào (`canh_bao.*`)

| Mã | `thamSo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- | --- |
| `canh_bao.ty_le_sach_2026` | `nam`, `tyLeSach` | Văn bản từ năm {nam}: trên tập đo ngoài huấn luyện chỉ {tyLeSach}% bản nháp không có cờ kiểm, phần lớn lệch tên cơ quan hoặc địa danh theo thời điểm. Cần rà soát kỹ tên người và tên cơ quan. | Document dated from {nam}: only {tyLeSach}% of drafts had zero check flags on unseen test cases, mostly agency or place-name changes. Review personal and agency names carefully. |
| `canh_bao.ky_hieu_khong_khop_loai` | `loai`, `vietTat` | Ký hiệu của loại "{loai}" thường có chữ viết tắt "{vietTat}" (ví dụ 12/{vietTat}-UBND). | Document code for "{loai}" typically includes abbreviation "{vietTat}" (e.g. 12/{vietTat}-UBND). |
| `canh_bao.y_chi_dao_thu_nghiem` | *(trống)* | Ô ý chỉ đạo đang ở mức thử nghiệm: mô hình chưa được huấn luyện dạng đầu vào này; cần kiểm tra kỹ xem bản nháp đã thể hiện đủ và đúng ý chưa. | Directive notes are experimental: the model was not trained on this input format; verify that all directives are accurately reflected. |
| `canh_bao.dung_nguyen_van` | *(trống)* | Bản do mô hình sinh chưa vượt qua kiểm tra nên đã đặt nguyên văn nội dung chính vào khung thể thức. | Model output did not pass body checks, so the user's main content was placed verbatim into the formatted frame. |
| `canh_bao.chua_phan_loai` | *(trống)* | Có cảnh báo đầu vào chưa phân loại. | There is an unclassified input warning. |

## 3. Kết quả kiểm (`kiem.*`)

Mỗi mục kiểm có dạng `{nhom, ma, trangThai, thamSo}` với `trangThai` là `"canh_bao"`, `"da_kiem"`, hoặc `"chua_kiem_duoc"`.

### 3.1 Nhóm `vien_dan`

| Mã | Trạng thái | `thamSo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- | --- | --- |
| `kiem.vien_dan.khong_co` | `canh_bao` | `doiTuong` | Viện dẫn {doiTuong}: không tìm thấy nghị định này trong chỉ mục kiểm tra. | Citation {doiTuong}: decree not found in the verification index. |
| `kiem.vien_dan.sai_ngay` | `canh_bao` | `doiTuong`, `goiY?` | Viện dẫn {doiTuong}: ngày ban hành ghi trong văn bản không khớp chỉ mục. | Citation {doiTuong}: stated issue date does not match the verification index. |
| `kiem.vien_dan.sau_ngay_van_ban` | `canh_bao` | `doiTuong`, `goiY?` | Viện dẫn {doiTuong}: văn bản được dẫn ban hành sau ngày của văn bản đang soạn. | Citation {doiTuong}: cited document was issued after this document's date. |
| `kiem.vien_dan.sai_noi_dung` | `canh_bao` | `doiTuong`, `goiY?` | Viện dẫn {doiTuong}: mô tả nội dung không khớp trích yếu trong chỉ mục. | Citation {doiTuong}: description does not match the indexed subject. |
| `kiem.vien_dan.nguoi_tu_tra` | `chua_kiem_duoc` | `doiTuong`, `lyDo` | Viện dẫn {doiTuong}: máy chưa kiểm được trong phạm vi dữ liệu, người soạn tự tra cứu. | Citation {doiTuong}: cannot be verified within current data scope; verify manually. |
| `kiem.vien_dan.da_kiem` | `da_kiem` | `soLuong`, `danhSach` | Đã kiểm {soLuong} viện dẫn trong phạm vi chỉ mục m3. | Checked {soLuong} citation(s) within the m3 index scope. |
| `kiem.vien_dan.khong_co_vien_dan` | `da_kiem` | `soLuong` | Không phát hiện viện dẫn văn bản quy phạm trung ương trong phạm vi kiểm tra. | No central legal citations detected within verification scope. |

### 3.2 Nhóm `vai`

| Mã | Trạng thái | `thamSo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- | --- | --- |
| `kiem.vai.chu_tich_nuoc_ky_thay` | `canh_bao` | *(trống)* | Quyền hạn hoặc chức danh người ký không khớp cơ quan ban hành trung ương. | Signer authority or title does not match the issuing central agency. |
| `kiem.vai.thu_tuong_sai_nhiem_ky` | `canh_bao` | *(trống)* | Tên Thủ tướng Chính phủ nêu trong văn bản không thuộc nhiệm kỳ tại ngày ban hành. | Prime Minister name mentioned is outside the term for the issue date. |
| `kiem.vai.thieu_ngay` | `chua_kiem_duoc` | `lyDo` | Chưa đọc được ngày ban hành từ văn bản để kiểm tra nhiệm kỳ người ký. | Could not read issue date from text to verify signer term. |
| `kiem.vai.ngoai_pham_vi_du_lieu` | `chua_kiem_duoc` | `lyDo`, `moc` | Ngày văn bản vượt quá mốc sổ bộ máy ({moc}); chưa kiểm được nhiệm kỳ người ký. | Document date is beyond the organizational registry snapshot ({moc}); signer term cannot be verified. |
| `kiem.vai.da_kiem` | `da_kiem` | *(trống)* | Đã kiểm thẩm quyền và nhiệm kỳ người ký trong phạm vi sổ bộ máy. | Checked signer authority and term within the organizational registry scope. |

### 3.3 Nhóm `thoi_diem`

| Mã | Trạng thái | `thamSo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- | --- | --- |
| `kiem.thoi_diem.bo_cu` | `canh_bao` | `doiTuong`, `thayBang?`, `goiY?` | Tên bộ hoặc cơ quan ngang bộ "{doiTuong}" không còn dùng tại ngày ban hành. | Ministry or ministerial agency name "{doiTuong}" is outdated for the issue date. |
| `kiem.thoi_diem.cap_huyen` | `canh_bao` | *(trống)* | Văn bản nhắc tới UBND cấp huyện sau mốc 01/07/2025. | Document refers to district-level People's Committee after 01/07/2025. |
| `kiem.thoi_diem.tinh_cu` | `canh_bao` | `doiTuong`, `goiY?` | Tên tỉnh cũ "{doiTuong}" không còn dùng tại ngày ban hành. | Former province name "{doiTuong}" is outdated for the issue date. |
| `kiem.thoi_diem.tinh_da_len_thanh_pho` | `canh_bao` | `doiTuong` | "{doiTuong}" đã chuyển thành thành phố trực thuộc trung ương tại ngày ban hành. | "{doiTuong}" had become a centrally governed city by the issue date. |
| `kiem.thoi_diem.thieu_ngay` | `chua_kiem_duoc` | `lyDo` | Chưa đọc được ngày ban hành từ văn bản để kiểm tra tên bộ và địa danh theo thời điểm. | Could not read issue date from text to verify time-sensitive ministry and place names. |
| `kiem.thoi_diem.ngoai_pham_vi_du_lieu` | `chua_kiem_duoc` | `lyDo`, `moc` | Ngày văn bản vượt quá mốc sổ bộ máy ({moc}); chưa kiểm được tên cơ quan và địa danh theo thời điểm. | Document date is beyond the organizational registry snapshot ({moc}); agency and place names cannot be verified. |
| `kiem.thoi_diem.da_kiem` | `da_kiem` | *(trống)* | Đã kiểm tên bộ và địa danh cấp tỉnh trong phạm vi sổ bộ máy. | Checked ministry and provincial names within the organizational registry scope. |

### 3.4 Nhóm `bo_may`

| Mã | Trạng thái | `thamSo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- | --- | --- |
| `kiem.bo_may.so_cu` | `canh_bao` | `doiTuong`, `tuNgay?`, `canCu?`, `thuongLa?` | Cơ quan cấp tỉnh "{doiTuong}" không còn tên này từ sau đợt sắp xếp bộ máy 2025. | Provincial agency name "{doiTuong}" was retired in the 2025 restructuring. |
| `kiem.bo_may.dia_gioi_cu` | `canh_bao` | `doiTuong` | Địa giới cấp huyện "{doiTuong}" không còn từ 01/07/2025; cần rà tên xã, phường mới. | District-level unit "{doiTuong}" no longer exists from 01/07/2025; verify the updated commune or ward name. |
| `kiem.bo_may.thieu_ngay` | `chua_kiem_duoc` | `lyDo` | Chưa đọc được ngày ban hành để kiểm tra bộ máy cấp tỉnh, cấp huyện sau sắp xếp 2025. | Could not read issue date to check post-2025 provincial and district restructuring. |
| `kiem.bo_may.ngoai_pham_vi_du_lieu` | `chua_kiem_duoc` | `lyDo`, `moc` | Ngày văn bản vượt quá mốc sổ bộ máy ({moc}); chưa kiểm được thay đổi bộ máy địa phương mới hơn. | Document date is beyond the organizational registry snapshot ({moc}); newer local restructuring cannot be verified. |
| `kiem.bo_may.da_kiem` | `da_kiem` | *(trống)* | Đã kiểm tên sở, ngành và địa giới hành chính trong phạm vi dữ liệu sắp xếp 2025. | Checked provincial departments and administrative units within the 2025 restructuring dataset. |

### 3.5 Nhóm `het_hieu_luc`

| Mã | Trạng thái | `thamSo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- | --- | --- |
| `kiem.het_hieu_luc.co_luat_moi` | `canh_bao` | `doiTuong`, `luatMoi?`, `ngayMoi?` | Căn cứ {doiTuong}: đã có luật cùng tên ban hành mới hơn ({luatMoi}); cần kiểm tra hiệu lực tại ngày ban hành. | Legal basis {doiTuong}: a newer law with the same title exists ({luatMoi}); verify which version is in force. |
| `kiem.het_hieu_luc.thieu_ngay` | `chua_kiem_duoc` | `lyDo` | Chưa đọc được ngày ban hành để đối chiếu luật mới hơn. | Could not read issue date to check for superseding laws. |
| `kiem.het_hieu_luc.ngoai_pham_vi_du_lieu` | `chua_kiem_duoc` | `lyDo`, `moc` | Ngày văn bản sau ảnh chụp chỉ mục m11 ({moc}); luật ban hành sau mốc này chưa kiểm được. | Document date is after the m11 index snapshot ({moc}); laws issued after this date cannot be verified. |
| `kiem.het_hieu_luc.da_kiem` | `da_kiem` | *(trống)* | Đã đối chiếu các luật được viện dẫn trong phạm vi ảnh chụp chỉ mục m11. | Checked cited laws within the m11 index snapshot scope. |

### 3.6 Nhóm `lap`

| Mã | Trạng thái | `thamSo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- | --- | --- |
| `kiem.lap.lap_doan` | `canh_bao` | *(trống)* | Văn bản có đoạn hoặc cụm chữ lặp lại bất thường. | Document contains abnormal repeated text or duplicate paragraphs. |
| `kiem.lap.da_kiem` | `da_kiem` | *(trống)* | Đã kiểm lặp chuỗi và lặp đoạn trên toàn văn. | Checked repeated phrases and duplicate paragraphs across the full text. |

### 3.7 Nhóm `noi_dung`

| Mã | Trạng thái | `thamSo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- | --- | --- |
| `kiem.noi_dung.cho_trong` | `canh_bao` | `doiTuong`, `soLuong` | Văn bản còn {soLuong} chỗ trống chưa điền hoặc dấu chấm lửng ({doiTuong}). | Document still has {soLuong} unfilled placeholder(s) or ellipsis ({doiTuong}). |
| `kiem.noi_dung.chua_xong` | `canh_bao` | *(trống)* | Văn bản chưa có phần cuối (Nơi nhận, người ký); cần kiểm tra xem nội dung có bị cụt không. | Document lacks closing section (Recipients, signer); check if text was truncated. |
| `kiem.noi_dung.khong_co_trong_dau_vao` | `canh_bao` | `doiTuong` | Ngày tháng hoặc số liệu "{doiTuong}" do mô hình tự đưa vào, không có trong đầu vào; cần đối chiếu hồ sơ. | Date or figure "{doiTuong}" was generated by the model and not present in the input; verify against source records. |
| `kiem.noi_dung.bo_sot` | `canh_bao` | `doiTuong`, `soLuong` | Có {soLuong} số liệu, ngày tháng hoặc cơ quan trong ý chỉ đạo chưa thấy trong bản nháp ({doiTuong}). | {soLuong} figure(s), date(s), or agency name(s) from the directive notes do not appear in the draft ({doiTuong}). |
| `kiem.noi_dung.da_viet_tiep_cat_lap` | `canh_bao` | `doiTuong` | Bản nháp đã bị cắt đoạn lặp và viết tiếp phần cuối; cần đọc kỹ đoạn nối, nơi nhận và người ký. | Draft was truncated due to repetition and auto-continued; review the splice point, recipients, and signature block. |
| `kiem.noi_dung.da_viet_tiep_cut_token` | `canh_bao` | `doiTuong` | Bản nháp chạm giới hạn độ dài và đã viết tiếp phần cuối; cần đọc kỹ đoạn nối, nơi nhận và người ký. | Draft hit the length limit and was auto-continued; review the splice point, recipients, and signature block. |
| `kiem.noi_dung.da_kiem` | `da_kiem` | *(trống)* | Đã kiểm chỗ trống và phần kết thúc văn bản. | Checked placeholders and closing structure. |

### 3.8 Nhóm `the_thuc`

| Mã | Trạng thái | `thamSo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- | --- | --- |
| `kiem.the_thuc.quoc_hieu_viet_tat` | `canh_bao` | `canCu` | Quốc hiệu bị viết tắt hoặc thiếu. | National title is abbreviated or missing. |
| `kiem.the_thuc.tieu_ngu_hoa_sai` | `canh_bao` | `canCu` | Tiêu ngữ viết hoa sai quy cách (đúng: "Độc lập - Tự do - Hạnh phúc"). | Motto capitalization is incorrect (expected "Độc lập - Tự do - Hạnh phúc"). |
| `kiem.the_thuc.so_thieu_hai_cham` | `canh_bao` | `canCu` | Dòng số, ký hiệu thiếu dấu hai chấm sau chữ "Số". | Document number line is missing a colon after "Số". |
| `kiem.the_thuc.ky_hieu_dao` | `canh_bao` | `canCu` | Ký hiệu bị đảo thứ tự tên loại văn bản và cơ quan ban hành. | Document code reverses the order of document type and issuing agency. |
| `kiem.the_thuc.ngay_dang_so` | `canh_bao` | `canCu` | Ngày ban hành thiếu dạng "ngày ... tháng ... năm ..." ở phần đầu. | Header issue date does not follow the "ngày ... tháng ... năm ..." format. |
| `kiem.the_thuc.ngay_thieu_so_0` | `canh_bao` | `canCu` | Ngày dưới 10 hoặc tháng 1, 2 thiếu chữ số 0 ở trước. | Day below 10 or month 1–2 is missing a leading zero. |
| `kiem.the_thuc.ten_loai_viet_thuong` | `canh_bao` | `canCu` | Tên loại văn bản thiếu hoặc không viết hoa đúng quy cách. | Document type heading is missing or not capitalized properly. |
| `kiem.the_thuc.cong_van_thieu_trich_yeu` | `canh_bao` | `canCu` | Công văn thiếu dòng trích yếu "V/v". | Official letter is missing the "V/v" subject line. |
| `kiem.the_thuc.thieu_noi_nhan` | `canh_bao` | `canCu` | Thiếu mục "Nơi nhận:". | Missing "Nơi nhận:" (Recipients) section. |
| `kiem.the_thuc.luu_sai` | `canh_bao` | `canCu` | Mục lưu trong Nơi nhận chưa ghi "Lưu: VT". | Archive line in Recipients does not include "Lưu: VT". |
| `kiem.the_thuc.thieu_ket_thuc` | `canh_bao` | `canCu` | Nội dung chưa có dấu kết thúc "./.". | Body text is missing the "./." ending mark. |
| `kiem.the_thuc.khong_xac_dinh` | `chua_kiem_duoc` | `lyDo`, `maLuat?` | Một luật thể thức chưa xác định được trên bản văn bản hiện tại. | A formatting rule could not be determined on the current text. |
| `kiem.the_thuc.da_kiem` | `da_kiem` | `soLuat` | Đã kiểm {soLuat} luật thể thức trên văn bản chữ theo Nghị định 30/2020/NĐ-CP. | Checked {soLuat} text-level formatting rules under Decree 30/2020/ND-CP. |

### 3.9 Nhóm `than` và `ky` (soạn theo khung, giaoThuc 2)

| Mã | Trạng thái | `thamSo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- | --- | --- |
| `kiem.than.tu_them` | `canh_bao` | `doiTuong`, `danhSach` | Phần thân có thông tin không xuất hiện trong đầu vào ({doiTuong}). | Body text contains information not present in the input ({doiTuong}). |
| `kiem.than.bo_sot` | `canh_bao` | `doiTuong`, `danhSach` | Phần thân bỏ sót số liệu, ngày tháng hoặc cơ quan từ nội dung chính ({doiTuong}). | Body text omits figures, dates, or agencies from the main content ({doiTuong}). |
| `kiem.than.trung_y` | `canh_bao` | `doiTuong`, `cap` | Hai mục trong phần thân trùng ý từ 80% trở lên ({doiTuong}). | Two items in the body overlap by at least 80% ({doiTuong}). |
| `kiem.than.dong_la` | `canh_bao` | `doiTuong`, `danhSach` | Phần thân có dòng viết hoa toàn bộ, chỗ trống chưa điền hoặc ký tự lạ ({doiTuong}). | Body text contains an all-caps line, unfilled placeholder, or unexpected characters ({doiTuong}). |
| `kiem.ky.thieu_ten` | `canh_bao` | *(trống)* | Chưa nhập họ tên người ký; phần chữ ký đang để trống dòng họ tên. | Signer name was not provided; the signer name line is left blank. |

## 4. Lý do chưa kiểm được (`thamSo.lyDo`)

| Mã `lyDo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- |
| `thieu_nam` | Viện dẫn không có năm ban hành nên không tra được trong chỉ mục. | Citation has no issue year and cannot be looked up in the index. |
| `nam_tu_2027` | Viện dẫn từ năm 2027 trở đi nằm ngoài phạm vi chỉ mục (2020–2026). | Citations from 2027 onward are outside the index range (2020–2026). |
| `truoc_2020` | Viện dẫn trước năm 2020 nằm ngoài phạm vi kiểm trung thực của chỉ mục m3. | Citations before 2020 are outside the m3 verification index range. |
| `luat_nghi_quyet_quoc_hoi` | Luật và nghị quyết của Quốc hội chưa kiểm tự động vì thường ghi ngày thông qua khác ngày công bố. | Laws and National Assembly resolutions are not auto-verified due to adoption vs. promulgation date differences. |
| `khong_co_trong_chi_muc_m3` | Loại văn bản này không bắt buộc đủ trong chỉ mục m3; người soạn tự đối chiếu. | This document category is not exhaustively covered in the m3 index; verify manually. |
| `thieu_ngay_ban_hanh` | Không đọc được ngày ban hành ở phần đầu văn bản. | Could not parse the issue date from the document header. |
| `ngoai_moc_bo_may` | Ngày văn bản vượt quá mốc cập nhật của sổ bộ máy. | Document date exceeds the organizational registry snapshot date. |
| `ngoai_moc_m11` | Ngày văn bản sau mốc ảnh chụp chỉ mục mở rộng m11. | Document date is after the m11 extended index snapshot date. |
| `khong_xac_dinh` | Không đủ thông tin trên văn bản để kết luận luật thể thức này. | Insufficient text context to evaluate this formatting rule. |

## 5. Lỗi máy chạy, trích, xuất, worker và gói

| Mã | `thamSo` | Tiếng Việt mẫu | Tiếng Anh mẫu |
| --- | --- | --- | --- |
| `may.thieu_tep` | *(trống)* | Thiếu tệp llama-server hoặc tệp mô hình trong gói (có thể bị phần mềm diệt virus cách ly). | Missing llama-server executable or model file in the package (it may have been quarantined by antivirus). |
| `may.thieu_vulkan` | *(trống)* | Không khởi tạo được trình điều khiển đồ hoạ Vulkan; máy chạy cần chuyển sang CPU hoặc cài lại trình điều khiển. | Failed to initialize Vulkan graphics runtime; switch to CPU mode or reinstall graphics drivers. |
| `may.khong_mo_duoc_mo_hinh` | *(trống)* | Không mở được tệp mô hình hoặc bộ tinh chỉnh (tệp có thể bị hỏng). | Failed to open model or adapter file (file may be corrupted). |
| `may.het_ram` | *(trống)* | Không đủ bộ nhớ RAM khả dụng để nạp mô hình. | Insufficient available RAM to load the model. |
| `may.qua_han_khoi_dong` | *(trống)* | Quá thời hạn 60 giây nhưng llama-server chưa sẵn sàng. | llama-server did not become ready within the 60-second timeout. |
| `may.thoat_som` | `maThoat` | llama-server thoát sớm bất thường (mã thoát {maThoat}). | llama-server exited unexpectedly (exit code {maThoat}). |
| `may.chua_khoi_dong` | *(trống)* | Máy chạy mô hình chưa khởi động. | Model server is not running. |
| `may.loi_ket_noi` | *(trống)* | Không kết nối được tới máy chạy mô hình cục bộ. | Could not connect to the local model server. |
| `may.loi_phan_hoi` | `trangThaiHttp?` | Máy chạy mô hình trả phản hồi không hợp lệ. | Local model server returned an invalid response. |
| `may.qua_han_phan_hoi` | *(trống)* | Quá thời hạn không nhận thêm dữ liệu từ máy chạy mô hình. | Timed out waiting for response data from the local model server. |
| `trich.khong_du_truong` | *(trống)* | Mô hình trích chưa trả đủ bốn trường thông tin theo cấu trúc JSON. | Extraction model did not return all four required JSON fields. |
| `xuat.cay_khoi_khong_hop_le` | *(trống)* | Cây khối văn bản không hợp lệ, không thể dựng tệp Word. | Invalid document block tree; cannot build Word file. |
| `xuat.lech_chu` | *(trống)* | Cây khối lệch ký tự so với văn bản gốc; đã chặn xuất để tránh mất chữ. | Block tree text differs from source text; export blocked to prevent text loss. |
| `xuat.loi_ghi_tep` | `lop?` | Không ghi được tệp Word tại đường dẫn đã chọn. | Failed to write Word file to the selected path. |
| `worker.thong_diep_khong_hop_le` | *(trống)* | Thông điệp gửi tới worker không đúng định dạng hoặc vượt quá 1 MB. | Message sent to worker is malformed or exceeds 1 MB. |
| `worker.lenh_khong_ho_tro` | `loai` | Lệnh "{loai}" không thuộc giao thức hiện tại. | Command "{loai}" is not supported by the current protocol. |
| `worker.chan_mang` | *(trống)* | Đã chặn một kết nối mạng ra ngoài phạm vi cục bộ cho phép. | Blocked a network connection outside the allowed local endpoint. |
| `worker.loi_noi_bo` | `lop` | Lỗi nội bộ trong tiến trình xử lý ({lop}). | Internal worker error ({lop}). |
| `goi.tep_bi_doi` | *(trống)* | Tệp trong gói tiện ích đã thay đổi so với bảng kê đã ký. | A file in the package differs from the signed manifest. |
| `goi.thieu_du_lieu` | *(trống)* | Thiếu tệp dữ liệu tra cứu bắt buộc trong gói tiện ích. | Missing required reference data file in the package. |
