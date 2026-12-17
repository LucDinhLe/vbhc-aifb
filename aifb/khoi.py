"""Bộ dựng cây khối thể thức văn bản bằng Python (aifb/khoi.py).

Chuyển trực tiếp phần dựng cây khối của ban_soan_thao/vb.js (bản 2) sang Python thuần thư viện chuẩn
để worker gọi ban_soan_thao/xuat_docx.py::tao_khoi() mà không chạy JavaScript tải về trong giao diện.
Chỉ tách và gắn vai trò, không sửa chữ của văn bản.
"""
from __future__ import annotations

import re
import unicodedata


def nfc(s: str | None) -> str:
    return unicodedata.normalize("NFC", s or "")


RE_QH = re.compile(r"CỘNG\s+H(?:OÀ|ÒA)\s+XÃ\s+HỘI\s+CHỦ\s+NGHĨA\s+VIỆT\s+NAM", re.I)
RE_TN = re.compile(r"Độc\s+lập\s*[-–—]\s*Tự\s+do\s*[-–—]\s*Hạnh\s+phúc", re.I)
RE_SO = re.compile(r"Số\s*:\s*(?:\d+[a-z]?|…|\.{2,}|_+)?\s*/\s*[^\s,;]+")
RE_DDN = re.compile(
    r"\S[^\n]*?,\s*ngày\s*(?:\d{1,2}|…|\.{2,})?\s*tháng\s*(?:\d{1,2}|…|\.{2,})?\s*năm"
    r"(?:\s+(?:\d{4}|…|\.{2,}))?(?=\s*$|\s{2,}|\s*\n)",
    re.M,
)

TEN_LOAI = (
    "QUYẾT ĐỊNH",
    "THÔNG BÁO",
    "CÔNG ĐIỆN",
    "CHỈ THỊ",
    "KẾ HOẠCH",
    "BÁO CÁO",
    "TỜ TRÌNH",
    "NGHỊ QUYẾT",
    "QUY CHẾ",
    "QUY ĐỊNH",
    "HƯỚNG DẪN",
    "CHƯƠNG TRÌNH",
    "BIÊN BẢN",
    "GIẤY MỜI",
    "THÔNG BÁO KẾT LUẬN",
)

RE_KHAN = re.compile(r"\A\s*(HỎA TỐC|HOẢ TỐC|THƯỢNG KHẨN|KHẨN)\s*\Z")
_RE_KHONG_CHU = re.compile(r"[^A-Za-zÀ-ỹĐđ]")
_RE_KHOANG_TRANG = re.compile(r"\s+")
_RE_NGOAC_CUOI = re.compile(r"\s*\(.*\)\s*\Z")
_RE_GACH_DAI = re.compile(r"[—–_\-]{3,}")
_RE_CO_CHU = re.compile(r"\S(?:[^\r\n]*\S)?")
_RE_UB = re.compile(r"\A(?:ỦY|UỶ)\s+BAN\s+NHÂN\s+DÂN\Z|\AHỘI\s+ĐỒNG\s+NHÂN\s+DÂN\Z", re.I)
_RE_DV = re.compile(r"\A(?:TỈNH|THÀNH\s+PHỐ|HUYỆN|QUẬN|THỊ\s+XÃ|XÃ|PHƯỜNG|ĐẶC\s+KHU)(?=\s|\Z)")

