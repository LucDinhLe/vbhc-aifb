"""Bảng mã và hàm ánh xạ từ lõi VBHC sang mã giao thức AI for Boss.

Mọi mã là chuỗi chữ thường không dấu nối bằng dấu chấm, khớp với mục 5 của
GIAO-THUC-WORKER-VBHC.md và bảng tra dịch trong aifb/MA.md.
"""
from __future__ import annotations

import re


# Bảng mã đầy đủ kèm câu mẫu tiếng Việt và tiếng Anh để đối chiếu với MA.md
BANG_MA: dict[str, dict[str, str]] = {
    # --- Từ chối đầu vào (TuChoi) ---
    "tu_choi.loai_ngoai_pham_vi": {
        "vi": 'Loại văn bản "{loai}" nằm ngoài bốn loại được hỗ trợ (Công văn, Thông báo, Quyết định (cá biệt), Công điện).',
        "en": 'Document type "{loai}" is outside the four supported types (Official Letter, Notice, Individual Decision, Official Telegram).',
    },
    "tu_choi.thieu_truong": {
        "vi": 'Thiếu thông tin bắt buộc ở trường "{truong}".',
        "en": 'Missing required field "{truong}".',
    },
    "tu_choi.so_ky_hieu_sai_dang": {
        "vi": 'Số, ký hiệu "{soKyHieu}" chưa đúng dạng <số>/<ký hiệu> (ví dụ 145/TB-UBND).',
        "en": 'Document number "{soKyHieu}" does not match <number>/<code-agency> format (e.g. 145/TB-UBND).',
    },
    "tu_choi.ngay_sai_dang": {
        "vi": 'Ngày ban hành "{ngay}" không hợp lệ (cần đúng dạng dd/mm/yyyy).',
        "en": 'Issue date "{ngay}" is invalid (expected dd/mm/yyyy).',
    },
    "tu_choi.ngay_truoc_nd30": {
        "vi": "Ngày ban hành trước 05/03/2020: Nghị định 30/2020/NĐ-CP chưa có hiệu lực, nằm ngoài phạm vi dữ liệu.",
        "en": "Issue date is before 05/03/2020: Decree 30/2020/ND-CP was not yet in effect and is outside data scope.",
    },
    "tu_choi.y_chi_dao_qua_dai": {
        "vi": "Ô ý chỉ đạo vượt quá {toiDa} ký tự; hãy rút gọn, giữ số liệu, ngày tháng, cơ quan và việc giao.",
        "en": "Directive notes exceed {toiDa} characters; shorten them while keeping figures, dates, agencies, and tasks.",
    },
    "tu_choi.noi_dung_chinh_qua_ngan": {
        "vi": "Ô nội dung chính cần ít nhất {toiThieu} ký tự để soạn phần thân văn bản.",
        "en": "Main content must be at least {toiThieu} characters long to draft the document body.",
    },
    "tu_choi.noi_dung_chinh_qua_dai": {
        "vi": "Ô nội dung chính vượt quá {toiDa} ký tự; hãy rút gọn, giữ số liệu, ngày tháng, cơ quan và việc giao.",
        "en": "Main content exceeds {toiDa} characters; shorten it while keeping figures, dates, agencies, and tasks.",
    },
    "tu_choi.dieu_thi_hanh_qua_dai": {
        "vi": "Ô điều thi hành vượt quá {toiDa} ký tự; hãy rút gọn phần hiệu lực và trách nhiệm thi hành.",
        "en": "Execution clause exceeds {toiDa} characters; shorten the effectiveness and implementation terms.",
    },
    "tu_choi.van_ban_rong": {
        "vi": "Văn bản đang trống.",
        "en": "Document text is empty.",
    },
    "tu_choi.van_ban_qua_dai": {
        "vi": "Văn bản vượt quá giới hạn {toiDa} ký tự.",
        "en": "Document text exceeds the {toiDa}-character limit.",
    },
    "tu_choi.khong_hop_le": {
        "vi": "Đầu vào không hợp lệ hoặc nằm ngoài phạm vi hỗ trợ.",
        "en": "Input is invalid or outside the supported scope.",
    },

    # --- Cảnh báo đầu vào (canhBao) ---
    "canh_bao.ty_le_sach_2026": {
        "vi": "Văn bản từ năm {nam}: trên tập đo ngoài huấn luyện chỉ {tyLeSach}% bản nháp không có cờ kiểm, phần lớn lệch tên cơ quan hoặc địa danh theo thời điểm. Cần rà soát kỹ tên người và tên cơ quan.",
        "en": "Document dated from {nam}: only {tyLeSach}% of drafts had zero check flags on unseen test cases, mostly agency or place-name changes. Review personal and agency names carefully.",
    },
    "canh_bao.ky_hieu_khong_khop_loai": {
        "vi": 'Ký hiệu của loại "{loai}" thường có chữ viết tắt "{vietTat}" (ví dụ 12/{vietTat}-UBND).',
        "en": 'Document code for "{loai}" typically includes abbreviation "{vietTat}" (e.g. 12/{vietTat}-UBND).',
    },
    "canh_bao.y_chi_dao_thu_nghiem": {
        "vi": "Ô ý chỉ đạo đang ở mức thử nghiệm: mô hình chưa được huấn luyện dạng đầu vào này; cần kiểm tra kỹ xem bản nháp đã thể hiện đủ và đúng ý chưa.",
        "en": "Directive notes are experimental: the model was not trained on this input format; verify that all directives are accurately reflected.",
    },
    "canh_bao.dung_nguyen_van": {
        "vi": "Bản do mô hình sinh chưa vượt qua kiểm tra nên đã đặt nguyên văn nội dung chính vào khung thể thức.",
        "en": "Model output did not pass body checks, so the user's main content was placed verbatim into the formatted frame.",
    },
    "canh_bao.chua_phan_loai": {
        "vi": "Có cảnh báo đầu vào chưa phân loại.",
        "en": "There is an unclassified input warning.",
    },

    # --- Kết quả kiểm: Viện dẫn (vien_dan) ---
    "kiem.vien_dan.khong_co": {
        "vi": "Viện dẫn {doiTuong}: không tìm thấy nghị định này trong chỉ mục kiểm tra.",
        "en": "Citation {doiTuong}: decree not found in the verification index.",
    },
    "kiem.vien_dan.sai_ngay": {
        "vi": "Viện dẫn {doiTuong}: ngày ban hành ghi trong văn bản không khớp chỉ mục.",
        "en": "Citation {doiTuong}: stated issue date does not match the verification index.",
    },
    "kiem.vien_dan.sau_ngay_van_ban": {
        "vi": "Viện dẫn {doiTuong}: văn bản được dẫn ban hành sau ngày của văn bản đang soạn.",
        "en": "Citation {doiTuong}: cited document was issued after this document's date.",
    },
    "kiem.vien_dan.sai_noi_dung": {
        "vi": "Viện dẫn {doiTuong}: mô tả nội dung không khớp trích yếu trong chỉ mục.",
        "en": "Citation {doiTuong}: description does not match the indexed subject.",
    },
    "kiem.vien_dan.nguoi_tu_tra": {
        "vi": "Viện dẫn {doiTuong}: máy chưa kiểm được trong phạm vi dữ liệu, người soạn tự tra cứu.",
        "en": "Citation {doiTuong}: cannot be verified within current data scope; verify manually.",
    },
    "kiem.vien_dan.da_kiem": {
        "vi": "Đã kiểm {soLuong} viện dẫn trong phạm vi chỉ mục m3.",
        "en": "Checked {soLuong} citation(s) within the m3 index scope.",
    },
    "kiem.vien_dan.khong_co_vien_dan": {
        "vi": "Không phát hiện viện dẫn văn bản quy phạm trung ương trong phạm vi kiểm tra.",
        "en": "No central legal citations detected within verification scope.",
    },

    # --- Kết quả kiểm: Vai người ký (vai) ---
    "kiem.vai.chu_tich_nuoc_ky_thay": {
        "vi": "Quyền hạn hoặc chức danh người ký không khớp cơ quan ban hành trung ương.",
        "en": "Signer authority or title does not match the issuing central agency.",
    },
    "kiem.vai.thu_tuong_sai_nhiem_ky": {
        "vi": "Tên Thủ tướng Chính phủ nêu trong văn bản không thuộc nhiệm kỳ tại ngày ban hành.",
        "en": "Prime Minister name mentioned is outside the term for the issue date.",
    },
    "kiem.vai.thieu_ngay": {
        "vi": "Chưa đọc được ngày ban hành từ văn bản để kiểm tra nhiệm kỳ người ký.",
        "en": "Could not read issue date from text to verify signer term.",
    },
    "kiem.vai.ngoai_pham_vi_du_lieu": {
        "vi": "Ngày văn bản vượt quá mốc sổ bộ máy ({moc}); chưa kiểm được nhiệm kỳ người ký.",
        "en": "Document date is beyond the organizational registry snapshot ({moc}); signer term cannot be verified.",
    },
    "kiem.vai.da_kiem": {
        "vi": "Đã kiểm thẩm quyền và nhiệm kỳ người ký trong phạm vi sổ bộ máy.",
        "en": "Checked signer authority and term within the organizational registry scope.",
    },

    # --- Kết quả kiểm: Tên cơ quan, địa danh theo thời điểm (thoi_diem) ---
    "kiem.thoi_diem.bo_cu": {
        "vi": 'Tên bộ hoặc cơ quan ngang bộ "{doiTuong}" không còn dùng tại ngày ban hành.',
        "en": 'Ministry or ministerial agency name "{doiTuong}" is outdated for the issue date.',
    },
    "kiem.thoi_diem.cap_huyen": {
        "vi": "Văn bản nhắc tới UBND cấp huyện sau mốc 01/07/2025.",
        "en": "Document refers to district-level People's Committee after 01/07/2025.",
    },
    "kiem.thoi_diem.tinh_cu": {
        "vi": 'Tên tỉnh cũ "{doiTuong}" không còn dùng tại ngày ban hành.',
        "en": 'Former province name "{doiTuong}" is outdated for the issue date.',
    },
    "kiem.thoi_diem.tinh_da_len_thanh_pho": {
        "vi": '"{doiTuong}" đã chuyển thành thành phố trực thuộc trung ương tại ngày ban hành.',
        "en": '"{doiTuong}" had become a centrally governed city by the issue date.',
    },
    "kiem.thoi_diem.thieu_ngay": {
        "vi": "Chưa đọc được ngày ban hành từ văn bản để kiểm tra tên bộ và địa danh theo thời điểm.",
        "en": "Could not read issue date from text to verify time-sensitive ministry and place names.",
    },
    "kiem.thoi_diem.ngoai_pham_vi_du_lieu": {
        "vi": "Ngày văn bản vượt quá mốc sổ bộ máy ({moc}); chưa kiểm được tên cơ quan và địa danh theo thời điểm.",
        "en": "Document date is beyond the organizational registry snapshot ({moc}); agency and place names cannot be verified.",
    },
    "kiem.thoi_diem.da_kiem": {
        "vi": "Đã kiểm tên bộ và địa danh cấp tỉnh trong phạm vi sổ bộ máy.",
        "en": "Checked ministry and provincial names within the organizational registry scope.",
    },

    # --- Kết quả kiểm: Bộ máy địa phương 2025 (bo_may) ---
    "kiem.bo_may.so_cu": {
        "vi": 'Cơ quan cấp tỉnh "{doiTuong}" không còn tên này từ sau đợt sắp xếp bộ máy 2025.',
        "en": 'Provincial agency name "{doiTuong}" was retired in the 2025 restructuring.',
    },
    "kiem.bo_may.dia_gioi_cu": {
        "vi": 'Địa giới cấp huyện "{doiTuong}" không còn từ 01/07/2025; cần rà tên xã, phường mới.',
        "en": 'District-level unit "{doiTuong}" no longer exists from 01/07/2025; verify the updated commune or ward name.',
    },
    "kiem.bo_may.thieu_ngay": {
        "vi": "Chưa đọc được ngày ban hành để kiểm tra bộ máy cấp tỉnh, cấp huyện sau sắp xếp 2025.",
        "en": "Could not read issue date to check post-2025 provincial and district restructuring.",
    },
    "kiem.bo_may.ngoai_pham_vi_du_lieu": {
        "vi": "Ngày văn bản vượt quá mốc sổ bộ máy ({moc}); chưa kiểm được thay đổi bộ máy địa phương mới hơn.",
        "en": "Document date is beyond the organizational registry snapshot ({moc}); newer local restructuring cannot be verified.",
    },
    "kiem.bo_may.da_kiem": {
        "vi": "Đã kiểm tên sở, ngành và địa giới hành chính trong phạm vi dữ liệu sắp xếp 2025.",
        "en": "Checked provincial departments and administrative units within the 2025 restructuring dataset.",
    },

    # --- Kết quả kiểm: Hiệu lực luật (het_hieu_luc) ---
    "kiem.het_hieu_luc.co_luat_moi": {
        "vi": "Căn cứ {doiTuong}: đã có luật cùng tên ban hành mới hơn ({luatMoi}); cần kiểm tra hiệu lực tại ngày ban hành.",
        "en": "Legal basis {doiTuong}: a newer law with the same title exists ({luatMoi}); verify which version is in force.",
    },
    "kiem.het_hieu_luc.thieu_ngay": {
        "vi": "Chưa đọc được ngày ban hành để đối chiếu luật mới hơn.",
        "en": "Could not read issue date to check for superseding laws.",
    },
    "kiem.het_hieu_luc.ngoai_pham_vi_du_lieu": {
        "vi": "Ngày văn bản sau ảnh chụp chỉ mục m11 ({moc}); luật ban hành sau mốc này chưa kiểm được.",
        "en": "Document date is after the m11 index snapshot ({moc}); laws issued after this date cannot be verified.",
    },
    "kiem.het_hieu_luc.da_kiem": {
        "vi": "Đã đối chiếu các luật được viện dẫn trong phạm vi ảnh chụp chỉ mục m11.",
        "en": "Checked cited laws within the m11 index snapshot scope.",
    },

    # --- Kết quả kiểm: Lặp đoạn (lap) ---
    "kiem.lap.lap_doan": {
        "vi": "Văn bản có đoạn hoặc cụm chữ lặp lại bất thường.",
        "en": "Document contains abnormal repeated text or duplicate paragraphs.",
    },
    "kiem.lap.da_kiem": {
        "vi": "Đã kiểm lặp chuỗi và lặp đoạn trên toàn văn.",
        "en": "Checked repeated phrases and duplicate paragraphs across the full text.",
    },

    # --- Kết quả kiểm: Nội dung tất định (noi_dung) ---
    "kiem.than.tu_them": {
        "vi": "Phần thân có thông tin không xuất hiện trong đầu vào ({doiTuong}).",
        "en": "Body text contains information not present in the input ({doiTuong}).",
    },
    "kiem.than.bo_sot": {
        "vi": "Phần thân bỏ sót số liệu, ngày tháng hoặc cơ quan từ nội dung chính ({doiTuong}).",
        "en": "Body text omits figures, dates, or agencies from the main content ({doiTuong}).",
    },
    "kiem.than.trung_y": {
        "vi": "Hai mục trong phần thân trùng ý từ 80% trở lên ({doiTuong}).",
        "en": "Two items in the body overlap by at least 80% ({doiTuong}).",
    },
    "kiem.than.dong_la": {
        "vi": "Phần thân có dòng viết hoa toàn bộ, chỗ trống chưa điền hoặc ký tự lạ ({doiTuong}).",
        "en": "Body text contains an all-caps line, unfilled placeholder, or unexpected characters ({doiTuong}).",
    },
    "kiem.ky.thieu_ten": {
        "vi": "Chưa nhập họ tên người ký; phần chữ ký đang để trống dòng họ tên.",
        "en": "Signer name was not provided; the signer name line is left blank.",
    },
    "kiem.noi_dung.cho_trong": {
        "vi": "Văn bản còn {soLuong} chỗ trống chưa điền hoặc dấu chấm lửng ({doiTuong}).",
        "en": "Document still has {soLuong} unfilled placeholder(s) or ellipsis ({doiTuong}).",
    },
    "kiem.noi_dung.chua_xong": {
        "vi": "Văn bản chưa có phần cuối (Nơi nhận, người ký); cần kiểm tra xem nội dung có bị cụt không.",
        "en": "Document lacks closing section (Recipients, signer); check if text was truncated.",
    },
    "kiem.noi_dung.khong_co_trong_dau_vao": {
        "vi": 'Ngày tháng hoặc số liệu "{doiTuong}" do mô hình tự đưa vào, không có trong đầu vào; cần đối chiếu hồ sơ.',
        "en": 'Date or figure "{doiTuong}" was generated by the model and not present in the input; verify against source records.',
    },
    "kiem.noi_dung.bo_sot": {
        "vi": "Có {soLuong} số liệu, ngày tháng hoặc cơ quan trong ý chỉ đạo chưa thấy trong bản nháp ({doiTuong}).",
        "en": "{soLuong} figure(s), date(s), or agency name(s) from the directive notes do not appear in the draft ({doiTuong}).",
    },
    "kiem.noi_dung.da_viet_tiep_cat_lap": {
        "vi": "Bản nháp đã bị cắt đoạn lặp và viết tiếp phần cuối; cần đọc kỹ đoạn nối, nơi nhận và người ký.",
        "en": "Draft was truncated due to repetition and auto-continued; review the splice point, recipients, and signature block.",
    },
    "kiem.noi_dung.da_viet_tiep_cut_token": {
        "vi": "Bản nháp chạm giới hạn độ dài và đã viết tiếp phần cuối; cần đọc kỹ đoạn nối, nơi nhận và người ký.",
        "en": "Draft hit the length limit and was auto-continued; review the splice point, recipients, and signature block.",
    },
    "kiem.noi_dung.da_kiem": {
        "vi": "Đã kiểm chỗ trống và phần kết thúc văn bản.",
        "en": "Checked placeholders and closing structure.",
    },

    # --- Kết quả kiểm: Thể thức NĐ 30/2020 (the_thuc) ---
    "kiem.the_thuc.quoc_hieu_viet_tat": {
        "vi": "Quốc hiệu bị viết tắt hoặc thiếu.",
        "en": "National title is abbreviated or missing.",
    },
    "kiem.the_thuc.tieu_ngu_hoa_sai": {
        "vi": 'Tiêu ngữ viết hoa sai quy cách (đúng: "Độc lập - Tự do - Hạnh phúc").',
        "en": 'Motto capitalization is incorrect (expected "Độc lập - Tự do - Hạnh phúc").',
    },
    "kiem.the_thuc.so_thieu_hai_cham": {
        "vi": 'Dòng số, ký hiệu thiếu dấu hai chấm sau chữ "Số".',
        "en": 'Document number line is missing a colon after "Số".',
    },
    "kiem.the_thuc.ky_hieu_dao": {
        "vi": "Ký hiệu bị đảo thứ tự tên loại văn bản và cơ quan ban hành.",
        "en": "Document code reverses the order of document type and issuing agency.",
    },
    "kiem.the_thuc.ngay_dang_so": {
        "vi": 'Ngày ban hành thiếu dạng "ngày ... tháng ... năm ..." ở phần đầu.',
        "en": 'Header issue date does not follow the "ngày ... tháng ... năm ..." format.',
    },
    "kiem.the_thuc.ngay_thieu_so_0": {
        "vi": "Ngày dưới 10 hoặc tháng 1, 2 thiếu chữ số 0 ở trước.",
        "en": "Day below 10 or month 1–2 is missing a leading zero.",
    },
    "kiem.the_thuc.ten_loai_viet_thuong": {
        "vi": "Tên loại văn bản thiếu hoặc không viết hoa đúng quy cách.",
        "en": "Document type heading is missing or not capitalized properly.",
    },
    "kiem.the_thuc.cong_van_thieu_trich_yeu": {
        "vi": 'Công văn thiếu dòng trích yếu "V/v".',
        "en": 'Official letter is missing the "V/v" subject line.',
    },
    "kiem.the_thuc.thieu_noi_nhan": {
        "vi": 'Thiếu mục "Nơi nhận:".',
        "en": 'Missing "Nơi nhận:" (Recipients) section.',
    },
    "kiem.the_thuc.luu_sai": {
        "vi": 'Mục lưu trong Nơi nhận chưa ghi "Lưu: VT".',
        "en": 'Archive line in Recipients does not include "Lưu: VT".',
    },
    "kiem.the_thuc.thieu_ket_thuc": {
        "vi": 'Nội dung chưa có dấu kết thúc "./.".',
        "en": 'Body text is missing the "./." ending mark.',
    },
    "kiem.the_thuc.khong_xac_dinh": {
        "vi": "Một luật thể thức chưa xác định được trên bản văn bản hiện tại.",
        "en": "A formatting rule could not be determined on the current text.",
    },
    "kiem.the_thuc.da_kiem": {
        "vi": "Đã kiểm {soLuat} luật thể thức trên văn bản chữ theo Nghị định 30/2020/NĐ-CP.",
        "en": "Checked {soLuat} text-level formatting rules under Decree 30/2020/ND-CP.",
    },

    # --- Lỗi máy chạy (may.*) ---
    "may.thieu_tep": {
        "vi": "Thiếu tệp llama-server hoặc tệp mô hình trong gói (có thể bị phần mềm diệt virus cách ly).",
        "en": "Missing llama-server executable or model file in the package (it may have been quarantined by antivirus).",
    },
    "may.thieu_vulkan": {
        "vi": "Không khởi tạo được trình điều khiển đồ hoạ Vulkan; máy chạy cần chuyển sang CPU hoặc cài lại trình điều khiển.",
        "en": "Failed to initialize Vulkan graphics runtime; switch to CPU mode or reinstall graphics drivers.",
    },
    "may.khong_mo_duoc_mo_hinh": {
        "vi": "Không mở được tệp mô hình hoặc bộ tinh chỉnh (tệp có thể bị hỏng).",
        "en": "Failed to open model or adapter file (file may be corrupted).",
    },
    "may.het_ram": {
        "vi": "Không đủ bộ nhớ RAM khả dụng để nạp mô hình.",
        "en": "Insufficient available RAM to load the model.",
    },
    "may.qua_han_khoi_dong": {
        "vi": "Quá thời hạn 60 giây nhưng llama-server chưa sẵn sàng.",
        "en": "llama-server did not become ready within the 60-second timeout.",
    },
    "may.thoat_som": {
        "vi": "llama-server thoát sớm bất thường (mã thoát {maThoat}).",
        "en": "llama-server exited unexpectedly (exit code {maThoat}).",
    },
    "may.chua_khoi_dong": {
        "vi": "Máy chạy mô hình chưa khởi động.",
        "en": "Model server is not running.",
    },
    "may.loi_ket_noi": {
        "vi": "Không kết nối được tới máy chạy mô hình cục bộ.",
        "en": "Could not connect to the local model server.",
    },
    "may.loi_phan_hoi": {
        "vi": "Máy chạy mô hình trả phản hồi không hợp lệ.",
        "en": "Local model server returned an invalid response.",
    },
    "may.qua_han_phan_hoi": {
        "vi": "Quá thời hạn không nhận thêm dữ liệu từ máy chạy mô hình.",
        "en": "Timed out waiting for response data from the local model server.",
    },

    # --- Lỗi trích thông tin (trich.*) ---
    "trich.khong_du_truong": {
        "vi": "Mô hình trích chưa trả đủ bốn trường thông tin theo cấu trúc JSON.",
        "en": "Extraction model did not return all four required JSON fields.",
    },

    # --- Lỗi xuất Word (xuat.*) ---
    "xuat.cay_khoi_khong_hop_le": {
        "vi": "Cây khối văn bản không hợp lệ, không thể dựng tệp Word.",
        "en": "Invalid document block tree; cannot build Word file.",
    },
    "xuat.lech_chu": {
        "vi": "Cây khối lệch ký tự so với văn bản gốc; đã chặn xuất để tránh mất chữ.",
        "en": "Block tree text differs from source text; export blocked to prevent text loss.",
    },
    "xuat.loi_ghi_tep": {
        "vi": "Không ghi được tệp Word tại đường dẫn đã chọn.",
        "en": "Failed to write Word file to the selected path.",
    },

    # --- Lỗi worker & gói (worker.*, goi.*) ---
    "worker.thong_diep_khong_hop_le": {
        "vi": "Thông điệp gửi tới worker không đúng định dạng hoặc vượt quá 1 MB.",
        "en": "Message sent to worker is malformed or exceeds 1 MB.",
    },
    "worker.lenh_khong_ho_tro": {
        "vi": 'Lệnh "{loai}" không thuộc giao thức hiện tại.',
        "en": 'Command "{loai}" is not supported by the current protocol.',
    },
    "worker.chan_mang": {
        "vi": "Đã chặn một kết nối mạng ra ngoài phạm vi cục bộ cho phép.",
        "en": "Blocked a network connection outside the allowed local endpoint.",
    },
    "worker.loi_noi_bo": {
        "vi": "Lỗi nội bộ trong tiến trình xử lý ({lop}).",
        "en": "Internal worker error ({lop}).",
    },
    "goi.tep_bi_doi": {
        "vi": "Tệp trong gói tiện ích đã thay đổi so với bảng kê đã ký.",
        "en": "A file in the package differs from the signed manifest.",
    },
    "goi.thieu_du_lieu": {
        "vi": "Thiếu tệp dữ liệu tra cứu bắt buộc trong gói tiện ích.",
        "en": "Missing required reference data file in the package.",
    },
}

