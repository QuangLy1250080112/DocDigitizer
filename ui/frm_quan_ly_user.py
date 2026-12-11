"""
ui/frm_quan_ly_user.py - Biểu mẫu Quản Lý Người Dùng và Phân Quyền (FrmQuanLyUser)
Thực hiện các thao tác CRUD tài khoản, phân quyền vai trò ADMIN/USER và bảo vệ an toàn BR08 (UC12).
"""
import os
from typing import Optional, List, Dict, Any

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QCheckBox, QTableWidget, QTableWidgetItem,
    QMessageBox, QFrame, QHeaderView, QSplitter
)
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import Qt

import config
from models.entities import UserSession
from services.user_service import UserManagementService


class FrmQuanLyUser(QWidget):
    """Màn hình Quản lý Người dùng và Phân quyền dành cho Quản trị viên (Bảng 2.36)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_user_id: Optional[int] = None
        self.init_ui()
        self.load_roles()
        self.load_users()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # 1. Khung tìm kiếm và lọc vai trò
        filter_frame = QFrame()
        filter_frame.setProperty("class", "card-panel")
        filter_layout = QHBoxLayout(filter_frame)
        filter_layout.setContentsMargins(10, 8, 10, 8)
        filter_layout.setSpacing(12)

        filter_layout.addWidget(QLabel("Tìm kiếm người dùng:"))
        self.txtSearchUser = QLineEdit()
        self.txtSearchUser.setObjectName("txtSearchUser")
        self.txtSearchUser.setPlaceholderText("Nhập tên đăng nhập, họ tên hoặc email...")
        self.txtSearchUser.textChanged.connect(self.load_users)
        filter_layout.addWidget(self.txtSearchUser, 2)

        filter_layout.addWidget(QLabel("Lọc theo vai trò:"))
        self.cboFilterRole = QComboBox()
        self.cboFilterRole.setObjectName("cboFilterRole")
        self.cboFilterRole.addItem("Tất cả vai trò", None)
        self.cboFilterRole.currentIndexChanged.connect(self.load_users)
        filter_layout.addWidget(self.cboFilterRole, 1)

        filter_layout.addStretch()
        main_layout.addWidget(filter_frame)

        # 2. Bố cục chia đôi: Trái là Bảng danh sách, Phải là Biểu mẫu nhập liệu
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # --- KHUNG TRÁI: BẢNG tblUsers ---
        tbl_frame = QFrame()
        tbl_frame.setProperty("class", "card-panel")
        tbl_layout = QVBoxLayout(tbl_frame)
        tbl_layout.setContentsMargins(8, 8, 8, 8)
        tbl_layout.addWidget(QLabel("DANH SÁCH TÀI KHOẢN NGƯỜI DÙNG"))

        self.tblUsers = QTableWidget()
        self.tblUsers.setObjectName("tblUsers")
        self.tblUsers.setColumnCount(6)
        self.tblUsers.setHorizontalHeaderLabels([
            "ID", "Tên đăng nhập", "Họ và tên", "Email", "Vai trò", "Trạng thái"
        ])
        self.tblUsers.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tblUsers.setColumnWidth(0, 50)
        self.tblUsers.setColumnWidth(1, 110)
        self.tblUsers.setColumnWidth(3, 160)
        self.tblUsers.setColumnWidth(4, 90)
        self.tblUsers.setColumnWidth(5, 110)
        self.tblUsers.itemSelectionChanged.connect(self.on_user_row_selected)
        tbl_layout.addWidget(self.tblUsers)
        splitter.addWidget(tbl_frame)

        # --- KHUNG PHẢI: BIỂU MẪU NHẬP LIỆU ---
        form_frame = QFrame()
        form_frame.setProperty("class", "card-panel")
        form_layout = QVBoxLayout(form_frame)
        form_layout.setContentsMargins(12, 12, 12, 12)
        form_layout.setSpacing(10)

        lbl_form_title = QLabel("THÔNG TIN TÀI KHOẢN")
        lbl_form_title.setStyleSheet("font-weight: bold; color: #1E293B; font-size: 10pt;")
        form_layout.addWidget(lbl_form_title)

        # Tên đăng nhập (txtUsername)
        form_layout.addWidget(QLabel("Tên đăng nhập (*):"))
        self.txtUsername = QLineEdit()
        self.txtUsername.setObjectName("txtUsername")
        self.txtUsername.setPlaceholderText("Tên tài khoản duy nhất")
        form_layout.addWidget(self.txtUsername)

        # Mật khẩu (txtUserPassword)
        form_layout.addWidget(QLabel("Mật khẩu (* khi thêm mới, để trống nếu không đổi):"))
        self.txtUserPassword = QLineEdit()
        self.txtUserPassword.setObjectName("txtUserPassword")
        self.txtUserPassword.setEchoMode(QLineEdit.EchoMode.Password)
        self.txtUserPassword.setPlaceholderText("Nhập mật khẩu")
        form_layout.addWidget(self.txtUserPassword)

        # Họ tên (txtFullName)
        form_layout.addWidget(QLabel("Họ và tên đầy đủ (*):"))
        self.txtFullName = QLineEdit()
        self.txtFullName.setObjectName("txtFullName")
        self.txtFullName.setPlaceholderText("Ví dụ: Nguyễn Văn A")
        form_layout.addWidget(self.txtFullName)

        # Email (txtEmail)
        form_layout.addWidget(QLabel("Địa chỉ Email (*):"))
        self.txtEmail = QLineEdit()
        self.txtEmail.setObjectName("txtEmail")
        self.txtEmail.setPlaceholderText("email@doanhnghiep.vn")
        form_layout.addWidget(self.txtEmail)

        # Vai trò (cboUserRole)
        form_layout.addWidget(QLabel("Vai trò phân quyền (*):"))
        self.cboUserRole = QComboBox()
        self.cboUserRole.setObjectName("cboUserRole")
        form_layout.addWidget(self.cboUserRole)

        # Trạng thái kích hoạt (chkIsActive)
        self.chkIsActive = QCheckBox("Tài khoản đang hoạt động (Active)")
        self.chkIsActive.setObjectName("chkIsActive")
        self.chkIsActive.setChecked(True)
        form_layout.addWidget(self.chkIsActive)

        form_layout.addSpacing(10)

        # Các nút thao tác CRUD (btnAddUser, btnUpdateUser, btnDeleteUser, btnClearUserForm)
        btn_grid1 = QHBoxLayout()
        self.btnAddUser = QPushButton(" Thêm mới")
        self.btnAddUser.setObjectName("btnAddUser")
        self.btnAddUser.setProperty("class", "btn-primary")
        add_icon = os.path.join(config.ICONS_DIR, "add.svg")
        if os.path.exists(add_icon):
            self.btnAddUser.setIcon(QIcon(add_icon))
        self.btnAddUser.clicked.connect(self.on_add_user_clicked)
        btn_grid1.addWidget(self.btnAddUser)

        self.btnUpdateUser = QPushButton(" Cập nhật")
        self.btnUpdateUser.setObjectName("btnUpdateUser")
        edit_icon = os.path.join(config.ICONS_DIR, "edit.svg")
        if os.path.exists(edit_icon):
            self.btnUpdateUser.setIcon(QIcon(edit_icon))
        self.btnUpdateUser.clicked.connect(self.on_update_user_clicked)
        self.btnUpdateUser.setEnabled(False)
        btn_grid1.addWidget(self.btnUpdateUser)
        form_layout.addLayout(btn_grid1)

        btn_grid2 = QHBoxLayout()
        self.btnDeleteUser = QPushButton(" Xóa tài khoản")
        self.btnDeleteUser.setObjectName("btnDeleteUser")
        self.btnDeleteUser.setProperty("class", "btn-danger")
        del_icon = os.path.join(config.ICONS_DIR, "delete.svg")
        if os.path.exists(del_icon):
            self.btnDeleteUser.setIcon(QIcon(del_icon))
        self.btnDeleteUser.clicked.connect(self.on_delete_user_clicked)
        self.btnDeleteUser.setEnabled(False)
        btn_grid2.addWidget(self.btnDeleteUser)

        self.btnClearUserForm = QPushButton(" Làm mới")
        self.btnClearUserForm.setObjectName("btnClearUserForm")
        refresh_icon = os.path.join(config.ICONS_DIR, "refresh.svg")
        if os.path.exists(refresh_icon):
            self.btnClearUserForm.setIcon(QIcon(refresh_icon))
        self.btnClearUserForm.clicked.connect(self.clear_form)
        btn_grid2.addWidget(self.btnClearUserForm)
        form_layout.addLayout(btn_grid2)

        form_layout.addStretch()
        splitter.addWidget(form_frame)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        main_layout.addWidget(splitter)

    def load_roles(self):
        """Nạp danh mục vai trò từ CSDL vào combobox."""
        try:
            roles = UserManagementService.get_roles()
            self.cboUserRole.clear()
            for r in roles:
                self.cboUserRole.addItem(f"{r['role_name']} - {r['description']}", r["role_id"])
                self.cboFilterRole.addItem(r["role_name"], r["role_id"])
        except Exception as ex:
            QMessageBox.critical(self, "Lỗi nạp vai trò", str(ex))

    def load_users(self):
        """Tải danh sách người dùng vào bảng tblUsers."""
        kw = self.txtSearchUser.text().strip() or None
        r_id = self.cboFilterRole.currentData()

        try:
            users = UserManagementService.get_all_users(keyword=kw, role_id=r_id)
            self.tblUsers.setRowCount(0)
            for row_idx, u in enumerate(users):
                self.tblUsers.insertRow(row_idx)
                status_str = "Hoạt động" if u["is_active"] else "Bị khóa"
                self.tblUsers.setItem(row_idx, 0, QTableWidgetItem(str(u["user_id"])))
                self.tblUsers.setItem(row_idx, 1, QTableWidgetItem(u["username"]))
                self.tblUsers.setItem(row_idx, 2, QTableWidgetItem(u["full_name"]))
                self.tblUsers.setItem(row_idx, 3, QTableWidgetItem(u["email"]))
                self.tblUsers.setItem(row_idx, 4, QTableWidgetItem(u["role_name"]))
                self.tblUsers.setItem(row_idx, 5, QTableWidgetItem(status_str))

                self.tblUsers.item(row_idx, 0).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tblUsers.item(row_idx, 4).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tblUsers.item(row_idx, 5).setTextAlignment(Qt.AlignmentFlag.AlignCenter)

                if not u["is_active"]:
                    self.tblUsers.item(row_idx, 5).setForeground(Qt.GlobalColor.red)
                else:
                    self.tblUsers.item(row_idx, 5).setForeground(Qt.GlobalColor.darkGreen)
        except Exception as ex:
            QMessageBox.critical(self, "Lỗi nạp người dùng", str(ex))

    def on_user_row_selected(self):
        """Đổ dữ liệu người dùng đang chọn lên biểu mẫu nhập liệu."""
        selected_rows = self.tblUsers.selectedItems()
        if not selected_rows:
            return

        row = self.tblUsers.currentRow()
        uid_str = self.tblUsers.item(row, 0).text()
        try:
            self.selected_user_id = int(uid_str)
            self.txtUsername.setText(self.tblUsers.item(row, 1).text())
            self.txtUsername.setEnabled(False)  # Không cho sửa username khi update
            self.txtUserPassword.clear()
            self.txtFullName.setText(self.tblUsers.item(row, 2).text())
            self.txtEmail.setText(self.tblUsers.item(row, 3).text())

            role_name = self.tblUsers.item(row, 4).text()
            for i in range(self.cboUserRole.count()):
                if role_name in self.cboUserRole.itemText(i):
                    self.cboUserRole.setCurrentIndex(i)
                    break

            is_act = self.tblUsers.item(row, 5).text() == "Hoạt động"
            self.chkIsActive.setChecked(is_act)

            self.btnAddUser.setEnabled(False)
            self.btnUpdateUser.setEnabled(True)
            self.btnDeleteUser.setEnabled(True)
        except Exception as ex:
            QMessageBox.critical(self, "Lỗi chọn người dùng", str(ex))

    def clear_form(self):
        """Làm mới biểu mẫu để chuẩn bị thêm người dùng mới."""
        self.selected_user_id = None
        self.txtUsername.clear()
        self.txtUsername.setEnabled(True)
        self.txtUserPassword.clear()
        self.txtFullName.clear()
        self.txtEmail.clear()
        self.chkIsActive.setChecked(True)
        self.btnAddUser.setEnabled(True)
        self.btnUpdateUser.setEnabled(False)
        self.btnDeleteUser.setEnabled(False)
        self.tblUsers.clearSelection()

    def on_add_user_clicked(self):
        """Thêm mới người dùng vào hệ thống (UC12)."""
        uname = self.txtUsername.text().strip()
        pwd = self.txtUserPassword.text().strip()
        fname = self.txtFullName.text().strip()
        email = self.txtEmail.text().strip()
        role_id = self.cboUserRole.currentData()
        is_active = self.chkIsActive.isChecked()

        if not uname or not pwd or not fname or not email:
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập đầy đủ các trường bắt buộc (*).")
            return

        if len(pwd) < 6:
            QMessageBox.warning(self, "Mật khẩu yếu", "Mật khẩu phải có độ dài tối thiểu 6 ký tự.")
            return

        ok, msg = UserManagementService.create_user(uname, pwd, fname, email, role_id, is_active)
        if ok:
            QMessageBox.information(self, "Thành công", msg)
            self.clear_form()
            self.load_users()
        else:
            QMessageBox.warning(self, "Thất bại", msg)

    def on_update_user_clicked(self):
        """Cập nhật thông tin người dùng (kiểm tra BR08)."""
        if not self.selected_user_id:
            return

        fname = self.txtFullName.text().strip()
        email = self.txtEmail.text().strip()
        role_id = self.cboUserRole.currentData()
        is_active = self.chkIsActive.isChecked()
        new_pwd = self.txtUserPassword.text().strip() or None

        if not fname or not email:
            QMessageBox.warning(self, "Thiếu thông tin", "Họ tên và Email không được để trống.")
            return

        ok, msg = UserManagementService.update_user(
            self.selected_user_id, fname, email, role_id, is_active, new_pwd
        )
        if ok:
            QMessageBox.information(self, "Thành công", msg)
            self.clear_form()
            self.load_users()
        else:
            QMessageBox.warning(self, "Thất bại", msg)

    def on_delete_user_clicked(self):
        """Xóa người dùng (kiểm tra BR08)."""
        if not self.selected_user_id:
            return

        uname = self.txtUsername.text().strip()
        reply = QMessageBox.warning(
            self,
            "Xác nhận xóa tài khoản",
            f"Bạn có chắc chắn muốn xóa tài khoản '{uname}' khỏi hệ thống?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            ok, msg = UserManagementService.delete_user(self.selected_user_id)
            if ok:
                QMessageBox.information(self, "Đã xóa", msg)
                self.clear_form()
                self.load_users()
            else:
                QMessageBox.critical(self, "Không thể xóa", msg)
