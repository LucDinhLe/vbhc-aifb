"""A0 bước 1 · kiểm nhanh chạy VBHC qua llama-server (AI for Boss).

Chạy llama-server với mô hình gốc Qwen3-8B Q4_K_M, lần lượt CÓ và KHÔNG có bộ tinh chỉnh VBHC (LoRA GGUF),
soạn 3 đề, trích 3 đề, so với tệp Mac đã công bố trong repo. Ghi KET-QUA.json và KET-QUA.md vào thư mục --ra.
Không sửa tệp nào của repo. Không gọi mạng ngoài 127.0.0.1.

Cách chạy:
  python aifb/a0_kiem_nhanh.py --server <llama-server> --goc <Qwen3-8B-Q4_K_M.gguf>
                               --lora <vbhc-v1-8b-lora.gguf> [--repo <vbhc-aifb>]
                               [--ra <thư mục kết quả>] [--tam <thư mục tạm>]

Biến môi trường hỗ trợ (dùng khi bỏ qua tham số dòng lệnh tương ứng):
  VBHC_REPO          thư mục gốc kho vbhc (mặc định: thư mục cha của aifb/)
  VBHC_LLAMA_SERVER  đường dẫn llama-server (mặc định: tìm llama-server trong PATH)
  VBHC_MODEL_GOC     đường dẫn tệp mô hình gốc GGUF
  VBHC_LORA_GGUF     đường dẫn tệp LoRA GGUF đã chuyển đổi
  VBHC_KET_QUA       thư mục ghi kết quả (mặc định: ./ket_qua_a0_kiem_nhanh)
  VBHC_TAM           thư mục ghi nhật ký tạm (mặc định: <temp>/vbhc-a0)
"""
from __future__ import annotations

import argparse
import ctypes
import difflib
import json
import os
import platform
import re
import secrets
import shutil
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

SOAN = ["T1-0001", "T1-0002", "T1-0005"]     # Thông báo, Công văn, Công văn (bốn loại hỗ trợ, bản ngắn để chạy nhanh)
TRICH = ["T3-0001", "T3-0002", "T3-0003"]
DE_DOI_CHUNG = "T1-0002"
TOKEN_DOI_CHUNG = 300
NGU_CANH = 8192


def in_ra(*a):
    print(*a, flush=True)


