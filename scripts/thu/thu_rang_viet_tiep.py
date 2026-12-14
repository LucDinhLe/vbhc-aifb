"""Phép thử có răng (không cần mô hình) cho luồng cắt lặp rồi viết tiếp (S1b).

Kiểm trực tiếp trên lớp con của loi.Loi (giả lập _sinh trả chuỗi dựng sẵn có lặp hoặc mô phỏng luồng cắt kiểu MayLlama):
  1. Cắt lặp giữa phần Căn cứ của Quyết định -> viết tiếp bổ sung QUYẾT ĐỊNH:, các Điều, ./., Nơi nhận, người ký.
  2. Cắt lặp sau Điều 1. -> lời nhắc yêu cầu từ Điều 2., khử dòng lặp lại ở đầu câu trả lời viết tiếp.
  3. Lượt viết tiếp vẫn quay lại khối lặp cũ -> bị chặn lặp lại, tự rơi sang chốt cuối Nơi nhận, bài cuối không lặp và đủ đuôi.
  4. Mô phỏng MayLlama._sinh (tự cắt trong lúc stream và ghi self.do[-1]['cat_lap'] = True) -> kích hoạt viết tiếp đúng phần còn thiếu.
  5. Cắt lặp giữa câu dở dang -> nối tiếp tự nhiên, không chèn "./." phá câu giữa chừng.
  6. Cắt lặp trong mục Nơi nhận (thiếu Lưu: VT.) -> viết tiếp nốt Lưu: VT. và khối người ký.
  7. Bản sạch đủ phần cuối -> gọi _sinh đúng 1 lần, không viết tiếp, không đổi chữ.
  8. Kiểm hồi quy chan_lap.cat_lap trên toàn bộ 194 văn bản thật: 0 cắt nhầm.
"""
import json
import os
import sys

GOC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(GOC, 'ban_soan_thao'))
import loi as L
import chan_lap
import kiem_trung_thuc as KT

loi_dem = 0


def phai(ten, dk, chi_tiet=''):
    global loi_dem
    print(('ĐẠT  ' if dk else 'HỎNG ') + ten + (f' ({chi_tiet})' if not dk and chi_tiet else ''))
    loi_dem += (not dk)


_LOI_CHUNG = L.Loi()


class GiaLoi(L.Loi):
    """Lớp con trực tiếp của Loi: trả chuỗi dựng sẵn theo từng lượt gọi _sinh, không cần mlx_lm."""

    def __init__(self, phan_hoi):
        self.TC = _LOI_CHUNG.TC
        self.I = _LOI_CHUNG.I
        self.phan_hoi = list(phan_hoi)
        self.lich_su = []

    def _sinh(self, loi_yeu_cau, max_tokens, tien_do=None, tien_to='', nhiet_do=0.0, hat=0):
        idx = len(self.lich_su)
        self.lich_su.append({'u': loi_yeu_cau, 'mt': max_tokens, 'tien_to': tien_to})
        tra = self.phan_hoi[idx] if idx < len(self.phan_hoi) else ''
        if tien_do and tra:
            tien_do(tien_to + tra)
        return tra


class GiaMayLlama(L.Loi):
    """Giả lập đúng cách MayLlama._sinh tự gọi chan_lap.khoi_lap từng dòng và ghi self.do."""

    def __init__(self, phan_hoi):
        self.TC = _LOI_CHUNG.TC
        self.I = _LOI_CHUNG.I
        self.phan_hoi = list(phan_hoi)
        self.lich_su = []
        self.do = []

    def _sinh(self, loi_yeu_cau, max_tokens, tien_do=None, tien_to='', nhiet_do=0.0, hat=0):
        idx = len(self.lich_su)
        self.lich_su.append({'u': loi_yeu_cau, 'mt': max_tokens, 'tien_to': tien_to})
        raw = self.phan_hoi[idx] if idx < len(self.phan_hoi) else ''
        tl = ''
        cat_lap = False
        for dong in raw.splitlines(keepends=True):
            tl += dong
            if '\n' in dong:
                k = chan_lap.khoi_lap(tien_to + tl)
                if k is not None:
                    tl = (tien_to + tl)[:max(len(tien_to), k)][len(tien_to):]
                    cat_lap = True
                    break
        self.do.append({'viec': 'sinh', 'cat_lap': cat_lap, 'n_predict': max_tokens})
        return tl


