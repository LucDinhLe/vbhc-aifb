"""Bàn soạn thảo VBHC · lõi (mốc K1). Ba việc đã có số đo trên VBHC-Bench, bọc lại từ đúng đường chấm:
  soạn nháp        v6 + giao thức 2.1 (tra cứu, phạt lặp 1,1, chặn lặp khối, điền căn cứ tất định), kèm cờ kiểm
  rà thể thức      luật viết tay, không dùng mô hình
  trích thông tin  v6 giao thức 1.1 (giải mã tham lam), bốn trường
Lời yêu cầu dựng ở đây phải trùng từng ký tự với m3/test_de.jsonl; đầu ra phải trùng tệp đã công bố (ban_soan_thao/kiem_k1.py).
Lớp Loi không cần mô hình (chạy được ở mọi máy). Lớp May thêm mô hình, chỉ chạy trên Mac Apple Silicon có mlx_lm.
"""
import collections, datetime, json, os, re, sys, time
GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(GOC)   # các mô-đun đường chấm đọc tệp theo đường dẫn tương đối từ gốc repo
sys.path.insert(0, os.path.join(GOC, 'scripts'))
import tra_cuu, dien_can_cu, chan_lap, kiem_trung_thuc as KT, cham_diem, sot_bo_may
import the_thuc_nd30 as v1, the_thuc_nd30_v2 as v2, moc_khong_mo_hinh as MOC

HE = 'Bạn là trợ lý soạn thảo và rà soát văn bản hành chính Việt Nam theo Nghị định 30/2020/NĐ-CP.'
LOAI_SOAN = ('Công văn', 'Thông báo', 'Quyết định (cá biệt)', 'Công điện')   # bốn loại v6 đã học (m7b/train.jsonl)
LOAI_CHUA = {'Chỉ thị': 'v6 chưa học loại này', 'Kế hoạch': 'v6 chưa học loại này, v7 chưa qua cổng (M9)', 'Báo cáo': 'v6 chưa học loại này, v7 chưa qua cổng (M9)', 'Tờ trình': 'chưa có dữ liệu huấn luyện (bỏ khỏi phạm vi M8 vì thiếu nguồn công khai)'}
LOAI_TRICH = ['Công văn', 'Thông báo', 'Quyết định (cá biệt)', 'Công điện', 'Chỉ thị']
MOC_ND30 = '2020-03-05'
DVD = 'm7/dong_vien_dan.json'; SOT_BAN = 'v0'   # đúng điều kiện của tệp v6 + 2.0 đã công bố
TEN_LOI = {'KHONG_LOI': 'không có lỗi nào trong danh sách', 'quoc_hieu_viet_tat': 'Quốc hiệu viết tắt hoặc thiếu', 'tieu_ngu_hoa_sai': 'Tiêu ngữ viết hoa sai',
           'so_thieu_hai_cham': 'Dòng số, ký hiệu thiếu dấu hai chấm sau chữ Số', 'ky_hieu_dao': 'Ký hiệu đảo thứ tự tên loại và cơ quan',
           'ngay_dang_so': 'Ngày ban hành viết dạng số thay vì "ngày ... tháng ... năm ..."', 'ngay_thieu_so_0': 'Ngày dưới 10 hoặc tháng 1, 2 thiếu số 0 ở trước',
           'ten_loai_viet_thuong': 'Tên loại văn bản không viết hoa', 'cong_van_thieu_trich_yeu': 'Công văn thiếu trích yếu V/v', 'thieu_noi_nhan': 'Thiếu mục Nơi nhận',
           'luu_sai': 'Mục lưu không ghi "Lưu: VT"', 'thieu_ket_thuc': 'Nội dung không kết thúc bằng "./."'}
THU_TU = ['L01', 'L13', 'L03', 'L05', 'L15', 'L06', 'L07', 'L09', 'L10', 'L12', 'L14']   # thứ tự của mốc luật (scripts/moc_khong_mo_hinh.py)
GIAI_THICH = {'khong_co': 'nghị định này không có trong chỉ mục', 'sai_ngay': 'ngày ghi không khớp ngày ban hành thật', 'sau_ngay_van_ban': 'văn bản được dẫn ban hành sau ngày của văn bản đang soạn',
              'sai_noi_dung': 'mô tả không khớp trích yếu thật', 'khong_kiem_duoc': 'máy không kiểm được, người soát'}

# ---------- phần đầu văn bản: tách khối tên cơ quan (trái) khỏi khối quốc hiệu, tiêu ngữ (phải) để trang trình bày thành hai khối
RE_QH = re.compile(r'CỘNG\s+H(?:OÀ|ÒA)\s+XÃ\s+HỘI\s+CHỦ\s+NGHĨA\s+VIỆT\s+NAM', re.I)
RE_TN = re.compile(r'Độc\s+lập\s*[-–—]\s*Tự\s+do\s*[-–—]\s*Hạnh\s+phúc', re.I)
RE_SO = re.compile(r'Số\s*:\s*\d+[a-z]?\s*/\s*[^\s,;]+')
RE_DDN = re.compile(r'\S[^\n]*?,\s*ngày\s+\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+\d{4}')
def tach_phan_dau(van_ban):
    """Trả {'co_quan': [dòng], 'so', 'quoc_hieu', 'tieu_ngu', 'dia_danh_ngay', 'dau_tho', 'noi'} hoặc None nếu phần đầu không theo dạng nhận ra được.
    Chỉ để trình bày: dau_tho + noi + phần còn lại luôn bằng đúng văn bản gốc, không sửa chữ nào của mô hình."""
    D = van_ban.split('\n'); i0 = next((i for i, d in enumerate(D) if d.strip()), None)
    if i0 is None or not RE_QH.search(D[i0]): return None
    it = next((i for i in range(i0, min(i0 + 3, len(D))) if RE_TN.search(D[i])), None)
    if it is None: return None
    iso = next((i for i in range(it, min(it + 5, len(D))) if RE_SO.search(D[i])), None)
    if iso is None: return None
    ing = next((i for i in range(it, min(iso + 3, len(D))) if RE_DDN.search(RE_TN.sub('', D[i]))), None); ic = max(iso, ing if ing is not None else iso)
    trai, r = [], {'quoc_hieu': '', 'tieu_ngu': '', 'dia_danh_ngay': '', 'so': ''}
    for i in range(i0, ic + 1):
        d = D[i]
        for khoa, mau in (('quoc_hieu', RE_QH), ('tieu_ngu', RE_TN), ('so', RE_SO)):
            m = mau.search(d)
            if m and not r[khoa]: r[khoa] = re.sub(r'\s+', ' ', m.group(0)).strip(); d = d[:m.start()] + '\x00' + d[m.end():]
        m = RE_DDN.search(d.replace('\x00', ' ').strip()) if not r['dia_danh_ngay'] else None
        if m: r['dia_danh_ngay'] = re.sub(r'\s+', ' ', m.group(0)).strip(); d = d.replace(m.group(0), '\x00')
        for manh in d.split('\x00'):
            manh = re.sub(r'[—–_\-]{3,}', ' ', manh).strip(' \t:`\'')
            if len(manh) >= 2: trai.append(re.sub(r'\s+', ' ', manh))
    if not trai or len(trai) > 3 or not r['so'] or any(len(x) > 90 for x in trai): return None
    dau = '\n'.join(D[:ic + 1]) + ('\n' if ic + 1 < len(D) else ''); con = van_ban[len(dau):]; noi = con[:len(con) - len(con.lstrip('\n'))]
    return dict(r, co_quan=trai, dau_tho=dau, noi=noi)