RE_MO = re.compile(
    r"\A\s*([-–+•]\s|\d{1,2}[.)]\s|[a-zđ][.)]\s|Điều\s+\d+|Chương\s+[IVXLC\d]+|Mục\s+\d+"
    r"|Phần\s+[IVXLC\d]+|Căn\s+cứ|Xét\b|Theo\s+đề\s+nghị|Theo\s+báo\s+cáo|Kính\s+gửi"
    r"|[IVXLC]+\.\s|N[ơo]i\s+nh[ậa]n|PH[ỤU]\s+L[ỤU]C|Phụ\s+lục\s)"
)
_RE_DIEN_DONG = re.compile(r"\A(.+?)\s+điện\s*:\s*\Z")
_RE_QUYET_DINH = re.compile(r"\AQUYẾT\s+(ĐỊNH|NGHỊ)\s*:\s*\Z")
_RE_CUOI_CAU = re.compile(r"(?:[.;:!?]|\./\.)\Z")
_RE_PHAN_CUOI_TACH = re.compile(r"\S(?:[^\r\n]*?\S)?(?=\s{3,}|\t|\Z)")
_RE_NOI_NHAN_DONG = re.compile(r"\A(N[ơo]i\s+nh[ậa]n\s*:)\s*(.*)\Z")
_RE_CHUC_VU_TIEN = re.compile(r"\A(?:KT|TM|TL|TUQ|Q)\.\s")
_RE_KW_CV = re.compile(
    r"(TRƯỞNG|TƯỚNG|CHỦ\s+TỊCH|CHỦ\s+NHIỆM|GIÁM\s+ĐỐC|PHÓ|CHÁNH|BÍ\s+THƯ|THƯ\s+KÝ"
    r"|ỦY\s+VIÊN|UỶ\s+VIÊN|CHỈ\s+HUY|TỔNG\s+CỤC|\A(?:KT|TM|TL|TUQ|Q)\.)"
)
_RE_HO_TEN_RONG = re.compile(r"\A(?:[A-ZĐÀ-Ỹ][a-zà-ỹđ]+\s?){2,5}\Z")
_RE_HO_TEN_CHAT = re.compile(r"\A(?:[A-ZĐ][a-zà-ỹđ]+\s){1,4}[A-ZĐ][a-zà-ỹđ]+\Z")
_RE_NGOAC_VUONG = re.compile(r"\A\[[^\]]+\]\Z")
_RE_NOI_NHAN_M = re.compile(r"^[ \t]*N[ơo]i\s+nh[ậa]n\s*:", re.M)
_RE_PHU_LUC_M = re.compile(r"^[ \t]*(PH[ỤU]\s+L[ỤU]C|Phụ\s+lục)(\s+[IVX\d]+)?\s*$", re.M)
_RE_RAC_DAU = re.compile(r"\A[\s:;.,`'\"“”‘’~_*•–—-]{1,3}")
_RE_RAC_CUOI = re.compile(r"[\s;.,`'\"“”‘’~_*•–—-]{1,3}\Z")
_RE_CAN_CU_LOAI = re.compile(r"\A(?:QUYẾT ĐỊNH|NGHỊ QUYẾT|CHỈ THỊ|QUY ĐỊNH|QUY CHẾ)\Z")
_RE_CAN_CU_MO = re.compile(r"\A(?:Căn\s+cứ|Xét|Theo\s+đề\s+nghị|Theo\s+báo\s+cáo)(?=\s|\Z)")
_RE_DIEU_MO = re.compile(r"\A(Điều\s+\d+\.)(.*)\Z")
_RE_MUC_LA_MA = re.compile(r"\A[IVXLC]+\.\s+\S")
_RE_KINH_GUI = re.compile(r"\AKính\s+gửi\s*:?\s*(.*)\Z")


def lech1(a: str, b: str) -> bool:
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < len(a) and i < len(b) and a[i] == b[i]:
        i += 1
    return a[i + 1:] == b[i + 1:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i:]


def loai_ten(s: str | None) -> str:
    t = _RE_NGOAC_CUOI.sub("", s or "").strip().upper()
    return t if t in TEN_LOAI else ""


def chu(s: str) -> str:
    return _RE_KHONG_CHU.sub("", s)


def hoa_het(s: str) -> bool:
    c = chu(s)
    return len(c) >= 3 and c == c.upper() and c != c.lower()


def gon(s: str) -> str:
    return _RE_KHOANG_TRANG.sub(" ", s).strip()