DE_QD = ('Quyết định (cá biệt)', 'Ủy ban nhân dân tỉnh Thái Nguyên', '145/QĐ-UBND', '2025-05-15',
         'Về việc kiện toàn Ban Chỉ đạo cải cách hành chính tỉnh Thái Nguyên')
DE_CD = ('Công điện', 'Thủ tướng Chính phủ', '12/CĐ-TTg', '2024-03-05',
         'Về việc khắc phục hậu quả tai nạn giao thông')


# ---------- 1. Cắt lặp giữa phần Căn cứ của Quyết định rồi viết tiếp đủ QUYẾT ĐỊNH + Điều + Nơi nhận + người ký
dau_qd_co_lap = (
    'ỦY BAN NHÂN DÂN TỈNH THÁI NGUYÊN    CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n'
    '                                     Độc lập - Tự do - Hạnh phúc\n\n'
    'Số: 145/QĐ-UBND                      Thái Nguyên, ngày 15 tháng 5 năm 2025\n\n'
    'QUYẾT ĐỊNH\n'
    'Về việc kiện toàn Ban Chỉ đạo cải cách hành chính tỉnh Thái Nguyên\n\n'
    'CHỦ TỊCH ỦY BAN NHÂN DÂN TỈNH THÁI NGUYÊN\n\n'
    'Căn cứ Luật Tổ chức chính quyền địa phương ngày 19 tháng 02 năm 2025;\n'
    'Căn cứ Quyết định số 12/2024/QĐ-UBND ngày 10 tháng 4 năm 2024 của UBND tỉnh Thái Nguyên\n'
    'về việc ban hành quy chế hoạt động của Ban Chỉ đạo cải cách hành chính tỉnh Thái Nguyên;\n'
    'Căn cứ Quyết định số 12/2024/QĐ-UBND ngày 10 tháng 4 năm 2024 của UBND tỉnh Thái Nguyên\n'
    'về việc ban hành quy chế hoạt động của Ban Chỉ đạo cải cách hành chính tỉnh Thái Nguyên;\n'
)
duoi_qd = (
    'Theo đề nghị của Giám đốc Sở Nội vụ.\n\n'
    'QUYẾT ĐỊNH:\n'
    'Điều 1. Kiện toàn Ban Chỉ đạo cải cách hành chính tỉnh Thái Nguyên.\n'
    'Điều 2. Quyết định này có hiệu lực kể từ ngày ký.\n'
    'Điều 3. Chánh Văn phòng UBND tỉnh, Giám đốc Sở Nội vụ chịu trách nhiệm thi hành Quyết định này./.\n\n'
    'Nơi nhận:\n'
    '- Như Điều 3;\n'
    '- Chủ tịch, các PCT UBND tỉnh;\n'
    '- Lưu: VT, NC.\n\n'
    'CHỦ TỊCH\n'
    'Nguyễn Huy Dũng'
)
tien_do_log = []
m1 = GiaLoi([dau_qd_co_lap, duoi_qd])
k1 = m1.soan_nhap(*DE_QD, tien_do=tien_do_log.append)
b1 = k1['ban_nhap']
phai(
    '1. cắt lặp ở phần Căn cứ rồi viết tiếp đủ QUYẾT ĐỊNH, các Điều, Nơi nhận, người ký',
    len(m1.lich_su) == 2
    and m1.lich_su[1]['mt'] == L.MAX_TOKEN_VIET_TIEP
    and m1.lich_su[1]['tien_to'] == ''
    and '--- ĐOẠN ĐÃ CÓ ---' in m1.lich_su[1]['u']
    and 'QUYẾT ĐỊNH:' in m1.lich_su[1]['u']
    and b1.count('ban hành quy chế hoạt động') == 1
    and 'QUYẾT ĐỊNH:' in b1 and 'Điều 1.' in b1 and 'Điều 3.' in b1
    and 'Nơi nhận:' in b1 and 'Lưu: VT' in b1 and 'CHỦ TỊCH' in b1
    and not KT.lap(b1)
    and chan_lap.cat_lap(b1)[1] is False
    and k1['da_viet_tiep'] is True
    and bool(tien_do_log),
    f'goi={len(m1.lich_su)}, count={b1.count("ban hành quy chế hoạt động")}'
)