# Bảng lý do chuẩn cho mục kiểm có trangThai = "chua_kiem_duoc" (thamSo.lyDo)
LY_DO_CHUA_KIEM: dict[str, dict[str, str]] = {
    "thieu_nam": {
        "vi": "Viện dẫn không có năm ban hành nên không tra được trong chỉ mục.",
        "en": "Citation has no issue year and cannot be looked up in the index.",
    },
    "nam_tu_2027": {
        "vi": "Viện dẫn từ năm 2027 trở đi nằm ngoài phạm vi chỉ mục (2020–2026).",
        "en": "Citations from 2027 onward are outside the index range (2020–2026).",
    },
    "truoc_2020": {
        "vi": "Viện dẫn trước năm 2020 nằm ngoài phạm vi kiểm trung thực của chỉ mục m3.",
        "en": "Citations before 2020 are outside the m3 verification index range.",
    },
    "luat_nghi_quyet_quoc_hoi": {
        "vi": "Luật và nghị quyết của Quốc hội chưa kiểm tự động vì thường ghi ngày thông qua khác ngày công bố.",
        "en": "Laws and National Assembly resolutions are not auto-verified due to adoption vs. promulgation date differences.",
    },
    "khong_co_trong_chi_muc_m3": {
        "vi": "Loại văn bản này không bắt buộc đủ trong chỉ mục m3; người soạn tự đối chiếu.",
        "en": "This document category is not exhaustively covered in the m3 index; verify manually.",
    },
    "thieu_ngay_ban_hanh": {
        "vi": "Không đọc được ngày ban hành ở phần đầu văn bản.",
        "en": "Could not parse the issue date from the document header.",
    },
    "ngoai_moc_bo_may": {
        "vi": "Ngày văn bản vượt quá mốc cập nhật của sổ bộ máy.",
        "en": "Document date exceeds the organizational registry snapshot date.",
    },
    "ngoai_moc_m11": {
        "vi": "Ngày văn bản sau mốc ảnh chụp chỉ mục mở rộng m11.",
        "en": "Document date is after the m11 extended index snapshot date.",
    },
    "khong_xac_dinh": {
        "vi": "Không đủ thông tin trên văn bản để kết luận luật thể thức này.",
        "en": "Insufficient text context to evaluate this formatting rule.",
    },
}

