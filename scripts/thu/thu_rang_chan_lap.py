"""Thử răng bộ chặn lặp scripts/chan_lap.py (S1).

1. Bắt đúng mọi kiểu lặp gặp trên mô hình Q4:
   - lặp nguyên đoạn cách dòng trống (luật gốc QĐ-14)
   - lặp khối nhiều dòng chỉ cách bằng một dấu xuống dòng (không dòng trống)
   - lặp đánh số tăng dần (1., 2., 3...)
   - lặp xen kẽ hai khối (A, B, A, B)
   - lặp một dòng rất dài
   - lặp thân bài giống hệt dưới các tiêu đề mục khác nhau (II., IV., V.)
   - lặp khung đầu 2 dòng giống hệt chỉ đổi phần đuôi dòng thứ 3
2. Không cắt nhầm văn bản hành chính bình thường:
   - Nơi nhận nhiều dòng ngắn (- Như trên;, - Lưu: VT;...)
   - Danh sách Điều 1., Điều 2., Điều 3., Điều 4. nội dung khác nhau
   - Nhiều dòng Căn cứ hợp lệ dẫn các văn bản khác nhau
   - Cụm tên dự án / trích dẫn 2 dòng hợp lệ lặp 2 lần không liền kề
   - Tiêu đề bảng lặp 2-3 trang
   - Toàn bộ 194 văn bản thật của người soạn trong m3/test_dap_an.jsonl và m12/dap_an.jsonl (0 cắt nhầm).
"""
import json
import os
import sys

GOC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(GOC, 'scripts'))
import chan_lap


def chay_luong(van_ban):
    """Mô phỏng đúng cách _sinh gọi khoi_lap sau mỗi dấu xuống dòng."""
    pos = 0
    while True:
        idx = van_ban.find('\n', pos)
        if idx == -1:
            return None
        k = chan_lap.khoi_lap(van_ban[:idx + 1])
        if k is not None:
            return k
        pos = idx + 1


loi = 0


def phai(ten, dk):
    global loi
    print(('ĐẠT  ' if dk else 'HỎNG ') + ten)
    loi += (not dk)


# ---------- 1. Các kiểu lặp phải bắt được
vb_doan = (
    'Căn cứ Luật Tổ chức chính quyền địa phương ngày 16/6/2025;\n\n'
    '1. Giao Sở Tài chính chủ trì phối hợp với các đơn vị liên quan tổ chức triển khai thực hiện kế hoạch.\n\n'
    '2. Giao Sở Tài chính chủ trì phối hợp với các đơn vị liên quan tổ chức triển khai thực hiện kế hoạch.\n\n'
)
k = chay_luong(vb_doan)
phai('bắt lặp nguyên đoạn cách dòng trống (luật gốc)', k is not None and '2. Giao Sở' not in vb_doan[:k])

vb_khong_dong_trong = (
    'Căn cứ Luật Đất đai năm 2024;\n'
    'Căn cứ Quyết định số …/QĐ-UBND ngày … của Ủy ban nhân dân tỉnh Thái Nguyên\n'
    'về việc công bố danh mục thủ tục hành chính bị bãi bỏ lĩnh vực tiêu chuẩn,\n'
    'đo lường, chất lượng thuộc phạm vi quản lý của Sở Khoa học và Công nghệ;\n'
    'Căn cứ Quyết định số …/QĐ-UBND ngày … của Ủy ban nhân dân tỉnh Thái Nguyên\n'
    'về việc công bố danh mục thủ tục hành chính bị bãi bỏ lĩnh vực tiêu chuẩn,\n'
    'đo lường, chất lượng thuộc phạm vi quản lý của Sở Khoa học và Công nghệ;\n'
)
k = chay_luong(vb_khong_dong_trong)
phai('bắt lặp khối 3 dòng không có dòng trống', k is not None and vb_khong_dong_trong[:k].count('tiêu chuẩn,') == 1)