# ---------- 1. Phần đầu
def tach_dau(src: str) -> dict | None:
    D = src.split("\n")
    i0 = next((i for i, d in enumerate(D) if d.strip()), -1)
    if i0 < 0:
        return None
    k = i0
    while k < min(i0 + 3, len(D)) and not RE_QH.search(D[k]) and len(chu(D[k])) < 4:
        k += 1
    if not RE_QH.search(D[k] if k < len(D) else ""):
        kq = next((j for j, d in enumerate(D) if i0 < j <= i0 + 8 and RE_QH.search(d)), -1)
        if kq > 0 and all(len(d.strip()) < 60 for d in D[i0:kq]):
            k = kq
    if k < len(D) and RE_QH.search(D[k]):
        i0 = k
    if not RE_QH.search(D[i0]):
        return None

    it = -1
    for i in range(i0, min(i0 + 3, len(D))):
        if RE_TN.search(D[i]):
            it = i
            break
    if it < 0:
        return None

    iso = -1
    for i in range(it, min(it + 7, len(D))):
        if RE_SO.search(D[i]):
            iso = i
            break
    if iso < 0:
        return None

    ing = -1
    for i in range(it, min(iso + 3, len(D))):
        if RE_DDN.search(RE_TN.sub("", D[i], count=1)):
            ing = i
            break
    ic = max(iso, ing if ing >= 0 else iso)

    bd: list[int] = []
    p = 0
    for d in D:
        bd.append(p)
        p += len(d) + 1

    r: dict[str, dict] = {}
    cq: list[dict] = []
    for i in range(i0, ic + 1):
        d = D[i]
        lay: list[tuple[int, int]] = []
        for khoa, mau in (("qh", RE_QH), ("tn", RE_TN), ("so", RE_SO)):
            if khoa in r:
                continue
            m = mau.search(d)
            if m:
                r[khoa] = {"chu": gon(m.group(0)), "tu": bd[i] + m.start(), "den": bd[i] + m.end()}
                lay.append((m.start(), m.end()))
        if "dd" not in r:
            du = list(d)
            for a_i, b_i in lay:
                for j in range(a_i, b_i):
                    du[j] = "\u0000"
            s = "".join(du)
            m = RE_DDN.search(s.replace("\u0000", " "))
            if m:
                a_i = m.start()
                while a_i < len(s) and s[a_i].isspace():
                    a_i += 1
                r["dd"] = {"chu": gon(m.group(0)), "tu": bd[i] + a_i, "den": bd[i] + m.end()}
                lay.append((a_i, m.end()))
        lay.sort(key=lambda pair: pair[0])
        a_i = 0
        for x_i, y_i in lay + [(len(d), len(d))]:
            manh = d[a_i:x_i]
            manh_sach = _RE_GACH_DAI.sub(lambda m: " " * len(m.group(0)), manh)
            mm = _RE_CO_CHU.search(manh_sach)
            if mm:
                mm0 = mm.group(0)
                t = mm0.strip(" \t:`'")
                if len(t) >= 2:
                    off = mm0.find(t)
                    tu_cq = bd[i] + a_i + mm.start() + off
                    cq.append({"chu": gon(t), "tu": tu_cq, "den": tu_cq + len(t)})
            a_i = max(a_i, y_i)

    if not cq or len(cq) > 5 or "so" not in r or any(len(x["chu"]) > 90 for x in cq):
        return None

    for idx, x in enumerate(cq):
        x["dam"] = idx == len(cq) - 1
    for i in range(len(cq) - 1):
        if _RE_UB.search(cq[i]["chu"]) and _RE_DV.search(cq[i + 1]["chu"]):
            cq[i]["dam"] = True
            cq[i + 1]["dam"] = True

    den = bd[ic] + len(D[ic])
    return {
        "cq": cq,
        "so": r["so"],
        "qh": r.get("qh"),
        "tn": r.get("tn"),
        "dd": r.get("dd"),
        "tu": bd[i0],
        "den": den,
        "dong_cuoi": ic,
    }


