"""
ui/frm_so_hoa.py - Biểu mẫu Số Hóa và Kiểm Duyệt Song Song (FrmSoHoaTaiLieu)
Thực hiện tiếp nhận tài liệu, tiền xử lý OpenCV, nhận dạng Tesseract OCR trên QThread và kiểm duyệt Dual-pane.
"""
import os
import re
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
from typing import Optional, List, Dict, Any

from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QProgressBar, QSplitter, QGraphicsView,
    QGraphicsScene, QGraphicsPixmapItem, QTableWidget, QTableWidgetItem,
    QDateEdit, QFileDialog, QMessageBox, QFrame, QHeaderView, QRadioButton,
    QButtonGroup, QAbstractItemView
)
from PyQt6.QtGui import QPixmap, QImage, QIcon, QPainter, QPen, QColor
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QDate, QRectF

import config
from core_ocr.adaptive_dictionary import AdaptiveOCRDictionary
from core_ocr.image_preprocessor import ImagePreprocessor
from core_ocr.tesseract_wrapper import TesseractOCRWrapper
from core_ocr.data_extractor import DataExtractor
from models.entities import Invoice, InvoiceItem, UserSession
from services.document_service import DocumentManagerService


class OCRWorkerThread(QThread):
    """Luồng nền xử lý OpenCV và Tesseract OCR (chống đơ giao diện)."""
    progress = pyqtSignal(int, str)
    finished_ocr = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, file_path: str, page_index: int = 0):
        super().__init__()
        self.file_path = file_path
        self.page_index = page_index

    def run(self):
        try:
            self.progress.emit(15, "Đang nạp tệp và phân tách trang...")
            images = ImagePreprocessor.load_document(self.file_path)
            if self.page_index >= len(images):
                self.page_index = 0
            original_img = images[self.page_index]

            self.progress.emit(35, "Đang tiền xử lý ảnh (Grayscale, Denoise, Otsu, Deskew)...")
            proc_path, binary_img, angle = ImagePreprocessor.run_pipeline(self.file_path, self.page_index)

            self.progress.emit(60, "Đang nhận dạng ký tự quang học Tesseract OCR (vie+eng)...")
            raw_text = TesseractOCRWrapper.extract_raw_text(proc_path)
            word_boxes = TesseractOCRWrapper.extract_word_boxes(proc_path)

            self.progress.emit(85, "Đang bóc tách thông tin thông minh (Regex & Bounding Box)...")
            headers = DataExtractor.extract_header_fields(raw_text)
            items = DataExtractor.extract_line_items(
                word_boxes,
                raw_text=raw_text,
                page_image=binary_img
            )

            self.progress.emit(100, "Hoàn tất số hóa!")
            result = {
                "original_img": original_img,
                "proc_path": proc_path,
                "raw_text": raw_text,
                "headers": headers,
                "items": items,
                "angle": angle,
                "total_pages": len(images)
            }
            self.finished_ocr.emit(result)
        except Exception as ex:
            self.failed.emit(str(ex))


