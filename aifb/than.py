"""Sinh phần thân văn bản dạng JSON, đọc JSON dở, kiểm thân và chuyển nguyên văn (aifb/than.py).

Bám mục 4, mục 5 và mục 8 của THIET-KE-SOAN-KHUNG.md:
- Tắt LoRA (scale 0) khi soạn; mã tự viết câu mở đầu cho Công văn, Thông báo, Công điện.
- json_schema:
  - Công văn, Thông báo, Công điện: {"muc": [str, 1..8]} (bỏ mo_dau và ket).
  - Quyết định (cá biệt): {"dieu": [str, 1..6]} chỉ cho phần nội dung (mã tự ghép dieuThiHanh làm điều cuối).
- Đọc JSON dở an toàn khi đang stream để ghép ngay vào khung (chu.toanVan).
- Kiểm thân 4 mã (tu_them, bo_sot, trung_y, dong_la) cộng kiem.ky.thieu_ten:
  - tu_them bắt thêm: viện dẫn Điều/khoản/điểm ngoài đầu vào (trừ số điều của chính quyết định không kèm tên văn bản),
    tên Luật/Nghị định/Thông tư/Nghị quyết/Quyết định số ngoài đầu vào, mục/điều có độ phủ từ nội dung < 0,5,
    và điều hiệu lực/trách nhiệm thi hành tự thêm trong Quyết định.
  - trung_y bắt thêm: mục diễn đạt lại mục khác hoặc nhắc lại trách nhiệm đã giao.
- Sinh lại đúng một lần kèm danh sách lỗi; còn trung_y thì bỏ mục trùng; còn lỗi khác thì chuyển nguyen_van.
"""
from __future__ import annotations

import datetime
import json
import re
import unicodedata

import khung

HE_SOAN_THAN = (
    "Bạn là trợ lý soạn thảo phần thân văn bản hành chính Việt Nam theo Nghị định 30/2020/NĐ-CP.\n"
    "Quy tắc bắt buộc:\n"
    "1. Chỉ trả về đúng một đối tượng JSON hợp lệ theo lược đồ được yêu cầu, không giải thích thêm.\n"
    "2. KHÔNG viết Quốc hiệu, Tiêu ngữ, tên cơ quan ban hành, số ký hiệu, địa danh, ngày ban hành, "
    "tên loại, trích yếu, Kính gửi, căn cứ, câu mở đầu, câu kết, Nơi nhận, chức vụ ký, họ tên người ký hay dấu './.'.\n"
    "3. Chỉ diễn đạt lại cho trang trọng, mạch lạc và sắp xếp ý từ mục \"Nội dung chính\" mà người dùng cung cấp.\n"
    "4. Tuyệt đối KHÔNG tự thêm việc mới, KHÔNG thêm tên người, tên cơ quan, đơn vị, số liệu, mốc ngày, "
    "KHÔNG tự thêm viện dẫn Điều, khoản, điểm hay tên Luật, Nghị định, Thông tư, Nghị quyết, Quyết định số nào không có trong đầu vào.\n"
    "5. Đối với Quyết định: chỉ viết các điều nội dung từ \"Nội dung chính\"; TUYỆT ĐỐI KHÔNG viết điều hiệu lực thi hành, "
    "điều trách nhiệm thi hành, lời khen ngợi, dặn dò hay nhận xét chủ quan (hệ thống tự ghép điều thi hành ở cuối).\n"
    "6. Giữ đầy đủ mọi số liệu, ngày tháng, tên cơ quan, tên người đã nêu trong \"Nội dung chính\".\n"
    "7. Không lặp ý giữa các mục/điều, không viết thêm mục/điều chỉ để nhắc lại trách nhiệm đã giao ở mục/điều trước.\n"
    "8. Không dùng chỗ trống kiểu [Họ và tên], dấu ba chấm '…', ký tự nước ngoài, ký hiệu Markdown, "
    "không viết dòng in hoa toàn bộ."
)

MA_THAN_LOI = (
    "kiem.than.tu_them",
    "kiem.than.bo_sot",
    "kiem.than.trung_y",
    "kiem.than.dong_la",
)

MA_THAN_CHUYEN_NGUYEN_VAN = (
    "kiem.than.tu_them",
    "kiem.than.bo_sot",
    "kiem.than.dong_la",
)


# ======================================================================================
# 1. json_schema và lời nhắc
# ======================================================================================
def json_schema_cho_loai(loai_van_ban: str) -> dict:
    """Trả json_schema cho llama-server theo mục 8 thiết kế."""
    if loai_van_ban == "Quyết định (cá biệt)":
        return {
            "type": "object",
            "properties": {
                "dieu": {
                    "type": "array",
                    "items": {"type": "string", "minLength": 5},
                    "minItems": 1,
                    "maxItems": 6,
                }
            },
            "required": ["dieu"],
            "additionalProperties": False,
        }
    return {
        "type": "object",
        "properties": {
            "muc": {
                "type": "array",
                "items": {"type": "string", "minLength": 5},
                "minItems": 1,
                "maxItems": 8,
            },
        },
        "required": ["muc"],
        "additionalProperties": False,
    }


_RE_DAU_VAI_QWEN = re.compile(r"<\|[^|\n]{0,40}\|>")
_RE_THE_THINK = re.compile(r"</?think>", re.I)
_RE_KY_TU_CAM_JSON = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff\ufffe\uffff\u202a-\u202e\u2066-\u2069\u200e\u200f]")
NGAN_SACH_PROMPT_TOI_DA = 9000


def co_surrogate_co_lap(s: str) -> bool:
    return any(0xD800 <= ord(c) <= 0xDFFF for c in s)


def vo_hieu_dau_vai(s: str | None) -> str:
    """Vô hiệu hóa các thẻ chuyển vai/điều khiển của khuôn chat Qwen3 trước khi ghép vào prompt."""
    if not s:
        return ""
    t = khung.lam_sach_chuoi_an_toan(s)
    t = _RE_DAU_VAI_QWEN.sub(lambda m: m.group(0).replace("<|", "< |").replace("|>", "| >"), t)
    t = t.replace("<|", "< |").replace("|>", "| >")
    t = _RE_THE_THINK.sub(lambda m: m.group(0).replace("<", "< ").replace(">", " >"), t)
    return t


def _ds_chuoi(v) -> list[str]:
    if not v:
        return []
    if isinstance(v, str):
        return [x.strip() for x in v.splitlines() if x.strip()]
    return [str(x).strip() for x in v if str(x).strip()]


def tao_loi_nhac(truong: dict, ds_loi_cu: list[dict] | None = None) -> str:
    """Dựng lời nhắc phần người dùng từ biểu mẫu (và danh sách lỗi nếu là lần sinh lại)."""
    loai = vo_hieu_dau_vai(str(truong.get("loaiVanBan") or "").strip())
    co_quan = vo_hieu_dau_vai(" ".join(str(truong.get("coQuan") or "").splitlines()).strip())
    ngay = vo_hieu_dau_vai(str(truong.get("ngay") or "").strip())
    trich_yeu = vo_hieu_dau_vai(str(truong.get("trichYeu") or "").strip())
    noi_dung = vo_hieu_dau_vai(str(truong.get("noiDungChinh") or "").strip())
    kinh_gui = [vo_hieu_dau_vai(x) for x in _ds_chuoi(truong.get("kinhGui"))]
    can_cu = [vo_hieu_dau_vai(x) for x in _ds_chuoi(truong.get("canCu"))]

    def _xay_prompt(kg_list: list[str], cc_list: list[str]) -> str:
        dong = [
            f"Hãy soạn PHẦN THÂN cho văn bản loại \"{loai}\" với thông tin đầu vào sau:",
            f"- Cơ quan ban hành: {co_quan}",
            f"- Ngày ban hành: {ngay}",
            f"- Trích yếu: {trich_yeu}",
        ]
        if kg_list:
            dong.append("- Nơi nhận chính (Kính gửi / điện, chỉ để tham khảo bối cảnh; KHÔNG tự thêm đối tượng giao việc không có trong Nội dung chính): " + "; ".join(kg_list))
        if cc_list:
            dong.append("- Căn cứ đã có ở khung: " + "; ".join(cc_list))
        dong.append(f"- Nội dung chính người dùng cung cấp:\n{noi_dung}")
        dong.append("")

        if loai == "Quyết định (cá biệt)":
            dong.append(
                "Yêu cầu định dạng JSON {\"dieu\": [...]} (1 đến 6 điều nội dung):\n"
                "- Không tự ghi số điều \"Điều 1.\", \"Điều 2.\" ở đầu mỗi phần tử vì hệ thống sẽ tự đánh số; "
                "TUYỆT ĐỐI KHÔNG cắt bỏ các động từ mở đầu như \"Điều động\", \"Thành lập\", \"Phê duyệt\", \"Tặng\", \"Giao\", \"Bổ nhiệm\", \"Thu hồi\" (từ \"Điều động\" là động từ, KHÔNG phải số điều \"Điều 1.\").\n"
                "- Chỉ thể hiện đúng và đủ các nội dung trong \"Nội dung chính\"; giữ nguyên dấu phẩy, mọi động từ giao việc/mệnh lệnh, mọi số liệu, ngày tháng, tên cơ quan, tên người và ý phủ định (\"không\", \"cấm\"...).\n"
                "- Không tách rời chủ thể (cơ quan, đơn vị) khỏi nhiệm vụ hay thời hạn của chính câu đó thành điều thiếu chủ ngữ.\n"
                "- TUYỆT ĐỐI KHÔNG viết điều hiệu lực thi hành, điều trách nhiệm thi hành, lời khen ngợi, dặn dò hay nhận xét chủ quan (hệ thống tự ghép điều thi hành làm điều cuối).\n"
                "- Không viện dẫn thêm Điều, khoản, điểm hay tên Luật, Nghị định, Thông tư, Nghị quyết, Quyết định số nào ngoài đầu vào.\n"
                "- Không viết thêm điều chỉ để nhắc lại trách nhiệm đã giao ở điều trước."
            )
        else:
            dong_cong_dien = (
                "- Riêng Công điện: hệ thống đã tự mở đầu bằng \"<Chủ thể> yêu cầu:\", nên KHÔNG lặp lại từ \"Yêu cầu\" ở đầu mỗi mục.\n"
                if loai == "Công điện"
                else ""
            )
            dong.append(
                "Yêu cầu định dạng JSON {\"muc\": [...]} (1 đến 8 mục):\n"
                "- Hệ thống đã tự viết câu mở đầu và dấu './.', nên KHÔNG viết câu mở đầu, KHÔNG viết câu kết và KHÔNG viết './.'.\n"
                + dong_cong_dien
                + "- Không tự ghi số thứ tự \"1.\", \"2.\" ở đầu mỗi phần tử vì hệ thống sẽ tự đánh số.\n"
                "- Giữ nguyên các động từ mở câu như \"Giao\", \"Đề nghị\" (trừ lặp \"Yêu cầu\" ở Công điện), giữ nguyên dấu phẩy và ý phủ định (\"không\", \"cấm\"...) từ \"Nội dung chính\".\n"
                "- Không tách rời chủ thể (cơ quan, đơn vị) khỏi nhiệm vụ, thời hạn hay địa điểm của chính câu đó thành mục thiếu chủ ngữ.\n"
                "- Mỗi mục trình bày một ý riêng từ \"Nội dung chính\", không diễn đạt lại mục khác và không nhắc lại trách nhiệm đã giao.\n"
                "- Giữ đầy đủ mọi số liệu, ngày tháng, tên cơ quan, tên người trong \"Nội dung chính\" và TUYỆT ĐỐI không thêm bất kỳ tên người, cơ quan, đối tượng giao việc, số liệu, ngày tháng hay văn bản viện dẫn nào ngoài \"Nội dung chính\"."
            )

        if ds_loi_cu:
            dong.append("")
            dong.append("Lần soạn trước bị phát hiện các lỗi sau, hãy sửa triệt để ở lần này:")
            for item in ds_loi_cu:
                ma_loi = item.get("ma", "")
                ts = item.get("thamSo") or {}
                chi_tiet = vo_hieu_dau_vai(str(ts.get("doiTuong") or ts.get("chiTiet") or ""))
                if ma_loi == "kiem.than.tu_them":
                    dong.append(f"- {ma_loi}: bỏ các thông tin tự thêm, đối tượng giao việc ngoài nội dung chính, viện dẫn ngoài đầu vào hoặc điều/mục ngoài nội dung chính ({chi_tiet}).")
                elif ma_loi == "kiem.than.bo_sot":
                    dong.append(f"- {ma_loi}: bổ sung đầy đủ các động từ mở câu, ý phủ định, tên người, số liệu, ngày tháng, cơ quan bị thiếu hoặc sai gắn kết ({chi_tiet}).")
                elif ma_loi == "kiem.than.trung_y":
                    dong.append(f"- {ma_loi}: bỏ các mục/điều trùng ý, diễn đạt lại hoặc nhắc lại trách nhiệm đã giao ({chi_tiet}).")
                elif ma_loi == "kiem.than.dong_la":
                    dong.append(f"- {ma_loi}: xóa dòng in hoa toàn bộ, chỗ trống [...], dấu '…' hoặc ký tự lạ ({chi_tiet}).")
                else:
                    dong.append(f"- {ma_loi}: {chi_tiet}")

        return "\n".join(dong)

    p = _xay_prompt(kinh_gui, can_cu)
    if len(p) <= NGAN_SACH_PROMPT_TOI_DA:
        return p
    # Giữ trọn Nội dung chính; rút gọn căn cứ và kính gửi (đã có ở khung cố định) để luôn nằm gọn trong context 8192 token
    cc_gon = [x[:160] + ("..." if len(x) > 160 else "") for x in can_cu[:8]]
    p = _xay_prompt(kinh_gui[:10], cc_gon)
    if len(p) <= NGAN_SACH_PROMPT_TOI_DA:
        return p
    p = _xay_prompt(kinh_gui[:5], cc_gon[:3])
    if len(p) <= NGAN_SACH_PROMPT_TOI_DA:
        return p
    return _xay_prompt([], [])


