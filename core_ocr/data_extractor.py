"""
core_ocr/data_extractor.py - Tầng bóc tách dữ liệu thông minh (Kiến trúc mở rộng Rule-Set)
Kết hợp Kho luật Biểu thức chính quy (ExtractionRuleSet), Phân tích bố cục hình học Bounding Box
và Kho từ điển hành vi tự mở rộng (AdaptiveOCRDictionary).
"""
import re
from datetime import datetime, date
from decimal import Decimal
from typing import Dict, List, Any, Optional, Tuple
from models.entities import InvoiceItem
import numpy as np
from core_ocr.adaptive_dictionary import AdaptiveOCRDictionary
from core_ocr.image_preprocessor import ImagePreprocessor
from core_ocr.tesseract_wrapper import TesseractOCRWrapper


class ExtractionRuleSet:
    """
    KHO HÀNH VI & LUẬT BÓC TÁCH DỮ LIỆU (Mở rộng tại đây khi thêm mẫu hóa đơn mới).
    Mỗi danh sách dưới đây sắp xếp theo độ ưu tiên từ cao xuống thấp.
    """

    # 1. Từ khóa phân tách khu vực Bên bán (phía trên) và Bên mua (phía dưới)
    BUYER_SECTION_ANCHORS: List[str] = [
        "tên đơn vị mua hàng",
        "đơn vị mua hàng",
        "họ tên người mua hàng",
        "người mua hàng",
        "tên đơn vị mua",
        "thông tin người mua",
        "bên mua",
        "khách hàng",
    ]

    # 2. Kho mẫu Regex cho từng trường thông tin Header & Footer
    HEADER_PATTERNS: Dict[str, List[str]] = {
        "tax_code": [
            r"(?:Mã\s*số\s*thuế|MST|Tax\s*Code|Mã\s*thuế)[^\d\n]{0,10}([0-9]{10}(?:-[0-9]{3})?)",
        ],
        "invoice_number": [
            r"(?:Số\s*hóa\s*đơn|Số\s*HĐ|Số|No\.?)[^\d\n]{0,10}([0-9]{6,8})\b",
            r"\b([0-9]{7,8})\b",
        ],
        "invoice_symbol": [
            r"(?:Ký\s*hiệu|Ký\s*hiệu\s*HĐ|Serial)[^A-Z0-9\n]{0,10}([0-9A-Z]{1,2}[A-Z][0-9]{2}[A-Z]{2,4})\b",
            r"(?:Ký\s*hiệu|Mẫu\s*số)[^A-Z0-9/\n]{0,10}([A-Z0-9/_-]{5,15})",
            r"\b([0-9][A-Z][0-9]{2}[A-Z]{2,4})\b",
        ],
        "seller_name": [
            r"^(?:Đơn\s*vị\s*bán\s*hàng|Tên\s*đơn\s*vị\s*bán\s*hàng|Tên\s*người\s*bán|Người\s*bán\s*hàng)[:\s]+([^\n]+)",
        ],
        "seller_address": [
            r"^(?:Địa\s*chỉ|Đ/c|Address)[:\s]+([^\n]+)",
        ],
        "buyer_name": [
            r"^(?:Tên\s*đơn\s*vị\s*mua\s*hàng|Đơn\s*vị\s*mua\s*hàng|Tên\s*đơn\s*vị\s*mua|Đơn\s*vị\s*mua)[:\s]+([^\n]+)",
            r"^(?:Họ\s*tên\s*người\s*mua\s*hàng|Người\s*mua\s*hàng|Khách\s*hàng)[:\s]+([^\n]+)",
        ],
        "sub_total": [
            r"(?:Cộng\s*tiền\s*hàng|Tổng\s*tiền\s*hàng|Tiền\s*hàng\s*chưa\s*thuế|Tổng\s*tiền\s*chưa\s*thuế)[^\d\n]{0,15}([0-9]{1,3}(?:[.,][0-9]{3})+(?:[.,]\d{1,2})?|[0-9]+)",
        ],
        "vat_rate": [
            r"(?:Thuế\s*suất(?:\s*GTGT)?)[^\d\n]{0,15}([0-9]{1,2}(?:[.,][0-9]+)?)\s*%",
        ],
        "vat_amount": [
            r"(?:Tiền\s*thuế\s*GTGT|Tiền\s*thuế|Thuế\s*GTGT)[^\d\n]{0,15}([0-9]{1,3}(?:[.,][0-9]{3})+(?:[.,]\d{1,2})?|[0-9]+)",
        ],
        "total_amount": [
            r"(?:Tổng\s*cộng\s*tiền\s*thanh\s*toán|Tổng\s*tiền\s*thanh\s*toán|Tổng\s*cộng|Thanh\s*toán)[^\d\n]{0,15}([0-9]{1,3}(?:[.,][0-9]{3})+(?:[.,]\d{1,2})?|[0-9]+)",
        ],
    }

    # 3. Kho mẫu ngày tháng
    DATE_PATTERNS: List[Tuple[str, str]] = [
        (r"Ngày\s*(\d{1,2})\s*tháng\s*(\d{1,2})\s*năm\s*(\d{4})", "DMY"),
        (r"(?:Ngày\s*lập|Ngày)[:\s]*(\d{1,2})[/-](\d{1,2})[/-](\d{4})", "DMY"),
        (r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", "DMY"),
    ]

    # 4. Từ khóa nhận diện dòng tiêu đề bảng hàng hóa (Phải khớp >= 2 từ khóa trên CÙNG 1 DÒNG)
    TABLE_HEADER_KEYWORDS: List[str] = [
        "stt", "tên hàng", "hàng hóa", "dịch vụ", "đvt", "dvt", "đơn vị tính",
        "số lượng", "đơn giá", "thành tiền"
    ]

    # 5. Từ khóa nhận diện kết thúc bảng hàng hóa (Footer bảng)
    TABLE_FOOTER_KEYWORDS: List[str] = [
        "cộng tiền hàng", "tổng tiền hàng", "thuế suất", "tiền thuế",
        "tổng cộng", "số tiền bằng chữ", "viết bằng chữ", "người mua hàng"
    ]

    # 6. Danh mục Đơn vị tính (ĐVT) phổ biến để nhận diện và tách khỏi tên hàng
    COMMON_UNITS: List[str] = [
        "Bộ", "Chiếc", "Cái", "Gói", "Hộp", "Thùng", "Kg", "Gram", "Lít",
        "Mét", "Cuộn", "Ram", "Tập", "Quyển", "Chai", "Lọ", "Bình", "Túi",
        "Lon", "Vỉ", "Tấm", "Thanh", "Cây", "Sợi", "Đôi", "Cặp", "Suất",
        "Lần", "Tháng", "Năm", "Giờ", "Ngày", "Bản", "License", "User"
    ]


class DataExtractor:
    """Bộ máy bóc tách thông tin hóa đơn sử dụng kho luật ExtractionRuleSet."""

    @staticmethod
    def _clean_number(num_str: str) -> Decimal:
        """Chuẩn hóa chuỗi số tiền Việt Nam (ví dụ '30.000.000', '1.500,50') về Decimal."""
        if not num_str:
            return Decimal("0.00")
        s = num_str.strip().replace(" ", "")
        if "." in s and "," in s:
            if s.rfind(",") > s.rfind("."):
                s = s.replace(".", "").replace(",", ".")
            else:
                s = s.replace(",", "")
        elif "," in s:
            parts = s.split(",")
            if len(parts) == 2 and len(parts[1]) <= 2:
                s = s.replace(",", ".")
            else:
                s = s.replace(",", "")
        elif "." in s:
            parts = s.split(".")
            if len(parts) == 2 and len(parts[1]) <= 2:
                pass
            else:
                s = s.replace(".", "")

        try:
            return round(Decimal(s), 2)
        except Exception:
            digits = re.sub(r"[^\d.]", "", s)
            try:
                return round(Decimal(digits), 2)
            except Exception:
                return Decimal("0.00")

    @staticmethod
    def _match_first(patterns: List[str], text: str, flags: int = re.IGNORECASE | re.MULTILINE) -> Optional[str]:
        """Duyệt tuần tự danh sách mẫu Regex trong kho luật và trả về kết quả khớp đầu tiên."""
        for pat in patterns:
            m = re.search(pat, text, flags)
            if m:
                return m.group(1).strip()
        return None

    @staticmethod
    def _clean_entity_name(raw_name: str) -> str:
        """Làm sạch phần nhãn dư thừa hoặc ký tự nhiễu cột bị dính vào tên công ty."""
        if not raw_name:
            return ""
        # Cắt bỏ nếu bị dính cột bên phải (ví dụ: 'Ký hiệu:', 'Mẫu số:', 'Số:')
        cleaned = re.split(r"\s+(?:Ký\s*hiệu|Mẫu\s*số|Số\s*HĐ|Số)\s*:", raw_name, flags=re.IGNORECASE)[0]
        # Xóa dấu hai chấm hoặc khoảng trắng thừa ở đầu
        cleaned = re.sub(r"^[:\-\s]+", "", cleaned).strip()
        return cleaned

    @classmethod
    def extract_header_fields(cls, raw_text: str) -> Dict[str, Any]:
        """
        Bóc tách thông tin định danh và tổng quát hóa đơn từ raw_text dựa trên ExtractionRuleSet,
        đồng thời chuẩn hóa qua Từ điển hành vi tự mở rộng.
        """
        result: Dict[str, Any] = {
            "seller_tax_code": "",
            "seller_name": "",
            "seller_address": "",
            "buyer_tax_code": "",
            "buyer_name": "",
            "invoice_number": "",
            "invoice_symbol": "",
            "invoice_date": date.today().strftime("%Y-%m-%d"),
            "sub_total": Decimal("0.00"),
            "vat_rate": Decimal("0.00"),
            "vat_amount": Decimal("0.00"),
            "total_amount": Decimal("0.00"),
        }

        if not raw_text:
            return result

        # Chuẩn hóa ký tự phân cách bảng (nếu Tesseract xuất ra dấu '|') thành khoảng trắng
        normalized_text = raw_text.replace("|", " ")
        lines = [line.strip() for line in normalized_text.splitlines() if line.strip()]

        # 1. Phân chia khu vực Bên bán và Bên mua dựa trên BUYER_SECTION_ANCHORS
        split_idx = -1
        for idx, line in enumerate(lines):
            line_low = line.lower()
            if any(anchor in line_low for anchor in ExtractionRuleSet.BUYER_SECTION_ANCHORS):
                split_idx = idx
                break

        if split_idx != -1:
            seller_section = "\n".join(lines[:split_idx])
            buyer_section = "\n".join(lines[split_idx:])
        else:
            mid = len(lines) // 2
            seller_section = "\n".join(lines[:mid])
            buyer_section = "\n".join(lines[mid:])

        # 2. Mã số thuế Bên bán & Bên mua (BR03)
        mst_patterns = ExtractionRuleSet.HEADER_PATTERNS["tax_code"]
        seller_mst = cls._match_first(mst_patterns, seller_section)
        if not seller_mst:
            seller_mst = cls._match_first(mst_patterns, normalized_text)
        result["seller_tax_code"] = seller_mst or ""

        buyer_mst = cls._match_first(mst_patterns, buyer_section)
        if buyer_mst:
            result["buyer_tax_code"] = buyer_mst
        elif result["seller_tax_code"]:
            for pat in mst_patterns:
                for m in re.findall(pat, normalized_text, re.IGNORECASE):
                    if m.strip() != result["seller_tax_code"]:
                        result["buyer_tax_code"] = m.strip()
                        break

        # 3. Số hóa đơn & Ký hiệu hóa đơn
        result["invoice_number"] = cls._match_first(
            ExtractionRuleSet.HEADER_PATTERNS["invoice_number"], normalized_text
        ) or ""
        result["invoice_symbol"] = cls._match_first(
            ExtractionRuleSet.HEADER_PATTERNS["invoice_symbol"], normalized_text
        ) or ""

        # 4. Ngày lập hóa đơn (YYYY-MM-DD)
        for pat, fmt in ExtractionRuleSet.DATE_PATTERNS:
            dm = re.search(pat, normalized_text, re.IGNORECASE)
            if dm:
                try:
                    d, m, y = dm.groups()
                    result["invoice_date"] = datetime(int(y), int(m), int(d)).date().strftime("%Y-%m-%d")
                    break
                except Exception:
                    continue

        # 5. Tên đơn vị bán hàng (Hỗ trợ gộp nếu tên công ty dài bị ngắt xuống dòng kế tiếp)
        seller_name = cls._match_first(ExtractionRuleSet.HEADER_PATTERNS["seller_name"], seller_section)
        if not seller_name:
            for i, line in enumerate(lines[:10]):
                if any(w in line.upper() for w in ["CÔNG TY", "TNHH", "CỔ PHẦN", "DOANH NGHIỆP"]):
                    seller_name = line
                    if i + 1 < len(lines) and lines[i + 1].isupper() and ":" not in lines[i + 1]:
                        seller_name += " " + lines[i + 1]
                    break
        result["seller_name"] = cls._clean_entity_name(seller_name or "")

        # 6. Tên đơn vị mua hàng (Ưu tiên tên công ty/đơn vị mua trước tên người mua hàng cá nhân)
        buyer_lines = buyer_section.splitlines()
        buyer_name = ""
        company_patterns = [ExtractionRuleSet.HEADER_PATTERNS["buyer_name"][0]]
        person_patterns = [ExtractionRuleSet.HEADER_PATTERNS["buyer_name"][1]]

        for i, line in enumerate(buyer_lines):
            m = cls._match_first(company_patterns, line)
            if m:
                buyer_name = m
                if i + 1 < len(buyer_lines) and buyer_lines[i + 1].isupper() and ":" not in buyer_lines[i + 1]:
                    buyer_name += " " + buyer_lines[i + 1]
                break

        if not buyer_name:
            for i, line in enumerate(buyer_lines):
                m = cls._match_first(person_patterns, line)
                if m:
                    buyer_name = m
                    break

        result["buyer_name"] = cls._clean_entity_name(buyer_name)

        # 7. Địa chỉ bên bán (Hỗ trợ gộp dòng địa chỉ nếu bị xuống hàng)
        seller_lines = seller_section.splitlines()
        seller_addr = ""
        for i, line in enumerate(seller_lines):
            m = cls._match_first(ExtractionRuleSet.HEADER_PATTERNS["seller_address"], line)
            if m:
                seller_addr = m
                if (
                    i + 1 < len(seller_lines)
                    and ":" not in seller_lines[i + 1]
                    and not any(k in seller_lines[i + 1].lower() for k in ["hóa đơn", "ngày", "ký hiệu", "số"])
                ):
                    seller_addr += " " + seller_lines[i + 1]
                break
        result["seller_address"] = seller_addr.strip()

        # 8. Các trường tiền tệ (Cộng tiền hàng, Thuế suất, Tiền thuế, Tổng cộng)
        sub_str = cls._match_first(ExtractionRuleSet.HEADER_PATTERNS["sub_total"], normalized_text)
        if sub_str:
            result["sub_total"] = cls._clean_number(sub_str)

        vat_rate_str = cls._match_first(ExtractionRuleSet.HEADER_PATTERNS["vat_rate"], normalized_text)
        if vat_rate_str:
            result["vat_rate"] = cls._clean_number(vat_rate_str)

        vat_amt_str = cls._match_first(ExtractionRuleSet.HEADER_PATTERNS["vat_amount"], normalized_text)
        if vat_amt_str:
            result["vat_amount"] = cls._clean_number(vat_amt_str)

        tot_str = cls._match_first(ExtractionRuleSet.HEADER_PATTERNS["total_amount"], normalized_text)
        if tot_str:
            result["total_amount"] = cls._clean_number(tot_str)

        # 9. Lưu vết giá trị OCR thô ban đầu trước khi chuẩn hóa tự học
        result["_raw_headers"] = {
            "seller_name": result["seller_name"],
            "seller_address": result["seller_address"],
            "buyer_name": result["buyer_name"],
            "invoice_symbol": result["invoice_symbol"],
        }

        # 10. Chuẩn hóa các cột Header bằng Từ điển hành vi & Hồ sơ MST
        ocr_dict = AdaptiveOCRDictionary.get_instance()

        if result["invoice_symbol"]:
            result["invoice_symbol"] = ocr_dict.normalize_and_match(
                result["invoice_symbol"], category="invoice_symbol", score_cutoff=80
            )

        seller_profile = ocr_dict.lookup_by_tax_code(result["seller_tax_code"])
        if seller_profile:
            if seller_profile.get("name"):
                result["seller_name"] = seller_profile["name"]
            if seller_profile.get("address"):
                result["seller_address"] = seller_profile["address"]
            if result["vat_rate"] == 0 and seller_profile.get("default_vat_rate"):
                result["vat_rate"] = Decimal(str(seller_profile["default_vat_rate"]))
        else:
            if result["seller_name"]:
                result["seller_name"] = ocr_dict.normalize_and_match(
                    result["seller_name"], category="seller_name", score_cutoff=84
                )
            if result["seller_address"]:
                result["seller_address"] = ocr_dict.normalize_and_match(
                    result["seller_address"], category="seller_address", score_cutoff=84
                )

        buyer_profile = ocr_dict.lookup_by_tax_code(result["buyer_tax_code"])
        if buyer_profile and buyer_profile.get("name"):
            result["buyer_name"] = buyer_profile["name"]
        elif result["buyer_name"]:
            result["buyer_name"] = ocr_dict.normalize_and_match(
                result["buyer_name"], category="buyer_name", score_cutoff=84
            )

        # Cân đối tự động theo BR04 nếu một trong các trường tiền bị thiếu
        if result["total_amount"] == 0 and result["sub_total"] > 0:
            if result["vat_amount"] == 0 and result["vat_rate"] > 0:
                result["vat_amount"] = round(result["sub_total"] * (result["vat_rate"] / Decimal("100")), 2)
            result["total_amount"] = result["sub_total"] + result["vat_amount"]
        elif result["sub_total"] == 0 and result["total_amount"] > 0:
            result["sub_total"] = result["total_amount"] - result["vat_amount"]

        return result

    @classmethod
    def _cluster_words_into_rows(cls, words: List[Dict[str, Any]], y_tolerance: Optional[int] = None) -> List[List[Dict[str, Any]]]:
        """Gom cụm các từ có cùng tung độ tâm yc thành từng dòng ngang hoàn chỉnh (tự động co giãn theo cỡ chữ)."""
        if not words:
            return []

        if y_tolerance is None:
            heights = sorted(w["h"] for w in words if w["h"] > 8)
            median_h = heights[len(heights) // 2] if heights else 25
            y_tolerance = max(18, int(median_h * 0.65))

        sorted_words = sorted(words, key=lambda w: w["yc"])
        rows: List[List[Dict[str, Any]]] = []
        current_row: List[Dict[str, Any]] = [sorted_words[0]]
        row_yc = sorted_words[0]["yc"]

        for w in sorted_words[1:]:
            if abs(w["yc"] - row_yc) <= y_tolerance:
                current_row.append(w)
                row_yc = sum(item["yc"] for item in current_row) // len(current_row)
            else:
                current_row.sort(key=lambda item: item["x"])
                rows.append(current_row)
                current_row = [w]
                row_yc = w["yc"]

        if current_row:
            current_row.sort(key=lambda item: item["x"])
            rows.append(current_row)
        return rows

    @classmethod
    def _extract_unit_from_tokens(cls, tokens: List[str]) -> Tuple[Optional[str], List[str]]:
        """Tìm và tách Đơn vị tính (ĐVT) kết hợp Kho luật tĩnh và Từ điển hành vi."""
        ocr_dict = AdaptiveOCRDictionary.get_instance()
        unit_map = {u.lower(): u for u in ExtractionRuleSet.COMMON_UNITS}
        remaining = []
        found_unit = None

        for tok in tokens:
            clean_tok = re.sub(r"[^\wÀ-ỹ]", "", tok)
            low_tok = clean_tok.lower()
            if found_unit is None and clean_tok:
                if low_tok in unit_map:
                    found_unit = unit_map[low_tok]
                    continue
                matched_dvt = ocr_dict.normalize_and_match(clean_tok, category="dvt", score_cutoff=75)
                if matched_dvt in ocr_dict.data.get("dvt", {}):
                    found_unit = matched_dvt
                    continue
            remaining.append(tok)
        return found_unit, remaining

    @classmethod
    def _parse_table_lines(cls, text_lines: List[str]) -> List[InvoiceItem]:
        """Bộ phân tích lõi chuyển danh sách các dòng văn bản vùng bảng thành đối tượng InvoiceItem."""
        items: List[InvoiceItem] = []
        line_counter = 1

        for raw_line in text_lines:
            row_text = re.sub(r"[|\[\]]+", " ", raw_line).strip()
            row_text = re.sub(r"\s+", " ", row_text)
            if not row_text:
                continue

            if row_text.lower() in {"lượng", "tiền", "số lượng", "thành tiền", "đơn giá"}:
                continue

            # Bỏ qua hàng đánh số thứ tự cột (ví dụ: "1 2 3 4 5 6 = 4 x 5")
            if re.search(r"\b\d+\s*[x*×]\s*\d+\b", row_text.lower()):
                continue

            number_matches = list(
                re.finditer(r"\b([0-9]{1,3}(?:[.,][0-9]{3})+(?:[.,]\d{1,3})?|[0-9]+(?:[.,]\d{1,3})?)\b", row_text)
            )

            if len(number_matches) >= 2:
                num_vals = [m.group(1) for m in number_matches]

                stt = line_counter
                text_start_pos = 0
                first_num = number_matches[0]
                if first_num.start() <= 3 and len(num_vals) >= 3:
                    try:
                        cand_stt = int(float(cls._clean_number(first_num.group(1))))
                        if 1 <= cand_stt <= 999:
                            stt = cand_stt
                            text_start_pos = first_num.end()
                            num_vals = num_vals[1:]
                            number_matches = number_matches[1:]
                    except Exception:
                        pass

                if len(num_vals) >= 3:
                    cut_pos = number_matches[-3].start()
                    qty = cls._clean_number(num_vals[-3])
                    price = cls._clean_number(num_vals[-2])
                    total = cls._clean_number(num_vals[-1])
                else:
                    cut_pos = number_matches[-2].start()
                    qty = Decimal("1.000")
                    price = cls._clean_number(num_vals[-2])
                    total = cls._clean_number(num_vals[-1])

                raw_desc = row_text[text_start_pos:cut_pos].strip()
                desc_tokens = raw_desc.split()
                unit, name_tokens = cls._extract_unit_from_tokens(desc_tokens)
                item_name = " ".join(name_tokens).strip()

                if item_name and (price > 0 or total > 0):
                    if price > 0 and total > 0 and abs(qty * price - total) > Decimal("1.00"):
                        inferred_qty = round(total / price, 3)
                        if abs(inferred_qty * price - total) <= Decimal("1.00"):
                            qty = inferred_qty

                    items.append(
                        InvoiceItem(
                            line_no=stt,
                            item_name=item_name,
                            unit=unit,
                            quantity=qty if qty > 0 else Decimal("1.000"),
                            unit_price=price,
                            line_total=total if total > 0 else round(qty * price, 2),
                        )
                    )
                    line_counter += 1

            elif len(number_matches) == 0 and items:
                extra_tokens = row_text.split()
                unit, name_tokens = cls._extract_unit_from_tokens(extra_tokens)
                extra_text = " ".join(name_tokens).strip()
                if extra_text:
                    items[-1].item_name = f"{items[-1].item_name} {extra_text}".strip()
                if unit and not items[-1].unit:
                    items[-1].unit = unit

        return items

    @classmethod
    def extract_line_items(
        cls,
        word_boxes: dict,
        raw_text: str = "",
        page_image: Optional[np.ndarray] = None
    ) -> List[InvoiceItem]:
        """
        Bóc tách danh sách hàng hóa/dịch vụ bằng thuật toán Neo Tọa Độ Hình Học (Spatial Anchor):
        1. Bỏ qua toàn bộ phần thông tin Bên bán & Bên mua phía trên hóa đơn.
        2. Khóa chính xác dòng tiêu đề bảng và dòng đánh số cột phụ (nếu có), phân tách ranh giới hoành độ X cho từng cột:
           STT | Tên hàng hóa | ĐVT | Số lượng | Đơn giá | Thành tiền.
        3. Dùng các cụm số tiền bên phải làm tâm neo Y, gom chữ từng cột theo tọa độ X và chuẩn hóa qua Từ điển hành vi.
        """
        if not word_boxes or "text" not in word_boxes:
            return []

        words = []
        n_boxes = len(word_boxes["text"])
        for i in range(n_boxes):
            txt = str(word_boxes["text"][i]).strip()
            try:
                conf = int(float(word_boxes["conf"][i]))
            except Exception:
                conf = -1
            if txt and txt not in {"|", "_", "-", "=", "[", "]"} and conf >= -1:
                x = int(word_boxes["left"][i])
                y = int(word_boxes["top"][i])
                w = int(word_boxes["width"][i])
                h = int(word_boxes["height"][i])
                if w < 1500 and h < 200:
                    words.append({
                        "text": txt, "x": x, "y": y, "w": w, "h": h,
                        "xc": x + w // 2, "yc": y + h // 2,
                        "conf": conf
                    })

        if not words:
            return []

        # 1. Gom toàn bộ từ trên trang thành các dòng ngang theo tọa độ Y
        all_rows = cls._cluster_words_into_rows(words)

        # Tìm mốc dòng cuối cùng của thông tin Bên mua để không bao giờ quét nhầm phần Header hóa đơn
        buyer_anchor_idx = 0
        for idx, row in enumerate(all_rows):
            row_text_low = " ".join(w["text"] for w in row).lower()
            if any(anchor in row_text_low for anchor in ExtractionRuleSet.BUYER_SECTION_ANCHORS):
                buyer_anchor_idx = idx
                break

        # 2. Tìm dòng tiêu đề bảng thực sự (phải nằm từ buyer_anchor_idx trở xuống và khớp >= 3 từ khóa cột)
        col_tokens = {"stt", "hàng", "dịch", "đvt", "dvt", "lượng", "đơn", "giá", "thành", "tiền"}
        header_row_idx = -1
        for idx in range(buyer_anchor_idx + 1, len(all_rows)):
            row_tokens = {re.sub(r"[^\wÀ-ỹ]", "", w["text"]).lower() for w in all_rows[idx]}
            if len(row_tokens & col_tokens) >= 3:
                header_row_idx = idx
                break

        if header_row_idx == -1:
            return []

        # Gộp thêm dòng tiêu đề phụ (chữ ngắt dòng HOẶC dòng đánh số cột: 1 | 2 | 3 | 4 | 5 | 6 = 4 x 5)
        header_words = list(all_rows[header_row_idx])
        for offset in (1, 2):
            if header_row_idx + offset < len(all_rows):
                cand_row = all_rows[header_row_idx + offset]
                next_tokens = {re.sub(r"[^\wÀ-ỹ]", "", w["text"]).lower() for w in cand_row}
                row_str = " ".join(w["text"].lower() for w in cand_row)
                is_text_subhdr = bool(next_tokens & {"lượng", "tiền", "tính", "vụ"})
                is_col_num_row = (
                    {"1", "2", "3", "4", "5"}.issubset(next_tokens)
                    or bool(re.search(r"\b\d+\s*[x*×]\s*\d+\b", row_str))
                )
                if is_text_subhdr or is_col_num_row:
                    header_words.extend(cand_row)

        table_top_y = max(w["y"] + w["h"] for w in header_words)

        # Xác định ranh giới hoành độ X cho từng cột từ dòng tiêu đề bảng
        stt_right_x = 0
        dvt_col_x: Optional[int] = None
        dvt_col_right: Optional[int] = None
        numeric_header_xs: List[int] = []

        for w in header_words:
            t_clean = re.sub(r"[^\wÀ-ỹ]", "", w["text"]).lower()
            if t_clean == "stt":
                stt_right_x = w["x"] + w["w"] + 12
            elif t_clean in {"đvt", "dvt", "đv"}:
                dvt_col_x = w["x"]
                dvt_col_right = w["x"] + w["w"]
            elif any(k in t_clean for k in ["số", "lượng", "đơn", "giá", "thành", "tiền"]):
                numeric_header_xs.append(w["x"])

        desc_min_x = stt_right_x if stt_right_x > 0 else 100
        first_num_col_x = min(numeric_header_xs) if numeric_header_xs else 1100

        # Phân tách rõ ranh giới X của cột Tên hàng hóa, cột ĐVT và cột Số liệu
        if dvt_col_x is not None and dvt_col_x < first_num_col_x:
            # Bố cục chuẩn: STT | Tên hàng hóa | ĐVT | Số lượng | Đơn giá | Thành tiền
            desc_max_x = dvt_col_x - 15
            unit_min_x = dvt_col_x - 15
            unit_max_x = first_num_col_x - 12
            num_min_x = first_num_col_x - 12
        elif dvt_col_x is not None and dvt_col_x >= first_num_col_x:
            # Bố cục ĐVT nằm bên phải Số lượng: STT | Tên hàng hóa | Số lượng | ĐVT | Đơn giá | Thành tiền
            desc_max_x = first_num_col_x - 15
            unit_min_x = dvt_col_x - 15
            unit_max_x = (dvt_col_right or dvt_col_x + 80) + 15
            num_min_x = first_num_col_x - 15
        else:
            # Trường hợp tiêu đề ĐVT bị mất chữ: cột số bắt đầu từ first_num_col_x
            desc_max_x = first_num_col_x - 15
            unit_min_x = None
            unit_max_x = None
            num_min_x = first_num_col_x - 15

        # 3. Tìm giới hạn dưới của bảng (Footer: Cộng tiền hàng, Thuế suất, Tổng cộng...)
        table_bottom_y = max(w["y"] + w["h"] for w in words)
        for idx in range(header_row_idx + 1, len(all_rows)):
            row_text_low = " ".join(w["text"] for w in all_rows[idx]).lower()
            if any(fk in row_text_low for fk in ExtractionRuleSet.TABLE_FOOTER_KEYWORDS):
                table_bottom_y = min(w["y"] for w in all_rows[idx])
                break

        # 4. Lọc tất cả các từ nằm bên trong lòng bảng
        body_words = [
            w for w in words
            if (table_top_y - 5) <= w["yc"] <= (table_bottom_y - 5)
        ]
        if not body_words:
            return []

        # 5. Tìm các hàng neo số liệu ở khu vực các cột số (x >= num_min_x)
        right_side_words = [w for w in body_words if w["xc"] >= num_min_x]
        numeric_rows = cls._cluster_words_into_rows(right_side_words)

        anchors = []
        for r in numeric_rows:
            r_str = " ".join(w["text"] for w in r)
            nums = re.findall(r"\b([0-9]{1,3}(?:[.,][0-9]{3})+(?:[.,]\d{1,3})?|[0-9]+(?:[.,]\d{1,3})?)\b", r_str)
            if len(nums) >= 2:
                yc = sum(w["yc"] for w in r) // len(r)
                anchors.append({"yc": yc, "right_words": r, "nums": nums})

        if not anchors:
            return []

        ocr_dict = AdaptiveOCRDictionary.get_instance()

        # 6. Chia vùng Y cho từng mặt hàng dựa vào trung điểm giữa 2 hàng neo liên tiếp
        items: List[InvoiceItem] = []
        for idx, anc in enumerate(anchors):
            y_start = table_top_y if idx == 0 else (anchors[idx - 1]["yc"] + anc["yc"]) // 2
            y_end = table_bottom_y if idx == len(anchors) - 1 else (anc["yc"] + anchors[idx + 1]["yc"]) // 2

            row_words = [w for w in body_words if y_start <= w["yc"] <= y_end]

            # A. Gom chữ cột Tên hàng hóa (khóa chặt trong [desc_min_x, desc_max_x))
            desc_words = [w for w in row_words if desc_min_x <= w["xc"] < desc_max_x]
            desc_rows = cls._cluster_words_into_rows(desc_words)
            item_name = " ".join(
                w["text"] for d_row in desc_rows for w in sorted(d_row, key=lambda item: item["x"])
            ).strip()

            valid_confs = [w["conf"] for w in desc_words if w.get("conf", -1) > 0]
            orig_desc_conf = (sum(valid_confs) / len(valid_confs)) if valid_confs else 0.0

            # Chỉ tái nhận diện vùng ROI cột Tên hàng hóa khi độ tin cậy gốc thấp (< 75) hoặc rỗng
            if page_image is not None and desc_words and (not item_name or orig_desc_conf < 75):
                try:
                    x1 = max(0, min(w["x"] for w in desc_words) - 10)
                    y1 = max(0, min(w["y"] for w in desc_words) - 8)
                    x2 = min(page_image.shape[1], max(w["x"] + w["w"] for w in desc_words) + 10)
                    y2 = min(page_image.shape[0], max(w["y"] + w["h"] for w in desc_words) + 8)
                    if x2 > x1 and y2 > y1:
                        roi_crop = page_image[y1:y2, x1:x2]
                        roi_processed = ImagePreprocessor.preprocess_roi(roi_crop)
                        roi_text, roi_conf = TesseractOCRWrapper.extract_roi_text_with_conf(roi_processed, psm=6)
                        if roi_text and roi_conf > orig_desc_conf and any(c.isalpha() for c in roi_text):
                            item_name = roi_text
                except Exception:
                    pass

            # B. Trích xuất Đơn vị tính (ĐVT)
            unit: Optional[str] = None
            if unit_min_x is not None and unit_max_x is not None:
                unit_words = [w for w in row_words if unit_min_x <= w["xc"] < unit_max_x]
                if unit_words:
                    unit_words_sorted = sorted(unit_words, key=lambda item: item["x"])
                    raw_u_str = " ".join(w["text"] for w in unit_words_sorted).strip()
                    extracted_u, _ = cls._extract_unit_from_tokens([w["text"] for w in unit_words_sorted])
                    unit = extracted_u or raw_u_str

                # Nếu ô ĐVT trống trên toàn trang, thử cắt đúng vùng ô ĐVT và đọc lại bằng --psm 7
                if not unit and page_image is not None:
                    try:
                        ux1 = max(0, int(unit_min_x))
                        uy1 = max(0, int(y_start))
                        ux2 = min(page_image.shape[1], int(unit_max_x))
                        uy2 = min(page_image.shape[0], int(y_end))
                        if ux2 > ux1 and uy2 > uy1:
                            u_crop = page_image[uy1:uy2, ux1:ux2]
                            u_proc = ImagePreprocessor.preprocess_roi(u_crop)
                            u_text, u_conf = TesseractOCRWrapper.extract_roi_text_with_conf(u_proc, psm=7)
                            if u_text and u_conf >= 60:
                                unit = u_text.strip()
                    except Exception:
                        pass
            else:
                sorted_right = sorted(anc["right_words"], key=lambda item: item["x"])
                unit, _ = cls._extract_unit_from_tokens([w["text"] for w in sorted_right])
                if not unit and item_name:
                    tokens = item_name.split()
                    if len(tokens) >= 2:
                        cand_unit, rem_tokens = cls._extract_unit_from_tokens([tokens[-1]])
                        if cand_unit:
                            unit = cand_unit
                            item_name = " ".join(rem_tokens).strip()

            # C. Lưu vết chuỗi OCR thô ban đầu và chuẩn hóa qua Từ điển hành vi tự mở rộng
            raw_ocr_name = item_name
            raw_ocr_unit = unit or ""

            item_name = ocr_dict.normalize_and_match(item_name, category="ten_hang_hoa", score_cutoff=82)
            if unit:
                unit = ocr_dict.normalize_and_match(unit, category="dvt", score_cutoff=75)

            # D. Tách STT ở cột ngoài cùng bên trái
            stt_words = [w for w in row_words if w["xc"] < desc_min_x and w["text"].isdigit()]
            stt = int(stt_words[0]["text"]) if stt_words else (idx + 1)

            # E. Trích xuất Số lượng, Đơn giá, Thành tiền
            num_vals = anc["nums"]
            if len(num_vals) >= 3:
                qty = cls._clean_number(num_vals[-3])
                price = cls._clean_number(num_vals[-2])
                total = cls._clean_number(num_vals[-1])
            else:
                qty = Decimal("1.000")
                price = cls._clean_number(num_vals[-2])
                total = cls._clean_number(num_vals[-1])

            if price > 0 and total > 0 and abs(qty * price - total) > Decimal("1.00"):
                inferred_qty = round(total / price, 3)
                if abs(inferred_qty * price - total) <= Decimal("1.00"):
                    qty = inferred_qty

            # F. Chặn dự phòng nếu vẫn lọt hàng đánh số thứ tự cột (tên chỉ là "2" hoặc có công thức "4 x 5")
            clean_name_check = re.sub(r"[()\[\]\s]", "", item_name)
            full_row_str = " ".join(w["text"].lower() for w in row_words)
            if clean_name_check.isdigit() or re.search(r"\b\d+\s*[x*×]\s*\d+\b", full_row_str):
                continue

            if item_name and (price > 0 or total > 0):
                item_obj = InvoiceItem(
                    line_no=stt,
                    item_name=item_name,
                    unit=unit,
                    quantity=qty if qty > 0 else Decimal("1.000"),
                    unit_price=price,
                    line_total=total if total > 0 else round(qty * price, 2),
                )
                # Gắn thuộc tính tạm lưu chuỗi OCR gốc để UI ghi nhận hành vi sửa của người dùng
                item_obj._raw_ocr_name = raw_ocr_name
                item_obj._raw_ocr_unit = raw_ocr_unit
                items.append(item_obj)

        return items