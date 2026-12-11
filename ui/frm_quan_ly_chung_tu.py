"""
ui/frm_quan_ly_chung_tu.py - Biểu mẫu Quản Lý Kho Chứng Từ (FrmQuanLyChungTu)
Tra cứu, lọc đa tiêu chí, đối chiếu ảnh gốc, xem chi tiết và cập nhật/xóa Master-Detail (UC09, UC10).
"""
import os
from datetime import date
from decimal import Decimal
from typing import Optional, List, Dict, Any

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTableWidget, QTableWidgetItem, QDateEdit,
    QMessageBox, QFrame, QHeaderView, QSplitter, QScrollArea
)
from PyQt6.QtGui import QPixmap, QIcon
from PyQt6.QtCore import Qt, QDate

import config
from models.entities import InvoiceItem
from services.document_service import DocumentManagerService


class FrmQuanLyChungTu(QWidget):
    """Màn hình Quản lý Kho chứng từ và Tra cứu hóa đơn (Bảng 2.32)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.selected_invoice_id: Optional[int] = None
        self.init_ui()
        self.load_invoices()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # 1. Khung bộ lọc tìm kiếm đa tiêu chí (Filter Bar)
        filter_frame = QFrame()
        filter_frame.setProperty("class", "card-panel")
        filter_layout = QHBoxLayout(filter_frame)
        filter_layout.setContentsMargins(10, 8, 10, 8)
        filter_layout.setSpacing(10)

        # Từ khóa tìm kiếm (txtSearchKeyword)
        v_kw = QVBoxLayout()
        v_kw.addWidget(QLabel("Từ khóa (Số HĐ, bên bán, mặt hàng):"))
        self.txtSearchKeyword = QLineEdit()
        self.txtSearchKeyword.setObjectName("txtSearchKeyword")
        self.txtSearchKeyword.setPlaceholderText("Nhập từ khóa cần tìm...")
        self.txtSearchKeyword.returnPressed.connect(self.on_search_clicked)
        v_kw.addWidget(self.txtSearchKeyword)
        filter_layout.addLayout(v_kw, 2)

        # Lọc theo MST bên bán (txtFilterTaxCode)
        v_mst = QVBoxLayout()
        v_mst.addWidget(QLabel("Mã số thuế bên bán:"))
        self.txtFilterTaxCode = QLineEdit()
        self.txtFilterTaxCode.setObjectName("txtFilterTaxCode")
        self.txtFilterTaxCode.setPlaceholderText("Lọc theo MST...")
        self.txtFilterTaxCode.returnPressed.connect(self.on_search_clicked)
        v_mst.addWidget(self.txtFilterTaxCode)
        filter_layout.addLayout(v_mst, 1)

        # Khoảng ngày: Từ ngày (dateFilterFrom)
        v_df = QVBoxLayout()
        v_df.addWidget(QLabel("Từ ngày:"))
        self.dateFilterFrom = QDateEdit()
        self.dateFilterFrom.setObjectName("dateFilterFrom")
        self.dateFilterFrom.setCalendarPopup(True)
        self.dateFilterFrom.setDisplayFormat("yyyy-MM-dd")
        self.dateFilterFrom.setDate(QDate.currentDate().addMonths(-3))
        v_df.addWidget(self.dateFilterFrom)
        filter_layout.addLayout(v_df, 1)

        # Đến ngày (dateFilterTo)
        v_dt = QVBoxLayout()
        v_dt.addWidget(QLabel("Đến ngày:"))
        self.dateFilterTo = QDateEdit()
        self.dateFilterTo.setObjectName("dateFilterTo")
        self.dateFilterTo.setCalendarPopup(True)
        self.dateFilterTo.setDisplayFormat("yyyy-MM-dd")
        self.dateFilterTo.setDate(QDate.currentDate())
        v_dt.addWidget(self.dateFilterTo)
        filter_layout.addLayout(v_dt, 1)

        # Nút Tìm kiếm (btnSearchInvoices)
        v_btn = QVBoxLayout()
        v_btn.addWidget(QLabel(" "))
        h_btn_inner = QHBoxLayout()

        self.btnSearchInvoices = QPushButton(" Tìm kiếm")
        self.btnSearchInvoices.setObjectName("btnSearchInvoices")
        self.btnSearchInvoices.setProperty("class", "btn-primary")
        search_icon = os.path.join(config.ICONS_DIR, "search.svg")
        if os.path.exists(search_icon):
            self.btnSearchInvoices.setIcon(QIcon(search_icon))
        self.btnSearchInvoices.clicked.connect(self.on_search_clicked)
        h_btn_inner.addWidget(self.btnSearchInvoices)

        # Nút Đặt lại (btnResetFilter)
        self.btnResetFilter = QPushButton(" Đặt lại")
        self.btnResetFilter.setObjectName("btnResetFilter")
        refresh_icon = os.path.join(config.ICONS_DIR, "refresh.svg")
        if os.path.exists(refresh_icon):
            self.btnResetFilter.setIcon(QIcon(refresh_icon))
        self.btnResetFilter.clicked.connect(self.on_reset_clicked)
        h_btn_inner.addWidget(self.btnResetFilter)

        v_btn.addLayout(h_btn_inner)
        filter_layout.addLayout(v_btn, 1)

        main_layout.addWidget(filter_frame)

        # 2. Vùng hiển thị dữ liệu Master - Detail chia dọc (Splitter Vertical)
        splitter_main = QSplitter(Qt.Orientation.Vertical)

        # BẢNG MASTER: tblInvoicesMaster
        master_frame = QFrame()
        master_frame.setProperty("class", "card-panel")
        master_layout = QVBoxLayout(master_frame)
        master_layout.setContentsMargins(8, 8, 8, 8)
        master_layout.setSpacing(6)

        m_head_layout = QHBoxLayout()
        m_head_layout.addWidget(QLabel("DANH SÁCH HÓA ĐƠN SỐ HÓA"))
        m_head_layout.addStretch()

        self.btnUpdateInvoice = QPushButton(" Cập nhật")
        self.btnUpdateInvoice.setObjectName("btnUpdateInvoice")
        edit_icon = os.path.join(config.ICONS_DIR, "edit.svg")
        if os.path.exists(edit_icon):
            self.btnUpdateInvoice.setIcon(QIcon(edit_icon))
        self.btnUpdateInvoice.clicked.connect(self.on_update_invoice_clicked)
        self.btnUpdateInvoice.setEnabled(False)
        m_head_layout.addWidget(self.btnUpdateInvoice)

        self.btnDeleteInvoice = QPushButton(" Xóa hóa đơn")
        self.btnDeleteInvoice.setObjectName("btnDeleteInvoice")
        self.btnDeleteInvoice.setProperty("class", "btn-danger")
        del_icon = os.path.join(config.ICONS_DIR, "delete.svg")
        if os.path.exists(del_icon):
            self.btnDeleteInvoice.setIcon(QIcon(del_icon))
        self.btnDeleteInvoice.clicked.connect(self.on_delete_invoice_clicked)
        self.btnDeleteInvoice.setEnabled(False)
        m_head_layout.addWidget(self.btnDeleteInvoice)

        master_layout.addLayout(m_head_layout)

        self.tblInvoicesMaster = QTableWidget()
        self.tblInvoicesMaster.setObjectName("tblInvoicesMaster")
        self.tblInvoicesMaster.setColumnCount(8)
        self.tblInvoicesMaster.setHorizontalHeaderLabels([
            "Mã HĐ", "Số HĐ", "Ký hiệu", "Ngày lập", "MST bán", "Đơn vị bán hàng", "Tổng tiền", "Người duyệt"
        ])
        self.tblInvoicesMaster.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.tblInvoicesMaster.setColumnWidth(0, 70)
        self.tblInvoicesMaster.setColumnWidth(1, 90)
        self.tblInvoicesMaster.setColumnWidth(2, 85)
        self.tblInvoicesMaster.setColumnWidth(3, 95)
        self.tblInvoicesMaster.setColumnWidth(4, 110)
        self.tblInvoicesMaster.setColumnWidth(6, 130)
        self.tblInvoicesMaster.setColumnWidth(7, 130)
        self.tblInvoicesMaster.itemSelectionChanged.connect(self.on_master_row_selected)
        master_layout.addWidget(self.tblInvoicesMaster)

        splitter_main.addWidget(master_frame)

        # PHẦN DƯỚI: CHIA ĐÔI NGANG (Trái: tblItemsDetail, Phải: lblOriginalDocPreview)
        bottom_splitter = QSplitter(Qt.Orientation.Horizontal)

        # Bảng Detail: tblItemsDetail
        detail_frame = QFrame()
        detail_frame.setProperty("class", "card-panel")
        detail_layout = QVBoxLayout(detail_frame)
        detail_layout.setContentsMargins(8, 8, 8, 8)
        detail_layout.addWidget(QLabel("CHI TIẾT DANH MỤC HÀNG HÓA (DETAIL)"))

        self.tblItemsDetail = QTableWidget()
        self.tblItemsDetail.setObjectName("tblItemsDetail")
        self.tblItemsDetail.setColumnCount(6)
        self.tblItemsDetail.setHorizontalHeaderLabels([
            "STT", "Tên hàng hóa / Dịch vụ", "ĐVT", "Số lượng", "Đơn giá", "Thành tiền"
        ])
        self.tblItemsDetail.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tblItemsDetail.setColumnWidth(0, 50)
        self.tblItemsDetail.setColumnWidth(2, 60)
        self.tblItemsDetail.setColumnWidth(3, 80)
        self.tblItemsDetail.setColumnWidth(4, 100)
        self.tblItemsDetail.setColumnWidth(5, 110)
        detail_layout.addWidget(self.tblItemsDetail)
        bottom_splitter.addWidget(detail_frame)

        # Khung đối chiếu chứng từ gốc: lblOriginalDocPreview
        preview_frame = QFrame()
        preview_frame.setProperty("class", "card-panel")
        preview_layout = QVBoxLayout(preview_frame)
        preview_layout.setContentsMargins(8, 8, 8, 8)
        preview_layout.addWidget(QLabel("ĐỐI CHIẾU CHỨNG TỪ GỐC LIÊN KẾT"))

        self.scrollAreaPreview = QScrollArea()
        self.scrollAreaPreview.setWidgetResizable(True)
        self.lblOriginalDocPreview = QLabel("Chọn hóa đơn ở bảng trên để xem ảnh đối soát.")
        self.lblOriginalDocPreview.setObjectName("lblOriginalDocPreview")
        self.lblOriginalDocPreview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lblOriginalDocPreview.setStyleSheet("color: #64748B; background-color: #F8FAFC;")
        self.scrollAreaPreview.setWidget(self.lblOriginalDocPreview)
        preview_layout.addWidget(self.scrollAreaPreview)

        bottom_splitter.addWidget(preview_frame)
        bottom_splitter.setStretchFactor(0, 3)
        bottom_splitter.setStretchFactor(1, 2)

        splitter_main.addWidget(bottom_splitter)
        splitter_main.setStretchFactor(0, 3)
        splitter_main.setStretchFactor(1, 2)

        main_layout.addWidget(splitter_main)

    def load_invoices(self):
        """Tải danh sách hóa đơn từ CSDL vào tblInvoicesMaster."""
        kw = self.txtSearchKeyword.text().strip() or None
        mst = self.txtFilterTaxCode.text().strip() or None
        f_date = self.dateFilterFrom.date().toPyDate()
        t_date = self.dateFilterTo.date().toPyDate()

        try:
            records = DocumentManagerService.search_invoices(
                keyword=kw, tax_code=mst, from_date=f_date, to_date=t_date
            )
            self.tblInvoicesMaster.setRowCount(0)
            self.tblItemsDetail.setRowCount(0)
            self.lblOriginalDocPreview.setText("Chọn hóa đơn ở bảng trên để xem ảnh đối soát.")
            self.selected_invoice_id = None
            self.btnUpdateInvoice.setEnabled(False)
            self.btnDeleteInvoice.setEnabled(False)

            for row_idx, r in enumerate(records):
                self.tblInvoicesMaster.insertRow(row_idx)
                inv_id = r["invoice_id"]
                tot = Decimal(str(r["total_amount"]))

                self.tblInvoicesMaster.setItem(row_idx, 0, QTableWidgetItem(f"#{inv_id}"))
                self.tblInvoicesMaster.setItem(row_idx, 1, QTableWidgetItem(r["invoice_number"]))
                self.tblInvoicesMaster.setItem(row_idx, 2, QTableWidgetItem(r["invoice_symbol"] or ""))
                self.tblInvoicesMaster.setItem(row_idx, 3, QTableWidgetItem(str(r["invoice_date"])))
                self.tblInvoicesMaster.setItem(row_idx, 4, QTableWidgetItem(r["seller_tax_code"]))
                self.tblInvoicesMaster.setItem(row_idx, 5, QTableWidgetItem(r["seller_name"]))
                self.tblInvoicesMaster.setItem(row_idx, 6, QTableWidgetItem(f"{float(tot):,.2f}"))
                self.tblInvoicesMaster.setItem(row_idx, 7, QTableWidgetItem(r["verifier_name"] or ""))

                # Căn chỉnh
                self.tblInvoicesMaster.item(row_idx, 0).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tblInvoicesMaster.item(row_idx, 1).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tblInvoicesMaster.item(row_idx, 2).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tblInvoicesMaster.item(row_idx, 3).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tblInvoicesMaster.item(row_idx, 4).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tblInvoicesMaster.item(row_idx, 6).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        except Exception as ex:
            QMessageBox.critical(self, "Lỗi nạp dữ liệu", str(ex))

    def on_search_clicked(self):
        self.load_invoices()

    def on_reset_clicked(self):
        self.txtSearchKeyword.clear()
        self.txtFilterTaxCode.clear()
        self.dateFilterFrom.setDate(QDate.currentDate().addMonths(-3))
        self.dateFilterTo.setDate(QDate.currentDate())
        self.load_invoices()

    def on_master_row_selected(self):
        """Xử lý sự kiện khi chọn một dòng trên bảng Master."""
        selected_rows = self.tblInvoicesMaster.selectedItems()
        if not selected_rows:
            return

        row = self.tblInvoicesMaster.currentRow()
        id_str = self.tblInvoicesMaster.item(row, 0).text().replace("#", "")
        try:
            invoice_id = int(id_str)
            self.selected_invoice_id = invoice_id
            self.btnUpdateInvoice.setEnabled(True)
            self.btnDeleteInvoice.setEnabled(True)

            inv_data, items_data, doc_data = DocumentManagerService.get_invoice_detail(invoice_id)
            if not inv_data:
                return

            # Nạp bảng Detail
            self.tblItemsDetail.setRowCount(0)
            for r_idx, it in enumerate(items_data):
                self.tblItemsDetail.insertRow(r_idx)
                qty = float(it["quantity"])
                price = float(it["unit_price"])
                tot = float(it["line_total"])

                self.tblItemsDetail.setItem(r_idx, 0, QTableWidgetItem(str(it["line_no"])))
                self.tblItemsDetail.setItem(r_idx, 1, QTableWidgetItem(it["item_name"]))
                self.tblItemsDetail.setItem(r_idx, 2, QTableWidgetItem(it["unit"] or ""))
                self.tblItemsDetail.setItem(r_idx, 3, QTableWidgetItem(f"{qty:.2f}"))
                self.tblItemsDetail.setItem(r_idx, 4, QTableWidgetItem(f"{price:,.2f}"))
                self.tblItemsDetail.setItem(r_idx, 5, QTableWidgetItem(f"{tot:,.2f}"))

                self.tblItemsDetail.item(r_idx, 0).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tblItemsDetail.item(r_idx, 2).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tblItemsDetail.item(r_idx, 3).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.tblItemsDetail.item(r_idx, 4).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.tblItemsDetail.item(r_idx, 5).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            # Nạp ảnh gốc lên preview
            if doc_data and doc_data.get("file_path"):
                fpath = doc_data["file_path"]
                if os.path.exists(fpath):
                    pix = QPixmap(fpath)
                    if not pix.isNull():
                        scaled_pix = pix.scaledToWidth(450, Qt.TransformationMode.SmoothTransformation)
                        self.lblOriginalDocPreview.setPixmap(scaled_pix)
                    else:
                        self.lblOriginalDocPreview.setText("Tệp ảnh không hợp lệ.")
                else:
                    self.lblOriginalDocPreview.setText("Không tìm thấy tệp chứng từ gốc trên ổ đĩa.")
            else:
                self.lblOriginalDocPreview.setText("Không có đường dẫn chứng từ liên kết.")
        except Exception as ex:
            QMessageBox.critical(self, "Lỗi xem chi tiết", str(ex))

    def on_update_invoice_clicked(self):
        """Lưu lại các thay đổi khi chỉnh sửa trên bảng Detail."""
        if not self.selected_invoice_id:
            return

        reply = QMessageBox.question(
            self,
            "Xác nhận cập nhật",
            f"Bạn có chắc chắn muốn cập nhật thay đổi cho Hóa đơn #{self.selected_invoice_id}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        inv_data, _, _ = DocumentManagerService.get_invoice_detail(self.selected_invoice_id)
        if not inv_data:
            return

        # Thu thập items từ tblItemsDetail
        items: List[InvoiceItem] = []
        sub_total = Decimal("0.00")
        for r in range(self.tblItemsDetail.rowCount()):
            stt = int(self.tblItemsDetail.item(r, 0).text() or (r + 1))
            name = self.tblItemsDetail.item(r, 1).text() if self.tblItemsDetail.item(r, 1) else ""
            unit = self.tblItemsDetail.item(r, 2).text() if self.tblItemsDetail.item(r, 2) else ""
            qty = Decimal(self.tblItemsDetail.item(r, 3).text().replace(",", "") if self.tblItemsDetail.item(r, 3) else "1")
            price = Decimal(self.tblItemsDetail.item(r, 4).text().replace(",", "") if self.tblItemsDetail.item(r, 4) else "0")
            tot = round(qty * price, 2)
            sub_total += tot
            items.append(InvoiceItem(line_no=stt, item_name=name, unit=unit, quantity=qty, unit_price=price, line_total=tot))

        vat_rate = Decimal(str(inv_data.get("vat_rate", 0)))
        vat_amount = round(sub_total * (vat_rate / Decimal("100")), 2)
        total_amount = sub_total + vat_amount

        inv_data["sub_total"] = sub_total
        inv_data["vat_amount"] = vat_amount
        inv_data["total_amount"] = total_amount

        try:
            DocumentManagerService.update_invoice(self.selected_invoice_id, inv_data, items)
            QMessageBox.information(self, "Thành công", f"Đã cập nhật hóa đơn #{self.selected_invoice_id}.")
            self.load_invoices()
        except Exception as ex:
            QMessageBox.critical(self, "Lỗi cập nhật", str(ex))

    def on_delete_invoice_clicked(self):
        """Xóa hóa đơn và danh mục mặt hàng trực thuộc."""
        if not self.selected_invoice_id:
            return

        reply = QMessageBox.warning(
            self,
            "Xác nhận xóa hóa đơn",
            f"Bạn có chắc chắn muốn xóa Hóa đơn #{self.selected_invoice_id} khỏi hệ thống?\n"
            "Toàn bộ các dòng hàng hóa trực thuộc sẽ bị xóa đồng thời.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            try:
                ok = DocumentManagerService.delete_invoice(self.selected_invoice_id)
                if ok:
                    QMessageBox.information(self, "Đã xóa", f"Hóa đơn #{self.selected_invoice_id} đã được xóa thành công.")
                    self.load_invoices()
                else:
                    QMessageBox.warning(self, "Thất bại", "Không thể xóa hóa đơn này.")
            except Exception as ex:
                QMessageBox.critical(self, "Lỗi xóa hóa đơn", str(ex))
