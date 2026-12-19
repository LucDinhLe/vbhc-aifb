"""Bộ kiểm chỉ đọc trên văn bản hiện tại (aifb/kiem_lai.py) theo mục 4 giao thức worker.

Không sửa chữ văn bản, không gọi hau_xu_ly, sua_dau_trang hay dien_can_cu.dien.
Trả danh sách mục kiểm dạng {nhom, ma, trangThai, thamSo} kèm mocDuLieu đọc thẳng từ tệp trong gói.
"""
from __future__ import annotations

import datetime
import json
import os
import re
from pathlib import Path

import ma as MA


_RE_NGAY_CHU = re.compile(r"ngày\s*(\d{1,2})\s*tháng\s*(\d{1,2})\s*năm\s*(\d{4})", re.I)
_RE_DDMMYYYY = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
_CACHE_MOC: dict[str, dict[str, str]] = {}


def _doc_moc_m3(goc: Path, chi_muc_i: dict | None = None) -> str:
    ngay_max = ""
    if isinstance(chi_muc_i, dict) and chi_muc_i:
        for ds in chi_muc_i.values():
            for ngay, _ in ds:
                if ngay and ngay > ngay_max:
                    ngay_max = ngay
        if ngay_max:
            return ngay_max
    p = goc / "m3" / "chi_muc_kiem_trung_thuc.csv.xz"
    if p.is_file():
        import csv
        import lzma

        with lzma.open(p, "rt", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                ngay = (r.get("ngay_ban_hanh") or "").strip()
                if ngay > ngay_max:
                    ngay_max = ngay
    return ngay_max


def _doc_moc_m11(goc: Path) -> str:
    p = goc / "m11" / "nguon.json"
    if not p.is_file():
        return ""
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return ""
    anh_chup = str(d.get("anh_chup_bo_du_lieu") or "")
    m = _RE_DDMMYYYY.search(anh_chup)
    if m:
        try:
            return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
        except ValueError:
            pass
    return str(d.get("ngay_dung") or "")


def _doc_moc_bo_may(goc: Path) -> str:
    p = goc / "sot" / "bo_may.json"
    if not p.is_file():
        return ""
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return str(d.get("cap_nhat") or "")
    except Exception:
        return ""


def _doc_moc_the_thuc(goc: Path) -> str:
    p = goc / "ban_soan_thao" / "ho_so_the_thuc.json"
    if not p.is_file():
        return ""
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return str(d.get("kiem_hieu_luc") or "")
    except Exception:
        return ""


def doc_moc_du_lieu(goc: str | os.PathLike, chi_muc_i: dict | None = None) -> dict[str, str]:
    """Đọc bốn mốc dữ liệu (m3, m11, boMay, theThuc) trực tiếp từ tệp trong gói."""
    p = Path(goc).resolve()
    key = str(p)
    if key in _CACHE_MOC and _CACHE_MOC[key].get("m3"):
        return dict(_CACHE_MOC[key])
    moc = {
        "m3": _doc_moc_m3(p, chi_muc_i),
        "m11": _doc_moc_m11(p),
        "boMay": _doc_moc_bo_may(p),
        "theThuc": _doc_moc_the_thuc(p),
    }
    _CACHE_MOC[key] = moc
    return dict(moc)


def _tach_ngay_tu_van_ban(loi_mod, van_ban: str) -> str:
    """Đọc ngày ban hành ở phần đầu văn bản dưới dạng YYYY-MM-DD (hoặc '' nếu không thấy)."""
    vd = loi_mod.v1.vung_dau(van_ban)
    m = _RE_NGAY_CHU.search(vd)
    if not m:
        pd = loi_mod.tach_phan_dau(van_ban)
        if pd and pd.get("dia_danh_ngay"):
            m = _RE_NGAY_CHU.search(pd["dia_danh_ngay"])
    if not m:
        return ""
    try:
        return datetime.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
    except ValueError:
        return ""


def _ly_do_vien_dan_chua_kiem(KT, bai: str, kh_ban_than: str) -> dict[str, str]:
    """Xác định lý do cụ thể cho từng viện dẫn mà KT.kiem_trich_dan trả 'khong_kiem_duoc'."""
    ket: dict[str, str] = {}
    kh_goc = KT.chuan(kh_ban_than or "")
    for m in KT.RE_KH.finditer(bai):
        so, nam, ky = m.group(1), m.group(2), m.group(3).upper()
        if not KT.TW.match(ky) and not (ky.startswith("TT-") and nam):
            continue
        kh = KT.chuan(f"{so}/{nam}/{ky}" if nam else f"{so}/{ky}")
        if kh == kh_goc:
            continue
        sau = bai[m.end():m.end() + 260]
        d = KT.RE_NGAY.match(sau)
        ngay = f"{int(d.group(3)):04d}-{int(d.group(2)):02d}-{int(d.group(1)):02d}" if d else None
        nam_xet = int(nam) if nam else (int(ngay[:4]) if ngay else None)
        if nam_xet is None:
            ket.setdefault(kh, "thieu_nam")
        elif nam_xet > 2026:
            ket.setdefault(kh, "nam_tu_2027")
        elif nam_xet < 2020:
            ket.setdefault(kh, "truoc_2020")
        elif re.match(r"^(UBTV)?QH1[45]$", ky):
            ket.setdefault(kh, "luat_nghi_quyet_quoc_hoi")
        else:
            ket.setdefault(kh, "khong_co_trong_chi_muc_m3")
    return ket


def _dung_danh_sach_kiem(
    loi_mod,
    van_ban: str,
    ngay: str,
    so_ky_hieu: str,
    co_tho: list[dict],
    vien_dan_dung: list[str],
    vien_dan_nguoi_soat: list[str],
    the_thuc: dict,
    moc: dict[str, str],
) -> list[dict]:
    """Chuyển kết quả thô từ các bộ kiểm sang danh sách mục chuẩn mục 4 giao thức."""
    muc: list[dict] = []
    co_theo_nhom: dict[str, list[dict]] = {}
    for c in co_tho:
        m_chuan = MA.ma_co_kiem(c)
        co_theo_nhom.setdefault(m_chuan["nhom"], []).append(m_chuan)

    # 1. Nhóm vien_dan
    vd_cb = co_theo_nhom.get("vien_dan", [])
    muc.extend(vd_cb)
    ly_do_map = _ly_do_vien_dan_chua_kiem(loi_mod.KT, van_ban, so_ky_hieu)
    da_them_tu_tra: set[str] = set()
    for kh in vien_dan_nguoi_soat:
        if kh in da_them_tu_tra:
            continue
        da_them_tu_tra.add(kh)
        muc.append({
            "nhom": "vien_dan",
            "ma": "kiem.vien_dan.nguoi_tu_tra",
            "trangThai": "chua_kiem_duoc",
            "thamSo": {"doiTuong": kh, "lyDo": ly_do_map.get(kh, "khong_co_trong_chi_muc_m3")},
        })
    if vien_dan_dung:
        ds_duy_nhat = list(dict.fromkeys(vien_dan_dung))
        muc.append({
            "nhom": "vien_dan",
            "ma": "kiem.vien_dan.da_kiem",
            "trangThai": "da_kiem",
            "thamSo": {"soLuong": len(ds_duy_nhat), "danhSach": ds_duy_nhat},
        })
    elif not vd_cb and not da_them_tu_tra:
        muc.append({
            "nhom": "vien_dan",
            "ma": "kiem.vien_dan.khong_co_vien_dan",
            "trangThai": "da_kiem",
            "thamSo": {"soLuong": 0},
        })

    # 2. Nhóm vai
    vai_cb = co_theo_nhom.get("vai", [])
    muc.extend(vai_cb)
    moc_bo_may = moc.get("boMay") or ""
    if not ngay:
        muc.append({
            "nhom": "vai",
            "ma": "kiem.vai.thieu_ngay",
            "trangThai": "chua_kiem_duoc",
            "thamSo": {"lyDo": "thieu_ngay_ban_hanh"},
        })
    elif moc_bo_may and ngay > moc_bo_may:
        muc.append({
            "nhom": "vai",
            "ma": "kiem.vai.ngoai_pham_vi_du_lieu",
            "trangThai": "chua_kiem_duoc",
            "thamSo": {"lyDo": "ngoai_moc_bo_may", "moc": moc_bo_may},
        })
    elif not vai_cb:
        muc.append({"nhom": "vai", "ma": "kiem.vai.da_kiem", "trangThai": "da_kiem", "thamSo": {}})

    # 3. Nhóm thoi_diem
    td_cb = co_theo_nhom.get("thoi_diem", [])
    muc.extend(td_cb)
    if not ngay:
        muc.append({
            "nhom": "thoi_diem",
            "ma": "kiem.thoi_diem.thieu_ngay",
            "trangThai": "chua_kiem_duoc",
            "thamSo": {"lyDo": "thieu_ngay_ban_hanh"},
        })
    elif moc_bo_may and ngay > moc_bo_may:
        muc.append({
            "nhom": "thoi_diem",
            "ma": "kiem.thoi_diem.ngoai_pham_vi_du_lieu",
            "trangThai": "chua_kiem_duoc",
            "thamSo": {"lyDo": "ngoai_moc_bo_may", "moc": moc_bo_may},
        })
    elif not td_cb:
        muc.append({"nhom": "thoi_diem", "ma": "kiem.thoi_diem.da_kiem", "trangThai": "da_kiem", "thamSo": {}})

    # 4. Nhóm bo_may
    bm_cb = co_theo_nhom.get("bo_may", [])
    muc.extend(bm_cb)
    if not ngay:
        muc.append({
            "nhom": "bo_may",
            "ma": "kiem.bo_may.thieu_ngay",
            "trangThai": "chua_kiem_duoc",
            "thamSo": {"lyDo": "thieu_ngay_ban_hanh"},
        })
    elif moc_bo_may and ngay > moc_bo_may:
        muc.append({
            "nhom": "bo_may",
            "ma": "kiem.bo_may.ngoai_pham_vi_du_lieu",
            "trangThai": "chua_kiem_duoc",
            "thamSo": {"lyDo": "ngoai_moc_bo_may", "moc": moc_bo_may},
        })
    elif not bm_cb:
        muc.append({"nhom": "bo_may", "ma": "kiem.bo_may.da_kiem", "trangThai": "da_kiem", "thamSo": {}})

    # 5. Nhóm het_hieu_luc
    hhl_cb = co_theo_nhom.get("het_hieu_luc", [])
    muc.extend(hhl_cb)
    moc_m11 = moc.get("m11") or ""
    if not ngay:
        muc.append({
            "nhom": "het_hieu_luc",
            "ma": "kiem.het_hieu_luc.thieu_ngay",
            "trangThai": "chua_kiem_duoc",
            "thamSo": {"lyDo": "thieu_ngay_ban_hanh"},
        })
    elif moc_m11 and ngay > moc_m11:
        muc.append({
            "nhom": "het_hieu_luc",
            "ma": "kiem.het_hieu_luc.ngoai_pham_vi_du_lieu",
            "trangThai": "chua_kiem_duoc",
            "thamSo": {"lyDo": "ngoai_moc_m11", "moc": moc_m11},
        })
    elif not hhl_cb:
        muc.append({"nhom": "het_hieu_luc", "ma": "kiem.het_hieu_luc.da_kiem", "trangThai": "da_kiem", "thamSo": {}})

    # 6. Nhóm lap
    lap_cb = co_theo_nhom.get("lap", [])
    if lap_cb:
        muc.extend(lap_cb)
    else:
        muc.append({"nhom": "lap", "ma": "kiem.lap.da_kiem", "trangThai": "da_kiem", "thamSo": {}})

    # 7. Nhóm noi_dung
    nd_cb = co_theo_nhom.get("noi_dung", [])
    if nd_cb:
        muc.extend(nd_cb)
    else:
        muc.append({"nhom": "noi_dung", "ma": "kiem.noi_dung.da_kiem", "trangThai": "da_kiem", "thamSo": {}})

    # 8. Nhóm the_thuc
    tt_loi = the_thuc.get("loi") or []
    tt_kxd = the_thuc.get("khong_xac_dinh") or []
    for item in tt_loi:
        muc.append(MA.ma_loi_the_thuc(item))
    for ma_luat in tt_kxd:
        muc.append({
            "nhom": "the_thuc",
            "ma": "kiem.the_thuc.khong_xac_dinh",
            "trangThai": "chua_kiem_duoc",
            "thamSo": {"lyDo": "khong_xac_dinh", "maLuat": ma_luat},
        })
    if not tt_loi and not tt_kxd:
        muc.append({
            "nhom": "the_thuc",
            "ma": "kiem.the_thuc.da_kiem",
            "trangThai": "da_kiem",
            "thamSo": {"soLuat": len(loi_mod.THU_TU)},
        })

    return muc


def kiem_lai(
    loi_mod,
    loi_obj,
    van_ban: str,
    goc: str | os.PathLike | None = None,
    *,
    kiem_dung=None,
) -> dict:
    """Kiểm chỉ đọc trên văn bản hiện tại. Không sửa chữ, không gọi hau_xu_ly / sua_dau_trang / dien_can_cu.dien.

    Trả {'kiem': [...], 'mocDuLieu': {m3, m11, boMay, theThuc}}.
    """
    if kiem_dung is not None:
        kiem_dung()
    bai = van_ban or ""
    if not bai.strip():
        raise loi_mod.TuChoi("Văn bản rỗng.")
    if len(bai) > 200_000:
        raise loi_mod.TuChoi("Văn bản quá dài (trên 200.000 ký tự).")

    goc_duong = Path(goc) if goc is not None else Path(loi_mod.GOC)
    moc = doc_moc_du_lieu(goc_duong, getattr(loi_obj, "I", None))
    if kiem_dung is not None:
        kiem_dung()

    so_ky_hieu = loi_mod.MOC.ma(bai)
    ngay = _tach_ngay_tu_van_ban(loi_mod, bai)
    co_quan_ky = so_ky_hieu.split("/")[-1] if so_ky_hieu else ""

    KT = loi_mod.KT
    td = KT.kiem_trich_dan(bai, loi_obj.I, ngay, so_ky_hieu)
    if kiem_dung is not None:
        kiem_dung()
    vai, thoi = KT.kiem_khac(bai, co_quan_ky, ngay)
    lap = KT.lap(bai)
    if kiem_dung is not None:
        kiem_dung()

    co = [
        {"nhom": "vien_dan", "ma": kq, "doi_tuong": kh, "giai_thich": loi_mod.GIAI_THICH[kq]}
        for kh, kq in td
        if kq not in ("dung", "khong_kiem_duoc")
    ]
    co += [
        {"nhom": "vai", "ma": x, "doi_tuong": "", "giai_thich": "người ký hoặc chức danh không khớp cơ quan, nhiệm kỳ"}
        for x in vai
    ]
    co += [
        {
            "nhom": "thoi_diem",
            "ma": x.split(":")[0],
            "doi_tuong": x.split(":", 1)[-1] if ":" in x else "",
            "giai_thich": "tên cơ quan hoặc địa danh không còn đúng ở ngày ban hành",
        }
        for x in thoi
    ]
    if lap:
        co.append({"nhom": "lap", "ma": "lap", "doi_tuong": "", "giai_thich": "bài có đoạn lặp lại"})

    co += loi_mod.kiem_noi_dung(bai, soan=False)
    co += loi_mod.kiem_bo_may_2025(bai, ngay)
    co += loi_mod.kiem_luat_moi(bai, ngay)
    if kiem_dung is not None:
        kiem_dung()
    co = [loi_obj._goi_y(c) for c in co]

    vien_dan_dung = [kh for kh, kq in td if kq == "dung"]
    vien_dan_nguoi_soat = [kh for kh, kq in td if kq == "khong_kiem_duoc"]
    the_thuc = loi_mod.ra_the_thuc(bai)
    if kiem_dung is not None:
        kiem_dung()

    muc = _dung_danh_sach_kiem(
        loi_mod,
        bai,
        ngay,
        so_ky_hieu,
        co,
        vien_dan_dung,
        vien_dan_nguoi_soat,
        the_thuc,
        moc,
    )
    return {"kiem": muc, "mocDuLieu": moc}


def chuyen_ket_qua_soan(
    loi_mod,
    loi_obj,
    kq_soan: dict,
    ngay: str,
    so_ky_hieu: str,
    goc: str | os.PathLike | None = None,
) -> dict:
    """Chuyển kết quả trả về từ loi.soan_nhap() sang {'kiem': [...], 'mocDuLieu': {...}} chuẩn giao thức."""
    goc_duong = Path(goc) if goc is not None else Path(loi_mod.GOC)
    moc = doc_moc_du_lieu(goc_duong, getattr(loi_obj, "I", None))
    bai = kq_soan.get("ban_nhap") or ""
    muc = _dung_danh_sach_kiem(
        loi_mod,
        bai,
        ngay,
        so_ky_hieu,
        kq_soan.get("co") or [],
        kq_soan.get("vien_dan_dung") or [],
        kq_soan.get("vien_dan_nguoi_soat") or [],
        kq_soan.get("the_thuc") or {},
        moc,
    )
    return {"kiem": muc, "mocDuLieu": moc}
