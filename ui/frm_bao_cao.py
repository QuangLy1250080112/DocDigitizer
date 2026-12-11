"""
ui/frm_bao_cao.py - Biểu mẫu Báo Cáo Thống Kê và Xuất Dữ Liệu Excel (FrmBaoCaoThongKe)
Tổng hợp chỉ số KPI tài chính, hiển thị bảng kê và kết xuất tệp Microsoft Excel (.xlsx) (UC11).
"""
import os
from datetime import date
from decimal import Decimal

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QTableWidget, QTableWidgetItem, QDateEdit,
    QFileDialog, QMessageBox, QFrame, QHeaderView
)
from PyQt6.QtGui import QIcon
from PyQt6.QtCore import Qt, QDate

import config
from services.report_service import ReportExportService


class FrmBaoCaoThongKe(QWidget):
    """Màn hình Báo cáo Thống kê và Xuất dữ liệu Excel (Bảng 2.34)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_report_df = None
        self.init_ui()
        self.on_run_report_clicked()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(14)

        # 1. Thanh công cụ lọc kỳ báo cáo
        filter_frame = QFrame()
        filter_frame.setProperty("class", "card-panel")
        filter_layout = QHBoxLayout(filter_frame)
        filter_layout.setContentsMargins(10, 8, 10, 8)
        filter_layout.setSpacing(12)

        # Từ ngày (dateReportFrom)
        filter_layout.addWidget(QLabel("Kỳ báo cáo từ ngày:"))
        self.dateReportFrom = QDateEdit()
        self.dateReportFrom.setObjectName("dateReportFrom")
        self.dateReportFrom.setCalendarPopup(True)
        self.dateReportFrom.setDisplayFormat("yyyy-MM-dd")
        self.dateReportFrom.setDate(QDate.currentDate().addMonths(-6))
        filter_layout.addWidget(self.dateReportFrom)

        # Đến ngày (dateReportTo)
        filter_layout.addWidget(QLabel("Đến ngày:"))
        self.dateReportTo = QDateEdit()
        self.dateReportTo.setObjectName("dateReportTo")
        self.dateReportTo.setCalendarPopup(True)
        self.dateReportTo.setDisplayFormat("yyyy-MM-dd")
        self.dateReportTo.setDate(QDate.currentDate())
        filter_layout.addWidget(self.dateReportTo)

        # Loại báo cáo (cboReportType)
        filter_layout.addWidget(QLabel("Mẫu biểu:"))
        self.cboReportType = QComboBox()
        self.cboReportType.setObjectName("cboReportType")
        self.cboReportType.addItems([
            "Bảng kê tổng hợp hóa đơn",
            "Báo cáo chi tiết mặt hàng"
        ])
        filter_layout.addWidget(self.cboReportType)

        # Nút Chạy báo cáo (btnRunReport)
        self.btnRunReport = QPushButton(" Xem báo cáo")
        self.btnRunReport.setObjectName("btnRunReport")
        self.btnRunReport.setProperty("class", "btn-primary")
        search_icon = os.path.join(config.ICONS_DIR, "search.svg")
        if os.path.exists(search_icon):
            self.btnRunReport.setIcon(QIcon(search_icon))
        self.btnRunReport.clicked.connect(self.on_run_report_clicked)
        filter_layout.addWidget(self.btnRunReport)

        filter_layout.addStretch()

        # Nút Xuất Excel (btnExportExcel)
        self.btnExportExcel = QPushButton(" Xuất Excel (.xlsx)")
        self.btnExportExcel.setObjectName("btnExportExcel")
        excel_icon = os.path.join(config.ICONS_DIR, "excel.svg")
        if os.path.exists(excel_icon):
            self.btnExportExcel.setIcon(QIcon(excel_icon))
        self.btnExportExcel.clicked.connect(self.on_export_excel_clicked)
        filter_layout.addWidget(self.btnExportExcel)

        main_layout.addWidget(filter_frame)

        # 2. Bốn thẻ KPI tài chính tổng quan
        kpi_layout = QHBoxLayout()
        kpi_layout.setSpacing(12)

        # Thẻ 1: Tổng số hóa đơn (lblTotalInvoiceCount)
        card1 = QFrame()
        card1.setProperty("class", "kpi-card")
        c1_layout = QVBoxLayout(card1)
        c1_layout.addWidget(QLabel("TỔNG SỐ HÓA ĐƠN", card1))
        self.lblTotalInvoiceCount = QLabel("0", card1)
        self.lblTotalInvoiceCount.setObjectName("lblTotalInvoiceCount")
        self.lblTotalInvoiceCount.setProperty("class", "kpi-value")
        c1_layout.addWidget(self.lblTotalInvoiceCount)
        kpi_layout.addWidget(card1)

        # Thẻ 2: Doanh số chưa thuế (lblTotalSubAmount)
        card2 = QFrame()
        card2.setProperty("class", "kpi-card")
        c2_layout = QVBoxLayout(card2)
        c2_layout.addWidget(QLabel("TIỀN HÀNG CHƯA THUẾ", card2))
        self.lblTotalSubAmount = QLabel("0 ₫", card2)
        self.lblTotalSubAmount.setObjectName("lblTotalSubAmount")
        self.lblTotalSubAmount.setProperty("class", "kpi-value")
        c2_layout.addWidget(self.lblTotalSubAmount)
        kpi_layout.addWidget(card2)

        # Thẻ 3: Tiền thuế GTGT (lblTotalVatAmount)
        card3 = QFrame()
        card3.setProperty("class", "kpi-card")
        c3_layout = QVBoxLayout(card3)
        c3_layout.addWidget(QLabel("TIỀN THUẾ GTGT", card3))
        self.lblTotalVatAmount = QLabel("0 ₫", card3)
        self.lblTotalVatAmount.setObjectName("lblTotalVatAmount")
        self.lblTotalVatAmount.setProperty("class", "kpi-value")
        c3_layout.addWidget(self.lblTotalVatAmount)
        kpi_layout.addWidget(card3)

        # Thẻ 4: Tổng giá trị thanh toán (lblGrandTotalAmount)
        card4 = QFrame()
        card4.setProperty("class", "kpi-card")
        c4_layout = QVBoxLayout(card4)
        c4_layout.addWidget(QLabel("TỔNG TIỀN THANH TOÁN", card4))
        self.lblGrandTotalAmount = QLabel("0 ₫", card4)
        self.lblGrandTotalAmount.setObjectName("lblGrandTotalAmount")
        self.lblGrandTotalAmount.setProperty("class", "kpi-value")
        self.lblGrandTotalAmount.setStyleSheet("color: #059669; font-size: 16pt; font-weight: bold;")
        c4_layout.addWidget(self.lblGrandTotalAmount)
        kpi_layout.addWidget(card4)

        main_layout.addLayout(kpi_layout)

        # 3. Bảng dữ liệu thống kê (tblReportData)
        table_frame = QFrame()
        table_frame.setProperty("class", "card-panel")
        table_layout = QVBoxLayout(table_frame)
        table_layout.setContentsMargins(8, 8, 8, 8)
        table_layout.setSpacing(6)

        table_layout.addWidget(QLabel("BẢNG SỐ LIỆU CHI TIẾT THEO KỲ BÁO CÁO"))

        self.tblReportData = QTableWidget()
        self.tblReportData.setObjectName("tblReportData")
        self.tblReportData.setAlternatingRowColors(True)
        table_layout.addWidget(self.tblReportData)

        main_layout.addWidget(table_frame)

    def on_run_report_clicked(self):
        """Thực thi truy vấn thống kê và cập nhật các thẻ KPI và bảng dữ liệu."""
        f_date = self.dateReportFrom.date().toPyDate()
        t_date = self.dateReportTo.date().toPyDate()
        report_type = self.cboReportType.currentText()

        try:
            # 1. Cập nhật thẻ KPI
            metrics = ReportExportService.get_summary_metrics(from_date=f_date, to_date=t_date)
            count = metrics["total_count"]
            sub = float(metrics["total_sub_amount"])
            vat = float(metrics["total_vat_amount"])
            grand = float(metrics["grand_total_amount"])

            self.lblTotalInvoiceCount.setText(f"{count:,}")
            self.lblTotalSubAmount.setText(f"{sub:,.0f} ₫")
            self.lblTotalVatAmount.setText(f"{vat:,.0f} ₫")
            self.lblGrandTotalAmount.setText(f"{grand:,.0f} ₫")

            # 2. Truy vấn dữ liệu chi tiết
            df = ReportExportService.get_invoice_report_data(
                from_date=f_date, to_date=t_date, report_type=report_type
            )
            self.current_report_df = df

            # 3. Nạp vào tblReportData
            self.tblReportData.clear()
            if df.empty:
                self.tblReportData.setRowCount(0)
                self.tblReportData.setColumnCount(1)
                self.tblReportData.setHorizontalHeaderLabels(["Thông báo"])
                self.tblReportData.insertRow(0)
                self.tblReportData.setItem(0, 0, QTableWidgetItem("Không tìm thấy dữ liệu trong khoảng thời gian đã chọn."))
                return

            self.tblReportData.setColumnCount(len(df.columns))
            self.tblReportData.setHorizontalHeaderLabels(list(df.columns))
            self.tblReportData.setRowCount(len(df))

            money_cols = {"Tiền hàng chưa thuế", "Tiền thuế GTGT", "Tổng tiền thanh toán", "Đơn giá", "Thành tiền", "Số lượng"}

            for row_idx, record in df.iterrows():
                for col_idx, col_name in enumerate(df.columns):
                    val = record[col_name]
                    item = QTableWidgetItem()
                    if col_name in money_cols:
                        try:
                            fval = float(val) if val is not None else 0.0
                            if col_name == "Số lượng":
                                item.setText(f"{fval:.2f}")
                            else:
                                item.setText(f"{fval:,.2f}")
                            item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                        except Exception:
                            item.setText(str(val) if val is not None else "")
                    elif col_name in ["STT", "Số hóa đơn", "Số HĐ", "Ngày lập", "Ký hiệu", "Mã số thuế bên bán", "Thuế suất (%)", "ĐVT"]:
                        item.setText(str(val) if val is not None else "")
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    else:
                        item.setText(str(val) if val is not None else "")
                        item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

                    self.tblReportData.setItem(row_idx, col_idx, item)

            self.tblReportData.resizeColumnsToContents()
            self.tblReportData.horizontalHeader().setStretchLastSection(True)
        except Exception as ex:
            QMessageBox.critical(self, "Lỗi tổng hợp báo cáo", str(ex))

    def on_export_excel_clicked(self):
        """Mở hộp thoại lưu tệp và kết xuất báo cáo Excel (.xlsx)."""
        if self.current_report_df is None or self.current_report_df.empty:
            QMessageBox.warning(self, "Thông báo", "Không có dữ liệu để xuất báo cáo.")
            return

        report_type = self.cboReportType.currentText()
        f_date = self.dateReportFrom.date().toString("yyyy-MM-dd")
        t_date = self.dateReportTo.date().toString("yyyy-MM-dd")

        default_filename = f"BaoCao_{report_type.replace(' ', '_')}_{f_date}_den_{t_date}.xlsx"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Lưu tệp báo cáo Excel",
            default_filename,
            "Microsoft Excel Files (*.xlsx)"
        )
        if not file_path:
            return

        date_range_str = f"Từ ngày {f_date} đến ngày {t_date}"
        ok, msg = ReportExportService.export_to_excel(
            self.current_report_df,
            file_path,
            report_title=f"{report_type.upper()}",
            date_range_str=date_range_str
        )
        if ok:
            QMessageBox.information(self, "Xuất Excel thành công", msg)
        else:
            QMessageBox.critical(self, "Lỗi xuất báo cáo", msg)
