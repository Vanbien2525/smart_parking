"""Danh sách yêu cầu phương tiện và mua thêm chỗ đỗ."""

from modules.vehicle_slots.client.controllers.vehicle_approval import VehicleApprovalController
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QSignalBlocker, QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHeaderView, QHBoxLayout, QLineEdit, QPushButton,
    QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from modules.core_network.client.network.socket_client import SocketClient
from modules.vehicle_slots.client.views.request_detail_dialog import (
    EXTRA_SLOT_REQUEST as _EXTRA_SLOT_REQUEST,
    REQUEST_STATUS_BADGES as _STATUS_LABELS,
    REQUEST_TYPE_LABELS as _REQ_TYPE_LABELS,
    REQUEST_APPROVAL_THEME,
    RequestDetailDialog,
    request_status_badge,
    submitted_at,
)
from modules.monitoring_notify_stats.client.theme.components import SectionCard, set_button_variant, style_table
from modules.monitoring_notify_stats.client.theme.resident_media import search_icon
from modules.monitoring_notify_stats.client.theme.role_shell import ArrivalBackdrop, apply_resident_emerald_stylesheet
from modules.core_network.shared.constants import RequestStatus


_REQUEST_TYPE_COLORS = {
    "dang_ky_moi": "#1F6F54",
    "chinh_sua_thong_tin": "#465E52",
    "ngung_dang_ky": "#842F2B",
    "hoat_dong_lai": "#1F6F54",
    _EXTRA_SLOT_REQUEST: "#805619",
}
_REQUEST_TYPE_COLUMN = 2
_STATUS_COLUMN = 5
_MIN_STATUS_WIDTH = 128
_CENTERED_COLUMNS = (0, 3, 4, _STATUS_COLUMN)


class _RequestTypeDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index) -> None:
        brush = index.data(Qt.ItemDataRole.ForegroundRole)
        if brush is None or not option.state & QStyle.StateFlag.State_Selected:
            super().paint(painter, option, index)
            return

        item = QStyleOptionViewItem(option)
        self.initStyleOption(item, index)
        table = self.parent()
        style = table.style()
        rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, item, table)
        text, item.text = item.text, ""
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, item, painter, table)

        painter.save()
        painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
        painter.setFont(item.font)
        painter.setPen(brush.color())
        painter.drawText(rect, int(item.displayAlignment) | int(Qt.TextFlag.TextWordWrap), text)
        painter.restore()