class TuChoi(ValueError):
    """Đầu vào nằm ngoài phạm vi đã đo. Thông báo nói rõ lý do; không cố làm."""

# ---------- lời yêu cầu (trùng từng ký tự với scripts/m3_dung_bo.py)
def de_soan(loai, co_quan, so_ky_hieu, ngay, trich_yeu):
    y, m, d = ngay.split('-')
    return (f'Soạn hoàn chỉnh một văn bản loại "{loai}" đúng thể thức Nghị định 30/2020/NĐ-CP với thông tin sau:\n- Cơ quan ban hành: {co_quan}\n- Số, ký hiệu: {so_ky_hieu}\n'
            f'- Ngày ban hành: ngày {d} tháng {m if int(m) < 3 else int(m)} năm {y}\n- Trích yếu nội dung: {trich_yeu}\nViết đủ các thành phần thể thức và phần nội dung phù hợp với trích yếu. Chỉ trả về văn bản.')
def de_trich(t):
    return ('Đọc văn bản và trả về JSON với đúng bốn khóa: "so_ky_hieu", "ngay_ban_hanh" (dạng YYYY-MM-DD), "loai_van_ban" (một trong: ' + ', '.join(LOAI_TRICH) + '), "trich_yeu".\n\nVĂN BẢN:\n'
            + t[:5000] + ('\n[...]\n' + t[-1200:] if len(t) > 6200 else t[5000:]))

# ---------- chặn đầu vào
def kiem_dau_vao(loai, co_quan, so_ky_hieu, ngay, trich_yeu, ngoai_pham_vi=False, loai_them=()):
    """Trả (năm trường đã gọn, danh sách cảnh báo). Ném TuChoi nếu ngoài phạm vi đã đo.
    ngoai_pham_vi=True chỉ dành cho phép thử trùng khớp (bộ đề có 1 đề Chỉ thị), sản phẩm không dùng.
    loai_them: loại nhận thêm cho đường không dùng mô hình (ô Từ văn bản cũ, QĐ-47)."""
    if loai not in LOAI_SOAN and loai not in loai_them and not ngoai_pham_vi:
        raise TuChoi(f'Loại "{loai}" chưa hỗ trợ: {LOAI_CHUA.get(loai, "ngoài bốn loại v6 đã học")}. Bản 1 soạn: {", ".join(LOAI_SOAN)}.')
    co_quan, so_ky_hieu, trich_yeu = (re.sub(r'\s*\n\s*', ' ', x or '').strip() for x in (co_quan, so_ky_hieu, trich_yeu))
    for ten, x in (('Cơ quan ban hành', co_quan), ('Số, ký hiệu', so_ky_hieu), ('Trích yếu', trich_yeu)):
        if not x: raise TuChoi(f'Thiếu trường "{ten}".')
    if not re.fullmatch(r'\d+[a-z]?/\S+', so_ky_hieu): raise TuChoi(f'Số, ký hiệu "{so_ky_hieu}" không đúng dạng <số>/<ký hiệu>, ví dụ 145/TB-UBND.')
    try: datetime.date.fromisoformat(ngay)
    except Exception: raise TuChoi(f'Ngày "{ngay}" phải ở dạng YYYY-MM-DD.')
    if ngay < MOC_ND30: raise TuChoi('Ngày trước 05/3/2020: Nghị định 30/2020 chưa có hiệu lực, ngoài phạm vi dữ liệu.')
    cb = []
    if ngay >= '2026-01-01': cb.append('Văn bản từ năm 2026: trên 20 văn bản năm 2026 mà mô hình chưa từng học, chỉ 65% bản nháp sạch lỗi, phần lớn sai tên cơ quan hoặc địa danh theo thời điểm. Soát kỹ tên người, tên cơ quan.')
    tl = v2.TL.get(loai)
    if tl and not re.fullmatch(r'\d+[a-z]?/' + tl + r'-.+', so_ky_hieu): cb.append(f'Ký hiệu của {loai} thường mang chữ viết tắt {tl} (ví dụ 12/{tl}-UBND).')
    return (loai, co_quan, so_ky_hieu, ngay, trich_yeu), cb

