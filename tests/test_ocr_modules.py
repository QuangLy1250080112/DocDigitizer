"""
tests/test_ocr_modules.py - Kiểm thử đơn vị cho ImagePreprocessor, TesseractOCRWrapper và DataExtractor
"""
import unittest
import numpy as np
import cv2
from decimal import Decimal
from core_ocr.image_preprocessor import ImagePreprocessor
from core_ocr.tesseract_wrapper import TesseractOCRWrapper
from core_ocr.data_extractor import DataExtractor


class TestOCRModules(unittest.TestCase):
    def setUp(self):
        # Tạo ảnh trắng 200x400 có vẽ chữ mẫu để kiểm thử
        self.test_img = np.full((200, 500, 3), 255, dtype=np.uint8)
        cv2.putText(
            self.test_img,
            "HOA DON GTGT MST: 0101234567",
            (20, 100),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (0, 0, 0),
            2
        )

    def test_image_preprocessor_pipeline(self):
        """Kiểm thử từng bước trong ImagePreprocessor."""
        gray = ImagePreprocessor.to_grayscale(self.test_img)
        self.assertEqual(len(gray.shape), 2)

        denoised = ImagePreprocessor.denoise(gray)
        self.assertEqual(denoised.shape, gray.shape)

        binary = ImagePreprocessor.binarize_otsu(denoised)
        self.assertEqual(binary.shape, gray.shape)
        # Các giá trị nhị phân chỉ là 0 hoặc 255
        unique_vals = set(np.unique(binary))
        self.assertTrue(unique_vals.issubset({0, 255}))

        deskewed, angle = ImagePreprocessor.deskew(binary)
        self.assertIsInstance(angle, float)
        self.assertEqual(deskewed.shape, binary.shape)

    def test_tesseract_wrapper_on_synthetic_image(self):
        """Kiểm thử TesseractOCRWrapper trên ảnh mẫu nội bộ."""
        text = TesseractOCRWrapper.extract_raw_text(self.test_img)
        self.assertTrue(bool(text))
        self.assertIn("0101234567", text.replace(" ", ""))

        boxes = TesseractOCRWrapper.extract_word_boxes(self.test_img)
        self.assertIn("text", boxes)
        self.assertIn("left", boxes)

    def test_data_extractor_headers(self):
        """Kiểm thử trích xuất thông tin header hóa đơn tiếng Việt theo Bảng 1.3."""
        sample_invoice_text = """
        HÓA ĐƠN GIÁ TRỊ GIA TĂNG
        Ký hiệu: 1C23TAA
        Số: 0004589
        Ngày 15 tháng 10 năm 2023
        Đơn vị bán hàng: CÔNG TY TNHH PHẦN MỀM THIÊN HÀ
        Mã số thuế: 0107894561
        Địa chỉ: 123 Đường Cầu Giấy, Quận Cầu Giấy, Hà Nội
        Người mua hàng: Nguyễn Văn An
        Tên đơn vị mua: CÔNG TY CỔ PHẦN CÔNG NGHỆ Á CHÂU
        Mã số thuế: 0312345678-001
        Cộng tiền hàng: 10.000.000
        Thuế suất GTGT: 10%
        Tiền thuế GTGT: 1.000.000
        Tổng cộng tiền thanh toán: 11.000.000
        """
        extracted = DataExtractor.extract_header_fields(sample_invoice_text)
        self.assertEqual(extracted["seller_tax_code"], "0107894561")
        self.assertEqual(extracted["invoice_number"], "0004589")
        self.assertEqual(extracted["invoice_symbol"], "1C23TAA")
        self.assertEqual(extracted["invoice_date"], "2023-10-15")
        self.assertEqual(extracted["sub_total"], Decimal("10000000.00"))
        self.assertEqual(extracted["vat_rate"], Decimal("10.00"))
        self.assertEqual(extracted["vat_amount"], Decimal("1000000.00"))
        self.assertEqual(extracted["total_amount"], Decimal("11000000.00"))
        self.assertIn("THIÊN HÀ", extracted["seller_name"].upper())
        self.assertIn("Á CHÂU", extracted["buyer_name"].upper())


if __name__ == "__main__":
    unittest.main()
