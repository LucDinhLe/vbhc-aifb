"""Bộ dựng khung thể thức văn bản hành chính theo Nghị định 30/2020/NĐ-CP (Phụ lục I, III).

Mã dựng toàn bộ thể thức cho bốn loại văn bản (Công văn, Thông báo, Quyết định (cá biệt), Công điện)
từ các trường người dùng nhập theo mục 3 và mục 8 của THIET-KE-SOAN-KHUNG.md:
- Mã tự viết câu mở đầu (Công văn, Thông báo, Công điện) cho cả đường mo_hinh và nguyen_van.
- Quyết định ghép trường dieuThiHanh làm Điều cuối; "Như Điều cuối" luôn đổi thành số thật.
- Chuẩn hoá trích yếu (bỏ V/v, Về việc, Về; hạ chữ hoa đầu khi từ thứ hai viết thường; giữ tên riêng).
- Không bao giờ in "[Họ và tên]"; kết thúc nội dung bằng đúng một "./.".
Văn bản dựng ra tương thích hoàn toàn với aifb/khoi.py và ban_soan_thao/xuat_docx.py::tao_khoi(),
không lệch ký tự và đạt toàn bộ luật thể thức trên văn bản chữ (loi.ra_the_thuc).
"""
from __future__ import annotations

import datetime
import re
import unicodedata

QUOC_HIEU = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM"
TIEU_NGU = "Độc lập - Tự do - Hạnh phúc"

DIEU_THI_HANH_MAC_DINH = (
    "Quyết định này có hiệu lực kể từ ngày ký. "
    "Thủ trưởng các cơ quan, đơn vị có liên quan chịu trách nhiệm thi hành Quyết định này."
)

LOAI_HO_TRO = (
    "Công văn",
    "Thông báo",
    "Quyết định (cá biệt)",
    "Công điện",
)

_TEN_LOAI_HOA = {
    "Thông báo": "THÔNG BÁO",
    "Quyết định (cá biệt)": "QUYẾT ĐỊNH",
    "Công điện": "CÔNG ĐIỆN",
}

_RE_NGAY_VN = re.compile(r"\A(\d{2})/(\d{2})/(\d{4})\Z")
_RE_NGAY_ISO = re.compile(r"\A(\d{4})-(\d{2})-(\d{2})\Z")
_RE_UB_CAP = re.compile(
    r"\A((?:ỦY|UỶ)\s+BAN\s+NHÂN\s+DÂN|HỘI\s+ĐỒNG\s+NHÂN\s+DÂN)\s+"
    r"((?:TỈNH|THÀNH\s+PHỐ|HUYỆN|QUẬN|THỊ\s+XÃ|XÃ|PHƯỜNG|ĐẶC\s+KHU)\b.+)\Z"
)
_RE_VP_UBND = re.compile(
    r"\A(VĂN\s+PHÒNG)\s+((?:ỦY|UỶ)\s+BAN\s+NHÂN\s+DÂN\s+(?:TỈNH|THÀNH\s+PHỐ)\s+.+)\Z"
)
_RE_SO_DIA_PHUONG = re.compile(
    r"\A(SỞ\s+.+?)\s+((?:TỈNH|THÀNH\s+PHỐ)\s+.+)\Z"
)
_RE_TIEN_TO_TRICH_YEU = re.compile(r"\A(?:V/v\.?|Về\s+việc|Về)(?:\s*[:.]\s*|\s+)", re.I)
_RE_VV_HOAC_VE_VIEC = re.compile(r"\A(?:V/v\.?|Về\s+việc)(?:\s*[:.]\s*|\s+)", re.I)
_RE_VE_DAU = re.compile(r"\AVề(?:\s*[:.]\s*|\s+)", re.I)
_RE_CAN_CU_DAU = re.compile(r"\A(?:Căn\s+cứ|Xét|Theo\s+đề\s+nghị|Theo\s+báo\s+cáo)(?=\s|\Z)", re.I)
_RE_DIEU_SO = re.compile(r"\AĐiều\s+\d+\s*[.:](?:\s+|\Z)", re.I)
_RE_MUC_SO = re.compile(r"\A\d{1,2}\s*[.)](?:\s+|(?![\d.,]))")
_RE_YEU_CAU_DAU = re.compile(r"\Ayêu\s+cầu\s+", re.I)
_RE_GACH_DAU = re.compile(r"\A[-–—+•]\s*")
_RE_NHU_DIEU_CUOI = re.compile(r"\bNhư\s+Điều\s+cuối\b", re.I)
_RE_DAU_KET_NOI = re.compile(r"\s*\./\.\s*")
_RE_DUOI_DAU_KET = re.compile(r"(?:\s*\./\.|\s*\./|\s*/\.)+\s*\Z")
_RE_DUOI_KET_THUC = re.compile(r"(?:\s*\./\.|\s*\./|\s*/\.|[.;:])+\s*\Z")
_RE_KY_TU_CAM = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff\ufffe\uffff\u202a-\u202e\u2066-\u2069\u200e\u200f]")
_THUT_KY = " " * 28