# ---------- rà thể thức: luật viết tay, không mô hình
def ra_the_thuc(van_ban, so_ky_hieu=None, loai=None):
    """Mười một lỗi thể thức đã đo ở T2. Không cho so_ky_hieu, loai thì đọc từ văn bản như mốc luật.
    'ma_dau' là câu trả lời một mã của mốc luật (đúng cách T2 được chấm); 'loi' là mọi luật bắt được."""
    t = van_ban or ''
    if so_ky_hieu is None or loai is None:
        code = MOC.ma(t); loai, dao = MOC.loai(code)
    else: code, dao = so_ky_hieu, False
    k = v2.kiem({'text': t, 'so_ky_hieu_chuan': code or '0/X', 'loai_van_ban': loai})
    loi, kxd = [], []
    if dao: loi.append({'ma': 'ky_hieu_dao', 'ten': TEN_LOI['ky_hieu_dao'], 'chi_tiet': f'Ký hiệu đọc được: {code}', 'can_cu': v2.LUAT['L14'][2]})
    for L in THU_TU:
        if not k.get(L): continue
        if k[L] == v1.KXD: kxd.append(MOC.M[L]); continue
        if MOC.M[L] not in [x['ma'] for x in loi]: loi.append({'ma': MOC.M[L], 'ten': TEN_LOI[MOC.M[L]], 'chi_tiet': k[L], 'can_cu': v2.LUAT[L][2]})
    return {'so_ky_hieu_doc_duoc': code, 'loai_doc_duoc': loai, 'ma_dau': loi[0]['ma'] if loi else 'KHONG_LOI', 'loi': loi, 'khong_xac_dinh': kxd}

# ---------- lõi không mô hình: tra cứu trước khi viết, điền và kiểm sau khi viết
# ---------- kiểm nội dung tất định (QĐ-27, lỗi K3 mô phỏng: máy báo "không thấy lỗi" trên bản còn chỗ trống, bị cắt, có ngày và số liệu tự thêm)
RE_CHO_TRONG = re.compile(r'\[(?:Họ và tên|Họ tên|tên|Tên|số|Số|ngày|địa danh|Địa danh|cơ quan|Cơ quan|chức vụ|Chức vụ|\.\.\.|…)[^\]\n]{0,30}\]|…|\.{4,}')
RE_NGAY_ND = re.compile(r'ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})|(?<![\d/])(\d{1,2})/(\d{1,2})/(\d{4})(?![\d/])', re.I)
RE_SO_LIEU = re.compile(r'(?<![\w/.])(\d[\d.,]*)\s*(MW|GW|kWh|ca(?:\s+mắc)?|người|hộ|tỷ\s+đồng|triệu\s+đồng|nghìn\s+tỷ|ha|km|tấn|%)(?![\wà-ỹ])')
def _iso_ngay(m):
    g = [x for x in m.groups() if x]
    try: return datetime.date(int(g[2]), int(g[1]), int(g[0])).isoformat()
    except (ValueError, IndexError): return None
TRUNG_THUC = ('vien_dan', 'vai', 'thoi_diem', 'lap')   # bốn nhóm cờ của bộ kiểm trung thực trên VBHC-Bench; 'sach' chỉ tính bốn nhóm này để trùng đường chấm (K1)
def kiem_noi_dung(bai, dau_vao='', ngay='', soan=True):
    """Ba phép kiểm không cần mô hình. Cờ là chỗ cần người đọc, không phải lỗi chắc chắn.
    cho_trong: chỗ trống chưa điền ([Họ và tên], …). chua_xong: không có phần cuối (Nơi nhận). khong_co_trong_dau_vao (chỉ bản máy soạn):
    ngày tháng hoặc số liệu không có trong đầu vào, không đứng cạnh một số ký hiệu văn bản (ngày của căn cứ thì bỏ qua)."""
    co = []
    ct = [m.group(0) for m in RE_CHO_TRONG.finditer(bai)]
    if ct: co.append({'nhom': 'cho_trong', 'ma': 'cho_trong', 'doi_tuong': ', '.join(dict.fromkeys(ct))[:80], 'giai_thich': f'bản còn {len(ct)} chỗ trống chưa điền hoặc dấu chấm thừa'})
    if not re.search(r'^\s*N[ơo]i\s+nh[ậa]n\s*:', bai, re.M):
        co.append({'nhom': 'chua_xong', 'ma': 'chua_xong', 'doi_tuong': '', 'giai_thich': 'bản không có phần cuối (nơi nhận, người ký): có thể bị cắt giữa chừng, đọc kỹ đoạn cuối'})
    if soan:
        dv = re.sub(r'\s+', ' ', dau_vao); dv_ngay = {_iso_ngay(m) for m in RE_NGAY_ND.finditer(dv)} | {ngay}
        than = bai[len((tach_phan_dau(bai) or {}).get('dau_tho', '')):]
        la = []
        for m in RE_NGAY_ND.finditer(than):
            iso = _iso_ngay(m); truoc = than[max(0, m.start() - 70):m.start()]
            if iso and iso not in dv_ngay and not KT.RE_KH.search(truoc) and m.group(0) not in la: la.append(m.group(0))
        so = [m.group(0) for m in RE_SO_LIEU.finditer(than) if m.group(1) not in dv]
        for x in (la[:2] + list(dict.fromkeys(so))[:2]):
            co.append({'nhom': 'khong_co_trong_dau_vao', 'ma': 'khong_co_trong_dau_vao', 'doi_tuong': x, 'giai_thich': 'máy tự đưa vào, đầu vào không có: kiểm với hồ sơ trước khi giữ'})
    return co

# ---------- bộ máy sau sắp xếp 2025 và luật đã có luật mới cùng tên (QĐ-28, vai N4 của K3 mô phỏng). Nhóm cờ riêng, không thuộc bộ kiểm trung thực.
_SO25 = None; _LUAT = None
def _so25():
    global _SO25
    if _SO25 is None: _SO25 = json.load(open(os.path.join(GOC, 'sot', 'so_tinh_2025.json'), encoding='utf-8'))
    return _SO25
