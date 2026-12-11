"""
config.py - Cấu hình hệ thống DocDigitizer
Quản lý đường dẫn động, kết nối cơ sở dữ liệu SQL Server, và cấu hình Tesseract OCR.
"""
import os
import sys
import tempfile
from typing import Optional
import pyodbc

# 1. Định tuyến đường dẫn động (Hỗ trợ cả môi trường Dev và PyInstaller Frozen)
if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
    BASE_DIR = sys._MEIPASS
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Cấu hình thư mục Temp an toàn (tránh lỗi Illegal byte sequence khi đường dẫn user chứa ký tự có dấu)
SAFE_TEMP_DIR = r"C:\Temp\docdigitizer"
try:
    os.makedirs(SAFE_TEMP_DIR, exist_ok=True)
    os.environ["TMP"] = SAFE_TEMP_DIR
    os.environ["TEMP"] = SAFE_TEMP_DIR
    tempfile.tempdir = SAFE_TEMP_DIR
except Exception:
    pass

# 2. Cấu hình Cơ sở dữ liệu SQL Server
DB_SERVER = os.environ.get("DB_SERVER", "localhost")
DB_NAME = os.environ.get("DB_NAME", "DocDigitizer")
DB_USER = os.environ.get("DB_USER", "sa")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "123")
DB_PORT = os.environ.get("DB_PORT", "1433")

def detect_odbc_driver() -> str:
    """Tự động phát hiện driver ODBC cho SQL Server khả dụng trên máy trạm."""
    available_drivers = pyodbc.drivers()
    preferred_drivers = [
        "ODBC Driver 18 for SQL Server",
        "ODBC Driver 17 for SQL Server",
        "SQL Server Native Client 11.0",
        "SQL Server Native Client RDA 11.0",
        "SQL Server"
    ]
    for driver in preferred_drivers:
        if driver in available_drivers:
            return driver
    for driver in available_drivers:
        if "sql server" in driver.lower():
            return driver
    return "ODBC Driver 17 for SQL Server"

ODBC_DRIVER = detect_odbc_driver()

def get_connection_string() -> str:
    """Xây dựng chuỗi kết nối pyodbc hoàn chỉnh."""
    driver = detect_odbc_driver()
    conn_str = (
        f"DRIVER={{{driver}}};"
        f"SERVER={DB_SERVER};"
        f"DATABASE={DB_NAME};"
        f"UID={DB_USER};"
        f"PWD={DB_PASSWORD};"
        f"TrustServerCertificate=yes;"
    )
    return conn_str

# 3. Cấu hình Tesseract OCR Engine nội bộ
TESSERACT_DIR = os.path.join(BASE_DIR, "tesseract_env")
# Sử dụng relative path nếu cùng thư mục làm việc để an toàn mã hóa đường dẫn trên Windows
if os.path.exists(os.path.join("tesseract_env", "tesseract.exe")):
    TESSERACT_EXE = os.path.join("tesseract_env", "tesseract.exe")
    TESSDATA_PREFIX = os.path.join("tesseract_env", "tessdata")
else:
    TESSERACT_EXE = os.path.join(TESSERACT_DIR, "tesseract.exe")
    TESSDATA_PREFIX = os.path.join(TESSERACT_DIR, "tessdata")

os.environ["TESSDATA_PREFIX"] = TESSDATA_PREFIX

# 4. Cấu hình Thư mục lưu trữ tệp (Storage)
STORAGE_DIR = os.path.join(BASE_DIR, "storage")
STORAGE_RAW_DIR = os.path.join(STORAGE_DIR, "raw")
STORAGE_PROCESSED_DIR = os.path.join(STORAGE_DIR, "processed")

os.makedirs(STORAGE_RAW_DIR, exist_ok=True)
os.makedirs(STORAGE_PROCESSED_DIR, exist_ok=True)

# 5. Cấu hình Tài nguyên giao diện (Assets & Icons)
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
ICONS_DIR = os.path.join(ASSETS_DIR, "icons")
STYLE_QSS_PATH = os.path.join(ASSETS_DIR, "style.qss")

os.makedirs(ICONS_DIR, exist_ok=True)

# 6. Các hằng số quy tắc nghiệp vụ (BR)
MAX_FILE_SIZE_MB = 20  # BR01
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf"}  # BR01
CURRENCY_ROUND_TOLERANCE = 1.00  # BR04
