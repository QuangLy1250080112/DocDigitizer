"""
ui/dlg_change_password.py - Hộp thoại Đổi Mật Khẩu Cá Nhân
"""
import os
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QMessageBox, QFrame
)
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import Qt

import config
from models.entities import UserSession
from services.auth_service import AuthService


class DlgChangePassword(QDialog):
    """Hộp thoại đổi mật khẩu cho người dùng hiện hành."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Đổi Mật Khẩu")
        self.setFixedSize(380, 260)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowContextHelpButtonHint)

        key_icon = os.path.join(config.ICONS_DIR, "key.svg")
        if os.path.exists(key_icon):
            self.setWindowIcon(QIcon(key_icon))

        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        lbl_title = QLabel("ĐỔI MẬT KHẨU CÁ NHÂN")
        lbl_title.setStyleSheet("font-size: 11pt; font-weight: bold; color: #1E293B;")
        layout.addWidget(lbl_title)

        # Form container
        form_frame = QFrame()
        form_frame.setProperty("class", "card-panel")
        form_layout = QVBoxLayout(form_frame)
        form_layout.setSpacing(8)

        form_layout.addWidget(QLabel("Mật khẩu hiện tại:"))
        self.txtOldPassword = QLineEdit()
        self.txtOldPassword.setEchoMode(QLineEdit.EchoMode.Password)
        self.txtOldPassword.setPlaceholderText("Nhập mật khẩu đang sử dụng")
        form_layout.addWidget(self.txtOldPassword)

        form_layout.addWidget(QLabel("Mật khẩu mới (tối thiểu 6 ký tự):"))
        self.txtNewPassword = QLineEdit()
        self.txtNewPassword.setEchoMode(QLineEdit.EchoMode.Password)
        self.txtNewPassword.setPlaceholderText("Nhập mật khẩu mới")
        form_layout.addWidget(self.txtNewPassword)

        form_layout.addWidget(QLabel("Xác nhận mật khẩu mới:"))
        self.txtConfirmPassword = QLineEdit()
        self.txtConfirmPassword.setEchoMode(QLineEdit.EchoMode.Password)
        self.txtConfirmPassword.setPlaceholderText("Nhập lại mật khẩu mới")
        form_layout.addWidget(self.txtConfirmPassword)

        layout.addWidget(form_frame)

        # Buttons
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()

        self.btnSave = QPushButton("Lưu thay đổi")
        self.btnSave.setProperty("class", "btn-primary")
        self.btnSave.clicked.connect(self.on_save_clicked)
        btn_layout.addWidget(self.btnSave)

        self.btnCancel = QPushButton("Hủy bỏ")
        self.btnCancel.clicked.connect(self.reject)
        btn_layout.addWidget(self.btnCancel)

        layout.addLayout(btn_layout)

    def on_save_clicked(self):
        old_pwd = self.txtOldPassword.text()
        new_pwd = self.txtNewPassword.text()
        confirm_pwd = self.txtConfirmPassword.text()

        if not old_pwd or not new_pwd:
            QMessageBox.warning(self, "Thông báo", "Vui lòng nhập đầy đủ thông tin.")
            return

        if len(new_pwd) < 6:
            QMessageBox.warning(self, "Thông báo", "Mật khẩu mới phải có tối thiểu 6 ký tự.")
            return

        if new_pwd != confirm_pwd:
            QMessageBox.warning(self, "Thông báo", "Xác nhận mật khẩu mới không trùng khớp.")
            return

        user = UserSession.get_user()
        if not user or not user.user_id:
            QMessageBox.critical(self, "Lỗi", "Không tìm thấy thông tin phiên làm việc.")
            return

        ok, msg = AuthService.change_password(user.user_id, old_pwd, new_pwd)
        if ok:
            QMessageBox.information(self, "Thành công", msg)
            self.accept()
        else:
            QMessageBox.warning(self, "Thất bại", msg)
