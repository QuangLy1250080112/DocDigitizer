"""
database/db_manager.py - Tầng Data Access Object (DAO)
Quản lý kết nối pyodbc đến SQL Server, hỗ trợ truy vấn tham số hóa và giao dịch Transaction.
"""
import pyodbc
from typing import Any, Dict, List, Optional, Tuple
from contextlib import contextmanager
import config


class DatabaseManager:
    """Lớp quản lý kết nối và thao tác với Microsoft SQL Server."""

    def __init__(self, connection_string: Optional[str] = None):
        self.conn_str = connection_string or config.get_connection_string()

    def get_connection(self, autocommit: bool = False) -> pyodbc.Connection:
        """Khởi tạo và trả về một kết nối pyodbc mới."""
        try:
            conn = pyodbc.connect(self.conn_str, autocommit=autocommit)
            return conn
        except Exception as ex:
            raise ConnectionError(f"Không thể kết nối đến SQL Server ({config.DB_SERVER}): {ex}") from ex

    def test_connection(self) -> Tuple[bool, str]:
        """Kiểm tra tính khả dụng của kết nối SQL Server."""
        try:
            with self.get_connection(autocommit=True) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1")
                res = cursor.fetchone()
                if res and res[0] == 1:
                    return True, "Kết nối cơ sở dữ liệu SQL Server thành công."
                return False, "Phản hồi bất thường từ máy chủ cơ sở dữ liệu."
        except Exception as ex:
            return False, f"Lỗi kết nối CSDL: {str(ex)}"

    @contextmanager
    def transaction(self):
        """
        Context manager quản lý giao dịch nguyên tử (ACID Transaction).
        Tự động COMMIT khi không có lỗi, ROLLBACK khi có ngoại lệ, và giải phóng kết nối.
        """
        conn = self.get_connection(autocommit=False)
        cursor = conn.cursor()
        try:
            yield cursor
            conn.commit()
        except Exception as ex:
            conn.rollback()
            raise ex
        finally:
            cursor.close()
            conn.close()

    def execute_query(self, sql: str, params: Optional[Tuple[Any, ...]] = None) -> List[Dict[str, Any]]:
        """
        Thực thi truy vấn SELECT tham số hóa, trả về danh sách các bản ghi dạng Dictionary.
        """
        conn = self.get_connection(autocommit=True)
        cursor = conn.cursor()
        try:
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)

            columns = [column[0] for column in cursor.description]
            results = []
            for row in cursor.fetchall():
                results.append(dict(zip(columns, row)))
            return results
        finally:
            cursor.close()
            conn.close()

    def execute_non_query(self, sql: str, params: Optional[Tuple[Any, ...]] = None) -> int:
        """
        Thực thi câu lệnh INSERT, UPDATE, DELETE tham số hóa. Trả về số dòng bị ảnh hưởng.
        """
        with self.transaction() as cursor:
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)
            return cursor.rowcount

    def execute_scalar(self, sql: str, params: Optional[Tuple[Any, ...]] = None) -> Any:
        """
        Thực thi truy vấn trả về một giá trị đơn (dòng đầu, cột đầu).
        """
        conn = self.get_connection(autocommit=True)
        cursor = conn.cursor()
        try:
            if params:
                cursor.execute(sql, params)
            else:
                cursor.execute(sql)
            row = cursor.fetchone()
            return row[0] if row else None
        finally:
            cursor.close()
            conn.close()


# Đối tượng dùng chung toàn hệ thống
db_manager = DatabaseManager()