def lam_sach_chuoi_an_toan(s: str | None) -> str:
    """Loại bỏ ký tự điều khiển cấm XML 1.0, surrogate cô lập và ký tự điều hướng bidi."""
    if not s:
        return ""
    return _RE_KY_TU_CAM.sub("", str(s))


def _gon(s: str | None) -> str:
    return re.sub(r"[ \t]+", " ", unicodedata.normalize("NFC", lam_sach_chuoi_an_toan(s))).strip()


def _gon_dong(s: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", lam_sach_chuoi_an_toan(s))).strip()


def viet_hoa_dau(s: str) -> str:
    """Luôn viết hoa chữ cái đầu tiên nếu là chữ thường (giữ nguyên khi bắt đầu bằng chữ số)."""
    if not s:
        return s
    if s[0].isalpha() and s[0].islower():
        return s[0].upper() + s[1:]
    return s


def dinh_dang_ngay(ngay: str) -> str:
    """Đổi dd/mm/yyyy (hoặc YYYY-MM-DD) sang 'ngày dd tháng m(m) năm yyyy' đúng NĐ 30/2020 (PL I mục II.4.b)."""
    s = _gon_dong(ngay)
    m = _RE_NGAY_VN.match(s)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m2 = _RE_NGAY_ISO.match(s)
        if not m2:
            return s
        y, mo, d = int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
    datetime.date(y, mo, d)  # kiểm hợp lệ lịch
    dd = f"{d:02d}"
    mm = f"{mo:02d}" if mo < 3 else str(mo)
    return f"ngày {dd} tháng {mm} năm {y:04d}"


def tach_co_quan(co_quan: str, co_quan_chu_quan: str = "") -> list[str]:
    """Tách tên cơ quan ban hành thành 1 đến 3 dòng in hoa đúng quy cách phần đầu NĐ 30/2020.

    - Nếu truyền rõ cơ quan chủ quản (co_quan_chu_quan) hoặc nhập nhiều dòng bằng xuống dòng, giữ nguyên các dòng.
    - Với cơ quan cấp sở / văn phòng UBND tỉnh, thành phố nhập một dòng, tự tách thêm dòng cơ quan cấp trên trực tiếp
      (ỦY BAN NHÂN DÂN TỈNH/THÀNH PHỐ ...) theo Phụ lục I NĐ 30/2020/NĐ-CP.
    """
    cq_clean = unicodedata.normalize("NFC", lam_sach_chuoi_an_toan(co_quan))
    dong_tho = [_gon_dong(x).upper() for x in cq_clean.splitlines() if _gon_dong(x)]
    chu_quan = _gon_dong(co_quan_chu_quan).upper()
    if chu_quan:
        return ([chu_quan] + dong_tho)[:3]
    if not dong_tho:
        return []
    if len(dong_tho) > 1:
        return dong_tho[:3]
    mot = dong_tho[0]
    m_vp = _RE_VP_UBND.match(mot)
    if m_vp:
        return [m_vp.group(2), m_vp.group(1)]
    m_so = _RE_SO_DIA_PHUONG.match(mot)
    if m_so:
        return [f"ỦY BAN NHÂN DÂN {m_so.group(2)}", m_so.group(1)]
    m = _RE_UB_CAP.match(mot)
    if m:
        return [m.group(1), m.group(2)]
    return [mot]


def suy_chu_the_ban_hanh_thuong(co_quan: str, chuc_vu_ky: list[str]) -> str:
    """Xác định chủ thể ban hành dạng chữ thường (dùng cho câu mở đầu Công điện)."""
    cq_1dong = " ".join(_gon_dong(x) for x in unicodedata.normalize("NFC", co_quan or "").splitlines() if _gon_dong(x))
    if not cq_1dong:
        return ""
    cq_hoa = cq_1dong.upper()
    cv_lines = [_gon_dong(x).upper() for x in (chuc_vu_ky or []) if _gon_dong(x)]
    if any(x.startswith("TM.") for x in cv_lines):
        return cq_1dong
    tien_to_thu_truong = (
        "CHỦ TỊCH ",
        "THỦ TƯỚNG ",
        "BỘ TRƯỞNG ",
        "GIÁM ĐỐC ",
        "CỤC TRƯỞNG ",
        "TỔNG CỤC TRƯỞNG ",
        "CHÁNH ",
        "VIỆN TRƯỞNG ",
        "THỐNG ĐỐC ",
    )
    if cq_hoa.startswith(tien_to_thu_truong):
        return cq_1dong
    cv_ghep = " ".join(cv_lines)
    if cq_hoa.startswith(("ỦY BAN NHÂN DÂN", "UỶ BAN NHÂN DÂN")) and "CHỦ TỊCH" in cv_ghep:
        return f"Chủ tịch {cq_1dong}"
    if cq_hoa.startswith("BỘ ") and "BỘ TRƯỞNG" in cv_ghep:
        return f"Bộ trưởng {cq_1dong}"
    if cq_hoa.startswith("SỞ ") and "GIÁM ĐỐC" in cv_ghep:
        return f"Giám đốc {cq_1dong}"
    return cq_1dong


def suy_chu_the_ban_hanh(co_quan: str, chuc_vu_ky: list[str]) -> str:
    """Xác định dòng chủ thể ban hành viết hoa cho Quyết định (Mẫu 1.1/1.2) và Công điện (Mẫu 1.8)."""
    return suy_chu_the_ban_hanh_thuong(co_quan, chuc_vu_ky).upper()


def chuan_hoa_trich_yeu_noi_dung(trich_yeu: str) -> str:
    """Bỏ tiền tố 'V/v', 'Về việc', 'Về' ở đầu rồi hạ chữ hoa đầu khi từ thứ hai viết thường (mục 8 điểm 7)."""
    s = _gon_dong(trich_yeu).rstrip(".:;")
    for _ in range(2):
        s2 = _RE_TIEN_TO_TRICH_YEU.sub("", s, count=1).strip()
        if s2 == s:
            break
        s = s2
    if not s:
        return ""
    tu = s.split()
    if len(tu) >= 2:
        chu_tu_1 = [c for c in tu[0] if c.isalpha()]
        chu_tu_2 = [c for c in tu[1] if c.isalpha()]
        la_viet_tat = len(chu_tu_1) >= 2 and all(c.isupper() for c in chu_tu_1)
        if (
            not la_viet_tat
            and chu_tu_1
            and chu_tu_1[0].isupper()
            and chu_tu_2
            and chu_tu_2[0].islower()
        ):
            for idx, ch in enumerate(s):
                if ch.isalpha():
                    s = s[:idx] + ch.lower() + s[idx + 1 :]
                    break
    return s


def cau_mo_dau(truong: dict) -> str:
    """Câu mở đầu cố định do mã viết theo mục 8 điểm 2 và bổ sung F19 (dùng chung cho cả mo_hinh và nguyen_van)."""
    loai = _gon_dong(str(truong.get("loaiVanBan") or ""))
    co_quan = " ".join(_gon_dong(x) for x in unicodedata.normalize("NFC", lam_sach_chuoi_an_toan(str(truong.get("coQuan") or ""))).splitlines() if _gon_dong(x))
    chuc_vu_ky = [_gon_dong(x).upper() for x in _chuan_danh_sach_chuoi(truong.get("chucVuKy"))]
    if loai == "Công văn":
        ty = chuan_hoa_trich_yeu_noi_dung(str(truong.get("trichYeu") or ""))
        dong_tu = "báo cáo như sau:" if re.match(r"\Abáo\s+cáo\b", ty, re.I) else "có ý kiến như sau:"
        if ty and co_quan:
            return f"Về việc {ty}, {co_quan} {dong_tu}"
        if co_quan:
            return f"{co_quan} {dong_tu}"
        return f"Về việc {ty}:" if ty else ""
    if loai == "Thông báo":
        return f"{co_quan} thông báo như sau:" if co_quan else ""
    if loai == "Công điện":
        chu_the = suy_chu_the_ban_hanh_thuong(co_quan, chuc_vu_ky)
        return f"{chu_the} yêu cầu:" if chu_the else ""
    return ""


def _sach_duoi_muc(s: str) -> str:
    """Dọn sạch mọi dấu './.' bị lọt ở giữa hoặc cuối mục/điều để toàn thân chỉ có đúng một './.' ở cuối."""
    t = _RE_DUOI_DAU_KET.sub("", s.rstrip()).rstrip()
    if "./." in t:
        t = _RE_DAU_KET_NOI.sub(". ", t).strip()
        t = _RE_DUOI_DAU_KET.sub("", t).rstrip()
    return t


def lam_sach_dieu_thi_hanh(s: str | None) -> str:
    """Chuẩn hóa nội dung điều thi hành sau khi bỏ tiền tố 'Điều k.'; trả chuỗi rỗng nếu không có nội dung thật."""
    nd = _RE_DIEU_SO.sub("", _gon_dong(s)).strip()
    nd = _sach_duoi_muc(nd)
    if not nd or not any(c.isalnum() for c in nd):
        return ""
    return viet_hoa_dau(nd)


def _them_dau_ket_thuc(doan: str) -> str:
    """Đặt đúng một dấu kết thúc './.' vào cuối đoạn cuối phần nội dung, không bao giờ thành '././.'."""
    s = _RE_DUOI_KET_THUC.sub("", doan.rstrip()).rstrip()
    if not s:
        return "./."
    return s + "./."


def _chuan_dong_trich_yeu_cong_van(trich_yeu: str) -> str:
    s = chuan_hoa_trich_yeu_noi_dung(trich_yeu)
    return f"V/v {s}" if s else "V/v"


def _chuan_trich_yeu_tieu_de(trich_yeu: str, loai: str = "") -> str:
    # Bỏ dấu chấm hoặc hai chấm cuối để khoi.py luôn nhận đúng vai 'trich_yeu'
    s = _gon_dong(trich_yeu).rstrip(".:;")
    if not s:
        return ""
    if loai in ("Quyết định (cá biệt)", "Công điện"):
        nd = chuan_hoa_trich_yeu_noi_dung(s)
        return f"Về việc {nd}" if nd else ""
    if loai == "Thông báo":
        if _RE_VV_HOAC_VE_VIEC.match(s):
            nd = chuan_hoa_trich_yeu_noi_dung(s)
            return f"Về việc {nd}" if nd else ""
        if _RE_VE_DAU.match(s):
            nd = chuan_hoa_trich_yeu_noi_dung(s)
            return f"Về {nd}" if nd else ""
    return s


def _chuan_danh_sach_chuoi(ds) -> list[str]:
    if not ds:
        return []
    if isinstance(ds, str):
        ds = ds.splitlines()
    ket = []
    for x in ds:
        s = _gon_dong(str(x))
        if s:
            ket.append(s)
    return ket


def _chuan_muc_kinh_gui(muc: str) -> str:
    s = _RE_GACH_DAU.sub("", _gon_dong(muc)).rstrip(".;").strip()
    return s


def _chuan_dong_can_cu(dong: str, *, cuoi: bool = False) -> str:
    s = _RE_GACH_DAU.sub("", _gon_dong(dong)).strip()
    if not s:
        return ""
    if not _RE_CAN_CU_DAU.match(s):
        s = "Căn cứ " + s
    if cuoi:
        return s.rstrip(".;,") + "."
    if not s.endswith((";", ",")):
        s = s.rstrip(".") + ";"
    return s


def chuan_hoa_muc_hien_thi(loai_van_ban: str, raw: str, *, bo_lap_yeu_cau: bool = False) -> str:
    """Chuẩn hóa hiển thị một mục hoặc điều: bỏ tiền tố số thứ tự an toàn, bỏ lặp 'Yêu cầu' ở Công điện, viết hoa đầu."""
    g = _gon_dong(raw)
    if loai_van_ban == "Quyết định (cá biệt)":
        nd = _RE_DIEU_SO.sub("", g).strip()
    else:
        nd = _RE_MUC_SO.sub("", g).strip()
        if bo_lap_yeu_cau:
            m_yc = _RE_YEU_CAU_DAU.match(nd)
            if m_yc and nd[m_yc.end():].strip():
                nd = nd[m_yc.end():].strip()
    nd = _sach_duoi_muc(nd)
    if not nd:
        return ""
    return viet_hoa_dau(nd)


def dung_than(
    loai_van_ban: str,
    than_obj: dict | None,
    *,
    ket_thuc_dau: bool = True,
    cau_mo: str = "",
    dieu_thi_hanh: str = "",
) -> list[str]:
    """Dựng danh sách đoạn văn của phần thân từ đối tượng JSON đã sinh (hoặc đang sinh dở)."""
    obj = than_obj if isinstance(than_obj, dict) else {}
    if loai_van_ban == "Quyết định (cá biệt)":
        dieu_sach: list[str] = []
        for raw in (obj.get("dieu") or []):
            nd = chuan_hoa_muc_hien_thi(loai_van_ban, str(raw))
            if nd:
                dieu_sach.append(nd)
        dth = lam_sach_dieu_thi_hanh(dieu_thi_hanh)
        if dth:
            dieu_sach.append(dth)
        doan: list[str] = []
        for idx, nd in enumerate(dieu_sach, 1):
            if ket_thuc_dau and not nd.endswith((".", "!", "?")):
                nd += "."
            doan.append(f"Điều {idx}. {nd}")
        if doan and ket_thuc_dau:
            doan[-1] = _them_dau_ket_thuc(doan[-1])
        return doan

    mo = _gon_dong(cau_mo)
    la_cong_dien = loai_van_ban == "Công điện" or mo.lower().endswith("yêu cầu:")
    muc_tho: list[str] = []
    for raw in (obj.get("muc") or []):
        nd = chuan_hoa_muc_hien_thi(loai_van_ban, str(raw), bo_lap_yeu_cau=la_cong_dien)
        if nd:
            muc_tho.append(nd)

    doan = []
    if mo:
        doan.append(mo)
    if len(muc_tho) >= 2:
        for idx, nd in enumerate(muc_tho, 1):
            if ket_thuc_dau and not nd.endswith((".", "!", "?", ";", ":")):
                nd += "."
            doan.append(f"{idx}. {nd}")
    elif len(muc_tho) == 1:
        nd = muc_tho[0]
        if ket_thuc_dau and not nd.endswith((".", "!", "?", ";", ":")):
            nd += "."
        doan.append(nd)

    if doan and ket_thuc_dau:
        doan[-1] = _them_dau_ket_thuc(doan[-1])
    return doan


def dung_van_ban(truong: dict, than_obj: dict | None, *, dang_sinh: bool = False) -> str:
    """Dựng toàn văn bản chữ đủ thể thức từ các trường mục 3, mục 8 và phần thân JSON."""
    loai = _gon_dong(str(truong.get("loaiVanBan") or ""))
    co_quan = str(truong.get("coQuan") or "")
    so_ky_hieu = _gon_dong(str(truong.get("soKyHieu") or ""))
    ngay_chu = dinh_dang_ngay(str(truong.get("ngay") or ""))
    dia_danh = _gon_dong(str(truong.get("diaDanh") or ""))
    trich_yeu = str(truong.get("trichYeu") or "")
    kinh_gui = [_chuan_muc_kinh_gui(x) for x in _chuan_danh_sach_chuoi(truong.get("kinhGui"))]
    kinh_gui = [x for x in kinh_gui if x]
    can_cu_tho = [x for x in _chuan_danh_sach_chuoi(truong.get("canCu")) if _RE_GACH_DAU.sub("", x).strip()]
    can_cu = [
        _chuan_dong_can_cu(x, cuoi=(idx == len(can_cu_tho) - 1))
        for idx, x in enumerate(can_cu_tho)
    ]
    can_cu = [x for x in can_cu if x]
    dieu_thi_hanh = lam_sach_dieu_thi_hanh(str(truong.get("dieuThiHanh") or ""))
    noi_nhan = [_chuan_muc_kinh_gui(x) for x in _chuan_danh_sach_chuoi(truong.get("noiNhan"))]
    noi_nhan = [x for x in noi_nhan if x]
    don_vi_luu = _gon_dong(str(truong.get("donViLuu") or "")).rstrip(".")
    chuc_vu_ky = [_gon_dong(x).upper() for x in _chuan_danh_sach_chuoi(truong.get("chucVuKy"))]
    nguoi_ky = _gon_dong(str(truong.get("nguoiKy") or ""))
    co_quan_chu_quan = str(truong.get("coQuanChuQuan") or "")

    dong: list[str] = []

    # 1. Phần đầu (2 cột trái/phải chuẩn để khoi.tach_dau đọc khớp từng thành phần)
    cq_dong = tach_co_quan(co_quan, co_quan_chu_quan)
    cq0 = cq_dong[0] if cq_dong else ""
    cq1 = cq_dong[1] if len(cq_dong) > 1 else ""
    dong.append(f"{cq0}   {QUOC_HIEU}" if cq0 else QUOC_HIEU)
    dong.append(f"{cq1}   {TIEU_NGU}" if cq1 else TIEU_NGU)
    for cq_them in cq_dong[2:]:
        dong.append(cq_them)
    dd_ngay = f"{dia_danh}, {ngay_chu}" if dia_danh else ngay_chu
    dong.append(f"Số: {so_ky_hieu}   {dd_ngay}")

    # 2. Phần mở theo từng loại văn bản
    if loai == "Công văn":
        dong.append(_chuan_dong_trich_yeu_cong_van(trich_yeu))
        dong.append("")
        if len(kinh_gui) == 1:
            dong.append(f"Kính gửi: {kinh_gui[0]}.")
        elif len(kinh_gui) >= 2:
            dong.append("Kính gửi:")
            for idx, kg in enumerate(kinh_gui):
                ket_dau = "." if idx == len(kinh_gui) - 1 else ";"
                dong.append(f"- {kg}{ket_dau}")
        dong.append("")
    elif loai == "Thông báo":
        dong.append("")
        dong.append(_TEN_LOAI_HOA[loai])
        ty = _chuan_trich_yeu_tieu_de(trich_yeu, loai)
        if ty:
            dong.append(ty)
        dong.append("")
    elif loai == "Quyết định (cá biệt)":
        dong.append("")
        dong.append(_TEN_LOAI_HOA[loai])
        ty = _chuan_trich_yeu_tieu_de(trich_yeu, loai)
        if ty:
            dong.append(ty)
        dong.append("")
        chu_the = suy_chu_the_ban_hanh(co_quan, chuc_vu_ky)
        if chu_the:
            dong.append(chu_the)
            dong.append("")
        for cc in can_cu:
            dong.append(cc)
        if can_cu:
            dong.append("")
        dong.append("QUYẾT ĐỊNH:")
        dong.append("")
    elif loai == "Công điện":
        dong.append("")
        dong.append(_TEN_LOAI_HOA[loai])
        ty = _chuan_trich_yeu_tieu_de(trich_yeu, loai)
        if ty:
            dong.append(ty)
        dong.append("")
        chu_the = suy_chu_the_ban_hanh(co_quan, chuc_vu_ky)
        if chu_the:
            dong.append(f"{chu_the} điện:")
            for idx, kg in enumerate(kinh_gui):
                ket_dau = "." if idx == len(kinh_gui) - 1 else ";"
                dong.append(f"- {kg}{ket_dau}")
            dong.append("")

    # 3. Phần thân (mã viết câu mở đầu và ghép dieuThiHanh làm Điều cuối của Quyết định)
    mo_dau_ma = cau_mo_dau(truong)
    doan_than = dung_than(
        loai,
        than_obj,
        ket_thuc_dau=not dang_sinh,
        cau_mo=mo_dau_ma,
        dieu_thi_hanh=dieu_thi_hanh if loai == "Quyết định (cá biệt)" else "",
    )
    for d in doan_than:
        dong.append(d)
    if doan_than:
        dong.append("")

    # 4. Phần cuối: Nơi nhận và khối ký ("Như Điều cuối" luôn đổi thành số thật)
    dong.append("Nơi nhận:")
    if not noi_nhan:
        if loai in ("Công văn", "Công điện"):
            noi_nhan = ["Như trên"]
        elif loai == "Quyết định (cá biệt)":
            noi_nhan = ["Như Điều cuối"]
    if loai == "Quyết định (cá biệt)" and doan_than:
        so_dieu_cuoi = len(doan_than)
        noi_nhan = [
            _RE_NHU_DIEU_CUOI.sub(f"Như Điều {so_dieu_cuoi}", nn)
            for nn in noi_nhan
        ]
    for nn in noi_nhan:
        dong.append(f"- {nn};")
    dong.append(f"- Lưu: VT, {don_vi_luu}." if don_vi_luu else "- Lưu: VT.")

    if chuc_vu_ky or nguoi_ky:
        dong.append("")
        for cv in chuc_vu_ky:
            dong.append(f"{_THUT_KY}{cv}")
        if nguoi_ky:
            dong.append("")
            dong.append("")
            dong.append(f"{_THUT_KY}{nguoi_ky}")
        else:
            dong.append("")
            dong.append("")

    return "\n".join(dong)