vb_so_thu_tu = (
    'Phụ lục danh mục thủ tục:\n'
    '1. Thủ tục hành chính công lập hồ sơ đề nghị cấp chứng chỉ\n'
    'nghiệp vụ sư phạm y tế cho người học trình thạc sĩ, tiến sĩ\n'
    'theo hệ thống giáo dục đại học (không còn căn cứ pháp lý).\n'
    '2. Thủ tục hành chính công lập hồ sơ đề nghị cấp chứng chỉ\n'
    'nghiệp vụ sư phạm y tế cho người học trình thạc sĩ, tiến sĩ\n'
    'theo hệ thống giáo dục đại học (không còn căn cứ pháp lý).\n'
)
k = chay_luong(vb_so_thu_tu)
phai('bắt lặp khối đánh số tăng dần (1., 2.)', k is not None and '2. Thủ tục' not in vb_so_thu_tu[:k])

vb_xen_ke = (
    'Căn cứ Luật Bảo vệ môi trường ngày 17/11/2020;\n'
    'Căn cứ Quyết định số …/QĐ-BTNMT ngày … của Bộ trưởng Bộ Tài nguyên và Môi trường\n'
    'phê duyệt Danh mục hồ sơ, tài liệu phục vụ giải quyết thủ tục hành chính cấp xã;\n'
    'Căn cứ Quyết định số …/QĐ-UBND ngày … của UBND tỉnh ban hành Hệ thống quy trình\n'
    'nội bộ trong giải quyết thủ tục hành chính lĩnh vực môi trường thuộc thẩm quyền cấp xã;\n'
    'Căn cứ Quyết định số …/QĐ-BTNMT ngày … của Bộ trưởng Bộ Tài nguyên và Môi trường\n'
    'phê duyệt Danh mục hồ sơ, tài liệu phục vụ giải quyết thủ tục hành chính cấp xã;\n'
    'Căn cứ Quyết định số …/QĐ-UBND ngày … của UBND tỉnh ban hành Hệ thống quy trình\n'
    'nội bộ trong giải quyết thủ tục hành chính lĩnh vực môi trường thuộc thẩm quyền cấp xã;\n'
)
k = chay_luong(vb_xen_ke)
phai('bắt lặp xen kẽ hai khối liền kề (A, B, A, B)', k is not None and vb_xen_ke[:k].count('QĐ-BTNMT') == 1)

vb_mot_dong_dai = (
    '1. Kết quả công tác chỉ đạo điều hành:\n'
    'Văn bản này được ban hành theo Quyết định số …/QĐ-UBND ngày … tháng … năm … của Ủy ban nhân dân tỉnh quy định về công tác chỉ đạo, điều hành và báo cáo kết quả thực hiện nhiệm vụ chính trị của UBND tỉnh, Chủ tịch UBND tỉnh.\n'
    'Văn bản này được ban hành theo Quyết định số …/QĐ-UBND ngày … tháng … năm … của Ủy ban nhân dân tỉnh quy định về công tác chỉ đạo, điều hành và báo cáo kết quả thực hiện nhiệm vụ chính trị của UBND tỉnh, Chủ tịch UBND tỉnh.\n'
)
k = chay_luong(vb_mot_dong_dai)
phai('bắt lặp một dòng đơn rất dài (>= 160 ký tự)', k is not None and vb_mot_dong_dai[:k].count('Văn bản này') == 1)

vb_khac_tieu_de = (
    'II. Công tác chuẩn bị và tổ chức thực hiện các nhiệm vụ trọng tâm\n'
    'Trong tuần 08 - 14 tháng 01 năm 2024, tỉnh đã chủ động triển khai thực hiện nhiều nhiệm vụ quan trọng như chuẩn bị cho Hội nghị tổng kết công tác năm 2023 và triển khai nhiệm vụ trọng tâm năm 2024 theo kế hoạch.\n'
    'Các đồng chí lãnh đạo Ủy ban nhân dân tỉnh đã chủ động chỉ đạo, điều hành tốt các cơ quan, đơn vị trên địa bàn; kịp thời giải quyết vướng mắc phát sinh trong thực tiễn.\n\n'
    'III. Công tác kiểm tra, giám sát\n'
    'Các sở, ngành duy trì kỷ luật hành chính và phối hợp xử lý kịp thời vướng mắc.\n\n'
    'IV. Công tác tiếp công dân và xử lý kiến nghị\n'
    'Trong tuần 08 - 14 tháng 01 năm 2024, tỉnh đã chủ động triển khai thực hiện nhiều nhiệm vụ quan trọng như chuẩn bị cho Hội nghị tổng kết công tác năm 2023 và triển khai nhiệm vụ trọng tâm năm 2024 theo kế hoạch.\n'
    'Các đồng chí lãnh đạo Ủy ban nhân dân tỉnh đã chủ động chỉ đạo, điều hành tốt các cơ quan, đơn vị trên địa bàn; kịp thời giải quyết vướng mắc phát sinh trong thực tiễn.\n\n'
    'V. Công tác bảo đảm an ninh trật tự\n'
    'Trong tuần 08 - 14 tháng 01 năm 2024, tỉnh đã chủ động triển khai thực hiện nhiều nhiệm vụ quan trọng như chuẩn bị cho Hội nghị tổng kết công tác năm 2023 và triển khai nhiệm vụ trọng tâm năm 2024 theo kế hoạch.\n'
    'Các đồng chí lãnh đạo Ủy ban nhân dân tỉnh đã chủ động chỉ đạo, điều hành tốt các cơ quan, đơn vị trên địa bàn; kịp thời giải quyết vướng mắc phát sinh trong thực tiễn.\n'
)
k = chay_luong(vb_khac_tieu_de)
phai('bắt lặp thân bài dài 2 dòng dưới nhiều tiêu đề mục khác nhau (II. -> IV. -> V.)', k is not None and vb_khac_tieu_de[:k].count('nhiều nhiệm vụ quan trọng') == 2)

