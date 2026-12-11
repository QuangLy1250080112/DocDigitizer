# TÀI LIỆU ĐỊNH HƯỚNG NGỮ CẢNH HỆ THỐNG: DocDigitizer
*(Single Source of Truth cho toàn bộ dự án Số hóa và Quản lý Tài liệu Doanh nghiệp)*

---

## 1. TỔNG QUAN & PHẠM VI ĐỒ ÁN
- **Tên đề tài:** Phần mềm Quản lý và Số hóa Tài liệu Doanh nghiệp tích hợp OCR (DocDigitizer).
- **Mục tiêu cốt lõi:** Tự động hóa tiếp nhận, tiền xử lý hình ảnh, nhận dạng ký tự quang học (OCR) và bóc tách thông tin có cấu trúc từ hóa đơn tài chính doanh nghiệp Việt Nam (hóa đơn GTGT, hóa đơn bán hàng định dạng JPG, PNG, PDF), lưu trữ đồng bộ vào CSDL SQL Server và hỗ trợ tra cứu, đối chiếu kiểm toán, kết xuất báo cáo Excel chuẩn kế toán.
- **4 Phân hệ chức năng cốt lõi:**
  1. Quản lý hệ thống và Tài khoản người dùng (Xác thực, phân quyền RBAC, đổi mật khẩu).
  2. Tiếp nhận và Tiền xử lý tài liệu (Nạp ảnh/PDF, tách trang PDF, xử lý ảnh số OpenCV: Grayscale, Denoise, Otsu, Deskew).
  3. Số hóa OCR và Bóc tách dữ liệu thông minh (Tesseract OCR vie+eng, Regex thông tin chung, Bounding Box phân tích bảng hàng hóa, kiểm duyệt song song Dual-pane).
  4. Quản lý kho chứng từ và Báo cáo tài chính (Tra cứu đa tiêu chí, đối chiếu ảnh gốc, xem chi tiết/cập nhật/xóa Master-Detail, thống kê KPI, xuất Excel định dạng kế toán).
- **Quy trình nghiệp vụ 6 bước khép kín:**
  `Tiếp nhận tài liệu (Ảnh/PDF)` $\rightarrow$ `Tiền xử lý ảnh OpenCV` $\rightarrow$ `Nhận dạng Tesseract OCR` $\rightarrow$ `Bóc tách dữ liệu (Regex + Bounding Box)` $\rightarrow$ `Kiểm duyệt song song (Dual-pane)` $\rightarrow$ `Lưu trữ đồng bộ CSDL SQL Server`.

---

## 2. NGĂN XẾP CÔNG NGHỆ & MÔI TRƯỜNG (TECH STACK LOCK)
- **Ngôn ngữ:** Python 3.10+ (Đang chạy trên môi trường máy tính cá nhân qua `venv`).
- **Giao diện Desktop (GUI):** PyQt6 (Tuân thủ mô hình Model/View, Signals/Slots, bố cục Dual-pane `QSplitter`, đa luồng `QThread`).
- **Thị giác máy tính (CV):** OpenCV (`opencv-python`) cho tiền xử lý ảnh 4 bước.
- **Nhận dạng ký tự (OCR Engine):** Tesseract OCR Engine v5.x nội bộ đặt tại `tesseract_env/tesseract.exe` với gói ngôn ngữ `vie.traineddata` + `eng.traineddata` trong `tesseract_env/tessdata/`.
- **Thư viện PDF:** PyMuPDF (`fitz`) phân tách trang với độ phân giải chuẩn 300 DPI.
- **Xử lý số liệu & Báo cáo:** Pandas + OpenPyXL kết xuất tệp `.xlsx` định dạng kế toán.
- **Cơ sở dữ liệu:** Microsoft SQL Server (`DocDigitizer`, collation `Vietnamese_CI_AS`, driver `pyodbc` tự phát hiện `ODBC Driver 17 for SQL Server` / `ODBC Driver 18 for SQL Server` với `TrustServerCertificate=yes`, tài khoản `sa`/`123`).
- **Bảo mật:** Mật khẩu băm chuẩn **SHA-256** (`hashlib.sha256`), truy vấn tham số hóa (`?`) chống SQL Injection.
- **Đóng gói phân phối:** Hỗ trợ định tuyến đường dẫn động qua `sys._MEIPASS` và `config.py` để sẵn sàng cho PyInstaller `--onedir --windowed`.

---

