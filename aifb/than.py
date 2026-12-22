"""Sinh phần thân văn bản dạng JSON, đọc JSON dở, kiểm thân và chuyển nguyên văn (aifb/than.py).

Bám mục 4 và mục 5 của THIET-KE-SOAN-KHUNG.md:
- Lời nhắc chỉ cho phép diễn đạt lại và sắp xếp ý người dùng đưa; cấm tự thêm việc, người,
  cơ quan, số liệu, ngày tháng, văn bản viện dẫn.
- json_schema cho bốn loại văn bản (Công văn/Thông báo/Công điện: mo_dau, muc[1..8], ket;
  Quyết định (cá biệt): dieu[2..6]).
- Đọc JSON dở an toàn khi đang stream để ghép ngay vào khung (chu.toanVan).
- Chọn bật/tắt LoRA (scale 1.0 hoặc 0.0) theo từng yêu cầu.
- Kiểm thân 4 mã (tu_them, bo_sot, trung_y, dong_la) cộng kiem.ky.thieu_ten; sinh lại đúng
  một lần kèm danh sách lỗi; còn trung_y thì bỏ mục sau; còn lỗi khác thì chuyển nguyen_van.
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
    "tên loại, trích yếu, Kính gửi, căn cứ, Nơi nhận, chức vụ ký, họ tên người ký hay dấu './.'.\n"
    "3. Chỉ diễn đạt lại cho trang trọng, mạch lạc và sắp xếp ý từ mục \"Nội dung chính\" mà người dùng cung cấp.\n"
    "4. Tuyệt đối KHÔNG tự thêm việc mới, KHÔNG thêm tên người, tên cơ quan, đơn vị, số liệu, mốc ngày, "
    "hay số ký hiệu văn bản viện dẫn nào không có trong thông tin đầu vào. Thông tin nào thiếu thì bỏ qua.\n"
    "5. Giữ đầy đủ mọi số liệu, ngày tháng, tên cơ quan, tên người đã nêu trong \"Nội dung chính\".\n"
    "6. Không dùng chỗ trống kiểu [Họ và tên], dấu ba chấm '…', ký tự nước ngoài, ký hiệu Markdown, "
    "không viết dòng in hoa toàn bộ, không lặp ý giữa các mục."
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
    """Trả json_schema cho llama-server theo loại văn bản (mục 4 thiết kế)."""
    if loai_van_ban == "Quyết định (cá biệt)":
        return {
            "type": "object",
            "properties": {
                "dieu": {
                    "type": "array",
                    "items": {"type": "string", "minLength": 5},
                    "minItems": 2,
                    "maxItems": 6,
                }
            },
            "required": ["dieu"],
            "additionalProperties": False,
        }
    return {
        "type": "object",
        "properties": {
            "mo_dau": {"type": "string"},
            "muc": {
                "type": "array",
                "items": {"type": "string", "minLength": 5},
                "minItems": 1,
                "maxItems": 8,
            },
            "ket": {"type": "string"},
        },
        "required": ["mo_dau", "muc", "ket"],
        "additionalProperties": False,
    }


def _ds_chuoi(v) -> list[str]:
    if not v:
        return []
    if isinstance(v, str):
        return [x.strip() for x in v.splitlines() if x.strip()]
    return [str(x).strip() for x in v if str(x).strip()]


def tao_loi_nhac(truong: dict, ds_loi_cu: list[dict] | None = None) -> str:
    """Dựng lời nhắc phần người dùng từ biểu mẫu mục 3 (và danh sách lỗi nếu là lần sinh lại)."""
    loai = str(truong.get("loaiVanBan") or "").strip()
    co_quan = str(truong.get("coQuan") or "").strip()
    ngay = str(truong.get("ngay") or "").strip()
    trich_yeu = str(truong.get("trichYeu") or "").strip()
    noi_dung = str(truong.get("noiDungChinh") or "").strip()
    kinh_gui = _ds_chuoi(truong.get("kinhGui"))
    can_cu = _ds_chuoi(truong.get("canCu"))

    dong = [
        f"Hãy soạn PHẦN THÂN cho văn bản loại \"{loai}\" với thông tin đầu vào sau:",
        f"- Cơ quan ban hành: {co_quan}",
        f"- Ngày ban hành: {ngay}",
        f"- Trích yếu: {trich_yeu}",
    ]
    if kinh_gui:
        dong.append("- Nơi nhận chính (Kính gửi / điện): " + "; ".join(kinh_gui))
    if can_cu:
        dong.append("- Căn cứ đã có ở khung: " + "; ".join(can_cu))
    dong.append(f"- Nội dung chính người dùng cung cấp:\n{noi_dung}")
    dong.append("")

    if loai == "Quyết định (cá biệt)":
        dong.append(
            "Yêu cầu định dạng JSON {\"dieu\": [...]} (2 đến 6 điều):\n"
            "- Không tự ghi \"Điều 1.\", \"Điều 2.\" ở đầu mỗi phần tử vì hệ thống sẽ tự đánh số.\n"
            "- Các điều đầu thể hiện đầy đủ nội dung người dùng cung cấp, giữ nguyên mọi số liệu, ngày tháng, tên cơ quan, tên người.\n"
            "- Điều cuối quy định hiệu lực thi hành và trách nhiệm thi hành; chỉ nêu cơ quan có trong đầu vào hoặc dùng cụm chung \"Thủ trưởng các cơ quan, đơn vị liên quan\", không tự thêm tên cơ quan mới."
        )
    else:
        ghi_chu_loai = (
            " Không viết lại dòng \"... điện:\" trong mo_dau."
            if loai == "Công điện"
            else ""
        )
        dong.append(
            "Yêu cầu định dạng JSON {\"mo_dau\": \"...\", \"muc\": [...], \"ket\": \"...\"} (muc gồm 1 đến 8 phần tử):\n"
            f"- mo_dau: 1 câu dẫn nhập ngắn phù hợp ngữ cảnh.{ghi_chu_loai}\n"
            "- muc: các ý triển khai từ \"Nội dung chính\", không tự ghi số thứ tự \"1.\", \"2.\" ở đầu vì hệ thống tự đánh số; mỗi ý một nội dung riêng, không lặp lại ý của mục khác.\n"
            "- ket: 1 câu kết đề nghị thực hiện hoặc báo cáo (nếu có hạn báo cáo thì giữ đúng ngày trong đầu vào; có thể để rỗng nếu mọi ý đã nêu đủ trong muc).\n"
            "- Giữ đầy đủ mọi số liệu, ngày tháng, tên cơ quan, tên người trong \"Nội dung chính\" và không thêm bất kỳ tên người, cơ quan, số liệu, ngày tháng hay số hiệu văn bản nào ngoài đầu vào."
        )

    if ds_loi_cu:
        dong.append("")
        dong.append("Lần soạn trước bị phát hiện các lỗi sau, hãy sửa triệt để ở lần này:")
        for item in ds_loi_cu:
            ma_loi = item.get("ma", "")
            ts = item.get("thamSo") or {}
            chi_tiet = ts.get("doiTuong") or ts.get("chiTiet") or ""
            if ma_loi == "kiem.than.tu_them":
                dong.append(f"- {ma_loi}: bỏ các thông tin tự thêm không có trong đầu vào ({chi_tiet}).")
            elif ma_loi == "kiem.than.bo_sot":
                dong.append(f"- {ma_loi}: bổ sung đầy đủ các số liệu, ngày tháng, cơ quan bị thiếu ({chi_tiet}).")
            elif ma_loi == "kiem.than.trung_y":
                dong.append(f"- {ma_loi}: gộp hoặc bỏ các mục bị trùng ý ({chi_tiet}).")
            elif ma_loi == "kiem.than.dong_la":
                dong.append(f"- {ma_loi}: xóa dòng in hoa toàn bộ, chỗ trống [...], dấu '…' hoặc ký tự lạ ({chi_tiet}).")
            else:
                dong.append(f"- {ma_loi}: {chi_tiet}")

    return "\n".join(dong)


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
            return "".join(out), i + 1, True
        if ch == "\\":
            if i + 1 >= n:
                return "".join(out), n, False
            nxt = s[i + 1]
            if nxt in _ESCAPE_MAP:
                out.append(_ESCAPE_MAP[nxt])
                i += 2
            elif nxt == "u":
                if i + 6 <= n:
                    hex_part = s[i + 2 : i + 6]
                    try:
                        out.append(chr(int(hex_part, 16)))
                        i += 6
                        continue
                    except ValueError:
                        pass
                return "".join(out), n, False
            else:
                out.append(nxt)
                i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out), n, False


def _bo_khoang(s: str, i: int) -> int:
    n = len(s)
    while i < n and s[i] in " \t\r\n":
        i += 1
    return i


def _chuan_hoa_ket_qua_json(obj: dict, loai_van_ban: str) -> dict:
    if loai_van_ban == "Quyết định (cá biệt)":
        dieu = obj.get("dieu")
        if isinstance(dieu, list):
            return {"dieu": [str(x) for x in dieu if isinstance(x, str)]}
        return {"dieu": []}
    mo_dau = obj.get("mo_dau") if isinstance(obj.get("mo_dau"), str) else ""
    muc_raw = obj.get("muc")
    muc = [str(x) for x in muc_raw if isinstance(x, str)] if isinstance(muc_raw, list) else []
    ket = obj.get("ket") if isinstance(obj.get("ket"), str) else ""
    return {"mo_dau": mo_dau, "muc": muc, "ket": ket}


def doc_json_do(chuoi_tho: str, loai_van_ban: str) -> dict:
    """Đọc an toàn chuỗi JSON đầy đủ hoặc đang stream dở, không bao giờ ném ngoại lệ."""
    s = (chuoi_tho or "").strip()
    if not s:
        return _chuan_hoa_ket_qua_json({}, loai_van_ban)

    # Thử đọc chuẩn trước
    try:
        d = json.loads(s)
        if isinstance(d, dict):
            return _chuan_hoa_ket_qua_json(d, loai_van_ban)
    except Exception:
        pass

    # Cắt bỏ phần rác trước dấu '{' đầu tiên nếu có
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
                    # Bỏ qua token lạ trong mảng
                    i += 1
            ket[key] = arr
        else:
            # Bỏ qua giá trị không phải chuỗi/mảng tới dấu phẩy hoặc đóng ngoặc
            while i < n and s[i] not in ",}":
                i += 1

    return _chuan_hoa_ket_qua_json(ket, loai_van_ban)


def doc_json_day_du(chuoi_tho: str, loai_van_ban: str) -> dict | None:
    """Đọc JSON hoàn chỉnh; trả None nếu chuỗi không phải JSON hợp lệ hoặc thiếu trường bắt buộc."""
    s = (chuoi_tho or "").strip()
    if not s:
        return None
    try:
        d = json.loads(s)
    except Exception:
        return None
    if not isinstance(d, dict):
        return None
    if loai_van_ban == "Quyết định (cá biệt)":
        dieu = d.get("dieu")
        if not isinstance(dieu, list) or len(dieu) < 2:
            return None
        dieu_sach = [str(x).strip() for x in dieu if isinstance(x, str) and str(x).strip()]
        if len(dieu_sach) < 2:
            return None
        return {"dieu": dieu_sach}
    if not isinstance(d.get("muc"), list):
        return None
    muc_sach = [str(x).strip() for x in d["muc"] if isinstance(x, str) and str(x).strip()]
    if not muc_sach:
        return None
    mo_dau = str(d.get("mo_dau") or "").strip() if isinstance(d.get("mo_dau"), str) else ""
    ket = str(d.get("ket") or "").strip() if isinstance(d.get("ket"), str) else ""
    return {"mo_dau": mo_dau, "muc": muc_sach, "ket": ket}


# ======================================================================================
# 3. Chuẩn hoá và trích thực thể cho kiểm thân (mục 5)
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
_RE_DIEU_NOI_BO = re.compile(r"\b(?:Điều|Khoản|khoản|Điểm|điểm|Mục|mục)\s+(\d{1,2})\b")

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

# Địa danh / cụm cố định bắt đầu bằng họ tiếng Việt để tránh bắt nhầm là tên người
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

# Nhận diện cơ quan / đơn vị hành chính cụ thể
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
    r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af\u0400-\u04ff\ufffd\x00-\x08\x0b\x0c\x0e-\x1f]"
)
_RE_CHU_CAI = re.compile(r"[A-Za-zÀ-ỹĐđ]")


def chuan_hoa_so(s: str) -> str:
    """Chuẩn hoá số để 03 == 3, 1.500 == 1500, 0,8 == 0.8."""
    t = s.strip()
    if not t:
        return ""
    # Dấu chấm ngăn cách hàng nghìn: 1.500 hoặc 1.200.000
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
            # Tránh nhầm 24/24 hoặc phân số không phải ngày tháng
            if not (1 <= d <= 31 and 1 <= mo <= 12):
                continue
            if rx is _RE_NGAY_THANG_SO and "ngày" not in m.group(0).lower():
                # Chỉ tính dd/mm không có chữ "ngày" nếu không giống tỷ lệ 1/2, 2/3, 3/4, 24/24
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
            # Bỏ qua trường hợp có chữ thường hoàn toàn như "m/s" hay "km/h"
            if not any(c.isupper() for c in ky):
                continue
            ch = _chuan_hoa_ky_hieu(so, nam, ky)
            ket.setdefault(ch, m.group(0))
            spans.append((m.start(), m.end()))
    return ket, spans


def trich_so(van_ban: str, spans_bo: list[tuple[int, int]], *, bo_dieu_noi_bo: bool = False) -> dict[str, str]:
    """Trích các số độc lập (ngoài ngày, ký hiệu văn bản và tham chiếu Điều/Khoản nội bộ)."""
    s = unicodedata.normalize("NFC", van_ban or "")
    bo = list(spans_bo)
    if bo_dieu_noi_bo:
        for m in _RE_DIEU_NOI_BO.finditer(s):
            bo.append((m.start(1), m.end(1)))

    def _trong_bo(a: int, b: int) -> bool:
        return any(not (b <= sa or a >= sb) for sa, sb in bo)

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
            # Bỏ cụm quá chung không chỉ cơ quan cụ thể (ví dụ "ban hành", "bộ phận", "phòng chống")
            if ch in (
                "bộ phận", "bộ máy", "bộ tiêu chí", "ban hành", "ban đầu",
                "sở hữu", "sở thích", "cục bộ", "công an nhân dân",
                "văn phòng", "trung tâm", "ban quản lý", "cơ quan",
            ):
                continue
            # Với _RE_CQ_CHUNG, tránh cụm bắt đầu bằng "Bộ " theo sau là chữ thường đã bị cắt còn 1 từ
            if len(ch.split()) < 2 and ch not in ("ubnd", "hdnd", "vpcp", "ttcp"):
                continue
            ket.setdefault(ch, goc)
    return ket


def _co_quan_khop(cq_chuan: str, tap_cq_dau_vao: set[str], van_ban_dau_vao_chuan: str) -> bool:
    """Kiểm một tên cơ quan đã chuẩn hoá có khớp với đầu vào hay không (tính cả dạng rút gọn)."""
    if cq_chuan in tap_cq_dau_vao:
        return True
    if cq_chuan in van_ban_dau_vao_chuan:
        return True
    for dv in tap_cq_dau_vao:
        # "ubnd tỉnh" khớp "ubnd tỉnh lâm đồng"; "sở tài chính" khớp "sở tài chính tỉnh nghệ an"
        if dv.startswith(cq_chuan + " ") or cq_chuan.startswith(dv + " "):
            return True
        # "ubnd các xã, phường" khớp "ubnd các xã, phường, đặc khu"
        if cq_chuan in dv or dv in cq_chuan:
            # Tránh khớp quá ngắn như "bộ" hay "sở"
            ngan = cq_chuan if len(cq_chuan) <= len(dv) else dv
            if len(ngan) >= 8:
                return True
    # Nếu đầu vào nhắc "ubnd tỉnh <X>" thì "ubnd tỉnh" hợp lệ
    if cq_chuan in ("ubnd tỉnh", "ubnd tp", "ubnd thành phố", "ubnd xã", "ubnd phường"):
        goc_cap = cq_chuan.split()[-1]
        if any(dv.startswith("ubnd " + goc_cap) or dv.startswith("ubnd các " + goc_cap) for dv in tap_cq_dau_vao):
            return True
    # "ubnd" đứng một mình hợp lệ nếu đầu vào đã có "ubnd ..."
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
        # Nếu chỉ 2 từ (ví dụ "Lâm Đồng", "Hà Nội", "Tăng Cường"), chỉ lấy nếu sau xưng hô hoặc >= 3 từ
        so_tu = len(ten.split())
        if so_tu < 3:
            continue
        # Bỏ nếu là một phần của cụm cơ quan/địa danh (đứng sau "tỉnh", "thành phố", "sở", "bộ", "đường", "phường", "xã")
        truoc = s[max(0, m.start() - 20) : m.start()].lower()
        if re.search(r"(?:tỉnh|thành phố|tp\.?|huyện|quận|xã|phường|đặc khu|đường|phố|trường|bệnh viện|sở|bộ)\s+$", truoc):
            continue
        ket.setdefault(ch, ten)
    return ket


def _tap_tu(s: str) -> set[str]:
    t = unicodedata.normalize("NFC", s or "").lower()
    t = re.sub(r"\A(?:điều\s+\d+[.:]|\d{1,2}[.)])\s*", "", t)
    return set(re.findall(r"[0-9a-zà-ỹđ]+", t))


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
    mo_dau = str(than_obj.get("mo_dau") or "").strip()
    muc = [str(x).strip() for x in (than_obj.get("muc") or []) if str(x).strip()]
    ket = str(than_obj.get("ket") or "").strip()
    tat_ca = ([mo_dau] if mo_dau else []) + muc + ([ket] if ket else [])
    return tat_ca, muc


def kiem_than(truong: dict, than_obj: dict) -> list[dict]:
    """Kiểm phần thân sau khi sinh theo mục 5 của THIET-KE-SOAN-KHUNG.md.

    Trả danh sách mục kiểm dạng {nhom, ma, trangThai, thamSo}.
    """
    loai = str(truong.get("loaiVanBan") or "").strip()
    noi_dung_chinh = str(truong.get("noiDungChinh") or "").strip()
    nguoi_ky = str(truong.get("nguoiKy") or "").strip()

    # Dựng chuỗi toàn bộ đầu vào (kể cả ngày dạng chữ để khớp ngày dd tháng mm năm yyyy)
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

    tat_ca_doan, ds_muc = _cac_doan_than(loai, than_obj if isinstance(than_obj, dict) else {})
    van_than = "\n".join(tat_ca_doan)
    van_than_chuan = _chuan_hoa_ten_cq(van_than)

    ket_kiem: list[dict] = []

    # --- Chuẩn bị thực thể của đầu vào, nội dung chính và phần thân ---
    dv_ngay_iso, dv_ngay_thang, dv_nam, dv_sp_ngay = trich_ngay(toan_bo_dv)
    dv_kh, dv_sp_kh = trich_ky_hieu_vb(toan_bo_dv)
    dv_so = trich_so(toan_bo_dv, dv_sp_ngay + dv_sp_kh)
    dv_so_hop_le = set(dv_so.keys()) | dv_nam
    dv_cq = trich_co_quan(toan_bo_dv)
    dv_cq_set = set(dv_cq.keys())
    dv_ten = trich_ten_nguoi(toan_bo_dv)

    nd_ngay_iso, nd_ngay_thang, _nd_nam, nd_sp_ngay = trich_ngay(noi_dung_chinh)
    nd_kh, nd_sp_kh = trich_ky_hieu_vb(noi_dung_chinh)
    nd_so = trich_so(noi_dung_chinh, nd_sp_ngay + nd_sp_kh)
    nd_cq = trich_co_quan(noi_dung_chinh)

    th_ngay_iso, th_ngay_thang, _th_nam, th_sp_ngay = trich_ngay(van_than)
    th_kh, th_sp_kh = trich_ky_hieu_vb(van_than)
    th_so = trich_so(
        van_than,
        th_sp_ngay + th_sp_kh,
        bo_dieu_noi_bo=(loai == "Quyết định (cá biệt)"),
    )
    th_cq = trich_co_quan(van_than)
    th_cq_set = set(th_cq.keys())
    th_ten = trich_ten_nguoi(van_than)

    # 1. kiem.than.tu_them: số, ngày, ký hiệu văn bản, tên người, tên cơ quan không có trong đầu vào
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
        if ten_ch not in dv_ten and ten_ch not in toan_bo_dv.lower():
            tu_them.append(ten_goc)
    for cq_ch, cq_goc in th_cq.items():
        if not _co_quan_khop(cq_ch, dv_cq_set, toan_bo_dv_chuan):
            tu_them.append(cq_goc)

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

    # 2. kiem.than.bo_sot: số, ngày, cơ quan trong nội dung chính không có trong thân
    bo_sot: list[str] = []
    for iso in sorted(nd_ngay_iso):
        if iso not in th_ngay_iso:
            # Chấp nhận nếu phần thân ghi dd/mm cùng ngày tháng khi cùng năm văn bản? Không, mất năm vẫn tính sót nếu đầu vào có đủ năm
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

    # 3. kiem.than.trung_y: hai mục giống nhau từ 0,8 trở lên (tập từ)
    cap_trung: list[tuple[int, int, float]] = []
    tap_tu_muc = [_tap_tu(m) for m in ds_muc]
    for i in range(len(ds_muc)):
        for j in range(i + 1, len(ds_muc)):
            diem = _jaccard(tap_tu_muc[i], tap_tu_muc[j])
            if diem >= 0.8:
                cap_trung.append((i, j, round(diem, 2)))
    if cap_trung:
        mo_ta = ", ".join(f"mục {i + 1} và {j + 1} ({d})" for i, j, d in cap_trung[:4])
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


def bo_muc_trung(loai_van_ban: str, than_obj: dict) -> dict:
    """Bỏ mục sau khi còn lỗi trung_y (Jaccard >= 0,8) theo mục 5 thiết kế."""
    khoa = "dieu" if loai_van_ban == "Quyết định (cá biệt)" else "muc"
    ds = [str(x).strip() for x in (than_obj.get(khoa) or []) if str(x).strip()]
    giu: list[str] = []
    giu_tu: list[set[str]] = []
    for m in ds:
        w = _tap_tu(m)
        if any(_jaccard(w, prev) >= 0.8 for prev in giu_tu):
            continue
        giu.append(m)
        giu_tu.append(w)
    if loai_van_ban == "Quyết định (cá biệt)":
        return {"dieu": giu}
    return {
        "mo_dau": str(than_obj.get("mo_dau") or "").strip(),
        "muc": giu,
        "ket": str(than_obj.get("ket") or "").strip(),
    }


# ======================================================================================
# 4. Đường dự phòng nguyen_van: tách nội dung chính thành câu, mỗi câu một mục
# ======================================================================================
_VIET_TAT_CHAM = (
    "TP.", "TS.", "PGS.", "GS.", "ThS.", "BS.", "KS.", "CN.",
    "TM.", "KT.", "TL.", "TUQ.", "Q.", "STT.", "Đ/c.", "V/v.",
)
_RE_TACH_CAU = re.compile(r"(?<=[.!?])\s+(?=[A-ZĐÀ-Ỹ0-9\"“])")


def tach_cau_nguyen_van(noi_dung_chinh: str) -> list[str]:
    """Tách nội dung chính thành các câu trọn vẹn, không tách nhầm sau chữ viết tắt."""
    s = unicodedata.normalize("NFC", noi_dung_chinh or "").replace("\r\n", "\n").strip()
    if not s:
        return []
    cau_kq: list[str] = []
    for doan in s.splitlines():
        g = re.sub(r"[ \t]+", " ", doan).strip()
        if not g:
            continue
        # Bỏ gạch đầu dòng hoặc số thứ tự sẵn có
        g = re.sub(r"\A(?:[-–—+•]\s*|\d{1,2}[.)]\s*)", "", g).strip()
        if not g:
            continue
        # Tạm ẩn dấu chấm của chữ viết tắt để không tách giữa câu
        tam = g
        for idx, vt in enumerate(_VIET_TAT_CHAM):
            tam = tam.replace(vt, f"__VT{idx}__")
        manh = _RE_TACH_CAU.split(tam)
        for p in manh:
            p_khoi = p.strip()
            for idx, vt in enumerate(_VIET_TAT_CHAM):
                p_khoi = p_khoi.replace(f"__VT{idx}__", vt)
            if p_khoi:
                cau_kq.append(p_khoi)
    return cau_kq


def dung_than_nguyen_van(truong: dict) -> dict:
    """Dựng đối tượng phần thân theo đường nguyen_van (mục 5 thiết kế)."""
    loai = str(truong.get("loaiVanBan") or "").strip()
    cau = tach_cau_nguyen_van(str(truong.get("noiDungChinh") or ""))
    if not cau:
        cau = [str(truong.get("noiDungChinh") or "").strip()]
    if loai == "Quyết định (cá biệt)":
        dieu = list(cau)
        if len(dieu) < 2:
            dieu.append(
                "Quyết định này có hiệu lực kể từ ngày ký. Thủ trưởng các cơ quan, đơn vị liên quan chịu trách nhiệm thi hành Quyết định này."
            )
        return {"dieu": dieu}
    return {"mo_dau": "", "muc": cau, "ket": ""}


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
            kiem_2 = kiem_than(truong, than_2)
        than_hien_tai = than_2
        kiem_hien_tai = kiem_2

    # Xử lý kết quả cuối sau (tối đa) 2 lần sinh
    cach_viet = "mo_hinh"
    if than_hien_tai is None or _loi_chuyen_nguyen_van(kiem_hien_tai):
        cach_viet = "nguyen_van"
        than_hien_tai = dung_than_nguyen_van(truong)
        kiem_hien_tai = kiem_than(truong, than_hien_tai)
    elif any(x.get("ma") == "kiem.than.trung_y" for x in kiem_hien_tai):
        than_hien_tai = bo_muc_trung(loai, than_hien_tai)
        kiem_hien_tai = kiem_than(truong, than_hien_tai)
        # Nếu bỏ trùng xong làm Quyết định còn dưới 2 điều hoặc phát sinh lỗi nặng -> nguyen_van
        if (loai == "Quyết định (cá biệt)" and len(than_hien_tai.get("dieu") or []) < 2) or _loi_chuyen_nguyen_van(kiem_hien_tai):
            cach_viet = "nguyen_van"
            than_hien_tai = dung_than_nguyen_van(truong)
            kiem_hien_tai = kiem_than(truong, than_hien_tai)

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