def kiem_bo_may_2025(bai, ngay):
    if not ngay: return []
    S = _so25(); co = []; dm = lambda x: '/'.join(x.split('-')[::-1])
    for r in S['ban_ghi']:
        if ngay <= r['den']: continue
        for ten in r['ten']:
            m = re.search(r'(?<!\w)' + re.escape(ten) + r'(?!\w)', bai)
            if m and not re.match(r'\s*\((?:nay|trước đây)', bai[m.end():m.end() + 14]) and not re.search(r'(trước đây|cũ)\s*$', bai[max(0, m.start() - 12):m.start()]):
                co.append({'nhom': 'bo_may', 'ma': 'so_cu', 'doi_tuong': m.group(0), 'giai_thich': f'tên này không còn từ {dm((datetime.date.fromisoformat(r["den"]) + datetime.timedelta(days=1)).isoformat())} (theo {r["can_cu"]}); thường là {r["thuong_la"]}, tra quyết định của tỉnh'}); break
    if ngay >= '2025-07-01':
        tw = '|'.join(map(re.escape, S['thanh_pho_truc_thuoc_tw']))
        m = re.search(r'(?<!\w)(?:huyện|quận|thị xã|thị trấn|[Tt]hành phố(?!\s+(?:' + tw + r')(?!\w)))\s+[A-ZĐÀ-Ỹ][\wÀ-ỹ]*(?:\s+[A-ZĐÀ-Ỹ][\wÀ-ỹ]*){0,2}', bai)
        if m and not re.search(r'(trước đây|cũ|nay là)', bai[max(0, m.start() - 15):m.end() + 15]):
            co.append({'nhom': 'bo_may', 'ma': 'dia_gioi_cu', 'doi_tuong': m.group(0), 'giai_thich': 'cấp huyện (huyện, quận, thị xã, thành phố thuộc tỉnh) không còn từ 01/07/2025: kiểm lại tên xã, phường mới'})
    return co
def _ten_luat(x): return re.sub(r'\s+', ' ', re.sub(r'^\s*(Luật|Bộ luật)\s+', '', x or '', flags=re.I)).strip().lower()
def kiem_luat_moi(bai, ngay):
    """'Luật X ngày ...' mà chỉ mục mở rộng (vbpl.vn) có một luật X khác, ban hành sau ngày đó và không sau ngày văn bản: căn cứ có thể đã bị thay."""
    global _LUAT
    if not ngay: return []
    if _LUAT is None:
        try: M = tra_cuu.nap_mo_rong()
        except Exception: M = {}
        _LUAT = collections.defaultdict(list)
        for kh, v in M.items():
            if v[3] in ('Luật', 'Bộ luật') and v[0] and not re.match(r'\s*(Luật\s+)?sửa đổi', v[1] or '', re.I): _LUAT[_ten_luat(v[1])].append((v[0], kh))
    co, da = [], set(); dm = lambda x: '/'.join(x.split('-')[::-1])
    for m in re.finditer(r'(?<!\w)(Bộ luật|Luật)\s+((?:[^\s,;.()]+\s+){0,12}?)ngày\s*(\d{1,2})\s*(?:tháng\s*|/)(\d{1,2})\s*(?:năm\s*|/)(\d{4})', bai):
        ten = _ten_luat(m.group(2)); ten = re.sub(r'\s+(số\s+\S+|năm\s+\d{4})$', '', ten).strip()
        if not ten or ten.startswith('sửa đổi') or ten in da: continue
        try: d = datetime.date(int(m.group(5)), int(m.group(4)), int(m.group(3))).isoformat()
        except ValueError: continue
        moi = sorted(x for x in _LUAT.get(ten, []) if d < x[0] <= ngay)
        if moi:
            da.add(ten); n, kh = moi[-1]
            co.append({'nhom': 'het_hieu_luc', 'ma': 'co_luat_moi', 'doi_tuong': m.group(0)[:60], 'giai_thich': f'đã có Luật {m.group(2).strip()} mới hơn ({kh}, ban hành {dm(n)}): kiểm luật nào có hiệu lực tại ngày văn bản'})
    return co

# ---------- ý chỉ đạo, ghi chép cuộc họp (QĐ-28, thử nghiệm). v6 KHÔNG học dạng lời yêu cầu có khối này: chưa qua cổng đo trên Mac (scripts/m13_y_chi_dao.py)
# thì giao diện ghi "thử nghiệm". Để trống thì lời yêu cầu trùng từng ký tự bản cũ (K1).
Y_CHI_DAO_TOI_DA = 3000
Y_CHI_DAO_CANH_BAO = 'Ô ý chỉ đạo đang thử nghiệm: mô hình chưa được dạy dạng đầu vào này; đọc kỹ xem máy đã đưa đủ và đúng ý chỉ đạo chưa.'
def chuan_y_chi_dao(x):
    x = re.sub(r'[ \t]+', ' ', (x or '').replace('\r\n', '\n')).strip()
    if len(x) > Y_CHI_DAO_TOI_DA: raise TuChoi(f'Ý chỉ đạo dài quá {Y_CHI_DAO_TOI_DA} ký tự; rút gọn, giữ số liệu, ngày tháng, cơ quan và việc giao.')
    return x
def them_y_chi_dao(u, ycd):
    khoi = ('\n\nÝ chỉ đạo và thông tin người soạn đang có (nội dung văn bản phải thể hiện đủ các ý này; số liệu, ngày tháng, cơ quan chỉ lấy từ đây hoặc từ tư liệu tra cứu, '
            'không có thì để "…"):\n' + ycd)
    return u.replace('\nViết đủ các thành phần', khoi + '\nViết đủ các thành phần', 1) if '\nViết đủ các thành phần' in u else u + khoi