## 3. KIẾN TRÚC PHÂN TẦNG & BẢN ĐỒ THƯ MỤC (BCE ARCHITECTURE)
Dự án được tổ chức theo kiến trúc phân tầng chuẩn Boundary – Control – Entity:
- `models/` (Entity): Chứa `entities.py` khai báo các lớp đối tượng thực thể CSDL (`Role`, `User`, `Document`, `Invoice`, `InvoiceItem`) và `UserSession`.
- `database/` (DAO / Data Access): Chứa `db_manager.py` (`DatabaseManager`) quản lý kết nối `pyodbc`, thực thi truy vấn tham số hóa và Transaction; `init_schema.sql` lưu trữ DDL chuẩn SQL Server.
- `core_ocr/` (Vision & Extraction Control): Chứa `image_preprocessor.py` (`ImagePreprocessor`), `tesseract_wrapper.py` (`TesseractOCRWrapper`), `data_extractor.py` (`DataExtractor`).
- `services/` (Business Logic Control): Chứa `auth_service.py` (`AuthService`), `document_service.py` (`DocumentManagerService`), `report_service.py` (`ReportExportService`), `user_service.py` (`UserManagementService`).
- `ui/` (Boundary / Presentation): Các màn hình PyQt6 (`FrmDangNhap`, `FrmMain`, `FrmSoHoaTaiLieu`, `FrmQuanLyChungTu`, `FrmBaoCaoThongKe`, `FrmQuanLyUser`).
- `assets/`: Chứa `style.qss` (toàn cục) và `assets/icons/` (bộ icon vector SVG chuyên nghiệp).
- `storage/`: `storage/raw/` (lưu ảnh chứng từ gốc), `storage/processed/` (lưu ảnh đã qua tiền xử lý).
- `tesseract_env/`: Chứa bộ thực thi `tesseract.exe` và thư mục `tessdata/`.
- **Nguyên tắc bất di bất dịch:** Tầng `ui/` tuyệt đối không gọi trực tiếp SQL; tác vụ nặng (OpenCV, Tesseract OCR) bắt buộc chạy qua luồng nền `QThread` kèm thanh tiến độ `QProgressBar`.

---

## 4. LƯỢC ĐỒ CƠ SỞ DỮ LIỆU & QUY TẮC TOÀN VẸN (SQL SERVER `DocDigitizer`)
Hệ thống sử dụng 5 bảng quan hệ chuẩn 3NF:
1. `roles`: `role_id` (PK, Identity), `role_name` (UNIQUE), `description`.
2. `users`: `user_id` (PK, Identity), `username` (UNIQUE), `password_hash`, `full_name`, `email` (UNIQUE), `role_id` (FK `roles`), `is_active`, `created_at`.
3. `documents`: `doc_id` (PK, Identity), `file_name`, `file_path`, `processed_path`, `file_type`, `status` (CHECK `UPLOADED`, `PREPROCESSED`, `OCR_EXTRACTED`, `VERIFIED`), `raw_ocr_text`, `uploaded_by` (FK `users`), `uploaded_at`.
4. `invoices`: `invoice_id` (PK, Identity), `doc_id` (FK `documents`, UNIQUE), `invoice_number`, `invoice_symbol`, `invoice_date`, `seller_tax_code`, `seller_name`, `seller_address`, `buyer_tax_code`, `buyer_name`, `sub_total`, `vat_rate`, `vat_amount`, `total_amount`, `verified_by` (FK `users`), `verified_at`. Ràng buộc `ABS(total_amount - (sub_total + vat_amount)) <= 1.00`.
5. `invoice_items`: `item_id` (PK, Identity), `invoice_id` (FK `invoices` ON DELETE CASCADE), `line_no`, `item_name`, `unit`, `quantity`, `unit_price`, `line_total`. Ràng buộc `ABS(line_total - ROUND(quantity * unit_price, 2)) <= 1.00`.

---

