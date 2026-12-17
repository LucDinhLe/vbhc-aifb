"""Bài thử đối chiếu aifb/khoi.py với ban_soan_thao/vb.js (Node) và kiểm DOCX nhiều trang.

Chạy bằng Python 3.14 với -I -S -X utf8:
  python -I -S -X utf8 aifb/thu/thu_khoi.py
"""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent.parent
for p in (GOC, GOC / "aifb", GOC / "ban_soan_thao", GOC / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import khoi
import xuat_docx


def nap_mau_bon_loai() -> list[dict]:
    """Lấy ít nhất 20 văn bản mẫu đủ 4 loại (5 bản mỗi loại) từ bộ đề m12/m3, cộng thêm toàn bộ tập m12 và bản nháp."""
    bon_loai = ("Công văn", "Thông báo", "Quyết định (cá biệt)", "Công điện")
    theo_loai: dict[str, list[dict]] = {l: [] for l in bon_loai}
    tat_ca: list[dict] = []

    for rel in ("m3/test_dap_an.jsonl", "m12/dap_an.jsonl"):
        p = GOC / rel
        if not p.is_file():
            continue
        for dong in p.read_text(encoding="utf-8").splitlines():
            if not dong.strip():
                continue
            d = json.loads(dong)
            if d.get("nhiem_vu") != "T1":
                continue
            a = d["dap_an"]
            loai = a.get("loai_van_ban", "")
            mau = {"id": f"{rel}:{d['id']}", "loai": loai, "chu": a["van_ban_tham_chieu"]}
            tat_ca.append(mau)
            if loai in theo_loai:
                theo_loai[loai].append(mau)

    for rel in ("ket_qua/m7b/p21_qwen3_8b_tinh_chinh_v6.jsonl", "ket_qua/m12/p20_v6_m11.jsonl"):
        p = GOC / rel
        if not p.is_file():
            continue
        for dong in p.read_text(encoding="utf-8").splitlines():
            if not dong.strip():
                continue
            d = json.loads(dong)
            tat_ca.append({"id": f"{rel}:{d['id']}", "loai": "", "chu": d["tra_loi"]})

    # Kiểm bảo đảm đủ >= 5 mẫu cho mỗi loại trong 4 loại hỗ trợ
    for l in bon_loai:
        if len(theo_loai[l]) < 5:
            raise RuntimeError(f"Thiếu mẫu cho loại {l}: chỉ có {len(theo_loai[l])}")

    return tat_ca


def kiem_docx_hop_le(docx_bytes: bytes, nhan: str) -> list[str]:
    loi = []
    try:
        with zipfile.ZipFile(io.BytesIO(docx_bytes), "r") as z:
            bad = z.testzip()
            if bad is not None:
                loi.append(f"{nhan}: zip hỏng ở {bad}")
            ten = set(z.namelist())
            bat_buoc = {
                "[Content_Types].xml",
                "_rels/.rels",
                "word/document.xml",
                "word/styles.xml",
                "word/header1.xml",
                "word/_rels/document.xml.rels",
            }
            thieu = bat_buoc - ten
            if thieu:
                loi.append(f"{nhan}: thiếu tệp trong docx: {sorted(thieu)}")
            for tep in ten:
                if tep.endswith(".xml") or tep.endswith(".rels"):
                    ET.fromstring(z.read(tep))
    except Exception as e:
        loi.append(f"{nhan}: lỗi đọc docx: {type(e).__name__}: {e}")
    return loi


def main() -> int:
    mau = nap_mau_bon_loai()
    vb_js = str(GOC / "ban_soan_thao" / "vb.js")
    js_code = (
        "const VB = require(process.argv[1]);\n"
        "const M = JSON.parse(require('fs').readFileSync(0, 'utf8'));\n"
        "const out = M.map(r => {\n"
        "  const c = VB.dung(r.chu, r.loai);\n"
        "  return {id: r.id, cay: c, kd: VB.khoiDocx(c), chuCay: VB.chuTrongCay(c)};\n"
        "});\n"
        "process.stdout.write(JSON.stringify(out));\n"
    )
    proc = subprocess.run(
        ["node", "-e", js_code, vb_js],
        input=json.dumps(mau, ensure_ascii=False),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    ket_js = json.loads(proc.stdout)

    loi = 0
    lech_kd = 0
    lech_cay = 0
    lech_chu = 0
    dem_loai: dict[str, int] = {}

    for r_js, m in zip(ket_js, mau):
        if m["loai"]:
            dem_loai[m["loai"]] = dem_loai.get(m["loai"], 0) + 1
        c_py = khoi.dung(m["chu"], m["loai"])
        kd_py = khoi.khoi_docx(c_py)
        chu_py = khoi.chu_trong_cay(c_py)
        if kd_py != r_js["kd"]:
            lech_kd += 1
            if lech_kd <= 5:
                print("LECH khoiDocx:", m["id"], "loai=", m["loai"])
                for idx, (a, b) in enumerate(zip(kd_py, r_js["kd"])):
                    if a != b:
                        print("  idx", idx, "PY:", a)
                        print("  idx", idx, "JS:", b)
                        break
                if len(kd_py) != len(r_js["kd"]):
                    print("  len PY:", len(kd_py), "JS:", len(r_js["kd"]))
        if c_py != r_js["cay"]:
            lech_cay += 1
            if lech_cay <= 5:
                print("LECH dung():", m["id"])
                for k in sorted(set(c_py) | set(r_js["cay"])):
                    if c_py.get(k) != r_js["cay"].get(k):
                        print("  truong", k, "\n    PY:", c_py.get(k), "\n    JS:", r_js["cay"].get(k))
                        break
        if chu_py != r_js["chuCay"]:
            lech_chu += 1

    print(f"Đối chiếu {len(mau)} văn bản (4 loại thật: {dem_loai}):")
    print(f"  Lệch khoiDocx: {lech_kd}/{len(mau)}")
    print(f"  Lệch dung():   {lech_cay}/{len(mau)}")
    print(f"  Lệch chuTrongCay: {lech_chu}/{len(mau)}")
    loi += (lech_kd > 0) + (lech_cay > 0) + (lech_chu > 0)

    # Kiểm DOCX nhiều trang (văn bản dài + có phụ lục ngắt trang)
    van_ban_dai = (
        "ỦY BAN NHÂN DÂN\nTỈNH HƯNG YÊN\n"
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
        "Độc lập - Tự do - Hạnh phúc\n"
        "Số: 125/QĐ-UBND\n"
        "Hưng Yên, ngày 15 tháng 06 năm 2026\n\n"
        "QUYẾT ĐỊNH\n"
        "Về việc ban hành kế hoạch kiểm tra công tác hành chính năm 2026\n\n"
        "ỦY BAN NHÂN DÂN TỈNH HƯNG YÊN\n\n"
        "Căn cứ Luật Tổ chức chính quyền địa phương ngày 16 tháng 6 năm 2025;\n"
        "Căn cứ Nghị định số 30/2020/NĐ-CP ngày 05 tháng 3 năm 2020 của Chính phủ về công tác văn thư;\n\n"
        "QUYẾT ĐỊNH:\n\n"
    )
    for i in range(1, 28):
        van_ban_dai += (
            f"Điều {i}. Nội dung triển khai giai đoạn {i}\n"
            + ("Các sở, ban, ngành và Ủy ban nhân dân các xã, phường tổ chức thực hiện đầy đủ nhiệm vụ theo đúng tiến độ, bảo đảm chất lượng, công khai, minh bạch và đúng quy định của pháp luật hiện hành. " * 3)
            + "\n"
        )
    van_ban_dai += (
        "Quyết định này có hiệu lực kể từ ngày ký./.\n\n"
        "Nơi nhận:\n- Như Điều 1;\n- Lưu: VT.\n"
        "TM. ỦY BAN NHÂN DÂN\nCHỦ TỊCH\nNguyễn Văn A\n\n"
        "PHỤ LỤC\nDANH MỤC ĐƠN VỊ KIỂM TRA\n"
        + "\n".join(f"{j}. Đơn vị hành chính số {j} trực thuộc tỉnh." for j in range(1, 45))
    )

    ds_khoi = khoi.khoi_docx(van_ban_dai, "Quyết định (cá biệt)")
    if not xuat_docx.kiem_khoi(ds_khoi):
        print("HỎNG: kiem_khoi trả False trên văn bản nhiều trang")
        loi += 1
    if not xuat_docx.khop_nguon(ds_khoi, van_ban_dai):
        print("HỎNG: khop_nguon trả False trên văn bản nhiều trang")
        loi += 1
    docx_bytes = xuat_docx.tao_khoi(ds_khoi, "Quyết định (cá biệt)")
    loi_docx = kiem_docx_hop_le(docx_bytes, "van_ban_nhieu_trang")
    if loi_docx:
        for x in loi_docx:
            print("HỎNG:", x)
        loi += len(loi_docx)
    else:
        doc_xml = zipfile.ZipFile(io.BytesIO(docx_bytes)).read("word/document.xml").decode("utf-8")
        co_ngat_trang = 'w:type="page"' in doc_xml
        co_so_trang = "PAGE" in zipfile.ZipFile(io.BytesIO(docx_bytes)).read("word/header1.xml").decode("utf-8")
        print(f"DOCX nhiều trang: {len(docx_bytes)} byte, ngắt trang phụ lục={co_ngat_trang}, tiêu đề số trang={co_so_trang}")
        if not (co_ngat_trang and co_so_trang):
            print("HỎNG: thiếu ngắt trang phụ lục hoặc trường PAGE")
            loi += 1

    # Kiểm thêm xuất DOCX cho 20 mẫu đủ 4 loại
    mau_20 = []
    for loai_c in ("Công văn", "Thông báo", "Quyết định (cá biệt)", "Công điện"):
        mau_20.extend([m for m in mau if m["loai"] == loai_c][:5])
    docx_loi_20 = 0
    for m in mau_20:
        dk = khoi.khoi_docx(m["chu"], m["loai"])
        if not xuat_docx.kiem_khoi(dk):
            print("HỎNG kiem_khoi:", m["id"])
            docx_loi_20 += 1
            continue
        b = xuat_docx.tao_khoi(dk, m["loai"])
        ls = kiem_docx_hop_le(b, m["id"])
        if ls:
            print("HỎNG docx:", ls)
            docx_loi_20 += 1
    print(f"Kiểm cấu trúc ZIP/XML DOCX trên {len(mau_20)} mẫu đủ 4 loại: {len(mau_20) - docx_loi_20}/{len(mau_20)} hợp lệ")
    loi += docx_loi_20

    print("TONG KET thu_khoi:", "DAT" if loi == 0 else f"HONG ({loi})")
    return 1 if loi else 0


if __name__ == "__main__":
    raise SystemExit(main())
