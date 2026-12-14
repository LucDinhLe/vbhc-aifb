"""Chặn lặp khi sinh văn bản (giao thức 1.3, QĐ-14; mở rộng S1 cho lặp không có dòng trống).

Phạt lặp (giao thức 1.2) chỉ nhìn 64 token gần nhất nên không chặn được khối 100–200 token lặp lại.
Hàm khoi_lap(van_ban) được gọi mỗi khi luồng sinh có ký tự xuống dòng ('\\n') và trả về vị trí cắt
ngay trước phần lặp đầu tiên, hoặc None nếu chưa lặp.

Các dạng lặp được bắt:
  0. Lặp nguyên đoạn (cách nhau bởi dòng trống \\n\\s*\\n) dài từ 60 ký tự (giữ nguyên hành vi cũ).
  1. Một dòng hoàn chỉnh dài từ 160 ký tự lặp lại lần 2 (đoạn nằm trọn trên một dòng hoặc mục khác tiêu đề nhưng thân trùng hệt).
  2. Lặp chu kỳ liền kề: p dòng không rỗng cuối (1 <= p <= 12) giống hệt p dòng ngay trước, tổng từ 120 ký tự
     (bắt lặp không dòng trống, lặp xen kẽ 2 khối, lặp bảng, lặp đánh số 1., 2., 3...).
  3. Cặp 2 dòng không rỗng liên tiếp (tổng từ 100 ký tự) xuất hiện từ lần thứ 3 trở lên
     (bắt lặp khung đầu giống hệt chỉ đổi vài chữ cuối).
  4. Chuỗi 3 dòng không rỗng liên tiếp (tổng từ 180 ký tự) xuất hiện lại lần 2 (kể cả cách nhau bởi dòng tiêu đề khác).
  5. Một dòng từ 50 ký tự xuất hiện từ lần thứ 4 trở lên (bắt lặp khung ngắn nhiều lần có biến thể nhỏ xen kẽ).
"""
import re
import unicodedata

_RE_DAU_DOAN = re.compile(r'^\s*(\d+|[a-zđ])[.)]\s*')
_RE_DAU_DONG = re.compile(r'^\s*(?:(?:[ivxlcdm]+|\d+|[a-zđ])[.)]|[-+•*])\s*')
_RE_KHOANG_TRANG = re.compile(r'\s+')
_RE_DOAN_TRONG = re.compile(r'(\n\s*\n)')


def _chuan(x):
    return _RE_KHOANG_TRANG.sub(' ', _RE_DAU_DOAN.sub('', unicodedata.normalize('NFC', x).strip().lower()))


def _chuan_dong(x):
    s = unicodedata.normalize('NFC', x).strip().lower()
    s = _RE_DAU_DONG.sub('', s)
    return _RE_KHOANG_TRANG.sub(' ', s).strip()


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

    dong = []  # (vi_tri_ky_tu_dau_dong, chuoi_chuan)
    pos = 0
    for ln in raw:
        norm = _chuan_dong(ln)
        if norm:
            dong.append((pos, norm))
        pos += len(ln)

    n = len(dong)
    if n < 2:
        return None

    last_pos, last_norm = dong[-1]

    # 1. Một dòng dài (đoạn nằm trọn trên 1 dòng) lặp lại lần 2
    if len(last_norm) >= 160:
        for _, prev_norm in dong[:-1]:
            if prev_norm == last_norm:
                return last_pos

    # 2. Lặp chu kỳ liền kề: p dòng cuối giống hệt p dòng ngay trước (1 <= p <= 12, tổng >= 120 ký tự)
    max_p = min(12, n // 2)
    for p in range(1, max_p + 1):
        if sum(len(dong[n - p + j][1]) for j in range(p)) < 120:
            continue
        if all(dong[n - p + j][1] == dong[n - 2 * p + j][1] for j in range(p)):
            return dong[n - p][0]

    # 3. Cặp 2 dòng liên tiếp (>= 100 ký tự) xuất hiện từ lần thứ 3 trở lên
    if n >= 6:
        pair = (dong[-2][1], dong[-1][1])
        if len(pair[0]) + len(pair[1]) >= 100:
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

    # 4. Chuỗi 3 dòng liên tiếp (>= 180 ký tự) xuất hiện lại lần 2 (kể cả xen tiêu đề mục khác)
    if n >= 6:
        tri = (dong[-3][1], dong[-2][1], dong[-1][1])
        if len(tri[0]) + len(tri[1]) + len(tri[2]) >= 180:
            for i in range(n - 5):
                if (dong[i][1], dong[i + 1][1], dong[i + 2][1]) == tri:
                    return dong[-3][0]

    # 5. Một dòng >= 50 ký tự lặp từ lần thứ 4 trở lên
    if len(last_norm) >= 50:
        if sum(1 for _, prev_norm in dong[:-1] if prev_norm == last_norm) >= 3:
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