# ======================================================================================
# 2. Đọc JSON dở an toàn khi đang stream
# ======================================================================================
_ESCAPE_MAP = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}


def _doc_chuoi_json(s: str, i: int) -> tuple[str, int, bool]:
    """Đọc một chuỗi JSON bắt đầu từ vị trí dấu ngoặc kép i. Trả (giá_trị, vị_trí_sau, đã_đóng)."""
    n = len(s)
    if i >= n or s[i] != '"':
        return "", i, False
    i += 1
    out: list[str] = []
    while i < n:
        ch = s[i]
        if ch == '"':
            return khung.lam_sach_chuoi_an_toan("".join(out)), i + 1, True
        if ch == "\\":
            if i + 1 >= n:
                return khung.lam_sach_chuoi_an_toan("".join(out)), n, False
            nxt = s[i + 1]
            if nxt in _ESCAPE_MAP:
                out.append(_ESCAPE_MAP[nxt])
                i += 2
            elif nxt == "u":
                if i + 6 <= n:
                    hex_part = s[i + 2 : i + 6]
                    try:
                        code = int(hex_part, 16)
                        # Ghép cặp surrogate UTF-16 hợp lệ; bỏ qua surrogate cô lập để không làm hỏng UTF-8
                        if 0xD800 <= code <= 0xDBFF:
                            if i + 12 <= n and s[i + 6 : i + 8] == "\\u":
                                try:
                                    low = int(s[i + 8 : i + 12], 16)
                                    if 0xDC00 <= low <= 0xDFFF:
                                        cp = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)
                                        out.append(chr(cp))
                                        i += 12
                                        continue
                                except ValueError:
                                    pass
                            i += 6
                            continue
                        if 0xDC00 <= code <= 0xDFFF:
                            i += 6
                            continue
                        out.append(chr(code))
                        i += 6
                        continue
                    except ValueError:
                        pass
                return khung.lam_sach_chuoi_an_toan("".join(out)), n, False
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(ch)
            i += 1
    return khung.lam_sach_chuoi_an_toan("".join(out)), n, False


def _bo_khoang(s: str, i: int) -> int:
    n = len(s)
    while i < n and s[i] in " \t\r\n":
        i += 1
    return i


def _chuan_hoa_ket_qua_json(obj: dict, loai_van_ban: str) -> dict:
    if loai_van_ban == "Quyết định (cá biệt)":
        dieu = obj.get("dieu")
        if isinstance(dieu, list):
            return {"dieu": [khung.lam_sach_chuoi_an_toan(x) for x in dieu if isinstance(x, str)]}
        return {"dieu": []}
    muc_raw = obj.get("muc")
    muc = [khung.lam_sach_chuoi_an_toan(x) for x in muc_raw if isinstance(x, str)] if isinstance(muc_raw, list) else []
    return {"muc": muc}


def doc_json_do(chuoi_tho: str, loai_van_ban: str) -> dict:
    """Đọc an toàn chuỗi JSON đầy đủ hoặc đang stream dở, không bao giờ ném ngoại lệ."""
    s = (chuoi_tho or "").strip()
    if not s:
        return _chuan_hoa_ket_qua_json({}, loai_van_ban)

    try:
        d = json.loads(s)
        if isinstance(d, dict):
            return _chuan_hoa_ket_qua_json(d, loai_van_ban)
    except Exception:
        pass

    start = s.find("{")
    if start < 0:
        return _chuan_hoa_ket_qua_json({}, loai_van_ban)
    i = start + 1
    n = len(s)
    ket: dict = {}

    while i < n:
        i = _bo_khoang(s, i)
        if i >= n or s[i] == "}":
            break
        if s[i] == ",":
            i += 1
            continue
        if s[i] != '"':
            i += 1
            continue
        key, i, da_dong_key = _doc_chuoi_json(s, i)
        if not da_dong_key:
            break
        i = _bo_khoang(s, i)
        if i >= n or s[i] != ":":
            break
        i = _bo_khoang(s, i + 1)
        if i >= n:
            break
        if s[i] == '"':
            val, i, da_dong_val = _doc_chuoi_json(s, i)
            ket[key] = val
            if not da_dong_val:
                break
        elif s[i] == "[":
            i += 1
            arr: list[str] = []
            while i < n:
                i = _bo_khoang(s, i)
                if i >= n:
                    break
                if s[i] == "]":
                    i += 1
                    break
                if s[i] == ",":
                    i += 1
                    continue
                if s[i] == '"':
                    item, i, da_dong_item = _doc_chuoi_json(s, i)
                    arr.append(item)
                    if not da_dong_item:
                        break
                else:
                    i += 1
            ket[key] = arr
        else:
            while i < n and s[i] not in ",}":
                i += 1

    return _chuan_hoa_ket_qua_json(ket, loai_van_ban)


def doc_json_day_du(chuoi_tho: str, loai_van_ban: str) -> dict | None:
    """Đọc và kiểm chặt JSON hoàn chỉnh theo json_schema (khóa, kiểu, giới hạn 1..8 / 1..6, Unicode hợp lệ)."""
    s = (chuoi_tho or "").strip()
    if not s:
        return None
    try:
        d = json.loads(s)
    except Exception:
        return None
    if not isinstance(d, dict):
        return None

    la_qd = loai_van_ban == "Quyết định (cá biệt)"
    khoa_can = "dieu" if la_qd else "muc"
    toi_da_muc = 6 if la_qd else 8

    # Kiểm additionalProperties=false và đúng khóa bắt buộc
    if set(d.keys()) != {khoa_can}:
        return None
    arr = d.get(khoa_can)
    if not isinstance(arr, list) or not (1 <= len(arr) <= toi_da_muc):
        return None

    ds_sach: list[str] = []
    for item in arr:
        if not isinstance(item, str):
            return None
        if co_surrogate_co_lap(item) or _RE_KY_TU_CAM_JSON.search(item):
            return None
        nd = item.strip()
        if len(nd) < 5 or len(nd) > 4000:
            return None
        ds_sach.append(nd)
    return {khoa_can: ds_sach}


# ======================================================================================
# 3. Chuẩn hoá và trích thực thể cho kiểm thân (mục 5 và mục 8)
# ======================================================================================
_RE_NGAY_CHU = re.compile(
    r"ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})",
    re.I,
)
_RE_NGAY_SO = re.compile(
    r"(?<![\d/\-])(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})(?![\d/\-])"
)
_RE_NGAY_THANG_CHU = re.compile(
    r"ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})(?!\s+năm\s+\d{4})\b",
    re.I,
)
_RE_NGAY_THANG_SO = re.compile(
    r"(?<!\d)(?:ngày\s+)?(\d{1,2})/(\d{1,2})(?![/\d])",
    re.I,
)
_RE_KY_HIEU_VB = re.compile(
    r"(?<![\d/])(\d{1,5}|…|\.{3,})/(?:(\d{4})/)?([A-ZĐ]{1,8}\d{0,2}(?:-[A-ZĐa-zđ0-9&]{1,14}){1,3})"
)
_RE_KY_HIEU_THUONG = re.compile(
    r"(?<![\d/])(\d{1,5})/(\d{4})/([A-ZĐ]{2,10}\d{0,2}(?:-[A-ZĐa-zđ0-9&]{1,14}){0,3})"
)
_RE_SO_TU = re.compile(r"(?<![\w/.])(\d+(?:[.,]\d+)*)(?![\w/.])")