# ---------- 2. Gộp dòng ngắt cứng thành đơn vị
def don_vi(src: str, tu: int, den: int) -> list[dict]:
    out: list[dict] = []
    cur: dict | None = None
    p = tu
    dongs = src[tu:den].split("\n")

    def thut(raw_line: str) -> int:
        return len(raw_line) - len(raw_line.lstrip())

    co_chu = [r for r in dongs if r.strip()]
    n_thut = sum(1 for r in co_chu if 2 <= thut(r) <= 14)
    n_sat = sum(1 for r in co_chu if thut(r) == 0)
    theo_thut = len(co_chu) >= 8 and n_thut >= 0.15 * len(co_chu) and n_sat >= 0.3 * len(co_chu)

    for raw in dongs:
        a = p
        b = p + len(raw)
        p = b + 1
        g = raw.strip()
        if not g:
            if cur is not None:
                out.append(cur)
                cur = None
            continue
        s = a + raw.find(g)
        e = s + len(g)
        m_dien = _RE_DIEN_DONG.match(g)
        moi = (
            bool(RE_MO.search(g))
            or (hoa_het(g) and len(g) > 3)
            or (bool(m_dien) and hoa_het(m_dien.group(1)))
            or bool(_RE_QUYET_DINH.match(g))
        )
        cuoi = cur["dong"][-1] if cur is not None else ""
        hoa_noi = (
            cur is not None
            and hoa_het(g)
            and hoa_het(cuoi)
            and len(cuoi) >= 45
            and not bool(re.search(r"[.;:!?]\Z", cuoi))
            and not bool(RE_MO.search(g))
        )
        giua_noi = (
            theo_thut
            and cur is not None
            and thut(raw) > 8
            and cur["thut"] > 8
            and not hoa_het(g)
            and not hoa_het(cuoi)
            and not bool(re.search(r"[.;:!?]\Z", cuoi))
        )
        if cur is not None:
            if theo_thut:
                truoc_xong = (thut(raw) >= 2 and not giua_noi) or (hoa_het(cuoi) and not hoa_noi)
            else:
                truoc_xong = bool(_RE_CUOI_CAU.search(cuoi)) or hoa_het(cuoi)
        else:
            truoc_xong = False

        if cur is None or (moi and not hoa_noi) or truoc_xong:
            if cur is not None:
                out.append(cur)
            cur = {"dong": [g], "tu": s, "den": e, "thut": thut(raw)}
        else:
            cur["dong"].append(g)
            cur["den"] = e

    if cur is not None:
        out.append(cur)
    return [
        {
            "chu": _RE_KHOANG_TRANG.sub(" ", " ".join(u["dong"])),
            "tu": u["tu"],
            "den": u["den"],
            "so_dong": len(u["dong"]),
        }
        for u in out
    ]


# ---------- 3. Phần cuối: nơi nhận và người ký
def _la_chuc_vu(x: str) -> bool:
    x = x.strip()
    return bool(_RE_CHUC_VU_TIEN.match(x)) or (
        hoa_het(x) and x == x.upper() and not bool(re.match(r"Lưu", x, re.I)) and len(x) >= 4
    )


def _la_chuc_danh(x: str) -> bool:
    x = x.strip()
    return _la_chuc_vu(x) and not x.endswith((",", ";")) and bool(_RE_KW_CV.search(x))


def _ben_phai(x: str) -> bool:
    x = x.strip()
    c = chu(x)
    return bool(c) and (
        (c == c.upper() and not x.endswith((",", ";")) and (bool(_RE_KW_CV.search(x)) or "," not in x))
        or bool(_RE_NGOAC_VUONG.match(x))
        or bool(_RE_HO_TEN_RONG.match(x))
    )


