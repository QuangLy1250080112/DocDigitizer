"""
ui/frm_dang_nhap.py - Biểu mẫu Đăng Nhập Hệ Thống (FrmDangNhap)
Khởi tạo phiên làm việc, xác thực tài khoản và phân quyền người dùng (UC01, UC02).
"""
import os
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QCheckBox, QFrame, QApplication
)
from PyQt6.QtGui import QIcon, QFont
from PyQt6.QtCore import Qt

import config
from services.auth_service import AuthService


class FrmDangNhap(QDialog):
    """Màn hình Đăng nhập và Xác thực người dùng (Bảng 2.28)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Đăng Nhập - DocDigitizer Enterprise")
        self.setFixedSize(420, 400)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint)

        # Thiết lập Icon ứng dụng
        logo_icon = os.path.join(config.ICONS_DIR, "app-logo.svg")
        if os.path.exists(logo_icon):
            self.setWindowIcon(QIcon(logo_icon))

        self.login_success = False
        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 24, 28, 24)
        main_layout.setSpacing(14)

        # Tiêu đề biểu mẫu (lblTitle)
        self.lblTitle = QLabel("ĐĂNG NHẬP HỆ THỐNG SỐ HÓA TÀI LIỆU")
        self.lblTitle.setObjectName("lblTitle")
        self.lblTitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lblTitle.setStyleSheet(
            "font-size: 12pt; font-weight: bold; color: #1E293B; margin-bottom: 4px;"
        )
        main_layout.addWidget(self.lblTitle)

        lbl_sub = QLabel("Hệ thống Quản lý và Số hóa Hóa đơn Doanh nghiệp")
        lbl_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_sub.setStyleSheet("font-size: 9pt; color: #64748B; margin-bottom: 8px;")
        main_layout.addWidget(lbl_sub)

        # Khung chứa ô nhập liệu (card-panel)
        card_frame = QFrame()
        card_frame.setProperty("class", "card-panel")
        card_layout = QVBoxLayout(card_frame)
        card_layout.setSpacing(10)

        # Tên đăng nhập (txtUsername)
        lbl_user = QLabel("Tên đăng nhập:")
        lbl_user.setStyleSheet("font-weight: 500; color: #334155;")
        card_layout.addWidget(lbl_user)

        self.txtUsername = QLineEdit()
        self.txtUsername.setObjectName("txtUsername")
        self.txtUsername.setPlaceholderText("Nhập tên tài khoản")
        card_layout.addWidget(self.txtUsername)

        # Mật khẩu (txtPassword)
        lbl_pwd = QLabel("Mật khẩu:")
        lbl_pwd.setStyleSheet("font-weight: 500; color: #334155;")
        card_layout.addWidget(lbl_pwd)

        self.txtPassword = QLineEdit()
        self.txtPassword.setObjectName("txtPassword")
        self.txtPassword.setEchoMode(QLineEdit.EchoMode.Password)
        self.txtPassword.setPlaceholderText("Nhập mật khẩu")
        card_layout.addWidget(self.txtPassword)

        # Hộp kiểm hiện mật khẩu (chkShowPassword)
        self.chkShowPassword = QCheckBox("Hiển thị mật khẩu")
        self.chkShowPassword.setObjectName("chkShowPassword")
        self.chkShowPassword.stateChanged.connect(self.on_toggle_password_visibility)
        card_layout.addWidget(self.chkShowPassword)

        # Nhãn thông báo lỗi (lblErrorMessage)
        self.lblErrorMessage = QLabel("")
        self.lblErrorMessage.setObjectName("lblErrorMessage")
        self.lblErrorMessage.setStyleSheet("color: #DC2626; font-size: 9pt; min-height: 18px;")
        self.lblErrorMessage.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card_layout.addWidget(self.lblErrorMessage)

        main_layout.addWidget(card_frame)

        # Các nút bấm hành động (btnLogin, btnExit)
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        self.btnLogin = QPushButton("Đăng nhập")
        self.btnLogin.setObjectName("btnLogin")
        self.btnLogin.setProperty("class", "btn-primary")
        self.btnLogin.setMinimumHeight(34)
        self.btnLogin.clicked.connect(self.on_login_clicked)
        btn_layout.addWidget(self.btnLogin)

        self.btnExit = QPushButton("Thoát")
        self.btnExit.setObjectName("btnExit")
        self.btnExit.setMinimumHeight(34)
        self.btnExit.clicked.connect(self.reject)
        btn_layout.addWidget(self.btnExit)

        main_layout.addLayout(btn_layout)

        # Bắt sự kiện phím Enter trên ô mật khẩu và tên đăng nhập
        self.txtUsername.returnPressed.connect(self.on_login_clicked)
        self.txtPassword.returnPressed.connect(self.on_login_clicked)

        self.txtPassword.setFocus()

    def on_toggle_password_visibility(self, state):
        """Chuyển đổi ẩn / hiện ký tự mật khẩu."""
        if state == Qt.CheckState.Checked.value:
            self.txtPassword.setEchoMode(QLineEdit.EchoMode.Normal)
        else:
            self.txtPassword.setEchoMode(QLineEdit.EchoMode.Password)

    def on_login_clicked(self):
        """Thực hiện xác thực thông tin đăng nhập với CSDL."""
        username = self.txtUsername.text().strip()
        password = self.txtPassword.text().strip()

        if not username or not password:
            self.lblErrorMessage.setText("Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.")
            return

        self.lblErrorMessage.setText("Đang xác thực...")
        QApplication.processEvents()

        ok, user, msg = AuthService.authenticate(username, password)
        if ok and user:
            self.login_success = True
            self.lblErrorMessage.setText("")
            self.accept()
        else:
            self.login_success = False
            self.lblErrorMessage.setText(msg)