vb_khung_doi_duoi = (
    'Căn cứ Quyết định số …/QĐ-TTg ngày … của Thủ tướng Chính phủ về việc\n'
    'chấm dứt hoạt động của Hội đồng thẩm định liên ngành trình tự, thủ tục đầu tư xây\n'
    'dựng các dự án quan trọng quốc gia thuộc lĩnh vực giao thông vận tải;\n'
    'Căn cứ Quyết định số …/QĐ-TTg ngày … của Thủ tướng Chính phủ về việc\n'
    'chấm dứt hoạt động của Hội đồng thẩm định liên ngành trình tự, thủ tục đầu tư xây\n'
    'dựng các dự án quan trọng quốc gia thuộc lĩnh vực hàng không dân dụng;\n'
    'Căn cứ Quyết định số …/QĐ-TTg ngày … của Thủ tướng Chính phủ về việc\n'
    'chấm dứt hoạt động của Hội đồng thẩm định liên ngành trình tự, thủ tục đầu tư xây\n'
    'dựng các dự án quan trọng quốc gia thuộc lĩnh vực hàng hải;\n'
    'Căn cứ Quyết định số …/QĐ-TTg ngày … của Thủ tướng Chính phủ về việc\n'
    'chấm dứt hoạt động của Hội đồng thẩm định liên ngành trình tự, thủ tục đầu tư xây\n'
    'dựng các dự án quan trọng quốc gia thuộc lĩnh vực đường sắt;\n'
    'Căn cứ Quyết định số …/QĐ-TTg ngày … của Thủ tướng Chính phủ về việc\n'
    'chấm dứt hoạt động của Hội đồng thẩm định liên ngành trình tự, thủ tục đầu tư xây\n'
    'dựng các dự án quan trọng quốc gia thuộc lĩnh vực năng lượng;\n'
)
k = chay_luong(vb_khung_doi_duoi)
phai('bắt lặp khung 2 dòng giống hệt chỉ đổi đuôi dòng thứ 3 khi lặp dày (lần 5)', k is not None and 'năng lượng' not in vb_khung_doi_duoi[:k])

