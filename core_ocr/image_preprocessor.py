"""
core_ocr/image_preprocessor.py - Tầng xử lý ảnh số (Computer Vision)
Thực hiện chuyển ảnh xám, khử nhiễu bảo toàn nét chữ số, nhị phân hóa Otsu,
tự động đảo màu dải tiêu đề nền tối chữ trắng, căn chỉnh góc nghiêng (Deskew) và xóa khung bảng.
"""
import os
import time
import math
from typing import List, Tuple, Optional
import numpy as np
import cv2
import pymupdf
import config


class ImagePreprocessor:
    """Lớp thực thi đường ống tiền xử lý ảnh và trích xuất trang tài liệu."""

    @staticmethod
    def load_document(file_path: str) -> List[np.ndarray]:
        """
        Nạp tệp tài liệu từ ổ đĩa (hỗ trợ JPG, PNG và PDF).
        Đối với PDF, phân tách từng trang thành ảnh 300 DPI theo BR01.
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Không tìm thấy tệp tài liệu: {file_path}")

        ext = os.path.splitext(file_path)[1].lower()
        if ext not in config.ALLOWED_EXTENSIONS:
            raise ValueError(f"Định dạng tệp không được hỗ trợ ({ext}). Chỉ chấp nhận .jpg, .jpeg, .png, .pdf (BR01).")

        file_size_mb = os.path.getsize(file_path) / (1024 * 1024)
        if file_size_mb > config.MAX_FILE_SIZE_MB:
            raise ValueError(f"Dung lượng tệp ({file_size_mb:.2f} MB) vượt quá giới hạn 20 MB (BR01).")

        images = []
        if ext == ".pdf":
            doc = pymupdf.open(file_path)
            # Chuẩn 300 DPI: tỷ lệ scale = 300 / 72 = 4.166667
            zoom = 300 / 72
            mat = pymupdf.Matrix(zoom, zoom)
            for page_index in range(len(doc)):
                page = doc[page_index]
                pix = page.get_pixmap(matrix=mat, alpha=False)
                # Chuyển đổi pixmap sang OpenCV numpy array
                img_data = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)
                if pix.n == 3:
                    img_bgr = cv2.cvtColor(img_data, cv2.COLOR_RGB2BGR)
                else:
                    img_bgr = cv2.cvtColor(img_data, cv2.COLOR_GRAY2BGR)
                images.append(img_bgr)
            doc.close()
        else:
            # Đọc ảnh an toàn trên Windows với đường dẫn Unicode
            raw_bytes = np.fromfile(file_path, dtype=np.uint8)
            img = cv2.imdecode(raw_bytes, cv2.IMREAD_COLOR)
            if img is None:
                raise ValueError(f"Không thể đọc tệp hình ảnh: {file_path}")
            images.append(img)

        return images

    @staticmethod
    def to_grayscale(image: np.ndarray) -> np.ndarray:
        """Chuyển đổi ảnh 3 kênh BGR sang ảnh xám Grayscale 8-bit."""
        if len(image.shape) == 3:
            return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        return image

    @staticmethod
    def denoise(gray_image: np.ndarray) -> np.ndarray:
        """
        Khử nhiễu thông minh:
        - Nếu ảnh sạch (độ lệch chuẩn nhiễu thấp như PDF điện tử): dùng GaussianBlur nhẹ (3x3)
          để bảo toàn nét mảnh của chữ số (tránh làm dính số '1' thành '4').
        - Nếu ảnh scan/chụp có nhiễu hạt cao: áp dụng Median Filter (k=3) khử nhiễu muối tiêu.
        """
        laplacian_var = cv2.Laplacian(gray_image, cv2.CV_64F).var()
        if laplacian_var > 2500:
            return cv2.medianBlur(gray_image, 3)
        return cv2.GaussianBlur(gray_image, (3, 3), 0)

    @staticmethod
    def binarize_otsu(gray_image: np.ndarray) -> np.ndarray:
        """Nhị phân hóa tự động bằng thuật toán Otsu tách chữ đen trên nền trắng."""
        _, binary = cv2.threshold(gray_image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        return binary

    @staticmethod
    def invert_dark_banners(binary_image: np.ndarray) -> np.ndarray:
        """
        Mở rộng nhận diện các dải/ô tiêu đề nền màu sẫm chữ trắng (thường gặp trên hóa đơn điện tử hiện đại).
        Sau bước Otsu, vùng này bị biến thành dải đen đặc che mất chữ; hàm sẽ phát hiện và đảo màu cục bộ
        về nền trắng chữ đen để Tesseract đọc chính xác tiêu đề bảng.
        """
        result = binary_image.copy()
        inv = cv2.bitwise_not(binary_image)  # Vùng nền đen trở thành trắng (255)
        h_img, w_img = binary_image.shape[:2]

        # Đóng kín các nét chữ trắng nằm bên trong dải nền đen để khoanh vùng nguyên khối banner
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 5))
        closed = cv2.morphologyEx(inv, cv2.MORPH_CLOSE, kernel)
        contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        for cnt in contours:
            x, y, w, h = cv2.boundingRect(cnt)
            # Chỉ xử lý các dải ngang có bề rộng đáng kể (>= 25% chiều ngang trang) và chiều cao hợp lý
            if w > w_img * 0.25 and 25 <= h <= 160:
                roi_inv = inv[y:y + h, x:x + w]
                fill_ratio = cv2.countNonZero(roi_inv) / float(w * h)
                # Nếu mật độ điểm đen chiếm > 55% diện tích khối -> đích thị là dải nền tối chữ trắng
                if fill_ratio > 0.55:
                    result[y:y + h, x:x + w] = cv2.bitwise_not(result[y:y + h, x:x + w])

        return result

    @staticmethod
    def deskew(binary_image: np.ndarray, original_image: Optional[np.ndarray] = None) -> Tuple[np.ndarray, float]:
        """
        Tự động tính góc nghiêng và xoay thẳng ảnh.
        Theo luồng phụ 6a của UC05: Chỉ thực hiện xoay Affine khi |theta| >= 0.5 độ.
        """
        # Đảo màu để văn bản mang giá trị > 0 (trắng trên nền đen)
        inv = cv2.bitwise_not(binary_image)
        coords = np.column_stack(np.where(inv > 0))

        if len(coords) < 50:
            target = original_image if original_image is not None else binary_image
            return target, 0.0

        rect = cv2.minAreaRect(coords)
        angle = rect[-1]

        # Chuẩn hóa góc quay theo quy ước OpenCV
        if angle < -45:
            angle = -(90 + angle)
        elif angle > 45:
            angle = 90 - angle
        else:
            angle = -angle

        # Luồng phụ 6a của UC05: Chỉ xoay khi góc lệch >= 0.5 độ
        if abs(angle) < 0.5:
            target = original_image if original_image is not None else binary_image
            return target, 0.0

        target = original_image if original_image is not None else binary_image
        h, w = target.shape[:2]
        center = (w // 2, h // 2)

        rot_mat = cv2.getRotationMatrix2D(center, angle, 1.0)
        border_val = (255, 255, 255) if len(target.shape) == 3 else 255
        rotated = cv2.warpAffine(
            target, rot_mat, (w, h),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=border_val
        )
        return rotated, angle

    @classmethod
    def run_pipeline(cls, file_path: str, page_index: int = 0) -> Tuple[str, np.ndarray, float]:
        """
        Thực thi đường ống tiền xử lý ảnh hoàn chỉnh:
        Grayscale -> Denoise -> Otsu -> Invert Dark Banners -> Deskew -> Remove Table Lines.
        Lưu ảnh kết quả vào storage/processed/ và trả về (processed_path, clean_binary, angle).
        """
        images = cls.load_document(file_path)
        if page_index < 0 or page_index >= len(images):
            raise IndexError(f"Trang yêu cầu ({page_index}) vượt quá số trang của tài liệu ({len(images)}).")

        img = images[page_index]
        gray = cls.to_grayscale(img)
        denoised = cls.denoise(gray)
        binary = cls.binarize_otsu(denoised)
        fixed_banner = cls.invert_dark_banners(binary)
        deskewed_binary, angle = cls.deskew(fixed_banner)
        clean_binary = cls.remove_table_lines(deskewed_binary)

        # Lưu ảnh đã tiền xử lý vào storage/processed/
        base_name = os.path.splitext(os.path.basename(file_path))[0]
        timestamp = int(time.time() * 1000)
        out_filename = f"proc_{base_name}_p{page_index}_{timestamp}.png"
        out_path = os.path.join(config.STORAGE_PROCESSED_DIR, out_filename)

        # Ghi ảnh hỗ trợ Unicode
        is_success, encoded_img = cv2.imencode(".png", clean_binary)
        if is_success:
            encoded_img.tofile(out_path)

        return out_path, clean_binary, angle

    @staticmethod
    def rotate_manual(image: np.ndarray, degrees: int) -> np.ndarray:
        """Xoay ảnh thủ công 90, 180 hoặc 270 độ theo chiều kim đồng hồ."""
        degrees = degrees % 360
        if degrees == 90:
            return cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE)
        elif degrees == 180:
            return cv2.rotate(image, cv2.ROTATE_180)
        elif degrees == 270:
            return cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
        return image

    @staticmethod
    def remove_table_lines(binary_image: np.ndarray) -> np.ndarray:
        """
        Xóa các đường kẻ khung bảng ngang/dọc bằng phép toán hình thái học (Morphology)
        để Tesseract không nhận nhầm ô kẻ bảng thành khối đồ họa.
        """
        inv = cv2.bitwise_not(binary_image)
        h, w = inv.shape[:2]

        # 1. Phát hiện đường kẻ ngang (chiều dài >= w // 15)
        hor_kernel_len = max(40, w // 15)
        hor_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (hor_kernel_len, 1))
        hor_lines = cv2.morphologyEx(inv, cv2.MORPH_OPEN, hor_kernel, iterations=2)

        # 2. Phát hiện đường kẻ dọc (chiều cao >= h // 20)
        ver_kernel_len = max(40, h // 20)
        ver_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, ver_kernel_len))
        ver_lines = cv2.morphologyEx(inv, cv2.MORPH_OPEN, ver_kernel, iterations=2)

        # 3. Gộp mặt nạ đường kẻ và làm dày nhẹ 2px để xóa sạch viền
        table_mask = cv2.add(hor_lines, ver_lines)
        table_mask = cv2.dilate(table_mask, np.ones((3, 3), np.uint8), iterations=1)

        # 4. Xóa đường kẻ khỏi ảnh đảo màu rồi đảo ngược lại nền trắng chữ đen
        clean_inv = cv2.subtract(inv, table_mask)
        return cv2.bitwise_not(clean_inv)

    @staticmethod
    def preprocess_roi(image_crop: np.ndarray) -> np.ndarray:
        """
        Tiền xử lý chuyên biệt cho vùng cắt nhỏ (ROI) của cột Tên hàng hóa và ĐVT:
        - Giữ nguyên độ sắc nét dấu tiếng Việt.
        - Phóng to 2.0x bằng nội suy Lanczos4 và bọc viền trắng 20px để Tesseract LSTM đọc chuẩn xác.
        """
        if image_crop is None or image_crop.size == 0:
            return image_crop

        gray = cv2.cvtColor(image_crop, cv2.COLOR_BGR2GRAY) if len(image_crop.shape) == 3 else image_crop
        is_already_binary = len(np.unique(gray)) <= 2

        if is_already_binary:
            enlarged = cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_LANCZOS4)
            _, binary = cv2.threshold(enlarged, 127, 255, cv2.THRESH_BINARY)
        else:
            enlarged = cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_LANCZOS4)
            _, binary = cv2.threshold(enlarged, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

        # Bọc viền trắng 20px xung quanh giúp --psm 6 / --psm 7 không bị dính sát mép ảnh
        padded = cv2.copyMakeBorder(binary, 20, 20, 20, 20, cv2.BORDER_CONSTANT, value=255)
        return padded