"""Xuất bản nháp thành tệp Word (.docx) theo thể thức Nghị định 30/2020/NĐ-CP, Phụ lục I. Tất định, chỉ dùng thư viện chuẩn.
Khổ A4; lề trên 20 mm, dưới 20 mm, trái 30 mm, phải 15 mm; phông Times New Roman.
Phần đầu: bảng hai cột không viền (trái: tên cơ quan, số ký hiệu, trích yếu công văn; phải: quốc hiệu, tiêu ngữ, địa danh ngày tháng).
Tên loại và trích yếu căn giữa, in đậm, cỡ 14. Nội dung cỡ 14, căn đều hai lề, thụt đầu dòng 1 cm, cách đoạn 6 pt.
Phần cuối: bảng hai cột (trái: nơi nhận, cỡ 12 và 11; phải: quyền hạn, chức vụ, họ tên người ký, in đậm cỡ 14).
Chữ không đổi: tệp chỉ dàn trang lại chữ của bản nháp (nối các dòng bị ngắt cứng trong cùng một đoạn).
  tao(van_ban, phan_dau=None, loai='') → bytes"""
import io, re, zipfile
from xml.sax.saxutils import escape

TEN_LOAI = ('QUYẾT ĐỊNH', 'THÔNG BÁO', 'CÔNG ĐIỆN', 'CHỈ THỊ', 'KẾ HOẠCH', 'BÁO CÁO', 'TỜ TRÌNH', 'NGHỊ QUYẾT', 'QUY CHẾ', 'QUY ĐỊNH', 'HƯỚNG DẪN', 'CHƯƠNG TRÌNH', 'BIÊN BẢN', 'GIẤY MỜI')
CM = 567   # 1 cm tính bằng twip

_RE_XML_CAM = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')

def _sach_xml(chu):
    return _RE_XML_CAM.sub('', str(chu or ''))

def _r(chu, co=14, dam=False, nghieng=False, gach=False):
    p = f'<w:sz w:val="{co * 2}"/><w:szCs w:val="{co * 2}"/>' + ('<w:b/><w:bCs/>' if dam else '') + ('<w:i/><w:iCs/>' if nghieng else '') + ('<w:u w:val="single"/>' if gach else '')
    return f'<w:r><w:rPr>{p}</w:rPr><w:t xml:space="preserve">{escape(_sach_xml(chu))}</w:t></w:r>'

def _p(runs, can='both', thut=0, sau=6, truoc=0, dong=None):
    pp = f'<w:jc w:val="{can}"/>' + f'<w:spacing w:before="{truoc * 20}" w:after="{sau * 20}"' + (f' w:line="{dong}" w:lineRule="auto"' if dong else '') + '/>' + (f'<w:ind w:firstLine="{thut}"/>' if thut else '')
    return f'<w:p><w:pPr>{pp}</w:pPr>{"".join(runs)}</w:p>'

def _o(noi_dung, rong):
    return f'<w:tc><w:tcPr><w:tcW w:w="{rong}" w:type="dxa"/></w:tcPr>{noi_dung or _p([], sau=0)}</w:tc>'