def tach_cuoi(src: str, tu: int, den: int) -> dict:
    trai: list[dict] = []
    phai: list[dict] = []
    p = tu
    for raw in src[tu:den].split("\n"):
        a0 = p
        p += len(raw) + 1
        if not raw.strip():
            continue
        phan: list[dict] = []
        for m in _RE_PHAN_CUOI_TACH.finditer(raw):
            if m.group(0).strip():
                phan.append({"chu": m.group(0), "tu": a0 + m.start(), "den": a0 + m.end()})
        if not phan:
            continue
        dau = phan[0]
        mn = _RE_NOI_NHAN_DONG.match(dau["chu"])
        if mn:
            trai.append({"vai": "nn_tieu", "chu": mn.group(1), "tu": dau["tu"], "den": dau["tu"] + len(mn.group(1))})
            if mn.group(2):
                o = {"chu": mn.group(2), "tu": dau["den"] - len(mn.group(2)), "den": dau["den"]}
                if _la_chuc_danh(mn.group(2)):
                    phai.append(o)
                else:
                    trai.append({"vai": "nn", **o})
        elif dau["chu"].startswith(("-", "–", "+")):
            tach = None
            if not re.match(r"[-–+]\s*Lưu\s*:", dau["chu"]):
                for mm in re.finditer(r"[;.)]\s+", dau["chu"]):
                    sau = dau["chu"][mm.end():]
                    if _la_chuc_danh(sau):
                        tach = (dau["chu"][:mm.start() + 1], sau)
                        break
            if tach:
                trai.append({"vai": "nn", "chu": tach[0], "tu": dau["tu"], "den": dau["tu"] + len(tach[0])})
                phai.append({"chu": tach[1], "tu": dau["den"] - len(tach[1]), "den": dau["den"]})
            else:
                trai.append({"vai": "nn", **dau})
        elif (
            trai
            and re.match(r"[-–+]?\s*Lưu\s*:", trai[-1]["chu"])
            and not _la_chuc_danh(dau["chu"])
            and not _RE_NGOAC_VUONG.match(dau["chu"].strip())
            and (
                not _ben_phai(dau["chu"])
                or ((len(raw) - len(raw.lstrip())) < 20 and not phan[1:])
                or any(_RE_NGOAC_VUONG.match(x["chu"].strip()) for x in phai)
            )
        ):
            trai.append({"vai": "nn_o12", **dau})
        elif (
            trai
            and trai[-1]["vai"] == "nn"
            and trai[-1]["chu"].strip().endswith(",")
            and not _la_chuc_danh(dau["chu"])
            and not _RE_NGOAC_VUONG.match(dau["chu"].strip())
        ):
            t = trai[-1]
            t["chu"] += " " + dau["chu"].strip()
            t["den"] = dau["den"]
        elif _ben_phai(dau["chu"]):
            phai.append(dau)
        elif trai and trai[-1]["vai"] == "nn":
            t = trai[-1]
            t["chu"] += " " + dau["chu"].strip()
            t["den"] = dau["den"]
        else:
            trai.append({"vai": "nn", **dau})
        for x in phan[1:]:
            phai.append(x)

    ky = [{**x, "chu": gon(x["chu"])} for x in phai]
    ho_ten = None
    if trai:
        t = trai[-1]
        ten = t["vai"] == "nn_o12" and bool(_RE_HO_TEN_CHAT.match(t["chu"].strip()))
        if ten and not ky:
            trai.pop()
            ky.append({**t, "chu": gon(t["chu"])})
        elif ten and ky and not any(
            _RE_NGOAC_VUONG.match(x["chu"]) or (not hoa_het(x["chu"]) and _RE_HO_TEN_RONG.match(x["chu"]))
            for x in ky
        ):
            trai.pop()
            ky.append({**t, "chu": gon(t["chu"])})
    if ky:
        c = ky[-1]
        if _RE_NGOAC_VUONG.match(c["chu"]) or (not hoa_het(c["chu"]) and _RE_HO_TEN_RONG.match(c["chu"])):
            ho_ten = ky.pop()

    return {"nn": [{**x, "chu": gon(x["chu"])} for x in trai], "ky": ky, "hoTen": ho_ten}