def cong_trong() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def ram_may_gb():
    if platform.system() != "Windows":
        return None

    class TrangThai(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    st = TrangThai()
    st.dwLength = ctypes.sizeof(TrangThai)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
        return None
    return round(st.ullTotalPhys / 1024 ** 3, 1)


class DoRam(threading.Thread):
    """Đo bộ nhớ làm việc lớn nhất của llama-server mỗi 3 giây (Windows dùng tasklist)."""

    def __init__(self, pid: int):
        super().__init__(daemon=True)
        self.pid, self.dinh_mb, self.dung = pid, 0, False

    def run(self):
        while not self.dung:
            try:
                if platform.system() == "Windows":
                    ra = subprocess.run(["tasklist", "/FI", f"PID eq {self.pid}", "/FO", "CSV", "/NH"],
                                        capture_output=True, text=True, timeout=10,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
                    o = [x.strip('"') for x in ra.strip().split('","')]
                    if len(o) >= 5:
                        kb = int(re.sub(r"\D", "", o[4]) or 0)
                        self.dinh_mb = max(self.dinh_mb, kb // 1024)
                else:
                    with open(f"/proc/{self.pid}/status", encoding="utf-8") as f:
                        for dong in f:
                            if dong.startswith("VmRSS:"):
                                self.dinh_mb = max(self.dinh_mb, int(dong.split()[1]) // 1024)
            except Exception as e:   # đo RAM chỉ là số phụ, lỗi thì ghi rồi đo tiếp
                in_ra("đo RAM lỗi:", type(e).__name__, str(e)[:100])
            time.sleep(3)


class MayChu:
    """Khởi chạy và tắt một llama-server cục bộ."""

    def __init__(self, exe: str, goc: str, lora: str | None, nhat_ky: Path, ngl: int = 0, no_mmap: bool = False):
        self.exe, self.goc, self.lora, self.nhat_ky = exe, goc, lora, nhat_ky
        self.ngl, self.no_mmap = ngl, no_mmap
        self.cong = cong_trong()
        self.khoa = secrets.token_hex(16)
        self.proc = None
        self.do_ram = None
        self.giay_nap = None

    def bat(self, M_lop):
        lenh = [self.exe, "-m", self.goc, "--host", "127.0.0.1", "--port", str(self.cong), "--api-key", self.khoa,
                "-c", str(NGU_CANH), "-np", "1", "-ngl", str(self.ngl)]
        if self.no_mmap:
            lenh += ["--no-mmap"]
        if self.lora:
            lenh += ["--lora", self.lora]
        in_ra("khởi chạy llama-server", "CÓ" if self.lora else "KHÔNG", "bộ tinh chỉnh,", "GPU" if self.ngl else "CPU", "cổng", self.cong)
        self._tep = open(self.nhat_ky, "w", encoding="utf-8", errors="replace")
        self.proc = subprocess.Popen(lenh, stdout=self._tep, stderr=subprocess.STDOUT,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.do_ram = DoRam(self.proc.pid)
        self.do_ram.start()
        t0 = time.time()
        M = M_lop(self.cong, self.khoa)
        while time.time() - t0 < 600:
            if self.proc.poll() is not None:
                raise RuntimeError(f"llama-server thoát sớm (mã {self.proc.returncode}), xem {self.nhat_ky}")
            try:
                M.goi_json("/health")
                break
            except Exception:   # đang nạp mô hình: /health trả 503 hoặc chưa mở cổng, chờ rồi thử lại
                time.sleep(2)
        else:
            raise RuntimeError("llama-server chưa sẵn sàng sau 10 phút")
        self.giay_nap = round(time.time() - t0, 1)
        in_ra("llama-server sẵn sàng sau", self.giay_nap, "giây")
        return M

    def tat(self):
        if self.do_ram:
            self.do_ram.dung = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if getattr(self, "_tep", None):
            self._tep.close()


def giong(a: str, b: str) -> float:
    return round(difflib.SequenceMatcher(None, a, b, autojunk=False).ratio(), 3)


def lech_tu(a: str, b: str) -> int:
    return next((j for j, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))


def toc_do(do: list[dict], viec: str):
    t = [x["timings"] for x in do if x["viec"] == viec and x.get("timings")]
    sinh = [x["predicted_per_second"] for x in t if x.get("predicted_per_second")]
    doc = [x["prompt_per_second"] for x in t if x.get("prompt_per_second")]
    return {"sinh_token_moi_giay": round(statistics.median(sinh), 2) if sinh else None,
            "doc_loi_nhac_token_moi_giay": round(statistics.median(doc), 1) if doc else None}


def thu_mau_chat(M, loi, MLib) -> str:
    """So mẫu chat tự dựng với mẫu nhúng trong GGUF (nếu llama-server có /apply-template). Chỉ để chẩn đoán."""
    try:
        d = M.goi_json("/apply-template", {"messages": [{"role": "system", "content": loi.HE}, {"role": "user", "content": "THU"}],
                                           "chat_template_kwargs": {"enable_thinking": False}})
        p = d.get("prompt", "")
        return "trùng" if p == MLib.mau_qwen3(loi.HE, "THU") else "khác: " + json.dumps(p[-120:], ensure_ascii=False)
    except Exception as e:
        return "không kiểm được: " + type(e).__name__ + " " + str(e)[:120]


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
    ap = argparse.ArgumentParser(description="A0 bước 1 · kiểm nhanh chạy VBHC qua llama-server.")
    ap.add_argument("--repo", default=os.environ.get("VBHC_REPO") or str(goc_repo),
                    help="Thư mục gốc kho vbhc (mặc định: thư mục cha của aifb/ hoặc VBHC_REPO)")
    ap.add_argument("--server", default=os.environ.get("VBHC_LLAMA_SERVER") or shutil.which("llama-server") or "",
                    help="Đường dẫn llama-server (hoặc biến VBHC_LLAMA_SERVER)")
    ap.add_argument("--goc", default=os.environ.get("VBHC_MODEL_GOC", ""),
                    help="Đường dẫn mô hình gốc GGUF (hoặc biến VBHC_MODEL_GOC)")
    ap.add_argument("--lora", default=os.environ.get("VBHC_LORA_GGUF", ""),
                    help="Đường dẫn tệp LoRA GGUF (hoặc biến VBHC_LORA_GGUF)")
    ap.add_argument("--ra", default=os.environ.get("VBHC_KET_QUA") or str(Path.cwd() / "ket_qua_a0_kiem_nhanh"),
                    help="Thư mục ghi kết quả (mặc định: ./ket_qua_a0_kiem_nhanh hoặc VBHC_KET_QUA)")
    ap.add_argument("--tam", default=os.environ.get("VBHC_TAM") or str(Path(tempfile.gettempdir()) / "vbhc-a0"),
                    help="Thư mục ghi nhật ký tạm (mặc định: <temp>/vbhc-a0 hoặc VBHC_TAM)")
    ap.add_argument("--ngl", type=int, default=0, help="số lớp đưa lên GPU (0 = chỉ CPU)")
    ap.add_argument("--no-mmap", action="store_true")
    ap.add_argument("--soan", default=",".join(SOAN))
    ap.add_argument("--trich", default=",".join(TRICH))
    ap.add_argument("--khong-doi-chung", action="store_true", help="bỏ lượt đối chứng không bộ tinh chỉnh")
    a = ap.parse_args()
    a.server = chuan_hoa_tep(a.server, "--server", "VBHC_LLAMA_SERVER")
    a.goc = chuan_hoa_tep(a.goc, "--goc", "VBHC_MODEL_GOC")
    a.lora = chuan_hoa_tep(a.lora, "--lora", "VBHC_LORA_GGUF")
    ds_soan = [x for x in a.soan.split(",") if x]
    ds_trich = [x for x in a.trich.split(",") if x]
    repo, ra, tam = Path(a.repo).expanduser().resolve(), Path(a.ra).expanduser().resolve(), Path(a.tam).expanduser().resolve()
    ra.mkdir(parents=True, exist_ok=True)
    tam.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(here))
    sys.path.insert(0, str(repo / "ban_soan_thao"))
    import loi   # loi tự chuyển thư mục làm việc về gốc repo
    import kiem_k1 as K1
    import may_llama as MLib
    MayLlama = MLib.tao_lop(loi)

    with open("m3/test_de.jsonl", encoding="utf-8") as f:
        DE = {d["id"]: d for d in (json.loads(x) for x in f)}
    DA = K1.nap("m3/test_dap_an.jsonl", None)
    p20, p21, v6 = K1.nap(K1.P20), K1.nap(K1.P21), K1.nap(K1.V6)
    kq = {"may": {"he_dieu_hanh": platform.platform(), "cpu": platform.processor(), "so_nhan_logic": os.cpu_count(), "ram_gb": ram_may_gb()},
          "tep": {"goc": Path(a.goc).name, "goc_byte": os.path.getsize(a.goc), "lora": Path(a.lora).name,
                  "lora_byte": os.path.getsize(a.lora), "server": Path(a.server).name},
          "cau_hinh": {"ngl": a.ngl, "no_mmap": a.no_mmap, "soan": ds_soan, "trich": ds_trich},
          "co_lora": {}, "khong_lora": {}}
    try:
        kq["tep"]["phien_ban_server"] = subprocess.run([a.server, "--version"], capture_output=True, text=True, timeout=60,
                                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stderr.strip()[-300:]
    except Exception as e:
        kq["tep"]["phien_ban_server"] = "không đọc được: " + str(e)[:100]

    # ---------- 1. CÓ bộ tinh chỉnh
    mc = MayChu(a.server, a.goc, a.lora, tam / "llama-server-co-lora.log", a.ngl, a.no_mmap)
    try:
        M = mc.bat(MayLlama)
        C = kq["co_lora"]
        C["giay_nap"] = mc.giay_nap
        try:
            C["lora_dang_nap"] = M.goi_json("/lora-adapters")
        except Exception as e:
            C["lora_dang_nap"] = "không đọc được: " + str(e)[:120]
        C["mau_chat"] = thu_mau_chat(M, loi, MLib)
        C["soan"] = []
        for i in ds_soan:
            d = DE[i]
            truong = K1.truong_T1(d, DA[i]["dap_an"])
            in_ra("soạn", i, truong[0], "...")
            r = M.soan_nhap(*truong, ngoai_pham_vi=True)
            cb = M.chuan_bi_soan(*truong, ngoai_pham_vi=True)
            mac = M.hau_xu_ly(p20[i], cb)
            dong = {"id": i, "loai": truong[0], "giay": r["giay"], "da_viet_tiep": r.get("da_viet_tiep"),
                    "giong_ban_tho_mac": giong(r["ban_nhap_tho"], p20[i]), "lech_tu_ky_tu": lech_tu(r["ban_nhap_tho"], p20[i]),
                    "trung_ban_tho_mac": r["ban_nhap_tho"] == p20[i],
                    "giong_ban_dien_mac": giong(r["ban_nhap"], p21[i]), "trung_ban_dien_mac": r["ban_nhap"] == p21[i],
                    "sach": r["sach"], "sach_ban_mac": mac["sach"], "so_co": len(r["co"]), "so_loi_the_thuc": len(r["the_thuc"]["loi"]),
                    "do_dai": len(r["ban_nhap_tho"]), "do_dai_mac": len(p20[i])}
            in_ra(json.dumps(dong, ensure_ascii=False))
            C["soan"].append(dong)
            (ra / f"soan-{i}-windows.txt").write_text(r["ban_nhap"], encoding="utf-8")
            (ra / f"soan-{i}-mac-p21.txt").write_text(p21[i], encoding="utf-8")
        C["trich"] = []
        for i in ds_trich:
            in_ra("trích", i, "...")
            r = M.trich_thong_tin(DE[i]["de"].split("VĂN BẢN:\n", 1)[1])
            da = DA[i]["dap_an"]
            dong = {"id": i, "giay": r["giay"], "trung_ban_mac": r["tho"] == v6[i], "du_4_truong": r["truong"] is not None,
                    "dung_tung_truong": {k: (r["truong"] or {}).get(k) == da[k] for k in da}, "tho": r["tho"][:400]}
            in_ra(json.dumps(dong, ensure_ascii=False))
            C["trich"].append(dong)
        cb = M.chuan_bi_soan(*K1.truong_T1(DE[DE_DOI_CHUNG], DA[DE_DOI_CHUNG]["dap_an"]), ngoai_pham_vi=True)
        dau = M._sinh(cb["loi_yeu_cau"], TOKEN_DOI_CHUNG)
        C["doan_dau"] = {"id": DE_DOI_CHUNG, "giong_mac": giong(dau, p20[DE_DOI_CHUNG][:len(dau)]), "do_dai": len(dau)}
        C["toc_do_soan"] = toc_do(M.do, "sinh")
        C["toc_do_trich"] = toc_do(M.do, "trich")
        C["toi_chu_dau_giay"] = [x["toi_chu_dau_giay"] for x in M.do if x["viec"] == "sinh"]
        C["do"] = M.do
        C["ram_dinh_mb"] = mc.do_ram.dinh_mb
    finally:
        mc.tat()
    with open(ra / "KET-QUA.json", "w", encoding="utf-8") as tep:
        json.dump(kq, tep, ensure_ascii=False, indent=1)

    # ---------- 2. KHÔNG bộ tinh chỉnh (đối chứng)
    if not a.khong_doi_chung:
        doi_chung(a, tam, ra, kq, MayLlama, DE, DA, K1, p20, v6, ds_trich)
    ket_luan(kq, ra, a.khong_doi_chung)


def doi_chung(a, tam, ra, kq, MayLlama, DE, DA, K1, p20, v6, ds_trich):
    mc = MayChu(a.server, a.goc, None, tam / "llama-server-khong-lora.log", a.ngl, a.no_mmap)
    try:
        M = mc.bat(MayLlama)
        K = kq["khong_lora"]
        K["trich"] = []
        for i in ds_trich:
            in_ra("đối chứng trích", i, "...")
            r = M.trich_thong_tin(DE[i]["de"].split("VĂN BẢN:\n", 1)[1])
            K["trich"].append({"id": i, "trung_ban_mac": r["tho"] == v6[i], "du_4_truong": r["truong"] is not None, "tho": r["tho"][:400]})
        cb = M.chuan_bi_soan(*K1.truong_T1(DE[DE_DOI_CHUNG], DA[DE_DOI_CHUNG]["dap_an"]), ngoai_pham_vi=True)
        dau = M._sinh(cb["loi_yeu_cau"], TOKEN_DOI_CHUNG)
        K["doan_dau"] = {"id": DE_DOI_CHUNG, "giong_mac": giong(dau, p20[DE_DOI_CHUNG][:len(dau)]), "do_dai": len(dau)}
        (ra / f"doan-dau-{DE_DOI_CHUNG}-khong-lora.txt").write_text(dau, encoding="utf-8")
        K["toc_do"] = toc_do(M.do, "sinh")
    finally:
        mc.tat()


def ket_luan(kq, ra, khong_doi_chung):
    C, K = kq["co_lora"], kq["khong_lora"]
    n_t = len(C["trich"])
    trung_co = sum(x["trung_ban_mac"] for x in C["trich"])
    trung_khong = sum(x["trung_ban_mac"] for x in K.get("trich", []))
    du_co = sum(x["du_4_truong"] for x in C["trich"])
    giong_tb = round(statistics.mean(x["giong_ban_tho_mac"] for x in C["soan"]), 3) if C["soan"] else None
    tieu_chi = {
        f"Trích có bộ tinh chỉnh: ít nhất 2/3 số đề trùng bản Mac ({trung_co}/{n_t})": trung_co * 3 >= 2 * n_t,
        f"Trích có bộ tinh chỉnh: đủ 4 trường mọi đề ({du_co}/{n_t})": du_co == n_t,
    }
    if not khong_doi_chung:
        tieu_chi["Có bộ tinh chỉnh gần bản Mac hơn rõ so với không có"] = trung_co > trung_khong or C["doan_dau"]["giong_mac"] >= K["doan_dau"]["giong_mac"] + 0.1
    kq["ket_luan"] = {"tieu_chi": tieu_chi, "trich_trung": f"{trung_co}/{n_t}" + ("" if khong_doi_chung else f" (không bộ tinh chỉnh: {trung_khong}/{n_t})"),
                      "giong_soan_trung_binh": giong_tb, "dat": all(tieu_chi.values()),
                      "ghi_chu": "Độ giống chữ bản soạn với bản Mac chỉ để tham khảo, không dùng làm tiêu chí."}
    with open(ra / "KET-QUA.json", "w", encoding="utf-8") as tep:
        json.dump(kq, tep, ensure_ascii=False, indent=1)

    md = [f"# A0 bước 1 · kết quả kiểm nhanh ({time.strftime('%d/%m/%Y %H:%M')})", "",
          f"**Kết luận sơ bộ: {'ĐẠT' if kq['ket_luan']['dat'] else 'CHƯA ĐẠT'}.**", "",
          f"Máy: {kq['may']['cpu']}, {kq['may']['so_nhan_logic']} luồng, RAM {kq['may']['ram_gb']} GB. llama-server: {kq['tep']['phien_ban_server'][-80:]}", "",
          "## Tiêu chí", ""] + [f"- {'Đạt' if v else 'Chưa đạt'}: {k}" for k, v in tieu_chi.items()] + [
          "", "## Soạn (có bộ tinh chỉnh)", "", "| Đề | Loại | Giây | Giống bản thô Mac | Lệch từ ký tự | Sạch / Mac | Viết tiếp |", "|---|---|---|---|---|---|---|"] + [
          f"| {x['id']} | {x['loai']} | {x['giay']} | {x['giong_ban_tho_mac']} | {x['lech_tu_ky_tu']} | {x['sach']} / {x['sach_ban_mac']} | {x['da_viet_tiep']} |" for x in C["soan"]] + [
          "", "## Trích", "", f"Có bộ tinh chỉnh trùng bản Mac {trung_co}/{n_t}, đủ 4 trường {du_co}/{n_t}." + ("" if khong_doi_chung else f" Không bộ tinh chỉnh trùng {trung_khong}/{n_t}."), "",
          f"Đoạn đầu {TOKEN_DOI_CHUNG} token đề {DE_DOI_CHUNG}: giống Mac {C['doan_dau']['giong_mac']} khi có bộ tinh chỉnh" + ("." if khong_doi_chung else f", {K['doan_dau']['giong_mac']} khi không có."), "",
          f"## Tốc độ ({'GPU, ' + str(kq['cau_hinh']['ngl']) + ' lớp' if kq['cau_hinh']['ngl'] else 'CPU'}{', không ánh xạ tệp' if kq['cau_hinh']['no_mmap'] else ''})", "",
          f"- Nạp mô hình: {C['giay_nap']} giây. RAM đỉnh của llama-server: {C['ram_dinh_mb']} MB.",
          f"- Soạn: sinh {C['toc_do_soan']['sinh_token_moi_giay']} token/giây, đọc lời nhắc {C['toc_do_soan']['doc_loi_nhac_token_moi_giay']} token/giây.",
          f"- Trích: sinh {C['toc_do_trich']['sinh_token_moi_giay']} token/giây, đọc lời nhắc {C['toc_do_trich']['doc_loi_nhac_token_moi_giay']} token/giây.",
          f"- Thời gian tới chữ đầu (giây): {C['toi_chu_dau_giay']}",
          f"- Mẫu chat tự dựng so với mẫu trong GGUF: {C['mau_chat']}", "",
          "Bản soạn của Windows và bản Mac nằm cạnh nhau trong thư mục này (soan-*-windows.txt, soan-*-mac-p21.txt) để đối chiếu trực tiếp."]
    (ra / "KET-QUA.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    in_ra("=== A0 bước 1:", "ĐẠT" if kq["ket_luan"]["dat"] else "CHƯA ĐẠT", json.dumps(kq["ket_luan"], ensure_ascii=False))


if __name__ == "__main__":
    main()