def _bang(trai, phai, rong_trai, rong_phai):
    vien = ''.join(f'<w:{x} w:val="nil"/>' for x in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'))
    return (f'<w:tbl><w:tblPr><w:tblW w:w="{rong_trai + rong_phai}" w:type="dxa"/><w:tblBorders>{vien}</w:tblBorders><w:tblLayout w:type="fixed"/>'
            f'<w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tblCellMar></w:tblPr>'
            f'<w:tblGrid><w:gridCol w:w="{rong_trai}"/><w:gridCol w:w="{rong_phai}"/></w:tblGrid><w:tr>{_o(trai, rong_trai)}{_o(phai, rong_phai)}</w:tr></w:tbl>')

def _gon(s): return re.sub(r'\s+', ' ', s).strip()

def _doan(dong):
    """Gộp các dòng bị ngắt cứng thành đoạn. Đoạn mới khi gặp dòng trống, gạch đầu dòng, số thứ tự, Điều, Khoản, chữ in hoa toàn dòng."""
    out, cur = [], []
    for d in dong:
        g = _gon(d)
        moi = not g or re.match(r'^([-–+•]|\d+[.)]|[a-zđ][.)]|Điều \d|Chương [IVXLC\d]|Mục \d|Phần [IVXLC\d]|Căn cứ|Xét|Theo đề nghị|Kính gửi|[IVXLC]+\.)', g) or (g.isupper() and len(g) > 3)
        if moi and cur: out.append(' '.join(cur)); cur = []
        if g: cur.append(g)
        if g and g.isupper() and len(g) > 3: out.append(' '.join(cur)); cur = []   # dòng in hoa (tên loại, chủ thể ban hành) đứng riêng một đoạn
    if cur: out.append(' '.join(cur))
    return out

HOA = r"(?:KT\.|TM\.|TL\.|TUQ\.|Q\.|[A-ZĐÀ-Ỹ]{2,})(?:\s+(?:[A-ZĐÀ-Ỹ.]{2,}|[A-ZĐÀ-Ỹ]))*"
def _ben_phai(x):
    x = x.strip(); chu = re.sub(r'[^A-Za-zÀ-ỹĐđ]', '', x)
    return bool(chu) and (chu.isupper() or re.fullmatch(r'\[[^\]]+\]', x) is not None or (re.fullmatch(r'(?:[A-ZĐÀ-Ỹ][a-zà-ỹđ]+\s?){2,5}', x) is not None))
def _tach_cuoi(dong):
    """Tách khối cuối (từ dòng 'Nơi nhận') thành cột nơi nhận và cột người ký."""
    trai, phai = [], []
    for d in dong:
        if not d.strip(): continue
        phan = [x for x in re.split(r'\s{3,}|\t+', d.strip()) if x.strip()]
        dau = phan[0]
        m = re.match(r'^(N[ơo]i\s+nh[ậa]n\s*:)\s*(.*)$', dau)
        if m:
            trai.append(m.group(1))
            if m.group(2): (phai if re.match(HOA, m.group(2)) else trai).append(m.group(2))
        elif dau.startswith(('-', '–', '+')):
            k = re.match(r'^(.*?[;,.)])\s+(' + HOA + r')$', dau)   # "- Như trên; PHÓ THỦ TƯỚNG": chức danh người ký dính cuối dòng nơi nhận
            if k: trai.append(k.group(1)); phai.append(k.group(2))
            else: trai.append(dau)
        elif _ben_phai(dau): phai.append(dau)
        else: trai.append(dau)
        phai += phan[1:]
    return trai, phai

def tao(van_ban, phan_dau=None, loai=''):
    if phan_dau and van_ban.startswith(phan_dau['dau_tho'] + phan_dau['noi']): than = van_ban[len(phan_dau['dau_tho']) + len(phan_dau['noi']):]
    else: phan_dau, than = None, van_ban
    D = than.split('\n'); i_cuoi = next((i for i, d in enumerate(D) if re.match(r'^\s*N[ơo]i\s+nh[ậa]n\s*:', d)), len(D))
    giua, cuoi = D[:i_cuoi], D[i_cuoi:]
    k_pl = next((i for i, d in enumerate(cuoi) if re.match(r'^\s*PH[ỤU]\s+L[ỤU]C\b', d)), len(cuoi))
    cuoi, phu_luc = cuoi[:k_pl], cuoi[k_pl:]   # phụ lục sau khối ký: in thành trang riêng, không dồn vào cột người ký
    W = 11906 - 1701 - 851; L = int(W * 0.42); R = W - L; X = []
    # phần đầu
    vv = []
    if loai == 'Công văn' or (giua and re.match(r'^\s*V/v\b', next((d for d in giua if d.strip()), ''))):
        k = next((i for i, d in enumerate(giua) if d.strip()), None)
        if k is not None and re.match(r'^\s*V/v\b', giua[k]):
            j = k
            while j < len(giua) and giua[j].strip() and not re.match(r'^\s*Kính\s+gửi', giua[j]): j += 1
            vv = [_gon(' '.join(giua[k:j]))]; giua = giua[:k] + giua[j:]
    if phan_dau:
        cq = phan_dau['co_quan']
        trai = ''.join(_p([_r(x, 13, dam=(i == len(cq) - 1))], 'center', sau=0) for i, x in enumerate(cq)) + _p([_r('―――――', 9)], 'center', sau=0)
        trai += _p([_r(phan_dau['so'], 13)], 'center', sau=0, truoc=4) + ''.join(_p([_r(x, 12)], 'center', sau=0, truoc=4) for x in vv)
        phai = _p([_r(phan_dau['quoc_hieu'].upper(), 12, dam=True)], 'center', sau=0) + _p([_r(phan_dau['tieu_ngu'], 13, dam=True)], 'center', sau=0) + _p([_r('―――――――――――', 9)], 'center', sau=0)
        phai += _p([_r(phan_dau['dia_danh_ngay'], 14, nghieng=True)], 'center', sau=0, truoc=4)
        X.append(_bang(trai, phai, L, R)); X.append(_p([], sau=6))
    elif vv: X.append(_p([_r(vv[0], 12)], 'left', sau=6))
    # thân
    tieu_de = 0; so_ty = 0
    for d in _doan(giua):
        if any(d == t or d == t + ':' for t in TEN_LOAI) and tieu_de == 0: X.append(_p([_r(d, 14, dam=True)], 'center', sau=0, truoc=6)); tieu_de = 1; continue
        if tieu_de == 1:   # trích yếu ngay sau tên loại: tối đa 2 đoạn ngắn; đoạn thân bài (dài, kết bằng dấu chấm/hai chấm) chấm dứt trích yếu
            la_ty = (not re.match(r'^(Căn cứ|Kính gửi|Xét|Theo|Thực hiện|Ngày\s+\d)', d) and not (d.isupper() and len(d) > 25)
                     and not d.rstrip().endswith((':', '.')) and len(d) <= 160 and (so_ty == 0 or (so_ty == 1 and len(d) <= 100)))
            if la_ty: X.append(_p([_r(d, 14, dam=True)], 'center', sau=0)); so_ty += 1; continue
            tieu_de = 2; X.append(_p([_r('―――――', 9)], 'center', sau=6))
        if re.match(r'^[A-ZĐÀ-Ỹ][A-ZĐÀ-Ỹ ]{3,}\s+điện\s*:$', d): X.append(_p([_r(d, 14, dam=True)], 'center', sau=6, truoc=6)); continue   # "THỦ TƯỚNG CHÍNH PHỦ điện:"
        if re.match(r'^Kính\s+gửi', d) and len(d) < 120: X.append(_p([_r(d, 14)], 'center', sau=6, truoc=6)); continue
        if d.isupper() and len(d) > 3: X.append(_p([_r(d, 14, dam=True)], 'center', sau=6, truoc=6)); continue
        m = re.match(r'^(Điều \d+\.)(.*)$', d)
        if m: X.append(_p([_r(m.group(1), 14, dam=True), _r(m.group(2), 14)], 'both', thut=CM, sau=6)); continue
        X.append(_p([_r(d, 14)], 'both', thut=CM, sau=6))
    # phần cuối
    if cuoi:
        ntr, nph = _tach_cuoi(cuoi)
        trai = ''.join(_p([_r(x, 12, dam=True, nghieng=True)] if i == 0 and re.match(r'^N[ơo]i', x) else [_r(x, 11)], 'left', sau=0) for i, x in enumerate(ntr))
        phai = ''.join(_p([_r(x, 14, dam=True)], 'center', sau=0, truoc=(48 if (i == len(nph) - 1 and len(nph) > 1 and not re.sub(r'[^A-Za-zÀ-ỹĐđ]', '', x).isupper()) else 0)) for i, x in enumerate(nph))
        X.append(_p([], sau=6)); X.append(_bang(trai, phai, int(W * 0.5), W - int(W * 0.5)))
    if phu_luc:
        X.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        for d in _doan(phu_luc):
            if d.isupper() and len(d) > 3: X.append(_p([_r(d, 14, dam=True)], 'center', sau=0))
            else: X.append(_p([_r(d, 13)], 'left', sau=4))
    sect = '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="851" w:bottom="1134" w:left="1701" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr>'
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
           + ''.join(X) + sect + '</w:body></w:document>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr>'
              '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="28"/><w:szCs w:val="28"/><w:lang w:val="vi-VN"/></w:rPr></w:rPrDefault>'
              '<w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>')
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
        for ten, nd in (('[Content_Types].xml', ct), ('_rels/.rels', rels), ('word/document.xml', doc), ('word/styles.xml', styles), ('word/_rels/document.xml.rels', drels)):
            zi = zipfile.ZipInfo(ten, (2026, 1, 1, 0, 0, 0)); zi.compress_type = zipfile.ZIP_DEFLATED; z.writestr(zi, nd)   # ngày cố định: cùng bản nháp ra cùng tệp
    return b.getvalue()

