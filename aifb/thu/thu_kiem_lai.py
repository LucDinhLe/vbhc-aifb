"""Bài thử đơn vị cho aifb/kiem_lai.py, aifb/ma.py và đối chiếu aifb/MA.md.

Chạy bằng Python 3.14 với -I -S -X utf8:
  python -I -S -X utf8 aifb/thu/thu_kiem_lai.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent.parent
for p in (GOC, GOC / "aifb", GOC / "ban_soan_thao", GOC / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

os.environ["VBHC_TRA_CUU"] = "m11"
import loi
loi.SOT_BAN = "v1.1"
import kiem_lai
import ma
import may_llama


def main() -> int:
    loi_dem = 0

    def kiem(ten: str, dk: bool):
        nonlocal loi_dem
        print(("ĐẠT " if dk else "HỎNG") + " " + ten)
        if not dk:
            loi_dem += 1

    # 1. Mọi mã trong BANG_MA và LY_DO_CHUA_KIEM đều có trong aifb/MA.md
    ma_md = (GOC / "aifb" / "MA.md").read_text(encoding="utf-8")
    thieu_ma = [k for k in ma.BANG_MA if f"`{k}`" not in ma_md]
    thieu_ld = [k for k in ma.LY_DO_CHUA_KIEM if f"`{k}`" not in ma_md]
    kiem(f"MA.md khai báo đủ {len(ma.BANG_MA)} mã trong BANG_MA (thiếu: {thieu_ma})", not thieu_ma)
    kiem(f"MA.md khai báo đủ {len(ma.LY_DO_CHUA_KIEM)} lý do trong LY_DO_CHUA_KIEM (thiếu: {thieu_ld})", not thieu_ld)

    # 2. Ánh xạ TuChoi và canh_bao
    kiem("TuChoi loại ngoài phạm vi", ma.ma_tu_choi('Loại "Chỉ thị" chưa hỗ trợ: v6 chưa học.')[0] == "tu_choi.loai_ngoai_pham_vi")
    kiem("TuChoi thiếu trường", ma.ma_tu_choi('Thiếu trường "Cơ quan ban hành".') == ("tu_choi.thieu_truong", {"truong": "coQuan"}))
    kiem("TuChoi số ký hiệu sai dạng", ma.ma_tu_choi('Số, ký hiệu "abc" không đúng dạng <số>/<ký hiệu>.')[0] == "tu_choi.so_ky_hieu_sai_dang")
    kiem("TuChoi ngày sai dạng", ma.ma_tu_choi('Ngày "99/99/2026" phải ở dạng YYYY-MM-DD.')[0] == "tu_choi.ngay_sai_dang")
    kiem("TuChoi ngày trước NĐ 30", ma.ma_tu_choi("Ngày trước 05/3/2020: Nghị định 30/2020 chưa có hiệu lực.")[0] == "tu_choi.ngay_truoc_nd30")
    kiem("TuChoi ý chỉ đạo quá dài", ma.ma_tu_choi("Ý chỉ đạo dài quá 3000 ký tự; rút gọn.") == ("tu_choi.y_chi_dao_qua_dai", {"toiDa": 3000}))
    kiem("TuChoi văn bản rỗng", ma.ma_tu_choi("Văn bản rỗng.") == ("tu_choi.van_ban_rong", {}))
    kiem("canh_bao 2026", ma.ma_canh_bao("Văn bản từ năm 2026: trên 20 văn bản...")["ma"] == "canh_bao.ty_le_sach_2026")
    kiem("canh_bao ký hiệu không khớp loại", ma.ma_canh_bao("Ký hiệu của Thông báo thường mang chữ viết tắt TB (ví dụ 12/TB-UBND).")["ma"] == "canh_bao.ky_hieu_khong_khop_loai")
    kiem("canh_bao ý chỉ đạo thử nghiệm", ma.ma_canh_bao(loi.Y_CHI_DAO_CANH_BAO)["ma"] == "canh_bao.y_chi_dao_thu_nghiem")
    kiem("phan_loai_loi_may Vulkan", ma.phan_loai_loi_may(1, "ggml_vulkan: Failed to initialize Vulkan", dang_gpu=True) == "may.thieu_vulkan")
    kiem("phan_loai_loi_may OOM", ma.phan_loai_loi_may(1, "std::bad_alloc: out of memory") == "may.het_ram")
    kiem("phan_loai_loi_may model hỏng", ma.phan_loai_loi_may(1, "gguf_init_from_file: invalid magic") == "may.khong_mo_duoc_mo_hinh")

    # 3. Kiểm chỉ đọc: cấm tuyệt đối hau_xu_ly, sua_dau_trang, dien_can_cu.dien
    loi_obj = loi.Loi()
    goc_hxl = loi.Loi.hau_xu_ly
    goc_sdt = may_llama.sua_dau_trang
    goc_dcc = loi.dien_can_cu.dien

    def _cam(*a, **kw):
        raise AssertionError("kiem_lai không được gọi hàm sửa văn bản!")

    loi.Loi.hau_xu_ly = _cam
    may_llama.sua_dau_trang = _cam
    loi.dien_can_cu.dien = _cam
    try:
        vb_mau = (
            "ỦY BAN NHÂN DÂN TỈNH HƯNG YÊN\n"
            "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
            "Độc lập - Tự do - Hạnh phúc\n"
            "Số: 120/UBND-TH\n"
            "Hưng Yên, ngày 15 tháng 8 năm 2025\n"
            "V/v triển khai nhiệm vụ năm 2025\n\n"
            "Kính gửi: Sở Kế hoạch và Đầu tư tỉnh Hưng Yên.\n\n"
            "Căn cứ Nghị định số 30/2020/NĐ-CP ngày 05 tháng 3 năm 2020 của Chính phủ về công tác văn thư;\n"
            "Căn cứ Nghị định số 99/2027/NĐ-CP ngày 10 tháng 01 năm 2027 của Chính phủ;\n\n"
            "Thực hiện chương trình công tác trọng tâm quý III năm 2025 của Ủy ban nhân dân tỉnh về đẩy mạnh cải cách thủ tục hành chính, rà soát quy trình xử lý hồ sơ và nâng cao chất lượng phục vụ người dân, doanh nghiệp trên địa bàn toàn tỉnh trong giai đoạn mới.\n"
            "Đề nghị Bộ Kế hoạch và Đầu tư hướng dẫn thực hiện./.\n\n"
            "Nơi nhận:\n- Như trên;\n- Lưu: VT.\n"
            "CHỦ TỊCH\nNguyễn Văn A"
        )
        kq = kiem_lai.kiem_lai(loi, loi_obj, vb_mau, goc=GOC)
        kiem("kiem_lai chạy chỉ đọc không gọi hau_xu_ly/sua_dau_trang/dien_can_cu", True)

        moc = kq["mocDuLieu"]
        kiem(
            f"mocDuLieu đọc đủ 4 mốc từ tệp ({moc})",
            moc["m3"] == "2026-11-20"
            and moc["m11"] == "2026-07-23"
            and moc["boMay"] == "2026-11-27"
            and moc["theThuc"] == "2026-12-10",
        )

        ds = kq["kiem"]
        hop_le = all(
            isinstance(x, dict)
            and set(x.keys()) == {"nhom", "ma", "trangThai", "thamSo"}
            and x["trangThai"] in ("canh_bao", "da_kiem", "chua_kiem_duoc")
            and x["ma"] in ma.BANG_MA
            and (x["trangThai"] != "chua_kiem_duoc" or bool(x["thamSo"].get("lyDo")))
            for x in ds
        )
        kiem("mọi mục kiem đúng cấu trúc mục 4 và mã có trong BANG_MA", hop_le)

        ma_ds = [(x["ma"], x["trangThai"], x["thamSo"]) for x in ds]
        kiem("bắt cảnh báo Sở Kế hoạch và Đầu tư (bo_may.so_cu)", any(m == "kiem.bo_may.so_cu" and st == "canh_bao" for m, st, _ in ma_ds))
        kiem("bắt cảnh báo Bộ Kế hoạch và Đầu tư (thoi_diem.bo_cu)", any(m == "kiem.thoi_diem.bo_cu" and st == "canh_bao" for m, st, _ in ma_ds))
        kiem(
            "viện dẫn năm 2027 gắn chua_kiem_duoc với lyDo=nam_tu_2027",
            any(m == "kiem.vien_dan.nguoi_tu_tra" and st == "chua_kiem_duoc" and ts.get("lyDo") == "nam_tu_2027" for m, st, ts in ma_ds),
        )
        kiem("viện dẫn 30/2020/NĐ-CP có trong da_kiem", any(m == "kiem.vien_dan.da_kiem" and st == "da_kiem" and "30/2020/NĐ-CP" in ts.get("danhSach", []) for m, st, ts in ma_ds))
        kiem("nhóm the_thuc đã kiểm không báo nhầm trên mẫu chuẩn", any(m == "kiem.the_thuc.da_kiem" and st == "da_kiem" for m, st, _ in ma_ds))

        # Văn bản năm 2027 -> các nhóm theo thời điểm báo chua_kiem_duoc (ngoai_moc_bo_may)
        vb_2027 = vb_mau.replace("ngày 15 tháng 8 năm 2025", "ngày 10 tháng 02 năm 2027")
        kq_27 = kiem_lai.kiem_lai(loi, loi_obj, vb_2027, goc=GOC)
        kiem(
            "văn bản năm 2027 báo chua_kiem_duoc ngoài mốc sổ bộ máy",
            any(x["ma"] == "kiem.thoi_diem.ngoai_pham_vi_du_lieu" and x["trangThai"] == "chua_kiem_duoc" for x in kq_27["kiem"]),
        )
    finally:
        loi.Loi.hau_xu_ly = goc_hxl
        may_llama.sua_dau_trang = goc_sdt
        loi.dien_can_cu.dien = goc_dcc

    print("TONG KET thu_kiem_lai:", "DAT" if loi_dem == 0 else f"HONG ({loi_dem})")
    return 1 if loi_dem else 0


if __name__ == "__main__":
    raise SystemExit(main())