# ---------- 2. Văn bản hành chính bình thường KHÔNG ĐƯỢC cắt nhầm
vb_thuong_nd30 = (
    'ỦY BAN NHÂN DÂN TỈNH THÁI NGUYÊN    CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n'
    '                                     Độc lập - Tự do - Hạnh phúc\n\n'
    'Số: 145/QĐ-UBND                      Thái Nguyên, ngày 15 tháng 5 năm 2025\n\n'
    'QUYẾT ĐỊNH\n'
    'Về việc kiện toàn Ban Chỉ đạo cải cách hành chính tỉnh Thái Nguyên\n\n'
    'CHỦ TỊCH ỦY BAN NHÂN DÂN TỈNH THÁI NGUYÊN\n\n'
    'Căn cứ Luật Tổ chức chính quyền địa phương ngày 19 tháng 02 năm 2025;\n'
    'Căn cứ Nghị định số 30/2020/NĐ-CP ngày 05 tháng 3 năm 2020 của Chính phủ về công tác văn thư;\n'
    'Căn cứ Quyết định số 12/2024/QĐ-UBND ngày 10 tháng 4 năm 2024 của UBND tỉnh Thái Nguyên;\n'
    'Theo đề nghị của Giám đốc Sở Nội vụ tại Tờ trình số 88/TTr-SNV ngày 12 tháng 5 năm 2025.\n\n'
    'QUYẾT ĐỊNH:\n'
    'Điều 1. Kiện toàn Ban Chỉ đạo cải cách hành chính tỉnh Thái Nguyên gồm các ông, bà có tên sau đây:\n'
    '- Ông Nguyễn Văn A, Chủ tịch UBND tỉnh - Trưởng ban;\n'
    '- Bà Trần Thị B, Phó Chủ tịch UBND tỉnh - Phó Trưởng ban;\n'
    '- Giám đốc Sở Nội vụ - Ủy viên thường trực;\n'
    '- Giám đốc Sở Tài chính - Ủy viên;\n'
    '- Giám đốc Sở Tư pháp - Ủy viên.\n'
    'Điều 2. Nhiệm vụ và quyền hạn của Ban Chỉ đạo thực hiện theo quy chế ban hành kèm theo Quyết định này.\n'
    'Điều 3. Quyết định này có hiệu lực thi hành kể từ ngày ký và thay thế Quyết định số 10/QĐ-UBND.\n'
    'Điều 4. Chánh Văn phòng UBND tỉnh, Giám đốc Sở Nội vụ, Thủ trưởng các sở, ban, ngành và các ông, bà có tên tại Điều 1 chịu trách nhiệm thi hành Quyết định này./.\n\n'
    'Nơi nhận:\n'
    '- Như Điều 4;\n'
    '- Như trên;\n'
    '- Bộ Nội vụ (để báo cáo);\n'
    '- Thường trực Tỉnh ủy;\n'
    '- Chủ tịch, các PCT UBND tỉnh;\n'
    '- Như trên;\n'
    '- Lưu: VT, NC.\n'
)
phai('không cắt nhầm Quyết định hành chính chuẩn (Điều 1..4, Căn cứ, Nơi nhận, - Như trên;)', chay_luong(vb_thuong_nd30) is None)

vb_dan_2_lan = (
    'Kính gửi:\n'
    '- Các Bộ: Nông nghiệp và Phát triển nông thôn, Giao thông vận tải,\n'
    '  Xây dựng, Tài nguyên và Môi trường, Thông tin và Truyền thông;\n'
    '- Ủy ban nhân dân các tỉnh, thành phố trực thuộc Trung ương.\n\n'
    '1. Về rà soát thủ tục theo Nghị định số 140/2017/NĐ-CP ngày 05/12/2017 của Chính\n'
    'phủ về chính sách thu hút, tạo nguồn cán bộ từ sinh viên tốt nghiệp xuất sắc.\n'
    '2. Đề nghị các cơ quan tổng hợp báo cáo gửi về Bộ Nội vụ trước ngày 30 tháng 6.\n'
    '3. Tổ chức kiểm tra định kỳ việc thực hiện Nghị định số 140/2017/NĐ-CP ngày 05/12/2017 của Chính\n'
    'phủ về chính sách thu hút, tạo nguồn cán bộ từ sinh viên tốt nghiệp xuất sắc.\n\n'
    'Nơi nhận:\n'
    '- Các Bộ: Nông nghiệp và Phát triển nông thôn, Giao thông vận tải,\n'
    '  Xây dựng, Tài nguyên và Môi trường, Thông tin và Truyền thông;\n'
    '- Lưu: VT, TH.\n'
)
phai('không cắt nhầm trích dẫn 2 dòng và danh sách Bộ lặp hợp lệ 2 lần không liền kề', chay_luong(vb_dan_2_lan) is None)