_MAP_TEN_TRUONG = {
    "Cơ quan ban hành": "coQuan",
    "Số, ký hiệu": "soKyHieu",
    "Trích yếu": "trichYeu",
    "Loại văn bản": "loaiVanBan",
    "Ngày ban hành": "ngay",
    "Địa danh": "diaDanh",
    "Kính gửi": "kinhGui",
    "Căn cứ": "canCu",
    "Nội dung chính": "noiDungChinh",
    "Điều thi hành": "dieuThiHanh",
    "Chức vụ ký": "chucVuKy",
}


def ma_tu_choi(thong_bao: str, dau_vao: dict | None = None) -> tuple[str, dict]:
    """Ánh xạ thông báo ngoại lệ loi.TuChoi sang (ma, thamSo) không lộ chữ văn bản."""
    s = (thong_bao or "").strip()
    dv = dau_vao or {}

    m = re.match(r'^Loại\s+"([^"]*)"\s+chưa hỗ trợ', s)
    if m:
        return "tu_choi.loai_ngoai_pham_vi", {"loai": m.group(1)}

    m = re.match(r'^Thiếu trường\s+"([^"]+)"', s)
    if m:
        ten = m.group(1)
        return "tu_choi.thieu_truong", {"truong": _MAP_TEN_TRUONG.get(ten, ten)}

    m = re.match(r'^Số, ký hiệu\s+"([^"]*)"\s+không đúng dạng', s)
    if m:
        return "tu_choi.so_ky_hieu_sai_dang", {"soKyHieu": m.group(1)[:80]}

    m = re.match(r'^Ngày\s+"([^"]*)"\s+phải ở dạng', s)
    if m:
        return "tu_choi.ngay_sai_dang", {"ngay": m.group(1)[:40]}

    if s.startswith("Ngày trước 05/3/2020"):
        return "tu_choi.ngay_truoc_nd30", {"moc": "05/03/2020"}

    m = re.match(r"^Ý chỉ đạo dài quá\s+(\d+)\s+ký tự", s)
    if m:
        return "tu_choi.y_chi_dao_qua_dai", {"toiDa": int(m.group(1))}

    m = re.match(r"^Nội dung chính ngắn dưới\s+(\d+)\s+ký tự", s)
    if m:
        return "tu_choi.noi_dung_chinh_qua_ngan", {"toiThieu": int(m.group(1))}

    m = re.match(r"^Nội dung chính dài quá\s+(\d+)\s+ký tự", s)
    if m:
        return "tu_choi.noi_dung_chinh_qua_dai", {"toiDa": int(m.group(1))}

    m = re.match(r"^Điều thi hành dài quá\s+(\d+)\s+ký tự", s)
    if m:
        return "tu_choi.dieu_thi_hanh_qua_dai", {"toiDa": int(m.group(1))}

    if s in ("Văn bản rỗng.", "Chưa dán văn bản cũ."):
        return "tu_choi.van_ban_rong", {}

    m = re.match(r"^Văn bản quá dài\s*\(trên\s+([\d.]+)\s+ký tự\)", s)
    if m:
        so = int(m.group(1).replace(".", ""))
        return "tu_choi.van_ban_qua_dai", {"toiDa": so}

    # Dự phòng: nếu đầu vào có trường loại nhưng không khớp câu
    if "loaiVanBan" in dv and "chưa hỗ trợ" in s:
        return "tu_choi.loai_ngoai_pham_vi", {"loai": str(dv["loaiVanBan"])[:60]}

    return "tu_choi.khong_hop_le", {}