# ---------- 4. Toàn văn
def dung(src: str | None, loai: str = "") -> dict:
    src = src or ""
    ghi: list[str] = []
    dau = tach_dau(src)
    tu_than = dau["den"] if dau else 0

    mN = _RE_NOI_NHAN_M.search(src[tu_than:])
    iN = (tu_than + mN.start()) if mN else len(src)

    iPL = len(src)
    if mN:
        mp = _RE_PHU_LUC_M.search(src[iN:])
        if mp:
            iPL = iN + mp.start()
        dong = src[iN:iPL].split("\n")
        q = iN
        thay_ten = False
        for d_line in dong:
            x = d_line.replace("\f", "").strip()
            if thay_ten and x and (
                "\f" in src[iN:q]
                or (hoa_het(x) and x == x.upper() and len(x) >= 15 and not _RE_KW_CV.search(x))
            ):
                iPL = q
                ghi.append("phu_luc_khong_tieu_de")
                break
            if _RE_NGOAC_VUONG.match(x) or _RE_HO_TEN_CHAT.match(x):
                thay_ten = True
            q += len(d_line) + 1

    DV = don_vi(src, tu_than, iN)
    ten_mong = loai_ten(loai)
    sai_ten_loai = None
    khoi: list[dict] = []
    trang_thai = 0
    so_ty = 0
    dien: dict | None = None
    kg: dict | None = None
    vv: dict | None = None
    khan: dict | None = None
    da_co_than = False
    co_ten_loai = False

    i = 0
    while i < len(DV):
        u = DV[i]
        g = u["chu"]
        if not co_ten_loai and not da_co_than:
            g2 = re.sub(r"\A[—–_\-]{3,}\s*", "", g, count=1)
            if g2 != g and any(g2 == t or g2 == t + ":" for t in TEN_LOAI):
                g = g2
        if not da_co_than and not co_ten_loai and not vv and re.match(r"V/v\b", g):
            vv = {"vai": "vv", **u}
            j = i + 1
            while (
                j < len(DV)
                and not RE_MO.search(DV[j]["chu"])
                and not re.match(r"Kính\s+gửi", DV[j]["chu"])
                and len(DV[j]["chu"]) < 120
                and not vv["chu"].endswith((".", ":"))
                and re.fullmatch(r"[ \t]*\n?[ \t]*", src[vv["den"]:DV[j]["tu"]])
            ):
                vv["chu"] += " " + DV[j]["chu"]
                vv["den"] = DV[j]["den"]
                j += 1
            i = j
            continue
        if re.fullmatch(r"\d{1,3}", g):
            khoi.append({"vai": "doan", "so_trang": True, **u})
            i += 1
            continue
        if not da_co_than and RE_KHAN.match(g):
            khan = {"vai": "khan", **u}
            i += 1
            continue
        if (
            not co_ten_loai
            and not da_co_than
            and len(g) >= 6
            and g == g.upper()
            and not any(g == t or g == t + ":" for t in TEN_LOAI)
        ):
            gn = nfc(g)
            if gn.endswith(":"):
                gn = gn[:-1]
            dung_ten = ten_mong if (ten_mong and lech1(gn, ten_mong)) else next((t for t in TEN_LOAI if lech1(gn, t)), None)
            if dung_ten:
                sai_ten_loai = {"chu": u["chu"], "dung": dung_ten}
                khoi.append({"vai": "ten_loai", **u})
                co_ten_loai = True
                trang_thai = 1
                i += 1
                continue
        gs = _RE_RAC_CUOI.sub("", _RE_RAC_DAU.sub("", g, count=1), count=1).strip()
        if not co_ten_loai and not da_co_than and any(g == t or g == t + ":" or gs == t or gs == t + ":" for t in TEN_LOAI):
            khoi.append({"vai": "ten_loai", **u})
            co_ten_loai = True
            trang_thai = 1
            i += 1
            continue
        if trang_thai == 1:
            la_ty = (
                not re.match(r"(?:Căn\s+cứ|Kính\s+gửi|Xét|Theo|Thực\s+hiện|Ngày\s+\d)", g)
                and not re.match(r"[-–+]\s", g)
                and not (hoa_het(g) and g == g.upper())
                and not g.endswith((":", "."))
                and len(g) <= 320
                and (
                    so_ty == 0
                    or (
                        so_ty <= 3
                        and len(g) <= 110
                        and not re.search(r"\n[ \t]*\n", src[khoi[-1]["den"]:u["tu"]])
                    )
                )
            )
            if la_ty:
                tr = khoi[-1] if khoi else None
                if tr and tr["vai"] == "trich_yeu":
                    tr["chu"] += " " + g
                    tr["den"] = u["den"]
                else:
                    khoi.append({"vai": "trich_yeu", **u})
                so_ty += 1
                i += 1
                continue
            trang_thai = 2

        mD = _RE_DIEN_DONG.match(g)
        if mD and hoa_het(mD.group(1)) and mD.group(1) == mD.group(1).upper():
            dien = {"vai": "dien", "chu": g, "tu": u["tu"], "den": u["den"], "muc": []}
            khoi.append(dien)
            i += 1
            continue
        if dien is not None and dien.get("mo") is not False and re.match(r"[-–]\s", g):
            dien["muc"].append(dict(u))
            dien["den"] = u["den"]
            if g.endswith("."):
                dien["mo"] = False
            i += 1
            continue
        if dien is not None:
            dien["mo"] = False

        mK = _RE_KINH_GUI.match(g)
        if mK:
            kg = {"vai": "kinh_gui", "chu": g, "tu": u["tu"], "den": u["den"], "mot": mK.group(1) or "", "muc": []}
            khoi.append(kg)
            if re.match(r"[-–]\s", kg["mot"]) and u["so_dong"] == 1:
                t_pos = u["den"] - len(kg["mot"])
                kg["muc"].append({"chu": kg["mot"], "tu": t_pos, "den": u["den"]})
                kg["chu"] = g[:len(g) - len(kg["mot"])].rstrip()
                kg["den"] = t_pos
                kg["mot"] = ""
                kg["dua_xuong"] = True
            i += 1
            continue
        if kg is not None and kg.get("mo") is not False and re.match(r"[-–]\s", g) and not kg["mot"]:
            kg["muc"].append(dict(u))
            kg["den"] = u["den"]
            if g.endswith("."):
                kg["mo"] = False
            i += 1
            continue
        if kg is not None:
            kg["mo"] = False

        if _RE_QUYET_DINH.match(g):
            khoi.append({"vai": "menh_lenh", **u})
            da_co_than = True
            i += 1
            continue
        if co_ten_loai and not da_co_than:
            tl_chu = (
                sai_ten_loai["dung"]
                if sai_ten_loai
                else re.sub(
                    r"\A[—–_\-]{3,}\s*",
                    "",
                    (next((b for b in khoi if b["vai"] == "ten_loai"), {}) or {}).get("chu") or ten_mong,
                    count=1,
                )
            )
            if _RE_CAN_CU_LOAI.match(tl_chu) and _RE_CAN_CU_MO.match(g):
                khoi.append({"vai": "can_cu", **u})
                i += 1
                continue
        if hoa_het(g) and len(g) > 3 and g == g.upper():
            khoi.append({"vai": "chu_the" if (not da_co_than and co_ten_loai) else "muc", **u})
            i += 1
            continue
        mDi = _RE_DIEU_MO.match(g)
        if mDi:
            phan2 = mDi.group(2).strip()
            tieu_de = len(phan2) > 0 and len(phan2) < 120 and not phan2.endswith((".", ";", ":"))
            khoi.append({"vai": "dieu", "nhan": g if tieu_de else mDi.group(1), **u})
            da_co_than = True
            i += 1
            continue
        if _RE_MUC_LA_MA.match(g) and len(g) < 160 and not g.endswith((".", ";")):
            khoi.append({"vai": "muc_la_ma", **u})
            da_co_than = True
            i += 1
            continue
        khoi.append({"vai": "doan", **u})
        da_co_than = True
        i += 1

    if dau and dau["tu"] > 0 and src[:dau["tu"]].strip():
        rac = [{"vai": "doan", "rac_dau": True, **u} for u in don_vi(src, 0, dau["tu"])]
        khoi = rac + khoi
    for b in khoi:
        b.pop("mo", None)
        b.pop("so_dong", None)

    cuoi = tach_cuoi(src, iN, iPL) if mN else None
    phu_luc = (
        [{"vai": "pl_tieu" if (hoa_het(u["chu"]) or re.match(r"Phụ\s+lục", u["chu"])) else "doan", **u} for u in don_vi(src, iPL, len(src))]
        if iPL < len(src)
        else []
    )

    if not dau:
        ghi.append("khong_nhan_ra_phan_dau")
    if not mN:
        ghi.append("khong_co_noi_nhan")
    if cuoi and not cuoi["ky"]:
        ghi.append("thieu_chuc_vu_nguoi_ky")
    if dau and dau["dd"] and re.search(r"\[[^\]]+\]", dau["dd"]["chu"]):
        ghi.append("dia_danh_la_cho_trong")
    if cuoi and len(cuoi["ky"]) > 4:
        ghi.append("khoi_ky_dai")

    return {
        "dau": dau,
        "vv": vv,
        "khan": khan,
        "khoi": khoi,
        "cuoi": cuoi,
        "phuLuc": phu_luc,
        "ghi": ghi,
        "saiTenLoai": sai_ten_loai,
        "dai": len(src),
    }