def chu_trong_docx(b):
    """Đọc lại chữ trong tệp (để kiểm không mất chữ)."""
    x = zipfile.ZipFile(io.BytesIO(b)).read('word/document.xml').decode('utf-8')
    return re.sub(r'&lt;', '<', re.sub(r'&gt;', '>', re.sub(r'&amp;', '&', ' '.join(re.findall(r'<w:t[^>]*>([^<]*)</w:t>', x)))))

# ======================================================================================================================
# Bản 2 (10/12/2026): dựng .docx từ CÂY KHỐI do trang dựng (ban_soan_thao/vb.js), để màn hình, bản in và tệp Word dùng chung một bộ luật nhận diện.
# Sửa các chênh lệch với Phụ lục I NĐ 30 mà hội đồng A3 đã liệt kê: số trang (từ trang 2), đậm cả hai dòng "ỦY BAN NHÂN DÂN / TỈNH …", đường kẻ theo bề
# rộng chữ (tiêu ngữ: gạch dưới đúng bằng dòng chữ; tên cơ quan, trích yếu: 40% dòng chữ dài nhất), bộ cỡ 12/13 thống nhất cho phần đầu, bảng hai hàng
# 38/62 để "Số" và địa danh cùng một dòng, V/v cách số 6 pt, căn cứ nghiêng, Kính gửi nhiều nơi có gạch đầu dòng thẳng dưới dấu hai chấm, nơi nhận
# thụt treo, khối ký không tách trang. Chữ không đổi: chỉ dàn trang các khối người dùng đã thấy trên màn hình.
#   tao_khoi(khoi, loai='') → bytes
_W_CHU = {**{c: .68 for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZĐ'}, **{c: .42 for c in 'abcdefghijklmnopqrstuvwxyzđ'}, ' ': .25, **{c: .5 for c in '0123456789'}, 'M': .89, 'W': .94, 'I': .33, 'i': .28, 'l': .28, 'm': .78, 'w': .72}
def _rong(chu, co, dam=False):
    """Ước bề rộng chữ (twip) trong Times New Roman: đủ để đặt đường kẻ 1/3–1/2 dòng chữ."""
    import unicodedata
    w = 0
    for c in chu:
        b = unicodedata.normalize('NFD', c)[0]
        w += _W_CHU.get(b, .72 if b.isupper() else .5)
    return int(w * co * 20 * (1.04 if dam else 1))
def _ke(rong_o, rong_chu, ty=0.4, sau=0):
    """Đoạn rỗng có viền dưới, canh giữa trong ô rộng `rong_o`, dài ty × bề rộng chữ."""
    l = max(int(rong_chu * ty), 400); le = max((rong_o - l) // 2, 0)
    return (f'<w:p><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="0" w:color="000000"/></w:pBdr><w:spacing w:before="0" w:after="{max(sau * 20, 60)}" w:line="60" w:lineRule="exact"/>'
            f'<w:ind w:left="{le}" w:right="{le}"/><w:rPr><w:sz w:val="4"/></w:rPr></w:pPr></w:p>')
def _p2(runs, can='both', thut=0, sau=6, truoc=0, trai=0, treo=0, giu=False, dong=264):
    ind = ''.join(x for x in ((f' w:left="{trai}"' if trai else ''), (f' w:firstLine="{thut}"' if thut else ''), (f' w:hanging="{treo}"' if treo else '')))
    pp = '<w:keepNext/>' if giu else ''
    pp += f'<w:jc w:val="{can}"/><w:spacing w:before="{truoc * 20}" w:after="{sau * 20}" w:line="{dong}" w:lineRule="auto"/>' + (f'<w:ind{ind}/>' if ind else '')
    return f'<w:p><w:pPr>{pp}</w:pPr>{"".join(runs)}</w:p>'
def _bang2(hang, rong, can_split=True):
    vien = ''.join(f'<w:{x} w:val="nil"/>' for x in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'))
    tr = ''.join('<w:tr>' + ('<w:trPr><w:cantSplit/></w:trPr>' if not can_split else '') + ''.join(_o(o, w) for o, w in zip(h, rong)) + '</w:tr>' for h in hang)
    return (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(rong)}" w:type="dxa"/><w:tblBorders>{vien}</w:tblBorders><w:tblLayout w:type="fixed"/>'
            f'<w:tblCellMar><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/></w:tblCellMar></w:tblPr>'
            f'<w:tblGrid>{"".join(f"<w:gridCol w:w={chr(34)}{w}{chr(34)}/>" for w in rong)}</w:tblGrid>{tr}</w:tbl>')

def tao_khoi(khoi, loai=''):
    W = 11906 - 1701 - 851; L = int(W * 0.40); R = W - L; X = []; S = lambda x: str(x or '')
    def ds_dong(nhan, muc, co=14):
        """Khối 'Kính gửi:' (hoặc '… điện:') nhiều nơi: gạch đầu dòng thẳng hàng dưới dấu hai chấm, cả khối canh giữa trang."""
        wn = _rong(nhan + ' ', co); wm = max([_rong(m, co) for m in muc] + [0]); khoi_w = min(wn + wm, W - 567); le = max((W - khoi_w) // 2, 567)   # cả khối canh giữa, cách lề trái ít nhất 1 cm
        out = [_p2([_r(nhan, co)], 'left', sau=0, truoc=6, trai=le)]   # NĐ 30 PL I.II.9.d: nhãn một dòng; gạch đầu dòng thẳng hàng ngay sau dấu hai chấm; dòng tràn thẳng với gạch
        out += [_p2([_r(m, co)], 'left', sau=0 if i < len(muc) - 1 else 6, trai=le + wn) for i, m in enumerate(muc)]
        return out
    ty_dong = []   # các dòng trích yếu (để vẽ đường kẻ sau khối)
    def dong_ty():
        if ty_dong: X.append(_ke(W, min(max(_rong(t, 14, True) for t in ty_dong), W), sau=6)); ty_dong.clear()   # trích yếu dài tự xuống dòng: kẻ theo bề rộng một dòng
    for b in khoi:
        v = b.get('vai')
        if v != 'trich_yeu': dong_ty()
        if v == 'dau':
            cq = b.get('cq') or []
            trai = ''.join(_p2([_r(S(x.get('chu')), 12, dam=bool(x.get('dam')))], 'center', sau=0, dong=240) for x in cq)
            trai += _ke(L, max([_rong(S(x.get('chu')), 12, True) for x in cq if x.get('dam')] or [_rong(S(x.get('chu')), 12) for x in cq] or [0]))   # theo dòng tên cơ quan ban hành
            phai = _p2([_r(S(b.get('qh')), 12, dam=True)], 'center', sau=0, dong=240) + _p2([_r(S(b.get('tn')), 13, dam=True)], 'center', sau=0, dong=240) + _ke(R, _rong(S(b.get('tn')), 13, True), ty=1.0)
            trai2 = _p2([_r(S(b.get('so')), 13)], 'center', sau=0, truoc=6, dong=240)
            if b.get('vv'): trai2 += _p2([_r(S(b.get('vv')), 12)], 'center', sau=0, truoc=6, dong=240)
            if b.get('khan'): trai2 += ('<w:p><w:pPr><w:pBdr>' + ''.join(f'<w:{k} w:val="single" w:sz="6" w:space="1" w:color="000000"/>' for k in ('top', 'left', 'bottom', 'right'))
                                        + f'</w:pBdr><w:jc w:val="center"/><w:spacing w:before="120" w:after="0" w:line="454" w:lineRule="exact"/><w:ind w:left="{max((L - _rong(S(b.get("khan")), 13, True) - 360) // 2, 0)}" w:right="{max((L - _rong(S(b.get("khan")), 13, True) - 360) // 2, 0)}"/></w:pPr>{_r(S(b.get("khan")), 13, dam=True)}</w:p>')   # ô độ khẩn ôm chữ
            phai2 = _p2([_r(S(b.get('dd')), 13, nghieng=True)], 'center', sau=0, truoc=6, dong=240)
            X.append(_bang2([[trai, phai], [trai2, phai2]], [L, R])); X.append(_p2([], sau=0))
        elif v == 'doan_trai': X.append(_p2([_r(S(b.get('chu')), 12)], 'left', sau=6))
        elif v == 'ten_loai': X.append(_p2([_r(S(b.get('chu')), 14, dam=True)], 'center', sau=0, truoc=12))
        elif v == 'trich_yeu': X.append(_p2([_r(S(b.get('chu')), 14, dam=True)], 'center', sau=0)); ty_dong.append(S(b.get('chu')))
        elif v == 'muc_la_ma': X.append(_p2([_r(S(b.get('chu')), 14, dam=True)], 'both', thut=CM, sau=6))
        elif v in ('chu_the', 'menh_lenh', 'muc', 'pl_tieu'): X.append(_p2([_r(S(b.get('chu')), 14, dam=True)], 'center', sau=6, truoc=6))
        elif v == 'can_cu': X.append(_p2([_r(S(b.get('chu')), 14, nghieng=True)], 'both', thut=CM, sau=6))
        elif v == 'dieu':
            c, n = S(b.get('chu')), S(b.get('nhan')); k = c.find(n)
            X.append(_p2([_r(c[:k + len(n)], 14, dam=True), _r(c[k + len(n):], 14)] if k >= 0 else [_r(c, 14)], 'both', thut=CM, sau=6))
        elif v == 'kinh_gui':
            muc = [S(m) for m in b.get('muc') or []]
            if muc and not b.get('mot'): X += ds_dong('Kính gửi:', muc)
            else: X.append(_p2([_r(S(b.get('chu')), 14)], 'center', sau=6, truoc=6))
        elif v == 'dien':
            muc = [S(m) for m in b.get('muc') or []]
            X.append(_p2([_r(S(b.get('chu')), 14)], 'center', sau=0 if muc else 6, truoc=6))
            if muc:
                wm = max(_rong(m, 14) for m in muc); le = max((W - wm) // 2, 0)
                X += [_p2([_r(m, 14)], 'left', sau=0 if i < len(muc) - 1 else 6, trai=le, treo=_rong('- ', 14)) for i, m in enumerate(muc)]
        elif v == 'cuoi':
            nn = b.get('nn') or []; ky = [S(x) for x in b.get('ky') or []]; ten = S(b.get('ho_ten')).strip()
            trai = ''.join(_p2([_r(S(x.get('chu')), 12, dam=True, nghieng=True)], 'left', sau=0, dong=240) if x.get('vai') == 'nn_tieu' else _p2([_r(S(x.get('chu')), 11)], 'left', sau=0, dong=240) if x.get('vai') == 'nn_o12'
                           else _p2([_r(S(x.get('chu')), 11)], 'left', sau=0, trai=_rong('- ', 11), treo=_rong('- ', 11), dong=240) for x in nn)
            phai = ''.join(_p2([_r(x, 14, dam=True)], 'center', sau=0, dong=240) for x in ky) + (_p2([_r(ten, 14, dam=True)], 'center', sau=0, truoc=62, dong=240) if ten else _p2([], 'center', sau=0, truoc=62, dong=240))
            if X: X[-1] = X[-1].replace('<w:pPr>', '<w:pPr><w:keepNext/>', 1)   # đoạn thân cuối đi cùng khối ký
            X.append(_p2([], sau=0, giu=True)); X.append(_bang2([[trai, phai]], [int(W * .45), W - int(W * .45)], can_split=False))
        elif v == 'pl_dau': X.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        else: X.append(_p2([_r(S(b.get('chu')), 14)], 'both', thut=CM, sau=6))
        if v == 'cuoi' and any(k.get('vai') in ('pl_tieu',) for k in khoi[khoi.index(b) + 1:]): X.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
    dong_ty()
    sect = ('<w:sectPr><w:headerReference w:type="default" r:id="rId2"/><w:pgSz w:w="11906" w:h="16838"/>'
            '<w:pgMar w:top="1134" w:right="851" w:bottom="1134" w:left="1701" w:header="567" w:footer="567" w:gutter="0"/><w:titlePg/></w:sectPr>')
    NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    doc = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {NS}><w:body>' + ''.join(X) + sect + '</w:body></w:document>'
    hdr = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:hdr {NS}><w:p><w:pPr><w:jc w:val="center"/></w:pPr>'   # số trang: giữa lề trên, cỡ 13, không hiện ở trang đầu
           '<w:r><w:rPr><w:sz w:val="26"/></w:rPr><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:rPr><w:sz w:val="26"/></w:rPr><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r>'
           '<w:r><w:rPr><w:sz w:val="26"/></w:rPr><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:rPr><w:sz w:val="26"/></w:rPr><w:t>2</w:t></w:r><w:r><w:rPr><w:sz w:val="26"/></w:rPr><w:fldChar w:fldCharType="end"/></w:r></w:p></w:hdr>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr>'
              '<w:rFonts w:ascii="Times New Roman" w:hAnsi="Times New Roman" w:eastAsia="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="28"/><w:szCs w:val="28"/><w:lang w:val="vi-VN"/></w:rPr></w:rPrDefault>'
              '<w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>')
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
          '<Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
    drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
             '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header" Target="header1.xml"/></Relationships>')
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w', zipfile.ZIP_DEFLATED) as z:
        for ten, nd in (('[Content_Types].xml', ct), ('_rels/.rels', rels), ('word/document.xml', doc), ('word/styles.xml', styles), ('word/header1.xml', hdr), ('word/_rels/document.xml.rels', drels)):
            zi = zipfile.ZipInfo(ten, (2026, 1, 1, 0, 0, 0)); zi.compress_type = zipfile.ZIP_DEFLATED; z.writestr(zi, nd)
    return b.getvalue()

def kiem_khoi(khoi):
    """Chặn cây khối hỏng, quá lớn hoặc chứa ký tự cấm XML 1.0 trước khi dựng (đầu vào đến từ trình duyệt)."""
    if not isinstance(khoi, list) or not khoi or len(khoi) > 3000: return False
    VAI = {'dau', 'doan_trai', 'ten_loai', 'trich_yeu', 'chu_the', 'menh_lenh', 'muc', 'pl_tieu', 'can_cu', 'dieu', 'kinh_gui', 'dien', 'cuoi', 'doan', 'pl_dau', 'muc_la_ma'}
    if not all(isinstance(b, dict) and b.get('vai') in VAI for b in khoi): return False
    return not bool(_RE_XML_CAM.search(chu_cua_khoi(khoi)))

def chu_cua_khoi(khoi):
    """Toàn bộ chữ trong cây khối (để đối chiếu với văn bản nguồn)."""
    t = []
    for b in khoi:
        for k in ('chu', 'so', 'qh', 'tn', 'dd', 'vv', 'ho_ten', 'mot'):
            if b.get('vai') == 'kinh_gui' and k == 'mot': continue
            if isinstance(b.get(k), str): t.append(b[k])
        for x in b.get('cq') or []: t.append(str(x.get('chu', '')))
        for x in b.get('muc') or []: t.append(str(x))
        for x in b.get('nn') or []: t.append(str(x.get('chu', '')))
        for x in b.get('ky') or []: t.append(str(x))
    return ' '.join(t)
def khop_nguon(khoi, van_ban, them=''):
    """Bất biến chữ (N2): tệp Word không được mất hay thêm chữ so với văn bản người dùng thấy. Bỏ khoảng trắng và vạch kẻ; cho phép chữ của ô độ khẩn người dùng chọn."""
    import collections, unicodedata
    bo = set(' -–—_―\t\n\r')
    dem = lambda x: collections.Counter(c for c in unicodedata.normalize('NFC', x) if c not in bo and not c.isspace())
    a, b = dem(van_ban), dem(chu_cua_khoi(khoi)); kh = dem(them)
    return sum((a - b).values()) <= 8 and sum(((b - a) - kh).values()) <= 8
