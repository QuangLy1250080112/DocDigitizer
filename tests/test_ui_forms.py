"""
tests/test_ui_forms.py - Kiểm thử tự động khởi tạo giao diện và các thành phần điều khiển (Control Names)
Khớp 100% với đặc tả Mục 2.9 của tài liệu Đồ án (Bảng 2.26, 2.28, 2.30, 2.32, 2.34, 2.36).
"""
import os
import sys
import unittest

# Đặt nền tảng Qt chạy ở chế độ offscreen (không cần mở cửa sổ đồ họa)
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt

from models.entities import User, UserSession
from services.auth_service import AuthService
from ui.frm_dang_nhap import FrmDangNhap
from ui.frm_main import FrmMain
from ui.frm_so_hoa import FrmSoHoaTaiLieu
from ui.frm_quan_ly_chung_tu import FrmQuanLyChungTu
from ui.frm_bao_cao import FrmBaoCaoThongKe
from ui.frm_quan_ly_user import FrmQuanLyUser


class TestUIForms(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Đảm bảo có một instance QApplication duy nhất
        cls.app = QApplication.instance() or QApplication(sys.argv)
        # Thiết lập session đăng nhập mặc định
        AuthService.authenticate("admin", "123456")

    def test_frm_dang_nhap_controls(self):
        """Kiểm tra màn hình Đăng nhập FrmDangNhap và các Control Names (Bảng 2.28)."""
        form = FrmDangNhap()
        self.assertIsNotNone(form.findChild(object, "lblTitle"))
        self.assertIsNotNone(form.findChild(object, "txtUsername"))
        self.assertIsNotNone(form.findChild(object, "txtPassword"))
        self.assertIsNotNone(form.findChild(object, "chkShowPassword"))
        self.assertIsNotNone(form.findChild(object, "lblErrorMessage"))
        self.assertIsNotNone(form.findChild(object, "btnLogin"))
        self.assertIsNotNone(form.findChild(object, "btnExit"))

        # Kiểm tra chuyển đổi ẩn/hiện mật khẩu
        form.chkShowPassword.setChecked(True)
        self.assertEqual(form.txtPassword.echoMode(), form.txtPassword.EchoMode.Normal)
        form.chkShowPassword.setChecked(False)
        self.assertEqual(form.txtPassword.echoMode(), form.txtPassword.EchoMode.Password)

    def test_frm_main_controls_and_rbAC(self):
        """Kiểm tra màn hình chính FrmMain và phân quyền RBAC (Bảng 2.26)."""
        # 1. Kiểm tra với quyền ADMIN
        AuthService.authenticate("admin", "123456")
        main_win = FrmMain()

        self.assertIsNotNone(main_win.findChild(object, "pnlSidebar"))
        self.assertIsNotNone(main_win.findChild(object, "lblAppLogo"))
        self.assertIsNotNone(main_win.findChild(object, "btnNavDigitize"))
        self.assertIsNotNone(main_win.findChild(object, "btnNavDocuments"))
        self.assertIsNotNone(main_win.findChild(object, "btnNavReports"))
        self.assertIsNotNone(main_win.findChild(object, "btnNavUsers"))
        self.assertIsNotNone(main_win.findChild(object, "btnUserBar"))
        self.assertIsNotNone(main_win.findChild(object, "btnChangePassword"))
        self.assertIsNotNone(main_win.findChild(object, "btnLogout"))
        self.assertIsNotNone(main_win.findChild(object, "stackedMainContent"))
        self.assertIsNotNone(main_win.findChild(object, "statusBar"))

        # Kiểm tra hiển thị tên đăng nhập trên thanh User
        self.assertIn("admin", main_win.btnUserBar.text().lower())

        # Kiểm tra đóng mở popup dropdown người dùng
        main_win.toggle_user_menu()
        self.assertTrue(main_win.popupUserMenu.isVisible())
        main_win.toggle_user_menu()
        self.assertFalse(main_win.popupUserMenu.isVisible())

        # Quyền ADMIN: btnNavUsers không bị ẩn
        self.assertFalse(main_win.btnNavUsers.isHidden())

        # Kiểm tra chuyển đổi trang
        main_win.switch_page(1)
        self.assertEqual(main_win.stackedMainContent.currentIndex(), 1)
        main_win.switch_page(2)
        self.assertEqual(main_win.stackedMainContent.currentIndex(), 2)

        # Kiểm tra Sidebar nằm ở bên tay phải so với vùng nội dung chính
        root_layout = main_win.centralWidget().layout()
        idx_content = root_layout.indexOf(main_win.stackedMainContent)
        idx_sidebar = root_layout.indexOf(main_win.pnlSidebar)
        self.assertGreater(idx_sidebar, idx_content, "Sidebar phải nằm bên tay phải của stackedMainContent")

        # 2. Kiểm tra với quyền USER: btnNavUsers phải tự động ẩn (Bảng 2.25)
        user_role_user = User(user_id=2, username="ketoan01", full_name="Kế toán", email="kt@test.com", role_id=2, role_name="USER")
        UserSession.set_user(user_role_user)
        main_win.apply_role_permissions()
        self.assertTrue(main_win.btnNavUsers.isHidden())

    def test_frm_so_hoa_controls_and_table_calc(self):
        """Kiểm tra màn hình Số hóa FrmSoHoaTaiLieu và tính toán bảng hàng hóa (Bảng 2.30)."""
        form = FrmSoHoaTaiLieu()
        self.assertIsNotNone(form.findChild(object, "btnSelectFile"))
        self.assertIsNotNone(form.findChild(object, "cboPdfPages"))
        self.assertIsNotNone(form.findChild(object, "btnPreprocess"))
        self.assertIsNotNone(form.findChild(object, "btnRunOCR"))
        self.assertIsNotNone(form.findChild(object, "progressBarOCR"))
        self.assertIsNotNone(form.findChild(object, "splitterDualPane"))
        self.assertIsNotNone(form.findChild(object, "graphicsViewImage"))
        self.assertIsNotNone(form.findChild(object, "btnZoomIn"))
        self.assertIsNotNone(form.findChild(object, "btnZoomOut"))
        self.assertIsNotNone(form.findChild(object, "btnRotate"))
        self.assertIsNotNone(form.findChild(object, "txtSellerTaxCode"))
        self.assertIsNotNone(form.findChild(object, "txtSellerName"))
        self.assertIsNotNone(form.findChild(object, "txtInvoiceNumber"))
        self.assertIsNotNone(form.findChild(object, "txtInvoiceSymbol"))
        self.assertIsNotNone(form.findChild(object, "dateInvoice"))
        self.assertIsNotNone(form.findChild(object, "tblInvoiceItems"))
        self.assertIsNotNone(form.findChild(object, "btnAddItemRow"))
        self.assertIsNotNone(form.findChild(object, "btnDeleteItemRow"))
        self.assertIsNotNone(form.findChild(object, "txtSubTotal"))
        self.assertIsNotNone(form.findChild(object, "txtVatAmount"))
        self.assertIsNotNone(form.findChild(object, "txtTotalAmount"))
        self.assertIsNotNone(form.findChild(object, "btnSaveInvoice"))

        # Kiểm tra nút Chọn tệp nằm bên phải so với Trang PDF trên thanh công cụ
        top_layout = form.btnSelectFile.parentWidget().layout()
        idx_cbo = top_layout.indexOf(form.cboPdfPages)
        idx_select = top_layout.indexOf(form.btnSelectFile)
        self.assertGreater(idx_select, idx_cbo, "Nút chọn tệp phải nằm bên tay phải thanh công cụ")

        # Kiểm tra ô Tiền thuế GTGT và Tổng cộng thanh toán bị khóa (Read-Only)
        self.assertTrue(form.txtVatAmount.isReadOnly(), "Ô Tiền thuế GTGT phải bị khóa xám (Read-Only)")
        self.assertTrue(form.txtTotalAmount.isReadOnly(), "Ô Tổng cộng thanh toán phải bị khóa xám (Read-Only)")

        # Kiểm tra tự động tính thuế và tổng cộng từ tiền hàng chưa thuế và thuế suất
        form.txtSubTotal.setText("50,000,000.00")
        form.txtVatRate.setText("10.00")
        form.recalculate_totals_from_inputs()
        self.assertIn("5,000,000", form.txtVatAmount.text())
        self.assertIn("55,000,000", form.txtTotalAmount.text())

        # Kiểm tra các hàm tương tác chuột / nút: Zoom và Xoay
        form.on_zoom_in()
        form.on_zoom_out()
        form.on_rotate_clicked()

        # Thêm dòng và kiểm tra tính toán tự động
        self.assertEqual(form.tblInvoiceItems.rowCount(), 0)
        form.on_add_item_row()
        self.assertEqual(form.tblInvoiceItems.rowCount(), 1)

        # Sửa số lượng = 5, đơn giá = 20000
        form.tblInvoiceItems.item(0, 3).setText("5.00")
        form.tblInvoiceItems.item(0, 4).setText("20000.00")
        form.on_table_cell_changed(0, 3)

        # Thành tiền phải được tính = 100,000.00
        line_tot_str = form.tblInvoiceItems.item(0, 5).text()
        self.assertIn("100,000", line_tot_str)

        # Xóa dòng
        form.tblInvoiceItems.setCurrentCell(0, 0)
        form.on_delete_item_row()
        self.assertEqual(form.tblInvoiceItems.rowCount(), 0)

    def test_frm_quan_ly_chung_tu_controls(self):
        """Kiểm tra màn hình Quản lý Kho chứng từ FrmQuanLyChungTu (Bảng 2.32)."""
        form = FrmQuanLyChungTu()
        self.assertIsNotNone(form.findChild(object, "txtSearchKeyword"))
        self.assertIsNotNone(form.findChild(object, "txtFilterTaxCode"))
        self.assertIsNotNone(form.findChild(object, "dateFilterFrom"))
        self.assertIsNotNone(form.findChild(object, "dateFilterTo"))
        self.assertIsNotNone(form.findChild(object, "btnSearchInvoices"))
        self.assertIsNotNone(form.findChild(object, "btnResetFilter"))
        self.assertIsNotNone(form.findChild(object, "tblInvoicesMaster"))
        self.assertIsNotNone(form.findChild(object, "tblItemsDetail"))
        self.assertIsNotNone(form.findChild(object, "lblOriginalDocPreview"))
        self.assertIsNotNone(form.findChild(object, "btnUpdateInvoice"))
        self.assertIsNotNone(form.findChild(object, "btnDeleteInvoice"))

    def test_frm_bao_cao_controls(self):
        """Kiểm tra màn hình Báo cáo Thống kê FrmBaoCaoThongKe (Bảng 2.34)."""
        form = FrmBaoCaoThongKe()
        self.assertIsNotNone(form.findChild(object, "dateReportFrom"))
        self.assertIsNotNone(form.findChild(object, "dateReportTo"))
        self.assertIsNotNone(form.findChild(object, "cboReportType"))
        self.assertIsNotNone(form.findChild(object, "btnRunReport"))
        self.assertIsNotNone(form.findChild(object, "lblTotalInvoiceCount"))
        self.assertIsNotNone(form.findChild(object, "lblTotalSubAmount"))
        self.assertIsNotNone(form.findChild(object, "lblTotalVatAmount"))
        self.assertIsNotNone(form.findChild(object, "lblGrandTotalAmount"))
        self.assertIsNotNone(form.findChild(object, "tblReportData"))
        self.assertIsNotNone(form.findChild(object, "btnExportExcel"))

    def test_frm_quan_ly_user_controls(self):
        """Kiểm tra màn hình Quản lý Người dùng FrmQuanLyUser (Bảng 2.36)."""
        form = FrmQuanLyUser()
        self.assertIsNotNone(form.findChild(object, "txtSearchUser"))
        self.assertIsNotNone(form.findChild(object, "cboFilterRole"))
        self.assertIsNotNone(form.findChild(object, "txtUsername"))
        self.assertIsNotNone(form.findChild(object, "txtUserPassword"))
        self.assertIsNotNone(form.findChild(object, "txtFullName"))
        self.assertIsNotNone(form.findChild(object, "txtEmail"))
        self.assertIsNotNone(form.findChild(object, "cboUserRole"))
        self.assertIsNotNone(form.findChild(object, "chkIsActive"))
        self.assertIsNotNone(form.findChild(object, "btnAddUser"))
        self.assertIsNotNone(form.findChild(object, "btnUpdateUser"))
        self.assertIsNotNone(form.findChild(object, "btnDeleteUser"))
        self.assertIsNotNone(form.findChild(object, "btnClearUserForm"))
        self.assertIsNotNone(form.findChild(object, "tblUsers"))


if __name__ == "__main__":
    unittest.main()
