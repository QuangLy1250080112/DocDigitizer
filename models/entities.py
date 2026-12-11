"""
models/entities.py - Tầng Entity
Định nghĩa các lớp dữ liệu thực thể ánh xạ 5 bảng CSDL và lớp quản lý phiên UserSession.
"""
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Optional, List


@dataclass
class Role:
    """Thực thể vai trò phân quyền (Bảng roles)."""
    role_id: Optional[int] = None
    role_name: str = ""
    description: Optional[str] = None


@dataclass
class User:
    """Thực thể tài khoản người dùng (Bảng users)."""
    user_id: Optional[int] = None
    username: str = ""
    password_hash: str = ""
    full_name: str = ""
    email: str = ""
    role_id: int = 2
    is_active: bool = True
    created_at: Optional[datetime] = None
    role_name: Optional[str] = None


@dataclass
class Document:
    """Thực thể tệp tài liệu và vòng đời số hóa (Bảng documents)."""
    doc_id: Optional[int] = None
    file_name: str = ""
    file_path: str = ""
    processed_path: Optional[str] = None
    file_type: str = "JPG"  # 'JPG', 'PNG', 'PDF'
    status: str = "UPLOADED"  # 'UPLOADED', 'PREPROCESSED', 'OCR_EXTRACTED', 'VERIFIED'
    raw_ocr_text: Optional[str] = None
    uploaded_by: int = 1
    uploaded_at: Optional[datetime] = None


@dataclass
class InvoiceItem:
    """Thực thể chi tiết danh mục hàng hóa / dịch vụ (Bảng invoice_items - Detail)."""
    item_id: Optional[int] = None
    invoice_id: Optional[int] = None
    line_no: int = 1
    item_name: str = ""
    unit: Optional[str] = None
    quantity: Decimal = Decimal("1.000")
    unit_price: Decimal = Decimal("0.00")
    line_total: Decimal = Decimal("0.00")

    def calculate_line_total(self) -> Decimal:
        """Tính thành tiền dòng: line_total = ROUND(quantity * unit_price, 2)."""
        self.line_total = round(Decimal(str(self.quantity)) * Decimal(str(self.unit_price)), 2)
        return self.line_total


@dataclass
class Invoice:
    """Thực thể thông tin tổng quát hóa đơn (Bảng invoices - Master)."""
    invoice_id: Optional[int] = None
    doc_id: int = 0
    invoice_number: str = ""
    invoice_symbol: Optional[str] = None
    invoice_date: date = field(default_factory=date.today)
    seller_tax_code: str = ""
    seller_name: str = ""
    seller_address: Optional[str] = None
    buyer_tax_code: Optional[str] = None
    buyer_name: Optional[str] = None
    sub_total: Decimal = Decimal("0.00")
    vat_rate: Decimal = Decimal("0.00")
    vat_amount: Decimal = Decimal("0.00")
    total_amount: Decimal = Decimal("0.00")
    verified_by: int = 1
    verified_at: Optional[datetime] = None
    items: List[InvoiceItem] = field(default_factory=list)

    def calculate_totals(self) -> None:
        """Tự động tính toán tổng tiền hàng, tiền thuế và tổng tiền thanh toán."""
        if self.items:
            self.sub_total = sum(Decimal(str(item.line_total)) for item in self.items)
        if self.vat_rate > 0 and self.vat_amount == 0:
            self.vat_amount = round(self.sub_total * (self.vat_rate / Decimal("100")), 2)
        self.total_amount = round(self.sub_total + self.vat_amount, 2)


class UserSession:
    """Lớp lưu trữ thông tin phiên làm việc của người dùng hiện hành."""
    _current_user: Optional[User] = None

    @classmethod
    def set_user(cls, user: User) -> None:
        """Ghi nhận người dùng đăng nhập vào phiên."""
        cls._current_user = user

    @classmethod
    def get_user(cls) -> Optional[User]:
        """Lấy thông tin người dùng hiện hành."""
        return cls._current_user

    @classmethod
    def is_authenticated(cls) -> bool:
        """Kiểm tra xem đã có người dùng đăng nhập hợp lệ hay chưa."""
        return cls._current_user is not None

    @classmethod
    def is_admin(cls) -> bool:
        """Kiểm tra người dùng hiện hành có vai trò Quản trị viên (ADMIN) không."""
        if not cls._current_user:
            return False
        if cls._current_user.role_name:
            return cls._current_user.role_name.upper() == "ADMIN"
        return cls._current_user.role_id == 1

    @classmethod
    def clear(cls) -> None:
        """Hủy phiên làm việc khi đăng xuất."""
        cls._current_user = None