RE_CQ_YCD = re.compile(r'(?<!\w)((?:Bộ|Sở|Ủy ban nhân dân|UBND|Ban|Tổng cục|Cục|Tập đoàn|Tổng công ty|Ngân hàng)\s+(?:[A-ZĐÀ-Ỹ][\wÀ-ỹ&]*[ \t]*){1,5})')
def kiem_bo_sot(bai, ycd):
    """Số liệu, ngày tháng, cơ quan có trong ý chỉ đạo mà bản nháp không có. Cờ là chỗ cần đọc lại: có thể máy bỏ sót ý, có thể ý đó không cần đưa vào văn bản."""
    if not ycd: return []
    b = re.sub(r'\s+', ' ', bai); sot = []; ngay_b = {_iso_ngay(m) for m in RE_NGAY_ND.finditer(b)}
    for m in list(RE_SO_LIEU.finditer(ycd)) + list(RE_NGAY_ND.finditer(ycd)) + list(RE_CQ_YCD.finditer(ycd)):
        x = re.sub(r'\s+', ' ', m.group(0)).strip()
        if m.re is RE_NGAY_ND and _iso_ngay(m) in ngay_b: continue   # cùng ngày, khác cách viết (20/9/2024 và ngày 20 tháng 9 năm 2024)
        if x and x not in b and x not in sot: sot.append(x)
    return [{'nhom': 'bo_sot', 'ma': 'bo_sot', 'doi_tuong': ', '.join(sot[:4]) + (f' (và {len(sot) - 4} chỗ khác)' if len(sot) > 4 else ''),
             'giai_thich': f'{len(sot)} số liệu, ngày tháng hoặc cơ quan trong ý chỉ đạo không có trong bản nháp: xem máy có bỏ sót ý không'}] if sot else []

# ---------- M14 (QĐ-30): văn bản mẫu trong lời yêu cầu và chấm ứng viên tất định. Không học thêm, chỉ đổi cách hỏi và cách chọn.
def them_vi_du(u, vd):
    khoi = ('\n\nVăn bản mẫu cùng loại, cùng cơ quan (chỉ để học cách trình bày và giọng văn; KHÔNG chép số liệu, ngày tháng, tên người, nội dung việc của văn bản mẫu):\n'
            + vd + '\n(Hết văn bản mẫu.)')
    return u.replace('\nViết đủ các thành phần', khoi + '\nViết đủ các thành phần', 1) if '\nViết đủ các thành phần' in u else u + khoi
TRONG_SO = {'chua_xong': 3, 'lap': 3, 'khong_co_trong_dau_vao': 1, 'vien_dan': 1, 'vai': 1, 'thoi_diem': 1, 'bo_may': 1, 'het_hieu_luc': 0.5, 'cho_trong': 0.2}
def diem_ung_vien(kq):
    """Điểm phạt của một bản nháp (thấp là tốt), chỉ từ cờ tất định của chính bàn soạn thảo. Bỏ sót ý tính theo số chỗ."""
    p = sum(TRONG_SO.get(c['nhom'], 0) for c in kq['co']) + 0.5 * len(kq['the_thuc']['loi'])
    for c in kq['co']:
        if c['nhom'] == 'bo_sot': p += int(re.match(r'\d+', c['giai_thich']).group(0))
    return round(p, 2)

# ---------- viết tiếp sau khi cắt lặp (S1b)
MAX_TOKEN_VIET_TIEP = 600
_RE_NOI_NHAN = re.compile(r'^\s*N[ơo]i\s+nh[ậa]n\s*:', re.M)
_RE_LUU_VT = re.compile(r'L[ưu]u\s*:\s*VT')
_RE_DIEU = re.compile(r'^\s*Điều\s+(\d+)\.', re.M)
_RE_RAO_TIEP = re.compile(r'^\s*---\s*(?:ĐOẠN ĐÃ CÓ|HẾT ĐOẠN ĐÃ CÓ)\s*---\s*$', re.M)


def _co_noi_nhan(van_ban):
    return bool(_RE_NOI_NHAN.search(van_ban or ''))


def _thieu_phan_cuoi(van_ban, kiem_luu=False):
    if not _co_noi_nhan(van_ban):
        return True
    return kiem_luu and not _RE_LUU_VT.search(van_ban or '')


def de_viet_tiep(cb, da_co, bi_cat_lap=True):
    """Dựng lời nhắc viết tiếp phần đuôi còn thiếu sau khi bị cắt lặp hoặc chạm giới hạn token."""
    loai, co_quan, so_ky_hieu, ngay, trich_yeu = cb['truong']
    y, m, d = ngay.split('-')
    can_viet = []
    if not _co_noi_nhan(da_co):
        if loai == 'Quyết định (cá biệt)':
            dieu = [int(x.group(1)) for x in _RE_DIEU.finditer(da_co)]
            if not dieu or 'QUYẾT ĐỊNH:' not in da_co:
                can_viet.append('phần "QUYẾT ĐỊNH:" cùng các Điều còn thiếu (nội dung quyết định, hiệu lực thi hành, trách nhiệm thi hành)')
            else:
                can_viet.append(f'các Điều còn thiếu từ Điều {max(dieu) + 1}. trở đi (như hiệu lực thi hành, trách nhiệm thi hành) nếu chưa đủ')
        else:
            can_viet.append('phần nội dung còn thiếu nối ngay sau chỗ dừng (hoàn thiện nốt câu nếu đang dở)')
        if not re.search(r'\.\s*/\s*\.', da_co):
            can_viet.append('dấu kết thúc "./." ở cuối phần nội dung')
        can_viet.append(f'mục "Nơi nhận:" (có "- Lưu: VT.") và khối chức danh, chữ ký người có thẩm quyền của {co_quan}')
    else:
        can_viet.append(f'phần còn lại của mục "Nơi nhận:" (có "- Lưu: VT.") và khối chức danh, chữ ký người có thẩm quyền của {co_quan}')
    ly_do = 'phải dừng vì xuất hiện khối lặp' if bi_cat_lap else 'bị dừng giữa chừng (chưa hoàn thành phần cuối)'
    u = (
        f'Văn bản loại "{loai}" (Cơ quan ban hành: {co_quan}; Số, ký hiệu: {so_ky_hieu}; '
        f'Ngày ban hành: ngày {d} tháng {m if int(m) < 3 else int(m)} năm {y}; '
        f'Trích yếu: {trich_yeu}) đã soạn được đoạn dưới đây nhưng {ly_do}:\n\n'
        f'--- ĐOẠN ĐÃ CÓ ---\n{da_co.rstrip()}\n--- HẾT ĐOẠN ĐÃ CÓ ---\n\n'
    )
    if cb.get('y_chi_dao'):
        u += f'Ý chỉ đạo cần bảo đảm đủ:\n{cb["y_chi_dao"]}\n\n'
    u += (
        f'Hãy CHỈ viết tiếp phần còn thiếu nối ngay sau đoạn đã có, gồm: {"; ".join(can_viet)}.\n'
        f'KHÔNG viết lại Quốc hiệu, phần đầu văn bản hay lặp lại bất kỳ câu, căn cứ, điều khoản nào đã có ở trên. Chỉ trả về phần viết tiếp.'
    )
    return u


