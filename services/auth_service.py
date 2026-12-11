"""
services/auth_service.py - Tầng Nghiệp vụ Xác thực và Phân quyền
Xử lý đăng nhập, băm mật khẩu SHA-256, đổi mật khẩu và quản lý phiên người dùng.
"""
import hashlib
from typing import Optional, Tuple
from database.db_manager import db_manager
from models.entities import User, UserSession


class AuthService:
    """Lớp nghiệp vụ xác thực người dùng và bảo mật phiên."""

    @staticmethod
    def hash_password(raw_password: str) -> str:
        """Băm mật khẩu bằng thuật toán SHA-256 tiêu chuẩn."""
        return hashlib.sha256(raw_password.encode("utf-8")).hexdigest()

    @classmethod
    def authenticate(cls, username: str, raw_password: str) -> Tuple[bool, Optional[User], str]:
        """
        Xác thực tài khoản người dùng từ thông tin đăng nhập (UC01, UC02).
        Trả về (thành_công, đối_tượng_User, thông_điệp).
        """
        if not username or not raw_password:
            return False, None, "Vui lòng nhập đầy đủ Tên đăng nhập và Mật khẩu."

        sql = """
            SELECT u.user_id, u.username, u.password_hash, u.full_name, u.email,
                   u.role_id, u.is_active, u.created_at, r.role_name
            FROM users u
            JOIN roles r ON u.role_id = r.role_id
            WHERE u.username = ?
        """
        rows = db_manager.execute_query(sql, (username.strip(),))
        if not rows:
            return False, None, "Tên đăng nhập hoặc mật khẩu không chính xác."

        row = rows[0]
        # Kiểm tra mật khẩu băm
        input_hash = cls.hash_password(raw_password.strip())
        if input_hash.lower() != str(row["password_hash"]).lower():
            return False, None, "Tên đăng nhập hoặc mật khẩu không chính xác."

        # Kiểm tra trạng thái kích hoạt tài khoản
        if not bool(row["is_active"]):
            return False, None, "Tài khoản của bạn đang bị khóa. Vui lòng liên hệ Quản trị viên."

        user = User(
            user_id=row["user_id"],
            username=row["username"],
            password_hash=row["password_hash"],
            full_name=row["full_name"],
            email=row["email"],
            role_id=row["role_id"],
            is_active=bool(row["is_active"]),
            created_at=row["created_at"],
            role_name=row["role_name"]
        )

        # Lưu vào UserSession tĩnh
        UserSession.set_user(user)
        return True, user, "Đăng nhập thành công."

    @classmethod
    def change_password(cls, user_id: int, old_password: str, new_password: str) -> Tuple[bool, str]:
        """
        Thực hiện đổi mật khẩu cá nhân cho người dùng hiện hành (UC03).
        """
        if not old_password or not new_password:
            return False, "Vui lòng nhập đầy đủ mật khẩu cũ và mật khẩu mới."

        if len(new_password) < 6:
            return False, "Mật khẩu mới phải có độ dài tối thiểu từ 6 ký tự."

        sql = "SELECT password_hash FROM users WHERE user_id = ?"
        current_hash = db_manager.execute_scalar(sql, (user_id,))
        if not current_hash:
            return False, "Người dùng không tồn tại."

        if cls.hash_password(old_password.strip()).lower() != str(current_hash).lower():
            return False, "Mật khẩu hiện tại không chính xác."

        new_hash = cls.hash_password(new_password.strip())
        update_sql = "UPDATE users SET password_hash = ? WHERE user_id = ?"
        db_manager.execute_non_query(update_sql, (new_hash, user_id))
        return True, "Đổi mật khẩu thành công."

    @classmethod
    def logout(cls) -> None:
        """Đăng xuất tài khoản và xóa sạch phiên làm việc hiện tại."""
        UserSession.clear()
