"""
services/user_service.py - Tầng Nghiệp vụ Quản lý Tài khoản Người dùng
Thực hiện các thao tác CRUD người dùng, phân quyền vai trò và chốt chặn BR08.
"""
from typing import List, Dict, Any, Optional, Tuple
from database.db_manager import db_manager
from models.entities import UserSession
from services.auth_service import AuthService


class UserManagementService:
    """Lớp nghiệp vụ quản trị người dùng và phân quyền hệ thống (UC12)."""

    @classmethod
    def get_all_users(
        cls,
        keyword: Optional[str] = None,
        role_id: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Lấy danh sách người dùng kết hợp vai trò và bộ lọc tra cứu."""
        sql = """
            SELECT u.user_id, u.username, u.full_name, u.email,
                   u.role_id, r.role_name, u.is_active, u.created_at
            FROM users u
            JOIN roles r ON u.role_id = r.role_id
            WHERE 1=1
        """
        params = []
        if keyword and keyword.strip():
            kw = f"%{keyword.strip()}%"
            sql += " AND (u.username LIKE ? OR u.full_name LIKE ? OR u.email LIKE ?)"
            params.extend([kw, kw, kw])

        if role_id:
            sql += " AND u.role_id = ?"
            params.append(role_id)

        sql += " ORDER BY u.user_id ASC"
        return db_manager.execute_query(sql, tuple(params) if params else None)

    @classmethod
    def get_roles(cls) -> List[Dict[str, Any]]:
        """Lấy danh mục các vai trò trong hệ thống."""
        return db_manager.execute_query("SELECT role_id, role_name, description FROM roles ORDER BY role_id")

    @classmethod
    def create_user(
        cls,
        username: str,
        password: str,
        full_name: str,
        email: str,
        role_id: int,
        is_active: bool = True
    ) -> Tuple[bool, str]:
        """Tạo mới tài khoản người dùng với mật khẩu băm SHA-256."""
        if not username or not password or not full_name or not email:
            return False, "Vui lòng nhập đầy đủ tất cả các trường bắt buộc."

        u_clean = username.strip()
        e_clean = email.strip()

        # Kiểm tra trùng lặp username
        existing_u = db_manager.execute_scalar("SELECT COUNT(1) FROM users WHERE username = ?", (u_clean,))
        if existing_u and existing_u > 0:
            return False, f"Tên đăng nhập '{u_clean}' đã được sử dụng."

        # Kiểm tra trùng lặp email
        existing_e = db_manager.execute_scalar("SELECT COUNT(1) FROM users WHERE email = ?", (e_clean,))
        if existing_e and existing_e > 0:
            return False, f"Địa chỉ email '{e_clean}' đã được sử dụng."

        pw_hash = AuthService.hash_password(password.strip())
        sql = """
            INSERT INTO users (username, password_hash, full_name, email, role_id, is_active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """
        db_manager.execute_non_query(sql, (u_clean, pw_hash, full_name.strip(), e_clean, role_id, 1 if is_active else 0))
        return True, f"Thêm người dùng '{u_clean}' thành công."

    @classmethod
    def update_user(
        cls,
        user_id: int,
        full_name: str,
        email: str,
        role_id: int,
        is_active: bool,
        new_password: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Cập nhật thông tin người dùng.
        Chặn vi phạm quy tắc BR08: Admin không được tự khóa tài khoản hoặc tự hạ quyền của chính mình.
        """
        current_user = UserSession.get_user()
        if current_user and current_user.user_id == user_id:
            if not is_active:
                return False, "Quy tắc BR08: Quản trị viên không được phép tự khóa tài khoản của chính mình."
            if role_id != current_user.role_id:
                return False, "Quy tắc BR08: Quản trị viên không được phép tự thay đổi vai trò của chính mình."

        e_clean = email.strip()
        # Kiểm tra trùng lặp email với tài khoản khác
        dup_email = db_manager.execute_scalar(
            "SELECT COUNT(1) FROM users WHERE email = ? AND user_id != ?",
            (e_clean, user_id)
        )
        if dup_email and dup_email > 0:
            return False, f"Địa chỉ email '{e_clean}' đã thuộc về tài khoản khác."

        if new_password and new_password.strip():
            pw_hash = AuthService.hash_password(new_password.strip())
            sql = """
                UPDATE users
                SET full_name = ?, email = ?, role_id = ?, is_active = ?, password_hash = ?
                WHERE user_id = ?
            """
            db_manager.execute_non_query(sql, (full_name.strip(), e_clean, role_id, 1 if is_active else 0, pw_hash, user_id))
        else:
            sql = """
                UPDATE users
                SET full_name = ?, email = ?, role_id = ?, is_active = ?
                WHERE user_id = ?
            """
            db_manager.execute_non_query(sql, (full_name.strip(), e_clean, role_id, 1 if is_active else 0, user_id))

        return True, "Cập nhật thông tin người dùng thành công."

    @classmethod
    def delete_user(cls, user_id: int) -> Tuple[bool, str]:
        """
        Xóa tài khoản người dùng khỏi hệ thống.
        Chặn vi phạm BR08: Admin không được tự xóa chính mình.
        """
        current_user = UserSession.get_user()
        if current_user and current_user.user_id == user_id:
            return False, "Quy tắc BR08: Quản trị viên không được phép tự xóa tài khoản của chính mình."

        # Kiểm tra xem user đã từng tải lên tài liệu hay kiểm duyệt hóa đơn chưa
        doc_count = db_manager.execute_scalar("SELECT COUNT(1) FROM documents WHERE uploaded_by = ?", (user_id,))
        inv_count = db_manager.execute_scalar("SELECT COUNT(1) FROM invoices WHERE verified_by = ?", (user_id,))

        if (doc_count and doc_count > 0) or (inv_count and inv_count > 0):
            return False, "Không thể xóa người dùng này vì đã có dữ liệu chứng từ liên kết. Hãy khóa tài khoản (Inactive) thay vì xóa."

        sql = "DELETE FROM users WHERE user_id = ?"
        db_manager.execute_non_query(sql, (user_id,))
        return True, "Xóa tài khoản người dùng thành công."