## 5. QUY CHUẨN ĐỊNH DANH & GIAO DIỆN (NAMING & UI CONVENTIONS)
- **Cấm tuyệt đối:** Không dùng biểu tượng cảm xúc (emoji Unicode) như 📄, 🔍, 💾, ✅, ❌ trong bất kỳ thành phần giao diện, nút bấm hay thông báo nào. Mọi biểu tượng đều dùng vector SVG trong `assets/icons/` qua `QIcon`.
- **Phong cách giao diện:** Enterprise Desktop (MISA / SAP / Microsoft Fluent), Segoe UI 10pt, màu chủ đạo Navy `#0F172A` / `#1E293B`, màu nhấn `#1D4ED8` / `#2563EB`, nền `#F1F5F9`, card trắng `#FFFFFF` viền `#CBD5E1`.
- **Bố cục nâng cao:**
  - Thanh Sidebar điều hướng (`pnlSidebar`) đặt bên tay phải của cửa sổ `FrmMain`.
  - Thanh User ở đáy Sidebar (`btnUserBar`): Hiển thị icon User bên trái và tên đăng nhập, khi nhấn sẽ mở menu dropdown hướng lên trên (`popupUserMenu`) chứa 2 nút: "Đổi mật khẩu" (`btnChangePassword`) và "Đăng xuất" (`btnLogout`).
  - Thanh công cụ `FrmSoHoaTaiLieu`: Nút "Chọn tệp tài liệu" (`btnSelectFile`) chuyển sang bên tay phải cạnh "Lưu Hóa Đơn".
  - Khung xem tài liệu `InteractiveDocumentView`: Mặc định zoom toàn cảnh trang đầu tiên, hỗ trợ cuộn chuột (Scroll Up: Zoom In, Scroll Down: Zoom Out) có giới hạn chặn thu nhỏ quá mức, kéo chuột trái (Hand Drag) để Pan tài liệu mượt mà.
  - Hiển thị tài liệu PDF nhiều trang: Các trang sau tự động xếp dọc bên dưới trang trước có đường phân tách, hỗ trợ nhảy nhanh đến từng trang qua `cboPdfPages` (sửa màu sắc tương phản cao, nền trắng chữ đen).
  - Nút "Tiền xử lý ảnh" (`btnPreprocess`): Khóa màu xám khi nhấn ("Đang xử lý..."), xong chuyển thành ("Đã tiền xử lý ảnh") và duy trì khóa xám.
  - Các nút phóng to (+), thu nhỏ (-), xoay ("Xoay 90°"): Tối ưu kích thước và padding, hiển thị rõ ràng không bị che khuất.
  - Ô "Tiền thuế GTGT" (`txtVatAmount`) và "Tổng cộng thanh toán" (`txtTotalAmount`): Khóa xám (Read-Only), tự động tính toán từ Tiền hàng chưa thuế và Thuế suất.
  - Bỏ hiển thị góc xoay: Thanh tiến độ chỉ hiển thị "Tiền xử lý hoàn tất!".
- **Bảng ánh xạ màn hình & Control Names:**
  - `FrmDangNhap`: `lblTitle`, `txtUsername`, `txtPassword`, `chkShowPassword`, `lblErrorMessage`, `btnLogin`, `btnExit`.
  - `FrmMain`: `pnlSidebar`, `lblAppLogo`, `btnNavDigitize`, `btnNavDocuments`, `btnNavReports`, `btnNavUsers`, `btnChangePassword`, `btnLogout`, `stackedMainContent`, `statusBar`.
  - `FrmSoHoaTaiLieu`: `btnSelectFile`, `cboPdfPages`, `btnPreprocess`, `btnRunOCR`, `progressBarOCR`, `splitterDualPane`, `graphicsViewImage`, `btnZoomIn`, `btnZoomOut`, `btnRotate`, `txtSellerTaxCode`, `txtSellerName`, `txtInvoiceNumber`, `txtInvoiceSymbol`, `dateInvoice`, `tblInvoiceItems`, `btnAddItemRow`, `btnDeleteItemRow`, `txtSubTotal`, `txtVatAmount`, `txtTotalAmount`, `btnSaveInvoice`.
  - `FrmQuanLyChungTu`: `txtSearchKeyword`, `txtFilterTaxCode`, `dateFilterFrom`, `dateFilterTo`, `btnSearchInvoices`, `btnResetFilter`, `tblInvoicesMaster`, `tblItemsDetail`, `lblOriginalDocPreview`, `btnUpdateInvoice`, `btnDeleteInvoice`.
  - `FrmBaoCaoThongKe`: `dateReportFrom`, `dateReportTo`, `cboReportType`, `btnRunReport`, `lblTotalInvoiceCount`, `lblTotalSubAmount`, `lblTotalVatAmount`, `lblGrandTotalAmount`, `tblReportData`, `btnExportExcel`.
  - `FrmQuanLyUser`: `txtSearchUser`, `cboFilterRole`, `txtUsername`, `txtUserPassword`, `txtFullName`, `txtEmail`, `cboUserRole`, `chkIsActive`, `btnAddUser`, `btnUpdateUser`, `btnDeleteUser`, `btnClearUserForm`, `tblUsers`.

---