def ma_canh_bao(cau: str, dau_vao: dict | None = None) -> dict:
    """Ánh xạ một câu cảnh báo của loi.kiem_dau_vao / chuan_bi_soan sang {ma, thamSo}."""
    s = (cau or "").strip()

    if s.startswith("Văn bản từ năm 2026"):
        return {"ma": "canh_bao.ty_le_sach_2026", "thamSo": {"nam": 2026, "tyLeSach": 65}}

    m = re.match(r"^Ký hiệu của\s+(.+?)\s+thường mang chữ viết tắt\s+([A-ZĐ]+)\b", s)
    if m:
        return {"ma": "canh_bao.ky_hieu_khong_khop_loai", "thamSo": {"loai": m.group(1), "vietTat": m.group(2)}}

    if s.startswith("Ô ý chỉ đạo đang thử nghiệm"):
        return {"ma": "canh_bao.y_chi_dao_thu_nghiem", "thamSo": {}}

    return {"ma": "canh_bao.chua_phan_loai", "thamSo": {}}


def ma_co_kiem(co: dict) -> dict:
    """Chuyển một cờ cảnh báo của loi.py sang mục kiểm mục 4 giao thức."""
    nhom_goc = co.get("nhom", "")
    ma_goc = co.get("ma", "")
    doi_tuong = co.get("doi_tuong", "")
    giai_thich = co.get("giai_thich", "")

    tham_so: dict = {}
    if doi_tuong:
        tham_so["doiTuong"] = doi_tuong
    if isinstance(co.get("thay"), dict):
        tham_so["thayBang"] = co["thay"].get("bang", "")

    if nhom_goc == "vien_dan":
        ma = f"kiem.vien_dan.{ma_goc}" if f"kiem.vien_dan.{ma_goc}" in BANG_MA else "kiem.vien_dan.khong_co"
        if co.get("goi_y"):
            tham_so["goiY"] = co["goi_y"]
        return {"nhom": "vien_dan", "ma": ma, "trangThai": "canh_bao", "thamSo": tham_so}

    if nhom_goc == "vai":
        ma = f"kiem.vai.{ma_goc}" if f"kiem.vai.{ma_goc}" in BANG_MA else "kiem.vai.chu_tich_nuoc_ky_thay"
        return {"nhom": "vai", "ma": ma, "trangThai": "canh_bao", "thamSo": tham_so}

    if nhom_goc == "thoi_diem":
        ma = f"kiem.thoi_diem.{ma_goc}" if f"kiem.thoi_diem.{ma_goc}" in BANG_MA else "kiem.thoi_diem.bo_cu"
        if co.get("goi_y"):
            tham_so["goiY"] = co["goi_y"]
        return {"nhom": "thoi_diem", "ma": ma, "trangThai": "canh_bao", "thamSo": tham_so}

    if nhom_goc == "bo_may":
        ma = f"kiem.bo_may.{ma_goc}" if f"kiem.bo_may.{ma_goc}" in BANG_MA else "kiem.bo_may.so_cu"
        if ma_goc == "so_cu":
            m_tu = re.search(r"từ\s+(\d{2}/\d{2}/\d{4})", giai_thich)
            m_cc = re.search(r"\(theo\s+([^)]+)\)", giai_thich)
            m_tl = re.search(r"thường là\s+([^,]+)", giai_thich)
            if m_tu:
                tham_so["tuNgay"] = m_tu.group(1)
            if m_cc:
                tham_so["canCu"] = m_cc.group(1)
            if m_tl:
                tham_so["thuongLa"] = m_tl.group(1)
        return {"nhom": "bo_may", "ma": ma, "trangThai": "canh_bao", "thamSo": tham_so}

    if nhom_goc == "het_hieu_luc":
        m_lm = re.search(r"mới hơn\s+\(([^,]+),\s*ban hành\s+(\d{2}/\d{2}/\d{4})\)", giai_thich)
        if m_lm:
            tham_so["luatMoi"] = m_lm.group(1)
            tham_so["ngayMoi"] = m_lm.group(2)
        return {"nhom": "het_hieu_luc", "ma": "kiem.het_hieu_luc.co_luat_moi", "trangThai": "canh_bao", "thamSo": tham_so}

    if nhom_goc == "lap":
        return {"nhom": "lap", "ma": "kiem.lap.lap_doan", "trangThai": "canh_bao", "thamSo": tham_so}

    if nhom_goc in ("cho_trong", "chua_xong", "khong_co_trong_dau_vao", "bo_sot"):
        if nhom_goc == "cho_trong":
            m_n = re.search(r"còn\s+(\d+)\s+chỗ trống", giai_thich)
            if m_n:
                tham_so["soLuong"] = int(m_n.group(1))
            ma = "kiem.noi_dung.cho_trong"
        elif nhom_goc == "chua_xong":
            if ma_goc == "da_viet_tiep":
                ma = "kiem.noi_dung.da_viet_tiep_cat_lap" if "chặn đoạn lặp" in giai_thich else "kiem.noi_dung.da_viet_tiep_cut_token"
            else:
                ma = "kiem.noi_dung.chua_xong"
        elif nhom_goc == "khong_co_trong_dau_vao":
            ma = "kiem.noi_dung.khong_co_trong_dau_vao"
        else:
            m_n = re.match(r"^(\d+)\s+", giai_thich)
            if m_n:
                tham_so["soLuong"] = int(m_n.group(1))
            ma = "kiem.noi_dung.bo_sot"
        return {"nhom": "noi_dung", "ma": ma, "trangThai": "canh_bao", "thamSo": tham_so}

    return {"nhom": nhom_goc or "noi_dung", "ma": "canh_bao.chua_phan_loai", "trangThai": "canh_bao", "thamSo": tham_so}


