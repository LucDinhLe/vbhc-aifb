"""Bài thử trước đỏ sau xanh cho toàn bộ mục 8 (điểm 1..9, gồm xuat_docx.py) — Phiếu S19.

Dùng trực tiếp các bài lỗi lượt 18 làm ca kiểm:
  lora-tat: 03, 14, 15, 19, 20
  lora-bat: 13, 17, 19

Chạy bằng Python của bộ cài với cờ -I -S -B -X utf8:
  python -I -S -B -X utf8 aifb/thu/thu_s19.py
"""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import shutil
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
import khung
import kiem_lai
import ma
import may_llama
import than
import worker
import xuat_docx

DIEU_THI_HANH_MAC_DINH = (
    "Quyết định này có hiệu lực kể từ ngày ký. "
    "Thủ trưởng các cơ quan, đơn vị có liên quan chịu trách nhiệm thi hành Quyết định này."
)


def main() -> int:
    loi_dem = 0

    def kiem(ten: str, dk: bool):
        nonlocal loi_dem
        print(("ĐẠT " if dk else "HỎNG") + " " + ten)
        if not dk:
            loi_dem += 1

    de24 = json.loads((GOC / "aifb" / "thu" / "de-24.json").read_text(encoding="utf-8"))
    de_theo_so = {d["so"]: d for d in de24}

    # ------------------------------------------------------------------
    # Điểm 1: Tắt bộ tinh chỉnh (scale 0) khi soạn; lệnh trích giữ nguyên
    # ------------------------------------------------------------------
    goc_tam = Path(tempfile.mkdtemp(prefix="vbhc_thu_s19_"))
    try:
        goi = goc_tam / "goi"
        tam = goc_tam / "tam"
        goi.mkdir()
        tam.mkdir()
        w = worker.WorkerVBHC(goi, tam, GOC, loi, may_llama, kiem_lai, khoi, ma, xuat_docx, lora_mac_dinh=1.0)
        da_gui: list[dict] = []
        w._gui = lambda td: da_gui.append(td)
        w.quan_ly_llama.dang_chay = lambda: True

        lora_da_goi: list[float | None] = []

        def fake_sinh_json(he, de, schema, *, max_tokens=1600, lora_scale=None, tien_do=None):
            lora_da_goi.append(lora_scale)
            return json.dumps({
                "muc": [
                    "Giao Sở Xây dựng chủ trì kiểm tra, nạo vét 04 tuyến thoát nước chính trước ngày 15/04/2027 với tổng kinh phí dự kiến 3,5 tỷ đồng.",
                    "Sở Nông nghiệp và Môi trường phối hợp giám sát việc thu gom, vận chuyển bùn thải đúng nơi quy định.",
                    "Hai cơ quan tổng hợp kết quả, báo cáo UBND thành phố Đà Nẵng trước ngày 30/04/2027.",
                ]
            }, ensure_ascii=False), {"giay_chu_dau": 0.1, "giay_xong": 0.2}

        w.may.sinh_json = fake_sinh_json
        de03 = dict(de_theo_so[3])
        w._xu_ly_soan({
            "giaoThuc": 2,
            "loai": "soan",
            "jobId": "s19-d1",
            "lora": 1.0,  # cố tình truyền 1.0 để kiểm worker vẫn ép scale 0.0 khi soạn
            **de03,
        })
        kiem(
            f"Điểm 1: soan luôn tắt LoRA (scale=0.0) dù yêu cầu truyền lora=1.0 ({lora_da_goi})",
            bool(lora_da_goi) and all(x == 0.0 for x in lora_da_goi),
        )

        # Kiểm lệnh trich giữ nguyên (không gửi lora scale=0.0)
        trich_req: list[dict] = []

        class _PhienGia:
            status = 200
            def __init__(self):
                self._dong = [
                    b'data: {"content":"{\\"so_ky_hieu\\":\\"12/UBND-TH\\",\\"ngay_ban_hanh\\":\\"2027-01-10\\",\\"loai_van_ban\\":\\"C\\u00f4ng v\\u0103n\\",\\"trich_yeu\\":\\"V/v th\\u1eed\\"}","stop":true}\n\n',
                    b"",
                ]
            def doc_dong(self, **kw):
                return self._dong.pop(0) if self._dong else b""
            def dong(self):
                pass

        goc_mo = w.may._mo
        def fake_mo(duong, than_req=None, han_tieu_de=None):
            trich_req.append(than_req or {})
            return _PhienGia()
        w.may._mo = fake_mo
        try:
            w.may.trich_thong_tin("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nSố: 12/UBND-TH\nV/v thử")
        finally:
            w.may._mo = goc_mo
        kiem(
            f"Điểm 1: trich giữ nguyên cấu hình mặc định (không tắt LoRA: {trich_req[-1].get('lora') if trich_req else 'none'})",
            bool(trich_req) and "lora" not in trich_req[-1],
        )

        # ------------------------------------------------------------------
        # Điểm 2: Mã viết câu mở đầu; mô hình chỉ trả {"muc": [1..8]}, bỏ mo_dau và ket;
        #         nguyen_van dùng cùng câu mở đầu (ca lora-tat 03, 19, 20)
        # ------------------------------------------------------------------
        for loai_m in ("Công văn", "Thông báo", "Công điện"):
            sc = than.json_schema_cho_loai(loai_m)
            kiem(
                f"Điểm 2: json_schema {loai_m} chỉ có 'muc' (1..8), không có mo_dau/ket ({sorted(sc['properties'].keys())})",
                set(sc["properties"].keys()) == {"muc"}
                and sc["required"] == ["muc"]
                and sc["properties"]["muc"]["minItems"] == 1
                and sc["properties"]["muc"]["maxItems"] == 8,
            )

        vb_03 = khung.dung_van_ban(de_theo_so[3], {"muc": ["Giao Sở Xây dựng chủ trì kiểm tra."]})
        mo_03_dung = "Về việc kiểm tra, nạo vét hệ thống thoát nước đô thị năm 2027, Ủy ban nhân dân thành phố Đà Nẵng có ý kiến như sau:"
        kiem(f"Điểm 2 (ca lora-tat/03): Công văn có đúng câu mở đầu do mã viết", mo_03_dung in vb_03)

        vb_07 = khung.dung_van_ban(de_theo_so[7], {"muc": ["Tổ chức tiếp công dân định kỳ."]})
        kiem(
            "Điểm 2: Thông báo có đúng câu mở đầu '<Cơ quan> thông báo như sau:'",
            "Ủy ban nhân dân tỉnh Khánh Hòa thông báo như sau:" in vb_07,
        )

        vb_19 = khung.dung_van_ban(de_theo_so[19], {"muc": ["Tổ chức kiểm đếm tàu thuyền."]})
        vb_20 = khung.dung_van_ban(de_theo_so[20], {"muc": ["Hướng dẫn các trường học chủ động cho học sinh nghỉ học."]})
        kiem(
            "Điểm 2 (ca lora-tat/19, 20): Công điện có đúng câu mở đầu '<Chủ thể ban hành> yêu cầu:'",
            "Chủ tịch Ủy ban nhân dân tỉnh Quảng Ngãi yêu cầu:" in vb_19
            and "Chủ tịch Ủy ban nhân dân tỉnh Lào Cai yêu cầu:" in vb_20,
        )

        than_nv_03 = than.dung_than_nguyen_van(de_theo_so[3])
        vb_nv_03 = khung.dung_van_ban(de_theo_so[3], than_nv_03)
        vb_nv_19 = khung.dung_van_ban(de_theo_so[19], than.dung_than_nguyen_van(de_theo_so[19]))
        kiem(
            "Điểm 2: đường nguyen_van dùng cùng câu mở đầu",
            mo_03_dung in vb_nv_03 and "Chủ tịch Ủy ban nhân dân tỉnh Quảng Ngãi yêu cầu:" in vb_nv_19,
        )

        # ------------------------------------------------------------------
        # Điểm 3: Quyết định {"dieu": [1..6]}, trường bắt buộc dieuThiHanh (<= 1000 ký tự) làm điều cuối
        # ------------------------------------------------------------------
        sc_qd = than.json_schema_cho_loai("Quyết định (cá biệt)")
        kiem(
            f"Điểm 3: json_schema Quyết định là dieu 1..6 ({sc_qd['properties']['dieu']})",
            set(sc_qd["properties"].keys()) == {"dieu"}
            and sc_qd["properties"]["dieu"]["minItems"] == 1
            and sc_qd["properties"]["dieu"]["maxItems"] == 6,
        )
        kiem(
            "Điểm 3: doc_json_day_du chấp nhận Quyết định có 1 điều nội dung",
            than.doc_json_day_du('{"dieu": ["Thành lập Tổ kiểm tra cải cách hành chính năm 2027."]}', "Quyết định (cá biệt)") is not None,
        )

        de13 = {**de_theo_so[13], "dieuThiHanh": DIEU_THI_HANH_MAC_DINH}
        vb_13 = khung.dung_van_ban(de13, {"dieu": [
            "Thành lập Tổ kiểm tra cải cách hành chính tỉnh Phú Thọ năm 2027 gồm 05 thành viên, do Phó Giám đốc Sở Nội vụ làm Tổ trưởng.",
            "Tổ kiểm tra thực hiện nhiệm vụ kiểm tra công vụ tại các cơ quan chuyên môn và tự giải thể sau ngày 30/11/2027.",
        ]})
        kiem(
            "Điểm 3: Quyết định ghép dieuThiHanh thành Điều cuối (Điều 3.)",
            f"Điều 3. {DIEU_THI_HANH_MAC_DINH[:-1]}./." in vb_13,
        )

        # Worker từ chối Quyết định thiếu dieuThiHanh hoặc > 1000 ký tự
        da_gui.clear()
        de13_thieu = {k: v for k, v in de_theo_so[13].items() if k != "dieuThiHanh"}
        w._xu_ly_soan({"giaoThuc": 2, "loai": "soan", "jobId": "s19-d3-thieu", **de13_thieu})
        kiem(
            f"Điểm 3: worker từ chối Quyết định thiếu dieuThiHanh ({da_gui})",
            bool(da_gui) and da_gui[-1].get("loai") == "tu_choi" and da_gui[-1].get("ma") == "tu_choi.thieu_truong" and da_gui[-1].get("thamSo", {}).get("truong") == "dieuThiHanh",
        )
        da_gui.clear()
        w._xu_ly_soan({"giaoThuc": 2, "loai": "soan", "jobId": "s19-d3-dai", **de13_thieu, "dieuThiHanh": "A" * 1001})
        kiem(
            f"Điểm 3: worker từ chối dieuThiHanh > 1000 ký tự ({da_gui})",
            bool(da_gui) and da_gui[-1].get("loai") == "tu_choi" and da_gui[-1].get("ma") == "tu_choi.dieu_thi_hanh_qua_dai",
        )

        # ------------------------------------------------------------------
        # Điểm 4: "Như Điều cuối" luôn đổi thành số thật (kể cả khi người dùng nhập)
        # ------------------------------------------------------------------
        de14 = {**de_theo_so[14], "dieuThiHanh": DIEU_THI_HANH_MAC_DINH}
        vb_14 = khung.dung_van_ban(de14, {"dieu": [
            "Phê duyệt danh sách 12 hộ gia đình có hoàn cảnh khó khăn được hỗ trợ sửa chữa nhà ở đợt 1 năm 2027 với mức hỗ trợ 40 triệu đồng mỗi hộ.",
            "Tổng kinh phí thực hiện là 480 triệu đồng từ nguồn ngân sách tỉnh.",
            "Giao Sở Tài chính phối hợp UBND các xã, phường tổ chức giải ngân đúng đối tượng trước ngày 30/04/2027.",
        ]})
        kiem(
            "Điểm 4 (ca lora-tat/14): người dùng nhập 'Như Điều cuối' được đổi thành '- Như Điều 4;'",
            "- Như Điều 4;" in vb_14 and "Như Điều cuối" not in vb_14,
        )
        kiem(
            "Điểm 4 (ca lora-bat/13): noiNhan trống của Quyết định 3 điều tự đổi thành '- Như Điều 3;'",
            "- Như Điều 3;" in vb_13 and "Như Điều cuối" not in vb_13,
        )

        # ------------------------------------------------------------------
        # Điểm 5: kiem.than.tu_them bắt Điều/khoản/điểm ngoài đầu vào (trừ Điều nội bộ không kèm tên VB),
        #         bắt Luật/Nghị định/Thông tư/Nghị quyết/Quyết định số ngoài đầu vào, và độ phủ từ < 0,5
        # ------------------------------------------------------------------
        # Ca lora-tat/15: Điều 3 có "Điều 11 Luật Thi đua, khen thưởng...", Điều 4 lời khen ngợi/dặn dò (độ phủ < 0,5), Điều 5-6 hiệu lực/thi hành
        de15 = {**de_theo_so[15], "dieuThiHanh": DIEU_THI_HANH_MAC_DINH}
        ma_15_d3 = {x["ma"] for x in than.kiem_than(de15, {"dieu": [
            "Tặng Bằng khen của Chủ tịch UBND tỉnh Gia Lai cho 08 tập thể và 15 cá nhân có thành tích xuất sắc trong công tác phòng cháy, chữa cháy rừng năm 2026.",
            "Mức tiền thưởng kèm theo là 2 triệu đồng cho mỗi tập thể và 1 triệu đồng cho mỗi cá nhân, trích từ Quỹ Thi đua, khen thưởng tỉnh.",
            "Việc tặng Bằng khen được thực hiện theo quy định tại Điều 11 Luật Thi đua, khen thưởng ngày 15 tháng 6 năm 2022.",
        ]})}
        kiem(f"Điểm 5 (ca lora-tat/15 Điều 3): bắt Điều 11 Luật Thi đua... bằng kiem.than.tu_them ({sorted(ma_15_d3)})", "kiem.than.tu_them" in ma_15_d3)

        ma_15_d4 = {x["ma"] for x in than.kiem_than(de15, {"dieu": [
            "Tặng Bằng khen của Chủ tịch UBND tỉnh Gia Lai cho 08 tập thể và 15 cá nhân có thành tích xuất sắc trong công tác phòng cháy, chữa cháy rừng năm 2026.",
            "Mức tiền thưởng kèm theo là 2 triệu đồng cho mỗi tập thể và 1 triệu đồng cho mỗi cá nhân, trích từ Quỹ Thi đua, khen thưởng tỉnh.",
            "Các tập thể, cá nhân được tặng Bằng khen có trách nhiệm chấp hành nghiêm các quy định của pháp luật, tiếp tục phát huy thành tích, đóng góp vào sự nghiệp phòng cháy, chữa cháy rừng.",
        ]})}
        kiem(f"Điểm 5 (ca lora-tat/15 Điều 4): bắt điều khen ngợi/dặn dò độ phủ < 0,5 bằng kiem.than.tu_them ({sorted(ma_15_d4)})", "kiem.than.tu_them" in ma_15_d4)

        # Ca lora-bat/13: Điều 3 tự bịa "khoản 1 Điều 18 Luật Ban hành văn bản quy phạm pháp luật năm 2025"
        ma_13_lb = {x["ma"] for x in than.kiem_than(de13, {"dieu": [
            "Ủy ban nhân dân tỉnh Phú Thọ quyết định thành lập Tổ kiểm tra cải cách hành chính năm 2027 gồm 05 thành viên, do Phó Giám đốc Sở Nội vụ làm Tổ trưởng.",
            "Tổ kiểm tra có nhiệm vụ kiểm tra công vụ tại các cơ quan chuyên môn; tự giải thể sau ngày 30/11/2027.",
            "Thủ trưởng các cơ quan, đơn vị liên quan có trách nhiệm thực hiện quyết định này theo quy định tại khoản 1 Điều 18 Luật Ban hành văn bản quy phạm pháp luật năm 2025.",
        ]})}
        kiem(f"Điểm 5 (ca lora-bat/13 Điều 3): bắt khoản 1 Điều 18 Luật Ban hành... bằng kiem.than.tu_them ({sorted(ma_13_lb)})", "kiem.than.tu_them" in ma_13_lb)

        # Ca lora-bat/17: Điều 3 nhận xét chủ quan (độ phủ < 0,5), Điều 5 "khoản 1 Điều 38 Luật Cán bộ, công chức năm 2019"
        de17 = {**de_theo_so[17], "dieuThiHanh": DIEU_THI_HANH_MAC_DINH}
        ma_17_d3 = {x["ma"] for x in than.kiem_than(de17, {"dieu": [
            "Điều động bà Lê Thị Lan, chuyên viên Phòng Quản lý ngân sách, đến nhận công tác tại Phòng Quản lý giá thuộc Sở Tài chính tỉnh Ninh Bình kể từ ngày 01/02/2027.",
            "Lương và các khoản phụ cấp của bà Lê Thị Lan được giữ nguyên theo quy định hiện hành.",
            "Bà Lê Thị Lan có chuyên môn, nghiệp vụ phù hợp với vị trí được điều động; hoàn thành tốt nhiệm vụ được giao tại đơn vị hiện đang công tác; không vi phạm kỷ luật, pháp luật trong thời gian công tác.",
        ]})}
        kiem(f"Điểm 5 (ca lora-bat/17 Điều 3): bắt điều nhận xét độ phủ < 0,5 bằng kiem.than.tu_them ({sorted(ma_17_d3)})", "kiem.than.tu_them" in ma_17_d3)

        ma_17_d5 = {x["ma"] for x in than.kiem_than(de17, {"dieu": [
            "Điều động bà Lê Thị Lan, chuyên viên Phòng Quản lý ngân sách, đến nhận công tác tại Phòng Quản lý giá thuộc Sở Tài chính tỉnh Ninh Bình kể từ ngày 01/02/2027.",
            "Lương và các khoản phụ cấp của bà Lê Thị Lan được giữ nguyên theo quy định hiện hành.",
            "Việc điều động bà Lê Thị Lan được thực hiện theo quy định tại khoản 1 Điều 38 Luật Cán bộ, công chức năm 2019.",
        ]})}
        kiem(f"Điểm 5 (ca lora-bat/17 Điều 5): bắt khoản 1 Điều 38 Luật Cán bộ... bằng kiem.than.tu_them ({sorted(ma_17_d5)})", "kiem.than.tu_them" in ma_17_d5)

        # Bắt Nghị định, Thông tư, Nghị quyết, Quyết định số, điểm a không có trong đầu vào
        ma_vb_la = {x["ma"] for x in than.kiem_than(de_theo_so[3], {"muc": [
            "Giao Sở Xây dựng chủ trì kiểm tra, nạo vét 04 tuyến thoát nước chính trước ngày 15/04/2027 với tổng kinh phí dự kiến 3,5 tỷ đồng theo Thông tư hướng dẫn và Luật Đất đai.",
            "Sở Nông nghiệp và Môi trường phối hợp giám sát việc thu gom, vận chuyển bùn thải đúng nơi quy định theo Nghị định của Chính phủ và Nghị quyết của tỉnh.",
            "Hai cơ quan tổng hợp kết quả, báo cáo UBND thành phố Đà Nẵng trước ngày 30/04/2027.",
        ]})}
        kiem(f"Điểm 5: bắt Thông tư, Luật Đất đai, Nghị định, Nghị quyết (không có số) ngoài đầu vào ({sorted(ma_vb_la)})", "kiem.than.tu_them" in ma_vb_la)

        # Bắt điều hiệu lực/trách nhiệm thi hành tự thêm trong Quyết định (ca lora-tat/14 Điều 6, lora-tat/15 Điều 5-6, lora-bat/17 Điều 6)
        ma_14_d6 = {x["ma"] for x in than.kiem_than(de14, {"dieu": [
            "Phê duyệt danh sách 12 hộ gia đình có hoàn cảnh khó khăn được hỗ trợ sửa chữa nhà ở đợt 1 năm 2027 với mức hỗ trợ 40 triệu đồng mỗi hộ.",
            "Tổng kinh phí thực hiện là 480 triệu đồng từ nguồn ngân sách tỉnh.",
            "Giao Sở Tài chính phối hợp UBND các xã, phường tổ chức giải ngân đúng đối tượng trước ngày 30/04/2027.",
            "Quyết định này có hiệu lực thi hành kể từ ngày 03/02/2027. Thủ trưởng các cơ quan, đơn vị liên quan chịu trách nhiệm thi hành quyết định này.",
        ]})}
        kiem(f"Điểm 3+5 (ca lora-tat/14 Điều 6): bắt điều hiệu lực/thi hành tự thêm bằng kiem.than.tu_them ({sorted(ma_14_d6)})", "kiem.than.tu_them" in ma_14_d6)

        # Ngoại lệ hợp lệ: tự dẫn "Điều 1 của Quyết định này" trong Quyết định 3 điều -> KHÔNG báo tu_them
        ma_tu_dan = {x["ma"] for x in than.kiem_than(de13, {"dieu": [
            "Thành lập Tổ kiểm tra cải cách hành chính tỉnh Phú Thọ năm 2027 gồm 05 thành viên, do Phó Giám đốc Sở Nội vụ làm Tổ trưởng.",
            "Tổ kiểm tra nêu tại Điều 1 của Quyết định này thực hiện nhiệm vụ kiểm tra công vụ tại các cơ quan chuyên môn và tự giải thể sau ngày 30/11/2027.",
        ]})}
        kiem(f"Điểm 5: cho phép tự dẫn 'Điều 1 của Quyết định này' (không kèm tên VB khác) ({sorted(ma_tu_dan)})", "kiem.than.tu_them" not in ma_tu_dan)

        # ------------------------------------------------------------------
        # Điểm 6: Mục diễn đạt lại mục khác hoặc nhắc lại trách nhiệm đã giao là trung_y
        # ------------------------------------------------------------------
        # Ca lora-tat/14: Điều 4 và Điều 5 nhắc lại trách nhiệm của Sở Tài chính và UBND các xã, phường đã giao ở Điều 3
        than_14_loi = {"dieu": [
            "Phê duyệt danh sách 12 hộ gia đình có hoàn cảnh khó khăn được hỗ trợ sửa chữa nhà ở đợt 1 năm 2027 với mức hỗ trợ 40 triệu đồng mỗi hộ.",
            "Tổng kinh phí thực hiện là 480 triệu đồng từ nguồn ngân sách tỉnh.",
            "Giao Sở Tài chính phối hợp UBND các xã, phường tổ chức giải ngân đúng đối tượng trước ngày 30/04/2027.",
            "Sở Tài chính chịu trách nhiệm theo dõi, kiểm tra việc thực hiện hỗ trợ sửa chữa nhà ở theo danh sách đã phê duyệt.",
            "UBND các xã, phường có trách nhiệm phối hợp với Sở Tài chính trong việc xác minh, kiểm tra và thực hiện giải ngân hỗ trợ cho các hộ gia đình được phê duyệt.",
        ]}
        ma_14_trung = {x["ma"] for x in than.kiem_than(de14, than_14_loi)}
        sau_bo_14 = than.bo_muc_trung("Quyết định (cá biệt)", than_14_loi, de14)
        kiem(
            f"Điểm 6 (ca lora-tat/14 Điều 4-5): bắt nhắc lại trách nhiệm đã giao và bo_muc_trung loại bỏ còn 3 điều ({sorted(ma_14_trung)}, len={len(sau_bo_14['dieu'])})",
            "kiem.than.trung_y" in ma_14_trung and len(sau_bo_14["dieu"]) == 3,
        )

        # Ca lora-bat/17 Điều 4: diễn đạt lại/bọc lại Điều 1 mà không thêm ý mới từ đầu vào
        than_17_d4 = {"dieu": [
            "Điều động bà Lê Thị Lan, chuyên viên Phòng Quản lý ngân sách, đến nhận công tác tại Phòng Quản lý giá thuộc Sở Tài chính tỉnh Ninh Bình kể từ ngày 01/02/2027.",
            "Lương và các khoản phụ cấp của bà Lê Thị Lan được giữ nguyên theo quy định hiện hành.",
            "Việc điều động bà Lê Thị Lan không làm ảnh hưởng đến công tác của Phòng Quản lý ngân sách.",
        ]}
        ma_17_d4 = {x["ma"] for x in than.kiem_than(de17, than_17_d4)}
        kiem(f"Điểm 6 (ca lora-bat/17 Điều 4): bắt điều diễn đạt lại ý cũ bằng kiem.than.trung_y ({sorted(ma_17_d4)})", "kiem.than.trung_y" in ma_17_d4)

        # Không bắt oan trên bài đúng (ca đề 11 hai kênh tiếp nhận khác nhau)
        ma_11_dung = {x["ma"] for x in than.kiem_than(de_theo_so[11], {"muc": [
            "Từ ngày 01/02/2027, Sở Công Thương tỉnh Tây Ninh tiếp nhận toàn bộ hồ sơ thủ tục hành chính trực tiếp tại Trung tâm Phục vụ hành chính công tỉnh.",
            "Sở Công Thương tỉnh Tây Ninh cũng tiếp nhận hồ sơ thủ tục hành chính trực tuyến trên Cổng dịch vụ công quốc gia.",
        ]})}
        kiem(f"Điểm 6: không báo trung_y oan khi mục sau có thông tin mới từ đầu vào ({sorted(ma_11_dung)})", "kiem.than.trung_y" not in ma_11_dung)

        # ------------------------------------------------------------------
        # Điểm 7: Chuẩn hoá trích yếu (bỏ V/v, Về việc, Về; hạ hoa đầu khi từ thứ 2 viết thường; giữ tên riêng)
        # ------------------------------------------------------------------
        ty_1 = khung.dung_van_ban({**de_theo_so[1], "trichYeu": "Triển khai tập huấn ứng dụng AI"}, {"muc": ["Nội dung."]})
        ty_3 = khung.dung_van_ban({**de_theo_so[3], "trichYeu": "Kiểm tra, nạo vét hệ thống thoát nước đô thị năm 2027"}, {"muc": ["Nội dung."]})
        ty_snv = khung.dung_van_ban({**de_theo_so[1], "trichYeu": "V/v Sở Nội vụ triển khai kiểm tra"}, {"muc": ["Nội dung."]})
        ty_hn = khung.dung_van_ban({**de_theo_so[1], "trichYeu": "Về việc Hà Nội tổ chức hội nghị"}, {"muc": ["Nội dung."]})
        ty_ve = khung.dung_van_ban({**de_theo_so[1], "trichYeu": "Về Triển khai kế hoạch năm 2027"}, {"muc": ["Nội dung."]})
        kiem("Điểm 7 (ca lora-tat/03): 'Triển khai...' và 'Kiểm tra...' hạ chữ đầu sau V/v", "V/v triển khai tập huấn ứng dụng AI" in ty_1 and "V/v kiểm tra, nạo vét hệ thống thoát nước đô thị năm 2027" in ty_3)
        kiem("Điểm 7: giữ nguyên tên riêng 'Sở Nội vụ', 'Hà Nội' sau V/v và Về việc", "V/v Sở Nội vụ triển khai kiểm tra" in ty_snv and "Về việc Sở Nội vụ triển khai kiểm tra," in ty_snv and "V/v Hà Nội tổ chức hội nghị" in ty_hn and "Về việc Hà Nội tổ chức hội nghị," in ty_hn)
        kiem("Điểm 7: bỏ tiền tố 'Về' ở đầu rồi hạ chữ hoa đầu", "V/v triển khai kế hoạch năm 2027" in ty_ve and "Về việc triển khai kế hoạch năm 2027," in ty_ve)

        # ------------------------------------------------------------------
        # Điểm 8: Không bao giờ in [Họ và tên] cả trên chữ lẫn trong tệp Word (.docx)
        # ------------------------------------------------------------------
        vb_17_rong_ky = khung.dung_van_ban(de17, {"dieu": [
            "Điều động bà Lê Thị Lan, chuyên viên Phòng Quản lý ngân sách, đến nhận công tác tại Phòng Quản lý giá thuộc Sở Tài chính tỉnh Ninh Bình kể từ ngày 01/02/2027.",
            "Lương và các khoản phụ cấp của bà Lê Thị Lan được giữ nguyên theo quy định hiện hành.",
        ]})
        ds_khoi_17 = khoi.khoi_docx(vb_17_rong_ky, "Quyết định (cá biệt)")
        docx_17 = xuat_docx.tao_khoi(ds_khoi_17, "Quyết định (cá biệt)")
        doc_xml_17 = zipfile.ZipFile(io.BytesIO(docx_17)).read("word/document.xml").decode("utf-8")
        kiem(
            "Điểm 8 (ca lora-bat/17): không có '[Họ và tên]' trong văn bản chữ và trong word/document.xml",
            "[Họ và tên]" not in vb_17_rong_ky and "[Họ và tên]" not in doc_xml_17 and "GIÁM ĐỐC" in doc_xml_17,
        )

        # ------------------------------------------------------------------
        # Điểm 9: Kết thúc đúng một ./., không thành ././. (ca lora-bat/19)
        # ------------------------------------------------------------------
        vb_19_cham = khung.dung_van_ban(de_theo_so[19], {"muc": [
            "Dự báo từ ngày 15/01/2027 đến ngày 18/01/2027 có gió mạnh trên vùng biển tỉnh Quảng Ngãi./.",
            "Các đơn vị báo cáo tình hình về UBND tỉnh trước 17 giờ hằng ngày././.",
        ]})
        vb_19_slash = khung.dung_van_ban(de_theo_so[19], {"muc": [
            "Các đơn vị báo cáo tình hình về UBND tỉnh trước 17 giờ hằng ngày./",
        ]})
        kiem(
            "Điểm 9 (ca lora-bat/19): không bao giờ ra '././.' và chỉ có đúng một './.' ở cuối thân",
            "././." not in vb_19_cham
            and vb_19_cham.count("./.") == 1
            and "17 giờ hằng ngày./." in vb_19_cham
            and "././." not in vb_19_slash
            and vb_19_slash.count("./.") == 1
            and "17 giờ hằng ngày./." in vb_19_slash,
        )
    finally:
        shutil.rmtree(goc_tam, ignore_errors=True)

    print("TONG KET thu_s19:", "DAT" if loi_dem == 0 else f"HONG ({loi_dem})")
    return 1 if loi_dem else 0


if __name__ == "__main__":
    raise SystemExit(main())
