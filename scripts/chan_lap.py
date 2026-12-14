"""Chặn lặp khi sinh văn bản (giao thức 1.3, QĐ-14; mở rộng S1/S1c cho lặp không có dòng trống).

Phạt lặp (giao thức 1.2) chỉ nhìn 64 token gần nhất nên không chặn được khối 100–200 token lặp lại.
Hàm khoi_lap(van_ban) được gọi mỗi khi luồng sinh có ký tự xuống dòng ('\\n') và trả về vị trí cắt
ngay trước phần lặp đầu tiên, hoặc None nếu chưa lặp.

Các dạng lặp được bắt:
  0. Lặp nguyên đoạn (cách nhau bởi dòng trống \\n\\s*\\n) dài từ 60 ký tự (giữ nguyên hành vi cũ).
  1. Lặp chu kỳ liền kề: p dòng không rỗng cuối (1 <= p <= 12) giống hệt p dòng ngay trước, tổng từ 120 ký tự
     (bắt lặp 1 dòng dài liền kề, lặp khối không dòng trống, lặp xen kẽ 2 khối, lặp bảng, lặp đánh số 1., 2., 3...).
  2. Chuỗi 3 dòng không rỗng liên tiếp (tổng từ 180 ký tự) xuất hiện lại lần 2 (kể cả cách nhau bởi dòng tiêu đề khác).
  3. Lặp cặp 2 dòng không rỗng liên tiếp:
     - Thân 2 dòng rất dài (>= 360 ký tự) lặp từ lần thứ 3 trở lên (ví dụ thân bài trùng hệt dưới các mục II., IV., V.).
     - Khung 2 dòng (>= 100 ký tự) chỉ kết luận sau khi dòng tiếp theo của chu kỳ đã xuất hiện và đủ từ 5 lần trở lên,
       tránh cắt nhầm 3–4 mục hợp lệ dùng chung 2 dòng mô tả rồi khác đơn vị phối hợp.
  4. Lặp dòng văn xuôi dày (không áp cho tiêu đề cột bảng): dòng >= 65 ký tự xuất hiện 5 lần liên tiếp trong chu kỳ hẹp
     (mỗi khoảng cách <= 5 dòng không rỗng) hoặc từ lần thứ 6 trở lên trong toàn văn bản.
"""
import re
import unicodedata

_RE_DAU_DOAN = re.compile(r'^\s*(\d+|[a-zđ])[.)]\s*')
_RE_DAU_DONG = re.compile(r'^\s*(?:(?:[ivxlcdm]+|\d+|[a-zđ])[.)]|[-+•*])\s*')
_RE_KHOANG_TRANG = re.compile(r'\s+')
_RE_DOAN_TRONG = re.compile(r'(\n\s*\n)')
_RE_COT_BANG = re.compile(r'\t| {2,}')
_RE_DAU_BANG = re.compile(r'^(?:stt|tt)\b', re.I)


def _chuan(x):
    return _RE_KHOANG_TRANG.sub(' ', _RE_DAU_DOAN.sub('', unicodedata.normalize('NFC', x).strip().lower()))


def _chuan_dong(x):
    s = unicodedata.normalize('NFC', x).strip().lower()
    s = _RE_DAU_DONG.sub('', s)
    return _RE_KHOANG_TRANG.sub(' ', s).strip()


def _la_tieu_de_bang(raw_line, norm_line):
    """Nhận diện dòng tiêu đề cột bảng để không cắt nhầm phụ lục lặp tiêu đề qua nhiều trang."""
    s = raw_line.strip()
    if not s:
        return False
    if s.count('|') >= 2:
        return True
    if len(_RE_COT_BANG.split(s)) >= 3:
        return True
    if _RE_DAU_BANG.match(norm_line) and not s.endswith(('.', ';', ':')):
        return True
    return False


def khoi_lap_doan(van_ban):
    """Luật gốc QĐ-14: lặp nguyên đoạn tách bằng dòng trống (từ 60 ký tự)."""
    phan = _RE_DOAN_TRONG.split(van_ban)
    doan = phan[0::2]
    if len(doan) < 3:
        return None
    xong = doan[:-1]  # đoạn cuối có thể chưa viết xong
    cuoi = _chuan(xong[-1])
    if len(cuoi) >= 60 and cuoi in {_chuan(x) for x in xong[:-1]}:
        return len(''.join(phan[:2 * (len(xong) - 1)])).__int__()
    return None


