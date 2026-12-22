"""Bộ dựng khung thể thức văn bản hành chính theo Nghị định 30/2020/NĐ-CP (Phụ lục I, III).

Mã dựng toàn bộ thể thức cho bốn loại văn bản (Công văn, Thông báo, Quyết định (cá biệt), Công điện)
từ các trường người dùng nhập theo mục 3 của THIET-KE-SOAN-KHUNG.md.
Văn bản dựng ra tương thích hoàn toàn với aifb/khoi.py và ban_soan_thao/xuat_docx.py::tao_khoi(),
không lệch ký tự và đạt toàn bộ luật thể thức trên văn bản chữ (loi.ra_the_thuc).
"""
from __future__ import annotations

import datetime
import re
import unicodedata

QUOC_HIEU = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM"
TIEU_NGU = "Độc lập - Tự do - Hạnh phúc"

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
_RE_VV_DAU = re.compile(r"\A(?:V/v|Về\s+việc)\s*[:.]?\s*", re.I)
_RE_CAN_CU_DAU = re.compile(r"\A(?:Căn\s+cứ|Xét|Theo\s+đề\s+nghị|Theo\s+báo\s+cáo)(?=\s|\Z)", re.I)
_RE_DIEU_SO = re.compile(r"\AĐiều\s+\d+\s*[.:]\s*", re.I)
_RE_MUC_SO = re.compile(r"\A\d{1,2}\s*[.)]\s*")
_RE_GACH_DAU = re.compile(r"\A[-–—+•]\s*")
_THUT_KY = " " * 28


def _gon(s: str | None) -> str:
    return re.sub(r"[ \t]+", " ", unicodedata.normalize("NFC", s or "")).strip()


def _gon_dong(s: str | None) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s or "")).strip()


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


def tach_co_quan(co_quan: str) -> list[str]:
    """Tách tên cơ quan ban hành thành 1 đến 3 dòng in hoa đúng quy cách phần đầu NĐ 30/2020."""
    dong_tho = [_gon_dong(x).upper() for x in unicodedata.normalize("NFC", co_quan or "").splitlines() if _gon_dong(x)]
    if not dong_tho:
        return []
    if len(dong_tho) > 1:
        return dong_tho[:3]
    mot = dong_tho[0]
    m = _RE_UB_CAP.match(mot)
    if m:
        return [m.group(1), m.group(2)]
    return [mot]


def suy_chu_the_ban_hanh(co_quan: str, chuc_vu_ky: list[str]) -> str:
    """Xác định dòng chủ thể ban hành viết hoa cho Quyết định (Mẫu 1.1/1.2) và Công điện (Mẫu 1.8)."""
    cq_1dong = " ".join(_gon_dong(x).upper() for x in unicodedata.normalize("NFC", co_quan or "").splitlines() if _gon_dong(x))
    if not cq_1dong:
        return ""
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
    if cq_1dong.startswith(tien_to_thu_truong):
        return cq_1dong
    cv_ghep = " ".join(cv_lines)
    if cq_1dong.startswith(("ỦY BAN NHÂN DÂN", "UỶ BAN NHÂN DÂN")) and "CHỦ TỊCH" in cv_ghep:
        return f"CHỦ TỊCH {cq_1dong}"
    if cq_1dong.startswith("BỘ ") and "BỘ TRƯỞNG" in cv_ghep:
        return f"BỘ TRƯỞNG {cq_1dong}"
    if cq_1dong.startswith("SỞ ") and "GIÁM ĐỐC" in cv_ghep:
        return f"GIÁM ĐỐC {cq_1dong}"
    return cq_1dong


def _them_dau_ket_thuc(doan: str) -> str:
    """Đặt dấu kết thúc './.' vào cuối đoạn cuối phần nội dung."""
    s = doan.rstrip()
    if not s:
        return "./."
    if s.endswith("./."):
        return s
    if s.endswith("."):
        return s + "/."
    if s.endswith((";", ":")):
        return s[:-1] + "./."
    return s + "./."


def _chuan_dong_trich_yeu_cong_van(trich_yeu: str) -> str:
    s = _gon_dong(trich_yeu).rstrip(".:;")
    s = _RE_VV_DAU.sub("", s).strip()
    return f"V/v {s}" if s else "V/v"


def _chuan_trich_yeu_tieu_de(trich_yeu: str) -> str:
    # Bỏ dấu chấm hoặc hai chấm cuối để khoi.py luôn nhận đúng vai 'trich_yeu'
    return _gon_dong(trich_yeu).rstrip(".:")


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


def _chuan_dong_can_cu(dong: str) -> str:
    s = _RE_GACH_DAU.sub("", _gon_dong(dong)).strip()
    if not s:
        return ""
    if not _RE_CAN_CU_DAU.match(s):
        s = "Căn cứ " + s
    if not s.endswith((";", ",")):
        s = s.rstrip(".") + ";"
    return s