# Viện dẫn Điều, khoản, điểm và tên văn bản pháp quy (mục 8 điểm 5)
_RE_VIEN_DAN_DIEU = re.compile(r"\b[Đđ]iều\s+(\d{1,3})\b")
_RE_VIEN_DAN_KHOAN = re.compile(r"\b[Kk]hoản\s+(\d{1,3})\b")
_RE_VIEN_DAN_DIEM = re.compile(r"\b[Đđ]iểm\s+([a-zđ](?![A-Za-zÀ-ỹĐđ])|\d{1,2}(?![\d.,/%]))")
_RE_KEM_TEN_VB = re.compile(
    r"\A(?:\s*(?:,|và|của|tại|theo|trong|thuộc))*"
    r"\s*(?:(?:[Kk]hoản|[Đđ]iểm|[Mm]ục|[Cc]hương)\s+[\wđ]+\s*)*"
    r"(?:của\s+)?(?:Bộ\s+luật|Luật|Nghị\s+định|Thông\s+tư|Nghị\s+quyết|Pháp\s+lệnh|Quyết\s+định\s+số|Chỉ\s+thị)\b",
    re.I,
)
_RE_TEN_LUAT = re.compile(
    r"(?<!pháp\s)(?<!Pháp\s)\b((?:Bộ\s+luật|Luật)\s+(?:số\s+[\w/\-Đđ…\.]+|[A-ZĐÀ-Ỹ][^\n.;:()]{2,80}?))"
    r"(?=\s+(?:ngày\s+\d|năm\s+\d|số\s+\d|được\b|của\b|hiện\s+hành\b|có\s+hiệu\s+lực\b|"
    r"và\s+(?:các|những|quy)\b|theo\b|tại\b|trong\b|để\b|quy\s+định\b)|[.;:()\n]|\Z)"
)
_RE_TEN_VB_KHAC = re.compile(
    r"\b((?:Nghị\s+định|Thông\s+tư(?:\s+liên\s+tịch)?|Nghị\s+quyết)"
    r"(?:\s+số\s+[\w/\-Đđ…\.]+|\s+[A-ZĐÀ-Ỹ][^\n.;:()]{2,80}?)?)"
    r"(?=\s+(?:ngày\s+\d|năm\s+\d|của\b|về\b|quy\s+định\b|hướng\s+dẫn\b|hiện\s+hành\b)|[.;:()\n]|\Z)"
)
_RE_QD_SO = re.compile(r"\b(Quyết\s+định\s+số\s+[\w/\-Đđ…\.]+)", re.I)

# Điều hiệu lực / trách nhiệm thi hành bị cấm tự thêm trong Quyết định (mục 8 điểm 3)
_RE_DIEU_THI_HANH_CAM = re.compile(
    r"(?:có\s+hiệu\s+lực(?:\s+thi\s+hành)?|hiệu\s+lực\s+thi\s+hành|"
    r"chịu\s+trách\s+nhiệm\s+thi\s+hành\s+(?:văn\s+bản\s+)?quyết\s+định|"
    r"trách\s+nhiệm\s+thi\s+hành\s+(?:văn\s+bản\s+)?quyết\s+định)",
    re.I,
)

# Cụm từ nhắc lại trách nhiệm đã giao (mục 8 điểm 6)
_RE_NHAC_TRACH_NHIEM = re.compile(
    r"\b(?:chịu\s+trách\s+nhiệm|có\s+trách\s+nhiệm|trách\s+nhiệm\s+phối\s+hợp|"
    r"phối\s+hợp\s+với|tổ\s+chức\s+thực\s+hiện|theo\s+dõi,\s*kiểm\s+tra)\b",
    re.I,
)

# Từ hư và từ khung hành chính chung dùng khi tính độ phủ từ nội dung và trùng ý
# (KHÔNG đưa "định", "quy" vào đây để không làm mất nghĩa các động từ như "thẩm định", "định giá")
_TU_DUNG_NOI_DUNG = {
    "và", "của", "các", "có", "là", "để", "được", "phải", "cần", "trong", "ngoài",
    "với", "cho", "về", "tại", "theo", "từ", "đến", "này", "đó", "những", "một",
    "như", "sau", "trên", "dưới", "bằng", "do", "vì", "khi", "nếu", "thì", "mà",
    "nhưng", "hoặc", "hay", "cũng", "đã", "đang", "sẽ", "vẫn", "còn", "việc",
    "qua", "vào", "ra", "lại", "tỉnh", "thành", "phố", "xã", "phường", "cơ",
    "quan", "đơn", "vị", "thực", "hiện", "tổ", "chức", "trách", "nhiệm", "chịu",
    "phối", "hợp", "chủ", "trì", "nghiêm", "túc", "đầy", "đủ", "đúng",
    "liên", "thuộc",
}

# Động từ chỉ việc / mệnh lệnh mở đầu câu trong nội dung chính (R01, Claude #1, #3)
_DONG_TU_MO_CAU = (
    "điều động",
    "thành lập",
    "phê duyệt",
    "bổ nhiệm",
    "miễn nhiệm",
    "thu hồi",
    "hủy bỏ",
    "chấm dứt",
    "đình chỉ",
    "xử phạt",
    "cho phép",
    "chấp thuận",
    "khen thưởng",
    "kỷ luật",
    "ban hành",
    "đề nghị",
    "yêu cầu",
    "tặng",
    "giao",
    "cử",
)
_RE_PHU_DINH = re.compile(
    r"\b(?:tuyệt\s+đối\s+không|nghiêm\s+cấm|không\s+được|không\s+cho|không|cấm|chưa)\b",
    re.I,
)
_RE_CAP_SO_DOI_TUONG = re.compile(
    r"(?<![\w/.])(\d+(?:[.,]\d+)*)\s+([a-zà-ỹđ]{2,15}(?:\s+[a-zà-ỹđ]{2,15})?)",
    re.I,
)
_RE_DON_VI_HANH_CHINH_MO_RONG = re.compile(r"\b(?:đặc\s+khu|thị\s+xã|quận|huyện)\b", re.I)

# Họ phổ biến tiếng Việt để nhận diện tên người bị mô hình tự đưa vào
_HO_VIET = (
    "Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng",
    "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý", "Đinh", "Đoàn", "Trương", "Mai",
    "Tô", "Lương", "Trịnh", "Tạ", "Cao", "Chu", "Lâm", "Phùng", "Tăng", "Hà",
    "Thái", "Lưu", "Kiều", "Nghiêm", "Quách", "Vương", "Châu", "Đào", "Tống", "Thân",
    "La", "Bạch", "Từ", "Mạc", "Khúc", "Khổng", "Cù", "Uông", "Nông", "Triệu",
    "Lục", "Giang", "Hứa", "Tôn",
)
_RE_TEN_HO = re.compile(
    r"(?<![\wÀ-ỹĐđ])(" + "|".join(_HO_VIET) + r")(?:\s+[A-ZĐÀ-Ỹ][a-zà-ỹđ]{1,8}){1,3}(?![\wÀ-ỹĐđ])"
)
_RE_TEN_XUNG_HO = re.compile(
    r"(?<![\wÀ-ỹĐđ])(?:[Ôô]ng|[Bb]à|[Đđ]ồng\s+chí|Đ/c)\s+([A-ZĐÀ-Ỹ][a-zà-ỹđ]{1,8}(?:\s+[A-ZĐÀ-Ỹ][a-zà-ỹđ]{1,8}){1,3})(?![\wÀ-ỹĐđ])"
)

_DIA_DANH_LOAI_TRU = {
    "hồ chí minh", "lâm đồng", "hà nội", "hà tĩnh", "hà giang", "hà nam",
    "thái nguyên", "thái bình", "cao bằng", "tuyên quang", "lạng sơn", "gia lai",
    "trà vinh", "đồng nai", "đồng tháp", "vĩnh long", "cần thơ", "đà nẵng",
    "hải phòng", "quảng ninh", "quảng trị", "quảng ngãi", "khánh hòa", "đắk lắk",
    "tây ninh", "an giang", "cà mau", "sơn la", "điện biên", "lai châu", "lào cai",
    "phú thọ", "bắc ninh", "hưng yên", "ninh bình", "thanh hóa", "nghệ an", "hòa bình",
    "bùi thị xuân", "lý tự trọng", "nguyễn huệ", "trần hưng đạo", "lê lợi",
    "hồ sơ", "lưu trữ", "đào tạo", "tăng cường", "triệu tập", "cao điểm",
    "lâm nghiệp", "lâm sản", "thái độ", "từ thiện", "bạch cầu", "châu á", "châu âu",
    "hà khẩu", "đinh mức", "đoàn kết", "đoàn thể", "trương trình", "từ chối",
    "cao đẳng", "phùng hưng", "hồ chứa", "hồ thủy điện", "bùi viện",
    "vũ trang", "vũ khí", "hồ bơi", "lương thực", "lương tối thiểu",
    "đỗ xe", "mai táng", "tô màu", "giang mai", "lục địa", "lục quân",
}

_RE_CQ_DANG = re.compile(
    r"(?<![\wÀ-ỹĐđ])(?:Ban\s+Thường\s+vụ\s+(?:Tỉnh|Thành|Đảng|Huyện)\s*ủy|Ban\s+Bí\s+thư|Bộ\s+Chính\s+trị|"
    r"Tỉnh\s+ủy(?:\s+[A-ZĐÀ-Ỹ][\wÀ-ỹ]*){0,3}|Thành\s+ủy(?:\s+[A-ZĐÀ-Ỹ][\wÀ-ỹ]*){0,3})"
)
_RE_CQ_TW = re.compile(
    r"(?<![\wÀ-ỹĐđ])(?:Thủ\s+tướng\s+Chính\s+phủ|Phó\s+Thủ\s+tướng\s+Chính\s+phủ|"
    r"Ủy\s+ban\s+Thường\s+vụ\s+Quốc\s+hội|Ủy\s+ban\s+Trung\s+ương\s+Mặt\s+trận\s+Tổ\s+quốc\s+Việt\s+Nam|"
    r"Văn\s+phòng\s+Chính\s+phủ|Ngân\s+hàng\s+Nhà\s+nước\s+Việt\s+Nam|Thanh\s+tra\s+Chính\s+phủ|"
    r"Chính\s+phủ|Quốc\s+hội)(?![\wÀ-ỹĐđ])"
)
_RE_CQ_CHUNG = re.compile(
    r"(?<![\wÀ-ỹĐđ])"
    r"(?:Bộ|Sở|Tổng\s+cục|Cục|Chi\s+cục|Thanh\s+tra|Ban\s+Quản\s+lý|Trung\s+tâm|"
    r"Văn\s+phòng|Công\s+an|Bộ\s+Chỉ\s+huy|Tập\s+đoàn|Tổng\s+công\s+ty|Ngân\s+hàng|"
    r"Viện\s+Kiểm\s+sát|Tòa\s+án)\s+"
    r"(?:[A-ZĐÀ-Ỹ][\wÀ-ỹ&-]*(?:,\s*[A-ZĐÀ-Ỹ][\wÀ-ỹ&-]*)*)"
    r"(?:\s+(?:và|về|của|thuộc|nhà\s+nước|nhân\s+dân|tỉnh|thành\s+phố|Việt\s+Nam|[A-ZĐÀ-Ỹ][\wÀ-ỹ&-]*)){0,6}"
)
_RE_CQ_UBND = re.compile(
    r"(?<![\wÀ-ỹĐđ])(?:Ủy\s+ban\s+nhân\s+dân|Uỷ\s+ban\s+nhân\s+dân|UBND|Hội\s+đồng\s+nhân\s+dân|HĐND)"
    r"(?:\s+(?:các\s+)?(?:tỉnh|thành\s+phố|TP\.?|xã,\s*phường(?:,\s*đặc\s+khu)?|xã|phường|đặc\s+khu|huyện|quận|thị\s+xã))?"
    r"(?:\s+[A-ZĐÀ-Ỹ][\wÀ-ỹ&-]*){0,4}"
)