# ---------- 2. Cắt lặp sau Điều 1., lời nhắc gọi từ Điều 2. và khử dòng lặp đầu câu trả lời viết tiếp
qd_sau_dieu_1 = (
    'ỦY BAN NHÂN DÂN TỈNH THÁI NGUYÊN    CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n'
    '                                     Độc lập - Tự do - Hạnh phúc\n\n'
    'Số: 145/QĐ-UBND                      Thái Nguyên, ngày 15 tháng 5 năm 2025\n\n'
    'QUYẾT ĐỊNH\n'
    'Về việc kiện toàn Ban Chỉ đạo cải cách hành chính tỉnh Thái Nguyên\n\n'
    'QUYẾT ĐỊNH:\n'
    'Điều 1. Kiện toàn Ban Chỉ đạo cải cách hành chính tỉnh Thái Nguyên gồm các thành viên thuộc các sở, ban, ngành của tỉnh.\n\n'
    '1. Giao Sở Nội vụ chủ trì phối hợp với Văn phòng UBND tỉnh theo dõi, tổng hợp báo cáo kết quả thực hiện.\n\n'
    '2. Giao Sở Nội vụ chủ trì phối hợp với Văn phòng UBND tỉnh theo dõi, tổng hợp báo cáo kết quả thực hiện.\n\n'
)
tiep_trung_dong_dau = (
    '1. Giao Sở Nội vụ chủ trì phối hợp với Văn phòng UBND tỉnh theo dõi, tổng hợp báo cáo kết quả thực hiện.\n'
    'Điều 2. Quyết định này có hiệu lực kể từ ngày ký.\n'
    'Điều 3. Chánh Văn phòng UBND tỉnh chịu trách nhiệm thi hành Quyết định này./.\n\n'
    'Nơi nhận:\n'
    '- Như Điều 3;\n'
    '- Lưu: VT, TH.\n\n'
    'CHỦ TỊCH'
)
m2 = GiaLoi([qd_sau_dieu_1, tiep_trung_dong_dau])
k2 = m2.soan_nhap(*DE_QD)
b2 = k2['ban_nhap']
phai(
    '2. cắt sau Điều 1., lời nhắc đòi từ Điều 2. và bỏ dòng trùng đầu khi ghép',
    len(m2.lich_su) == 2
    and 'Điều 2.' in m2.lich_su[1]['u']
    and b2.count('Giao Sở Nội vụ chủ trì') == 1
    and 'Điều 2. Quyết định này có hiệu lực' in b2
    and 'Điều 3.' in b2 and 'Nơi nhận:' in b2 and 'Lưu: VT' in b2
    and chan_lap.cat_lap(b2)[1] is False
    and not KT.lap(b2),
    f'goi={len(m2.lich_su)}, count={b2.count("Giao Sở Nội vụ chủ trì")}'
)