def _bo_trung_dau(da_co, phan_tiep):
    """Bỏ rào phân cách hoặc các dòng đầu của phần viết tiếp lặp lại nguyên vẹn dòng cuối của đoạn đã có."""
    s = (phan_tiep or '').strip('\r\n')
    if '--- HẾT ĐOẠN ĐÃ CÓ ---' in s:
        s = s.split('--- HẾT ĐOẠN ĐÃ CÓ ---', 1)[1].lstrip('\r\n')
    s = _RE_RAO_TIEP.sub('', s).lstrip('\r\n')
    if not s.strip():
        return ''
    cuoi = [chan_lap._chuan_dong(ln) for ln in da_co.splitlines() if chan_lap._chuan_dong(ln)][-6:]
    dong_tiep = s.splitlines(keepends=True)
    co_chu = [(i, chan_lap._chuan_dong(ln)) for i, ln in enumerate(dong_tiep) if chan_lap._chuan_dong(ln)]
    toi_da = min(len(cuoi), len(co_chu))
    for k in range(toi_da, 0, -1):
        if cuoi[-k:] == [x[1] for x in co_chu[:k]]:
            cat_den = co_chu[k - 1][0] + 1
            return ''.join(dong_tiep[cat_den:]).lstrip('\r\n')
    return s


def _ghep_tiep(da_co, phan_tiep):
    goc = da_co.rstrip()
    them = phan_tiep.strip()
    if not them:
        return goc
    if not goc:
        return them
    if re.match(r'^(?:N[ơo]i\s+nh[ậa]n\s*:|QUYẾT\s+ĐỊNH\s*:)', them):
        return goc + '\n\n' + them
    if goc[-1] not in '.;:!?' and (them[0].islower() or them[0] in ',;.:'):
        return goc + ('' if them[0] in ',;.:' else ' ') + them
    return goc + '\n' + them