_TU_DUNG_CO_QUAN_CUOI = {
    "chủ", "trì", "phối", "hợp", "báo", "cáo", "tổ", "chức", "thực", "hiện",
    "triển", "khai", "kiểm", "tra", "hướng", "dẫn", "xây", "dựng", "ban",
    "hành", "gửi", "nhận", "trước", "sau", "từ", "đến", "theo", "tại", "về",
    "cử", "giao", "yêu", "cầu", "đề", "nghị", "và", "các", "có", "là", "để",
    "được", "phải", "cần", "trong", "ngoài", "với", "cho", "của", "chịu",
    "trách", "nhiệm", "tham", "mưu", "tổng", "rà", "soát", "đôn", "đốc",
    "quản", "lý", "sử", "dụng", "bảo", "đảm", "đảm", "bảo", "kịp", "thời",
    "nghiêm", "túc", "khẩn", "trương", "tiếp", "tục", "tăng", "cường",
    "tập", "huấn", "công", "bố", "thông", "lập", "trình", "duyệt", "phê",
    "cấp", "thu", "chi", "nộp", "đăng", "ký", "cập", "nhật", "hoàn", "thành",
    "kết", "quả", "danh", "sách", "nhiệm", "vụ", "kế", "hoạch", "phương", "án",
}

_VIET_TAT_CQ = [
    (re.compile(r"\bu[ỷỹ]\s+ban\s+nhân\s+dân\b"), "ubnd"),
    (re.compile(r"\bhội\s+đồng\s+nhân\s+dân\b"), "hdnd"),
    (re.compile(r"\bkhoa\s+học\s+và\s+công\s+nghệ\b"), "khcn"),
    (re.compile(r"\bkh\s*&\s*cn\b"), "khcn"),
    (re.compile(r"\bnông\s+nghiệp\s+và\s+môi\s+trường\b"), "nnmt"),
    (re.compile(r"\bnn\s*&\s*mt\b"), "nnmt"),
    (re.compile(r"\bgiáo\s+dục\s+và\s+đào\s+tạo\b"), "gddt"),
    (re.compile(r"\bgd\s*&\s*đt\b"), "gddt"),
    (re.compile(r"\bvăn\s+hóa,?\s+thể\s+thao\s+và\s+du\s+lịch\b"), "vhttdl"),
    (re.compile(r"\bvh,?\s*tt\s*&\s*dl\b"), "vhttdl"),
    (re.compile(r"\bvăn\s+phòng\s+chính\s+phủ\b"), "vpcp"),
    (re.compile(r"\bthủ\s+tướng\s+chính\s+phủ\b"), "ttcp"),
    (re.compile(r"\bthành\s+phố\b"), "tp"),
    (re.compile(r"\btp\.?\s*hcm\b"), "tp hồ chí minh"),
    (re.compile(r"\btp\.\s*"), "tp "),
]

_RE_CHO_TRONG_LA = re.compile(
    r"\[[^\]\n]{1,40}\]|<[^>\n]{1,40}>|…|\.{3,}|_{3,}|\*\*|```|^\s*#{1,6}\s",
    re.M,
)
_RE_KY_TU_NGOAI = re.compile(
    r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\u0400-\u04ff\ufffd\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff\ufffe\uffff\u202a-\u202e\u2066-\u2069]"
)
_RE_CHU_CAI = re.compile(r"[A-Za-zÀ-ỹĐđ]")


def chuan_hoa_so(s: str) -> str:
    """Chuẩn hoá số để 03 == 3, 1.500 == 1500, 0,8 == 0.8."""
    t = s.strip()
    if not t:
        return ""
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", t):
        t = t.replace(".", "")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+", t):
        t = t.replace(",", "")
    else:
        t = t.replace(",", ".")
    if "." in t:
        phan_nguyen, phan_thap = t.split(".", 1)
        phan_nguyen = phan_nguyen.lstrip("0") or "0"
        phan_thap = phan_thap.rstrip("0")
        return f"{phan_nguyen}.{phan_thap}" if phan_thap else phan_nguyen
    return t.lstrip("0") or "0"


def _chuan_hoa_ky_hieu(so: str, nam: str | None, ky: str) -> str:
    so_chuan = so.lstrip("0") or "0" if so.isdigit() else so
    ky_chuan = re.sub(r"\s+", "", ky.upper()).replace("ND-", "NĐ-").replace("QD-", "QĐ-")
    return f"{so_chuan}/{nam}/{ky_chuan}" if nam else f"{so_chuan}/{ky_chuan}"