# ---------- 3. Lượt viết tiếp quay lại đúng khối lặp cũ -> bị chặn lặp và rơi sang chốt cuối Nơi nhận
tiep_van_lap = (
    'Căn cứ Quyết định số 12/2024/QĐ-UBND ngày 10 tháng 4 năm 2024 của UBND tỉnh Thái Nguyên\n'
    'về việc ban hành quy chế hoạt động của Ban Chỉ đạo cải cách hành chính tỉnh Thái Nguyên;\n'
)
chot_noi_nhan = (
    '- Như trên;\n'
    '- Chủ tịch, các PCT UBND tỉnh;\n'
    '- Lưu: VT, NC.\n\n'
    'CHỦ TỊCH'
)
m3 = GiaLoi([dau_qd_co_lap, tiep_van_lap, chot_noi_nhan])
k3 = m3.soan_nhap(*DE_QD)
b3 = k3['ban_nhap']
phai(
    '3. lượt viết tiếp cố lặp khối cũ bị chặn sạch, rơi về chốt Nơi nhận không lặp',
    len(m3.lich_su) == 3
    and m3.lich_su[2]['tien_to'].endswith('\n\nNơi nhận:\n')
    and b3.count('ban hành quy chế hoạt động') == 1
    and 'Nơi nhận:' in b3 and 'Lưu: VT' in b3 and 'CHỦ TỊCH' in b3
    and chan_lap.cat_lap(b3)[1] is False
    and not KT.lap(b3)
    and k3['da_viet_tiep'] is True,
    f'goi={len(m3.lich_su)}, count={b3.count("ban hành quy chế hoạt động")}'
)


# ---------- 4. Giả lập MayLlama._sinh tự cắt trong luồng và báo cat_lap trong self.do
m4 = GiaMayLlama([dau_qd_co_lap, duoi_qd])
k4 = m4.soan_nhap(*DE_QD)
b4 = k4['ban_nhap']
phai(
    '4. tương thích MayLlama._sinh (tự cắt trong stream + ghi self.do[-1]["cat_lap"])',
    len(m4.lich_su) == 2
    and m4.do[0]['cat_lap'] is True
    and '--- ĐOẠN ĐÃ CÓ ---' in m4.lich_su[1]['u']
    and 'QUYẾT ĐỊNH:' in b4 and 'Điều 3.' in b4 and 'Nơi nhận:' in b4
    and b4.count('ban hành quy chế hoạt động') == 1
    and not KT.lap(b4),
    f'goi={len(m4.lich_su)}, do={m4.do}'
)


# ---------- 5. Cắt lặp giữa câu dở dang -> hoàn thiện tiếp câu, không chèn "./." phá giữa câu
cd_do_dang = (
    'CÔNG ĐIỆN\n'
    'Về việc khắc phục hậu quả tai nạn giao thông\n\n'
    '1. Chủ tịch Ủy ban nhân dân tỉnh Bình Thuận chỉ đạo tổ chức thăm hỏi,\n'
    'động viên gia đình người bị nạn; hỗ trợ tối đa về vật chất, tinh thần cho gia đình\n'
    'người bị nạn theo quy định của pháp luật; phối hợp chặt chẽ với Bộ Công an điều\n'
    'tra làm rõ nguyên nhân vụ tai nạn để xử lý nghiêm vi phạm theo quy định của pháp luật.\n\n'
    '2. Chủ tịch Ủy ban nhân dân tỉnh Ninh Thuận chỉ đạo tổ chức thăm hỏi,\n'
    'động viên gia đình người bị nạn; hỗ trợ tối đa về vật chất, tinh thần cho gia đình\n'
    'người bị nạn theo quy định của pháp luật; phối hợp chặt chẽ với Bộ Công an điều\n'
    'tra làm rõ nguyên nhân vụ tai nạn để xử lý nghiêm vi phạm theo quy định của pháp luật.\n'
)
cd_tiep = (
    'hỗ trợ gia đình các nạn nhân và phối hợp với Bộ Giao thông vận tải khắc phục điểm đen giao thông./.\n\n'
    'Nơi nhận:\n'
    '- Như trên;\n'
    '- Lưu: VT, CN.\n\n'
    'THỦ TƯỚNG'
)
m5 = GiaLoi([cd_do_dang, cd_tiep])
k5 = m5.soan_nhap(*DE_CD)
b5 = k5['ban_nhap']
phai(
    '5. cắt giữa câu dở dang -> nối câu liền mạch, không chèn "./." phá câu',
    'tỉnh Ninh Thuận chỉ đạo tổ chức thăm hỏi, hỗ trợ gia đình các nạn nhân' in b5
    and 'thăm hỏi./.' not in b5
    and 'Nơi nhận:' in b5 and 'Lưu: VT' in b5 and 'THỦ TƯỚNG' in b5
    and chan_lap.cat_lap(b5)[1] is False,
    f'b5={b5!r}'
)


