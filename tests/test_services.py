"""
tests/test_services.py - Kiểm thử đơn vị cho tầng Nghiệp vụ (AuthService, DocumentService, ReportService, UserService)
"""
import os
import unittest
from datetime import date
from decimal import Decimal
import numpy as np
import cv2

from database.db_manager import db_manager
from models.entities import Invoice, InvoiceItem, User, UserSession
from services.auth_service import AuthService
from services.document_service import DocumentManagerService
from services.report_service import ReportExportService
from services.user_service import UserManagementService


class TestServices(unittest.TestCase):
    sample_img_path = "tests_sample_doc.png"

    def setUp(self):
        # Đảm bảo tệp ảnh mẫu luôn tồn tại cho mỗi test
        if not os.path.exists(self.sample_img_path):
            sample_img = np.full((300, 400, 3), 255, dtype=np.uint8)
            cv2.putText(sample_img, "TEST INVOICE DOCUMENT", (30, 150), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
            cv2.imwrite(self.sample_img_path, sample_img)

    @classmethod
    def tearDownClass(cls):
        if os.path.exists(cls.sample_img_path):
            os.remove(cls.sample_img_path)

    def test_01_auth_service(self):
        """Kiểm thử xác thực và phiên làm việc (AuthService - UC01, UC02, UC03)."""
        # Đăng nhập sai
        ok, u, msg = AuthService.authenticate("admin", "wrong_password")
        self.assertFalse(ok)
        self.assertIsNone(u)

        # Đăng nhập đúng với mật khẩu mặc định 123456
        ok, u, msg = AuthService.authenticate("admin", "123456")
        self.assertTrue(ok)
        self.assertIsNotNone(u)
        self.assertEqual(u.username, "admin")
        self.assertTrue(UserSession.is_admin())

        AuthService.logout()
        self.assertFalse(UserSession.is_authenticated())

    def test_02_user_management_and_br08(self):
        """Kiểm thử quản trị người dùng và chốt chặn BR08 (UserManagementService - UC12, BR08)."""
        # Đăng nhập admin
        AuthService.authenticate("admin", "123456")

        # Thêm user thử nghiệm
        test_uname = "testuser99"
        # Xóa nếu đã tồn tại từ lần chạy trước
        db_manager.execute_non_query("DELETE FROM users WHERE username = ?", (test_uname,))

        ok, msg = UserManagementService.create_user(
            test_uname, "password123", "Nguyễn Văn Thử", "testuser99@gmail.com", 2, True
        )
        self.assertTrue(ok, msg)

        # Tìm user vừa tạo
        users = UserManagementService.get_all_users(keyword=test_uname)
        self.assertEqual(len(users), 1)
        created_uid = users[0]["user_id"]

        # Thử nghiệm BR08: Admin không được tự xóa chính mình
        admin_u = UserSession.get_user()
        del_self_ok, del_self_msg = UserManagementService.delete_user(admin_u.user_id)
        self.assertFalse(del_self_ok)
        self.assertIn("BR08", del_self_msg)

        # Thử nghiệm BR08: Admin không được tự khóa chính mình
        upd_self_ok, upd_self_msg = UserManagementService.update_user(
            admin_u.user_id, admin_u.full_name, admin_u.email, admin_u.role_id, False
        )
        self.assertFalse(upd_self_ok)
        self.assertIn("BR08", upd_self_msg)

        # Xóa user thử nghiệm
        del_ok, _ = UserManagementService.delete_user(created_uid)
        self.assertTrue(del_ok)

    def test_03_document_and_invoice_lifecycle(self):
        """Kiểm thử vòng đời hóa đơn, kiểm tra BR02, BR03, BR04, BR05 và giao dịch Master-Detail."""
        AuthService.authenticate("admin", "123456")
        admin_u = UserSession.get_user()

        # 1. Tiếp nhận tài liệu (UPLOADED)
        doc_id = DocumentManagerService.create_document_record(
            source_file_path=self.sample_img_path,
            uploaded_by=admin_u.user_id
        )
        self.assertIsInstance(doc_id, int)
        self.assertGreater(doc_id, 0)

        # 2. Tạo đối tượng hóa đơn và dòng hàng hóa
        test_inv_num = "999901"
        test_tax_code = "0109998888"

        # Dọn dẹp hóa đơn thử nghiệm nếu có
        db_manager.execute_non_query("DELETE FROM invoices WHERE invoice_number = ?", (test_inv_num,))

        item1 = InvoiceItem(
            line_no=1,
            item_name="Dịch vụ bảo trì phần mềm",
            unit="Gói",
            quantity=Decimal("1.000"),
            unit_price=Decimal("1000000.00"),
            line_total=Decimal("1000000.00")
        )
        item2 = InvoiceItem(
            line_no=2,
            item_name="Bản quyền phần mềm bổ sung",
            unit="User",
            quantity=Decimal("2.000"),
            unit_price=Decimal("500000.00"),
            line_total=Decimal("1000000.00")
        )

        invoice = Invoice(
            doc_id=doc_id,
            invoice_number=test_inv_num,
            invoice_symbol="1C23TBB",
            invoice_date=date(2023, 11, 20),
            seller_tax_code=test_tax_code,
            seller_name="CÔNG TY CỔ PHẦN DỊCH VỤ SỐ 99",
            seller_address="Số 99 Phố Trần Duy Hưng, Hà Nội",
            buyer_tax_code="0301112222",
            buyer_name="CÔNG TY TNHH KHÁCH HÀNG MẪU",
            sub_total=Decimal("2000000.00"),
            vat_rate=Decimal("10.00"),
            vat_amount=Decimal("200000.00"),
            total_amount=Decimal("2200000.00"),
            verified_by=admin_u.user_id,
            items=[item1, item2]
        )

        # Kiểm tra chặn BR03 nếu MST sai định dạng
        invoice.seller_tax_code = "INVALID_MST_123"
        with self.assertRaises(ValueError) as ctx_br3:
            DocumentManagerService.save_verified_invoice(doc_id, invoice, [item1, item2])
        self.assertIn("BR03", str(ctx_br3.exception))
        invoice.seller_tax_code = test_tax_code

        # Kiểm tra chặn BR04 nếu sai số học
        item1.line_total = Decimal("9999999.00")
        with self.assertRaises(ValueError) as ctx_br4:
            DocumentManagerService.save_verified_invoice(doc_id, invoice, [item1, item2])
        self.assertIn("BR04", str(ctx_br4.exception))
        item1.line_total = Decimal("1000000.00")

        # 3. Lưu chính thức (VERIFIED) qua Transaction
        new_inv_id = DocumentManagerService.save_verified_invoice(doc_id, invoice, [item1, item2])
        self.assertGreater(new_inv_id, 0)

        # Kiểm tra trạng thái document đã chuyển sang VERIFIED (BR02)
        doc_status = db_manager.execute_scalar("SELECT status FROM documents WHERE doc_id = ?", (doc_id,))
        self.assertEqual(doc_status, "VERIFIED")

        # Kiểm tra chặn BR05: Không cho lưu trùng lặp hóa đơn
        with self.assertRaises(ValueError) as ctx_br5:
            # Tạo doc mới nhưng trùng số hiệu và MST
            doc_id2 = DocumentManagerService.create_document_record(self.sample_img_path, admin_u.user_id)
            DocumentManagerService.save_verified_invoice(doc_id2, invoice, [item1, item2])
        self.assertIn("BR05", str(ctx_br5.exception))

        # 4. Tra cứu hóa đơn (UC09)
        results = DocumentManagerService.search_invoices(keyword=test_inv_num)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["invoice_number"], test_inv_num)

        # 5. Xem chi tiết (UC10)
        inv_d, items_d, doc_d = DocumentManagerService.get_invoice_detail(new_inv_id)
        self.assertIsNotNone(inv_d)
        self.assertEqual(len(items_d), 2)
        self.assertIsNotNone(doc_d)

        # 6. Xóa hóa đơn và kiểm tra ON DELETE CASCADE (BR06)
        del_res = DocumentManagerService.delete_invoice(new_inv_id)
        self.assertTrue(del_res)
        # Bảng invoice_items phải trống các dòng liên kết
        remaining_items = db_manager.execute_scalar(
            "SELECT COUNT(1) FROM invoice_items WHERE invoice_id = ?", (new_inv_id,)
        )
        self.assertEqual(remaining_items, 0)

        # Dọn dẹp tài liệu
        db_manager.execute_non_query("DELETE FROM documents WHERE doc_id IN (?, ?)", (doc_id, doc_id2))

    def test_04_report_service(self):
        """Kiểm thử thống kê KPI và xuất tệp Excel (ReportExportService - UC11)."""
        metrics = ReportExportService.get_summary_metrics()
        self.assertIn("total_count", metrics)
        self.assertIn("grand_total_amount", metrics)

        df = ReportExportService.get_invoice_report_data(report_type="Bảng kê tổng hợp hóa đơn")
        self.assertIsNotNone(df)

        # Kiểm thử xuất Excel nếu có dữ liệu hoặc tạo DataFrame mẫu
        import pandas as pd
        test_df = pd.DataFrame([
            {"STT": 1, "Ký hiệu": "1C23TAA", "Số hóa đơn": "00001", "Ngày lập": "2023-11-01",
             "Mã số thuế bên bán": "0101234567", "Đơn vị bán hàng": "Công ty Mẫu",
             "Tiền hàng chưa thuế": 1000000, "Thuế suất (%)": 10, "Tiền thuế GTGT": 100000, "Tổng tiền thanh toán": 1100000}
        ])
        excel_out = "tests_report_output.xlsx"
        ok, msg = ReportExportService.export_to_excel(test_df, excel_out, "BÁO CÁO THỬ NGHIỆM")
        self.assertTrue(ok, msg)
        self.assertTrue(os.path.exists(excel_out))
        if os.path.exists(excel_out):
            os.remove(excel_out)


if __name__ == "__main__":
    unittest.main()