class Loi:
    def __init__(self):
        tra_cuu.SOT_BAN = SOT_BAN
        self.TC = tra_cuu.tao(dong_vien_dan=DVD); self.I = KT.nap_chi_muc()
    def _sinh(self, loi_yeu_cau, max_tokens, tien_do=None, tien_to='', nhiet_do=0.0, hat=0):
        raise NotImplementedError('Lớp Loi không có mô hình; lớp con phải cài đặt _sinh.')
    def _bi_cat_lap_sau_sinh(self, n_do_truoc):
        if getattr(self, '_cat_lap', False):
            return True
        do = getattr(self, 'do', None)
        if isinstance(do, list) and len(do) > n_do_truoc:
            return bool(do[-1].get('cat_lap'))
        return False
    def chuan_bi_soan(self, loai, co_quan, so_ky_hieu, ngay, trich_yeu, ngoai_pham_vi=False, y_chi_dao='', vi_du=''):
        truong, cb = kiem_dau_vao(loai, co_quan, so_ky_hieu, ngay, trich_yeu, ngoai_pham_vi)
        u = tra_cuu.lam_giau_de(de_soan(*truong), self.TC, 8); ds = list(getattr(tra_cuu.lam_giau_de, 'ds', []))
        ycd = chuan_y_chi_dao(y_chi_dao)
        if ycd: u = them_y_chi_dao(u, ycd); cb = cb + [Y_CHI_DAO_CANH_BAO]
        if (vi_du or '').strip(): u = them_vi_du(u, vi_du.strip())
        return {'truong': truong, 'loi_yeu_cau': u, 'can_cu_dua': ds, 'canh_bao': cb, 'y_chi_dao': ycd, 'vi_du': (vi_du or '').strip()}
    def _goi_y(self, c):
        """Thêm gợi ý sửa cho một cờ, lấy từ chính nguồn mà bộ kiểm dùng (chỉ mục văn bản, sổ bộ máy). Không đổi kết quả kiểm."""
        dm = lambda x: '/'.join(x.split('-')[::-1])
        if c['nhom'] == 'vien_dan' and c['ma'] in ('sai_ngay', 'sai_noi_dung', 'sau_ngay_van_ban'):
            U = sorted(set(self.I.get(KT.chuan(c['doi_tuong']), [])))
            if len(U) == 1: c['goi_y'] = f'Trong chỉ mục: ban hành ngày {dm(U[0][0])}, {U[0][1][0].lower() + U[0][1][1:]}'
            elif 1 < len(U) <= 4: c['goi_y'] = 'Trong chỉ mục có các ngày ban hành: ' + ', '.join(dm(x[0]) for x in U)
        elif c['ma'] in ('bo_cu', 'tinh_cu'):
            for r in sot_bo_may.so()['ban_ghi']:
                tien = 'Bộ ' if r['loai'] == 'bo' else ''
                if c['ma'] == 'bo_cu' and r['loai'] in ('bo', 'co_quan_ngang_bo') and r.get('den') and r.get('nay_la') and c['doi_tuong'] in [tien + x for x in [r['ten']] + r.get('bien_the', [])]:
                    tu = (datetime.date.fromisoformat(r['den']) + datetime.timedelta(days=1)).isoformat(); moi = tien + r['nay_la']
                    c['goi_y'] = f"Từ {dm(tu)} là {moi}" + (f" (theo {r['can_cu']})" if r.get('can_cu') else ''); c['thay'] = {'tu': c['doi_tuong'], 'bang': moi}; break
                if c['ma'] == 'tinh_cu' and r['loai'] == 'tinh_cu' and r['ten'] == c['doi_tuong'] and r.get('ghi_chu'):
                    c['goi_y'] = r['ghi_chu'][0].upper() + r['ghi_chu'][1:] + (f" (theo {r['can_cu']})" if r.get('can_cu') else ''); break
        return c
    def hau_xu_ly(self, tho, cb):
        loai, co_quan, so_ky_hieu, ngay, trich_yeu = cb['truong']
        bai = dien_can_cu.dien(tho, cb['can_cu_dua'])
        td = KT.kiem_trich_dan(bai, self.I, ngay, so_ky_hieu); vai, thoi = KT.kiem_khac(bai, so_ky_hieu.split('/')[-1], ngay); lap = KT.lap(bai)
        co = [{'nhom': 'vien_dan', 'ma': kq, 'doi_tuong': kh, 'giai_thich': GIAI_THICH[kq]} for kh, kq in td if kq not in ('dung', 'khong_kiem_duoc')]
        co += [{'nhom': 'vai', 'ma': x, 'doi_tuong': '', 'giai_thich': 'người ký hoặc chức danh không khớp cơ quan, nhiệm kỳ'} for x in vai]
        co += [{'nhom': 'thoi_diem', 'ma': x.split(':')[0], 'doi_tuong': x.split(':', 1)[-1] if ':' in x else '', 'giai_thich': 'tên cơ quan hoặc địa danh không còn đúng ở ngày ban hành'} for x in thoi]
        if lap: co.append({'nhom': 'lap', 'ma': 'lap', 'doi_tuong': '', 'giai_thich': 'bài có đoạn lặp lại'})
        ycd = cb.get('y_chi_dao', '')
        co += kiem_noi_dung(bai, trich_yeu + ' ' + co_quan + ' ' + ycd, ngay, soan=True) + kiem_bo_sot(bai, ycd) + kiem_bo_may_2025(bai, ngay) + kiem_luat_moi(bai, ngay)
        co = [self._goi_y(c) for c in co]
        return {'ban_nhap_tho': tho, 'ban_nhap': bai, 'da_dien_can_cu': bai != tho, 'co': co, 'sach': not [c for c in co if c['nhom'] in TRUNG_THUC], 'sach_ca_noi_dung': not co,
                'vien_dan_dung': [kh for kh, kq in td if kq == 'dung'], 'vien_dan_nguoi_soat': [kh for kh, kq in td if kq == 'khong_kiem_duoc'],
                'the_thuc': ra_the_thuc(bai, so_ky_hieu, loai), 'phan_dau': tach_phan_dau(bai), 'can_cu_dua': [{'ky_hieu': x[0], 'ngay': x[1], 'trich_yeu': x[2]} for x in cb['can_cu_dua']], 'canh_bao': cb['canh_bao']}
    def viet_tiep_sau_cat(self, cb, tho, max_tokens=MAX_TOKEN_VIET_TIEP, tien_do=None, bi_cat_lap=True):
        """Viết tiếp phần còn thiếu (các Điều/mục, ./., Nơi nhận, người ký) khi bị cắt lặp hoặc chạm giới hạn token.
        Đưa đoạn đã có vào lời nhắc mới để mô hình không quay lại trạng thái lặp; chạy lại khoi_lap trên cả toàn văn ghép."""
        da_co = (tho or '').rstrip()
        if not da_co or not _thieu_phan_cuoi(da_co, kiem_luu=True):
            return tho, False
        u_tiep = de_viet_tiep(cb, da_co, bi_cat_lap=bi_cat_lap)
        td = (lambda s: tien_do(da_co + '\n' + s)) if tien_do else None
        self._cat_lap = False
        phan_tiep = self._sinh(u_tiep, max_tokens, td, tien_to='')
        phan_tiep = _bo_trung_dau(da_co, phan_tiep)
        if not phan_tiep.strip():
            return da_co, False
        ket_hop = _ghep_tiep(da_co, phan_tiep)
        ket_hop, _ = chan_lap.cat_lap(ket_hop, bat_dau=len(da_co))
        ket_hop = ket_hop.rstrip()
        if len(ket_hop) <= len(da_co):
            return da_co, False
        return ket_hop, True
    def viet_tiep_cuoi(self, cb, tho, cham_het=False, tien_do=None):
        """Bản thô không có "Nơi nhận": cho mô hình viết tiếp từ "Nơi nhận:" (tối đa 260 token). Có rồi thì trả nguyên.
        cham_het (M14 đợt 2, QĐ-31): trước "Nơi nhận" đặt dấu kết thúc "./." của NĐ 30 nếu câu cuối đã trọn (kết bằng . ; ,)."""
        if _co_noi_nhan(tho): return tho, False
        than = tho.rstrip()
        if cham_het and not re.search(r'\.\s*/\s*\.$', than):
            if than.endswith('.'): than += '/.'
            elif than.endswith((';', ',')): than = than[:-1] + './.'
        tt = than + '\n\nNơi nhận:\n'
        phan_cuoi = self._sinh(cb['loi_yeu_cau'], 260, tien_do, tien_to=tt)
        ket, _ = chan_lap.cat_lap(tt + phan_cuoi, bat_dau=len(tt))
        return ket, True
    def soan_nhap(self, loai, co_quan, so_ky_hieu, ngay, trich_yeu, ngoai_pham_vi=False, tien_do=None, y_chi_dao='', vi_du='', so_ung_vien=1, ket_thuc=True):
        """tien_do(chuỗi đã sinh): gọi trong lúc sinh để trang hiện chữ dần. Không đổi đầu ra (chỉ đọc chuỗi, không can thiệp giải mã).
        Các lựa chọn M14 (mặc định tắt, tắt hết thì đầu ra trùng từng ký tự bản cũ):
          vi_du        thân một văn bản mẫu cùng loại, cùng cơ quan (scripts/vi_du.py) đưa vào lời yêu cầu
          so_ung_vien  >1: bản đầu giải mã tham lam như cũ, các bản sau lấy mẫu; chọn bản ít cờ nhất (diem_ung_vien), hoà thì giữ bản đầu
          ket_thuc     MẶC ĐỊNH BẬT từ QĐ-32 (cách kt2 qua cổng M14 trên tập chọn và tập kiểm): bản bị cắt lặp hoặc cụt do chạm giới hạn token
                       (thiếu phần cuối) được viết tiếp qua lời nhắc mới (S1b/S1c), nếu vẫn thiếu "Nơi nhận" thì đặt "./." và viết tiếp từ "Nơi nhận:"; bản đủ phần cuối giữ nguyên"""
        cb = self.chuan_bi_soan(loai, co_quan, so_ky_hieu, ngay, trich_yeu, ngoai_pham_vi, y_chi_dao, vi_du); t0 = time.time()
        mt = 1800 if not (cb.get('y_chi_dao') or cb.get('vi_du')) else 2200
        ung = []
        for i in range(max(1, so_ung_vien)):
            self._cat_lap = False
            n_do = len(getattr(self, 'do', ()))
            tl = self._sinh(cb['loi_yeu_cau'], mt, tien_do if i == 0 else None, nhiet_do=0.0 if i == 0 else 0.7, hat=i)
            tl, cat_them = chan_lap.cat_lap(tl)
            bi_cat_lap = cat_them or self._bi_cat_lap_sau_sinh(n_do)
            viet_tiep = False
            if ket_thuc and _thieu_phan_cuoi(tl, kiem_luu=True):
                tl, vt_cat = self.viet_tiep_sau_cat(cb, tl, tien_do=tien_do if i == 0 else None, bi_cat_lap=bi_cat_lap)
                viet_tiep = viet_tiep or vt_cat
            if ket_thuc and not _co_noi_nhan(tl):
                tl, vt_cuoi = self.viet_tiep_cuoi(cb, tl, cham_het=True, tien_do=tien_do if i == 0 else None)
                viet_tiep = viet_tiep or vt_cuoi
            kq = self.hau_xu_ly(tl, cb); kq['da_viet_tiep'] = viet_tiep
            if viet_tiep:
                giai_thich = (
                    'bản nháp bị dừng giữa chừng (máy chặn đoạn lặp); phần cuối do máy viết tiếp: kiểm phần nội dung bổ sung, nơi nhận, người ký và đoạn ngay trước "./."'
                    if bi_cat_lap else
                    'bản nháp bị dừng giữa chừng (chạm giới hạn độ dài); phần cuối do máy viết tiếp: kiểm phần nội dung bổ sung, nơi nhận, người ký và đoạn ngay trước "./."'
                )
                kq['co'].append({'nhom': 'chua_xong', 'ma': 'da_viet_tiep', 'doi_tuong': 'Nơi nhận', 'giai_thich': giai_thich})
            ung.append(kq)
        kq = min(ung, key=diem_ung_vien) if len(ung) > 1 else ung[0]
        kq['so_ung_vien'] = len(ung); kq['diem_ung_vien'] = [diem_ung_vien(x) for x in ung]; kq['giay'] = round(time.time() - t0, 1); return kq