vb_tieu_de_bang = (
    'Phụ lục I: Danh sách hồ sơ\n'
    'STT   Số hóa đơn   Tên người nộp thuế   Mã số thuế   Ghi chú xác nhận\n'
    '1     HD-001       Công ty TNHH An Bình 0100112233   Đủ điều kiện\n'
    '2     HD-002       Công ty CP Minh Long 0100445566   Đủ điều kiện\n'
    'STT   Số hóa đơn   Tên người nộp thuế   Mã số thuế   Ghi chú xác nhận\n'
    '3     HD-003       Công ty TNHH Hoa Sen 0100778899   Đủ điều kiện\n'
    'STT   Số hóa đơn   Tên người nộp thuế   Mã số thuế   Ghi chú xác nhận\n'
    '4     HD-004       Công ty CP Đông Nam  0100998877   Đủ điều kiện\n'
    'STT   Số hóa đơn   Tên người nộp thuế   Mã số thuế   Ghi chú xác nhận\n'
    '5     HD-005       Công ty TNHH Bắc Sơn 0100556677   Đủ điều kiện\n'
)
phai('không cắt nhầm tiêu đề bảng lặp 4 trang (phân cách khoảng trắng)', chay_luong(vb_tieu_de_bang) is None)

# Ba mẫu rà chéo của ChatGPT (S1c): phải giữ nguyên toàn bộ
_chu_nghia_vu = (
    'Đơn vị chủ trì có trách nhiệm tổng hợp tình hình thực hiện, chịu trách nhiệm về tính chính xác '
    'của số liệu và gửi báo cáo về Văn phòng Ủy ban nhân dân tỉnh trước ngày 15 tháng 12 năm 2026.'
)
vb_chatgpt_nghia_vu = (
    f'I. Sở Nội vụ\n{_chu_nghia_vu}\n'
    f'II. Sở Tư pháp\n{_chu_nghia_vu}\n'
    'III. Hiệu lực\nVăn bản này có hiệu lực kể từ ngày ký.\n'
)
phai('không cắt nhầm hai mục hợp lệ dùng chung một câu nghĩa vụ dài (mẫu ChatGPT 1)', chay_luong(vb_chatgpt_nghia_vu) is None)

_dong_1 = 'Đơn vị chủ trì bố trí cán bộ thường trực và thực hiện việc tiếp nhận hồ sơ tại bộ phận một cửa.'
_dong_2 = 'Thời gian tiếp nhận hồ sơ từ thứ Hai đến thứ Sáu hằng tuần, trừ các ngày nghỉ lễ theo quy định.'
vb_chatgpt_phuong_an = ''.join(
    f'{i}. Phương án bố trí tại {noi}\n{_dong_1}\n{_dong_2}\nĐơn vị phối hợp: {don_vi}.\n'
    for i, (noi, don_vi) in enumerate(
        (('trụ sở A', 'Sở Nội vụ'), ('trụ sở B', 'Sở Tư pháp'), ('trụ sở C', 'Sở Tài chính')),
        1,
    )
)
phai('không cắt nhầm 3 phương án chung 2 dòng nhưng khác đơn vị phối hợp (mẫu ChatGPT 2)', chay_luong(vb_chatgpt_phuong_an) is None)

_head_phu_luc = 'STT | Mã hồ sơ | Đơn vị tiếp nhận | Đơn vị phối hợp | Ngày dự kiến hoàn tất | Ghi chú'
vb_chatgpt_phu_luc_4_trang = ''.join(
    f'Trang {i} của phụ lục\n{_head_phu_luc}\n'
    f'{i} | HS-{i:03d} | Phòng Nội vụ | Văn phòng | 15/12/2026 | Đủ hồ sơ\n'
    for i in range(1, 5)
)
phai('không cắt nhầm tiêu đề cột bảng lặp ở phụ lục 4 trang (mẫu ChatGPT 3)', chay_luong(vb_chatgpt_phu_luc_4_trang) is None)

# ---------- 3. Không cắt nhầm trên toàn bộ 194 văn bản thật trong kho
cat_nham = []
tong_that = 0
for rel in ('m3/test_dap_an.jsonl', 'm12/dap_an.jsonl'):
    p = os.path.join(GOC, rel)
    if not os.path.exists(p):
        continue
    for ln in open(p, encoding='utf-8'):
        if not ln.strip():
            continue
        r = json.loads(ln)
        if r.get('nhiem_vu') != 'T1':
            continue
        tong_that += 1
        if chay_luong(r['dap_an']['van_ban_tham_chieu']) is not None:
            cat_nham.append(r['id'])
phai(f'không cắt nhầm văn bản thật ({len(cat_nham)}/{tong_that} bị cắt)', tong_that > 0 and not cat_nham)

sys.exit(1 if loi else 0)
