"""
core_ocr/tesseract_wrapper.py - Giao tiếp với Tesseract OCR Engine nội bộ
Chạy mô hình Bi-LSTM với gói ngôn ngữ vie+eng, hỗ trợ từ điển hành vi user-words và đọc vùng ROI.
"""
import os
from typing import Tuple
import pytesseract
from PIL import Image
import numpy as np
import config
from core_ocr.adaptive_dictionary import AdaptiveOCRDictionary

# Cấu hình đường dẫn Tesseract Engine và tessdata nội bộ
pytesseract.pytesseract.tesseract_cmd = config.TESSERACT_EXE
os.environ["TESSDATA_PREFIX"] = config.TESSDATA_PREFIX


class TesseractOCRWrapper:
    """Lớp bao bọc (Wrapper) bộ máy nhận dạng ký tự quang học Tesseract OCR v5.x."""

    DEFAULT_LANG = "vie+eng"
    # --oem 3: LSTM Neural Net; --psm 4: Assume a single column of text of variable sizes
    DEFAULT_PSM = 4

    @classmethod
    def get_default_config(cls, psm: int = DEFAULT_PSM, use_user_words: bool = True) -> str:
        """Sinh tham số cấu hình Tesseract tối ưu kèm đường dẫn tessdata và từ điển động an toàn."""
        tessdata_dir = config.TESSDATA_PREFIX.replace("\\", "/")
        cfg = f"--tessdata-dir {tessdata_dir} --oem 3 --psm {psm}"

        if use_user_words:
            try:
                ocr_dict = AdaptiveOCRDictionary.get_instance()
                if os.path.exists(ocr_dict.user_words_path):
                    uw_path = ocr_dict.user_words_path.replace("\\", "/")
                    cfg += f" --user-words {uw_path}"
            except Exception:
                pass
        return cfg

    @classmethod
    def _prepare_image(cls, img_or_path) -> Image.Image:
        """Chuyển đổi đầu vào (đường dẫn, numpy array hoặc PIL Image) sang PIL Image."""
        if isinstance(img_or_path, str):
            if not os.path.exists(img_or_path):
                raise FileNotFoundError(f"Không tìm thấy tệp ảnh cho OCR: {img_or_path}")
            return Image.open(img_or_path)
        elif isinstance(img_or_path, np.ndarray):
            if len(img_or_path.shape) == 2:
                return Image.fromarray(img_or_path)
            rgb = img_or_path[:, :, ::-1]
            return Image.fromarray(rgb)
        elif isinstance(img_or_path, Image.Image):
            return img_or_path
        else:
            raise TypeError("Đối tượng ảnh không hợp lệ (hỗ trợ đường dẫn, numpy array hoặc PIL Image).")

    @classmethod
    def extract_raw_text(
        cls,
        img_or_path,
        lang: str = DEFAULT_LANG,
        custom_config: str = None
    ) -> str:
        """Nhận dạng toàn bộ văn bản thô trên trang tài liệu."""
        image = cls._prepare_image(img_or_path)
        cfg = custom_config or cls.get_default_config()
        raw_text = pytesseract.image_to_string(image, lang=lang, config=cfg)
        return raw_text.strip()

    @classmethod
    def extract_word_boxes(
        cls,
        img_or_path,
        lang: str = DEFAULT_LANG,
        custom_config: str = None
    ) -> dict:
        """
        Trích xuất thông tin Bounding Box và văn bản của từng từ qua image_to_data.
        Trả về dictionary chứa: 'left', 'top', 'width', 'height', 'text', 'conf', 'line_num'.
        """
        image = cls._prepare_image(img_or_path)
        cfg = custom_config or cls.get_default_config()
        data = pytesseract.image_to_data(
            image,
            lang=lang,
            config=cfg,
            output_type=pytesseract.Output.DICT
        )
        return data

    @classmethod
    def extract_roi_text_with_conf(
        cls,
        roi_image: np.ndarray,
        psm: int = 6,
        lang: str = DEFAULT_LANG
    ) -> Tuple[str, float]:
        """
        Đọc văn bản và tính điểm tin cậy trung bình (0-100) cho một vùng ảnh nhỏ (ROI)
        như ô Tên hàng hóa (psm=6) hoặc ô ĐVT (psm=7).
        """
        image = cls._prepare_image(roi_image)
        cfg = cls.get_default_config(psm=psm, use_user_words=True)
        data = pytesseract.image_to_data(
            image,
            lang=lang,
            config=cfg,
            output_type=pytesseract.Output.DICT
        )

        tokens = []
        confs = []
        for txt, conf in zip(data.get("text", []), data.get("conf", [])):
            t_clean = str(txt).strip()
            try:
                c_val = int(float(conf))
            except Exception:
                c_val = -1
            if t_clean and c_val > 0:
                tokens.append(t_clean)
                confs.append(c_val)

        raw_text = " ".join(tokens)
        avg_conf = (sum(confs) / len(confs)) if confs else 0.0
        return raw_text, avg_conf