class InteractiveDocumentView(QGraphicsView):
    """QGraphicsView nâng cao hỗ trợ cuộn chuột để zoom, kéo chuột để pan và giới hạn zoom."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("graphicsViewImage")
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        # Quản lý tỷ lệ zoom
        self.current_zoom: float = 1.0
        self.min_zoom: float = 0.05
        self.max_zoom: float = 4.0

    def set_zoom_bounds(self, base_scale: float):
        """Thiết lập giới hạn zoom: mặc định zoom toàn cảnh, giới hạn không cho thu nhỏ quá lố."""
        self.current_zoom = base_scale
        # Giới hạn thu nhỏ: không nhỏ hơn 45% mức toàn cảnh (tránh co nhỏ thành chấm li ti)
        self.min_zoom = max(0.04, base_scale * 0.45)
        # Giới hạn phóng to: tối đa 4.5 lần mức toàn cảnh
        self.max_zoom = base_scale * 4.5

    def wheelEvent(self, event):
        """Dùng chuột: scroll lên để zoom in, scroll xuống để zoom out (có giới hạn mức thu/phóng)."""
        delta = event.angleDelta().y()
        if delta == 0:
            return

        factor = 1.15 if delta > 0 else (1.0 / 1.15)
        new_zoom = self.current_zoom * factor

        if self.min_zoom <= new_zoom <= self.max_zoom:
            self.current_zoom = new_zoom
            self.scale(factor, factor)
            event.accept()
        else:
            event.ignore()

    def zoom_in(self):
        """Phóng to tài liệu bằng nút bấm."""
        factor = 1.2
        if self.current_zoom * factor <= self.max_zoom:
            self.current_zoom *= factor
            self.scale(factor, factor)

    def zoom_out(self):
        """Thu nhỏ tài liệu bằng nút bấm."""
        factor = 1.0 / 1.2
        if self.current_zoom * factor >= self.min_zoom:
            self.current_zoom *= factor
            self.scale(factor, factor)

    def fit_page_to_view(self, target_rect: QRectF):
        """Mặc định zoom out ra toàn cảnh trang tài liệu vừa vặn trong khung nhìn."""
        self.resetTransform()
        vp_w = self.viewport().width() - 24
        vp_h = self.viewport().height() - 24
        if vp_w > 50 and vp_h > 50 and target_rect.width() > 0 and target_rect.height() > 0:
            scale_w = vp_w / target_rect.width()
            scale_h = vp_h / target_rect.height()
            base_scale = min(scale_w, scale_h)
            self.set_zoom_bounds(base_scale)
            self.scale(base_scale, base_scale)
        else:
            base_scale = 0.25
            self.set_zoom_bounds(base_scale)
            self.scale(base_scale, base_scale)


class FrmSoHoaTaiLieu(QWidget):
    """Màn hình Số hóa tài liệu và Kiểm duyệt song song Dual-pane (Bảng 2.30)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.current_file_path: Optional[str] = None
        self.current_proc_path: Optional[str] = None
        self.current_doc_id: Optional[int] = None
        self.original_pixmap: Optional[QPixmap] = None
        self.processed_pixmap: Optional[QPixmap] = None
        self.page_images: List[Any] = []
        self.page_pixmaps: List[QPixmap] = []
        self.processed_page_pixmaps: Dict[int, QPixmap] = {}
        self.page_items: List[QGraphicsPixmapItem] = []
        self.page_rects: List[QRectF] = []
        self.rotation_angle: int = 0
        self.raw_ocr_headers: Dict[str, str] = {}
        self._is_updating_table = False

        self.init_ui()

    def init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(16, 16, 16, 16)
        main_layout.setSpacing(12)

        # 1. Thanh công cụ phía trên (Toolbar)
        top_bar = QFrame()
        top_bar.setProperty("class", "card-panel")
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(10, 8, 10, 8)
        top_layout.setSpacing(10)

        # Dropdown chọn trang PDF
        lbl_pdf = QLabel("Trang PDF:")
        lbl_pdf.setStyleSheet("font-weight: 500; color: #1E293B;")
        top_layout.addWidget(lbl_pdf)

        self.cboPdfPages = QComboBox()
        self.cboPdfPages.setObjectName("cboPdfPages")
        self.cboPdfPages.setMinimumWidth(95)
        self.cboPdfPages.setStyleSheet("background-color: #FFFFFF; color: #0F172A; border: 1px solid #CBD5E1; font-weight: 500;")
        self.cboPdfPages.currentIndexChanged.connect(self.on_page_changed)
        top_layout.addWidget(self.cboPdfPages)

        top_layout.addSpacing(10)

        # Nút Tiền xử lý (btnPreprocess)
        self.btnPreprocess = QPushButton(" Tiền xử lý ảnh")
        self.btnPreprocess.setObjectName("btnPreprocess")
        self.btnPreprocess.clicked.connect(self.on_preprocess_clicked)
        self.btnPreprocess.setEnabled(False)
        top_layout.addWidget(self.btnPreprocess)

        # Nút Chạy OCR (btnRunOCR)
        self.btnRunOCR = QPushButton(" Nhận dạng Bóc tách")
        self.btnRunOCR.setObjectName("btnRunOCR")
        self.btnRunOCR.setProperty("class", "btn-primary")
        ocr_icon = os.path.join(config.ICONS_DIR, "ocr.svg")
        if os.path.exists(ocr_icon):
            self.btnRunOCR.setIcon(QIcon(ocr_icon))
        self.btnRunOCR.clicked.connect(self.on_run_ocr_clicked)
        self.btnRunOCR.setEnabled(False)
        top_layout.addWidget(self.btnRunOCR)

        top_layout.addStretch()

        # Tên tệp hiện tại (đặt cạnh nút chọn tệp bên tay phải)
        self.lblCurrentFileName = QLabel("Chưa chọn tệp")
        self.lblCurrentFileName.setStyleSheet("color: #64748B; font-style: italic;")
        top_layout.addWidget(self.lblCurrentFileName)

        # Nút Chọn tệp (btnSelectFile) - ĐẶT SANG BÊN TAY PHẢI
        self.btnSelectFile = QPushButton(" Chọn tệp tài liệu")
        self.btnSelectFile.setObjectName("btnSelectFile")
        self.btnSelectFile.setProperty("class", "btn-primary")
        upload_icon = os.path.join(config.ICONS_DIR, "upload.svg")
        if os.path.exists(upload_icon):
            self.btnSelectFile.setIcon(QIcon(upload_icon))
        self.btnSelectFile.clicked.connect(self.on_select_file_clicked)
        top_layout.addWidget(self.btnSelectFile)

        # Nút Lưu hóa đơn (btnSaveInvoice)
        self.btnSaveInvoice = QPushButton(" Lưu Hóa Đơn")
        self.btnSaveInvoice.setObjectName("btnSaveInvoice")
        self.btnSaveInvoice.setProperty("class", "btn-primary")
        save_icon = os.path.join(config.ICONS_DIR, "save.svg")
        if os.path.exists(save_icon):
            self.btnSaveInvoice.setIcon(QIcon(save_icon))
        self.btnSaveInvoice.clicked.connect(self.on_save_invoice_clicked)
        self.btnSaveInvoice.setEnabled(False)
        top_layout.addWidget(self.btnSaveInvoice)

        main_layout.addWidget(top_bar)

        # Thanh tiến độ OCR (progressBarOCR)
        self.progressBarOCR = QProgressBar()
        self.progressBarOCR.setObjectName("progressBarOCR")
        self.progressBarOCR.setValue(0)
        self.progressBarOCR.setTextVisible(True)
        self.progressBarOCR.setFormat("Sẵn sàng")
        main_layout.addWidget(self.progressBarOCR)

        # 2. Bố cục chia đôi song song Dual-pane (splitterDualPane)
        self.splitterDualPane = QSplitter(Qt.Orientation.Horizontal)
        self.splitterDualPane.setObjectName("splitterDualPane")

        # --- KHUNG BÊN TRÁI: HIỂN THỊ ẢNH CHỨNG TỪ ---
        left_widget = QFrame()
        left_widget.setProperty("class", "card-panel")
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(8, 8, 8, 8)
        left_layout.setSpacing(6)

        # Thanh công cụ khung ảnh
        img_tool_layout = QHBoxLayout()
        img_tool_layout.setSpacing(6)

        self.rdoOriginal = QRadioButton("Ảnh gốc")
        self.rdoOriginal.setChecked(True)
        self.rdoOriginal.toggled.connect(self.on_image_view_mode_changed)
        img_tool_layout.addWidget(self.rdoOriginal)

        self.rdoProcessed = QRadioButton("Ảnh tiền xử lý")
        self.rdoProcessed.toggled.connect(self.on_image_view_mode_changed)
        img_tool_layout.addWidget(self.rdoProcessed)

        img_tool_layout.addStretch()

        self.btnZoomIn = QPushButton("+")
        self.btnZoomIn.setObjectName("btnZoomIn")
        self.btnZoomIn.setToolTip("Phóng to (Cuộn chuột lên)")
        self.btnZoomIn.setFixedSize(34, 30)
        self.btnZoomIn.clicked.connect(self.on_zoom_in)
        img_tool_layout.addWidget(self.btnZoomIn)

        self.btnZoomOut = QPushButton("-")
        self.btnZoomOut.setObjectName("btnZoomOut")
        self.btnZoomOut.setToolTip("Thu nhỏ (Cuộn chuột xuống)")
        self.btnZoomOut.setFixedSize(34, 30)
        self.btnZoomOut.clicked.connect(self.on_zoom_out)
        img_tool_layout.addWidget(self.btnZoomOut)

        self.btnRotate = QPushButton(" Xoay 90°")
        self.btnRotate.setObjectName("btnRotate")
        self.btnRotate.setToolTip("Xoay hình 90 độ")
        self.btnRotate.setFixedSize(92, 30)
        rotate_icon = os.path.join(config.ICONS_DIR, "rotate.svg")
        if os.path.exists(rotate_icon):
            self.btnRotate.setIcon(QIcon(rotate_icon))
        self.btnRotate.clicked.connect(self.on_rotate_clicked)
        img_tool_layout.addWidget(self.btnRotate)

        left_layout.addLayout(img_tool_layout)

        # GraphicsView hiển thị ảnh (graphicsViewImage) - Tự động zoom toàn cảnh, hỗ trợ cuộn và kéo chuột
        self.graphicsViewImage = InteractiveDocumentView()
        self.scene = QGraphicsScene(self)
        self.graphicsViewImage.setScene(self.scene)
        left_layout.addWidget(self.graphicsViewImage)

        self.splitterDualPane.addWidget(left_widget)

        # --- KHUNG BÊN PHẢI: BIỂU MẪU KIỂM DUYỆT THÔNG TIN ---
        right_widget = QFrame()
        right_widget.setProperty("class", "card-panel")
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(10, 10, 10, 10)
        right_layout.setSpacing(10)

        # Phần 1: Thông tin chung hóa đơn (Header)
        lbl_head = QLabel("THÔNG TIN CHUNG HÓA ĐƠN")
        lbl_head.setStyleSheet("font-weight: bold; color: #1E293B; font-size: 10pt;")
        right_layout.addWidget(lbl_head)

        h_grid1 = QHBoxLayout()
        # MST bên bán (txtSellerTaxCode)
        v1 = QVBoxLayout()
        v1.addWidget(QLabel("Mã số thuế bên bán (*):"))
        self.txtSellerTaxCode = QLineEdit()
        self.txtSellerTaxCode.setObjectName("txtSellerTaxCode")
        self.txtSellerTaxCode.setPlaceholderText("10 hoặc 13 chữ số (BR03)")
        v1.addWidget(self.txtSellerTaxCode)
        h_grid1.addLayout(v1, 1)

        # Số hóa đơn (txtInvoiceNumber)
        v2 = QVBoxLayout()
        v2.addWidget(QLabel("Số hóa đơn (*):"))
        self.txtInvoiceNumber = QLineEdit()
        self.txtInvoiceNumber.setObjectName("txtInvoiceNumber")
        self.txtInvoiceNumber.setPlaceholderText("Ví dụ: 0001258")
        v2.addWidget(self.txtInvoiceNumber)
        h_grid1.addLayout(v2, 1)

        # Ký hiệu (txtInvoiceSymbol)
        v3 = QVBoxLayout()
        v3.addWidget(QLabel("Ký hiệu hóa đơn:"))
        self.txtInvoiceSymbol = QLineEdit()
        self.txtInvoiceSymbol.setObjectName("txtInvoiceSymbol")
        self.txtInvoiceSymbol.setPlaceholderText("Ví dụ: 1C23TAA")
        v3.addWidget(self.txtInvoiceSymbol)
        h_grid1.addLayout(v3, 1)

        # Ngày lập (dateInvoice)
        v4 = QVBoxLayout()
        v4.addWidget(QLabel("Ngày lập hóa đơn (*):"))
        self.dateInvoice = QDateEdit()
        self.dateInvoice.setObjectName("dateInvoice")
        self.dateInvoice.setCalendarPopup(True)
        self.dateInvoice.setDisplayFormat("yyyy-MM-dd")
        self.dateInvoice.setDate(QDate.currentDate())
        v4.addWidget(self.dateInvoice)
        h_grid1.addLayout(v4, 1)

        right_layout.addLayout(h_grid1)

        # Tên đơn vị bán (txtSellerName)
        h_grid2 = QHBoxLayout()
        v_sn = QVBoxLayout()
        v_sn.addWidget(QLabel("Đơn vị bán hàng (*):"))
        self.txtSellerName = QLineEdit()
        self.txtSellerName.setObjectName("txtSellerName")
        self.txtSellerName.setPlaceholderText("Tên công ty / đơn vị phát hành")
        v_sn.addWidget(self.txtSellerName)
        h_grid2.addLayout(v_sn, 2)

        # Địa chỉ bên bán (txtSellerAddress)
        v_sa = QVBoxLayout()
        v_sa.addWidget(QLabel("Địa chỉ bên bán:"))
        self.txtSellerAddress = QLineEdit()
        self.txtSellerAddress.setObjectName("txtSellerAddress")
        v_sa.addWidget(self.txtSellerAddress)
        h_grid2.addLayout(v_sa, 2)
        right_layout.addLayout(h_grid2)

        # Bên mua: Tên & MST
        h_grid3 = QHBoxLayout()
        v_bn = QVBoxLayout()
        v_bn.addWidget(QLabel("Đơn vị mua hàng:"))
        self.txtBuyerName = QLineEdit()
        self.txtBuyerName.setObjectName("txtBuyerName")
        v_bn.addWidget(self.txtBuyerName)
        h_grid3.addLayout(v_bn, 2)

        v_bt = QVBoxLayout()
        v_bt.addWidget(QLabel("MST bên mua:"))
        self.txtBuyerTaxCode = QLineEdit()
        self.txtBuyerTaxCode.setObjectName("txtBuyerTaxCode")
        v_bt.addWidget(self.txtBuyerTaxCode)
        h_grid3.addLayout(v_bt, 1)
        right_layout.addLayout(h_grid3)

        # Phần 2: Bảng chi tiết danh mục hàng hóa (tblInvoiceItems)
        tbl_header_layout = QHBoxLayout()
        lbl_items = QLabel("DANH MỤC HÀNG HÓA / DỊCH VỤ")
        lbl_items.setStyleSheet("font-weight: bold; color: #1E293B; font-size: 10pt;")
        tbl_header_layout.addWidget(lbl_items)
        tbl_header_layout.addStretch()

        self.btnAddItemRow = QPushButton(" Thêm dòng")
        self.btnAddItemRow.setObjectName("btnAddItemRow")
        add_icon = os.path.join(config.ICONS_DIR, "add.svg")
        if os.path.exists(add_icon):
            self.btnAddItemRow.setIcon(QIcon(add_icon))
        self.btnAddItemRow.clicked.connect(self.on_add_item_row)
        tbl_header_layout.addWidget(self.btnAddItemRow)

        self.btnDeleteItemRow = QPushButton(" Xóa dòng")
        self.btnDeleteItemRow.setObjectName("btnDeleteItemRow")
        self.btnDeleteItemRow.setProperty("class", "btn-danger")
        del_icon = os.path.join(config.ICONS_DIR, "delete.svg")
        if os.path.exists(del_icon):
            self.btnDeleteItemRow.setIcon(QIcon(del_icon))
        self.btnDeleteItemRow.clicked.connect(self.on_delete_item_row)
        tbl_header_layout.addWidget(self.btnDeleteItemRow)

        right_layout.addLayout(tbl_header_layout)

        self.tblInvoiceItems = QTableWidget()
        self.tblInvoiceItems.setObjectName("tblInvoiceItems")
        self.tblInvoiceItems.setColumnCount(6)
        self.tblInvoiceItems.setHorizontalHeaderLabels([
            "STT", "Tên hàng hóa / Dịch vụ", "ĐVT", "Số lượng", "Đơn giá", "Thành tiền"
        ])
        self.tblInvoiceItems.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.tblInvoiceItems.setColumnWidth(0, 50)
        self.tblInvoiceItems.setColumnWidth(2, 70)
        self.tblInvoiceItems.setColumnWidth(3, 85)
        self.tblInvoiceItems.setColumnWidth(4, 110)
        self.tblInvoiceItems.setColumnWidth(5, 120)
        self.tblInvoiceItems.cellChanged.connect(self.on_table_cell_changed)
        right_layout.addWidget(self.tblInvoiceItems)

        # Phần 3: Tổng hợp tiền tệ (Totals)
        tot_layout = QHBoxLayout()
        tot_layout.setSpacing(10)

        v_st = QVBoxLayout()
        v_st.addWidget(QLabel("Tiền hàng chưa thuế:"))
        self.txtSubTotal = QLineEdit("0")
        self.txtSubTotal.setObjectName("txtSubTotal")
        self.txtSubTotal.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.txtSubTotal.textChanged.connect(self.recalculate_totals_from_inputs)
        v_st.addWidget(self.txtSubTotal)
        tot_layout.addLayout(v_st)

        v_vr = QVBoxLayout()
        v_vr.addWidget(QLabel("Thuế suất (%):"))
        self.txtVatRate = QLineEdit("10.00")
        self.txtVatRate.setObjectName("txtVatRate")
        self.txtVatRate.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.txtVatRate.textChanged.connect(self.recalculate_totals_from_inputs)
        v_vr.addWidget(self.txtVatRate)
        tot_layout.addLayout(v_vr)

        v_va = QVBoxLayout()
        v_va.addWidget(QLabel("Tiền thuế GTGT:"))
        self.txtVatAmount = QLineEdit("0")
        self.txtVatAmount.setObjectName("txtVatAmount")
        self.txtVatAmount.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.txtVatAmount.setReadOnly(True)
        self.txtVatAmount.setStyleSheet("background-color: #F1F5F9; color: #475569; font-weight: 600;")
        v_va.addWidget(self.txtVatAmount)
        tot_layout.addLayout(v_va)

        v_tt = QVBoxLayout()
        v_tt.addWidget(QLabel("Tổng cộng thanh toán:"))
        self.txtTotalAmount = QLineEdit("0")
        self.txtTotalAmount.setObjectName("txtTotalAmount")
        self.txtTotalAmount.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.txtTotalAmount.setReadOnly(True)
        self.txtTotalAmount.setStyleSheet("background-color: #F1F5F9; font-weight: bold; color: #1D4ED8; font-size: 11pt;")
        v_tt.addWidget(self.txtTotalAmount)
        tot_layout.addLayout(v_tt)

        right_layout.addLayout(tot_layout)

        self.splitterDualPane.addWidget(right_widget)
        self.splitterDualPane.setStretchFactor(0, 1)
        self.splitterDualPane.setStretchFactor(1, 1)

        main_layout.addWidget(self.splitterDualPane)

    def on_select_file_clicked(self):
        """Mở hộp thoại chọn tệp tài liệu ảnh/PDF từ máy trạm (UC04)."""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Chọn tệp chứng từ cần số hóa",
            "",
            "Tài liệu hóa đơn (*.jpg *.jpeg *.png *.pdf)"
        )
        if not file_path:
            return

        self.current_file_path = file_path
        file_name = os.path.basename(file_path)
        self.lblCurrentFileName.setText(file_name)

        user = UserSession.get_user()
        uid = user.user_id if user else 1

        try:
            # Lưu tài liệu gốc vào storage/raw/ và bảng documents với status UPLOADED
            self.current_doc_id = DocumentManagerService.create_document_record(
                source_file_path=file_path,
                uploaded_by=uid
            )

            # Reset trạng thái các nút
            self.btnPreprocess.setText(" Tiền xử lý ảnh")
            self.btnPreprocess.setEnabled(True)
            self.btnPreprocess.setStyleSheet("")
            self.btnRunOCR.setEnabled(True)
            self.processed_page_pixmaps.clear()
            self.processed_pixmap = None
            self.raw_ocr_headers = {}

            # Nạp tất cả các trang của tài liệu
            self.page_images = ImagePreprocessor.load_document(file_path)
            self.page_pixmaps = []
            for bgr_img in self.page_images:
                h, w, ch = bgr_img.shape
                bytes_per_line = ch * w
                rgb_img = bgr_img[:, :, ::-1].copy()
                q_img = QImage(rgb_img.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
                self.page_pixmaps.append(QPixmap.fromImage(q_img))

            if self.page_pixmaps:
                self.original_pixmap = self.page_pixmaps[0]

            # Cập nhật danh sách trang trong ComboBox
            self.cboPdfPages.blockSignals(True)
            self.cboPdfPages.clear()
            for i in range(len(self.page_images)):
                self.cboPdfPages.addItem(f"Trang {i + 1}", i)
            self.cboPdfPages.blockSignals(False)

            self.rdoOriginal.setChecked(True)
            # Mặc định zoom out toàn cảnh trang tài liệu
            self.render_document_scene(fit_view=True)

            self.progressBarOCR.setValue(0)
            self.progressBarOCR.setFormat(f"Đã tải {file_name}")
        except Exception as ex:
            QMessageBox.critical(self, "Lỗi tiếp nhận tài liệu", str(ex))

    def on_page_changed(self, index):
        """Thay đổi trang PDF được chọn: Cuộn khung nhìn đến trang tương ứng."""
        if index >= 0 and index < len(self.page_rects):
            target_rect = self.page_rects[index]
            self.graphicsViewImage.centerOn(target_rect.center())

    def render_document_scene(self, fit_view: bool = False):
        """Vẽ toàn bộ các trang tài liệu (xếp dọc từ trên xuống dưới) lên Scene."""
        if not self.page_pixmaps:
            return

        self.scene.clear()
        self.page_items = []
        self.page_rects = []
        current_y = 0.0
        max_w = 0.0
        gap = 25.0

        for i, orig_pix in enumerate(self.page_pixmaps):
            # Chọn ảnh gốc hay ảnh đã tiền xử lý
            if self.rdoProcessed.isChecked() and i in self.processed_page_pixmaps:
                pix = self.processed_page_pixmaps[i]
            else:
                pix = orig_pix

            item = QGraphicsPixmapItem(pix)
            item.setPos(0, current_y)
            self.scene.addItem(item)
            self.page_items.append(item)
            self.page_rects.append(QRectF(0, current_y, float(pix.width()), float(pix.height())))

            if pix.width() > max_w:
                max_w = float(pix.width())

            if i < len(self.page_pixmaps) - 1:
                # Thêm đường gạch đứt ngăn cách giữa các trang
                sep_line = self.scene.addLine(0, current_y + pix.height() + gap / 2, float(pix.width()), current_y + pix.height() + gap / 2)
                sep_line.setPen(QPen(QColor("#CBD5E1"), 1, Qt.PenStyle.DashLine))
                current_y += pix.height() + gap
            else:
                current_y += pix.height()

        self.scene.setSceneRect(0, 0, max_w, current_y)

        if fit_view and self.page_rects:
            # Mặc định zoom out vừa vặn toàn cảnh trang đầu tiên
            self.graphicsViewImage.fit_page_to_view(self.page_rects[0])

    def on_image_view_mode_changed(self):
        """Chuyển đổi giữa chế độ xem Ảnh gốc và Ảnh đã tiền xử lý mà không làm mất vị trí xem."""
        cur_transform = self.graphicsViewImage.transform()
        center = self.graphicsViewImage.mapToScene(self.graphicsViewImage.viewport().rect().center())

        self.render_document_scene(fit_view=False)

        self.graphicsViewImage.setTransform(cur_transform)
        self.graphicsViewImage.centerOn(center)

    def on_zoom_in(self):
        """Phóng to tài liệu."""
        self.graphicsViewImage.zoom_in()

    def on_zoom_out(self):
        """Thu nhỏ tài liệu."""
        self.graphicsViewImage.zoom_out()

    def on_rotate_clicked(self):
        """Xoay khung nhìn tài liệu 90 độ."""
        self.rotation_angle = (self.rotation_angle + 90) % 360
        self.graphicsViewImage.rotate(90)

    def on_preprocess_clicked(self):
        """Kích hoạt thủ công tiền xử lý ảnh OpenCV (UC05)."""
        if not self.current_file_path:
            return

        page_idx = self.cboPdfPages.currentData()
        if page_idx is None:
            page_idx = 0

        # Khóa nút, chuyển sang trạng thái đang xử lý màu xám
        self.btnPreprocess.setEnabled(False)
        self.btnPreprocess.setText(" Đang xử lý...")
        self.btnPreprocess.setStyleSheet("background-color: #E2E8F0; color: #64748B; border: 1px solid #CBD5E1;")
        QApplication.processEvents()

        self.progressBarOCR.setValue(30)
        self.progressBarOCR.setFormat("Đang tiền xử lý ảnh bằng OpenCV...")
        try:
            proc_path, binary, angle = ImagePreprocessor.run_pipeline(self.current_file_path, page_idx)
            self.current_proc_path = proc_path

            # Nạp processed pixmap cho trang tương ứng
            h, w = binary.shape
            q_img = QImage(binary.data, w, h, w, QImage.Format.Format_Grayscale8)
            processed_pixmap = QPixmap.fromImage(q_img)
            self.processed_page_pixmaps[page_idx] = processed_pixmap
            self.processed_pixmap = processed_pixmap

            self.rdoProcessed.setChecked(True)
            self.render_document_scene(fit_view=False)

            if self.current_doc_id:
                DocumentManagerService.update_document_preprocessing(
                    self.current_doc_id, proc_path, status="PREPROCESSED"
                )

            self.progressBarOCR.setValue(100)
            self.progressBarOCR.setFormat("Tiền xử lý hoàn tất!")

            # Ghi nhận "Đã tiền xử lý ảnh" và giữ lock nút xám không cho tương tác
            self.btnPreprocess.setText(" Đã tiền xử lý ảnh")
            self.btnPreprocess.setEnabled(False)
            self.btnPreprocess.setStyleSheet("background-color: #E2E8F0; color: #64748B; border: 1px solid #CBD5E1;")
        except Exception as ex:
            self.progressBarOCR.setValue(0)
            self.btnPreprocess.setText(" Tiền xử lý ảnh")
            self.btnPreprocess.setEnabled(True)
            self.btnPreprocess.setStyleSheet("")
            QMessageBox.critical(self, "Lỗi tiền xử lý ảnh", str(ex))

    def on_run_ocr_clicked(self):
        """Kích hoạt nhận dạng OCR và bóc tách dữ liệu thông minh trên QThread (UC06)."""
        if not self.current_file_path:
            return

        page_idx = self.cboPdfPages.currentData()
        if page_idx is None:
            page_idx = 0

        self.btnRunOCR.setEnabled(False)
        self.btnPreprocess.setEnabled(False)
        self.btnSelectFile.setEnabled(False)
        self.progressBarOCR.setValue(5)
        self.progressBarOCR.setFormat("Khởi động luồng nhận dạng...")

        self.ocr_thread = OCRWorkerThread(self.current_file_path, page_idx)
        self.ocr_thread.progress.connect(self.on_ocr_progress)
        self.ocr_thread.finished_ocr.connect(self.on_ocr_finished)
        self.ocr_thread.failed.connect(self.on_ocr_failed)
        self.ocr_thread.start()

    def on_ocr_progress(self, percent: int, msg: str):
        self.progressBarOCR.setValue(percent)
        self.progressBarOCR.setFormat(f"{percent}% - {msg}")

    def on_ocr_finished(self, result: dict):
        self.btnRunOCR.setEnabled(True)
        # Nếu chưa thực hiện tiền xử lý thì mới kích hoạt lại nút
        if "Đã tiền xử lý ảnh" not in self.btnPreprocess.text():
            self.btnPreprocess.setEnabled(True)
        self.btnSelectFile.setEnabled(True)
        self.btnSaveInvoice.setEnabled(True)

        self.current_proc_path = result["proc_path"]
        # Cập nhật ảnh đã tiền xử lý
        page_idx = self.cboPdfPages.currentData() or 0
        if os.path.exists(self.current_proc_path):
            processed_pixmap = QPixmap(self.current_proc_path)
            self.processed_page_pixmaps[page_idx] = processed_pixmap
            self.processed_pixmap = processed_pixmap
            self.rdoProcessed.setChecked(True)
            self.render_document_scene(fit_view=False)

        # Lưu vết chuỗi OCR thô phần Header để phục vụ tự học khi lưu
        headers = result["headers"]
        self.raw_ocr_headers = headers.get("_raw_headers", {})

        # Điền thông tin header vào biểu mẫu
        self.txtSellerTaxCode.setText(headers.get("seller_tax_code", ""))
        self.txtSellerName.setText(headers.get("seller_name", ""))
        self.txtSellerAddress.setText(headers.get("seller_address", ""))
        self.txtInvoiceNumber.setText(headers.get("invoice_number", ""))
        self.txtInvoiceSymbol.setText(headers.get("invoice_symbol", ""))
        self.txtBuyerTaxCode.setText(headers.get("buyer_tax_code", ""))
        self.txtBuyerName.setText(headers.get("buyer_name", ""))

        inv_date_str = headers.get("invoice_date", "")
        if inv_date_str:
            try:
                qd = QDate.fromString(inv_date_str, "yyyy-MM-dd")
                if qd.isValid():
                    self.dateInvoice.setDate(qd)
            except Exception:
                pass

        # Điền danh mục hàng hóa vào bảng
        items: List[InvoiceItem] = result.get("items", [])
        self.populate_items_table(items)

        # Cập nhật tiền tệ (đồng bộ chuẩn định dạng #,###.## với bảng chi tiết)
        st = headers.get("sub_total", Decimal("0.00"))
        vr = headers.get("vat_rate", Decimal("10.00"))
        va = headers.get("vat_amount", Decimal("0.00"))
        tot = headers.get("total_amount", Decimal("0.00"))

        for field in (self.txtSubTotal, self.txtVatRate, self.txtVatAmount, self.txtTotalAmount):
            field.blockSignals(True)
        try:
            self.txtSubTotal.setText(f"{st:,.2f}")
            self.txtVatRate.setText(f"{vr:.2f}")
            self.txtVatAmount.setText(f"{va:,.2f}")
            self.txtTotalAmount.setText(f"{tot:,.2f}")
        finally:
            for field in (self.txtSubTotal, self.txtVatRate, self.txtVatAmount, self.txtTotalAmount):
                field.blockSignals(False)

        # Cập nhật document sang OCR_EXTRACTED
        if self.current_doc_id:
            DocumentManagerService.update_document_preprocessing(
                self.current_doc_id, self.current_proc_path,
                raw_ocr_text=result["raw_text"],
                status="OCR_EXTRACTED"
            )

        self.progressBarOCR.setValue(100)
        self.progressBarOCR.setFormat("Bóc tách thành công! Vui lòng kiểm duyệt và nhấn Lưu Hóa Đơn.")

    def on_ocr_failed(self, err_msg: str):
        self.btnRunOCR.setEnabled(True)
        self.btnPreprocess.setEnabled(True)
        self.btnSelectFile.setEnabled(True)
        self.progressBarOCR.setValue(0)
        self.progressBarOCR.setFormat("Lỗi bóc tách")
        QMessageBox.critical(self, "Lỗi OCR", f"Quá trình nhận dạng thất bại: {err_msg}")

    def populate_items_table(self, items: List[InvoiceItem]):
        """Nạp danh sách dòng hàng hóa vào QTableWidget và lưu vết chuỗi OCR gốc."""
        self.tblInvoiceItems.blockSignals(True)
        self.tblInvoiceItems.setRowCount(0)
        for row_idx, it in enumerate(items):
            self.tblInvoiceItems.insertRow(row_idx)
            self.tblInvoiceItems.setItem(row_idx, 0, QTableWidgetItem(str(it.line_no or (row_idx + 1))))

            name_item = QTableWidgetItem(it.item_name)
            name_item.setData(Qt.ItemDataRole.UserRole, getattr(it, "_raw_ocr_name", it.item_name))
            self.tblInvoiceItems.setItem(row_idx, 1, name_item)

            unit_val = it.unit or ""
            unit_item = QTableWidgetItem(unit_val)
            unit_item.setData(Qt.ItemDataRole.UserRole, getattr(it, "_raw_ocr_unit", unit_val))
            self.tblInvoiceItems.setItem(row_idx, 2, unit_item)

            self.tblInvoiceItems.setItem(row_idx, 3, QTableWidgetItem(f"{float(it.quantity):.2f}"))
            self.tblInvoiceItems.setItem(row_idx, 4, QTableWidgetItem(f"{float(it.unit_price):,.2f}"))
            self.tblInvoiceItems.setItem(row_idx, 5, QTableWidgetItem(f"{float(it.line_total):,.2f}"))

            # Căn chỉnh hiển thị
            self.tblInvoiceItems.item(row_idx, 0).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tblInvoiceItems.item(row_idx, 2).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tblInvoiceItems.item(row_idx, 3).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tblInvoiceItems.item(row_idx, 4).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tblInvoiceItems.item(row_idx, 5).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.tblInvoiceItems.blockSignals(False)

    def on_add_item_row(self):
        """Thêm một dòng hàng hóa trống vào cuối bảng."""
        self.tblInvoiceItems.blockSignals(True)
        row_idx = self.tblInvoiceItems.rowCount()
        self.tblInvoiceItems.insertRow(row_idx)
        self.tblInvoiceItems.setItem(row_idx, 0, QTableWidgetItem(str(row_idx + 1)))
        self.tblInvoiceItems.setItem(row_idx, 1, QTableWidgetItem("Hàng hóa mới"))
        self.tblInvoiceItems.setItem(row_idx, 2, QTableWidgetItem("Cái"))
        self.tblInvoiceItems.setItem(row_idx, 3, QTableWidgetItem("1.00"))
        self.tblInvoiceItems.setItem(row_idx, 4, QTableWidgetItem("0.00"))
        self.tblInvoiceItems.setItem(row_idx, 5, QTableWidgetItem("0.00"))

        self.tblInvoiceItems.item(row_idx, 0).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tblInvoiceItems.item(row_idx, 2).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tblInvoiceItems.item(row_idx, 3).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.tblInvoiceItems.item(row_idx, 4).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.tblInvoiceItems.item(row_idx, 5).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.tblInvoiceItems.blockSignals(False)
        self.recalculate_totals_from_table()

    def on_delete_item_row(self):
        """Xóa dòng hàng hóa đang được chọn."""
        curr = self.tblInvoiceItems.currentRow()
        if curr >= 0:
            self.tblInvoiceItems.blockSignals(True)
            self.tblInvoiceItems.removeRow(curr)
            # Đánh lại số thứ tự
            for r in range(self.tblInvoiceItems.rowCount()):
                item_0 = self.tblInvoiceItems.item(r, 0)
                if item_0:
                    item_0.setText(str(r + 1))
            self.tblInvoiceItems.blockSignals(False)
            self.recalculate_totals_from_table()

    @staticmethod
    def _parse_number(text: str) -> Decimal:
        """Phân tích chuỗi số an toàn hỗ trợ cả định dạng Việt (1.000,00 / 10.000.000) và quốc tế (10,000,000.00)."""
        t = (text or "").strip().replace(" ", "")
        if not t:
            return Decimal("0.00")

        if "," in t and "." in t:
            if t.rfind(",") > t.rfind("."):
                # Định dạng Việt: 30.000.000,00 -> 30000000.00
                t = t.replace(".", "").replace(",", ".")
            else:
                # Định dạng quốc tế: 10,000,000.00 -> 10000000.00
                t = t.replace(",", "")
        elif "," in t:
            parts = t.rsplit(",", 1)
            if t.count(",") == 1 and len(parts[1]) <= 2:
                # Thập phân Việt: 10,50 -> 10.50
                t = t.replace(",", ".")
            else:
                # Phân cách nghìn: 10,000,000 -> 10000000
                t = t.replace(",", "")
        elif "." in t:
            if t.count(".") > 1:
                # Phân cách nghìn Việt không thập phân: 10.000.000 -> 10000000
                t = t.replace(".", "")

        clean = re.sub(r"[^\d.]", "", t)
        if not clean:
            return Decimal("0.00")

        try:
            return Decimal(clean)
        except (InvalidOperation, ValueError):
            return Decimal("0.00")

    def on_table_cell_changed(self, row, col):
        """Tự động tính lại thành tiền dòng khi chỉnh sửa Số lượng (cột 3) hoặc Đơn giá (cột 4)."""
        if col in [3, 4]:
            self.tblInvoiceItems.blockSignals(True)
            try:
                item_3 = self.tblInvoiceItems.item(row, 3)
                item_4 = self.tblInvoiceItems.item(row, 4)
                qty = self._parse_number(item_3.text() if item_3 else "0")
                price = self._parse_number(item_4.text() if item_4 else "0")
                line_total = round(qty * price, 2)

                item_tot = self.tblInvoiceItems.item(row, 5)
                if item_tot:
                    item_tot.setText(f"{float(line_total):,.2f}")
                else:
                    new_tot = QTableWidgetItem(f"{float(line_total):,.2f}")
                    new_tot.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    self.tblInvoiceItems.setItem(row, 5, new_tot)
            except Exception:
                pass
            finally:
                self.tblInvoiceItems.blockSignals(False)
            self.recalculate_totals_from_table()

    def recalculate_totals_from_table(self):
        """Tính lại tổng tiền hàng, thuế và tổng thanh toán từ danh mục bảng."""
        sub_total = Decimal("0.00")
        for r in range(self.tblInvoiceItems.rowCount()):
            tot_item = self.tblInvoiceItems.item(r, 5)
            if tot_item:
                sub_total += self._parse_number(tot_item.text())

        vat_rate = self._parse_number(self.txtVatRate.text())
        vat_amount = round(sub_total * (vat_rate / Decimal("100")), 2)
        grand_total = sub_total + vat_amount

        for field in (self.txtSubTotal, self.txtVatAmount, self.txtTotalAmount):
            field.blockSignals(True)
        try:
            self.txtSubTotal.setText(f"{sub_total:,.2f}")
            self.txtVatAmount.setText(f"{vat_amount:,.2f}")
            self.txtTotalAmount.setText(f"{grand_total:,.2f}")
        finally:
            for field in (self.txtSubTotal, self.txtVatAmount, self.txtTotalAmount):
                field.blockSignals(False)

    def recalculate_totals_from_inputs(self):
        """Tính tự động Tiền thuế GTGT và Tổng cộng thanh toán từ Tiền hàng chưa thuế và Thuế suất."""
        try:
            sub_total = self._parse_number(self.txtSubTotal.text())
            vat_rate = self._parse_number(self.txtVatRate.text())
            vat_amount = round(sub_total * (vat_rate / Decimal("100")), 2)
            grand_total = sub_total + vat_amount

            for field in (self.txtVatAmount, self.txtTotalAmount):
                field.blockSignals(True)
            try:
                self.txtVatAmount.setText(f"{vat_amount:,.2f}")
                self.txtTotalAmount.setText(f"{grand_total:,.2f}")
            finally:
                for field in (self.txtVatAmount, self.txtTotalAmount):
                    field.blockSignals(False)
        except Exception:
            pass

    def on_save_invoice_clicked(self):
        """Kiểm tra hợp lệ và lưu đồng bộ hóa đơn vào CSDL (UC07, UC08)."""
        if not self.current_doc_id:
            QMessageBox.warning(self, "Cảnh báo", "Chưa có tài liệu tiếp nhận hợp lệ.")
            return

        # Đọc dữ liệu từ form
        seller_mst = self.txtSellerTaxCode.text().strip()
        inv_no = self.txtInvoiceNumber.text().strip()
        inv_sym = self.txtInvoiceSymbol.text().strip()
        seller_name = self.txtSellerName.text().strip()
        seller_addr = self.txtSellerAddress.text().strip()
        buyer_name = self.txtBuyerName.text().strip()
        buyer_mst = self.txtBuyerTaxCode.text().strip()
        inv_date = self.dateInvoice.date().toPyDate()

        # Kiểm tra validation cơ bản
        if not seller_mst:
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập Mã số thuế bên bán (BR03).")
            self.txtSellerTaxCode.setFocus()
            return

        if not inv_no:
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập Số hóa đơn.")
            self.txtInvoiceNumber.setFocus()
            return

        if not seller_name:
            QMessageBox.warning(self, "Thiếu thông tin", "Vui lòng nhập Tên đơn vị bán hàng.")
            self.txtSellerName.setFocus()
            return

        try:
            sub_total = round(self._parse_number(self.txtSubTotal.text()), 2)
            vat_rate = round(self._parse_number(self.txtVatRate.text()), 2)
            vat_amount = round(self._parse_number(self.txtVatAmount.text()), 2)
            total_amount = round(self._parse_number(self.txtTotalAmount.text()), 2)

            # Thu thập các dòng hàng hóa
            items: List[InvoiceItem] = []
            for r in range(self.tblInvoiceItems.rowCount()):
                stt_txt = self.tblInvoiceItems.item(r, 0).text() if self.tblInvoiceItems.item(r, 0) else str(r + 1)
                name_txt = self.tblInvoiceItems.item(r, 1).text() if self.tblInvoiceItems.item(r, 1) else f"Hàng {r+1}"
                unit_txt = self.tblInvoiceItems.item(r, 2).text() if self.tblInvoiceItems.item(r, 2) else ""
                qty_txt = self.tblInvoiceItems.item(r, 3).text() if self.tblInvoiceItems.item(r, 3) else "1.00"
                price_txt = self.tblInvoiceItems.item(r, 4).text() if self.tblInvoiceItems.item(r, 4) else "0.00"
                tot_txt = self.tblInvoiceItems.item(r, 5).text() if self.tblInvoiceItems.item(r, 5) else "0.00"

                item = InvoiceItem(
                    line_no=int(re.sub(r"\D", "", stt_txt) or (r + 1)),
                    item_name=name_txt.strip(),
                    unit=unit_txt.strip(),
                    quantity=round(self._parse_number(qty_txt), 3),
                    unit_price=round(self._parse_number(price_txt), 2),
                    line_total=round(self._parse_number(tot_txt), 2)
                )
                items.append(item)

            user = UserSession.get_user()
            verifier_id = user.user_id if user else 1

            invoice = Invoice(
                doc_id=self.current_doc_id,
                invoice_number=inv_no,
                invoice_symbol=inv_sym,
                invoice_date=inv_date,
                seller_tax_code=seller_mst,
                seller_name=seller_name,
                seller_address=seller_addr,
                buyer_tax_code=buyer_mst,
                buyer_name=buyer_name,
                sub_total=sub_total,
                vat_rate=vat_rate,
                vat_amount=vat_amount,
                total_amount=total_amount,
                verified_by=verifier_id,
                items=items
            )

            new_id = DocumentManagerService.save_verified_invoice(self.current_doc_id, invoice, items)

            # Tự động làm giàu Từ điển hành vi đa cột sau khi hóa đơn được kiểm duyệt (VERIFIED)
            try:
                ocr_dict = AdaptiveOCRDictionary.get_instance()
                raw_h = getattr(self, "raw_ocr_headers", {})

                # 1. Học các trường Header văn bản & ký hiệu
                header_learning_map = [
                    ("seller_name", raw_h.get("seller_name", ""), seller_name),
                    ("seller_address", raw_h.get("seller_address", ""), seller_addr),
                    ("buyer_name", raw_h.get("buyer_name", ""), buyer_name),
                    ("invoice_symbol", raw_h.get("invoice_symbol", ""), inv_sym),
                ]
                for cat, raw_val, ver_val in header_learning_map:
                    if ver_val:
                        ocr_dict.learn_from_verification(raw_val, ver_val, category=cat)

                # 2. Học hồ sơ doanh nghiệp gắn với Mã số thuế bên bán & bên mua
                ocr_dict.learn_tax_profile(seller_mst, seller_name, seller_addr, float(vat_rate))
                if buyer_mst and buyer_name:
                    ocr_dict.learn_tax_profile(buyer_mst, buyer_name)

                # 3. Học danh mục Tên hàng hóa và Đơn vị tính
                for r in range(self.tblInvoiceItems.rowCount()):
                    cell_name = self.tblInvoiceItems.item(r, 1)
                    cell_unit = self.tblInvoiceItems.item(r, 2)
                    if cell_name:
                        ver_name = cell_name.text().strip()
                        raw_name = cell_name.data(Qt.ItemDataRole.UserRole) or ver_name
                        if ver_name:
                            ocr_dict.learn_from_verification(raw_name, ver_name, category="ten_hang_hoa")
                    if cell_unit:
                        ver_unit = cell_unit.text().strip()
                        raw_unit = cell_unit.data(Qt.ItemDataRole.UserRole) or ver_unit
                        if ver_unit:
                            ocr_dict.learn_from_verification(raw_unit, ver_unit, category="dvt")
            except Exception:
                pass

            QMessageBox.information(
                self,
                "Lưu trữ thành công",
                f"Đã lưu chính thức hóa đơn số {inv_no} (Mã định danh: #{new_id}) vào kho chứng từ CSDL."
            )
            self.btnSaveInvoice.setEnabled(False)
            self.progressBarOCR.setFormat(f"Đã lưu thành công hóa đơn #{new_id}")
        except Exception as ex:
            QMessageBox.critical(self, "Lỗi kiểm duyệt hoặc lưu trữ", str(ex))