def _chuan_hoa_ten_cq(s: str) -> str:
    t = unicodedata.normalize("NFC", s or "").lower()
    t = re.sub(r"[.,;:()]+$", "", t).strip()
    t = re.sub(r"\s+", " ", t)
    for rx, rep in _VIET_TAT_CQ:
        t = rx.sub(rep, t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _cat_duoi_cq(ten: str) -> str:
    """Cắt các từ động từ/giới từ thường bị dính vào cuối cụm tên cơ quan."""
    tu = ten.strip().rstrip(".,;:").split()
    while len(tu) > 2:
        cuoi = tu[-1].rstrip(".,;:")
        if cuoi.lower() in _TU_DUNG_CO_QUAN_CUOI:
            tu.pop()
        elif cuoi and cuoi[0].islower() and cuoi.lower() not in (
            "tỉnh", "thành", "phố", "xã", "phường", "đặc", "khu", "nhân", "dân",
            "nhà", "nước", "và", "về", "học", "nghệ", "chính", "phủ", "hội", "tư",
            "pháp", "vụ", "tế", "dục", "đào", "tạo", "dựng", "trường", "nghiệp",
            "hóa", "thao", "lịch", "phòng", "an", "giao", "dân", "tộc", "tôn", "giáo",
            "các", "cấp",
        ):
            tu.pop()
        else:
            break
    ket = " ".join(tu).rstrip(".,;:")
    return ket


def trich_ngay(van_ban: str) -> tuple[set[str], set[tuple[int, int]], set[str], list[tuple[int, int]]]:
    """Trả (ngay_iso_set, ngay_thang_set, nam_set, spans) và kiểm hợp lệ lịch."""
    ngay_iso: set[str] = set()
    ngay_thang: set[tuple[int, int]] = set()
    nam_set: set[str] = set()
    spans: list[tuple[int, int]] = []
    s = unicodedata.normalize("NFC", van_ban or "")

    for rx in (_RE_NGAY_CHU, _RE_NGAY_SO):
        for m in rx.finditer(s):
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            try:
                iso = datetime.date(y, mo, d).isoformat()
            except ValueError:
                continue
            ngay_iso.add(iso)
            ngay_thang.add((d, mo))
            nam_set.add(str(y))
            spans.append((m.start(), m.end()))

    def _trong_spans(a: int, b: int) -> bool:
        return any(sa <= a and b <= sb for sa, sb in spans)

    for rx in (_RE_NGAY_THANG_CHU, _RE_NGAY_THANG_SO):
        for m in rx.finditer(s):
            if _trong_spans(m.start(), m.end()):
                continue
            d, mo = int(m.group(1)), int(m.group(2))
            if not (1 <= d <= 31 and 1 <= mo <= 12):
                continue
            if rx is _RE_NGAY_THANG_SO and "ngày" not in m.group(0).lower():
                if d <= 4 and mo <= 4 and d < mo:
                    continue
            ngay_thang.add((d, mo))
            spans.append((m.start(), m.end()))

    return ngay_iso, ngay_thang, nam_set, spans


def trich_ky_hieu_vb(van_ban: str) -> tuple[dict[str, str], list[tuple[int, int]]]:
    """Trả (dict[chuẩn -> gốc], spans) cho các số ký hiệu văn bản."""
    s = unicodedata.normalize("NFC", van_ban or "")
    ket: dict[str, str] = {}
    spans: list[tuple[int, int]] = []
    for rx in (_RE_KY_HIEU_VB, _RE_KY_HIEU_THUONG):
        for m in rx.finditer(s):
            so, nam, ky = m.group(1), m.group(2), m.group(3)
            if not any(c.isupper() for c in ky):
                continue
            ch = _chuan_hoa_ky_hieu(so, nam, ky)
            ket.setdefault(ch, m.group(0))
            spans.append((m.start(), m.end()))
    return ket, spans


def _la_dieu_noi_bo_hop_le(van_ban: str, m: re.Match, loai: str, tong_so_dieu: int) -> bool:
    """Kiểm một cụm 'Điều k' có phải tự dẫn số điều của chính quyết định (không kèm tên VB khác) không."""
    if loai != "Quyết định (cá biệt)" or tong_so_dieu <= 0:
        return False
    so = int(m.group(1))
    if not (1 <= so <= tong_so_dieu):
        return False
    sau = van_ban[m.end() : m.end() + 60]
    if _RE_KEM_TEN_VB.search(sau):
        return False
    return True


def trich_vien_dan_cau_truc(van_ban: str, *, loai: str = "", tong_so_dieu: int = 0) -> tuple[dict[str, str], list[tuple[int, int]]]:
    """Trích các viện dẫn Điều, khoản, điểm (dict[chuẩn -> gốc]) và spans của Điều nội bộ hợp lệ."""
    s = unicodedata.normalize("NFC", van_ban or "")
    ket: dict[str, str] = {}
    spans_noi_bo: list[tuple[int, int]] = []
    for m in _RE_VIEN_DAN_DIEU.finditer(s):
        if _la_dieu_noi_bo_hop_le(s, m, loai, tong_so_dieu):
            spans_noi_bo.append((m.start(1), m.end(1)))
            continue
        ket.setdefault(f"điều {int(m.group(1))}", m.group(0))
    for m in _RE_VIEN_DAN_KHOAN.finditer(s):
        ket.setdefault(f"khoản {int(m.group(1))}", m.group(0))
    for m in _RE_VIEN_DAN_DIEM.finditer(s):
        ket.setdefault(f"điểm {m.group(1).lower()}", m.group(0))
    return ket, spans_noi_bo


def trich_ten_vb_phap_quy(van_ban: str) -> dict[str, str]:
    """Trích tên Luật, Nghị định, Thông tư, Nghị quyết, Quyết định số (mục 8 điểm 5)."""
    s = unicodedata.normalize("NFC", van_ban or "")
    ket: dict[str, str] = {}
    for rx in (_RE_TEN_LUAT, _RE_TEN_VB_KHAC, _RE_QD_SO):
        for m in rx.finditer(s):
            goc = m.group(1).strip(" ,;.")
            norm = re.sub(r"\s+", " ", goc).lower()
            if norm:
                ket.setdefault(norm, goc)
    return ket


def trich_so(van_ban: str, spans_bo: list[tuple[int, int]]) -> dict[str, str]:
    """Trích các số độc lập ngoài ngày, ký hiệu văn bản và Điều nội bộ hợp lệ của chính quyết định."""
    s = unicodedata.normalize("NFC", van_ban or "")

    def _trong_bo(a: int, b: int) -> bool:
        return any(not (b <= sa or a >= sb) for sa, sb in spans_bo)

    ket: dict[str, str] = {}
    for m in _RE_SO_TU.finditer(s):
        if _trong_bo(m.start(1), m.end(1)):
            continue
        ch = chuan_hoa_so(m.group(1))
        if ch:
            ket.setdefault(ch, m.group(1))
    return ket


def trich_co_quan(van_ban: str) -> dict[str, str]:
    """Trích tên cơ quan, đơn vị hành chính (chuẩn hoá -> dạng gốc)."""
    s = unicodedata.normalize("NFC", van_ban or "")
    ket: dict[str, str] = {}
    for rx in (_RE_CQ_DANG, _RE_CQ_TW, _RE_CQ_UBND, _RE_CQ_CHUNG):
        for m in rx.finditer(s):
            goc = _cat_duoi_cq(m.group(0))
            ch = _chuan_hoa_ten_cq(goc)
            if len(ch) < 4:
                continue
            if ch in (
                "bộ phận", "bộ máy", "bộ tiêu chí", "ban hành", "ban đầu",
                "sở hữu", "sở thích", "cục bộ", "công an nhân dân",
                "văn phòng", "trung tâm", "ban quản lý", "cơ quan",
            ):
                continue
            if len(ch.split()) < 2 and ch not in ("ubnd", "hdnd", "vpcp", "ttcp"):
                continue
            ket.setdefault(ch, goc)
    return ket


def _co_quan_khop(cq_chuan: str, tap_cq_dau_vao: set[str], van_ban_dau_vao_chuan: str) -> bool:
    """Kiểm một tên cơ quan đã chuẩn hoá có khớp với đầu vào hay không.

    Cho phép viết gọn tên đã có trong đầu vào (ví dụ "UBND tỉnh"), nhưng KHÔNG cho phép
    mở rộng thêm đối tượng/đơn vị mới không xuất hiện trong nguồn được phép (ví dụ thêm "đặc khu").
    """
    if cq_chuan in tap_cq_dau_vao:
        return True
    if cq_chuan in van_ban_dau_vao_chuan:
        return True
    tu_dv_nguon = set(re.findall(r"[0-9a-zà-ỹđ]+", van_ban_dau_vao_chuan))
    tu_cq = set(re.findall(r"[0-9a-zà-ỹđ]+", cq_chuan))
    for dv in tap_cq_dau_vao:
        # Thân rút gọn từ tên dài hơn đã có trong đầu vào -> hợp lệ
        if dv.startswith(cq_chuan + " ") or (cq_chuan in dv and len(cq_chuan) >= 8):
            return True
        # Thân dài hơn tên trong đầu vào -> chỉ hợp lệ khi mọi từ thêm vào đều đã có trong nguồn được phép
        if (cq_chuan.startswith(dv + " ") or (dv in cq_chuan and len(dv) >= 8)) and tu_cq.issubset(tu_dv_nguon):
            return True
    if cq_chuan in ("ubnd tỉnh", "ubnd tp", "ubnd thành phố", "ubnd xã", "ubnd phường"):
        goc_cap = cq_chuan.split()[-1]
        if any(dv.startswith("ubnd " + goc_cap) or dv.startswith("ubnd các " + goc_cap) for dv in tap_cq_dau_vao):
            return True
    if cq_chuan == "ubnd" and any(dv.startswith("ubnd") for dv in tap_cq_dau_vao):
        return True
    return False


def trich_ten_nguoi(van_ban: str) -> dict[str, str]:
    """Trích tên người có thể có trong văn bản (chuẩn hoá thường -> gốc)."""
    s = unicodedata.normalize("NFC", van_ban or "")
    ket: dict[str, str] = {}
    for m in _RE_TEN_XUNG_HO.finditer(s):
        ten = m.group(1).strip()
        ch = ten.lower()
        if ch not in _DIA_DANH_LOAI_TRU:
            ket.setdefault(ch, ten)
    for m in _RE_TEN_HO.finditer(s):
        ten = m.group(0).strip()
        ch = ten.lower()
        if ch in _DIA_DANH_LOAI_TRU:
            continue
        if len(ten.split()) < 3:
            continue
        truoc = s[max(0, m.start() - 20) : m.start()].lower()
        if re.search(r"(?:tỉnh|thành phố|tp\.?|huyện|quận|xã|phường|đặc khu|đường|phố|trường|bệnh viện|sở|bộ)\s+$", truoc):
            continue
        ket.setdefault(ch, ten)
    return ket


def _tap_tu(s: str) -> set[str]:
    t = unicodedata.normalize("NFC", s or "").lower()
    t = re.sub(r"\A(?:điều\s+\d+[.:]|\d{1,2}[.)])\s*", "", t)
    return set(re.findall(r"[0-9a-zà-ỹđ]+", t))


def _tap_tu_noi_dung(s: str) -> set[str]:
    return {w for w in _tap_tu(s) if w not in _TU_DUNG_NOI_DUNG}


def _thuc_the_so_ngay_muc(s: str) -> set[str]:
    """Tập số, ngày, ký hiệu chuẩn hoá xuất hiện trong một mục/điều (để không gộp nhầm mục có mốc mới)."""
    n_iso, n_dm, _, sp_n = trich_ngay(s)
    kh, sp_kh = trich_ky_hieu_vb(s)
    so = trich_so(s, sp_n + sp_kh)
    out = set(n_iso) | {f"{d:02d}/{m:02d}" for d, m in n_dm} | set(kh.keys()) | set(so.keys())
    return out


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    hop = a | b
    return len(a & b) / len(hop)


def _cac_doan_than(loai_van_ban: str, than_obj: dict) -> tuple[list[str], list[str]]:
    """Trả (mọi_đoạn_thân, danh_sách_mục_để_kiểm_trùng)."""
    if loai_van_ban == "Quyết định (cá biệt)":
        dieu = [str(x).strip() for x in (than_obj.get("dieu") or []) if str(x).strip()]
        return dieu, dieu
    muc = [str(x).strip() for x in (than_obj.get("muc") or []) if str(x).strip()]
    return muc, muc


def _tap_tu_dau_vao_noi_dung(truong: dict) -> set[str]:
    """Tập từ khoá nội dung của đầu vào (không gồm canCu và dieuThiHanh để tránh mượn từ)."""
    phan = [
        str(truong.get("noiDungChinh") or ""),
        str(truong.get("trichYeu") or ""),
        str(truong.get("coQuan") or ""),
        " ".join(_ds_chuoi(truong.get("kinhGui"))),
    ]
    return _tap_tu_noi_dung(" ".join(x for x in phan if x))


def _tim_cap_trung_y(ds_muc: list[str], tu_dv_nd: set[str]) -> list[tuple[int, int, str]]:
    """Tìm các cặp (i, j, lý_do) trùng ý: Jaccard >= 0,8, diễn đạt lại mục khác, hoặc nhắc lại trách nhiệm đã giao.

    Không bao giờ gắn cờ (hay xóa) mục j nếu mục j có bất kỳ từ nội dung mới nào từ đầu vào
    (ví dụ 'kiểm tra' vs 'thẩm định' là hai nhiệm vụ khác nhau).
    """
    cap_trung: list[tuple[int, int, str]] = []
    tap_tu_muc = [_tap_tu(m) for m in ds_muc]
    tap_nd_muc = [_tap_tu_noi_dung(m) for m in ds_muc]
    in_dv_muc = [c & tu_dv_nd for c in tap_nd_muc]
    thuc_the_muc = [_thuc_the_so_ngay_muc(m) for m in ds_muc]

    da_gan_j: set[int] = set()
    for i in range(len(ds_muc)):
        for j in range(i + 1, len(ds_muc)):
            in_i, in_j = in_dv_muc[i], in_dv_muc[j]
            tu_moi_tu_dv = in_j - in_i
            tt_moi = thuc_the_muc[j] - thuc_the_muc[i]
            if tu_moi_tu_dv or tt_moi:
                continue
            diem = _jaccard(tap_tu_muc[i], tap_tu_muc[j])
            if diem >= 0.8:
                cap_trung.append((i, j, f"{diem:.2f}"))
                da_gan_j.add(j)
                continue
            # Diễn đạt lại mục khác (toàn bộ từ nội dung bám đầu vào của mục j đã có trong mục i)
            if in_i and in_j:
                giao = in_i & in_j
                ty_le = len(giao) / min(len(in_i), len(in_j))
                if ty_le >= 0.75:
                    cap_trung.append((i, j, "diễn đạt lại"))
                    da_gan_j.add(j)

    # Nhắc lại trách nhiệm đã giao hoặc không thêm từ khoá mới nào từ đầu vào so với các mục trước
    da_co_tu: set[str] = set()
    da_co_tt: set[str] = set()
    for j in range(len(ds_muc)):
        in_j = in_dv_muc[j]
        if j > 0 and j not in da_gan_j and in_j:
            moi_tu = in_j - da_co_tu
            moi_tt = thuc_the_muc[j] - da_co_tt
            if not moi_tt and len(moi_tu) == 0:
                best_i = max(range(j), key=lambda k: len(in_dv_muc[k] & in_j))
                ly_do = "nhắc lại trách nhiệm" if _RE_NHAC_TRACH_NHIEM.search(ds_muc[j]) else "không thêm ý mới"
                cap_trung.append((best_i, j, ly_do))
                da_gan_j.add(j)
        da_co_tu |= in_j
        da_co_tt |= thuc_the_muc[j]

    return cap_trung


def _kiem_phu_dinh_bi_dao(noi_dung_chinh: str, ds_muc: list[str]) -> tuple[list[str], list[str]]:
    """Kiểm tra ý phủ định trong nội dung chính có bị đảo thành khẳng định (bo_sot) hoặc tự thêm phủ định (tu_them)."""
    mat_phu_dinh: list[str] = []
    them_phu_dinh: list[str] = []
    cau_nd = tach_cau_nguyen_van(noi_dung_chinh)
    if not cau_nd or not ds_muc:
        return mat_phu_dinh, them_phu_dinh

    menh_de_nd: list[tuple[str, bool, set[str]]] = []
    for cau in cau_nd:
        for md in re.split(r"[;.]", cau):
            g = md.strip()
            if not g:
                continue
            co_pd = bool(_RE_PHU_DINH.search(g))
            tu_khong_pd = _tap_tu_noi_dung(_RE_PHU_DINH.sub(" ", g))
            if tu_khong_pd:
                menh_de_nd.append((g, co_pd, tu_khong_pd))

    muc_info: list[tuple[str, bool, set[str]]] = []
    for m in ds_muc:
        co_pd = bool(_RE_PHU_DINH.search(m))
        tu_khong_pd = _tap_tu_noi_dung(_RE_PHU_DINH.sub(" ", m))
        muc_info.append((m, co_pd, tu_khong_pd))

    # 1. Mệnh đề phủ định ở nội dung chính phải còn phủ định ở mục tương ứng trong thân
    for goc, co_pd, tu_md in menh_de_nd:
        if not co_pd:
            continue
        # Kiểm riêng phần sau từ phủ định
        m_pd = _RE_PHU_DINH.search(goc)
        sau_pd = goc[m_pd.end():] if m_pd else goc
        tu_sau = _tap_tu_noi_dung(sau_pd) or tu_md
        nguong = max(2, int(len(tu_sau) * 0.5)) if len(tu_sau) >= 2 else 1
        khop_co_pd = False
        for m_txt, m_pd_co, tu_m in muc_info:
            if len(tu_sau & tu_m) >= nguong and m_pd_co:
                khop_co_pd = True
                break
        if not khop_co_pd:
            mat_phu_dinh.append(f"ý phủ định '{goc[:50]}'")

    # 2. Nếu thân thêm phủ định vào mệnh đề vốn khẳng định hoàn toàn ở nội dung chính -> tu_them
    nd_co_bat_ky_pd = any(co_pd for _, co_pd, _ in menh_de_nd)
    if not nd_co_bat_ky_pd:
        for m_txt, m_pd_co, tu_m in muc_info:
            if not m_pd_co:
                continue
            # Bỏ qua phủ định vốn có sẵn trong trích yếu / đầu vào khác (đã kiểm ở chỗ gọi nếu cần)
            if any(len(tu_m & tu_md) >= max(2, int(len(tu_md) * 0.5)) for _, _, tu_md in menh_de_nd):
                them_phu_dinh.append(f"tự thêm phủ định '{m_txt[:50]}'")

    return mat_phu_dinh, them_phu_dinh


def _kiem_gan_so_doi_tuong(noi_dung_chinh: str, van_than: str, nd_spans_bo: list[tuple[int, int]]) -> list[str]:
    """Kiểm mỗi số liệu trong nội dung chính có còn đi cùng đúng đơn vị/đối tượng trong thân (chống đảo số R01)."""
    s_nd = unicodedata.normalize("NFC", noi_dung_chinh or "")
    s_th = unicodedata.normalize("NFC", van_than or "")

    def _trong_bo(a: int, b: int) -> bool:
        return any(not (b <= sa or a >= sb) for sa, sb in nd_spans_bo)

    # Tách thân thành danh sách token giữ vị trí số chuẩn hóa và từ chữ
    toks_th = re.findall(r"\d+(?:[.,]\d+)*|[a-zà-ỹđ]+", s_th.lower())
    vi_tri_so_th: dict[str, list[int]] = {}
    for idx, tk in enumerate(toks_th):
        if tk[0].isdigit():
            sc = chuan_hoa_so(tk)
            if sc:
                vi_tri_so_th.setdefault(sc, []).append(idx)

    sai_gan: list[str] = []
    for m in _RE_CAP_SO_DOI_TUONG.finditer(s_nd):
        if _trong_bo(m.start(1), m.end(1)):
            continue
        so_goc = m.group(1)
        so_ch = chuan_hoa_so(so_goc)
        tu_sau = m.group(2).lower().split()
        if not so_ch or not tu_sau:
            continue
        # Lấy từ đối tượng đầu tiên không phải hư từ
        tu_dt = next((w for w in tu_sau if w not in ("các", "của", "và", "đến", "từ", "cho", "về", "tại")), "")
        if not tu_dt or len(tu_dt) < 2:
            continue
        vi_tri = vi_tri_so_th.get(so_ch)
        if not vi_tri:
            continue  # thiếu số đã do kiểm số bắt riêng
        khop = False
        for pos in vi_tri:
            cua_so = toks_th[max(0, pos - 3) : min(len(toks_th), pos + 6)]
            if tu_dt in cua_so:
                khop = True
                break
        if not khop:
            sai_gan.append(f"{so_goc} {m.group(2).strip()}")
    return sai_gan


def _kiem_dong_tu_mo_cau(noi_dung_chinh: str, van_than: str, loai_van_ban: str) -> list[str]:
    """Kiểm động từ chỉ việc/mệnh lệnh mở câu trong nội dung chính có bị mất trong thân không (R01, Claude #1, #3)."""
    cau_nd = tach_cau_nguyen_van(noi_dung_chinh)
    dem_can: dict[str, int] = {}
    for cau in cau_nd:
        low = unicodedata.normalize("NFC", cau).strip().lower()
        for dt in _DONG_TU_MO_CAU:
            if re.match(r"\A" + re.escape(dt) + r"(?=\s|\Z)", low):
                # Ngoại lệ Claude #5: Công điện đã mở bằng "yêu cầu:" nên mục không lặp lại "Yêu cầu"
                if loai_van_ban == "Công điện" and dt == "yêu cầu":
                    break
                dem_can[dt] = dem_can.get(dt, 0) + 1
                break
    if not dem_can:
        return []
    th_low = unicodedata.normalize("NFC", van_than or "").lower()
    bi_mat: list[str] = []
    for dt, so_can in dem_can.items():
        so_co = len(re.findall(r"(?<![a-zà-ỹđ])" + re.escape(dt) + r"(?![a-zà-ỹđ])", th_low))
        if so_co < so_can:
            bi_mat.append(f"động từ '{dt}'")
    return bi_mat


def kiem_than(truong: dict, than_obj: dict) -> list[dict]:
    """Kiểm phần thân sau khi sinh theo mục 5 và mục 8 của THIET-KE-SOAN-KHUNG.md.

    Trả danh sách mục kiểm dạng {nhom, ma, trangThai, thamSo}.
    """
    loai = str(truong.get("loaiVanBan") or "").strip()
    noi_dung_chinh = str(truong.get("noiDungChinh") or "").strip()
    nguoi_ky = str(truong.get("nguoiKy") or "").strip()

    ngay_str = str(truong.get("ngay") or "").strip()
    ngay_chu = khung.dinh_dang_ngay(ngay_str) if ngay_str else ""
    phan_dv = [
        str(truong.get("coQuan") or ""),
        str(truong.get("soKyHieu") or ""),
        ngay_str,
        ngay_chu,
        str(truong.get("diaDanh") or ""),
        str(truong.get("trichYeu") or ""),
        " ; ".join(_ds_chuoi(truong.get("kinhGui"))),
        " ; ".join(_ds_chuoi(truong.get("canCu"))),
        noi_dung_chinh,
        " ; ".join(_ds_chuoi(truong.get("noiNhan"))),
        str(truong.get("donViLuu") or ""),
        " ".join(_ds_chuoi(truong.get("chucVuKy"))),
        nguoi_ky,
    ]
    toan_bo_dv = "\n".join(x for x in phan_dv if x)
    toan_bo_dv_chuan = _chuan_hoa_ten_cq(toan_bo_dv)
    toan_bo_dv_lower = re.sub(r"\s+", " ", unicodedata.normalize("NFC", toan_bo_dv).lower())

    # Nguồn cơ quan được phép giao việc/nhắc trong thân: chỉ lấy từ Nội dung chính, Cơ quan ban hành và Trích yếu
    # (KHÔNG lấy thêm đối tượng từ Kính gửi / Nơi nhận / Căn cứ để tránh lỗi tự thêm đối tượng giao việc như 'đặc khu' ở đề 01)
    nguon_cq_than = "\n".join(
        x for x in (
            noi_dung_chinh,
            str(truong.get("coQuan") or ""),
            str(truong.get("trichYeu") or ""),
        )
        if x
    )
    nguon_cq_than_chuan = _chuan_hoa_ten_cq(nguon_cq_than)
    nguon_cq_than_lower = re.sub(r"\s+", " ", unicodedata.normalize("NFC", nguon_cq_than).lower())

    tat_ca_doan, ds_muc = _cac_doan_than(loai, than_obj if isinstance(than_obj, dict) else {})
    van_than = "\n".join(tat_ca_doan)
    van_than_chuan = _chuan_hoa_ten_cq(van_than)
    van_than_lower = re.sub(r"\s+", " ", unicodedata.normalize("NFC", van_than).lower())
    tong_so_dieu = len(ds_muc) + (1 if loai == "Quyết định (cá biệt)" and khung.lam_sach_dieu_thi_hanh(str(truong.get("dieuThiHanh") or "")) else 0)

    ket_kiem: list[dict] = []

    # --- Chuẩn bị thực thể của đầu vào, nội dung chính và phần thân ---
    dv_ngay_iso, dv_ngay_thang, dv_nam, dv_sp_ngay = trich_ngay(toan_bo_dv)
    dv_kh, dv_sp_kh = trich_ky_hieu_vb(toan_bo_dv)
    dv_so = trich_so(toan_bo_dv, dv_sp_ngay + dv_sp_kh)
    dv_so_hop_le = set(dv_so.keys()) | dv_nam
    dv_cq_than = trich_co_quan(nguon_cq_than)
    dv_cq_than_set = set(dv_cq_than.keys())
    dv_ten = trich_ten_nguoi(toan_bo_dv)
    dv_vd_ct, _ = trich_vien_dan_cau_truc(toan_bo_dv)

    nd_ngay_iso, nd_ngay_thang, _nd_nam, nd_sp_ngay = trich_ngay(noi_dung_chinh)
    nd_kh, nd_sp_kh = trich_ky_hieu_vb(noi_dung_chinh)
    nd_so = trich_so(noi_dung_chinh, nd_sp_ngay + nd_sp_kh)
    nd_cq = trich_co_quan(noi_dung_chinh)
    nd_ten = trich_ten_nguoi(noi_dung_chinh)

    th_ngay_iso, th_ngay_thang, _th_nam, th_sp_ngay = trich_ngay(van_than)
    th_kh, th_sp_kh = trich_ky_hieu_vb(van_than)
    th_vd_ct, th_sp_dieu_noi_bo = trich_vien_dan_cau_truc(
        van_than,
        loai=loai,
        tong_so_dieu=tong_so_dieu,
    )
    th_so = trich_so(van_than, th_sp_ngay + th_sp_kh + th_sp_dieu_noi_bo)
    th_cq = trich_co_quan(van_than)
    th_cq_set = set(th_cq.keys())
    th_ten = trich_ten_nguoi(van_than)
    th_vb_pq = trich_ten_vb_phap_quy(van_than)
    tu_dv_nd = _tap_tu_dau_vao_noi_dung(truong)

    # Kiểm ngữ nghĩa mệnh lệnh R01: đảo phủ định, đảo số-đối tượng, mất động từ mở câu
    mat_pd, them_pd = _kiem_phu_dinh_bi_dao(noi_dung_chinh, ds_muc)
    sai_gan_so = _kiem_gan_so_doi_tuong(noi_dung_chinh, van_than, nd_sp_ngay + nd_sp_kh)
    mat_dong_tu = _kiem_dong_tu_mo_cau(noi_dung_chinh, van_than, loai)

    # 1. kiem.than.tu_them
    tu_them: list[str] = []
    for iso in sorted(th_ngay_iso):
        if iso not in dv_ngay_iso:
            tu_them.append(iso)
    for dm in sorted(th_ngay_thang):
        if dm not in dv_ngay_thang:
            tu_them.append(f"{dm[0]:02d}/{dm[1]:02d}")
    for kh_ch, kh_goc in th_kh.items():
        if kh_ch not in dv_kh:
            tu_them.append(kh_goc)
    for so_ch, so_goc in th_so.items():
        if so_ch not in dv_so_hop_le:
            tu_them.append(so_goc)
    for ten_ch, ten_goc in th_ten.items():
        if ten_ch not in dv_ten and ten_ch not in toan_bo_dv_lower:
            tu_them.append(ten_goc)
    for cq_ch, cq_goc in th_cq.items():
        if not _co_quan_khop(cq_ch, dv_cq_than_set, nguon_cq_than_chuan):
            tu_them.append(cq_goc)
    # Kiểm riêng mở rộng cấp đơn vị hành chính (như tự ghép 'đặc khu' từ Kính gửi vào thân)
    for m_dv in _RE_DON_VI_HANH_CHINH_MO_RONG.finditer(van_than):
        cum = re.sub(r"\s+", " ", m_dv.group(0).lower())
        if cum not in nguon_cq_than_lower:
            tu_them.append(m_dv.group(0))
    tu_them.extend(them_pd)
    # Mục 8 điểm 5: Điều, khoản, điểm không có trong đầu vào (trừ Điều nội bộ chính quyết định)
    for vd_ch, vd_goc in th_vd_ct.items():
        if vd_ch not in dv_vd_ct:
            tu_them.append(vd_goc)
    # Mục 8 điểm 5: tên Luật, Nghị định, Thông tư, Nghị quyết, Quyết định số không có trong đầu vào
    for vb_ch, vb_goc in th_vb_pq.items():
        if vb_ch not in toan_bo_dv_lower:
            tu_them.append(vb_goc)
    # Mục 8 điểm 3 & 5: độ phủ từ nội dung < 0,5 và điều hiệu lực/thi hành tự thêm trong Quyết định
    nhan_muc = "điều" if loai == "Quyết định (cá biệt)" else "mục"
    co_thi_hanh_trong_nd = bool(_RE_DIEU_THI_HANH_CAM.search(noi_dung_chinh))
    for idx, doan in enumerate(ds_muc, 1):
        tu_doan = _tap_tu_noi_dung(doan)
        do_phu = (len(tu_doan & tu_dv_nd) / len(tu_doan)) if tu_doan else 0.0
        if do_phu < 0.5:
            tu_them.append(f"{nhan_muc} {idx} ngoài nội dung đầu vào (độ phủ {do_phu:.2f})")
        elif loai == "Quyết định (cá biệt)" and not co_thi_hanh_trong_nd and _RE_DIEU_THI_HANH_CAM.search(doan):
            tu_them.append(f"điều {idx} tự thêm hiệu lực/trách nhiệm thi hành")

    if tu_them:
        tu_them_duy_nhat = list(dict.fromkeys(tu_them))
        ket_kiem.append({
            "nhom": "than",
            "ma": "kiem.than.tu_them",
            "trangThai": "canh_bao",
            "thamSo": {
                "doiTuong": ", ".join(tu_them_duy_nhat[:6]),
                "danhSach": tu_them_duy_nhat,
            },
        })

    # 2. kiem.than.bo_sot: số, ngày, cơ quan, tên người, động từ mở câu, phủ định, gắn số-đối tượng từ nội dung chính
    bo_sot: list[str] = []
    for iso in sorted(nd_ngay_iso):
        if iso not in th_ngay_iso:
            bo_sot.append(iso)
    for dm in sorted(nd_ngay_thang):
        if dm not in th_ngay_thang:
            bo_sot.append(f"{dm[0]:02d}/{dm[1]:02d}")
    for kh_ch, kh_goc in nd_kh.items():
        if kh_ch not in th_kh:
            bo_sot.append(kh_goc)
    for so_ch, so_goc in nd_so.items():
        if so_ch not in th_so:
            bo_sot.append(so_goc)
    for cq_ch, cq_goc in nd_cq.items():
        if not _co_quan_khop(cq_ch, th_cq_set, van_than_chuan):
            bo_sot.append(cq_goc)
    # R14: kiểm bỏ sót tên người trong nội dung chính
    for ten_ch, ten_goc in nd_ten.items():
        if ten_ch not in th_ten and ten_ch not in van_than_lower:
            bo_sot.append(ten_goc)
    bo_sot.extend(mat_pd)
    bo_sot.extend(sai_gan_so)
    bo_sot.extend(mat_dong_tu)

    if bo_sot:
        bo_sot_duy_nhat = list(dict.fromkeys(bo_sot))
        ket_kiem.append({
            "nhom": "than",
            "ma": "kiem.than.bo_sot",
            "trangThai": "canh_bao",
            "thamSo": {
                "doiTuong": ", ".join(bo_sot_duy_nhat[:6]),
                "danhSach": bo_sot_duy_nhat,
            },
        })

    # 3. kiem.than.trung_y: Jaccard >= 0,8, diễn đạt lại mục khác, hoặc nhắc lại trách nhiệm đã giao
    cap_trung = _tim_cap_trung_y(ds_muc, tu_dv_nd)
    if cap_trung:
        mo_ta = ", ".join(f"{nhan_muc} {i + 1} và {j + 1} ({ly_do})" for i, j, ly_do in cap_trung[:4])
        ket_kiem.append({
            "nhom": "than",
            "ma": "kiem.than.trung_y",
            "trangThai": "canh_bao",
            "thamSo": {
                "doiTuong": mo_ta,
                "cap": [[i, j] for i, j, _ in cap_trung],
            },
        })

    # 4. kiem.than.dong_la: dòng viết hoa toàn bộ, chỗ trống [Họ và tên], …, ký tự lạ
    dong_la: list[str] = []
    for doan in tat_ca_doan:
        for dong in doan.splitlines():
            g = dong.strip()
            if not g:
                continue
            chu_cai = _RE_CHU_CAI.findall(g)
            if len(chu_cai) >= 4 and all(c.isupper() for c in chu_cai):
                dong_la.append(g[:50])
            for m in _RE_CHO_TRONG_LA.finditer(g):
                dong_la.append(m.group(0))
            for m in _RE_KY_TU_NGOAI.finditer(g):
                dong_la.append(m.group(0))
    if not tat_ca_doan:
        dong_la.append("thân rỗng")
    if dong_la:
        dong_la_duy_nhat = list(dict.fromkeys(dong_la))
        ket_kiem.append({
            "nhom": "than",
            "ma": "kiem.than.dong_la",
            "trangThai": "canh_bao",
            "thamSo": {
                "doiTuong": ", ".join(dong_la_duy_nhat[:6]),
                "danhSach": dong_la_duy_nhat,
            },
        })

    # 5. kiem.ky.thieu_ten: chưa nhập người ký
    if not nguoi_ky:
        ket_kiem.append({
            "nhom": "ky",
            "ma": "kiem.ky.thieu_ten",
            "trangThai": "canh_bao",
            "thamSo": {},
        })

    return ket_kiem


def bo_muc_trung(loai_van_ban: str, than_obj: dict, truong: dict | None = None) -> dict:
    """Bỏ mục sau khi còn lỗi trung_y theo mục 5 và mục 8 điểm 6."""
    khoa = "dieu" if loai_van_ban == "Quyết định (cá biệt)" else "muc"
    ds = [str(x).strip() for x in (than_obj.get(khoa) or []) if str(x).strip()]
    if truong is not None:
        tu_dv_nd = _tap_tu_dau_vao_noi_dung(truong)
        bo_chi_so = {j for _, j, _ in _tim_cap_trung_y(ds, tu_dv_nd)}
        giu = [m for idx, m in enumerate(ds) if idx not in bo_chi_so]
    else:
        giu = []
        giu_tu: list[set[str]] = []
        for m in ds:
            w = _tap_tu(m)
            if any(_jaccard(w, prev) >= 0.8 for prev in giu_tu):
                continue
            giu.append(m)
            giu_tu.append(w)
    if loai_van_ban == "Quyết định (cá biệt)":
        return {"dieu": giu}
    return {"muc": giu}


# ======================================================================================
# 4. Đường dự phòng nguyen_van và khôi phục dấu câu từ lời gốc (R02, R05, R13, Claude #2)
# ======================================================================================
_VIET_TAT_CHAM = (
    "TP.", "TS.", "PGS.", "GS.", "ThS.", "BS.", "KS.", "CN.",
    "TM.", "KT.", "TL.", "TUQ.", "Q.", "STT.", "Đ/c.", "V/v.",
)
_RE_GACH_SO_DAU_DONG = re.compile(r"\A(?:[-–—+•]\s+|\d{1,2}\s*[.)](?:\s+|(?![\d.,])))")
_RE_RANH_GIOI_CAU = re.compile(r"([.!?])\s+(?=[A-ZĐÀ-Ỹ0-9\"“])")


def _tach_cau_khong_sentinel(doan: str) -> list[str]:
    """Tách đoạn thành các câu trọn vẹn mà không dùng chuỗi đánh dấu (tránh va chạm như __VT0__)."""
    if not doan:
        return []
    ket: list[str] = []
    start = 0
    for m in _RE_RANH_GIOI_CAU.finditer(doan):
        dau_pos = m.end(1)  # ngay sau dấu '.', '!', '?'
        la_viet_tat = False
        if m.group(1) == ".":
            truoc = doan[start:dau_pos]
            for vt in _VIET_TAT_CHAM:
                if truoc.endswith(vt):
                    # Đảm bảo chữ viết tắt bắt đầu ở ranh giới từ
                    idx_vt = len(truoc) - len(vt)
                    if idx_vt == 0 or not truoc[idx_vt - 1].isalnum():
                        la_viet_tat = True
                        break
        if la_viet_tat:
            continue
        cau = doan[start:dau_pos].strip()
        if cau:
            ket.append(cau)
        start = m.end()
    con = doan[start:].strip()
    if con:
        ket.append(con)
    return ket


def tach_cau_nguyen_van(noi_dung_chinh: str) -> list[str]:
    """Tách nội dung chính thành các câu trọn vẹn: không ăn số liệu đầu câu, không va chạm sentinel, nối dòng ngắt mềm."""
    sach = khung.lam_sach_chuoi_an_toan(noi_dung_chinh or "")
    s = unicodedata.normalize("NFC", sach).replace("\r\n", "\n").replace("\r", "\n").strip()
    if not s:
        return []

    # Gộp dòng ngắt mềm trong cùng một đoạn (dòng trước không kết bằng dấu câu và dòng sau bắt đầu thường)
    doan_gop: list[str] = []
    for raw_line in s.splitlines():
        g = re.sub(r"[ \t]+", " ", raw_line).strip()
        if not g:
            doan_gop.append("")
            continue
        la_muc_moi = bool(_RE_GACH_SO_DAU_DONG.match(g)) or bool(re.match(r"\AĐiều\s+\d+\s*[.:]", g, re.I))
        g_sach = _RE_GACH_SO_DAU_DONG.sub("", g).strip()
        if not g_sach:
            continue
        if (
            doan_gop
            and doan_gop[-1]
            and not la_muc_moi
            and not doan_gop[-1].endswith((".", "!", "?", ";", ":"))
            and g_sach[0].islower()
        ):
            doan_gop[-1] = doan_gop[-1] + " " + g_sach
        else:
            doan_gop.append(g_sach)

    cau_kq: list[str] = []
    for doan in doan_gop:
        if not doan:
            continue
        cau_kq.extend(_tach_cau_khong_sentinel(doan))
    return cau_kq


def dung_than_nguyen_van(truong: dict) -> dict:
    """Dựng đối tượng phần thân theo đường nguyen_van (câu mở đầu và dieuThiHanh do khung.py dựng)."""
    loai = str(truong.get("loaiVanBan") or "").strip()
    cau = tach_cau_nguyen_van(str(truong.get("noiDungChinh") or ""))
    if not cau:
        du_phong = khung.lam_sach_chuoi_an_toan(str(truong.get("noiDungChinh") or "")).strip()
        cau = [du_phong] if du_phong else []
    if loai == "Quyết định (cá biệt)":
        return {"dieu": list(cau)}
    return {"muc": list(cau)}


def _khoa_khong_dau_cau(s: str) -> str:
    """Khóa so sánh bỏ khác biệt hoa thường và dấu câu (giữ nguyên dấu thập phân/ngàn bên trong chữ số)."""
    t = unicodedata.normalize("NFC", khung.lam_sach_chuoi_an_toan(s)).lower()
    # Bỏ dấu câu không nằm giữa hai chữ số
    t = re.sub(r"(?<!\d)[.,]|[.,](?!\d)|[;:!?()\"'“”–—]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _khoi_phuc_phay_cum_tu(cau_moi: str, noi_dung_chinh: str) -> str:
    """Khôi phục dấu phẩy bị mô hình làm rơi trong các cụm từ trùng nguyên từ với lời gốc (Claude #2)."""
    goc = unicodedata.normalize("NFC", khung.lam_sach_chuoi_an_toan(noi_dung_chinh))
    # Tìm các chuỗi có dấu phẩy giữa hai từ (không phải số thập phân 3,5)
    # Quét từng dấu phẩy kèm 2 từ trước và 2 từ sau để thay thế chính xác không nhầm ngữ cảnh
    ket = cau_moi
    token_rx = re.compile(r"[^\s,;:.!?]+|,\s*")
    toks = token_rx.findall(goc)
    for idx, tk in enumerate(toks):
        if not tk.startswith(","):
            continue
        truoc = [t for t in toks[max(0, idx - 2) : idx] if not t.startswith(",")]
        sau = [t for t in toks[idx + 1 : min(len(toks), idx + 3)] if not t.startswith(",")]
        if not truoc or not sau:
            continue
        # Thử neo ngữ cảnh dài nhất trước (2+2, 1+2, 2+1, 1+1)
        for n_tr, n_sa in ((len(truoc), len(sau)), (1, len(sau)), (len(truoc), 1), (1, 1)):
            tr_sub = truoc[-n_tr:]
            sa_sub = sau[:n_sa]
            if not tr_sub or not sa_sub:
                continue
            cum_mat_phay = " ".join(tr_sub) + " " + " ".join(sa_sub)
            cum_co_phay = " ".join(tr_sub) + ", " + " ".join(sa_sub)
            pat = re.compile(r"(?<!\w)" + re.escape(cum_mat_phay) + r"(?!\w)", re.I)
            if pat.search(ket):
                def _thay(m: re.Match, tr_len=len(" ".join(tr_sub))) -> str:
                    orig = m.group(0)
                    # Giữ nguyên chữ hoa/thường hiện có trong câu mới, chỉ chèn dấu phẩy đúng vị trí
                    return orig[:tr_len] + "," + orig[tr_len:]
                ket = pat.sub(_thay, ket)
                break
    return ket


def chuan_hoa_va_khoi_phuc_than(truong: dict, than_obj: dict) -> dict:
    """Chuẩn hóa hiển thị từng mục/điều trước khi kiểm thân (R02) và khôi phục câu gốc/dấu phẩy (Claude #1, #2, #5)."""
    loai = str(truong.get("loaiVanBan") or "").strip()
    noi_dung_chinh = str(truong.get("noiDungChinh") or "")
    la_qd = loai == "Quyết định (cá biệt)"
    la_cd = loai == "Công điện"
    khoa = "dieu" if la_qd else "muc"
    ds_raw = list(than_obj.get(khoa) or [])

    # Lập bảng đối chiếu câu gốc (và cặp 2 câu liền nhau) theo khóa không dấu câu
    cau_goc = tach_cau_nguyen_van(noi_dung_chinh)
    map_goc: dict[str, str] = {}
    for idx, c in enumerate(cau_goc):
        c_chuan = khung.chuan_hoa_muc_hien_thi(loai, c, bo_lap_yeu_cau=la_cd)
        k = _khoa_khong_dau_cau(c_chuan)
        if k:
            map_goc.setdefault(k, c_chuan)
        k_tho = _khoa_khong_dau_cau(c)
        if k_tho:
            map_goc.setdefault(k_tho, c_chuan)
        if idx + 1 < len(cau_goc):
            ghep = c + " " + cau_goc[idx + 1]
            ghep_chuan = khung.chuan_hoa_muc_hien_thi(loai, ghep, bo_lap_yeu_cau=la_cd)
            kg = _khoa_khong_dau_cau(ghep_chuan)
            if kg:
                map_goc.setdefault(kg, ghep_chuan)

    ds_kq: list[str] = []
    for raw in ds_raw:
        nd = khung.chuan_hoa_muc_hien_thi(loai, str(raw), bo_lap_yeu_cau=la_cd)
        if not nd:
            continue
        k_nd = _khoa_khong_dau_cau(nd)
        if k_nd in map_goc:
            nd = map_goc[k_nd]
        else:
            nd = _khoi_phuc_phay_cum_tu(nd, noi_dung_chinh)
        ds_kq.append(nd)
    return {khoa: ds_kq}


# ======================================================================================
# 5. Điều phối soạn theo khung (sinh -> kiểm -> sinh lại 1 lần -> bỏ trùng / nguyen_van)
# ======================================================================================
def _loi_than(ds_kiem: list[dict]) -> list[dict]:
    return [x for x in ds_kiem if x.get("ma") in MA_THAN_LOI]


def _loi_chuyen_nguyen_van(ds_kiem: list[dict]) -> list[dict]:
    return [x for x in ds_kiem if x.get("ma") in MA_THAN_CHUYEN_NGUYEN_VAN]


def soan_theo_khung(
    truong: dict,
    goi_sinh,
    *,
    lora_scale: float | None = 0.0,
    tien_do=None,
) -> dict:
    """Thực hiện trọn vòng soạn theo khung cho một yêu cầu.

    goi_sinh(prompt, json_schema, lora_scale, tien_do=cb) -> (chuoi_json, thong_so_dict)
    """
    loai = str(truong.get("loaiVanBan") or "").strip()
    schema = json_schema_cho_loai(loai)

    def _boc_tien_do(chuoi_json_do: str) -> None:
        if not tien_do:
            return
        than_do = doc_json_do(chuoi_json_do, loai)
        tien_do(khung.dung_van_ban(truong, than_do, dang_sinh=True))

    so_lan = 0
    giay_dau_lan1: float | None = None
    tong_giay = 0.0
    ma_kiem_lan1: list[str] = []
    loi_lan1: list[dict] = []
    than_hien_tai: dict | None = None
    kiem_hien_tai: list[dict] = []

    # Lần 1
    prompt_1 = tao_loi_nhac(truong)
    so_lan += 1
    raw_1, ts_1 = goi_sinh(prompt_1, schema, lora_scale, tien_do=_boc_tien_do if tien_do else None)
    giay_dau_lan1 = ts_1.get("giay_chu_dau") if isinstance(ts_1, dict) else None
    tong_giay += float((ts_1 or {}).get("giay_xong") or 0.0)

    than_1 = doc_json_day_du(raw_1, loai)
    if than_1 is None:
        loi_lan1 = [{
            "nhom": "than",
            "ma": "kiem.than.dong_la",
            "trangThai": "canh_bao",
            "thamSo": {"doiTuong": "JSON không hợp lệ hoặc bị cụt"},
        }]
        kiem_1 = list(loi_lan1)
        if not str(truong.get("nguoiKy") or "").strip():
            kiem_1.append({"nhom": "ky", "ma": "kiem.ky.thieu_ten", "trangThai": "canh_bao", "thamSo": {}})
    else:
        # Kiểm dong_la trên nguyên bản trước, rồi chuẩn hóa hiển thị & khôi phục dấu câu (R02, Claude #2) trước khi kiểm thân đầy đủ
        than_1 = chuan_hoa_va_khoi_phuc_than(truong, than_1)
        kiem_1 = kiem_than(truong, than_1)
        loi_lan1 = _loi_than(kiem_1)

    ma_kiem_lan1 = [x["ma"] for x in kiem_1]
    than_hien_tai = than_1
    kiem_hien_tai = kiem_1

    # Có lỗi ở bốn mã than -> sinh lại đúng một lần kèm danh sách lỗi
    if loi_lan1:
        prompt_2 = tao_loi_nhac(truong, loi_lan1)
        so_lan += 1
        raw_2, ts_2 = goi_sinh(prompt_2, schema, lora_scale, tien_do=_boc_tien_do if tien_do else None)
        tong_giay += float((ts_2 or {}).get("giay_xong") or 0.0)
        than_2 = doc_json_day_du(raw_2, loai)
        if than_2 is None:
            kiem_2 = [{
                "nhom": "than",
                "ma": "kiem.than.dong_la",
                "trangThai": "canh_bao",
                "thamSo": {"doiTuong": "JSON không hợp lệ hoặc bị cụt"},
            }]
            if not str(truong.get("nguoiKy") or "").strip():
                kiem_2.append({"nhom": "ky", "ma": "kiem.ky.thieu_ten", "trangThai": "canh_bao", "thamSo": {}})
        else:
            than_2 = chuan_hoa_va_khoi_phuc_than(truong, than_2)
            kiem_2 = kiem_than(truong, than_2)
        than_hien_tai = than_2
        kiem_hien_tai = kiem_2

    # Xử lý kết quả cuối sau (tối đa) 2 lần sinh
    cach_viet = "mo_hinh"
    if than_hien_tai is None or _loi_chuyen_nguyen_van(kiem_hien_tai):
        cach_viet = "nguyen_van"
        than_hien_tai = chuan_hoa_va_khoi_phuc_than(truong, dung_than_nguyen_van(truong))
        kiem_hien_tai = kiem_than(truong, than_hien_tai)
    elif any(x.get("ma") == "kiem.than.trung_y" for x in kiem_hien_tai):
        khoa = "dieu" if loai == "Quyết định (cá biệt)" else "muc"
        tu_dv_nd = _tap_tu_dau_vao_noi_dung(truong)
        tu_truoc = _tap_tu_noi_dung(" ".join(than_hien_tai.get(khoa) or [])) & tu_dv_nd
        than_sau = bo_muc_trung(loai, than_hien_tai, truong)
        tu_sau = _tap_tu_noi_dung(" ".join(than_sau.get(khoa) or [])) & tu_dv_nd
        kiem_sau = kiem_than(truong, than_sau)
        # Bảo vệ R04: nếu xóa mục trùng làm mất bất kỳ từ nội dung đầu vào nào hoặc phát sinh lỗi -> về nguyen_van
        if not (than_sau.get(khoa) or []) or (tu_truoc - tu_sau) or _loi_chuyen_nguyen_van(kiem_sau):
            cach_viet = "nguyen_van"
            than_hien_tai = chuan_hoa_va_khoi_phuc_than(truong, dung_than_nguyen_van(truong))
            kiem_hien_tai = kiem_than(truong, than_hien_tai)
        else:
            than_hien_tai = than_sau
            kiem_hien_tai = kiem_sau

    van_ban = khung.dung_van_ban(truong, than_hien_tai, dang_sinh=False)
    return {
        "vanBan": van_ban,
        "than": than_hien_tai,
        "cachViet": cach_viet,
        "soLanSinh": so_lan,
        "maKiemLan1": ma_kiem_lan1,
        "maKiemCuoi": [x["ma"] for x in kiem_hien_tai],
        "kiemThan": kiem_hien_tai,
        "giayChuDau": giay_dau_lan1,
        "giayXong": round(tong_giay, 3),
    }