# ---------- 6. Cắt lặp trong mục Nơi nhận (thiếu Lưu: VT. và người ký) -> viết tiếp phần cuối Nơi nhận
nn_lap = (
    'CÔNG ĐIỆN\n'
    'Về việc khắc phục hậu quả tai nạn giao thông\n\n'
    '1. Các bộ, ngành và địa phương khẩn trương triển khai giải pháp bảo đảm an toàn giao thông./.\n\n'
    'Nơi nhận:\n'
    '- Văn phòng Trung ương Đảng, Văn phòng Chủ tịch nước, Văn phòng Quốc hội;\n'
    '- Các Bộ: Công an, Giao thông vận tải, Y tế, Tài chính, Kế hoạch và Đầu tư;\n'
    '- Văn phòng Trung ương Đảng, Văn phòng Chủ tịch nước, Văn phòng Quốc hội;\n'
    '- Các Bộ: Công an, Giao thông vận tải, Y tế, Tài chính, Kế hoạch và Đầu tư;\n'
)
nn_tiep = (
    '- Lưu: VT, CN.\n\n'
    'THỦ TƯỚNG'
)
m6 = GiaLoi([nn_lap, nn_tiep])
k6 = m6.soan_nhap(*DE_CD)
b6 = k6['ban_nhap']
phai(
    '6. cắt lặp trong Nơi nhận (thiếu Lưu: VT.) -> bổ sung Lưu: VT. và người ký',
    len(m6.lich_su) == 2
    and b6.count('Văn phòng Trung ương Đảng') == 1
    and b6.count('Nơi nhận:') == 1
    and 'Lưu: VT' in b6 and 'THỦ TƯỚNG' in b6
    and chan_lap.cat_lap(b6)[1] is False,
    f'goi={len(m6.lich_su)}, nn_count={b6.count("Nơi nhận:")}'
)


# ---------- 7. Bản sạch đủ phần cuối -> chỉ gọi _sinh 1 lần, giữ nguyên từng ký tự
ban_du = (
    'CÔNG ĐIỆN\n'
    'Về việc khắc phục hậu quả tai nạn giao thông\n\n'
    '1. Chủ động triển khai phương án bảo đảm an toàn giao thông./.\n\n'
    'Nơi nhận:\n'
    '- Như trên;\n'
    '- Lưu: VT, CN.\n\n'
    'THỦ TƯỚNG'
)
m7 = GiaLoi([ban_du])
k7 = m7.soan_nhap(*DE_CD)
phai(
    '7. bản sạch đủ phần cuối không bị viết tiếp và giữ nguyên chữ',
    len(m7.lich_su) == 1 and k7['da_viet_tiep'] is False and k7['ban_nhap_tho'] == ban_du
)