def ma_loi_the_thuc(item: dict) -> dict:
    """Chuyển một mục lỗi từ loi.ra_the_thuc()['loi'] sang mục kiểm mục 4 giao thức."""
    ma_luat = item.get("ma", "")
    ma = f"kiem.the_thuc.{ma_luat}" if f"kiem.the_thuc.{ma_luat}" in BANG_MA else "kiem.the_thuc.khong_xac_dinh"
    tham_so: dict = {}
    if item.get("can_cu"):
        tham_so["canCu"] = item["can_cu"]
    return {"nhom": "the_thuc", "ma": ma, "trangThai": "canh_bao", "thamSo": tham_so}


def phan_loai_loi_may(
    ma_thoat: int | None,
    stderr_text: str = "",
    *,
    qua_han: bool = False,
    thieu_tep: bool = False,
    dang_gpu: bool = False,
) -> str:
    """Phân loại lỗi khởi động llama-server sang nhóm mã may.*."""
    if thieu_tep:
        return "may.thieu_tep"
    if qua_han:
        return "may.qua_han_khoi_dong"

    low = (stderr_text or "").lower()

    # Lỗi hết bộ nhớ
    if any(k in low for k in (
        "out of memory",
        "bad_alloc",
        "failed to allocate",
        "not enough memory",
        "cannot allocate",
        "vk_error_out_of_device_memory",
        "vk_error_out_of_host_memory",
    )):
        return "may.het_ram"

    # Lỗi Vulkan / GPU
    if any(k in low for k in (
        "vulkan-1.dll",
        "ggml_vulkan",
        "vk_error_",
        "vulkan",
        "no vulkan",
        "device lost",
        "failed to initialize vulkan",
    )):
        return "may.thieu_vulkan"

    # Windows STATUS_DLL_NOT_FOUND (0xC0000135 = 3221225781 hoặc -1073741515)
    if ma_thoat in (3221225781, -1073741515):
        return "may.thieu_vulkan" if dang_gpu else "may.thieu_tep"

    # Lỗi tệp mô hình hỏng / không mở được
    if any(k in low for k in (
        "failed to load model",
        "failed to open",
        "gguf_init_from_file",
        "invalid magic",
        "corrupt",
        "cannot open",
        "no such file",
        "failed to load lora",
        "lora adapter",
    )):
        return "may.khong_mo_duoc_mo_hinh"

    return "may.thoat_som"