# ---------- có mô hình (Mac)
def tim_adapter():
    """Bộ tinh chỉnh v6: lấy bản đi kèm kho (mo_hinh/vbhc_v1_8b), không có thì lấy chỗ cũ trong thư mục kết quả."""
    p = os.path.join(GOC, 'mo_hinh', 'vbhc_v1_8b'); return p if os.path.exists(os.path.join(p, 'adapters.safetensors')) else os.path.expanduser('~/Documents/vbhc-ketqua/m7b/tot_nhat_v6')
class May(Loi):
    def __init__(self, model='mlx-community/Qwen3-8B-4bit', adapter=None):
        super().__init__(); adapter = adapter or tim_adapter()
        from mlx_lm import load
        from mlx_lm.sample_utils import make_logits_processors
        self.model, self.tok = load(model, adapter_path=os.path.expanduser(adapter))
        self.phat = make_logits_processors(repetition_penalty=1.1, repetition_context_size=64)
    def _loi(self, de):
        m = [{'role': 'system', 'content': HE}, {'role': 'user', 'content': de}]
        return self.tok.apply_chat_template(m, add_generation_prompt=True, tokenize=False, enable_thinking=False)
    def _sinh(self, loi_yeu_cau, max_tokens, tien_do=None, tien_to='', nhiet_do=0.0, hat=0):
        """Sinh một bản, có chặn lặp khối. tien_to: chữ đã có của câu trả lời (viết tiếp). nhiet_do > 0: lấy mẫu (top-p 0,9, hạt giống cố định)."""
        from mlx_lm import stream_generate
        kw = {'logits_processors': self.phat}
        if nhiet_do > 0:
            import mlx.core as mx
            from mlx_lm.sample_utils import make_sampler
            mx.random.seed(hat); kw['sampler'] = make_sampler(temp=nhiet_do, top_p=0.9)
        self._cat_lap = False
        tl = ''; lan = 0
        for r in stream_generate(self.model, self.tok, self._loi(loi_yeu_cau) + tien_to, max_tokens=max_tokens, **kw):
            tl += r.text
            if tien_do and time.time() - lan > 0.3: tien_do(tien_to + tl); lan = time.time()
            if '\n' in r.text:
                c = chan_lap.khoi_lap(tien_to + tl)
                if c is not None:
                    self._cat_lap = True
                    tl = (tien_to + tl)[:max(len(tien_to), c)][len(tien_to):]
                    break
        return tl
    def trich_thong_tin(self, van_ban):
        from mlx_lm import generate
        if not (van_ban or '').strip(): raise TuChoi('Văn bản rỗng.')
        t0 = time.time(); tho = generate(self.model, self.tok, prompt=self._loi(de_trich(van_ban)), max_tokens=320, verbose=False)
        j = cham_diem.lay_json(tho); du = isinstance(j, dict) and all(k in j for k in ('so_ky_hieu', 'ngay_ban_hanh', 'loai_van_ban', 'trich_yeu'))
        return {'tho': tho, 'truong': {k: j[k] for k in ('so_ky_hieu', 'ngay_ban_hanh', 'loai_van_ban', 'trich_yeu')} if du else None, 'giay': round(time.time() - t0, 1)}
