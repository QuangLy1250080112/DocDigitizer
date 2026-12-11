"""
main.py - Điểm Khởi Chạy Ứng Dụng DocDigitizer
Quản lý chu trình sống (Lifecycle) ứng dụng Desktop PyQt6, nạp stylesheet toàn cục và điều phối đăng nhập.
"""
import os
import sys

from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtGui import QIcon, QFont
from PyQt6.QtCore import Qt

import config
from database.db_manager import db_manager
from models.entities import UserSession
from ui.frm_dang_nhap import FrmDangNhap
from ui.frm_main import FrmMain


def load_stylesheet(app: QApplication):
    """Nạp stylesheet toàn cục assets/style.qss vào ứng dụng."""
    if os.path.exists(config.STYLE_QSS_PATH):
        try:
            with open(config.STYLE_QSS_PATH, "r", encoding="utf-8") as f:
                qss = f.read()
                app.setStyleSheet(qss)
        except Exception as ex:
            print(f"Cảnh báo: Không thể nạp stylesheet ({ex})")


def main():
    """Hàm khởi chạy chính của ứng dụng."""
    # Khởi tạo đối tượng ứng dụng Qt
    app = QApplication(sys.argv)
    app.setApplicationName("DocDigitizer")
    app.setOrganizationName("EnterpriseSolutions")

    # Thiết lập phông chữ chuẩn Segoe UI 10pt
    default_font = QFont("Segoe UI", 10)
    app.setFont(default_font)

    # Nạp stylesheet doanh nghiệp
    load_stylesheet(app)

    # Nạp biểu tượng ứng dụng toàn cục
    app_logo_path = os.path.join(config.ICONS_DIR, "app-logo.svg")
    if os.path.exists(app_logo_path):
        app.setWindowIcon(QIcon(app_logo_path))

    # Kiểm tra kết nối CSDL trước khi mở form đăng nhập
    db_ok, db_msg = db_manager.test_connection()
    if not db_ok:
        QMessageBox.critical(
            None,
            "Lỗi kết nối Cơ sở dữ liệu",
            f"Không thể kết nối đến Microsoft SQL Server ({config.DB_SERVER}).\n"
            f"Chi tiết: {db_msg}\n\n"
            "Vui lòng kiểm tra dịch vụ SQL Server và thông tin đăng nhập trong config.py."
        )
        sys.exit(1)

    # Vòng lặp phiên làm việc: Hỗ trợ Đăng xuất và Đăng nhập lại
    while True:
        # 1. Mở màn hình Đăng nhập (FrmDangNhap)
        login_dialog = FrmDangNhap()
        result = login_dialog.exec()

        # Nếu người dùng nhấn Thoát hoặc đóng cửa sổ đăng nhập
        if result != FrmDangNhap.DialogCode.Accepted or not login_dialog.login_success:
            break

        # 2. Mở cửa sổ chính FrmMain
        main_window = FrmMain()
        main_window.show()

        # Chạy vòng lặp sự kiện cho đến khi FrmMain đóng lại
        app.exec()

        # Nếu sau khi FrmMain đóng mà UserSession đã bị xóa (do người dùng nhấn Đăng xuất),
        # vòng lặp while True sẽ tự động mở lại FrmDangNhap.
        if UserSession.is_authenticated():
            # Người dùng đóng hẳn cửa sổ FrmMain bằng nút X đỏ
            break

    sys.exit(0)


if __name__ == "__main__":
    main()
