"""Màn hình 2.4 Quản lý Ca Trực & Tổng Doanh Thu Theo Ca Làm (Thành viên 5: Ny)."""

from pathlib import Path
from typing import Any, Dict, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCharFormat
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QScrollArea, QTableWidgetItem, QVBoxLayout, QWidget

from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.shared.constants import PaymentMethods, VehicleTypes
from modules.gate_ai_ocr.client.controllers.shift_revenue import ShiftRevenueController
from modules.gate_ai_ocr.client.views.shift_calendar import StaffScheduleCalendar, shift_datetime
from modules.gate_ai_ocr.client.views.shift_table import ShiftTable
from modules.monitoring_notify_stats.client.theme.components import StatCard, set_button_variant
from modules.monitoring_notify_stats.client.theme.resident_media import calendar_icon, invoice_icon, shift_icon
from modules.monitoring_notify_stats.client.theme.role_shell import ArrivalPage, emerald_card


_SHIFT_REVENUE_QSS = Path(__file__).with_name("shift-revenue.qss")
_VISIBLE_TRANSACTION_ROWS = 4


def _format_amount(value) -> str:
    return f"{float(value or 0):,.2f}".rstrip("0").rstrip(".")


class ShiftRevenueView(ArrivalPage):
    """Màn hình 2.4: Theo dõi doanh thu theo ca trực, chi tiết giao dịch & chốt ca."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(_SHIFT_REVENUE_QSS, parent)
        self.controller = ShiftRevenueController(self, socket_client)
        self._current_shift: Dict[str, Any] = {}
        self._selected_shift: Dict[str, Any] = {}
        self._history_id: Optional[str] = None
        self._build_ui()

    def _build_ui(self) -> None:
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setObjectName("ShiftRevenueScroll")
        scroll.setWidgetResizable(True)
        content = QWidget()
        scroll.setWidget(content)
        scroll.viewport().setAutoFillBackground(False)
        content.setAutoFillBackground(False)
        page.addWidget(scroll)

        root = QVBoxLayout(content)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(12)

        shift_card = emerald_card("Ca làm việc", shift_icon())
        self.lbl_shift_name = shift_card.title_label
        self.lbl_shift_name.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_shift_name.setWordWrap(True)
        self.badge_shift_status = QLabel()
        self.badge_shift_status.setObjectName("ShiftStatus")
        self.badge_shift_status.hide()
        shift_card.add_header_widget(self.badge_shift_status)

        self.btn_close_shift = QPushButton("Kết thúc ca")
        self.btn_close_shift.setObjectName("CloseShift")
        self.btn_close_shift.setEnabled(False)
        set_button_variant(self.btn_close_shift, "warning", "sm")
        self.btn_close_shift.clicked.connect(self.controller._on_close_shift_clicked)
        shift_card.add_header_widget(self.btn_close_shift)

        self.lbl_closed_shift = QLabel()
        self.lbl_closed_shift.setObjectName("ClosedShiftNote")
        self.lbl_closed_shift.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_closed_shift.setWordWrap(True)
        self.lbl_closed_shift.hide()
        shift_card.body_layout.addWidget(self.lbl_closed_shift)
        root.addWidget(shift_card)

        # 4 Thẻ KPI
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self.card_total = StatCard("Tổng doanh thu ca", "0 đ", "Tiền thu vãng lai trong ca")
        self.card_cash = StatCard("Thu tiền mặt", "0 đ", "Thanh toán trực tiếp tại chốt")
        self.card_qr = StatCard("Thu chuyển khoản QR", "0 đ", "Quét mã QR tại cổng ra")
        self.card_turns = StatCard("Lượt xe vãng lai đã thu", "0", "0 Ô tô · 0 Xe máy · 0 Cư dân")
        self.card_total.setObjectName("ShiftTotalCard")
        for card in (self.card_total, self.card_cash, self.card_qr, self.card_turns):
            card.setStyleSheet("")
            for label, name in ((card.lbl_title, "ShiftStatTitle"), (card.lbl_value, "ShiftStatValue"),
                                (card.lbl_sub, "ShiftStatCaption")):
                label.setStyleSheet("")
                label.setObjectName(name)
            card.lbl_title.setWordWrap(True)
            card.lbl_sub.setWordWrap(True)
            kpi_row.addWidget(card, 1)
        root.addLayout(kpi_row)

        # Bảng trên: Chi tiết giao dịch trong ca đang chọn
        tx_card = emerald_card("Giao dịch thu phí vãng lai", invoice_icon())
        tx_card.layout().setContentsMargins(18, 12, 18, 12)
        self.tbl_transactions = ShiftTable(
            ["Mã tham chiếu", "Thời gian ra", "Biển số xe", "Loại xe", "Phương thức", "Số tiền thu"]
        )
        self.tbl_transactions.horizontalHeaderItem(5).setTextAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        self.tbl_transactions.verticalHeader().setDefaultSectionSize(38)
        self.tbl_transactions.setStyleSheet("")
        tx_card.body_layout.addWidget(self.tbl_transactions, 1)
        root.addWidget(tx_card)
        self.tbl_transactions.horizontalHeader().geometriesChanged.connect(self._fit_transaction_height)
        self.tbl_transactions.horizontalScrollBar().rangeChanged.connect(self._fit_transaction_height)
        self._fit_transaction_height()

        hist_card = emerald_card("Lịch làm việc", calendar_icon())
        hist_card.layout().setContentsMargins(18, 12, 18, 12)
        self.schedule = StaffScheduleCalendar(show_day_header=False)
        self.schedule.btn_today.setObjectName("ShiftToday")
        hist_card.add_header_widget(self.schedule.btn_today)
        self.schedule.table.setStyleSheet("")
        weekend = QTextCharFormat()
        weekend.setForeground(QColor("#805619"))
        for day in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
            self.schedule.calendar.setWeekdayTextFormat(day, weekend)
        self.schedule.month_changed.connect(self.controller.refresh_schedule)
        self.schedule.shift_selected.connect(self._on_shift_selected)
        hist_card.body_layout.addWidget(self.schedule, 1)
        root.addWidget(hist_card, 1)

    def _fit_transaction_height(self) -> None:
        table = self.tbl_transactions
        header_height = table.horizontalHeader().sizeHint().height()
        rows_height = _VISIBLE_TRANSACTION_ROWS * table.verticalHeader().defaultSectionSize()
        height = header_height + rows_height + 2 * table.frameWidth()
        scroll_bar = table.horizontalScrollBar()
        if scroll_bar.maximum() > 0:
            height += scroll_bar.sizeHint().height()
        if table.minimumHeight() != height:
            table.setFixedHeight(height)

    def refresh_data(self, ma_ca_lam_viec: Optional[str] = None) -> None:
        self.controller.refresh_data(ma_ca_lam_viec or self._history_id)
        self.controller.refresh_schedule()

    def apply_shift_data(self, data: Dict[str, Any]) -> None:
        self._current_shift = dict(data.get("current_shift") or {})
        self._selected_shift = dict(data.get("selected_shift") or self._current_shift)
        kpi = data.get("kpi") or {}
        transactions = list(data.get("transactions") or [])

        sel = self._selected_shift
        self.lbl_shift_name.setText(str(sel.get("ten_ca") or sel.get("ma_ca_lam_viec") or "Ca làm việc"))
        status = str(sel.get("trang_thai_ca") or "dang_mo")
        is_open = status == "dang_mo"
        self.badge_shift_status.setText({"dang_mo": "ĐANG MỞ", "chua_chot": "CHƯA CHỐT CA", "da_dong": "ĐÃ CHỐT CA"}.get(status, "—"))
        self.badge_shift_status.setProperty("shiftOpen", is_open)
        self.badge_shift_status.style().unpolish(self.badge_shift_status)
        self.badge_shift_status.style().polish(self.badge_shift_status)
        self.badge_shift_status.setVisible(bool(sel))
        self.btn_close_shift.setEnabled(
            self._current_shift.get("trang_thai_ca") in ("dang_mo", "chua_chot")
            and sel.get("ma_ca_lam_viec") == self._current_shift.get("ma_ca_lam_viec")
        )
        closed = status == "da_dong"
        self.lbl_closed_shift.setVisible(closed)
        if closed:
            starts = shift_datetime(sel.get("gio_bat_dau"))
            ends = shift_datetime(sel.get("gio_ket_thuc"))
            actual = " – ".join(moment.strftime("%H:%M %d/%m/%Y") for moment in (starts, ends) if moment)
            note = sel.get("ghi_chu_ban_giao") or "—"
            self.lbl_closed_shift.setText(
                f"{sel.get('ho_ten') or 'Nhân viên'} · {actual}\nGhi chú bàn giao: {note}"
            )

        self.card_total.set_value(f"{_format_amount(kpi.get('tong_doanh_thu'))} đ")
        self.card_cash.set_value(f"{_format_amount(kpi.get('doanh_thu_tien_mat'))} đ")
        self.card_qr.set_value(f"{_format_amount(kpi.get('doanh_thu_qr'))} đ")
        self.card_turns.set_value(
            str(int(kpi.get("so_luot_thu_phi") or 0)),
            f"{int(kpi.get('so_luot_oto_vang_lai') or 0)} Ô tô · "
            f"{int(kpi.get('so_luot_xemay_vang_lai') or 0)} Xe máy · "
            f"{int(kpi.get('so_luot_xe_cu_dan') or 0)} Cư dân",
        )

        self.tbl_transactions.setRowCount(len(transactions))
        for i, tx in enumerate(transactions):
            vtype = "Ô tô" if tx.get("ma_loai_xe") == VehicleTypes.O_TO.value else "Xe máy"
            is_qr = tx.get("phuong_thuc_thanh_toan") == PaymentMethods.CHUYEN_KHOAN_QR.value
            method = "Chuyển khoản" if is_qr else "Tiền mặt"
            self.tbl_transactions.setItem(i, 0, QTableWidgetItem(str(tx.get("ma_tham_chieu") or tx.get("ma_luot_gui") or "-")))
            time_out = str(tx.get("thoi_gian_ra") or "-")
            try:
                time_out = shift_datetime(time_out).strftime("%H:%M:%S %d/%m/%Y")
            except ValueError:
                pass
            self.tbl_transactions.setItem(i, 1, QTableWidgetItem(time_out))
            self.tbl_transactions.setItem(i, 2, QTableWidgetItem(str(tx.get("bien_so_xe") or "-")))
            self.tbl_transactions.setItem(i, 3, QTableWidgetItem(vtype))
            payment = QWidget()
            payment_layout = QHBoxLayout(payment)
            payment_layout.setContentsMargins(10, 0, 10, 0)
            method_label = QLabel(method)
            method_label.setObjectName("ShiftPaymentMethod")
            method_label.setProperty("paymentQr", is_qr)
            payment_layout.addWidget(method_label)
            payment_layout.addStretch(1)
            self.tbl_transactions.setCellWidget(i, 4, payment)
            amt_item = QTableWidgetItem(f"{_format_amount(tx.get('tien_thu'))} VNĐ")
            amt_item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tbl_transactions.setItem(i, 5, amt_item)
        self.tbl_transactions.fit_columns()

    def _on_shift_selected(self, shift: Dict[str, Any]) -> None:
        shift_id = shift.get("ma_ca_lam_viec")
        if shift_id and shift_id == self._current_shift.get("ma_ca_lam_viec"):
            if self._history_id is not None:
                self._show_current_shift()
            return
        if shift_id and shift.get("trang_thai_ca") == "da_dong" and self._history_id != shift_id:
            previous = self._history_id
            self._history_id = shift_id
            if not self.controller.refresh_data(shift_id):
                self._history_id = previous

    def _show_current_shift(self) -> None:
        previous = self._history_id
        self._history_id = None
        if not self.controller.refresh_data():
            self._history_id = previous

    def _on_close_shift_clicked(self) -> None:
        return self.controller._on_close_shift_clicked()
