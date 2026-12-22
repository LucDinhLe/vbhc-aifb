"""Bài thử đơn vị cho aifb/khung.py và aifb/than.py (trước đỏ sau xanh).

Chạy bằng Python của bộ cài với cờ -I -S -B -X utf8:
  python -I -S -B -X utf8 aifb/thu/thu_khung_than.py

Kiểm:
1. khung.py dựng đủ thể thức cho cả 4 loại (Công văn, Thông báo, Quyết định (cá biệt), Công điện),
   khớp aifb/khoi.py, xuat_docx.kiem_khoi, xuat_docx.khop_nguon, xuat_docx.tao_khoi (ZIP/XML hợp lệ),
   và đạt 0 lỗi trên loi.ra_the_thuc.
2. than.py: lời nhắc, json_schema cho 4 loại, đọc JSON dở an toàn khi stream, chọn LoRA scale 1 / 0 theo yêu cầu.
3. kiem_than: bắt đủ 5 mã mới (tu_them, bo_sot, trung_y, dong_la, ky.thieu_ten), chuẩn hoá ngày/số
   (05/3 == 5 tháng 3, 03 == 3), bắt đúng văn bản lỗi ở mục 1 thiết kế (lượt 1 và lượt 2 Công văn 1245/UBND-VX).
4. Luồng sinh lại đúng một lần, bỏ mục trùng ở trung_y, và chuyển nguyen_van khi vẫn còn lỗi.
"""
from __future__ import annotations