def dung_than(loai_van_ban: str, than_obj: dict | None, *, ket_thuc_dau: bool = True) -> list[str]:
    """Dựng danh sách đoạn văn của phần thân từ đối tượng JSON đã sinh (hoặc đang sinh dở)."""
    obj = than_obj if isinstance(than_obj, dict) else {}
    if loai_van_ban == "Quyết định (cá biệt)":
        dieu_tho = [str(x) for x in (obj.get("dieu") or []) if _gon(str(x))]
        doan: list[str] = []
        for idx, raw in enumerate(dieu_tho, 1):
            nd = _RE_DIEU_SO.sub("", _gon_dong(raw)).strip()
            if not nd:
                continue
            if ket_thuc_dau and not nd.endswith((".", "!", "?", "./.")):
                nd += "."
            doan.append(f"Điều {idx}. {nd}")
        if doan and ket_thuc_dau:
            doan[-1] = _them_dau_ket_thuc(doan[-1])
        return doan

    mo_dau = _gon_dong(str(obj.get("mo_dau") or ""))
    muc_tho = [_RE_MUC_SO.sub("", _gon_dong(str(x))).strip() for x in (obj.get("muc") or []) if _gon(str(x))]
    muc_tho = [x for x in muc_tho if x]
    ket = _gon_dong(str(obj.get("ket") or ""))

    doan = []
    if mo_dau:
        doan.append(mo_dau)
    if len(muc_tho) >= 2:
        for idx, nd in enumerate(muc_tho, 1):
            if ket_thuc_dau and not nd.endswith((".", "!", "?", ";", ":", "./.")):
                nd += "."
            doan.append(f"{idx}. {nd}")
    elif len(muc_tho) == 1:
        nd = muc_tho[0]
        if ket_thuc_dau and not nd.endswith((".", "!", "?", ";", ":", "./.")):
            nd += "."
        doan.append(nd)
    if ket:
        doan.append(ket)

    if doan and ket_thuc_dau:
        doan[-1] = _them_dau_ket_thuc(doan[-1])
    return doan


def dung_van_ban(truong: dict, than_obj: dict | None, *, dang_sinh: bool = False) -> str:
    """Dựng toàn văn bản chữ đủ thể thức từ các trường mục 3 và phần thân JSON."""
    loai = _gon_dong(str(truong.get("loaiVanBan") or ""))
    co_quan = str(truong.get("coQuan") or "")
    so_ky_hieu = _gon_dong(str(truong.get("soKyHieu") or ""))
    ngay_chu = dinh_dang_ngay(str(truong.get("ngay") or ""))
    dia_danh = _gon_dong(str(truong.get("diaDanh") or ""))
    trich_yeu = str(truong.get("trichYeu") or "")
    kinh_gui = [_chuan_muc_kinh_gui(x) for x in _chuan_danh_sach_chuoi(truong.get("kinhGui"))]
    kinh_gui = [x for x in kinh_gui if x]
    can_cu = [_chuan_dong_can_cu(x) for x in _chuan_danh_sach_chuoi(truong.get("canCu"))]
    can_cu = [x for x in can_cu if x]
    noi_nhan = [_chuan_muc_kinh_gui(x) for x in _chuan_danh_sach_chuoi(truong.get("noiNhan"))]
    noi_nhan = [x for x in noi_nhan if x]
    don_vi_luu = _gon_dong(str(truong.get("donViLuu") or "")).rstrip(".")
    chuc_vu_ky = [_gon_dong(x).upper() for x in _chuan_danh_sach_chuoi(truong.get("chucVuKy"))]
    nguoi_ky = _gon_dong(str(truong.get("nguoiKy") or ""))

    dong: list[str] = []

    # 1. Phần đầu (2 cột trái/phải chuẩn để khoi.tach_dau đọc khớp từng thành phần)
    cq_dong = tach_co_quan(co_quan)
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
        ty = _chuan_trich_yeu_tieu_de(trich_yeu)
        if ty:
            dong.append(ty)
        dong.append("")
    elif loai == "Quyết định (cá biệt)":
        dong.append("")
        dong.append(_TEN_LOAI_HOA[loai])
        ty = _chuan_trich_yeu_tieu_de(trich_yeu)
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
        ty = _chuan_trich_yeu_tieu_de(trich_yeu)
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

    # 3. Phần thân
    doan_than = dung_than(loai, than_obj, ket_thuc_dau=not dang_sinh)
    for d in doan_than:
        dong.append(d)
    if doan_than:
        dong.append("")

    # 4. Phần cuối: Nơi nhận và khối ký
    dong.append("Nơi nhận:")
    if not noi_nhan:
        if loai in ("Công văn", "Công điện"):
            noi_nhan = ["Như trên"]
        elif loai == "Quyết định (cá biệt)":
            noi_nhan = ["Như Điều cuối"]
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
