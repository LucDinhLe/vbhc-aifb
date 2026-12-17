"""Chuyển bộ tinh chỉnh MLX của VBHC (nclam/vbhc-v1-8b, mo_hinh/vbhc_v1_8b) sang LoRA GGUF để llama.cpp nạp được.

Phần thêm của AI for Boss cho repo vbhc-benchmark, giấy phép Apache 2.0 như repo gốc.
Chỉ dùng thư viện chuẩn của Python 3.11 trở lên (không cần numpy, gguf), ghi đúng định dạng GGUF v3.
Đã đối chiếu: tệp ra trùng từng byte với bản ghi bằng thư viện gguf (GGUFWriter) cho cùng đầu vào.

MLX lưu lora_a dạng (đầu vào, hạng), lora_b dạng (hạng, đầu ra) và nhân scale ngoài ma trận.
llama.cpp cần lora_a có ne = [đầu vào, hạng], lora_b có ne = [hạng, đầu ra], tức ghi lora_a chuyển vị
thành (hạng, đầu vào) và lora_b chuyển vị thành (đầu ra, hạng) theo thứ tự hàng.
llama.cpp nhân alpha / hạng, nên alpha = scale * hạng (20 * 16 = 320).
Qwen3 không hoán vị trọng số q, k khi chuyển sang GGUF, nên bộ tinh chỉnh cho q, k không cần hoán vị.

Cách chạy:
  python aifb/chuyen_lora_gguf.py [--nguon <thư mục vbhc_v1_8b>] [--ra <tệp .gguf>]

Biến môi trường hỗ trợ:
  VBHC_LORA_NGUON   thư mục chứa bộ tinh chỉnh MLX (mặc định: mo_hinh/vbhc_v1_8b trong repo)
  VBHC_LORA_RA      đường dẫn tệp .gguf đầu ra (mặc định: ./vbhc-v1-8b-lora.gguf)
"""
from __future__ import annotations

import argparse
import array
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

HANG = 16
SCALE = 20.0
SO_CAP = 112   # 16 lớp (20 đến 35) x 7 ma trận
CAN = 32       # căn lề dữ liệu mặc định của GGUF
ANH_XA = {
    "self_attn.q_proj": "attn_q.weight",
    "self_attn.k_proj": "attn_k.weight",
    "self_attn.v_proj": "attn_v.weight",
    "self_attn.o_proj": "attn_output.weight",
    "mlp.gate_proj": "ffn_gate.weight",
    "mlp.up_proj": "ffn_up.weight",
    "mlp.down_proj": "ffn_down.weight",
}
KIEU_UINT32, KIEU_FLOAT32, KIEU_STRING = 4, 6, 8
GGML_F32 = 0


def sha256(duong: Path) -> str:
    h = hashlib.sha256()
    with duong.open("rb") as tep:
        for khoi in iter(lambda: tep.read(1 << 20), b""):
            h.update(khoi)
    return h.hexdigest()


def kiem_sha(nguon: Path) -> str:
    tong = nguon / "SHA256SUMS"
    if not tong.is_file():
        raise SystemExit(f"Thiếu {tong}, không kiểm được bộ tinh chỉnh.")
    mong = {}
    for dong in tong.read_text(encoding="utf-8").splitlines():
        if dong.strip():
            ma, ten = dong.split(maxsplit=1)
            mong[ten.strip().lstrip("*")] = ma.lower()
    that = sha256(nguon / "adapters.safetensors")
    if mong.get("adapters.safetensors") != that:
        raise SystemExit(f"SHA-256 của adapters.safetensors không khớp SHA256SUMS: {that}")
    return that


def doc_safetensors(duong: Path) -> dict[str, tuple[list[int], array.array]]:
    if sys.byteorder != "little":
        raise SystemExit("Tệp chuyển chỉ chạy trên máy little-endian.")
    with duong.open("rb") as tep:
        n = struct.unpack("<Q", tep.read(8))[0]
        dau = json.loads(tep.read(n))
        nen = tep.read()
    ra = {}
    for ten, thong in dau.items():
        if ten == "__metadata__":
            continue
        if thong["dtype"] != "F32":
            raise SystemExit(f"Tensor {ten} có kiểu {thong['dtype']}, tệp chuyển chỉ nhận F32.")
        bat_dau, ket = thong["data_offsets"]
        mang = array.array("f")
        mang.frombytes(nen[bat_dau:ket])
        hang, cot = thong["shape"]
        if hang * cot != len(mang):
            raise SystemExit(f"Kích thước tensor {ten} không khớp shape")
        ra[ten] = (thong["shape"], mang)
    return ra


def chuyen_vi(shape: list[int], m: array.array) -> tuple[list[int], array.array]:
    """Chuyển vị ma trận (hàng, cột) lưu theo hàng thành (cột, hàng)."""
    hang, cot = shape
    ra = array.array("f", bytes(4 * hang * cot))
    for i in range(hang):
        ra[i::hang] = m[i * cot:(i + 1) * cot]
    return [cot, hang], ra


