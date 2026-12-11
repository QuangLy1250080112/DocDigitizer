"""
ui/frm_main.py - Cửa Sổ Chính Hệ Thống (FrmMain)
Khung làm việc trung tâm, quản lý điều hướng phân hệ, phân quyền theo vai trò và thanh trạng thái thời gian thực.
"""
import os
from datetime import datetime

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QStackedWidget, QStatusBar, QFrame, QMessageBox
)
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import Qt, QTimer, QPoint, QSize

import config
from models.entities import UserSession
from services.auth_service import AuthService
from ui.dlg_change_password import DlgChangePassword
from ui.frm_so_hoa import FrmSoHoaTaiLieu
from ui.frm_quan_ly_chung_tu import FrmQuanLyChungTu
from ui.frm_bao_cao import FrmBaoCaoThongKe
from ui.frm_quan_ly_user import FrmQuanLyUser


class FrmMain(QMainWindow):
    """Khung giao diện cửa sổ làm việc trung tâm của phần mềm (Bảng 2.26)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DocDigitizer - Hệ Thống Quản Lý Và Số Hóa Tài Liệu Doanh Nghiệp Tích Hợp OCR")
        self.resize(1280, 800)
        self.setMinimumSize(1024, 680)

        logo_icon = os.path.join(config.ICONS_DIR, "app-logo.svg")
        if os.path.exists(logo_icon):
            self.setWindowIcon(QIcon(logo_icon))

        self.init_ui()
        self.apply_role_permissions()
        self.start_clock_timer()

    def init_ui(self):
        central_widget = QWidget()
        central_widget.setObjectName("centralWidget")
        self.setCentralWidget(central_widget)

        root_layout = QHBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Thanh Sidebar điều hướng bên trái (pnlSidebar)
        self.pnlSidebar = QFrame()
        self.pnlSidebar.setObjectName("pnlSidebar")
        sidebar_layout = QVBoxLayout(self.pnlSidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(4)

        # Logo phần mềm (lblAppLogo)
        self.lblAppLogo = QLabel("  DOC-OCR SYSTEM")
        self.lblAppLogo.setObjectName("lblAppLogo")
        logo_icon_path = os.path.join(config.ICONS_DIR, "app-logo.svg")
        if os.path.exists(logo_icon_path):
            self.lblAppLogo.setPixmap(QIcon(logo_icon_path).pixmap(24, 24))
            self.lblAppLogo.setText("  DOC-OCR SYSTEM")
        sidebar_layout.addWidget(self.lblAppLogo)

        sidebar_layout.addSpacing(10)

        # Các nút điều hướng chức năng
        # Nút Số hóa tài liệu (btnNavDigitize)
        self.btnNavDigitize = QPushButton("  Số hóa tài liệu OCR")
        self.btnNavDigitize.setObjectName("btnNavDigitize")
        self.btnNavDigitize.setProperty("class", "nav-btn active")
        self.btnNavDigitize.setCheckable(True)
        self.btnNavDigitize.setChecked(True)
        dig_icon = os.path.join(config.ICONS_DIR, "digitize.svg")
        if os.path.exists(dig_icon):
            self.btnNavDigitize.setIcon(QIcon(dig_icon))
        self.btnNavDigitize.clicked.connect(lambda: self.switch_page(0))
        sidebar_layout.addWidget(self.btnNavDigitize)

        # Nút Quản lý kho chứng từ (btnNavDocuments)
        self.btnNavDocuments = QPushButton("  Kho chứng từ số hóa")
        self.btnNavDocuments.setObjectName("btnNavDocuments")
        self.btnNavDocuments.setProperty("class", "nav-btn")
        self.btnNavDocuments.setCheckable(True)
        folder_icon = os.path.join(config.ICONS_DIR, "folder.svg")
        if os.path.exists(folder_icon):
            self.btnNavDocuments.setIcon(QIcon(folder_icon))
        self.btnNavDocuments.clicked.connect(lambda: self.switch_page(1))
        sidebar_layout.addWidget(self.btnNavDocuments)

        # Nút Báo cáo thống kê (btnNavReports)
        self.btnNavReports = QPushButton("  Báo cáo thống kê")
        self.btnNavReports.setObjectName("btnNavReports")
        self.btnNavReports.setProperty("class", "nav-btn")
        self.btnNavReports.setCheckable(True)
        report_icon = os.path.join(config.ICONS_DIR, "report.svg")
        if os.path.exists(report_icon):
            self.btnNavReports.setIcon(QIcon(report_icon))
        self.btnNavReports.clicked.connect(lambda: self.switch_page(2))
        sidebar_layout.addWidget(self.btnNavReports)

        # Nút Quản lý người dùng (btnNavUsers) - Chỉ hiển thị với vai trò ADMIN
        self.btnNavUsers = QPushButton("  Quản lý người dùng")
        self.btnNavUsers.setObjectName("btnNavUsers")
        self.btnNavUsers.setProperty("class", "nav-btn")
        self.btnNavUsers.setCheckable(True)
        users_icon = os.path.join(config.ICONS_DIR, "users.svg")
        if os.path.exists(users_icon):
            self.btnNavUsers.setIcon(QIcon(users_icon))
        self.btnNavUsers.clicked.connect(lambda: self.switch_page(3))
        sidebar_layout.addWidget(self.btnNavUsers)

        sidebar_layout.addStretch()

        # Thanh User (btnUserBar) hiển thị icon User bên trái và tên đăng nhập
        self.btnUserBar = QPushButton()
        self.btnUserBar.setObjectName("btnUserBar")
        user_icon = os.path.join(config.ICONS_DIR, "user.svg")
        if os.path.exists(user_icon):
            self.btnUserBar.setIcon(QIcon(user_icon))
            self.btnUserBar.setIconSize(QSize(20, 20))
        self.btnUserBar.setText("  Tài khoản   ▴")
        self.btnUserBar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btnUserBar.clicked.connect(self.toggle_user_menu)
        sidebar_layout.addWidget(self.btnUserBar)

        # Dropdown popup hướng lên trên chứa Đổi mật khẩu và Đăng xuất
        self.popupUserMenu = QFrame(self, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.popupUserMenu.setObjectName("popupUserMenu")
        popup_layout = QVBoxLayout(self.popupUserMenu)
        popup_layout.setContentsMargins(6, 6, 6, 6)
        popup_layout.setSpacing(4)

        # Nút Đổi mật khẩu (btnChangePassword)
        self.btnChangePassword = QPushButton("  Đổi mật khẩu")
        self.btnChangePassword.setObjectName("btnChangePassword")
        key_icon = os.path.join(config.ICONS_DIR, "key.svg")
        if os.path.exists(key_icon):
            self.btnChangePassword.setIcon(QIcon(key_icon))
        self.btnChangePassword.clicked.connect(self.on_change_password_clicked)
        popup_layout.addWidget(self.btnChangePassword)

        # Nút Đăng xuất (btnLogout)
        self.btnLogout = QPushButton("  Đăng xuất")
        self.btnLogout.setObjectName("btnLogout")
        logout_icon = os.path.join(config.ICONS_DIR, "logout.svg")
        if os.path.exists(logout_icon):
            self.btnLogout.setIcon(QIcon(logout_icon))
        self.btnLogout.clicked.connect(self.on_logout_clicked)
        popup_layout.addWidget(self.btnLogout)

        # 2. Vùng nội dung chính dạng StackedWidget (stackedMainContent) - Nằm bên trái
        self.stackedMainContent = QStackedWidget()
        self.stackedMainContent.setObjectName("stackedMainContent")

        # Khởi tạo 4 phân hệ con
        self.pageSoHoa = FrmSoHoaTaiLieu()
        self.pageChungTu = FrmQuanLyChungTu()
        self.pageBaoCao = FrmBaoCaoThongKe()
        self.pageUser = FrmQuanLyUser()

        self.stackedMainContent.addWidget(self.pageSoHoa)      # Trang 0
        self.stackedMainContent.addWidget(self.pageChungTu)    # Trang 1
        self.stackedMainContent.addWidget(self.pageBaoCao)     # Trang 2
        self.stackedMainContent.addWidget(self.pageUser)       # Trang 3

        root_layout.addWidget(self.stackedMainContent, 1)

        # Thanh Sidebar điều hướng - Đặt sang bên tay phải (pnlSidebar)
        root_layout.addWidget(self.pnlSidebar)

        # 3. Thanh trạng thái (statusBar)
        self.statusBar = QStatusBar()
        self.statusBar.setObjectName("statusBar")
        self.setStatusBar(self.statusBar)

        self.lblStatusUser = QLabel()
        self.lblStatusRole = QLabel()
        self.lblStatusClock = QLabel()

        self.statusBar.addWidget(self.lblStatusUser)
        self.statusBar.addWidget(QLabel(" | "))
        self.statusBar.addWidget(self.lblStatusRole)
        self.statusBar.addPermanentWidget(self.lblStatusClock)

    def apply_role_permissions(self):
        """Kiểm tra vai trò người dùng hiện hành để ẩn/hiện chức năng tương ứng (Bảng 2.25)."""
        user = UserSession.get_user()
        if user:
            self.lblStatusUser.setText(f"Người dùng: {user.full_name} ({user.username})")
            role_text = "Quản trị viên (ADMIN)" if UserSession.is_admin() else "Nhân viên / Kế toán (USER)"
            self.lblStatusRole.setText(f"Vai trò: {role_text}")
            # Cập nhật tên đăng nhập trên thanh User
            self.btnUserBar.setText(f"  {user.username}   ▴")

            # Tự động ẩn nút Quản lý người dùng nếu là USER (Bảng 2.25)
            if not UserSession.is_admin():
                self.btnNavUsers.setVisible(False)
            else:
                self.btnNavUsers.setVisible(True)
        else:
            self.lblStatusUser.setText("Chưa xác thực")
            self.lblStatusRole.setText("")

    def toggle_user_menu(self):
        """Hiển thị menu dropdown người dùng hướng lên trên ngay phía trên thanh User."""
        if self.popupUserMenu.isVisible():
            self.popupUserMenu.hide()
        else:
            self.popupUserMenu.adjustSize()
            pos = self.btnUserBar.mapToGlobal(QPoint(0, 0))
            w = self.btnUserBar.width()
            h = self.popupUserMenu.sizeHint().height()
            self.popupUserMenu.setFixedWidth(w)
            # Tọa độ Y đặt ngay trên đỉnh thanh User (cách 4px)
            self.popupUserMenu.move(pos.x(), pos.y() - h - 4)
            self.popupUserMenu.show()

    def switch_page(self, index: int):
        """Chuyển đổi giao diện trên stackedMainContent và đồng bộ trạng thái nút điều hướng."""
        self.stackedMainContent.setCurrentIndex(index)
        buttons = [self.btnNavDigitize, self.btnNavDocuments, self.btnNavReports, self.btnNavUsers]
        for idx, btn in enumerate(buttons):
            if idx == index:
                btn.setChecked(True)
                btn.setProperty("class", "nav-btn active")
            else:
                btn.setChecked(False)
                btn.setProperty("class", "nav-btn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        # Khi chuyển sang trang chứng từ hoặc báo cáo, tự động làm mới dữ liệu
        if index == 1:
            self.pageChungTu.load_invoices()
        elif index == 2:
            self.pageBaoCao.on_run_report_clicked()
        elif index == 3:
            self.pageUser.load_users()

    def start_clock_timer(self):
        """Khởi động đồng hồ thời gian thực trên thanh trạng thái."""
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(1000)
        self.update_clock()

    def update_clock(self):
        now_str = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        self.lblStatusClock.setText(f"Thời gian: {now_str}  ")

    def on_change_password_clicked(self):
        """Mở hộp thoại đổi mật khẩu cá nhân."""
        if self.popupUserMenu.isVisible():
            self.popupUserMenu.hide()
        dlg = DlgChangePassword(self)
        dlg.exec()

    def on_logout_clicked(self):
        """Đăng xuất tài khoản, xóa phiên làm việc và đóng cửa sổ chính (Bảng 2.25)."""
        if self.popupUserMenu.isVisible():
            self.popupUserMenu.hide()
        reply = QMessageBox.question(
            self,
            "Xác nhận đăng xuất",
            "Bạn có chắc chắn muốn đăng xuất khỏi hệ thống?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            AuthService.logout()
            self.close()