import io
import json
import os
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent.parent
for p in (GOC, GOC / "aifb", GOC / "ban_soan_thao", GOC / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

os.environ["VBHC_TRA_CUU"] = "m11"
import loi
loi.SOT_BAN = "v1.1"
import khoi
import xuat_docx
import khung
import than


def _kiem_docx(vb: str, loai: str) -> tuple[bool, str]:
    cay = khoi.dung(vb, loai)
    ds = khoi.khoi_docx(cay, loai)
    if not xuat_docx.kiem_khoi(ds):
        return False, "kiem_khoi=False"
    if not xuat_docx.khop_nguon(ds, vb):
        return False, "khop_nguon=False"
    raw = xuat_docx.tao_khoi(ds, loai)
    with zipfile.ZipFile(io.BytesIO(raw), "r") as z:
        if z.testzip() is not None:
            return False, "zip hong"
        ET.fromstring(z.read("word/document.xml"))
    return True, f"ok ({len(raw)} bytes, ghi={cay['ghi']})"


def main() -> int:
    loi_dem = 0

    def kiem(ten: str, dk: bool):
        nonlocal loi_dem
        print(("ĐẠT " if dk else "HỎNG") + " " + ten)
        if not dk:
            loi_dem += 1

    # ------------------------------------------------------------------
    # 1. Kiểm khung.py cho cả 4 loại văn bản
    # ------------------------------------------------------------------
    de_cv = {
        "loaiVanBan": "Công văn",
        "coQuan": "Ủy ban nhân dân tỉnh Lâm Đồng",
        "soKyHieu": "1245/UBND-VX",
        "ngay": "05/03/2026",
        "diaDanh": "Lâm Đồng",
        "trichYeu": "Triển khai tập huấn ứng dụng trí tuệ nhân tạo cho cán bộ, công chức",
        "kinhGui": [
            "Các sở, ban, ngành thuộc tỉnh",
            "Ủy ban nhân dân các xã, phường, đặc khu",
        ],
        "noiDungChinh": (
            "Giao Sở Khoa học và Công nghệ chủ trì, tổ chức 03 lớp tập huấn cho 150 cán bộ, công chức trước ngày 31/3/2027. "
            "Các sở, ban, ngành và UBND các xã, phường cử người phụ trách, gửi danh sách về Sở Khoa học và Công nghệ trước ngày 15/01/2027. "
            "Không đưa văn bản mật và dữ liệu cá nhân vào công cụ AI trực tuyến. "
            "Báo cáo kết quả về UBND tỉnh trước ngày 30/6/2027."
        ),
        "noiNhan": [],
        "donViLuu": "VX",
        "chucVuKy": ["TM. ỦY BAN NHÂN DÂN", "KT. CHỦ TỊCH", "PHÓ CHỦ TỊCH"],
        "nguoiKy": "",
    }
    than_cv = {
        "mo_dau": "Thực hiện nhiệm vụ ứng dụng trí tuệ nhân tạo, Ủy ban nhân dân tỉnh Lâm Đồng đề nghị các cơ quan triển khai các nội dung sau:",
        "muc": [
            "Giao Sở Khoa học và Công nghệ chủ trì, tổ chức 03 lớp tập huấn cho 150 cán bộ, công chức trước ngày 31/3/2027.",
            "Các sở, ban, ngành và UBND các xã, phường cử người phụ trách, gửi danh sách về Sở Khoa học và Công nghệ trước ngày 15/01/2027.",
            "Không đưa văn bản mật và dữ liệu cá nhân vào công cụ AI trực tuyến.",
        ],
        "ket": "Đề nghị các cơ quan báo cáo kết quả về UBND tỉnh trước ngày 30/6/2027.",
    }
    vb_cv = khung.dung_van_ban(de_cv, than_cv)
    cay_cv = khoi.dung(vb_cv, "Công văn")
    ok_cv, info_cv = _kiem_docx(vb_cv, "Công văn")
    tt_cv = loi.ra_the_thuc(vb_cv, "1245/UBND-VX", "Công văn")
    kiem(f"khung Công văn hợp lệ DOCX + khoi ({info_cv})", ok_cv and cay_cv["dau"] is not None and cay_cv["vv"] is not None and cay_cv["cuoi"] is not None)
    kiem(f"khung Công văn ngày 05/03/2026 đúng chuẩn số 0 ({cay_cv['dau']['dd']['chu'] if cay_cv['dau'] and cay_cv['dau'].get('dd') else ''})", "ngày 05 tháng 3 năm 2026" in vb_cv)
    kiem("khung Công văn có đủ Kính gửi 2 mục và Lưu: VT, VX.", any(b["vai"] == "kinh_gui" and len(b["muc"]) == 2 for b in cay_cv["khoi"]) and "- Lưu: VT, VX." in vb_cv and "- Như trên;" in vb_cv)
    kiem("khung Công văn không chèn [Họ và tên] khi nguoiKy trống", "[Họ và tên]" not in vb_cv and cay_cv["cuoi"]["hoTen"] is None and len(cay_cv["cuoi"]["ky"]) == 3)
    kiem(f"khung Công văn 0 lỗi ra_the_thuc ({tt_cv['loi']})", not tt_cv["loi"] and "./." in vb_cv)

    de_tb = {
        "loaiVanBan": "Thông báo",
        "coQuan": "Sở Tài chính tỉnh Nghệ An",
        "soKyHieu": "45/TB-STC",
        "ngay": "08/02/2026",
        "diaDanh": "Nghệ An",
        "trichYeu": "Về lịch tiếp công dân định kỳ tháng 02 năm 2026.",
        "noiDungChinh": "Sở Tài chính tỉnh Nghệ An thông báo lịch tiếp công dân ngày 15/02/2026 và ngày 25/02/2026 tại trụ sở cơ quan.",
        "noiNhan": ["Lãnh đạo Sở", "Các phòng chuyên môn"],
        "donViLuu": "VP",
        "chucVuKy": ["GIÁM ĐỐC"],
        "nguoiKy": "Nguyễn Ánh Tuyết",
    }
    than_tb = {
        "mo_dau": "Sở Tài chính tỉnh Nghệ An thông báo lịch tiếp công dân định kỳ như sau:",
        "muc": ["Tiếp công dân vào ngày 15/02/2026 và ngày 25/02/2026 tại trụ sở cơ quan."],
        "ket": "Sở Tài chính tỉnh Nghệ An thông báo để các đơn vị biết và phối hợp.",
    }
    vb_tb = khung.dung_van_ban(de_tb, than_tb)
    cay_tb = khoi.dung(vb_tb, "Thông báo")
    ok_tb, info_tb = _kiem_docx(vb_tb, "Thông báo")
    tt_tb = loi.ra_the_thuc(vb_tb, "45/TB-STC", "Thông báo")
    kiem(f"khung Thông báo hợp lệ DOCX + khoi ({info_tb})", ok_tb and any(b["vai"] == "ten_loai" and b["chu"] == "THÔNG BÁO" for b in cay_tb["khoi"]) and any(b["vai"] == "trich_yeu" for b in cay_tb["khoi"]))
    kiem(f"khung Thông báo giữ được tên người ký có dấu Á ở đầu chữ ({cay_tb['cuoi']['hoTen'] if cay_tb['cuoi'] else None})", cay_tb["cuoi"] is not None and cay_tb["cuoi"]["hoTen"] is not None and cay_tb["cuoi"]["hoTen"]["chu"] == "Nguyễn Ánh Tuyết")
    kiem(f"khung Thông báo ngày 08/02/2026 có số 0 cho cả ngày và tháng 2 ({tt_tb['loi']})", "ngày 08 tháng 02 năm 2026" in vb_tb and not tt_tb["loi"])

    de_qd = {
        "loaiVanBan": "Quyết định (cá biệt)",
        "coQuan": "Ủy ban nhân dân tỉnh Bắc Ninh",
        "soKyHieu": "102/QĐ-UBND",
        "ngay": "14/05/2026",
        "diaDanh": "Bắc Ninh",
        "trichYeu": "Về việc thành lập Tổ công tác chuyển đổi số năm 2026",
        "canCu": [
            "Luật Tổ chức chính quyền địa phương ngày 16 tháng 6 năm 2025",
            "Theo đề nghị của Giám đốc Sở Khoa học và Công nghệ",
        ],
        "noiDungChinh": "Thành lập Tổ công tác gồm 07 thành viên do Phó Chủ tịch UBND tỉnh làm Tổ trưởng, hoàn thành kế hoạch trước ngày 30/6/2026.",
        "noiNhan": [],
        "donViLuu": "",
        "chucVuKy": ["TM. ỦY BAN NHÂN DÂN", "CHỦ TỊCH"],
        "nguoiKy": "Trần Minh Quân",
    }
    than_qd = {
        "dieu": [
            "Thành lập Tổ công tác chuyển đổi số gồm 07 thành viên do Phó Chủ tịch UBND tỉnh làm Tổ trưởng.",
            "Tổ công tác có trách nhiệm hoàn thành kế hoạch trước ngày 30/6/2026.",
            "Quyết định này có hiệu lực kể từ ngày ký. Thủ trưởng các cơ quan, đơn vị liên quan chịu trách nhiệm thi hành Quyết định này.",
        ],
    }
    vb_qd = khung.dung_van_ban(de_qd, than_qd)
    cay_qd = khoi.dung(vb_qd, "Quyết định (cá biệt)")
    ok_qd, info_qd = _kiem_docx(vb_qd, "Quyết định (cá biệt)")
    tt_qd = loi.ra_the_thuc(vb_qd, "102/QĐ-UBND", "Quyết định (cá biệt)")
    kiem(f"khung Quyết định hợp lệ DOCX + khoi ({info_qd})", ok_qd and any(b["vai"] == "ten_loai" and b["chu"] == "QUYẾT ĐỊNH" for b in cay_qd["khoi"]))
    kiem("khung Quyết định có can_cu, menh_lenh QUYẾT ĐỊNH:, 3 Điều, Như Điều cuối;, Lưu: VT.",
         sum(1 for b in cay_qd["khoi"] if b["vai"] == "can_cu") == 2
         and any(b["vai"] == "menh_lenh" for b in cay_qd["khoi"])
         and sum(1 for b in cay_qd["khoi"] if b["vai"] == "dieu") == 3
         and "Căn cứ Luật Tổ chức" in vb_qd
         and "Theo đề nghị của Giám đốc" in vb_qd
         and "- Như Điều cuối;" in vb_qd
         and "- Lưu: VT." in vb_qd)
    kiem(f"khung Quyết định 0 lỗi ra_the_thuc ({tt_qd['loi']})", not tt_qd["loi"] and "./." in vb_qd)

    de_cd = {
        "loaiVanBan": "Công điện",
        "coQuan": "Ủy ban nhân dân tỉnh Khánh Hòa",
        "soKyHieu": "05/CĐ-UBND",
        "ngay": "18/10/2026",
        "diaDanh": "Khánh Hòa",
        "trichYeu": "Về việc chủ động ứng phó mưa lớn diện rộng",
        "kinhGui": [
            "Chủ tịch Ủy ban nhân dân các xã, phường",
            "Giám đốc Sở Nông nghiệp và Môi trường",
        ],
        "noiDungChinh": "Yêu cầu trực ban 24/24 giờ từ 18/10/2026 đến 22/10/2026, di dời 120 hộ dân vùng nguy cơ sạt lở và báo cáo trước 16 giờ hằng ngày.",
        "noiNhan": [],
        "donViLuu": "NN",
        "chucVuKy": ["CHỦ TỊCH"],
        "nguoiKy": "Lê Quốc Bảo",
    }
    than_cd = {
        "mo_dau": "Trước diễn biến mưa lớn diện rộng, Chủ tịch Ủy ban nhân dân tỉnh Khánh Hòa điện:",
        "muc": [
            "Tổ chức trực ban 24/24 giờ từ ngày 18/10/2026 đến ngày 22/10/2026.",
            "Khẩn trương di dời 120 hộ dân tại vùng nguy cơ sạt lở đến nơi an toàn.",
        ],
        "ket": "Báo cáo tình hình về UBND tỉnh trước 16 giờ hằng ngày.",
    }
    vb_cd = khung.dung_van_ban(de_cd, than_cd)
    cay_cd = khoi.dung(vb_cd, "Công điện")
    ok_cd, info_cd = _kiem_docx(vb_cd, "Công điện")
    tt_cd = loi.ra_the_thuc(vb_cd, "05/CĐ-UBND", "Công điện")
    kiem(f"khung Công điện hợp lệ DOCX + khoi ({info_cd})", ok_cd and any(b["vai"] == "dien" and len(b["muc"]) == 2 for b in cay_cd["khoi"]))
    kiem(f"khung Công điện 0 lỗi ra_the_thuc ({tt_cd['loi']})", not tt_cd["loi"] and "./." in vb_cd)

    # ------------------------------------------------------------------
    # 2. Kiểm than.py: json_schema, doc_json_do (JSON dở), chọn LoRA
    # ------------------------------------------------------------------
    s_cv = than.json_schema_cho_loai("Công văn")
    s_qd = than.json_schema_cho_loai("Quyết định (cá biệt)")
    kiem("json_schema Công văn có mo_dau, muc (1..8), ket", set(s_cv["required"]) == {"mo_dau", "muc", "ket"} and s_cv["properties"]["muc"]["minItems"] == 1 and s_cv["properties"]["muc"]["maxItems"] == 8)
    kiem("json_schema Quyết định có dieu (2..6)", set(s_qd["required"]) == {"dieu"} and s_qd["properties"]["dieu"]["minItems"] == 2 and s_qd["properties"]["dieu"]["maxItems"] == 6)

    do_1 = than.doc_json_do('{"mo_dau": "Thực hiện chỉ đạo", "muc": ["Giao Sở KH&CN', "Công văn")
    kiem(f"doc_json_do đọc JSON dở đang stream an toàn ({do_1})", do_1.get("mo_dau") == "Thực hiện chỉ đạo" and do_1.get("muc") == ["Giao Sở KH&CN"])
    do_2 = than.doc_json_do('{"dieu": ["Thành lập tổ công tác.", "Quyết định có hiệu', "Quyết định (cá biệt)")
    kiem(f"doc_json_do Quyết định đọc được 2 điều dở ({do_2})", len(do_2.get("dieu") or []) == 2 and do_2["dieu"][0] == "Thành lập tổ công tác.")
    do_3 = than.doc_json_do('{"mo_dau": "Có \\"ngoặc\\" và \\n xuống dòng', "Công văn")
    kiem(f"doc_json_do xử lý escape trong chuỗi dở ({do_3})", 'Có "ngoặc"' in (do_3.get("mo_dau") or ""))

    # ------------------------------------------------------------------
    # 3. Kiểm kiểm thân: chuẩn hoá số/ngày + văn bản lỗi mục 1 thiết kế
    # ------------------------------------------------------------------
    # 3a. Chuẩn hoá 05/3 == 5 tháng 3, 03 == 3 -> KHÔNG báo lỗi oan
    than_chuan_hoa = {
        "mo_dau": "Triển khai tập huấn ứng dụng trí tuệ nhân tạo:",
        "muc": [
            "Giao Sở Khoa học và Công nghệ chủ trì, tổ chức 3 lớp tập huấn cho 150 cán bộ, công chức trước ngày 31 tháng 3 năm 2027.",
            "Các sở, ban, ngành và UBND các xã, phường cử người phụ trách, gửi danh sách về Sở Khoa học và Công nghệ trước ngày 15 tháng 1 năm 2027.",
            "Không đưa văn bản mật và dữ liệu cá nhân vào công cụ AI trực tuyến.",
        ],
        "ket": "Báo cáo kết quả về UBND tỉnh trước ngày 30 tháng 6 năm 2027.",
    }
    kq_chuan = than.kiem_than(de_cv, than_chuan_hoa)
    ma_chuan = [x["ma"] for x in kq_chuan]
    kiem(f"chuẩn hoá 03==3 và 15/01/2027==15 tháng 1 năm 2027 không báo lỗi thân, chỉ báo ky.thieu_ten ({ma_chuan})", ma_chuan == ["kiem.ky.thieu_ten"])

    # 3b. Văn bản lỗi mục 1 thiết kế (lượt 1): tiêu đề hoa, tên Nguyễn Hữu Thanh, hạn 10/01/2027, Công điện số …/CT-TTg, mục 3 và 4 trùng ý
    de_muc1_luot1 = {
        **de_cv,
        "noiDungChinh": "Triển khai tập huấn ứng dụng trí tuệ nhân tạo cho cán bộ, công chức trên địa bàn tỉnh Lâm Đồng.",
        "nguoiKy": "Trần Văn Bình",
    }
    than_loi_muc1_l1 = {
        "mo_dau": "CÔNG VĂN CHỈ ĐẠO TRIỂN KHAI\nKẾ HOẠCH HÀNH ĐỘNG",
        "muc": [
            "Giao ông Nguyễn Hữu Thanh chủ trì xây dựng báo cáo gửi trước ngày 10/01/2027.",
            "Thực hiện nghiêm Công điện số …/CT-TTg của Thủ tướng Chính phủ.",
            "Các cơ quan, đơn vị đẩy mạnh ứng dụng trí tuệ nhân tạo trong giải quyết công việc hành chính hằng ngày.",
            "Các cơ quan, đơn vị đẩy mạnh ứng dụng trí tuệ nhân tạo trong giải quyết công việc hành chính hằng ngày tại đơn vị.",
        ],
        "ket": "Đề nghị [Họ và tên] nghiêm túc thực hiện.",
    }
    kq_l1 = than.kiem_than(de_muc1_luot1, than_loi_muc1_l1)
    ma_l1 = {x["ma"] for x in kq_l1}
    kiem(
        f"bắt đủ lỗi mục 1 lượt 1 (tu_them, trung_y, dong_la) ({sorted(ma_l1)})",
        {"kiem.than.tu_them", "kiem.than.trung_y", "kiem.than.dong_la"}.issubset(ma_l1),
    )

    # 3c. Văn bản lỗi mục 1 thiết kế (lượt 2): mất toàn bộ số và hạn (03, 150, 31/3/2027, 15/01/2027, 30/6/2027), bịa Ban Thường vụ Tỉnh ủy và Bộ Tư pháp
    than_loi_muc1_l2 = {
        "mo_dau": "Thực hiện chỉ đạo của Ban Thường vụ Tỉnh ủy và hướng dẫn của Bộ Tư pháp theo Văn bản số 99/BTP-PL:",
        "muc": [
            "Giao Sở Khoa học và Công nghệ chủ trì tổ chức tập huấn cho cán bộ, công chức.",
            "Các đơn vị phối hợp thực hiện tốt nhiệm vụ được giao.",
        ],
        "ket": "Đề nghị các cơ quan tổ chức thực hiện.",
    }
    kq_l2 = than.kiem_than(de_cv, than_loi_muc1_l2)
    ma_l2 = {x["ma"] for x in kq_l2}
    kiem(
        f"bắt đủ lỗi mục 1 lượt 2 (tu_them, bo_sot, ky.thieu_ten) ({sorted(ma_l2)})",
        {"kiem.than.tu_them", "kiem.than.bo_sot", "kiem.ky.thieu_ten"}.issubset(ma_l2),
    )

    # 3d. Ký tự lạ (chữ Hán) bị bắt bởi dong_la
    than_ky_tu_la = {
        "mo_dau": "Ủy ban nhân dân tỉnh yêu cầu triển khai:",
        "muc": [
            "Giao Sở Khoa học và Công nghệ chủ trì, tổ chức 03 lớp tập huấn cho 150 cán bộ, công chức trước ngày 31/3/2027 通知.",
            "Các sở, ban, ngành và UBND các xã, phường cử người phụ trách, gửi danh sách về Sở Khoa học và Công nghệ trước ngày 15/01/2027.",
            "Không đưa văn bản mật và dữ liệu cá nhân vào công cụ AI trực tuyến.",
        ],
        "ket": "Báo cáo kết quả về UBND tỉnh trước ngày 30/6/2027.",
    }
    ma_la = {x["ma"] for x in than.kiem_than(de_cv, than_ky_tu_la)}
    kiem(f"bắt ký tự lạ (chữ Hán) bằng kiem.than.dong_la ({sorted(ma_la)})", "kiem.than.dong_la" in ma_la)

    # ------------------------------------------------------------------
    # 4. Kiểm luồng sinh lại đúng 1 lần, bỏ mục trùng, và chuyển nguyen_van
    # ------------------------------------------------------------------
    # 4a. Lần 1 lỗi -> sinh lại đúng 1 lần -> lần 2 sạch -> mo_hinh, so_lan_sinh=2
    goi_dem = []

    def sinh_gia_sua_duoc(prompt, schema, lora_scale, tien_do=None):
        goi_dem.append((prompt, schema, lora_scale))
        if len(goi_dem) == 1:
            return json.dumps(than_loi_muc1_l2, ensure_ascii=False), {"giay_chu_dau": 0.1, "giay_xong": 0.5}
        return json.dumps(than_chuan_hoa, ensure_ascii=False), {"giay_chu_dau": 0.1, "giay_xong": 0.4}

    kq_retry = than.soan_theo_khung(de_cv, sinh_gia_sua_duoc, lora_scale=0.0)
    kiem(
        f"lần 1 lỗi -> sinh lại đúng 1 lần kèm danh sách lỗi -> mo_hinh (lan={kq_retry['soLanSinh']}, cach={kq_retry['cachViet']})",
        kq_retry["soLanSinh"] == 2
        and kq_retry["cachViet"] == "mo_hinh"
        and goi_dem[0][2] == 0.0
        and ("kiem.than.tu_them" in goi_dem[1][0] or "Ban Thường vụ Tỉnh ủy" in goi_dem[1][0]),
    )

    # 4b. Cả 2 lần vẫn lỗi -> chuyển nguyen_van, đủ thể thức, 0 lỗi DOCX
    goi_dem.clear()

    def sinh_gia_luon_loi(prompt, schema, lora_scale, tien_do=None):
        goi_dem.append(lora_scale)
        return json.dumps(than_loi_muc1_l2, ensure_ascii=False), {"giay_chu_dau": 0.1, "giay_xong": 0.3}

    kq_nv = than.soan_theo_khung(de_cv, sinh_gia_luon_loi, lora_scale=1.0)
    ok_nv_docx, info_nv = _kiem_docx(kq_nv["vanBan"], "Công văn")
    kiem(
        f"cả 2 lần lỗi -> chuyển nguyen_van, đúng 2 lần gọi, khớp DOCX ({kq_nv['cachViet']}, lan={kq_nv['soLanSinh']}, {info_nv})",
        kq_nv["soLanSinh"] == 2 and kq_nv["cachViet"] == "nguyen_van" and ok_nv_docx and "150" in kq_nv["vanBan"] and "31/3/2027" in kq_nv["vanBan"],
    )

    # 4c. Lần 2 chỉ còn trung_y -> bỏ mục sau, vẫn giữ mo_hinh
    than_chi_trung = {
        "mo_dau": "Ủy ban nhân dân tỉnh Lâm Đồng triển khai tập huấn AI:",
        "muc": [
            "Giao Sở Khoa học và Công nghệ chủ trì, tổ chức 03 lớp tập huấn cho 150 cán bộ, công chức trước ngày 31/3/2027.",
            "Các sở, ban, ngành và UBND các xã, phường cử người phụ trách, gửi danh sách về Sở Khoa học và Công nghệ trước ngày 15/01/2027.",
            "Không đưa văn bản mật và dữ liệu cá nhân vào công cụ AI trực tuyến.",
            "Không đưa văn bản mật và dữ liệu cá nhân vào công cụ AI trực tuyến hiện nay.",
        ],
        "ket": "Báo cáo kết quả về UBND tỉnh trước ngày 30/6/2027.",
    }
    kq_trung = than.soan_theo_khung(de_cv, lambda p, s, l, tien_do=None: (json.dumps(than_chi_trung, ensure_ascii=False), {"giay_chu_dau": 0.1, "giay_xong": 0.2}), lora_scale=0.0)
    kiem(
        f"chỉ còn trung_y sau sinh lại -> bỏ mục sau, giữ mo_hinh ({kq_trung['cachViet']}, n_muc={len(kq_trung['than']['muc'])})",
        kq_trung["cachViet"] == "mo_hinh" and len(kq_trung["than"]["muc"]) == 3 and "hiện nay" not in kq_trung["vanBan"],
    )

    print("TONG KET thu_khung_than:", "DAT" if loi_dem == 0 else f"HONG ({loi_dem})")
    return 1 if loi_dem else 0


if __name__ == "__main__":
    raise SystemExit(main())
