"""
core_ocr/adaptive_dictionary.py - Kho từ điển hành vi tự mở rộng (Self-Expanding OCR Dictionary)
Lưu trữ từ chuẩn, tần suất xuất hiện, lịch sử lỗi nhận diện (aliases), hồ sơ doanh nghiệp theo MST
và xuất user-words cho Tesseract.
"""
import json
import os
import re
from typing import Any, Dict, List, Optional
from rapidfuzz import process, fuzz
import config


class AdaptiveOCRDictionary:
    """Bộ từ điển tự học đa cột giúp sửa lỗi nhận diện thông tin hóa đơn."""

    _instance = None

    ALL_TEXT_CATEGORIES: List[str] = [
        "dvt",
        "ten_hang_hoa",
        "seller_name",
        "seller_address",
        "buyer_name",
        "invoice_symbol",
    ]

    def __init__(self):
        # Lưu file JSON gốc trong thư mục storage của dự án
        base_storage = getattr(config, "STORAGE_DIR", os.path.join(os.path.dirname(os.path.dirname(__file__)), "storage"))
        os.makedirs(base_storage, exist_ok=True)
        self.db_path = os.path.join(base_storage, "ocr_knowledge_base.json")

        # Xuất file user-words ra thư mục tạm thuần ASCII (tránh lỗi đường dẫn Unicode tiếng Việt của Tesseract)
        self.safe_temp_dir = r"C:\Temp\docdigitizer"
        os.makedirs(self.safe_temp_dir, exist_ok=True)
        self.user_words_path = os.path.join(self.safe_temp_dir, "custom_user_words.txt")

        self.data: Dict[str, Any] = self._load_db()
        self.export_tesseract_user_words()

    @classmethod
    def get_instance(cls) -> "AdaptiveOCRDictionary":
        """Singleton pattern giúp dùng chung bộ từ điển trên toàn ứng dụng."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _load_db(self) -> Dict[str, Any]:
        if os.path.exists(self.db_path):
            try:
                with open(self.db_path, "r", encoding="utf-8") as f:
                    db = json.load(f)
                    for cat in self.ALL_TEXT_CATEGORIES:
                        db.setdefault(cat, {})
                    db.setdefault("tax_profiles", {})
                    return db
            except Exception:
                pass

        # Dữ liệu khởi tạo ban đầu (Seed data) đồng bộ với ExtractionRuleSet.COMMON_UNITS
        return {
            "dvt": {
                "Bộ": {"freq": 10, "aliases": ["Bo", "Bô", "Bọ"]},
                "Chiếc": {"freq": 10, "aliases": ["Chiec", "Chiêc", "Chiếc."]},
                "Cái": {"freq": 10, "aliases": ["Cai", "Cài", "Cải", "Cái."]},
                "Gói": {"freq": 8, "aliases": ["Goi", "Gỏi"]},
                "Hộp": {"freq": 10, "aliases": ["Hop", "Hôp", "Hộp."]},
                "Thùng": {"freq": 10, "aliases": ["Thung", "Thùnq", "Thùng."]},
                "Kg": {"freq": 10, "aliases": ["kg", "KG", "Kq"]},
                "Gram": {"freq": 5, "aliases": ["gram", "Gr", "gr"]},
                "Lít": {"freq": 8, "aliases": ["Lit", "Lìt"]},
                "Mét": {"freq": 6, "aliases": ["Met", "Mết"]},
                "Cuộn": {"freq": 8, "aliases": ["Cuon", "Cuôn"]},
                "Ram": {"freq": 6, "aliases": ["ram", "RAM"]},
                "Tập": {"freq": 6, "aliases": ["Tap", "Tâp"]},
                "Quyển": {"freq": 6, "aliases": ["Quyen", "Quyên"]},
                "Chai": {"freq": 8, "aliases": ["chai", "Chải"]},
                "Lọ": {"freq": 5, "aliases": ["Lo", "Lọ."]},
                "Bình": {"freq": 6, "aliases": ["Binh", "Bình."]},
                "Túi": {"freq": 6, "aliases": ["Tui", "Tủi"]},
                "Lon": {"freq": 6, "aliases": ["lon", "Lơn"]},
                "Vỉ": {"freq": 5, "aliases": ["Vi", "Vì"]},
                "Tấm": {"freq": 5, "aliases": ["Tam", "Tâm"]},
                "Thanh": {"freq": 5, "aliases": ["thanh"]},
                "Cây": {"freq": 6, "aliases": ["Cay", "Cây."]},
                "Sợi": {"freq": 5, "aliases": ["Soi", "Sơi"]},
                "Đôi": {"freq": 5, "aliases": ["Doi", "Đoi"]},
                "Cặp": {"freq": 5, "aliases": ["Cap", "Căp"]},
                "Suất": {"freq": 5, "aliases": ["Suat", "Suât"]},
                "Lần": {"freq": 5, "aliases": ["Lan", "Lân"]},
                "Tháng": {"freq": 8, "aliases": ["Thang", "Tháng."]},
                "Năm": {"freq": 6, "aliases": ["Nam", "Năm."]},
                "Giờ": {"freq": 5, "aliases": ["Gio", "Giơ"]},
                "Ngày": {"freq": 5, "aliases": ["Ngay", "Ngảy"]},
                "Bản": {"freq": 5, "aliases": ["Ban", "Bản."]},
                "License": {"freq": 5, "aliases": ["license", "Licese"]},
                "User": {"freq": 5, "aliases": ["user", "Users"]},
            },
            "ten_hang_hoa": {},
            "seller_name": {},
            "seller_address": {},
            "buyer_name": {},
            "invoice_symbol": {},
            "tax_profiles": {},
        }

    def save_db(self):
        with open(self.db_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        self.export_tesseract_user_words()

    def export_tesseract_user_words(self):
        """Xuất toàn bộ từ vựng chuẩn của tất cả các cột văn bản ra tệp ASCII để Tesseract ưu tiên giải mã."""
        words = set()
        for category in self.ALL_TEXT_CATEGORIES:
            for canonical_text in self.data.get(category, {}):
                for token in canonical_text.split():
                    clean_token = re.sub(r"[^\wÀ-ỹ0-9-]", "", token)
                    if len(clean_token) >= 2:
                        words.add(clean_token)
        with open(self.user_words_path, "w", encoding="utf-8") as f:
            f.write("\n".join(sorted(words)))

    def normalize_and_match(self, raw_text: str, category: str, score_cutoff: int = 80) -> str:
        """Chuẩn hóa và đối sánh mờ chuỗi OCR thô với kho từ điển hành vi."""
        cleaned = re.sub(r"\s+", " ", raw_text).strip()
        if not cleaned:
            return ""

        records = self.data.get(category, {})
        if not records:
            return cleaned

        # 1. Khớp chính xác hoặc khớp trong danh sách biến thể lỗi (aliases)
        cleaned_low = cleaned.lower()
        for canonical, meta in records.items():
            if cleaned_low == canonical.lower():
                meta["freq"] = meta.get("freq", 0) + 1
                return canonical
            if cleaned_low in [a.lower() for a in meta.get("aliases", [])]:
                meta["freq"] = meta.get("freq", 0) + 1
                return canonical

        # 2. Khớp mờ bằng RapidFuzz
        candidates = list(records.keys())
        best_match = process.extractOne(
            cleaned,
            candidates,
            scorer=fuzz.WRatio,
            score_cutoff=score_cutoff
        )

        if best_match:
            matched_word, score, _ = best_match
            records[matched_word]["freq"] = records[matched_word].get("freq", 0) + 1
            # Tự động lưu thêm alias nếu độ tương đồng rất cao (86 - 99%)
            if 86 <= score < 100 and cleaned not in records[matched_word].setdefault("aliases", []):
                records[matched_word]["aliases"].append(cleaned)
                self.save_db()
            return matched_word

        return cleaned

    def learn_from_verification(self, raw_ocr_text: str, verified_text: str, category: str):
        """
        Tự mở rộng từ điển sau khi người dùng kiểm duyệt hoặc OCR đạt độ tin cậy cao:
        - Thêm từ chuẩn mới nếu chưa có.
        - Ghi nhận ánh xạ lỗi (raw_ocr_text -> verified_text) vào aliases.
        """
        raw_clean = re.sub(r"\s+", " ", raw_ocr_text or "").strip()
        ver_clean = re.sub(r"\s+", " ", verified_text or "").strip()
        if not ver_clean or len(ver_clean) < 2:
            return

        records = self.data.setdefault(category, {})
        if ver_clean not in records:
            records[ver_clean] = {"freq": 1, "aliases": []}
        else:
            records[ver_clean]["freq"] = records[ver_clean].get("freq", 0) + 1

        if raw_clean and raw_clean.lower() != ver_clean.lower():
            aliases = records[ver_clean].setdefault("aliases", [])
            if raw_clean not in aliases:
                aliases.append(raw_clean)

        self.save_db()

    def learn_tax_profile(
        self,
        tax_code: str,
        name: str,
        address: str = "",
        vat_rate: Optional[float] = None
    ):
        """Tự học hồ sơ doanh nghiệp gắn với Mã số thuế (bên bán hoặc bên mua)."""
        mst = (tax_code or "").strip()
        if not mst:
            return

        profiles = self.data.setdefault("tax_profiles", {})
        profile = profiles.get(mst, {})
        if name and name.strip():
            profile["name"] = name.strip()
        if address and address.strip():
            profile["address"] = address.strip()
        if vat_rate is not None and vat_rate > 0:
            profile["default_vat_rate"] = vat_rate

        profiles[mst] = profile
        self.save_db()

    def lookup_by_tax_code(self, tax_code: str) -> Optional[dict]:
        """Tra cứu nhanh Tên, Địa chỉ, Thuế suất chuẩn từ MST đã học."""
        mst = (tax_code or "").strip()
        if not mst:
            return None
        return self.data.get("tax_profiles", {}).get(mst)