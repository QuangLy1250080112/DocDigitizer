"""
services/document_service.py - Tầng Nghiệp vụ Quản lý và Số hóa Tài liệu
Xử lý lưu trữ tài liệu gốc, kiểm duyệt song song, giao dịch Master-Detail và tra cứu kho chứng từ.
"""
import os
import shutil
import time
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Dict, List, Optional, Tuple, Any

import config
from database.db_manager import db_manager
from models.entities import Document, Invoice, InvoiceItem, UserSession


class DocumentManagerService:
    """Lớp nghiệp vụ quản lý tài liệu, số hóa và lưu trữ hóa đơn điện tử."""

    @classmethod
    def create_document_record(
        cls,
        source_file_path: str,
        uploaded_by: int,
        processed_path: Optional[str] = None,
        raw_ocr_text: Optional[str] = None
    ) -> int:
        """
        Tiếp nhận tài liệu đầu vào :
        1. Kiểm tra định dạng và dung lượng.
        2. Lưu tệp gốc vào storage/raw/ với tên duy nhất.
        3. Ghi thông tin vào bảng documents với trạng thái UPLOADED.
        """
        if not os.path.exists(source_file_path):
            raise FileNotFoundError(f"Tệp nguồn không tồn tại: {source_file_path}")

        file_size_mb = os.path.getsize(source_file_path) / (1024 * 1024)
        if file_size_mb > config.MAX_FILE_SIZE_MB:
            raise ValueError(f"Dung lượng tệp ({file_size_mb:.2f} MB) vượt quá giới hạn 20 MB (BR01).")

        ext = os.path.splitext(source_file_path)[1].lower()
        if ext not in config.ALLOWED_EXTENSIONS:
            raise ValueError(f"Định dạng tệp {ext} không hợp lệ (BR01).")

        file_type = "PDF" if ext == ".pdf" else "JPG" if ext in [".jpg", ".jpeg"] else "PNG"
        original_name = os.path.basename(source_file_path)
        timestamp = int(time.time() * 1000)
        stored_name = f"doc_{timestamp}_{original_name}"
        destination_path = os.path.join(config.STORAGE_RAW_DIR, stored_name)

        # Sao chép tệp an toàn
        shutil.copy2(source_file_path, destination_path)

        sql = """
            SET NOCOUNT ON;
            INSERT INTO documents (
                file_name, file_path, processed_path, file_type,
                status, raw_ocr_text, uploaded_by, uploaded_at
            ) VALUES (?, ?, ?, ?, 'UPLOADED', ?, ?, CURRENT_TIMESTAMP);
            SELECT SCOPE_IDENTITY();
        """
        with db_manager.transaction() as cursor:
            cursor.execute(sql, (
                original_name,
                destination_path,
                processed_path,
                file_type,
                raw_ocr_text,
                uploaded_by
            ))
            row = cursor.fetchone()
            if not row or row[0] is None:
                cursor.execute("SELECT @@IDENTITY")
                row = cursor.fetchone()
            doc_id = int(row[0])
            return doc_id

    @classmethod
    def update_document_preprocessing(
        cls,
        doc_id: int,
        processed_path: str,
        raw_ocr_text: Optional[str] = None,
        status: str = "PREPROCESSED"
    ) -> None:
        """Cập nhật đường dẫn ảnh đã tiền xử lý và kết quả OCR thô."""
        sql = """
            UPDATE documents
            SET processed_path = ?, raw_ocr_text = ?, status = ?
            WHERE doc_id = ?
        """
        db_manager.execute_non_query(sql, (processed_path, raw_ocr_text, status, doc_id))

    @classmethod
    def save_verified_invoice(
        cls,
        doc_id: int,
        invoice: Invoice,
        items: List[InvoiceItem]
    ) -> int:
        """
        Lưu trữ đồng bộ hóa đơn sau khi kiểm duyệt hoàn tất (UC08).
        Thực thi kiểm tra toàn bộ quy tắc nghiệp vụ: BR02, BR03, BR04, BR05.
        Bao bọc trong Transaction ghi 3 bảng (invoices, invoice_items, documents).
        """
        # 1. Kiểm tra BR03: Định dạng mã số thuế bên bán (10 hoặc 13 số XXXXXXXXXX-XXX)
        tax_code = str(invoice.seller_tax_code).strip()
        mst_pattern = r"^[0-9]{10}(?:-[0-9]{3})?$"
        if not re.match(mst_pattern, tax_code):
            raise ValueError(
                f"Mã số thuế bên bán '{tax_code}' không hợp lệ. "
                "Quy tắc BR03 bắt buộc MST gồm 10 chữ số hoặc 13 chữ số theo mẫu XXXXXXXXXX-XXX."
            )

        if not invoice.invoice_number or not str(invoice.invoice_number).strip():
            raise ValueError("Số hóa đơn không được để trống.")

        # 2. Kiểm tra BR04: Toàn vẹn số học
        # Kiểm tra từng dòng hàng hóa
        for item in items:
            expected_line_total = round(Decimal(str(item.quantity)) * Decimal(str(item.unit_price)), 2)
            actual_line_total = round(Decimal(str(item.line_total)), 2)
            diff = abs(actual_line_total - expected_line_total)
            if diff > Decimal(str(config.CURRENCY_ROUND_TOLERANCE)):
                raise ValueError(
                    f"Sai số học dòng hàng '{item.item_name}': Thành tiền ({actual_line_total:,.2f}) "
                    f"khác Số lượng x Đơn giá ({expected_line_total:,.2f}) vượt quá dung sai cho phép 1.00 đồng (BR04)."
                )

        # Kiểm tra tổng hóa đơn
        expected_total = round(Decimal(str(invoice.sub_total)) + Decimal(str(invoice.vat_amount)), 2)
        actual_total = round(Decimal(str(invoice.total_amount)), 2)
        diff_total = abs(actual_total - expected_total)
        if diff_total > Decimal(str(config.CURRENCY_ROUND_TOLERANCE)):
            raise ValueError(
                f"Sai số học tổng hóa đơn: Tổng thanh toán ({actual_total:,.2f}) "
                f"khác Tiền hàng + Thuế ({expected_total:,.2f}) vượt quá dung sai cho phép 1.00 đồng (BR04)."
            )

        # 3. Kiểm tra BR05: Quan hệ 1-1 giữa Document và Invoice, và cảnh báo trùng lặp
        doc_exists = db_manager.execute_scalar("SELECT COUNT(1) FROM invoices WHERE doc_id = ?", (doc_id,))
        if doc_exists and doc_exists > 0:
            raise ValueError(f"Tài liệu ID {doc_id} đã được tạo hóa đơn trong hệ thống (Quy tắc 1-1 BR05).")

        dup_sql = """
            SELECT COUNT(1) FROM invoices
            WHERE seller_tax_code = ? AND invoice_number = ? AND (invoice_symbol = ? OR (invoice_symbol IS NULL AND ? IS NULL))
        """
        dup_count = db_manager.execute_scalar(dup_sql, (
            tax_code,
            str(invoice.invoice_number).strip(),
            invoice.invoice_symbol,
            invoice.invoice_symbol
        ))
        if dup_count and dup_count > 0:
            raise ValueError(
                f"Hóa đơn số {invoice.invoice_number} ký hiệu {invoice.invoice_symbol or ''} "
                f"của MST {tax_code} đã tồn tại trong hệ thống (Cảnh báo trùng lặp BR05)."
            )

        # 4. Thực thi Transaction ghi đồng bộ Master - Detail (ACID)
        with db_manager.transaction() as cursor:
            # Ghi bảng Master: invoices
            insert_invoice_sql = """
                SET NOCOUNT ON;
                INSERT INTO invoices (
                    doc_id, invoice_number, invoice_symbol, invoice_date,
                    seller_tax_code, seller_name, seller_address,
                    buyer_tax_code, buyer_name,
                    sub_total, vat_rate, vat_amount, total_amount,
                    verified_by, verified_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP);
                SELECT SCOPE_IDENTITY();
            """
            cursor.execute(insert_invoice_sql, (
                doc_id,
                str(invoice.invoice_number).strip(),
                invoice.invoice_symbol,
                invoice.invoice_date,
                tax_code,
                invoice.seller_name.strip(),
                invoice.seller_address,
                invoice.buyer_tax_code,
                invoice.buyer_name,
                float(invoice.sub_total),
                float(invoice.vat_rate),
                float(invoice.vat_amount),
                float(invoice.total_amount),
                invoice.verified_by
            ))

            row = cursor.fetchone()
            if not row or row[0] is None:
                cursor.execute("SELECT @@IDENTITY")
                row = cursor.fetchone()
            new_invoice_id = int(row[0])

            # Ghi bảng Detail: invoice_items
            insert_item_sql = """
                INSERT INTO invoice_items (
                    invoice_id, line_no, item_name, unit, quantity, unit_price, line_total
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """
            for idx, it in enumerate(items, start=1):
                cursor.execute(insert_item_sql, (
                    new_invoice_id,
                    it.line_no if it.line_no else idx,
                    it.item_name.strip(),
                    it.unit,
                    float(it.quantity),
                    float(it.unit_price),
                    float(it.line_total)
                ))

            # Cập nhật trạng thái tài liệu sang VERIFIED (BR02)
            cursor.execute("UPDATE documents SET status = 'VERIFIED' WHERE doc_id = ?", (doc_id,))

            return new_invoice_id

    @classmethod
    def search_invoices(
        cls,
        keyword: Optional[str] = None,
        tax_code: Optional[str] = None,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None
    ) -> List[Dict[str, Any]]:
        """
        Tra cứu danh sách hóa đơn theo đa tiêu chí (UC09).
        Sử dụng truy vấn tham số hóa chống SQL Injection.
        """
        sql = """
            SELECT inv.invoice_id, inv.doc_id, inv.invoice_number, inv.invoice_symbol,
                   inv.invoice_date, inv.seller_tax_code, inv.seller_name, inv.seller_address,
                   inv.buyer_tax_code, inv.buyer_name, inv.sub_total, inv.vat_rate,
                   inv.vat_amount, inv.total_amount, inv.verified_by, inv.verified_at,
                   d.file_name, d.file_path, d.processed_path, u.full_name AS verifier_name
            FROM invoices inv
            JOIN documents d ON inv.doc_id = d.doc_id
            JOIN users u ON inv.verified_by = u.user_id
            WHERE 1=1
        """
        params: List[Any] = []

        if keyword and keyword.strip():
            kw = f"%{keyword.strip()}%"
            sql += """ AND (
                inv.invoice_number LIKE ? OR
                inv.seller_name LIKE ? OR
                inv.buyer_name LIKE ? OR
                EXISTS (
                    SELECT 1 FROM invoice_items it
                    WHERE it.invoice_id = inv.invoice_id AND it.item_name LIKE ?
                )
            )"""
            params.extend([kw, kw, kw, kw])

        if tax_code and tax_code.strip():
            sql += " AND inv.seller_tax_code LIKE ?"
            params.append(f"%{tax_code.strip()}%")

        if from_date:
            sql += " AND inv.invoice_date >= ?"
            params.append(from_date)

        if to_date:
            sql += " AND inv.invoice_date <= ?"
            params.append(to_date)

        sql += " ORDER BY inv.invoice_date DESC, inv.invoice_id DESC"
        return db_manager.execute_query(sql, tuple(params) if params else None)

    @classmethod
    def get_invoice_detail(cls, invoice_id: int) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """
        Lấy thông tin chi tiết hóa đơn, danh mục hàng hóa và tài liệu gốc.
        """
        inv_sql = """
            SELECT inv.*, u.full_name AS verifier_name
            FROM invoices inv
            JOIN users u ON inv.verified_by = u.user_id
            WHERE inv.invoice_id = ?
        """
        inv_rows = db_manager.execute_query(inv_sql, (invoice_id,))
        if not inv_rows:
            return None, [], None

        invoice_data = inv_rows[0]

        items_sql = """
            SELECT item_id, invoice_id, line_no, item_name, unit, quantity, unit_price, line_total
            FROM invoice_items
            WHERE invoice_id = ?
            ORDER BY line_no ASC
        """
        items_data = db_manager.execute_query(items_sql, (invoice_id,))

        doc_sql = "SELECT * FROM documents WHERE doc_id = ?"
        doc_rows = db_manager.execute_query(doc_sql, (invoice_data["doc_id"],))
        doc_data = doc_rows[0] if doc_rows else None

        return invoice_data, items_data, doc_data

    @classmethod
    def update_invoice(
        cls,
        invoice_id: int,
        invoice_data: Dict[str, Any],
        items: List[InvoiceItem]
    ) -> bool:
        """
        Cập nhật thông tin hóa đơn và các dòng hàng hóa đi kèm (UC10).
        Thực thi trong Transaction.
        """
        # Kiểm tra BR03
        tax_code = str(invoice_data.get("seller_tax_code", "")).strip()
        mst_pattern = r"^[0-9]{10}(?:-[0-9]{3})?$"
        if not re.match(mst_pattern, tax_code):
            raise ValueError(f"Mã số thuế '{tax_code}' không đúng định dạng (BR03).")

        # Kiểm tra BR04
        for item in items:
            expected_line = round(Decimal(str(item.quantity)) * Decimal(str(item.unit_price)), 2)
            actual_line = round(Decimal(str(item.line_total)), 2)
            if abs(actual_line - expected_line) > Decimal(str(config.CURRENCY_ROUND_TOLERANCE)):
                raise ValueError(f"Sai số học dòng '{item.item_name}': {actual_line} != {expected_line} (BR04).")

        sub_total = Decimal(str(invoice_data.get("sub_total", 0)))
        vat_amount = Decimal(str(invoice_data.get("vat_amount", 0)))
        total_amount = Decimal(str(invoice_data.get("total_amount", 0)))
        if abs(total_amount - (sub_total + vat_amount)) > Decimal(str(config.CURRENCY_ROUND_TOLERANCE)):
            raise ValueError("Sai số học tổng hóa đơn (BR04).")

        with db_manager.transaction() as cursor:
            update_inv_sql = """
                UPDATE invoices
                SET invoice_number = ?, invoice_symbol = ?, invoice_date = ?,
                    seller_tax_code = ?, seller_name = ?, seller_address = ?,
                    buyer_tax_code = ?, buyer_name = ?,
                    sub_total = ?, vat_rate = ?, vat_amount = ?, total_amount = ?
                WHERE invoice_id = ?
            """
            cursor.execute(update_inv_sql, (
                invoice_data.get("invoice_number"),
                invoice_data.get("invoice_symbol"),
                invoice_data.get("invoice_date"),
                tax_code,
                invoice_data.get("seller_name"),
                invoice_data.get("seller_address"),
                invoice_data.get("buyer_tax_code"),
                invoice_data.get("buyer_name"),
                float(sub_total),
                float(invoice_data.get("vat_rate", 0)),
                float(vat_amount),
                float(total_amount),
                invoice_id
            ))

            # Xóa các dòng hàng hóa cũ và ghi lại danh sách mới
            cursor.execute("DELETE FROM invoice_items WHERE invoice_id = ?", (invoice_id,))
            insert_item_sql = """
                INSERT INTO invoice_items (
                    invoice_id, line_no, item_name, unit, quantity, unit_price, line_total
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """
            for idx, it in enumerate(items, start=1):
                cursor.execute(insert_item_sql, (
                    invoice_id,
                    it.line_no if it.line_no else idx,
                    it.item_name.strip(),
                    it.unit,
                    float(it.quantity),
                    float(it.unit_price),
                    float(it.line_total)
                ))
            return True

    @classmethod
    def delete_invoice(cls, invoice_id: int) -> bool:
        """
        Xóa hóa đơn khỏi CSDL (UC10).
        Các dòng hàng hóa trực thuộc tự động bị xóa nhờ cơ chế ON DELETE CASCADE (BR06).
        """
        sql = "DELETE FROM invoices WHERE invoice_id = ?"
        affected = db_manager.execute_non_query(sql, (invoice_id,))
        return affected > 0
