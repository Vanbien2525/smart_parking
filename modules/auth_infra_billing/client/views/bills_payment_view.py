"""Giao diện Hóa đơn & Thanh toán QR/Tiền mặt của Cư dân (3.5 & Workflow 06)."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QAbstractScrollArea,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QScroller,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.auth_infra_billing.billing_period import payment_deadline
from modules.auth_infra_billing.client.controllers.bills_payment import PaymentWorkflow06DialogController, BillsPaymentController
from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.shared.constants import PaymentMethods, TransactionStatus
from modules.monitoring_notify_stats.client.theme.components import (
    SectionCard,
    ToastNotification,
    WrappedTableTextDelegate,
    set_button_variant,
    style_table,
)
from modules.monitoring_notify_stats.client.theme.resident_media import invoice_icon, payment_icon
from modules.monitoring_notify_stats.client.theme.role_shell import (
    apply_resident_emerald_stylesheet, compact_resident_card, emerald_card, resident_phone_dialog_size, resident_scroll_layout,
)
from modules.monitoring_notify_stats.client.theme.tokens import Colors, Fonts


BILL_STATUS = {"chua_thanh_toan": "Chưa thanh toán", "da_thanh_toan": "Đã thanh toán", "qua_han": "Quá hạn"}
_PAYMENT_METHODS = {
    PaymentMethods.CHUYEN_KHOAN_QR.value: "Chuyển khoản",
    "chuyen_khoan": "Chuyển khoản",
    PaymentMethods.TIEN_MAT.value: "Tiền mặt",
}
_TRANSACTION_STATUS = {
    TransactionStatus.CHO_XAC_NHAN.value: "Chờ xác nhận",
    TransactionStatus.THANH_TOAN_THANH_CONG.value: "Thành công",
    "thanh_cong": "Thành công",
    TransactionStatus.GIAO_DICH_LOI_QUA_HAN.value: "Lỗi hoặc quá hạn",
    "loi_qua_han": "Lỗi hoặc quá hạn",
}
_PARKING_TIMEZONE = timezone(timedelta(hours=7))
BILLS_THEME = Path(__file__).resolve().parents[1] / "assets" / "resident-bills.qss"
_UNPAID_COLORS = {
    "chua_thanh_toan": ("#FBF3E1", "#D9B061", "#342915"),
    "qua_han": ("#F7E9D4", "#D9B061", "#713522"),
}
_STATUS_COLUMN = 4
_ROW_PULSE_COLOR = QColor("#EED5A0")
_STATUS_PULSE_COLOR = QColor("#CEA451")


def bill_card(title: str, subtitle: str = "", *, phone_mode: bool = False, icon: QIcon | None = None) -> SectionCard:
    card = (SectionCard(title=title, subtitle=subtitle) if icon is None
            else emerald_card(title, icon, subtitle=subtitle))
    card.setObjectName("ResidentBillCard")
    card.setStyleSheet("")
    card.title_label.setStyleSheet("")
    if phone_mode:
        compact_resident_card(card)
    return card


class _InvoiceRowDelegate(QStyledItemDelegate):
    pulse_lit = False

    def paint(self, painter, option, index):
        background = index.data(Qt.ItemDataRole.BackgroundRole)
        if background and not option.state & QStyle.StateFlag.State_Selected:
            if self.pulse_lit:
                background = _STATUS_PULSE_COLOR if index.column() == _STATUS_COLUMN else _ROW_PULSE_COLOR
            # QSS supplies the cell borders, so paint the invoice tint before the text.
            painter.fillRect(option.rect, background)
        super().paint(painter, option, index)


def _detail_table(headers: list[str], text_column: int, fixed_widths: tuple[int, ...] = ()) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    style_table(table)
    header = table.horizontalHeader()
    header.setSectionsMovable(False)
    header.setStretchLastSection(False)
    header.setMinimumSectionSize(96)
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    for column, width in enumerate(fixed_widths):
        header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
        table.setColumnWidth(column, width)
    header.setSectionResizeMode(text_column, QHeaderView.ResizeMode.Stretch)
    rows = table.verticalHeader()
    rows.setMinimumSectionSize(rows.defaultSectionSize())
    rows.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    table.setTextElideMode(Qt.TextElideMode.ElideNone)
    table.setWordWrap(True)
    table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    delegate = WrappedTableTextDelegate(table)
    if fixed_widths:
        table.setItemDelegate(delegate)
    else:
        table.setItemDelegateForColumn(text_column, delegate)
    return table


def _fit_breakdown_to_rows(table: QTableWidget, *, phone_mode: bool = False) -> None:
    table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    if phone_mode:
        def fit_height(*_args):
            height = table.horizontalHeader().height() + table.verticalHeader().length() + 2 * table.frameWidth()
            if table.horizontalScrollBar().maximum() > 0:
                height += table.horizontalScrollBar().sizeHint().height()
            if height != table.minimumHeight():
                table.setFixedHeight(height)

        table.verticalHeader().sectionResized.connect(fit_height)
        table.horizontalHeader().geometriesChanged.connect(fit_height)
        table.horizontalScrollBar().rangeChanged.connect(fit_height)
        fit_height()
        return

    table.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)
    table.verticalHeader().sectionResized.connect(table.updateGeometry)
    table.horizontalHeader().geometriesChanged.connect(table.updateGeometry)
    table.horizontalScrollBar().rangeChanged.connect(table.updateGeometry)


def _transaction_time(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return "—"
    try:
        timestamp = datetime.fromisoformat(text)
    except ValueError:
        return text
    if timestamp.tzinfo is not None:
        timestamp = timestamp.astimezone(_PARKING_TIMEZONE)
    return timestamp.strftime("%H:%M:%S %d-%m-%Y")


def _transaction_label(value: Any, labels: dict[str, str]) -> str:
    text = str(value or "").strip()
    return labels.get(text.casefold(), text.replace("_", " ")) or "—"


def due_date(invoice):
    date = payment_deadline(invoice.get("ky_thu_thang_nam"))
    return date.strftime("%d/%m/%Y") if date else "—"


def invoice_name(invoice):
    return f"Phí gửi xe {invoice.get('ky_thu_thang_nam') or ''}".strip()


def _fmt_vnd(val: Any) -> str:
    try:
        whole, _, cents = f"{Decimal(str(val or 0)):,.2f}".partition(".")
        whole = whole.replace(",", ".")
        return f"{whole} đ" if cents == "00" else f"{whole},{cents} đ"
    except (InvalidOperation, TypeError, ValueError):
        return "0 đ"


def _amount_or_dash(value: Any) -> str:
    return "—" if value in (None, "") else _fmt_vnd(value)


def _apartment_location(invoice) -> str:
    parts = []
    if invoice.get("toa_nha"):
        parts.append(f"Tòa {invoice['toa_nha']}")
    if invoice.get("so_tang") not in (None, ""):
        parts.append(f"Tầng {invoice['so_tang']}")
    return " · ".join(parts)


def _collector(payment) -> str:
    recorded = " · ".join(str(value) for value in (payment.get("ten_nhan_vien_thu"), payment.get("ma_nhan_vien_code")) if value)
    if recorded:
        return recorded
    if payment.get("ma_nhan_vien_thu") is not None:
        return f"Nhân viên #{payment['ma_nhan_vien_thu']}"
    if (payment.get("hinh_thuc_thanh_toan") in (PaymentMethods.CHUYEN_KHOAN_QR.value, "chuyen_khoan")
            and payment.get("trang_thai_giao_dich") == TransactionStatus.THANH_TOAN_THANH_CONG.value):
        return "Hệ thống QR tự động"
    return "—"


def _add_breakdown(layout: QVBoxLayout, charges: List[Dict[str, Any]], *, phone: bool) -> QTableWidget:
    table = _detail_table(["Khoản mục", "Số lượng", "Đơn giá", "Thành tiền"], text_column=0)
    table.setRowCount(len(charges))
    for row, charge in enumerate(charges):
        values = (str(charge.get("khoan_muc") or ""), str(charge.get("so_luong") or 0),
                  _amount_or_dash(charge.get("don_gia")), _amount_or_dash(charge.get("thanh_tien")))
        for column, value in enumerate(values):
            table.setItem(row, column, QTableWidgetItem(value))
    _fit_breakdown_to_rows(table, phone_mode=phone)
    layout.addWidget(table)
    if any(charge.get("so_luong") and charge.get("don_gia") is None for charge in charges):
        note = QLabel("Hóa đơn này chưa lưu đơn giá cho các khoản được đánh dấu —.")
        note.setWordWrap(True)
        layout.addWidget(note)
    return table


class InvoiceDetailDialog(QDialog):
    """Hộp thoại 3.5.3: Xem chi tiết phân tách hóa đơn, vị trí đỗ & lịch sử giao dịch."""

    def __init__(self, detail: Dict[str, Any], parent: Optional[QWidget] = None, *, pending_action: str | None = "Thanh toán",
                 on_action: Callable[[], None] | None = None) -> None:
        super().__init__(parent)
        phone = bool(getattr(parent, "phone_mode", False))
        manager_finance = parent is not None and bool(parent.property("managerFinance"))
        themed = manager_finance or not getattr(parent, "read_only", False)
        if manager_finance:
            self.setProperty("managerFinance", True)
        elif themed:
            apply_resident_emerald_stylesheet(self, BILLS_THEME, phone_mode=phone)
        if themed:
            self.setWindowIcon(invoice_icon())
        inv = detail.get("invoice") or {}
        self.invoice = {}
        self.action: Optional[QPushButton] = None
        self._pending_action = pending_action
        self._on_action = on_action or self.accept
        self.setWindowTitle(f"Chi tiết Hóa đơn #{inv.get('ma_hoa_don', '')} — Kỳ {inv.get('ky_thu_thang_nam', '')}")
        if phone:
            self.resize(resident_phone_dialog_size(parent))
        else:
            self.setMinimumSize(640, 520)
            self.resize(710, 690)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(12)
        scroll = QScrollArea(self)
        if themed:
            scroll.setObjectName("FinanceInvoiceScroll")
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        if phone:
            QScroller.grabGesture(scroll.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        content = QWidget()
        scroll.setWidget(content)
        scroll.viewport().setAutoFillBackground(False)
        content.setAutoFillBackground(False)
        outer.addWidget(scroll, 1)
        root = QVBoxLayout(content)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)

        apartment = f"Căn hộ {inv.get('ma_can_ho') or '—'}"
        location = _apartment_location(inv)
        heading = " · ".join(value for value in (apartment, location, f"Hóa đơn #{inv.get('ma_hoa_don') or '—'}") if value)
        metadata = root
        if themed:
            card = emerald_card(heading, invoice_icon()) if manager_finance else bill_card(heading, phone_mode=phone, icon=invoice_icon())
            card.title_label.setTextFormat(Qt.TextFormat.PlainText)
            card.title_label.setWordWrap(True)
            root.addWidget(card)
            metadata = card.body_layout
        else:
            lbl_head = QLabel(heading)
            lbl_head.setStyleSheet(
                f"font-family: {Fonts.HEADING_FAMILY}; font-size: 16px; font-weight: 700; color: {Colors.TEXT_PRIMARY};"
            )
            lbl_head.setWordWrap(True)
            root.addWidget(lbl_head)

        self.status = QLabel()
        self.status.setWordWrap(themed)
        metadata.addWidget(self.status)
        dates = QLabel(f"Ngày phát hành: {_transaction_time(inv.get('ngay_tao_hoa_don'))}    Hạn thanh toán: {due_date(inv)}")
        dates.setWordWrap(True)
        metadata.addWidget(dates)

        self.totals = QLabel()
        self.totals.setWordWrap(True)
        self.totals.setVisible(bool(inv))
        metadata.addWidget(self.totals)
        tbl_break = _add_breakdown(root, detail.get("breakdown") or [], phone=phone)

        slots = detail.get("owned_slots") or []
        slot_names = ", ".join(f"{s.get('ma_vi_tri')} ({s.get('ma_khu_vuc')})" for s in slots) or "Chưa gán vị trí cố định"
        lbl_slots = QLabel(f"Vị trí đỗ đang sở hữu: {slot_names}")
        lbl_slots.setWordWrap(True)
        lbl_slots.setStyleSheet(f"font-size: 12.5px; color: {Colors.TEXT_SECONDARY};")
        root.addWidget(lbl_slots)

        self.tbl_transactions = _detail_table(
            ["Thời gian", "Hình thức", "Số tiền", "Trạng thái", "Giao dịch / Biên lai"],
            text_column=4,
            fixed_widths=(144, 104, 96, 104),
        )
        self.tbl_transactions.setMinimumHeight(150)
        if phone:
            for table in (tbl_break, self.tbl_transactions):
                table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
                QScroller.grabGesture(table.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        root.addWidget(self.tbl_transactions, 1)
        btn_close = QPushButton("Đóng")
        set_button_variant(btn_close, "default", "sm")
        btn_close.clicked.connect(self.reject)
        outer.addWidget(btn_close, 0, Qt.AlignmentFlag.AlignRight)
        self.apply_payment_data(detail)

    def apply_payment_data(self, detail: Dict[str, Any]) -> None:
        self.invoice = detail.get("invoice") or self.invoice
        status = self.invoice.get("trang_thai_hoa_don")
        self.status.setText(f"{invoice_name(self.invoice)} · {BILL_STATUS.get(status, '—')}")
        totals = detail.get("totals") or {}
        self.totals.setText(
            f"Tổng phải thu: {_amount_or_dash(self.invoice.get('tong_tien_phai_thu'))} · "
            f"Đã thu: {_amount_or_dash(totals.get('tong_da_thu'))} · Còn phải thu: {_amount_or_dash(totals.get('con_phai_thu'))}"
        )
        txs = detail.get("transactions") or []
        self.tbl_transactions.setRowCount(len(txs))
        for idx, t in enumerate(txs):
            notes = [str(value) for value in (t.get("ma_bien_lai"), t.get("ly_do_loi")) if value]
            if t.get("ma_giao_dich"):
                notes.append(f"Giao dịch #{t['ma_giao_dich']}")
                collector = _collector(t)
                if collector != "—":
                    notes.append(f"Người thu: {collector}")
            values = (
                _transaction_time(t.get("thoi_gian_giao_dich")),
                _transaction_label(t.get("hinh_thuc_thanh_toan"), _PAYMENT_METHODS),
                _fmt_vnd(t.get("so_tien_thanh_toan")),
                _transaction_label(t.get("trang_thai_giao_dich"), _TRANSACTION_STATUS),
                "\n".join(notes) or "—",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                self.tbl_transactions.setItem(idx, column, item)
        action_text = "Xem biên lai" if status == "da_thanh_toan" else self._pending_action
        if action_text is None:
            if self.action is not None:
                self.action.hide()
            return
        if self.action is None:
            self.action = set_button_variant(QPushButton(), "primary", "md")
            self.action.clicked.connect(self._on_action)
            self.layout().insertWidget(self.layout().count() - 1, self.action)
        self.action.setText(action_text)
        self.action.show()


class ReceiptDialog(QDialog):
    """Hộp thoại 3.5.4: Xem biên nhận thanh toán thành công."""

    def __init__(self, receipt: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        phone = bool(getattr(parent, "phone_mode", False))
        manager_finance = parent is not None and bool(parent.property("managerFinance"))
        icon = invoice_icon()
        if manager_finance:
            self.setProperty("managerFinance", True)
        self.setWindowIcon(icon)
        apply_resident_emerald_stylesheet(self, BILLS_THEME, phone_mode=phone)
        self.setWindowTitle(f"Biên nhận Thanh toán — {receipt.get('ma_bien_lai', '')}")
        if phone:
            self.resize(resident_phone_dialog_size(parent))
        else:
            self.setMinimumWidth(640)
            self.resize(740, 620)
        root = resident_scroll_layout(self)
        self.findChild(QScrollArea, "ResidentPageScroll").setFrameShape(QFrame.Shape.NoFrame)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        card = bill_card(
            title="BIÊN NHẬN THANH TOÁN PHÍ GỬI XE",
            subtitle=f"Mã biên lai: {receipt.get('ma_bien_lai') or '-'}",
            phone_mode=phone,
            icon=icon,
        )
        apartment = str(receipt.get("ma_can_ho") or "—")
        if location := _apartment_location(receipt):
            apartment = f"{apartment} · {location}"
        details = QVBoxLayout() if phone else QHBoxLayout()
        details.setSpacing(16)
        for fields in (
            (("Mã hóa đơn", receipt.get("ma_hoa_don")), ("Căn hộ", apartment),
             ("Kỳ thu", receipt.get("ky_thu_thang_nam")), ("Ngày phát hành", _transaction_time(receipt.get("ngay_tao_hoa_don"))),
             ("Hạn thanh toán", due_date(receipt)), ("Tổng phải thu", _amount_or_dash(receipt.get("tong_tien_phai_thu"))),
             ("Tổng đã thu", _amount_or_dash(receipt.get("tong_da_thu"))),
             ("Còn phải thu", _amount_or_dash(receipt.get("con_phai_thu")))),
            (("Mã giao dịch", receipt.get("ma_giao_dich")),
             ("Hình thức", _transaction_label(receipt.get("hinh_thuc_thanh_toan"), _PAYMENT_METHODS)),
             ("Số tiền lần thu", _amount_or_dash(receipt.get("so_tien_thanh_toan"))),
             ("Thời gian thu", _transaction_time(receipt.get("thoi_gian_giao_dich"))),
             ("Người thu", _collector(receipt)),
             ("Trạng thái giao dịch", _transaction_label(receipt.get("trang_thai_giao_dich"), _TRANSACTION_STATUS)),
             ("Trạng thái hóa đơn", BILL_STATUS.get(receipt.get("trang_thai_hoa_don"), "—"))),
        ):
            form = QFormLayout()
            if phone:
                form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            for label, val in fields:
                value = QLabel(str(val if val is not None else "—"))
                value.setTextFormat(Qt.TextFormat.PlainText)
                value.setWordWrap(True)
                form.addRow(label, value)
            details.addLayout(form, 1)
        card.body_layout.addLayout(details)
        root.addWidget(card)
        if charges := receipt.get("breakdown"):
            fees = bill_card("Chi tiết các khoản phí", phone_mode=phone, icon=icon)
            table = _add_breakdown(fees.body_layout, charges, phone=phone)
            if phone:
                table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
                QScroller.grabGesture(table.viewport(), QScroller.ScrollerGestureType.TouchGesture)
            root.addWidget(fees)
        root.addStretch()

        btn_close = QPushButton("Đóng")
        set_button_variant(btn_close, "primary", "sm")
        btn_close.clicked.connect(self.accept)
        footer = QHBoxLayout()
        footer.setContentsMargins(18, 0, 18, 14)
        footer.addStretch()
        footer.addWidget(btn_close)
        self.layout().addLayout(footer)


class PaymentWorkflow06Dialog(QDialog):
    """Dialog Thanh toán Workflow 06: Chuyển khoản QR (Yes/No) hoặc Tiền mặt."""

    def __init__(
        self,
        invoice: Dict[str, Any],
        socket_client: Optional[SocketClient] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.phone_mode = bool(getattr(parent, "phone_mode", False))
        apply_resident_emerald_stylesheet(self, BILLS_THEME, phone_mode=self.phone_mode)
        self.invoice = invoice
        self.controller = PaymentWorkflow06DialogController(self, socket_client)
        self._ma_giao_dich: Optional[int] = None
        self._remaining_seconds: int = 300
        self.payment_completed = False

        self.setWindowTitle(f"Thanh toán Hóa đơn #{invoice.get('ma_hoa_don')}")
        self.setWindowIcon(payment_icon())
        if self.phone_mode:
            self.resize(resident_phone_dialog_size(parent))
        else:
            self.setMinimumSize(480, 520)
        self.setModal(True)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._on_tick)

        self._build_ui()

    def _build_ui(self) -> None:
        root = resident_scroll_layout(self) if self.phone_mode else QVBoxLayout(self)
        root.setContentsMargins(*(12, 12, 12, 12) if self.phone_mode else (18, 16, 18, 16))
        root.setSpacing(12)

        lbl_sum = QLabel(
            f"Hóa đơn #{self.invoice.get('ma_hoa_don')} · Kỳ {self.invoice.get('ky_thu_thang_nam')} · "
            f"Số tiền: {_fmt_vnd(self.invoice.get('tong_tien_phai_thu'))}"
        )
        lbl_sum.setObjectName("PaymentSummary")
        lbl_sum.setWordWrap(True)
        root.addWidget(lbl_sum)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_method_page())
        self.stack.addWidget(self._build_qr_page())
        self.stack.addWidget(self._build_cash_page())
        root.addWidget(self.stack, 1)

    def _build_method_page(self) -> QWidget:
        card = bill_card(
            title="Chọn hình thức thanh toán",
            subtitle="Chuyển khoản QR hoặc Tiền mặt tại phòng bảo vệ",
            phone_mode=self.phone_mode,
            icon=payment_icon(),
        )
        self.btn_choose_qr = QPushButton("Chuyển khoản QR" if self.phone_mode else "Chuyển khoản & Hiển thị mã QR (Trực tuyến)")
        set_button_variant(self.btn_choose_qr, "primary", "md")
        self.btn_choose_qr.clicked.connect(self.controller._start_qr_payment)

        self.btn_choose_cash = QPushButton("Tiền mặt tại phòng bảo vệ" if self.phone_mode else
                                           "Tiền mặt (Đến phòng bảo vệ nộp tiền & nhận biên lai)")
        set_button_variant(self.btn_choose_cash, "teal", "md")
        self.btn_choose_cash.clicked.connect(lambda: self.stack.setCurrentIndex(2))

        card.body_layout.addWidget(self.btn_choose_qr)
        card.body_layout.addWidget(self.btn_choose_cash)
        card.body_layout.addStretch(1)
        return card

    def _build_qr_page(self) -> QWidget:
        card = bill_card(
            title="Quét mã QR thanh toán",
            subtitle="Vui lòng quét mã trong thời gian hiệu lực (5 phút)",
            phone_mode=self.phone_mode,
            icon=payment_icon(),
        )
        self.lbl_qr_image = QLabel("Đang tạo mã QR...")
        self.lbl_qr_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_qr_image.setMinimumSize(230, 230)
        self.lbl_qr_image.setStyleSheet(
            f"background: #FFFFFF; border: 1px solid {Colors.BORDER}; border-radius: 10px; padding: 8px;"
        )
        self.lbl_countdown = QLabel("Hiệu lực còn lại: 05:00")
        self.lbl_countdown.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_countdown.setObjectName("PaymentCountdown")
        self.lbl_qr_code_text = QLabel("")
        self.lbl_qr_code_text.setWordWrap(True)
        self.lbl_qr_code_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_qr_code_text.setObjectName("PaymentCode")

        card.body_layout.addWidget(self.lbl_qr_image, 0, Qt.AlignmentFlag.AlignCenter)
        card.body_layout.addWidget(self.lbl_countdown)
        card.body_layout.addWidget(self.lbl_qr_code_text)

        row = QVBoxLayout() if self.phone_mode else QHBoxLayout()
        self.btn_qr_fail = QPushButton("Mô phỏng lỗi / Quá hạn (No)")
        set_button_variant(self.btn_qr_fail, "danger", "sm")
        self.btn_qr_fail.clicked.connect(lambda: self.controller._complete_qr("loi_qua_han"))

        self.btn_qr_success = QPushButton("Xác nhận đã quét thanh toán (Yes)")
        set_button_variant(self.btn_qr_success, "success", "md")
        self.btn_qr_success.clicked.connect(lambda: self.controller._complete_qr("thanh_cong"))

        row.addWidget(self.btn_qr_fail)
        row.addWidget(self.btn_qr_success)
        card.body_layout.addLayout(row)
        return card

    def _build_cash_page(self) -> QWidget:
        card = bill_card(
            title="Thanh toán tiền mặt tại phòng bảo vệ",
            subtitle="Hướng dẫn quy trình nộp tiền mặt",
            phone_mode=self.phone_mode,
            icon=payment_icon(),
        )
        lbl = QLabel(
            f"1. Vui lòng mang mã hóa đơn #{self.invoice.get('ma_hoa_don')} đến Phòng Bảo Vệ / Ban Quản Lý.\n"
            f"2. Nộp số tiền {_fmt_vnd(self.invoice.get('tong_tien_phai_thu'))} cho nhân viên trực.\n"
            "3. Nhân viên sẽ xác nhận thu tiền trên hệ thống và cấp mã biên lai (BL-TM-...).\n"
            "4. Sau khi nộp, bấm 'Làm mới danh sách' để xem biên lai."
        )
        lbl.setWordWrap(True)
        lbl.setStyleSheet(f"font-size: 13px; color: {Colors.TEXT_PRIMARY}; line-height: 1.5; border: none;")
        card.body_layout.addWidget(lbl)
        card.body_layout.addStretch(1)

        row = QHBoxLayout()
        btn_back = QPushButton("Quay lại chọn hình thức")
        set_button_variant(btn_back, "default", "sm")
        btn_back.clicked.connect(lambda: self.stack.setCurrentIndex(0))
        btn_done = QPushButton("Đã hiểu")
        set_button_variant(btn_done, "primary", "sm")
        btn_done.clicked.connect(self.accept)
        row.addWidget(btn_back)
        row.addStretch(1)
        row.addWidget(btn_done)
        card.body_layout.addLayout(row)
        return card

    def _on_tick(self) -> None:
        self._remaining_seconds = max(0, self._remaining_seconds - 1)
        self._update_countdown_label()
        if self._remaining_seconds <= 0:
            self._timer.stop()
            self.controller._complete_qr("loi_qua_han")

    def _update_countdown_label(self) -> None:
        mins, secs = divmod(self._remaining_seconds, 60)
        self.lbl_countdown.setText(f"Hiệu lực còn lại: {mins:02d}:{secs:02d}")


    def closeEvent(self, event: object) -> None:
        self._timer.stop()
        super().closeEvent(event)  # type: ignore[arg-type]


class BillsPaymentView(QWidget):
    """Màn hình 3.5: Hóa đơn gửi xe của Cư dân & Thanh toán Workflow 06."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        parent: Optional[QWidget] = None,
        *, phone_mode: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ResidentBills")
        self.phone_mode = phone_mode
        apply_resident_emerald_stylesheet(self, BILLS_THEME, phone_mode=phone_mode)
        self.controller = BillsPaymentController(self, socket_client)
        self._invoices: List[Dict[str, Any]] = []
        self.invoice_detail: Optional[InvoiceDetailDialog] = None
        self._has_unpaid_invoices = False
        self._row_pulse = QTimer(self)
        self._row_pulse.setInterval(750)
        self._row_pulse.timeout.connect(self._toggle_row_pulse)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(*(12, 12, 12, 12) if self.phone_mode else (24, 22, 24, 22))
        root.setSpacing(16)
        card = bill_card("Danh sách hóa đơn", phone_mode=self.phone_mode, icon=invoice_icon())

        bar = QVBoxLayout() if self.phone_mode else QHBoxLayout()
        bar.setSpacing(8)
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Tìm theo mã hóa đơn hoặc kỳ thu (VD: 11/2026)...")
        self.cbo_status = QComboBox()
        self.cbo_status.addItem("Tất cả trạng thái", "")
        self.cbo_status.addItem("Chưa thanh toán", "chua_thanh_toan")
        self.cbo_status.addItem("Đã thanh toán", "da_thanh_toan")
        self.cbo_status.addItem("Quá hạn", "qua_han")
        self.cbo_status.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.cbo_status.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        self.btn_search = QPushButton("Tìm kiếm")
        set_button_variant(self.btn_search, "primary", "sm")
        self.btn_search.clicked.connect(self.controller.search_invoices)

        self.txt_search.returnPressed.connect(self.controller.search_invoices)
        self.cbo_status.currentIndexChanged.connect(self.controller.search_invoices)
        bar.addWidget(self.txt_search, 0 if self.phone_mode else 1)
        if self.phone_mode:
            filters = QHBoxLayout()
            filters.addWidget(self.cbo_status)
            filters.addWidget(self.btn_search, 1)
            bar.addLayout(filters)
        else:
            bar.addWidget(self.cbo_status)
            bar.addWidget(self.btn_search)
        card.body_layout.addLayout(bar)

        self.tbl_invoices = QTableWidget(0, 5)
        self.tbl_invoices.setHorizontalHeaderLabels(
            ["Mã hóa đơn", "Kỳ thu", "Tên hóa đơn", "Tổng tiền", "Trạng thái"]
        )
        style_table(self.tbl_invoices)
        self._invoice_delegate = _InvoiceRowDelegate(self.tbl_invoices)
        self.tbl_invoices.setItemDelegate(self._invoice_delegate)
        header = self.tbl_invoices.horizontalHeader()
        header.setSectionsMovable(False)
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(64 if self.phone_mode else 128)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        if self.phone_mode:
            self.tbl_invoices.setColumnHidden(0, True)
            self.tbl_invoices.setColumnHidden(2, True)
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
            header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
            self.tbl_invoices.setColumnWidth(1, 66)
            self.tbl_invoices.setColumnWidth(3, 86)
            header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
            QScroller.grabGesture(self.tbl_invoices.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        else:
            header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tbl_invoices.verticalHeader().setMinimumSectionSize(42)
        self.tbl_invoices.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_invoices.setWordWrap(True)
        self.tbl_invoices.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.tbl_invoices.cellClicked.connect(lambda _r, _c: self.controller._open_detail())
        card.body_layout.addWidget(self.tbl_invoices, 1)
        root.addWidget(card, 1)

    def refresh_data(self) -> None:
        self.controller.search_invoices()
        self.controller.refresh_invoice_detail()

    def search_invoices(self) -> None:
        return self.controller.search_invoices()

    def set_invoices(self, items: List[Dict[str, Any]]) -> None:
        self._invoices = items
        self._has_unpaid_invoices = False
        self.tbl_invoices.setRowCount(len(items))
        for idx, inv in enumerate(items):
            status = str(inv.get("trang_thai_hoa_don") or "chua_thanh_toan")
            values = (
                str(inv.get("ma_hoa_don") or "—"),
                str(inv.get("ky_thu_thang_nam") or "—"),
                invoice_name(inv),
                _fmt_vnd(inv.get("tong_tien_phai_thu")),
                BILL_STATUS.get(status, status),
            )
            unpaid = _UNPAID_COLORS.get(status)
            self._has_unpaid_invoices |= unpaid is not None
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if unpaid:
                    row_color, status_color, status_text = unpaid
                    item.setBackground(QColor(status_color if column == _STATUS_COLUMN else row_color))
                    if column in (1, 3, _STATUS_COLUMN):
                        font = self.tbl_invoices.font()
                        font.setBold(True)
                        item.setFont(font)
                    if column == _STATUS_COLUMN:
                        item.setForeground(QColor(status_text))
                self.tbl_invoices.setItem(idx, column, item)
        self._sync_row_pulse()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_row_pulse()

    def hideEvent(self, event) -> None:
        self._row_pulse.stop()
        self._invoice_delegate.pulse_lit = False
        super().hideEvent(event)

    def _sync_row_pulse(self) -> None:
        if self.isVisible() and self._has_unpaid_invoices:
            if not self._row_pulse.isActive():
                self._row_pulse.start()
                self._toggle_row_pulse()
        else:
            self._row_pulse.stop()
            self._invoice_delegate.pulse_lit = False

    def _toggle_row_pulse(self) -> None:
        self._invoice_delegate.pulse_lit = not self._invoice_delegate.pulse_lit
        self.tbl_invoices.viewport().update()

    def _selected_invoice(self) -> Optional[Dict[str, Any]]:
        row = self.tbl_invoices.currentRow()
        if row < 0 or row >= len(self._invoices):
            return None
        return self._invoices[row]


    def _open_payment(self, inv=None) -> None:
        inv = inv or self._selected_invoice()
        if inv is None:
            return
        if inv.get("trang_thai_hoa_don") == "da_thanh_toan":
            ToastNotification.show_toast(
                self, "Hóa đơn này đã được thanh toán.", variant="info", from_top=True,
            )
            return
        dlg = PaymentWorkflow06Dialog(inv, socket_client=self.controller.socket_client, parent=self)
        dlg.exec()
        if dlg.payment_completed:
            ToastNotification.show_toast(
                self, "Thanh toán hóa đơn thành công!", variant="success", from_top=True,
            )
            self.search_invoices()

    def _open_receipt(self) -> None:
        return self.controller._open_receipt()