# ---------- 5. Danh sách khối gửi xuat_docx.tao_khoi()
def khoi_docx(cay_hoac_chu: dict | str, loai: str = "") -> list[dict]:
    """Nhận cây từ dung() hoặc chuỗi văn bản, trả danh sách khối đúng định dạng xuat_docx.tao_khoi()."""
    cay = dung(cay_hoac_chu, loai) if isinstance(cay_hoac_chu, str) else cay_hoac_chu
    X: list[dict] = []
    d = cay.get("dau")
    if d:
        X.append({
            "vai": "dau",
            "cq": [{"chu": nfc(x["chu"]), "dam": x["dam"]} for x in d["cq"]],
            "so": nfc(d["so"]["chu"]),
            "qh": nfc(d["qh"]["chu"]) if d.get("qh") else "",
            "tn": nfc(d["tn"]["chu"]) if d.get("tn") else "",
            "dd": nfc(d["dd"]["chu"]) if d.get("dd") else "",
            "vv": nfc(cay["vv"]["chu"]) if cay.get("vv") else "",
            "khan": nfc(cay["khan"]["chu"]) if cay.get("khan") else "",
        })
    elif cay.get("vv"):
        X.append({"vai": "doan_trai", "chu": nfc(cay["vv"]["chu"])})

    for b in cay.get("khoi") or []:
        vai = b["vai"]
        if vai == "kinh_gui":
            X.append({
                "vai": "kinh_gui",
                "chu": nfc(b["chu"]),
                "mot": nfc(b["mot"]),
                "muc": [nfc(x["chu"]) for x in b["muc"]],
            })
        elif vai == "dien":
            X.append({
                "vai": "dien",
                "chu": nfc(b["chu"]),
                "muc": [nfc(x["chu"]) for x in b["muc"]],
            })
        elif vai == "dieu":
            X.append({"vai": "dieu", "nhan": nfc(b["nhan"]), "chu": nfc(b["chu"])})
        else:
            X.append({"vai": vai, "chu": nfc(b["chu"])})

    cuoi = cay.get("cuoi")
    if cuoi:
        X.append({
            "vai": "cuoi",
            "nn": [{"vai": x["vai"], "chu": nfc(x["chu"])} for x in cuoi["nn"]],
            "ky": [nfc(x["chu"]) for x in cuoi["ky"]],
            "ho_ten": nfc(cuoi["hoTen"]["chu"]) if cuoi.get("hoTen") else "",
        })

    for b in cay.get("phuLuc") or []:
        X.append({"vai": b["vai"], "chu": nfc(b["chu"])})
    return X


def chu_trong_cay(cay: dict) -> str:
    t: list[str] = []
    d = cay.get("dau")
    if d:
        for x in d["cq"]:
            t.append(x["chu"])
        for k in ("qh", "tn", "so", "dd"):
            if d.get(k):
                t.append(d[k]["chu"])
    if cay.get("vv"):
        t.append(cay["vv"]["chu"])
    if cay.get("khan"):
        t.append(cay["khan"]["chu"])
    for b in cay.get("khoi") or []:
        if b["vai"] == "kinh_gui" and b["muc"] and not b["mot"]:
            t.append(b["chu"])
            for x in b["muc"]:
                t.append(x["chu"])
        elif b["vai"] == "dien":
            t.append(b["chu"])
            for x in b["muc"]:
                t.append(x["chu"])
        else:
            t.append(b["chu"])
    cuoi = cay.get("cuoi")
    if cuoi:
        for x in cuoi["nn"]:
            t.append(x["chu"])
        for x in cuoi["ky"]:
            t.append(x["chu"])
        if cuoi.get("hoTen"):
            t.append(cuoi["hoTen"]["chu"])
    for b in cay.get("phuLuc") or []:
        t.append(b["chu"])
    return " ".join(t)
