"""A0 bước 2 · đo chất lượng và tốc độ chạy VBHC qua llama-server bằng bộ đề lớn, so với kết quả Mac đã công bố (AI for Boss).

Ba pha và bước tổng hợp, mỗi pha một lần gọi (tiến trình riêng), ghi từng đề ra tệp JSONL nên dừng giữa chừng chạy lại sẽ làm tiếp:
  lich_su    41 đề soạn của m3 ở cấu hình lịch sử (chỉ mục cũ, sổ bộ máy v0), so với p20/p21 v6 (mốc Mac 34/40 bài sạch)
  trich      150 đề trích của m3, so với tệp v6, chấm bằng công thức T3 của scripts/cham_diem.py
  phat_hanh  153 đề m12 ở cấu hình định phát hành (chỉ mục mở rộng M11, sổ bộ máy v1.1), so với p20/p21 v6 m11
  tong_hop   đọc các tệp trên, viết BUOC-2.json và BUOC-2.md (không cần mô hình)
Ngoài chỉ số của repo, đo thêm: quốc hiệu và tiêu ngữ viết đúng từng chữ, tỷ lệ dòng lặp lại trong bài.
Không sửa tệp nào của repo. Chỉ gọi llama-server ở 127.0.0.1.

Biến môi trường hỗ trợ (dùng khi bỏ qua tham số dòng lệnh tương ứng):
  VBHC_REPO          thư mục gốc kho vbhc (mặc định: thư mục cha của aifb/)
  VBHC_LLAMA_SERVER  đường dẫn llama-server (mặc định: tìm llama-server trong PATH)
  VBHC_MODEL_GOC     đường dẫn tệp mô hình gốc GGUF
  VBHC_LORA_GGUF     đường dẫn tệp LoRA GGUF đã chuyển đổi
  VBHC_KET_QUA       thư mục ghi kết quả (mặc định: ./ket_qua_a0_buoc2)
  VBHC_TAM           thư mục ghi nhật ký tạm (mặc định: <temp>/vbhc-a0)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import statistics
import sys
import tempfile
import time
import unicodedata
from pathlib import Path

RE_QH = re.compile(r"CỘNG\s+H(?:OÀ|ÒA)\s+XÃ\s+HỘI\s+CHỦ\s+NGHĨA\s+VIỆT\s+NAM")
RE_TN = re.compile(r"Độc\s+lập\s*[-–—]\s*Tự\s+do\s*[-–—]\s*Hạnh\s+phúc")


def nfc(s):
    return unicodedata.normalize("NFC", s or "")


def quoc_hieu_dung(s):
    return bool(RE_QH.search(nfc(s)))


def tieu_ngu_dung(s):
    return bool(RE_TN.search(nfc(s)))


def ty_le_lap(s):
    """Tỷ lệ dòng dài (từ 30 ký tự) đã xuất hiện ở trên trong cùng bài. 0 là không lặp."""
    dong = [re.sub(r"\s+", " ", x).strip() for x in nfc(s).splitlines()]
    dong = [x for x in dong if len(x) >= 30]
    if not dong:
        return 0.0
    thay, lap = set(), 0
    for x in dong:
        if x in thay:
            lap += 1
        thay.add(x)
    return round(lap / len(dong), 3)


def giu_may_thuc():
    """Không cho Windows ngủ khi đang đo (màn hình vẫn được tắt)."""
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)


def nap_jsonl(f):
    f = Path(f)
    if not f.exists():
        return {}
    ra = {}
    for dong in f.read_text(encoding="utf-8").splitlines():
        if dong.strip():
            x = json.loads(dong)
            ra[x["id"]] = x
    return ra


def chi_so_ban(L, cham_diem, s, cb, G):
    """Chỉ số của một bản nháp đã điền căn cứ: dùng cho cả bản Windows và bản Mac để so cùng thước."""
    c = cham_diem.cham(s, G)
    return {"diem_T1": round(100 * c["diem"], 1), "the_thuc_T1": round(100 * c["the_thuc"], 1), "luat_sai": c.get("luat_sai", []),
            "quoc_hieu_dung": quoc_hieu_dung(s), "tieu_ngu_dung": tieu_ngu_dung(s), "ty_le_lap": ty_le_lap(s), "do_dai": len(s)}


def pha_soan(a, ten, de_tep, dap_an_tep, mac20_tep, mac21_tep, ngoai_pham_vi):
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here))
    sys.path.insert(0, str(Path(a.repo).resolve() / "ban_soan_thao"))
    if ten == "phat_hanh":
        os.environ["VBHC_TRA_CUU"] = "m11"   # đúng cấu hình máy chủ Bàn soạn thảo mặc định (may_chu.py --tra-cuu m11)
    import loi
    if ten == "phat_hanh":
        loi.SOT_BAN = "v1.1"
    import kiem_k1 as K1
    import cham_diem
    import may_llama as MLib
    import a0_kiem_nhanh as K
    MayLlama = MLib.tao_lop(loi)
    ra = Path(a.ra)
    tep = ra / f"{ten}.jsonl"
    xong = nap_jsonl(tep)
    with open(de_tep, encoding="utf-8") as f:
        DE = [json.loads(x) for x in f]
    DE = [d for d in DE if d["nhiem_vu"] == "T1"]
    if a.gioi_han:
        DE = DE[:a.gioi_han]
    DA = K1.nap(dap_an_tep, None)
    m20, m21 = K1.nap(mac20_tep), K1.nap(mac21_tep)
    con = [d for d in DE if d["id"] not in xong]
    K.in_ra(f"pha {ten}: {len(DE)} đề, đã xong {len(DE) - len(con)}, còn {len(con)}")
    if not con:
        return
    mc = K.MayChu(a.server, a.goc, a.lora, Path(a.tam) / f"llama-server-{ten}.log", a.ngl, a.no_mmap)
    try:
        M = mc.bat(MayLlama)
        with open(tep, "a", encoding="utf-8") as o:
            for n, d in enumerate(con, 1):
                i = d["id"]
                G = DA[i]
                truong = K1.truong_T1(d, G["dap_an"])
                dong = {"id": i, "loai": truong[0], "nam": truong[3][:4]}
                try:
                    cb = M.chuan_bi_soan(*truong, ngoai_pham_vi=ngoai_pham_vi)
                except loi.TuChoi as e:
                    dong["tu_choi"] = str(e)[:200]
                    o.write(json.dumps(dong, ensure_ascii=False) + "\n")
                    o.flush()
                    K.in_ra(f"{ten} {i} từ chối: {str(e)[:120]}")
                    continue
                truoc = len(M.do)
                r = M.soan_nhap(*truong, ngoai_pham_vi=ngoai_pham_vi)
                do = M.do[truoc:]
                win = chi_so_ban(loi, cham_diem, r["ban_nhap"], cb, G)
                mac_hx = M.hau_xu_ly(m20[i], cb) if i in m20 else None
                dong.update({
                    "giay": r["giay"], "da_viet_tiep": r.get("da_viet_tiep"), "sach": r["sach"], "so_co": len(r["co"]),
                    "nhom_co": sorted({c["nhom"] for c in r["co"]}), "loi_the_thuc": [x["ma"] for x in r["the_thuc"]["loi"]],
                    "win": win, "token_sinh": sum((x.get("timings") or {}).get("predicted_n") or 0 for x in do),
                    "toc_do_sinh": [round((x.get("timings") or {}).get("predicted_per_second") or 0, 2) for x in do],
                    "toi_chu_dau_giay": do[0].get("toi_chu_dau_giay") if do else None,
                    "mac": None if mac_hx is None else {"sach": mac_hx["sach"], **chi_so_ban(loi, cham_diem, m21.get(i, mac_hx["ban_nhap"]), cb, G)},
                    "tra_loi": r["ban_nhap"],
                })
                o.write(json.dumps(dong, ensure_ascii=False) + "\n")
                o.flush()
                K.in_ra(f"{ten} {n}/{len(con)} {i} {truong[0]} {r['giay']}s sạch={r['sach']} quốc hiệu={win['quoc_hieu_dung']} lặp={win['ty_le_lap']} điểm={win['diem_T1']}")
    finally:
        mc.tat()


def pha_trich(a):
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here))
    sys.path.insert(0, str(Path(a.repo).resolve() / "ban_soan_thao"))
    import loi
    import kiem_k1 as K1
    import cham_diem
    import may_llama as MLib
    import a0_kiem_nhanh as K
    MayLlama = MLib.tao_lop(loi)
    ra = Path(a.ra)
    tep = ra / "trich.jsonl"
    xong = nap_jsonl(tep)
    with open("m3/test_de.jsonl", encoding="utf-8") as f:
        DE = [json.loads(x) for x in f]
    DE = [d for d in DE if d["nhiem_vu"] == "T3"]
    if a.gioi_han:
        DE = DE[:a.gioi_han]
    DA = K1.nap("m3/test_dap_an.jsonl", None)
    v6 = K1.nap(K1.V6)
    con = [d for d in DE if d["id"] not in xong]
    K.in_ra(f"pha trich: {len(DE)} đề, đã xong {len(DE) - len(con)}, còn {len(con)}")
    if not con:
        return
    mc = K.MayChu(a.server, a.goc, a.lora, Path(a.tam) / "llama-server-trich.log", a.ngl, a.no_mmap)
    try:
        M = mc.bat(MayLlama)
        with open(tep, "a", encoding="utf-8") as o:
            for n, d in enumerate(con, 1):
                i = d["id"]
                r = M.trich_thong_tin(d["de"].split("VĂN BẢN:\n", 1)[1])
                cw, cm = cham_diem.cham(r["tho"], DA[i]), cham_diem.cham(v6.get(i, ""), DA[i])
                dong = {"id": i, "giay": r["giay"], "trung_mac": r["tho"] == v6.get(i), "du_4_truong": r["truong"] is not None,
                        "win": {k: round(v, 3) for k, v in cw.items()}, "mac": {k: round(v, 3) for k, v in cm.items()}, "tra_loi": r["tho"]}
                o.write(json.dumps(dong, ensure_ascii=False) + "\n")
                o.flush()
                if n % 10 == 0 or n == len(con):
                    K.in_ra(f"trich {n}/{len(con)}")
    finally:
        mc.tat()


def tk_soan(X, chi_ho_tro=None):
    X = [x for x in X.values() if "tu_choi" not in x and (chi_ho_tro is None or x["loai"] in chi_ho_tro)]
    if not X:
        return None
    co_mac = [x for x in X if x.get("mac")]
    g = sorted(x["giay"] for x in X)
    nong = sorted(x["giay"] for x in X[1:]) or g
    tb = lambda v: round(statistics.mean(v), 1) if v else None
    return {
        "n": len(X),
        "sach_win": sum(x["sach"] for x in X), "sach_mac": sum(x["mac"]["sach"] for x in co_mac), "n_mac": len(co_mac),
        "diem_T1_win": tb([x["win"]["diem_T1"] for x in X]), "diem_T1_mac": tb([x["mac"]["diem_T1"] for x in co_mac]),
        "the_thuc_T1_win": tb([x["win"]["the_thuc_T1"] for x in X]), "the_thuc_T1_mac": tb([x["mac"]["the_thuc_T1"] for x in co_mac]),
        "quoc_hieu_sai_win": sum(not x["win"]["quoc_hieu_dung"] for x in X), "quoc_hieu_sai_mac": sum(not x["mac"]["quoc_hieu_dung"] for x in co_mac),
        "tieu_ngu_sai_win": sum(not x["win"]["tieu_ngu_dung"] for x in X), "tieu_ngu_sai_mac": sum(not x["mac"]["tieu_ngu_dung"] for x in co_mac),
        "lap_nang_win": sum(x["win"]["ty_le_lap"] > 0.2 for x in X), "lap_nang_mac": sum(x["mac"]["ty_le_lap"] > 0.2 for x in co_mac),
        "viet_tiep": sum(bool(x.get("da_viet_tiep")) for x in X),
        "giay_trung_vi_nong": round(statistics.median(nong), 1), "giay_p90_nong": round(nong[min(len(nong) - 1, int(0.9 * len(nong)))], 1),
        "giay_toi_da": round(g[-1], 1), "duoi_3_phut": sum(t < 180 for t in nong), "duoi_4_phut": sum(t < 240 for t in nong), "n_nong": len(nong),
        "toc_do_sinh_trung_vi": round(statistics.median([v for x in X for v in x.get("toc_do_sinh", []) if v]), 2) if any(x.get("toc_do_sinh") for x in X) else None,
        "toi_chu_dau_trung_vi": round(statistics.median([x["toi_chu_dau_giay"] for x in X if x.get("toi_chu_dau_giay")]), 1) if any(x.get("toi_chu_dau_giay") for x in X) else None,
    }


def tong_hop(a):
    ra = Path(a.ra)
    LOAI = ("Công văn", "Thông báo", "Quyết định (cá biệt)", "Công điện")
    LS, TR, PH = nap_jsonl(ra / "lich_su.jsonl"), nap_jsonl(ra / "trich.jsonl"), nap_jsonl(ra / "phat_hanh.jsonl")
    kq = {"lich_su_4_loai": tk_soan(LS, LOAI), "lich_su_ca_41": tk_soan(LS), "phat_hanh": tk_soan(PH)}
    if TR:
        X = list(TR.values())
        kq["trich"] = {"n": len(X), "trung_mac": sum(x["trung_mac"] for x in X), "du_4_truong": sum(x["du_4_truong"] for x in X),
                       "diem_T3_win": round(100 * statistics.mean(x["win"]["diem"] for x in X), 1), "diem_T3_mac": round(100 * statistics.mean(x["mac"]["diem"] for x in X), 1),
                       "dung_ca_4_win": sum(x["win"]["so_ky_hieu"] == 1 and x["win"]["ngay_ban_hanh"] == 1 and x["win"]["loai_van_ban"] == 1 and x["win"]["trich_yeu"] >= 0.999 for x in X),
                       "giay_trung_vi": round(statistics.median(x["giay"] for x in X), 1)}
    L4, T = kq["lich_su_4_loai"], kq.get("trich")
    cong = {}
    if L4 and L4["n"] >= 40:
        cong["Bài sạch cấu hình lịch sử (4 loại) không dưới mốc Mac"] = L4["sach_win"] >= L4["sach_mac"]
        cong["Điểm thể thức T1 không thấp hơn Mac quá 2 điểm"] = L4["the_thuc_T1_win"] >= L4["the_thuc_T1_mac"] - 2
        cong["Quốc hiệu, tiêu ngữ sai không nhiều hơn Mac quá 1 bài"] = (L4["quoc_hieu_sai_win"] + L4["tieu_ngu_sai_win"]) <= (L4["quoc_hieu_sai_mac"] + L4["tieu_ngu_sai_mac"]) + 1
        cong["Lặp nặng không nhiều hơn Mac quá 1 bài"] = L4["lap_nang_win"] <= L4["lap_nang_mac"] + 1
        cong["Thời gian lượt nóng: trung vị dưới 3 phút"] = L4["giay_trung_vi_nong"] < 180
        cong["Thời gian lượt nóng: 9/10 bài dưới 4 phút"] = L4["duoi_4_phut"] >= 0.9 * L4["n_nong"]
    if T and T["n"] >= 150:
        cong["Trích: điểm T3 không thấp hơn Mac"] = T["diem_T3_win"] >= T["diem_T3_mac"]
        cong["Trích: đủ 4 trường 150/150"] = T["du_4_truong"] == T["n"]
    kq["cong"] = cong
    kq["dat"] = bool(cong) and all(cong.values())
    with open(ra / "BUOC-2.json", "w", encoding="utf-8") as tep:
        json.dump(kq, tep, ensure_ascii=False, indent=1)

    def bang(t, ten):
        if not t:
            return [f"## {ten}", "", "Chưa chạy.", ""]
        return [f"## {ten}", "", "| Chỉ số | Windows | Mac |", "|---|---|---|",
                f"| Bài sạch | {t['sach_win']}/{t['n']} | {t['sach_mac']}/{t['n_mac']} |",
                f"| Điểm T1 (máy chấm) | {t['diem_T1_win']} | {t['diem_T1_mac']} |",
                f"| Điểm thể thức T1 | {t['the_thuc_T1_win']} | {t['the_thuc_T1_mac']} |",
                f"| Quốc hiệu sai | {t['quoc_hieu_sai_win']} | {t['quoc_hieu_sai_mac']} |",
                f"| Tiêu ngữ sai | {t['tieu_ngu_sai_win']} | {t['tieu_ngu_sai_mac']} |",
                f"| Lặp nặng (trên 20% dòng) | {t['lap_nang_win']} | {t['lap_nang_mac']} |", "",
                f"Thời gian lượt nóng: trung vị {t['giay_trung_vi_nong']} giây, 9/10 dưới {t['giay_p90_nong']} giây, lâu nhất {t['giay_toi_da']} giây; "
                f"dưới 3 phút {t['duoi_3_phut']}/{t['n_nong']}, dưới 4 phút {t['duoi_4_phut']}/{t['n_nong']}. "
                f"Sinh {t['toc_do_sinh_trung_vi']} token/giây, chờ chữ đầu {t['toi_chu_dau_trung_vi']} giây. Viết tiếp \"Nơi nhận\": {t['viet_tiep']} bài.", ""]
    md = [f"# A0 bước 2 · kết quả ({time.strftime('%d/%m/%Y %H:%M')})", "",
          f"**Cổng A0: {'QUA' if kq['dat'] else 'CHƯA QUA hoặc chưa đủ pha'}.**", "", "## Cổng", ""]
    md += [f"- {'Đạt' if v else 'Chưa đạt'}: {k}" for k, v in cong.items()] or ["- Chưa đủ dữ liệu để xét cổng."]
    md += [""] + bang(L4, "Cấu hình lịch sử, 40 đề bốn loại hỗ trợ") + bang(kq["phat_hanh"], "Cấu hình phát hành, bộ đề m12")
    if T:
        md += ["## Trích 150 đề", "", f"Trùng từng ký tự bản Mac {T['trung_mac']}/{T['n']}, đủ 4 trường {T['du_4_truong']}/{T['n']}, đúng cả 4 trường {T['dung_ca_4_win']}/{T['n']}. "
               f"Điểm T3: Windows {T['diem_T3_win']}, Mac {T['diem_T3_mac']}. Mỗi lần trích trung vị {T['giay_trung_vi']} giây.", ""]
    (ra / "BUOC-2.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md), flush=True)


def chuan_hoa_tep(gia_tri: str, ten_co: str, bien_mt: str) -> str:
    if not gia_tri:
        raise SystemExit(f"Thiếu {ten_co}. Truyền qua {ten_co} hoặc đặt biến môi trường {bien_mt}.")
    p = Path(gia_tri).expanduser().resolve()
    if not p.is_file():
        raise SystemExit(f"Không tìm thấy tệp cho {ten_co}: {p}")
    return str(p)


def main():
    here = Path(__file__).resolve().parent
    goc_repo = here.parent
    ap = argparse.ArgumentParser(description="A0 bước 2 · đo bộ đề lớn VBHC qua llama-server.")
    ap.add_argument("pha", choices=("lich_su", "trich", "phat_hanh", "tong_hop"))
    ap.add_argument("--repo", default=os.environ.get("VBHC_REPO") or str(goc_repo),
                    help="Thư mục gốc kho vbhc (mặc định: thư mục cha của aifb/ hoặc VBHC_REPO)")
    ap.add_argument("--ra", default=os.environ.get("VBHC_KET_QUA") or str(Path.cwd() / "ket_qua_a0_buoc2"),
                    help="Thư mục ghi kết quả (mặc định: ./ket_qua_a0_buoc2 hoặc VBHC_KET_QUA)")
    ap.add_argument("--server", default=os.environ.get("VBHC_LLAMA_SERVER") or shutil.which("llama-server") or "",
                    help="Đường dẫn llama-server (hoặc biến VBHC_LLAMA_SERVER)")
    ap.add_argument("--goc", default=os.environ.get("VBHC_MODEL_GOC", ""),
                    help="Đường dẫn mô hình gốc GGUF (hoặc biến VBHC_MODEL_GOC)")
    ap.add_argument("--lora", default=os.environ.get("VBHC_LORA_GGUF", ""),
                    help="Đường dẫn tệp LoRA GGUF (hoặc biến VBHC_LORA_GGUF)")
    ap.add_argument("--tam", default=os.environ.get("VBHC_TAM") or str(Path(tempfile.gettempdir()) / "vbhc-a0"),
                    help="Thư mục ghi nhật ký tạm (mặc định: <temp>/vbhc-a0 hoặc VBHC_TAM)")
    ap.add_argument("--ngl", type=int, default=0)
    ap.add_argument("--no-mmap", action="store_true")
    ap.add_argument("--gioi-han", type=int, default=0)
    a = ap.parse_args()
    a.repo = str(Path(a.repo).expanduser().resolve())
    a.ra = str(Path(a.ra).expanduser().resolve())
    a.tam = str(Path(a.tam).expanduser().resolve())
    Path(a.ra).mkdir(parents=True, exist_ok=True)
    Path(a.tam).mkdir(parents=True, exist_ok=True)
    if a.pha == "tong_hop":
        tong_hop(a)
        return
    a.server = chuan_hoa_tep(a.server, "--server", "VBHC_LLAMA_SERVER")
    a.goc = chuan_hoa_tep(a.goc, "--goc", "VBHC_MODEL_GOC")
    a.lora = chuan_hoa_tep(a.lora, "--lora", "VBHC_LORA_GGUF")
    giu_may_thuc()
    if a.pha == "lich_su":
        pha_soan(a, "lich_su", "m3/test_de.jsonl", "m3/test_dap_an.jsonl",
                 "ket_qua/m7b/p20_qwen3_8b_tinh_chinh_v6.jsonl", "ket_qua/m7b/p21_qwen3_8b_tinh_chinh_v6.jsonl", True)
    elif a.pha == "trich":
        pha_trich(a)
    else:
        pha_soan(a, "phat_hanh", "m12/de.jsonl", "m12/dap_an.jsonl",
                 "ket_qua/m12/p20_v6_m11.jsonl", "ket_qua/m12/p21_v6_m11.jsonl", False)


if __name__ == "__main__":
    main()
