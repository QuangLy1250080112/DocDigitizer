-- ============================================================================
-- Hệ thống: Phần mềm Quản lý và Số hóa Tài liệu Doanh nghiệp tích hợp OCR (DocDigitizer)
-- Cơ sở dữ liệu: Microsoft SQL Server (Collation Vietnamese_CI_AS)
-- Script khởi tạo lược đồ 5 bảng dữ liệu chuẩn Master-Detail (3NF)
-- ============================================================================

-- 1. Bảng quản lý vai trò phân quyền (roles)
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'roles')
BEGIN
    CREATE TABLE roles (
        role_id INT IDENTITY(1,1) PRIMARY KEY,
        role_name VARCHAR(50) NOT NULL UNIQUE,
        description NVARCHAR(255) NULL
    );
END;

-- 2. Bảng quản lý tài khoản người dùng (users)
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'users')
BEGIN
    CREATE TABLE users (
        user_id INT IDENTITY(1,1) PRIMARY KEY,
        username VARCHAR(50) NOT NULL UNIQUE,
        password_hash VARCHAR(255) NOT NULL,
        full_name NVARCHAR(100) NOT NULL,
        email VARCHAR(100) NOT NULL UNIQUE,
        role_id INT NOT NULL,
        is_active BIT NOT NULL DEFAULT 1,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_users_role FOREIGN KEY (role_id)
            REFERENCES roles(role_id) ON DELETE NO ACTION
    );
END;

-- 3. Bảng quản lý tệp tài liệu gốc và vòng đời số hóa (documents)
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'documents')
BEGIN
    CREATE TABLE documents (
        doc_id INT IDENTITY(1,1) PRIMARY KEY,
        file_name NVARCHAR(255) NOT NULL,
        file_path NVARCHAR(500) NOT NULL,
        processed_path NVARCHAR(500) NULL,
        file_type VARCHAR(20) NOT NULL CHECK (file_type IN ('JPG', 'PNG', 'PDF')),
        status VARCHAR(30) NOT NULL DEFAULT 'UPLOADED'
            CHECK (status IN ('UPLOADED', 'PREPROCESSED', 'OCR_EXTRACTED', 'VERIFIED')),
        raw_ocr_text NVARCHAR(MAX) NULL,
        uploaded_by INT NOT NULL,
        uploaded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_documents_user FOREIGN KEY (uploaded_by)
            REFERENCES users(user_id) ON DELETE NO ACTION
    );
END;

-- 4. Bảng thông tin tổng quát hóa đơn - Master (invoices)
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'invoices')
BEGIN
    CREATE TABLE invoices (
        invoice_id INT IDENTITY(1,1) PRIMARY KEY,
        doc_id INT NOT NULL UNIQUE,
        invoice_number VARCHAR(50) NOT NULL,
        invoice_symbol VARCHAR(30) NULL,
        invoice_date DATE NOT NULL,
        seller_tax_code VARCHAR(20) NOT NULL,
        seller_name NVARCHAR(255) NOT NULL,
        seller_address NVARCHAR(500) NULL,
        buyer_tax_code VARCHAR(20) NULL,
        buyer_name NVARCHAR(255) NULL,
        sub_total DECIMAL(18,2) NOT NULL DEFAULT 0 CHECK (sub_total >= 0),
        vat_rate DECIMAL(5,2) NOT NULL DEFAULT 0 CHECK (vat_rate >= 0),
        vat_amount DECIMAL(18,2) NOT NULL DEFAULT 0 CHECK (vat_amount >= 0),
        total_amount DECIMAL(18,2) NOT NULL CHECK (total_amount >= 0),
        verified_by INT NOT NULL,
        verified_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CONSTRAINT fk_invoices_doc FOREIGN KEY (doc_id)
            REFERENCES documents(doc_id) ON DELETE NO ACTION,
        CONSTRAINT fk_invoices_verifier FOREIGN KEY (verified_by)
            REFERENCES users(user_id) ON DELETE NO ACTION,
        CONSTRAINT chk_invoice_total_math CHECK (
            ABS(total_amount - (sub_total + vat_amount)) <= 1.00
        )
    );
END;

-- 5. Bảng chi tiết danh mục hàng hóa/dịch vụ - Detail (invoice_items)
IF NOT EXISTS (SELECT * FROM sys.tables WHERE name = 'invoice_items')
BEGIN
    CREATE TABLE invoice_items (
        item_id INT IDENTITY(1,1) PRIMARY KEY,
        invoice_id INT NOT NULL,
        line_no INT NOT NULL,
        item_name NVARCHAR(255) NOT NULL,
        unit NVARCHAR(50) NULL,
        quantity DECIMAL(12,3) NOT NULL CHECK (quantity >= 0),
        unit_price DECIMAL(18,2) NOT NULL CHECK (unit_price >= 0),
        line_total DECIMAL(18,2) NOT NULL CHECK (line_total >= 0),
        CONSTRAINT fk_items_invoice FOREIGN KEY (invoice_id)
            REFERENCES invoices(invoice_id) ON DELETE CASCADE,
        CONSTRAINT chk_item_total_math CHECK (
            ABS(line_total - ROUND(quantity * unit_price, 2)) <= 1.00
        )
    );
END;

-- ============================================================================
-- Khởi tạo chỉ mục tìm kiếm tối ưu (B-Tree Indexes)
-- ============================================================================
IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name = 'idx_invoices_seller_tax_code')
    CREATE INDEX idx_invoices_seller_tax_code ON invoices(seller_tax_code);

IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name = 'idx_invoices_invoice_date')
    CREATE INDEX idx_invoices_invoice_date ON invoices(invoice_date);

IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name = 'idx_invoices_invoice_number')
    CREATE INDEX idx_invoices_invoice_number ON invoices(invoice_number);

IF NOT EXISTS (SELECT * FROM sys.indexes WHERE name = 'idx_invoice_items_invoice_id')
    CREATE INDEX idx_invoice_items_invoice_id ON invoice_items(invoice_id);

-- ============================================================================
-- Nạp dữ liệu danh mục mặc định (Seed Data)
-- Mật khẩu mặc định '123456' được băm SHA-256:
-- 8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92
-- ============================================================================
SET IDENTITY_INSERT roles ON;
IF NOT EXISTS (SELECT 1 FROM roles WHERE role_id = 1)
    INSERT INTO roles (role_id, role_name, description) VALUES (1, 'ADMIN', N'Quản trị viên toàn quyền hệ thống và quản lý tài khoản');
IF NOT EXISTS (SELECT 1 FROM roles WHERE role_id = 2)
    INSERT INTO roles (role_id, role_name, description) VALUES (2, 'USER', N'Nhân viên / Kế toán thực hiện số hóa, tra cứu và xuất báo cáo');
SET IDENTITY_INSERT roles OFF;

SET IDENTITY_INSERT users ON;
IF NOT EXISTS (SELECT 1 FROM users WHERE username = 'admin')
    INSERT INTO users (user_id, username, password_hash, full_name, email, role_id, is_active)
    VALUES (1, 'admin', '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92', N'Quản trị viên Hệ thống', 'admin@docdigitizer.vn', 1, 1);

IF NOT EXISTS (SELECT 1 FROM users WHERE username = 'ketoan01')
    INSERT INTO users (user_id, username, password_hash, full_name, email, role_id, is_active)
    VALUES (2, 'ketoan01', '8d969eef6ecad3c29a3a629280e686cf0c3f5d5a86aff3ca12020c923adc6c92', N'Nguyễn Thị Mai', 'mai.nguyen@docdigitizer.vn', 2, 1);
SET IDENTITY_INSERT users OFF;