def chuoi(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack("<Q", len(b)) + b


def kv_chuoi(k: str, v: str) -> bytes:
    return chuoi(k) + struct.pack("<I", KIEU_STRING) + chuoi(v)


def kv_float(k: str, v: float) -> bytes:
    return chuoi(k) + struct.pack("<I", KIEU_FLOAT32) + struct.pack("<f", v)


def dem(n: int) -> int:
    return (CAN - n % CAN) % CAN


def chuyen(nguon: Path, ra: Path) -> dict:
    cau = json.loads((nguon / "adapter_config.json").read_text(encoding="utf-8"))
    tham = cau["lora_parameters"]
    if tham["rank"] != HANG or float(tham["scale"]) != SCALE or cau.get("fine_tune_type") != "lora":
        raise SystemExit("Cấu hình bộ tinh chỉnh không còn là LoRA hạng 16, scale 20. Dừng để khỏi ghi sai hệ số.")
    ma_sha = kiem_sha(nguon)
    trong = doc_safetensors(nguon / "adapters.safetensors")
    cap: dict[str, dict[str, tuple]] = {}
    for ten, gia_tri in trong.items():
        than, loai = ten.rsplit(".lora_", 1)
        if loai not in ("a", "b"):
            raise SystemExit(f"Tên tensor lạ: {ten}")
        cap.setdefault(than, {})[loai] = gia_tri

    tensor: list[tuple[str, list[int], array.array]] = []   # (tên, shape theo thứ tự hàng, dữ liệu)
    lop_thay = set()
    for than, hai in sorted(cap.items()):
        if set(hai) != {"a", "b"}:
            raise SystemExit(f"Thiếu cặp A/B: {than}")
        phan = than.split(".")
        if len(phan) < 4 or phan[0] != "model" or phan[1] != "layers":
            raise SystemExit(f"Tên tensor lạ: {than}")
        lop = int(phan[2])
        duoi = ".".join(phan[3:])
        if duoi not in ANH_XA:
            raise SystemExit(f"Chưa có ánh xạ cho {duoi}")
        sa, a = chuyen_vi(*hai["a"])
        sb, b = chuyen_vi(*hai["b"])
        if sa[0] != HANG or sb[1] != HANG:
            raise SystemExit(f"Sai hạng sau chuyển vị: {than} {sa} {sb}")
        ten_goc = f"blk.{lop}.{ANH_XA[duoi]}"
        tensor.append((ten_goc + ".lora_a", sa, a))
        tensor.append((ten_goc + ".lora_b", sb, b))
        lop_thay.add(lop)
    if len(tensor) != 2 * SO_CAP:
        raise SystemExit(f"Kỳ vọng {SO_CAP} cặp, gặp {len(tensor) // 2}")

    kv = [
        kv_chuoi("general.architecture", "qwen3"),
        kv_chuoi("general.type", "adapter"),
        kv_chuoi("adapter.type", "lora"),
        kv_float("adapter.lora.alpha", SCALE * HANG),
        kv_chuoi("general.name", "VBHC v1 8B LoRA (GGUF)"),
        kv_chuoi("general.description",
                 "Chuyen tu bo tinh chinh MLX nclam/vbhc-v1-8b (sha256 " + ma_sha[:16] + "). "
                 "alpha=320 de alpha/hang bang scale MLX 20. Tep da chuyen doi, Apache 2.0."),
    ]
    dau = b"GGUF" + struct.pack("<IQQ", 3, len(tensor), len(kv)) + b"".join(kv)
    vi_tri = 0
    thong_tin = b""
    for ten, shape, du_lieu in tensor:
        ne = list(reversed(shape))   # GGUF ghi chiều theo ne (chiều trong cùng trước)
        thong_tin += chuoi(ten) + struct.pack("<I", len(ne)) + b"".join(struct.pack("<Q", x) for x in ne)
        thong_tin += struct.pack("<IQ", GGML_F32, vi_tri)
        n = 4 * len(du_lieu)
        vi_tri += n + dem(n)
    dau += thong_tin
    dau += b"\x00" * dem(len(dau))

    ra.parent.mkdir(parents=True, exist_ok=True)
    tam = ra.with_suffix(ra.suffix + ".dang-ghi")
    with tam.open("wb") as tep:
        tep.write(dau)
        for _, _, du_lieu in tensor:
            b = du_lieu.tobytes()
            tep.write(b)
            tep.write(b"\x00" * dem(len(b)))
    tam.replace(ra)
    return {"ra": str(ra), "byte": ra.stat().st_size, "so_cap": len(tensor) // 2, "lop": [min(lop_thay), max(lop_thay)],
            "alpha": SCALE * HANG, "sha256_nguon": ma_sha, "sha256_ra": sha256(ra)}


if __name__ == "__main__":
    goc_repo = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Chuyển bộ tinh chỉnh MLX VBHC sang LoRA GGUF cho llama.cpp.")
    ap.add_argument("--nguon", default=os.environ.get("VBHC_LORA_NGUON") or str(goc_repo / "mo_hinh" / "vbhc_v1_8b"),
                    help="Thư mục bộ tinh chỉnh MLX (mặc định: mo_hinh/vbhc_v1_8b hoặc biến VBHC_LORA_NGUON)")
    ap.add_argument("--ra", default=os.environ.get("VBHC_LORA_RA") or str(Path.cwd() / "vbhc-v1-8b-lora.gguf"),
                    help="Tệp LoRA GGUF đầu ra (mặc định: ./vbhc-v1-8b-lora.gguf hoặc biến VBHC_LORA_RA)")
    a = ap.parse_args()
    print(json.dumps(chuyen(Path(a.nguon).resolve(), Path(a.ra).resolve()), ensure_ascii=False))
    sys.exit(0)