class VehicleApprovalView(QWidget):
    """Màn hình Quản lý duyệt phương tiện & phân bổ/thu hồi chỗ đỗ (1.4.1–1.4.4, 1.4.15–1.4.19)."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        read_only: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = VehicleApprovalController(self, socket_client)
        self.read_only = read_only
        self.setObjectName("RequestApproval")
        self._backdrop = ArrivalBackdrop()
        apply_resident_emerald_stylesheet(self, REQUEST_APPROVAL_THEME)

        self._vehicle_reqs: List[Dict[str, Any]] = []
        self._extra_reqs: List[Dict[str, Any]] = []
        self._requests: List[Dict[str, Any]] = []
        self._selected_request: Optional[Dict[str, Any]] = None
        self.request_dialog: Optional[RequestDetailDialog] = None

        self._build_ui()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._backdrop is not None:
            self._backdrop.paint(self)

    def show_pending_requests(self) -> None:
        with QSignalBlocker(self.cbo_v_status), QSignalBlocker(self.cbo_v_type), QSignalBlocker(self.cbo_v_vehicle_type):
            self.cbo_v_status.setCurrentIndex(self.cbo_v_status.findData(RequestStatus.CHO_DUYET.value))
            self.cbo_v_type.setCurrentIndex(0)
            self.cbo_v_vehicle_type.setCurrentIndex(0)
        self.txt_v_kw.clear()
        self.refresh_data()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)
        root.addWidget(self._build_requests_list(), 1)

    def _build_requests_list(self) -> QWidget:
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 10 if self.read_only else 0, 0, 0)
        lay.setSpacing(10)

        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(8)
        self.cbo_v_status = QComboBox()
        self.cbo_v_status.setAccessibleName("Trạng thái yêu cầu")
        self.cbo_v_status.addItem("Tất cả trạng thái", "all")
        for status, (label, _) in _STATUS_LABELS.items():
            self.cbo_v_status.addItem(label, status)

        self.cbo_v_type = QComboBox()
        self.cbo_v_type.setAccessibleName("Loại yêu cầu")
        self.cbo_v_type.addItem("Tất cả loại yêu cầu", "all")
        for kind, label in _REQ_TYPE_LABELS.items():
            self.cbo_v_type.addItem(label, kind)

        self.cbo_v_vehicle_type = QComboBox()
        self.cbo_v_vehicle_type.setAccessibleName("Loại xe")
        self.cbo_v_vehicle_type.addItem("Tất cả", "ALL")
        self.cbo_v_vehicle_type.addItem("Ô tô", "O_TO")
        self.cbo_v_vehicle_type.addItem("Xe máy", "XE_MAY")

        self.txt_v_kw = QLineEdit()
        self.txt_v_kw.setPlaceholderText("Tìm biển số, tên cư dân, căn hộ…")
        self.txt_v_kw.returnPressed.connect(self.refresh_vehicle_requests)

        self.btn_v_filter = set_button_variant(QPushButton(), "default", "sm")
        self.btn_v_filter.setIcon(search_icon())
        self.btn_v_filter.setIconSize(QSize(20, 20))
        self.btn_v_filter.setObjectName("RequestSearch")
        self.btn_v_filter.setAccessibleName("Tìm kiếm yêu cầu")
        self.btn_v_filter.setToolTip("Tìm kiếm yêu cầu")
        self.btn_v_filter.clicked.connect(self.refresh_vehicle_requests)

        for w in (self.cbo_v_status, self.cbo_v_type, self.cbo_v_vehicle_type):
            w.currentIndexChanged.connect(self.refresh_vehicle_requests)

        filter_bar.addWidget(self.cbo_v_status)
        filter_bar.addWidget(self.cbo_v_type)
        filter_bar.addWidget(self.cbo_v_vehicle_type)
        filter_bar.addWidget(self.txt_v_kw, 1)
        filter_bar.addWidget(self.btn_v_filter)
        left_card = SectionCard()
        left_card.setStyleSheet("")
        filters = QFrame()
        filters.setObjectName("RequestFilters")
        filters.setLayout(filter_bar)
        filter_bar.setContentsMargins(12, 8, 12, 8)
        left_card.body_layout.addWidget(filters)

        headers = ["Căn hộ", "Cư dân", "Loại yêu cầu", "Biển số / Vị trí", "Thời gian", "Trạng thái"]
        table = QTableWidget(0, len(headers))
        self.tbl_vehicle_reqs = table
        table.setHorizontalHeaderLabels(headers)
        style_table(table)
        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionsMovable(False)
        header.setTextElideMode(Qt.TextElideMode.ElideNone)
        header.setMinimumSectionSize(max(96, *(header.sectionSizeHint(column) for column in (1, 2, 3))))
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        for column in (1, 2, 3):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(_STATUS_COLUMN, QHeaderView.ResizeMode.Fixed)
        header.resizeSection(_STATUS_COLUMN, _MIN_STATUS_WIDTH)
        for column in _CENTERED_COLUMNS:
            table.horizontalHeaderItem(column).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        table.setItemDelegateForColumn(_REQUEST_TYPE_COLUMN, _RequestTypeDelegate(table))
        table.setTextElideMode(Qt.TextElideMode.ElideNone)
        rows = table.verticalHeader()
        rows.setMinimumSectionSize(rows.defaultSectionSize())
        rows.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.itemSelectionChanged.connect(self._on_vehicle_req_selected)
        table.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        table.cellClicked.connect(self._open_request)
        table.itemActivated.connect(lambda item: self._open_request(item.row()))
        left_card.body_layout.addWidget(table, 1)
        lay.addWidget(left_card, 1)
        return host

    def refresh_data(self) -> None:
        self.refresh_vehicle_requests()

    def refresh_vehicle_requests(self) -> None:
        self.controller.refresh_requests()

    def set_vehicle_requests(self, items: List[Dict[str, Any]]) -> None:
        self.set_requests(items, self._extra_reqs)

    @staticmethod
    def _request_key(request: Dict[str, Any]) -> tuple:
        return request.get("ma_yeu_cau_xe"), request.get("ma_yeu_cau_cho")

    def set_requests(self, vehicles: List[Dict[str, Any]], purchases: List[Dict[str, Any]]) -> None:
        selection = self._request_key(self._selected_request or {})
        self._vehicle_reqs = list(vehicles)
        self._extra_reqs = list(purchases)
        self._requests = sorted(
            [*vehicles, *purchases],
            key=lambda req: (req.get("trang_thai_duyet") == RequestStatus.CHO_DUYET.value,
                             str(req.get("ngay_gui_yeu_cau") or "")),
            reverse=True,
        )

        table = self.tbl_vehicle_reqs
        status_width = _MIN_STATUS_WIDTH
        with QSignalBlocker(table):
            table.setRowCount(len(self._requests))
            for idx, req in enumerate(self._requests):
                purchase = req.get("ma_yeu_cau_cho") is not None
                kind = _EXTRA_SLOT_REQUEST if purchase else str(req.get("loai_yeu_cau") or "")
                kind_label = _REQ_TYPE_LABELS.get(kind, kind)
                apartment, resident = req.get("ma_can_ho"), req.get("ten_cu_dan")
                submitted = submitted_at(req.get("ngay_gui_yeu_cau"))
                target = (req.get("ma_vi_tri_duoc_duyet") or req.get("ma_vi_tri_mong_muon") or
                          req.get("nhu_cau_vi_tri")) if purchase else req.get("bien_so_xe")
                fields = (apartment, resident, kind_label, target, submitted)
                for col, value in enumerate(fields):
                    cell = QTableWidgetItem(str(value or "—"))
                    cell.setToolTip(cell.text())
                    if col in _CENTERED_COLUMNS:
                        cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    if col == _REQUEST_TYPE_COLUMN and kind in _REQUEST_TYPE_COLORS:
                        cell.setForeground(QColor(_REQUEST_TYPE_COLORS[kind]))
                        font = cell.font()
                        font.setBold(True)
                        cell.setFont(font)
                    table.setItem(idx, col, cell)
                widget = QWidget()
                widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                badge_layout = QHBoxLayout(widget)
                badge_layout.setContentsMargins(6, 3, 6, 3)
                badge_layout.addWidget(request_status_badge(req.get("trang_thai_duyet")), alignment=Qt.AlignmentFlag.AlignCenter)
                table.setCellWidget(idx, _STATUS_COLUMN, widget)
                widget.ensurePolished()
                # The table reserves 8 px of horizontal padding on each side of the cell.
                status_width = max(status_width, widget.sizeHint().width() + 16)

            header = table.horizontalHeader()
            header.resizeSection(_STATUS_COLUMN, max(status_width, header.sectionSizeHint(_STATUS_COLUMN)))
            if self._requests:
                row = next((i for i, r in enumerate(self._requests) if self._request_key(r) == selection), 0)
                table.selectRow(row)
        self._on_vehicle_req_selected()

    def _on_vehicle_req_selected(self) -> None:
        row = self.tbl_vehicle_reqs.currentRow()
        selected = self.tbl_vehicle_reqs.selectedItems()
        self._selected_request = self._requests[row] if selected and 0 <= row < len(self._requests) else None

    def _open_request(self, row: int, _column: int = 0) -> None:
        if self.request_dialog is not None or not 0 <= row < len(self._requests):
            return
        dialog = RequestDetailDialog(self._requests[row], self.controller, self, read_only=self.read_only)
        self.request_dialog = dialog
        dialog.finished.connect(self._close_request)
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()

    def _close_request(self) -> None:
        self.request_dialog = None