## 6. DANH SÁCH 8 QUY TẮC NGHIỆP VỤ BẮT BUỘC (BR01 – BR08)
- **BR01:** Tiếp nhận tệp `.jpg`, `.jpeg`, `.png`, `.pdf` $\le 20$ MB. Tệp PDF tự động phân tách trang ảnh 300 DPI.
- **BR02:** Mọi dữ liệu sau OCR đều ở trạng thái tạm thời `OCR_EXTRACTED` và bắt buộc qua kiểm duyệt xác nhận của người dùng trước khi ghi chính thức `VERIFIED` vào CSDL.
- **BR03:** Mã số thuế bên bán bắt buộc đúng định dạng 10 chữ số (doanh nghiệp) hoặc 13 chữ số `XXXXXXXXXX-XXX` (chi nhánh).
- **BR04:** Toàn vẹn số học: $|line\_total - round(quantity \times unit\_price, 2)| \le 1.00$ và $|total\_amount - (sub\_total + vat\_amount)| \le 1.00$.
- **BR05:** Quan hệ 1-1 giữa Document và Invoice; kiểm tra trùng lặp bộ ba `(seller_tax_code, invoice_number, invoice_symbol)`.
- **BR06:** Toàn vẹn Master-Detail: Khi xóa Invoice, các dòng `invoice_items` tự động xóa dây chuyền (`ON DELETE CASCADE`).
- **BR07:** Bắt buộc lưu vết an toàn tệp ảnh chứng từ gốc trong `storage/raw/` và lưu đường dẫn `file_path`.
- **BR08:** Phân quyền RBAC (ADMIN / USER). Quản trị viên tuyệt đối không được tự xóa hoặc tự khóa chính tài khoản đang đăng nhập.

---

## 7. RANH GIỚI GIỚI HẠN (OUT-OF-SCOPE)
- Không chuyển đổi sang ứng dụng Web/Mobile; duy trì ứng dụng Windows Desktop PyQt6.
- Không tích hợp mô hình Deep Learning nặng (LayoutLM, PaddleOCR, YOLO, Donut) trong phạm vi hiện tại; dùng Tesseract OCR v5.x Bi-LSTM kết hợp Regex và Bounding Box phân tích hình học.
- Không nhận dạng chữ viết tay (HTR) trên tài liệu; tập trung vào hóa đơn in vi tính có cấu trúc.
- Không tự ý thay đổi cấu trúc 5 bảng CSDL đã chốt.

---

## 9. TRẠNG THÁI HIỆN TẠI & KẾT QUẢ KIỂM THỬ (TEST SUITE STATUS)
- **Bộ kiểm thử tự động (Unit Tests):** Đạt 100% (18/18 tests PASS).
  - `test_db_and_models.py`: 5/5 PASS (Kết nối SQL Server, tính toán thực thể, UserSession).
  - `test_ocr_modules.py`: 3/3 PASS (OpenCV pipeline 4 bước, Tesseract OCR vie+eng, Regex & BBox data extractor ưu tiên đơn vị mua hàng).
  - `test_services.py`: 4/4 PASS (AuthService, UserManagementService BR08, DocumentManagerService BR02-05 Transaction, ReportExportService UC11).
  - `test_ui_forms.py`: 6/6 PASS (Khởi tạo toàn bộ 6 màn hình PyQt6, phân quyền RBAC FrmMain, kiểm tra vị trí Sidebar bên phải, kiểm tra tính toán động FrmSoHoaTaiLieu, kiểm tra khóa ô thuế và tổng tiền).
- **Môi trường & Giao diện đã nâng cấp:**
  - Sidebar điều hướng chuyển sang bên tay phải màn hình chính `FrmMain`.
  - Khung xem chứng từ hỗ trợ đầy đủ thao tác chuột: cuộn lên/xuống để zoom in/out kèm chặn ngưỡng thu nhỏ, nhấn giữ chuột để kéo/pan tài liệu, hỗ trợ file PDF nhiều trang xếp dọc liên tục có đường phân cách.
  - Dropdown chọn trang PDF và popup lịch `QCalendarWidget` được chuẩn hóa giao diện nền trắng, chữ đậm rõ nét, không bị tối màu.
  - Nút "Chọn tệp tài liệu" chuyển sang bên tay phải thanh công cụ; icon vector trắng tương phản cao.
  - Nút "Tiền xử lý ảnh" đổi màu xám và khóa trạng thái tương tác ("Đang xử lý..." $\rightarrow$ "Đã tiền xử lý ảnh"); loại bỏ chuỗi góc xoay trên thanh tiến độ.
  - Các nút phóng to (+), thu nhỏ (-), xoay ("Xoay 90°") hiển thị đầy đủ, không bị xén chữ.
  - Các ô "Tiền thuế GTGT" và "Tổng cộng thanh toán" được khóa xám (Read-Only) và tự động tính chuẩn xác từ Tiền hàng chưa thuế và Thuế suất.