# ---------- 8. Bản bị cụt do chạm giới hạn token (không có lặp, cụt giữa câu, thiếu phần cuối) -> gọi viet_tiep_sau_cat
qd_cut_token = (
    'ỦY BAN NHÂN DÂN TỈNH THÁI NGUYÊN    CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n'
    '                                     Độc lập - Tự do - Hạnh phúc\n\n'
    'Số: 145/QĐ-UBND                      Thái Nguyên, ngày 15 tháng 5 năm 2025\n\n'
    'QUYẾT ĐỊNH\n'
    'Về việc kiện toàn Ban Chỉ đạo cải cách hành chính tỉnh Thái Nguyên\n\n'
    'QUYẾT ĐỊNH:\n'
    'Điều 1. Kiện toàn Ban Chỉ đạo cải cách hành chính tỉnh Thái Nguyên, giao Sở Nội vụ chủ trì'
)
qd_tiep_token = (
    'phối hợp với các sở, ban, ngành tổ chức thực hiện.\n'
    'Điều 2. Quyết định này có hiệu lực thi hành kể từ ngày ký.\n'
    'Điều 3. Chánh Văn phòng UBND tỉnh, Giám đốc Sở Nội vụ chịu trách nhiệm thi hành Quyết định này./.\n\n'
    'Nơi nhận:\n'
    '- Như Điều 3;\n'
    '- Lưu: VT, NC.\n\n'
    'CHỦ TỊCH'
)
m9 = GiaLoi([qd_cut_token, qd_tiep_token])
k9 = m9.soan_nhap(*DE_QD)
b9 = k9['ban_nhap']
phai(
    '8. bản cụt giữa câu do chạm giới hạn token -> gọi viet_tiep_sau_cat nối câu và viết đủ đuôi',
    len(m9.lich_su) == 2
    and 'bị dừng giữa chừng (chưa hoàn thành phần cuối)' in m9.lich_su[1]['u']
    and 'Sở Nội vụ chủ trì phối hợp với các sở, ban, ngành' in b9
    and 'Điều 2.' in b9 and 'Điều 3.' in b9 and 'Nơi nhận:' in b9 and 'Lưu: VT' in b9 and 'CHỦ TỊCH' in b9
    and k9['da_viet_tiep'] is True
    and any(c['ma'] == 'da_viet_tiep' and 'giới hạn độ dài' in c['giai_thich'] for c in k9['co']),
    f'goi={len(m9.lich_su)}, b9={b9!r}'
)


# ---------- 9. Bản cụt do chạm giới hạn token mà viet_tiep_sau_cat vẫn thiếu Nơi nhận -> rơi về chốt viet_tiep_cuoi
m10 = GiaLoi([
    qd_cut_token,
    'phối hợp với các sở, ban, ngành tổ chức thực hiện.',
    '- Như trên;\n- Lưu: VT, NC.\n\nCHỦ TỊCH'
])
k10 = m10.soan_nhap(*DE_QD)
b10 = k10['ban_nhap']
phai(
    '9. bản cụt do chạm giới hạn token vẫn thiếu Nơi nhận sau viet_tiep_sau_cat -> chốt cuối viet_tiep_cuoi',
    len(m10.lich_su) == 3
    and m10.lich_su[2]['tien_to'].endswith('./.\n\nNơi nhận:\n')
    and 'Sở Nội vụ chủ trì phối hợp với các sở, ban, ngành tổ chức thực hiện./.' in b10
    and 'Nơi nhận:' in b10 and 'Lưu: VT' in b10 and 'CHỦ TỊCH' in b10
    and k10['da_viet_tiep'] is True,
    f'goi={len(m10.lich_su)}, b10={b10!r}'
)


# ---------- 10. Hồi quy chan_lap.cat_lap trên toàn bộ 194 văn bản thật: 0 cắt nhầm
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
        _, bi_cat = chan_lap.cat_lap(r['dap_an']['van_ban_tham_chieu'])
        if bi_cat:
            cat_nham.append(r['id'])
phai(f'10. chan_lap.cat_lap không cắt nhầm văn bản thật ({len(cat_nham)}/{tong_that})', tong_that > 0 and not cat_nham)

sys.exit(1 if loi_dem else 0)