def khoi_lap_dong(van_ban):
    """Bắt lặp theo dòng và khối dòng không cần dòng trống, chịu được đổi số thứ tự đầu dòng."""
    raw = van_ban.splitlines(keepends=True)
    if not raw:
        return None
    if not raw[-1].endswith(('\n', '\r')):
        raw = raw[:-1]  # dòng cuối chưa kết thúc
    if len(raw) < 2:
        return None

    dong = []  # (vi_tri_ky_tu_dau_dong, chuoi_chuan, dong_tho)
    pos = 0
    for ln in raw:
        norm = _chuan_dong(ln)
        if norm:
            dong.append((pos, norm, ln))
        pos += len(ln)

    n = len(dong)
    if n < 2:
        return None

    last_pos, last_norm, last_raw = dong[-1]

    # 1. Lặp chu kỳ liền kề: p dòng không rỗng cuối giống hệt p dòng ngay trước (1 <= p <= 12, tổng >= 120 ký tự)
    max_p = min(12, n // 2)
    for p in range(1, max_p + 1):
        if sum(len(dong[n - p + j][1]) for j in range(p)) < 120:
            continue
        if all(dong[n - p + j][1] == dong[n - 2 * p + j][1] for j in range(p)):
            return dong[n - p][0]

    # 2. Chuỗi 3 dòng không rỗng liên tiếp (>= 180 ký tự) xuất hiện lại lần 2 (kể cả xen tiêu đề mục khác)
    if n >= 6:
        tri = (dong[-3][1], dong[-2][1], dong[-1][1])
        if len(tri[0]) + len(tri[1]) + len(tri[2]) >= 180:
            for i in range(n - 5):
                if (dong[i][1], dong[i + 1][1], dong[i + 2][1]) == tri:
                    return dong[-3][0]

    # 3a. Thân 2 dòng rất dài (>= 360 ký tự) xuất hiện từ lần thứ 3 trở lên dưới các tiêu đề khác nhau
    if n >= 6:
        pair = (dong[-2][1], dong[-1][1])
        if len(pair[0]) + len(pair[1]) >= 360:
            hits = 0
            i = 0
            limit = n - 2
            while i <= limit - 2:
                if dong[i][1] == pair[0] and dong[i + 1][1] == pair[1]:
                    hits += 1
                    if hits >= 2:
                        return dong[-2][0]
                    i += 2
                else:
                    i += 1

    # 3b. Khung 2 dòng (>= 100 ký tự) xuất hiện từ lần thứ 5 trở lên, kiểm sau khi dòng kết chu kỳ đã xuất hiện
    if n >= 12:
        pair_done = (dong[-3][1], dong[-2][1])
        if len(pair_done[0]) + len(pair_done[1]) >= 100:
            hits = 0
            i = 0
            limit = n - 3
            while i <= limit - 2:
                if dong[i][1] == pair_done[0] and dong[i + 1][1] == pair_done[1]:
                    hits += 1
                    if hits >= 4:
                        return dong[-3][0]
                    i += 2
                else:
                    i += 1

    # 4. Dòng văn xuôi >= 65 ký tự (không phải tiêu đề bảng) lặp dày:
    #    5 lần liên tiếp trong chu kỳ hẹp (mỗi bước cách <= 5 dòng), hoặc từ lần 6 trở lên toàn bài
    if len(last_norm) >= 65 and not _la_tieu_de_bang(last_raw, last_norm):
        idxs = [i for i in range(n) if dong[i][1] == last_norm]
        if len(idxs) >= 6:
            return last_pos
        if len(idxs) >= 5:
            tail = idxs[-5:]
            if all(1 <= tail[j + 1] - tail[j] <= 5 for j in range(4)):
                return last_pos

    return None


def khoi_lap(van_ban):
    """Trả về vị trí cắt nếu phần vừa hoàn thành lặp lại phần trước; None nếu chưa lặp."""
    k = khoi_lap_doan(van_ban)
    if k is not None:
        return k
    return khoi_lap_dong(van_ban)


def cat_lap(van_ban, bat_dau=0):
    """Chạy khoi_lap lũy tiến sau mỗi dấu xuống dòng từ vị trí bat_dau (đúng cách _sinh kiểm theo luồng).

    Trả (chuỗi sau khi cắt, đã_cắt). Không cắt lùi trước vị trí bat_dau.
    """
    if not van_ban:
        return van_ban, False
    bat_dau = max(0, min(bat_dau, len(van_ban)))
    pos = bat_dau
    while True:
        idx = van_ban.find('\n', pos)
        if idx == -1:
            # Chuỗi đã kết thúc hoàn toàn: kiểm nốt đoạn/dòng cuối nếu thiếu dấu xuống dòng kết thúc.
            if not van_ban.endswith('\n\n'):
                k = khoi_lap(van_ban + '\n\n')
                if k is not None and k < len(van_ban):
                    return van_ban[:max(bat_dau, k)], True
            return van_ban, False
        k = khoi_lap(van_ban[:idx + 1])
        if k is not None:
            return van_ban[:max(bat_dau, k)], True
        pos = idx + 1
