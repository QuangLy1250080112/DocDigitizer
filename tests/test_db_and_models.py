"""
tests/test_db_and_models.py - Kiểm thử tự động cho config, entities và db_manager
"""
import unittest
from decimal import Decimal
from datetime import date
import config
from database.db_manager import db_manager
from models.entities import Role, User, Document, Invoice, InvoiceItem, UserSession


class TestConfigAndModels(unittest.TestCase):
    def test_config_paths(self):
        """Kiểm tra sự tồn tại của các đường dẫn cấu hình."""
        self.assertTrue(bool(config.BASE_DIR))
        self.assertTrue(bool(config.STORAGE_RAW_DIR))
        self.assertTrue(bool(config.STORAGE_PROCESSED_DIR))
        self.assertTrue(bool(config.ICONS_DIR))
        self.assertTrue(bool(config.TESSERACT_EXE))

    def test_database_connection(self):
        """Kiểm tra kết nối tới cơ sở dữ liệu SQL Server DocDigitizer."""
        success, msg = db_manager.test_connection()
        self.assertTrue(success, f"Lỗi kết nối DB: {msg}")

    def test_query_roles_and_users(self):
        """Kiểm tra truy vấn bảng roles và users."""
        roles = db_manager.execute_query("SELECT role_id, role_name FROM roles ORDER BY role_id")
        self.assertGreaterEqual(len(roles), 2)
        role_names = [r["role_name"] for r in roles]
        self.assertIn("ADMIN", role_names)
        self.assertIn("USER", role_names)

        users = db_manager.execute_query("SELECT username, role_id FROM users")
        usernames = [u["username"] for u in users]
        self.assertIn("admin", usernames)
        self.assertIn("ketoan01", usernames)

    def test_invoice_and_item_calculations(self):
        """Kiểm tra các phép tính tiền trên Invoice và InvoiceItem tuân thủ BR04."""
        item1 = InvoiceItem(line_no=1, item_name="Bút bi Thiên Long", unit="Cây",
                            quantity=Decimal("10.000"), unit_price=Decimal("5000.00"))
        item1.calculate_line_total()
        self.assertEqual(item1.line_total, Decimal("50000.00"))

        item2 = InvoiceItem(line_no=2, item_name="Giấy A4 Double A", unit="Ram",
                            quantity=Decimal("2.000"), unit_price=Decimal("75000.00"))
        item2.calculate_line_total()
        self.assertEqual(item2.line_total, Decimal("150000.00"))

        inv = Invoice(
            doc_id=1,
            invoice_number="00001234",
            seller_tax_code="0101234567",
            seller_name="Công ty TNHH Văn Phòng Phẩm",
            items=[item1, item2],
            vat_rate=Decimal("10.00")
        )
        inv.calculate_totals()
        self.assertEqual(inv.sub_total, Decimal("200000.00"))
        self.assertEqual(inv.vat_amount, Decimal("20000.00"))
        self.assertEqual(inv.total_amount, Decimal("220000.00"))

    def test_user_session(self):
        """Kiểm tra lớp tĩnh UserSession."""
        UserSession.clear()
        self.assertFalse(UserSession.is_authenticated())
        self.assertFalse(UserSession.is_admin())

        admin_user = User(user_id=1, username="admin", full_name="Admin", email="admin@test.com", role_id=1, role_name="ADMIN")
        UserSession.set_user(admin_user)
        self.assertTrue(UserSession.is_authenticated())
        self.assertTrue(UserSession.is_admin())

        normal_user = User(user_id=2, username="ketoan01", full_name="Kế toán", email="kt@test.com", role_id=2, role_name="USER")
        UserSession.set_user(normal_user)
        self.assertTrue(UserSession.is_authenticated())
        self.assertFalse(UserSession.is_admin())
        UserSession.clear()


if __name__ == "__main__":
    unittest.main()
