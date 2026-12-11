"""
services/report_service.py - Tầng Nghiệp vụ Thống kê và Xuất báo cáo Excel
Tổng hợp số liệu kinh doanh, xuất bảng kê theo chuẩn kế toán định dạng Microsoft Excel (.xlsx).
"""
from datetime import date
from decimal import Decimal
from typing import Dict, Any, Optional, Tuple
import pandas as pd
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from database.db_manager import db_manager


class ReportExportService:
    """Lớp nghiệp vụ tạo báo cáo thống kê và kết xuất tệp Excel chuyên nghiệp (UC11)."""

    @classmethod
    def get_summary_metrics(
        cls,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None
    ) -> Dict[str, Any]:
        """
        Lấy các chỉ số KPI tài chính tổng quan trong kỳ:
        - Tổng số lượng hóa đơn
        - Tổng tiền hàng chưa thuế
        - Tổng tiền thuế GTGT
        - Tổng cộng tiền thanh toán
        """
        sql = """
            SELECT COUNT(invoice_id) AS total_count,
                   ISNULL(SUM(sub_total), 0) AS total_sub,
                   ISNULL(SUM(vat_amount), 0) AS total_vat,
                   ISNULL(SUM(total_amount), 0) AS grand_total
            FROM invoices
            WHERE 1=1
        """
        params = []
        if from_date:
            sql += " AND invoice_date >= ?"
            params.append(from_date)
        if to_date:
            sql += " AND invoice_date <= ?"
            params.append(to_date)

        rows = db_manager.execute_query(sql, tuple(params) if params else None)
        if rows:
            r = rows[0]
            return {
                "total_count": int(r["total_count"]),
                "total_sub_amount": Decimal(str(r["total_sub"])),
                "total_vat_amount": Decimal(str(r["total_vat"])),
                "grand_total_amount": Decimal(str(r["grand_total"]))
            }
        return {
            "total_count": 0,
            "total_sub_amount": Decimal("0.00"),
            "total_vat_amount": Decimal("0.00"),
            "grand_total_amount": Decimal("0.00")
        }

    @classmethod
    def get_invoice_report_data(
        cls,
        from_date: Optional[date] = None,
        to_date: Optional[date] = None,
        report_type: str = "Bảng kê tổng hợp hóa đơn"
    ) -> pd.DataFrame:
        """
        Truy vấn dữ liệu bảng kê theo 2 chế độ:
        1. Bảng kê tổng hợp hóa đơn (Cấp Master).
        2. Báo cáo chi tiết mặt hàng (Cấp Detail).
        """
        if report_type == "Báo cáo chi tiết mặt hàng":
            sql = """
                SELECT ROW_NUMBER() OVER(ORDER BY inv.invoice_date ASC, inv.invoice_id ASC, it.line_no ASC) AS [STT],
                       inv.invoice_number AS [Số HĐ],
                       CONVERT(VARCHAR(10), inv.invoice_date, 120) AS [Ngày lập],
                       inv.seller_name AS [Đơn vị bán hàng],
                       it.item_name AS [Tên hàng hóa/Dịch vụ],
                       ISNULL(it.unit, '') AS [ĐVT],
                       it.quantity AS [Số lượng],
                       it.unit_price AS [Đơn giá],
                       it.line_total AS [Thành tiền]
                FROM invoice_items it
                JOIN invoices inv ON it.invoice_id = inv.invoice_id
                WHERE 1=1
            """
            params = []
            if from_date:
                sql += " AND inv.invoice_date >= ?"
                params.append(from_date)
            if to_date:
                sql += " AND inv.invoice_date <= ?"
                params.append(to_date)
            sql += " ORDER BY inv.invoice_date ASC, inv.invoice_id ASC, it.line_no ASC"
        else:
            sql = """
                SELECT ROW_NUMBER() OVER(ORDER BY inv.invoice_date ASC, inv.invoice_id ASC) AS [STT],
                       ISNULL(inv.invoice_symbol, '') AS [Ký hiệu],
                       inv.invoice_number AS [Số hóa đơn],
                       CONVERT(VARCHAR(10), inv.invoice_date, 120) AS [Ngày lập],
                       inv.seller_tax_code AS [Mã số thuế bên bán],
                       inv.seller_name AS [Đơn vị bán hàng],
                       inv.sub_total AS [Tiền hàng chưa thuế],
                       inv.vat_rate AS [Thuế suất (%)],
                       inv.vat_amount AS [Tiền thuế GTGT],
                       inv.total_amount AS [Tổng tiền thanh toán]
                FROM invoices inv
                WHERE 1=1
            """
            params = []
            if from_date:
                sql += " AND inv.invoice_date >= ?"
                params.append(from_date)
            if to_date:
                sql += " AND inv.invoice_date <= ?"
                params.append(to_date)
            sql += " ORDER BY inv.invoice_date ASC, inv.invoice_id ASC"

        rows = db_manager.execute_query(sql, tuple(params) if params else None)
        df = pd.DataFrame(rows)
        return df

    @classmethod
    def export_to_excel(
        cls,
        df: pd.DataFrame,
        file_path: str,
        report_title: str = "BẢNG KÊ HÓA ĐƠN ĐÃ SỐ HÓA",
        date_range_str: str = ""
    ) -> Tuple[bool, str]:
        """
        Xuất DataFrame ra tệp Excel (.xlsx) với định dạng Enterprise chuyên nghiệp:
        Tiêu đề lớn, Header nổi bật, Kẻ viền mảnh, Định dạng số tiền #,##0, Dòng tổng cộng.
        Bắt lỗi PermissionError nếu tệp đang mở trong Excel.
        """
        if df.empty:
            return False, "Không có dữ liệu để xuất báo cáo."

        try:
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "BaoCaoSoHoa"
            ws.views.sheetView[0].showGridLines = True

            # 1. Tiêu đề báo cáo (Dòng 1)
            title_font = Font(name="Segoe UI", size=14, bold=True, color="1E293B")
            ws["A1"] = report_title.upper()
            ws["A1"].font = title_font
            ws["A1"].alignment = Alignment(vertical="center")

            # 2. Thông tin kỳ báo cáo (Dòng 2)
            if date_range_str:
                sub_font = Font(name="Segoe UI", size=10, italic=True, color="64748B")
                ws["A2"] = f"Kỳ báo cáo: {date_range_str}"
                ws["A2"].font = sub_font

            start_row = 4
            num_cols = len(df.columns)

            # Kiểu dáng Header
            header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
            header_font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
            header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)

            thin_border = Border(
                left=Side(style="thin", color="CBD5E1"),
                right=Side(style="thin", color="CBD5E1"),
                top=Side(style="thin", color="CBD5E1"),
                bottom=Side(style="thin", color="CBD5E1")
            )

            # Ghi Header
            for col_idx, col_name in enumerate(df.columns, start=1):
                cell = ws.cell(row=start_row, column=col_idx, value=col_name)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = header_align
                cell.border = thin_border
            ws.row_dimensions[start_row].height = 28

            # Kiểu dáng dòng dữ liệu
            data_font = Font(name="Segoe UI", size=10, color="0F172A")
            money_cols = {"Tiền hàng chưa thuế", "Tiền thuế GTGT", "Tổng tiền thanh toán", "Đơn giá", "Thành tiền", "Số lượng"}

            row_cursor = start_row + 1
            for row_idx, record in df.iterrows():
                fill_color = "FFFFFF" if row_idx % 2 == 0 else "F8FAFC"
                row_fill = PatternFill(start_color=fill_color, end_color=fill_color, fill_type="solid")

                for col_idx, col_name in enumerate(df.columns, start=1):
                    val = record[col_name]
                    cell = ws.cell(row=row_cursor, column=col_idx)
                    cell.fill = row_fill
                    cell.font = data_font
                    cell.border = thin_border

                    # Định dạng cột
                    if col_name in money_cols:
                        try:
                            num_val = float(val) if val is not None else 0.0
                            cell.value = num_val
                            if col_name == "Số lượng":
                                cell.number_format = "#,##0.00"
                            else:
                                cell.number_format = "#,##0"
                            cell.alignment = Alignment(horizontal="right", vertical="center")
                        except Exception:
                            cell.value = str(val) if val is not None else ""
                            cell.alignment = Alignment(horizontal="left", vertical="center")
                    elif col_name in ["STT", "Số hóa đơn", "Số HĐ", "Ngày lập", "Ký hiệu", "Mã số thuế bên bán", "Thuế suất (%)", "ĐVT"]:
                        cell.value = val
                        cell.alignment = Alignment(horizontal="center", vertical="center")
                    else:
                        cell.value = str(val) if val is not None else ""
                        cell.alignment = Alignment(horizontal="left", vertical="center")

                ws.row_dimensions[row_cursor].height = 22
                row_cursor += 1

            # Dòng tổng cộng cuối bảng
            total_row_fill = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
            total_font = Font(name="Segoe UI", size=10, bold=True, color="0F172A")
            double_bottom_border = Border(
                left=Side(style="thin", color="CBD5E1"),
                right=Side(style="thin", color="CBD5E1"),
                top=Side(style="thin", color="0F172A"),
                bottom=Side(style="double", color="0F172A")
            )

            ws.cell(row=row_cursor, column=1, value="TỔNG CỘNG").font = total_font
            ws.cell(row=row_cursor, column=1).alignment = Alignment(horizontal="center", vertical="center")
            ws.cell(row=row_cursor, column=1).fill = total_row_fill
            ws.cell(row=row_cursor, column=1).border = double_bottom_border

            for col_idx, col_name in enumerate(df.columns, start=2):
                cell = ws.cell(row=row_cursor, column=col_idx)
                cell.fill = total_row_fill
                cell.font = total_font
                cell.border = double_bottom_border

                if col_name in ["Tiền hàng chưa thuế", "Tiền thuế GTGT", "Tổng tiền thanh toán", "Thành tiền"]:
                    col_letter = openpyxl.utils.get_column_letter(col_idx)
                    cell.value = f"=SUM({col_letter}{start_row + 1}:{col_letter}{row_cursor - 1})"
                    cell.number_format = "#,##0"
                    cell.alignment = Alignment(horizontal="right", vertical="center")
                else:
                    cell.value = ""

            ws.row_dimensions[row_cursor].height = 24

            # Tự động điều chỉnh độ rộng cột
            for col in ws.columns:
                max_len = 0
                col_letter = openpyxl.utils.get_column_letter(col[0].column)
                for cell in col:
                    if cell.row >= start_row and cell.value:
                        val_str = str(cell.value)
                        max_len = max(max_len, len(val_str))
                ws.column_dimensions[col_letter].width = max(max_len + 4, 12)

            wb.save(file_path)
            return True, f"Xuất báo cáo thành công ra tệp: {file_path}"
        except PermissionError:
            return False, f"Không thể ghi đè lên tệp '{file_path}' do tệp đang được mở bởi ứng dụng khác (Excel). Vui lòng đóng tệp và thử lại."
        except Exception as ex:
            return False, f"Lỗi xuất báo cáo Excel: {str(ex)}"
