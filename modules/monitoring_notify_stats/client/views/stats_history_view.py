"""Cụm giao diện Quản lý của Thành viên 3 (Minh):
- ManagerMonitorView (1.6): Giám sát bãi xe 2D Grid & 3D Sa bàn tương tác
- ManagerStatsView (1.8): Thống kê lượt xe, cư dân vs vãng lai & doanh thu
- ManagerHistoryView: Tra cứu lịch sử xe vào/ra & ảnh đối chiếu trong Giám sát bãi xe
- ManagerNotifyView (1.10): Soạn nháp, phát thông báo Push khẩn cấp & theo dõi/Retry
"""

import base64
from collections import Counter, defaultdict
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from modules.monitoring_notify_stats.client.controllers.stats_history import ManagerMonitorController, ManagerStatsController, ManagerHistoryController, ManagerNotifyController
from typing import Any, Dict, List, NamedTuple, Optional

from PySide6.QtCore import QDate, QDateTime, QLocale, QSignalBlocker, QSize, Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QCalendarWidget,
    QComboBox,
    QDateEdit,
    QDialog,
    QFormLayout,
    QFrame,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from modules.auth_infra_billing.client.views.infra_pricing_view import InfraPricingView
from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.client.views.dashboard_charts import BarPeriod, DashboardPlot, amount_text
from modules.monitoring_notify_stats.client.theme.components import FittedTable, PlateBadge, SectionCard, StatCard, StatusBadge, WrappedTableTextDelegate, set_button_variant, style_table
from modules.monitoring_notify_stats.client.theme.resident_media import (
    alert_icon, calendar_icon, camera_icon, location_icon, notification_icon, parking_icon,
    payment_icon, people_icon, search_icon, vehicle_icon,
)
from modules.monitoring_notify_stats.client.theme.role_shell import ArrivalBackdrop, PARKING_MONITOR_THEME, apply_resident_emerald_stylesheet, emerald_card
from modules.monitoring_notify_stats.client.theme.tokens import Colors, Fonts, PARKING_BADGE_STYLES, ROLE_THEMES, SLOT_STATE_STYLES
from modules.monitoring_notify_stats.client.views.resident_notify_view import LEVELS, NOTICE_TYPES
from modules.core_network.shared.constants import (
    NotifyAckStatus,
    NotifyLevels,
    NotifyRecipientGroups,
    NotifyTypes,
    Roles,
    SlotStatus,
    VehicleTypes,
    ZoneStatus,
    is_replaced_car_zone,
)
from modules.core_network.shared.parking_layout import current_parking_overview, parking_zone_snapshots
from modules.vehicle_slots.client.views.resident_garage_scene import REGISTERED_SLOT_COLOR, STATUS, ResidentGarageScene


_CAPACITY_CARDS = (
    ("capacity", "Sức chứa"),
    ("occupied", "Đang gửi"),
    ("free", "Chỗ trống"),
    ("assigned", "Đã cấp, chưa có xe"),
    ("stopped", "Ngừng dùng"),
)
_MANAGER_STATUS_FILTERS = {
    "status:stopped": ("Ngừng hoạt động", "Các khu hoặc ô đang ngừng sử dụng"),
    "status:registered": ("Đã đăng ký xe", "Các ô đã cấp cho cư dân"),
    "status:occupied": ("Đang có xe", "Ô hoặc khu đang có xe gửi"),
    "status:free": ("Đang trống", "Các chỗ còn sử dụng được và chưa được cấp"),
}
_SLOT_BADGE_VARIANTS = {
    "trong": "success",
    "da_phan_cho": "primary",
    "dang_co_xe": "danger",
    "ngung_su_dung": "neutral",
}
_FILTERED_SLOT_STATES = {
    "status:stopped": SlotStatus.NGUNG_SU_DUNG.value,
    "status:free": SlotStatus.TRONG.value,
}


def _format_parking_time(value: Any, display_format: str = "HH:mm:ss dd/MM/yyyy") -> str:
    text = str(value or "")
    stamp = QDateTime.fromString(text.replace(" ", "T", 1), Qt.DateFormat.ISODate)
    return stamp.toString(display_format) if stamp.isValid() else text


def _parking_today() -> QDate:
    return QDateTime.currentDateTimeUtc().toOffsetFromUtc(7 * 60 * 60).date()


def _configure_parking_date_edit(date_edit: QDateEdit) -> None:
    date_edit.lineEdit().setStyleSheet("padding: 0; border: none; min-height: 0; background: transparent;")
    calendar = date_edit.calendarWidget()
    calendar.setLocale(QLocale("vi_VN"))
    calendar.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
    calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
    calendar.setStyleSheet("""
        QWidget#qt_calendar_navigationbar { background-color: #D8E4DF; min-height: 32px; }
        QToolButton { color: #24392F; }
        QSpinBox#qt_calendar_yearedit { min-height: 0; padding: 0 4px; }
        QAbstractItemView::item { padding: 0; border: none; }
    """)
    calendar.setMinimumHeight(36 + 7 * (calendar.fontMetrics().height() + 8))


class SlotDetailDialog(QDialog):
    """Thông tin ô đỗ và phương tiện ở chế độ chỉ xem."""

    read_only = True

    def __init__(
        self,
        slot_data: Dict[str, Any],
        parent: Optional[QWidget] = None,
        *,
        page_style: Path | None = None,
    ) -> None:
        super().__init__(parent)
        if page_style is not None:
            self.setObjectName("MonitorSlotDetail")
            self.setWindowIcon(parking_icon())
            apply_resident_emerald_stylesheet(self, page_style)
        code = str(slot_data.get("ma_vi_tri") or "---")
        self.setWindowTitle(f"Chi tiết ô đỗ · {code}")
        self.setMinimumWidth(400)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        status = str(slot_data.get("trang_thai_vi_tri") or "trong")
        st_info = SLOT_STATE_STYLES.get(status, SLOT_STATE_STYLES["trong"])
        badge_variant = _SLOT_BADGE_VARIANTS.get(status, "neutral")

        title = slot_data.get("ten_vi_tri") or f"Ô {code}"
        if page_style is not None:
            card = emerald_card(title, parking_icon())
            status_label = QLabel(st_info["label"])
            status_label.setObjectName("MonitorSlotStatus")
            status_label.setProperty("slotState", status)
        else:
            card = SectionCard(title=title)
            status_label = StatusBadge(st_info["label"], badge_variant)
        card.add_header_widget(status_label)

        plate = str(slot_data.get("bien_so_xe") or "").strip()
        if plate:
            if page_style is not None:
                plate_badge = QLabel(plate)
                plate_badge.setTextFormat(Qt.TextFormat.PlainText)
                plate_badge.setObjectName("MonitorSlotPlate")
            else:
                plate_badge = PlateBadge(plate)
            card.body_layout.addWidget(plate_badge, 0, Qt.AlignmentFlag.AlignLeft)

        form = QFormLayout()
        form.setSpacing(8)
        customer = slot_data.get("loai_khach")
        fields = (
            ("Mã vị trí", code),
            ("Khu vực", slot_data.get("ten_khu_vuc") or slot_data.get("ma_khu_vuc")),
            ("Loại khách", {"cu_dan": "Cư dân", "vang_lai": "Vãng lai"}.get(customer, customer)),
            ("Chủ xe", slot_data.get("ten_chu_xe")),
            ("Căn hộ", slot_data.get("ma_can_ho")),
            ("Giờ vào bãi", _format_parking_time(slot_data.get("thoi_gian_vao"))),
            ("Lý do ngừng", slot_data.get("ly_do_khu_vuc_ngung") or slot_data.get("ly_do_ngung")),
        )
        for label, val in fields:
            value = QLabel()
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setText(str(val or "—"))
            value.setWordWrap(True)
            form.addRow(label, value)
        card.body_layout.addLayout(form)
        root.addWidget(card)

        btn_close = QPushButton("Đóng")
        set_button_variant(btn_close, "primary" if page_style is not None else "default", "sm")
        btn_close.setAutoDefault(False)
        btn_close.clicked.connect(self.accept)
        root.addWidget(btn_close, 0, Qt.AlignmentFlag.AlignRight)


class MotorcycleAreaDialog(QDialog):
    """Danh sách xe đang gửi trong một khu xe máy."""

    def __init__(self, area: Dict[str, Any], vehicles: list[Dict[str, Any]], parent: QWidget, *, keyword: str = "") -> None:
        super().__init__(parent)
        self.area_code = area["ma_khu_vuc"]
        self.setWindowTitle(f"Xe máy · {area['ten_khu_vuc']}")
        self.setWindowIcon(parking_icon())
        self.setMinimumSize(490, 370)
        self.resize(650, 480)
        self._vehicles: Optional[list[Dict[str, Any]]] = None
        self._occupied = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)
        card = emerald_card("Xe đang gửi", vehicle_icon())
        self.summary = QLabel()
        self.summary.setObjectName("MonitorZoneFigures")
        card.body_layout.addWidget(self.summary)

        self.search = QLineEdit(keyword)
        self.search.setPlaceholderText("Tìm biển số xe…")
        self.search.addAction(search_icon(), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self._render_vehicles)
        card.body_layout.addWidget(self.search)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Biển số", "Đối tượng", "Chủ xe / Căn hộ", "Giờ vào"])
        style_table(self.table)
        header = self.table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.table.setWordWrap(True)
        rows = self.table.verticalHeader()
        rows.setMinimumSectionSize(36)
        rows.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        card.body_layout.addWidget(self.table, 1)
        root.addWidget(card, 1)
        footer = QHBoxLayout()
        self.result = QLabel()
        footer.addWidget(self.result, 1)
        close = QPushButton("Đóng")
        set_button_variant(close, "default", "sm")
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        root.addLayout(footer)
        self.set_snapshot(area, vehicles)

    def set_snapshot(self, area: Dict[str, Any], vehicles: list[Dict[str, Any]]) -> None:
        occupied, capacity = area["so_xe_dang_gui"], area["tong_so_cho"]
        remaining = f"{area['so_cho_trong']} chỗ trống" if area.get("so_cho_trong") is not None else "Ngừng dùng"
        self.summary.setText(f"{occupied} / {capacity} xe đang gửi · {remaining}")
        if vehicles != self._vehicles or occupied != self._occupied:
            self._occupied = occupied
            self._vehicles = list(vehicles)
            self._render_vehicles()

    def _render_vehicles(self) -> None:
        keyword = self.search.text().strip().casefold()
        vehicles = [row for row in (self._vehicles or []) if keyword in str(row.get("bien_so_xe") or "").casefold()]
        if keyword:
            self.result.setText(f"{len(vehicles)} xe khớp tìm kiếm")
        elif not vehicles:
            self.result.setText("Chưa có xe trong danh sách")
        elif len(vehicles) != self._occupied:
            self.result.setText(f"Đã ghi nhận {len(vehicles)} biển số")
        else:
            self.result.clear()
        self.table.setRowCount(len(vehicles))
        for index, row in enumerate(vehicles):
            resident = row.get("loai_khach") == "cu_dan"
            owner = " · ".join(str(value) for value in (row.get("ten_chu_xe"), row.get("ma_can_ho"))
                               if value and value != "-") if resident else ""
            fields = (row.get("bien_so_xe"), "Cư dân" if resident else "Vãng lai", owner,
                      _format_parking_time(row.get("thoi_gian_vao")))
            for column, value in enumerate(fields):
                self.table.setItem(index, column, QTableWidgetItem(str(value or "—")))


class ManagerMonitorView(QWidget):
    """Giám sát bãi xe của Quản lý và màn hình theo dõi của Admin."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        read_only: bool = False,
        parent: Optional[QWidget] = None,
        *,
        history_view: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = ManagerMonitorController(self, socket_client)
        self.read_only = read_only
        self.setObjectName("ManagerParkingMonitor")
        self._backdrop = ArrivalBackdrop()
        apply_resident_emerald_stylesheet(self, PARKING_MONITOR_THEME)
        self._overview_data: Dict[str, Any] = {}
        self._visible_slots: Dict[str, Dict[str, Any]] = {}
        self._manager_rows: List[Dict[str, Any]] = []
        self._motorcycle_areas: Dict[str, Dict[str, Any]] = {}
        self._motorcycle_sessions: Dict[str, List[Dict[str, Any]]] = {}
        self._motorcycle_dialog: Optional[MotorcycleAreaDialog] = None
        self._slot_dialog: Optional[SlotDetailDialog] = None
        self._table_rows: List[Dict[str, Any]] = []
        self._selected_manager_row: Optional[Dict[str, Any]] = None
        if read_only:
            self._build_overview(self)
        else:
            root = QVBoxLayout(self)
            root.setContentsMargins(20, 16, 20, 16)
            self.tabs = QTabWidget(self)
            self.tabs.setObjectName("ManagerMonitorTabs")
            self.tabs.setIconSize(QSize(18, 18))
            overview = QWidget()
            self._build_overview(overview)
            self.tabs.addTab(overview, parking_icon(), "Sơ đồ bãi xe")
            zones_view = InfraPricingView(socket_client=socket_client, parent=self.tabs, section="zones")
            self.tabs.addTab(zones_view, location_icon(), "Quản lý khu vực")
            slots_view = InfraPricingView(socket_client=socket_client, parent=self.tabs, section="slots")
            self.tabs.addTab(slots_view, vehicle_icon(), "Quản lý vị trí đỗ")
            self.history_view = history_view if history_view is not None else ManagerHistoryView(
                socket_client=socket_client, parent=self.tabs,
            )
            self.tabs.addTab(self.history_view, calendar_icon(), "Lịch sử vào/ra")
            self.tabs.currentChanged.connect(self.refresh_data)
            root.addWidget(self.tabs)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._backdrop is not None:
            self._backdrop.paint(self)

    def _build_overview(self, parent: QWidget) -> None:
        root = QVBoxLayout(parent)
        root.setContentsMargins(0, 12, 0, 0)
        root.setSpacing(12)

        self.lbl_sub = QLabel()
        self.lbl_sub.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_sub.setWordWrap(True)
        self.lbl_sub.hide()
        root.addWidget(self.lbl_sub)
        self._add_capacity_cards(root)

        filter_card = QFrame()
        filter_card.setObjectName("ManagerMonitorFilter")
        filters = QHBoxLayout(filter_card)
        filters.setContentsMargins(12, 8, 12, 8)
        filters.setSpacing(10)
        self.cbo_zone = QComboBox()
        self.cbo_zone.setAccessibleName("Lọc theo khu vực hoặc trạng thái")
        self._populate_zone_filter([])
        self.cbo_zone.currentIndexChanged.connect(self._on_filter_changed)
        self.txt_plate = QLineEdit()
        self.txt_plate.setPlaceholderText("Biển số, mã ô hoặc khu…")
        self.txt_plate.addAction(search_icon(), QLineEdit.ActionPosition.LeadingPosition)
        self.txt_plate.setMaximumWidth(330)
        self.txt_plate.textChanged.connect(self._render_table)
        filters.addWidget(QLabel("Khu vực"))
        filters.addWidget(self.cbo_zone)
        filters.addWidget(self.txt_plate, 1)
        filters.addStretch(2)
        root.addWidget(filter_card)

        map_card = emerald_card("Sơ đồ bãi xe", parking_icon())
        self.scene_3d = ResidentGarageScene(mark_registered=True, label_font="Times New Roman")
        self.scene_3d.slot_clicked.connect(self._on_map_slot_clicked)
        map_card.body_layout.addWidget(self.scene_3d, 1)
        legend = QLabel("　".join(f'<span style="color:{color}">●</span> {text}' for color, text in (
            (STATUS["trong"], "Trống"), (REGISTERED_SLOT_COLOR, "Đã cấp"),
            (STATUS["dang_co_xe"], "Đang gửi"), (STATUS["ngung_su_dung"], "Ngừng dùng"),
        )))
        legend.setObjectName("MonitorLegendLabel")
        legend.setWordWrap(True)
        map_card.body_layout.addWidget(legend)

        list_card = emerald_card("Danh sách chi tiết", vehicle_icon())
        headers = ["Vị trí", "Biển số", "Trạng thái"]
        self.tbl_detail = QTableWidget(0, len(headers))
        self.tbl_detail.setHorizontalHeaderLabels(headers)
        style_table(self.tbl_detail)
        list_card.body_layout.addWidget(self.tbl_detail, 1)
        self._setup_manager_list()

        panels = QHBoxLayout()
        panels.setSpacing(12)
        panels.addWidget(map_card, 58)
        panels.addWidget(list_card, 42)
        root.addLayout(panels, 1)

    def _setup_manager_list(self) -> None:
        header = self.tbl_detail.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        header.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.tbl_detail.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.tbl_detail.setWordWrap(True)
        rows = self.tbl_detail.verticalHeader()
        rows.setMinimumSectionSize(36)
        rows.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tbl_detail.currentCellChanged.connect(self._on_detail_row_selected)
        self.tbl_detail.cellClicked.connect(self._on_detail_cell_clicked)
        self.tbl_detail.itemActivated.connect(lambda item: self._on_detail_cell_clicked(item.row(), item.column()))

    def _add_capacity_cards(self, root: QVBoxLayout) -> None:
        self.capacity_cards_layout = QHBoxLayout()
        self.capacity_cards_layout.setSpacing(10)
        self._capacity_cards: Dict[str, tuple[StatCard, QProgressBar]] = {}
        for key, title in _CAPACITY_CARDS:
            card = StatCard(title, "—")
            card.setStyleSheet("")
            card.setProperty("monitorStat", key)
            card.lbl_title.setObjectName("MonitorStatTitle")
            card.lbl_title.setStyleSheet("")
            card.lbl_value.setObjectName("MonitorStatValue")
            card.lbl_value.setStyleSheet("")
            card.layout().setContentsMargins(12, 10, 12, 10)
            card.layout().setSpacing(5)
            card.lbl_title.setWordWrap(True)
            bar = QProgressBar()
            bar.setRange(0, 1)
            bar.setValue(0)
            bar.setTextVisible(False)
            bar.setFixedHeight(7)
            bar.setProperty("class", "MonitorCapacity")
            bar.setProperty("monitorStat", key)
            card.layout().addWidget(bar)
            self.capacity_cards_layout.addWidget(card, 1)
            self._capacity_cards[key] = card, bar
        root.addLayout(self.capacity_cards_layout)

    def _on_filter_changed(self) -> None:
        self._render_overview()
        self.scene_3d.reset_view()

    def _on_map_slot_clicked(self, code: str) -> None:
        slot = self._visible_slots.get(code)
        if slot is not None:
            if self.txt_plate.text() and not any(row.get("ma_vi_tri") == code for row in self._table_rows):
                self.txt_plate.clear()
            self.scene_3d.clear_focus()
            self._selected_manager_row = slot
            self._highlight_detail_row(scroll=True)
            if self.read_only:
                self._on_slot_clicked(slot)

    def _on_slot_clicked(self, slot_data: Dict[str, Any]) -> None:
        if self._slot_dialog is not None:
            return
        dialog = SlotDetailDialog(slot_data, parent=self, page_style=PARKING_MONITOR_THEME)
        self._slot_dialog = dialog
        dialog.finished.connect(self._close_slot_detail)
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()

    def _close_slot_detail(self) -> None:
        self._slot_dialog = None

    def refresh_data(self) -> None:
        if not self.read_only and self.tabs.currentIndex() != 0:
            current_tab = self.tabs.currentWidget()
            if hasattr(current_tab, "refresh_data"):
                current_tab.refresh_data()
        else:
            self.controller.refresh_data()

    def apply_overview_data(self, data: Dict[str, Any]) -> None:
        """Cập nhật các thẻ sức chứa và dữ liệu sơ đồ."""
        first_load = not self._overview_data
        self._overview_data = current_parking_overview(data)
        self._populate_zone_filter(self._overview_data["zones"])
        self.lbl_sub.hide()
        self._render_overview()
        if first_load:
            self.scene_3d.reset_view()

    def _populate_zone_filter(self, zones: List[Dict[str, Any]]) -> None:
        current = self.cbo_zone.currentData()
        with QSignalBlocker(self.cbo_zone):
            self.cbo_zone.clear()
            self.cbo_zone.addItem("Tất cả khu vực", "")
            for key, (label, hint) in _MANAGER_STATUS_FILTERS.items():
                self.cbo_zone.addItem(label, key)
                self.cbo_zone.setItemData(self.cbo_zone.count() - 1, hint, Qt.ItemDataRole.ToolTipRole)
            zones = sorted(zones, key=lambda row: (row.get("ma_loai_xe") == VehicleTypes.XE_MAY.value,
                                                   row.get("ten_khu_vuc") or row.get("ma_khu_vuc") or ""))
            for zone in zones:
                code = zone.get("ma_khu_vuc")
                if code:
                    name = zone.get("ten_khu_vuc") or code
                    self.cbo_zone.addItem(name, code)
            self.cbo_zone.setCurrentIndex(max(0, self.cbo_zone.findData(current)))

    def _render_overview(self) -> None:
        data = self._overview_data
        selected = self.cbo_zone.currentData() or ""
        mode = selected if selected in _MANAGER_STATUS_FILTERS else ""
        selected_zone = "" if mode else selected
        totals = (data.get("summary") or {}).get("operational") or {}
        live_zones, slots_by_zone, capacity_by_zone = parking_zone_snapshots(data)
        slot_codes = {slot["ma_vi_tri"] for slot in data.get("slots") or []}

        sessions_by_zone = defaultdict(list)
        self._motorcycle_sessions = defaultdict(list)
        for session in data.get("active_parkings") or []:
            code = session.get("ma_khu_vuc")
            if session.get("ma_loai_xe") == VehicleTypes.XE_MAY.value:
                self._motorcycle_sessions[code].append(session)
            elif session.get("ma_vi_tri") not in slot_codes:
                sessions_by_zone[code].append(session)

        scene_zones, maps = {}, {}
        fallback_totals = Counter()
        selected_counts = None
        self._visible_slots = {}
        self._manager_rows = []
        self._motorcycle_areas = {}
        for zone in data.get("zones") or []:
            code = zone.get("ma_khu_vuc")
            if not code:
                continue
            if zone.get("ma_loai_xe") not in (VehicleTypes.O_TO.value, VehicleTypes.XE_MAY.value):
                continue

            stopped = zone.get("trang_thai_khu_vuc") == ZoneStatus.NGUNG_SU_DUNG.value
            motorcycle_zone = zone.get("ma_loai_xe") == VehicleTypes.XE_MAY.value
            slots = slots_by_zone[code]
            counts = capacity_by_zone[code]
            if not totals and not stopped:
                fallback_totals.update({key: counts[key] for key, _ in _CAPACITY_CARDS})

            occupied, free = counts["occupied"], counts["free"]
            name = zone.get("ten_khu_vuc") or code
            scene_zone = live_zones[code]
            if motorcycle_zone:
                state = SlotStatus.NGUNG_SU_DUNG.value if stopped else (
                    SlotStatus.DANG_CO_XE.value if occupied else SlotStatus.TRONG.value
                )
                self._motorcycle_areas[code] = {**scene_zone, "trang_thai_vi_tri": state,
                                                 "so_cho_trong": None if stopped else free}
            if selected_zone:
                if selected_zone != code:
                    continue
                selected_counts = counts

            show_whole_zone = not mode or (mode == "status:stopped" and stopped)
            if motorcycle_zone:
                matches_capacity = (mode == "status:free" and free > 0) or (mode == "status:occupied" and occupied > 0)
                if show_whole_zone or matches_capacity:
                    scene_zones[code] = scene_zone
                    self._manager_rows.append(self._motorcycle_areas[code])
                continue

            matching_slots = [slot for slot in slots if self._matches_slot_filter(slot, mode)]
            sessions = sessions_by_zone[code] if mode in ("", "status:occupied") else []
            if not (show_whole_zone or matching_slots or sessions):
                continue

            scene_zones[code] = scene_zone
            maps[code] = sorted(slots, key=lambda slot: slot["ma_vi_tri"])
            self._visible_slots.update((slot["ma_vi_tri"], slot) for slot in matching_slots)
            self._manager_rows.extend(matching_slots)
            self._manager_rows.extend({**session, "ten_khu_vuc": name,
                                       "trang_thai_vi_tri": SlotStatus.DANG_CO_XE.value} for session in sessions)
            if not matching_slots and not sessions:
                state = SlotStatus.NGUNG_SU_DUNG.value if stopped else (
                    SlotStatus.DANG_CO_XE.value if occupied and mode != "status:free" else SlotStatus.TRONG.value
                )
                self._manager_rows.append({**scene_zone, "trang_thai_vi_tri": state})

        self.scene_3d.set_layout(maps, scene_zones, visible_slots=frozenset(self._visible_slots))
        self._update_capacity_cards(selected_counts if selected_zone else totals or fallback_totals)
        self._render_table()
        if self._motorcycle_dialog is not None:
            code = self._motorcycle_dialog.area_code
            if code in self._motorcycle_areas:
                self._motorcycle_dialog.set_snapshot(self._motorcycle_areas[code], self._motorcycle_sessions.get(code, []))
            else:
                self._motorcycle_dialog.reject()

    @staticmethod
    def _matches_slot_filter(slot: Dict[str, Any], mode: str) -> bool:
        state = slot["trang_thai_vi_tri"]
        if mode == "status:registered":
            return slot["da_dang_ky"]
        if mode == "status:occupied":
            return slot["dang_trong_bai"]
        return state == _FILTERED_SLOT_STATES[mode] if mode in _FILTERED_SLOT_STATES else True

    def _update_capacity_cards(self, totals: Optional[Dict[str, Any]]) -> None:
        totals = totals or {}
        capacity = int(totals.get("capacity", 0))
        for key, (card, bar) in self._capacity_cards.items():
            count = int(totals.get(key, 0))
            progress = capacity - int(totals.get("stopped", 0)) if key == "capacity" else count
            label = "Chỗ dùng được" if key == "capacity" else card.lbl_title.text()
            detail = f"{label}: {progress} / {capacity}" if totals else "Chưa có dữ liệu sức chứa"
            card.set_value(str(count) if totals else "—")
            card.setToolTip(detail)
            bar.setRange(0, max(1, capacity))
            bar.setValue(max(0, min(progress, capacity)))
            bar.setAccessibleName(detail)
            bar.setToolTip(detail)

    def _render_table(self) -> None:
        keyword = self.txt_plate.text().strip().casefold()
        self._table_rows = [row for row in self._manager_rows if self._matches_manager_search(row, keyword)]
        with QSignalBlocker(self.tbl_detail):
            self.tbl_detail.setRowCount(len(self._table_rows))
            for index, row in enumerate(self._table_rows):
                motorcycle_zone = row.get("ma_loai_xe") == VehicleTypes.XE_MAY.value
                location = row.get("ma_vi_tri") or row.get("ten_khu_vuc") or row.get("ma_khu_vuc")
                show_vehicles = motorcycle_zone and bool(row.get("so_xe_dang_gui"))
                values = (location or "—", "Xem xe" if show_vehicles else row.get("bien_so_xe") or "—")
                for column, value in enumerate(values):
                    item = QTableWidgetItem(str(value))
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    if column == 1 and show_vehicles:
                        item.setForeground(QColor("#1F6F54"))
                        font = item.font()
                        font.setUnderline(True)
                        font.setBold(True)
                        item.setFont(font)
                        item.setToolTip(f"Xem biển số xe trong {location}")
                    self.tbl_detail.setItem(index, column, item)
                state = row.get("trang_thai_vi_tri")
                badge = StatusBadge(self._manager_status_label(row), state, variants=PARKING_BADGE_STYLES)
                if motorcycle_zone and row.get("so_cho_trong") is not None:
                    badge.setToolTip(f"{row['so_cho_trong']} chỗ trống")
                cell = QWidget()
                cell.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                layout = QHBoxLayout(cell)
                layout.setContentsMargins(4, 2, 4, 2)
                layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignCenter)
                self.tbl_detail.setCellWidget(index, 2, cell)

        key = self._detail_key(self._selected_manager_row)
        selected = next((row for row in self._table_rows if self._detail_key(row) == key), None)
        self._selected_manager_row = selected
        self._highlight_detail_row()

    def _matches_manager_search(self, row: Dict[str, Any], keyword: str) -> bool:
        if any(keyword in str(row.get(field) or "").casefold()
               for field in ("bien_so_xe", "ma_vi_tri", "ten_vi_tri", "ma_khu_vuc", "ten_khu_vuc")):
            return True
        return row.get("ma_loai_xe") == VehicleTypes.XE_MAY.value and any(
            keyword in str(vehicle.get("bien_so_xe") or "").casefold()
            for vehicle in self._motorcycle_sessions.get(row.get("ma_khu_vuc"), [])
        )

    def _open_motorcycle_area(self, code: str) -> None:
        area = self._motorcycle_areas.get(code)
        if area is None or self._motorcycle_dialog is not None:
            return
        self._selected_manager_row = area
        self._highlight_detail_row()
        self.scene_3d.locate(code, area["ten_khu_vuc"])
        vehicles = self._motorcycle_sessions.get(code, [])
        keyword = self.txt_plate.text().strip()
        if not any(keyword.casefold() in str(vehicle.get("bien_so_xe") or "").casefold() for vehicle in vehicles):
            keyword = ""
        dialog = MotorcycleAreaDialog(area, vehicles, parent=self, keyword=keyword)
        self._motorcycle_dialog = dialog
        dialog.finished.connect(self._close_motorcycle_area)
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()

    def _close_motorcycle_area(self) -> None:
        self._motorcycle_dialog = None

    def _on_detail_cell_clicked(self, index: int, column: int) -> None:
        if not 0 <= index < len(self._table_rows):
            return
        row = self._table_rows[index]
        if column == 1 and row.get("ma_loai_xe") == VehicleTypes.XE_MAY.value and row.get("so_xe_dang_gui"):
            self._open_motorcycle_area(row["ma_khu_vuc"])
        elif self.read_only and row.get("ma_vi_tri"):
            self._on_slot_clicked(row)

    @staticmethod
    def _detail_key(row: Optional[Dict[str, Any]]) -> tuple | None:
        if row is None:
            return None
        return row.get("ma_vi_tri"), row.get("ma_luot_gui"), row.get("ma_khu_vuc")

    def _highlight_detail_row(self, *, scroll: bool = False) -> None:
        key = self._detail_key(self._selected_manager_row)
        index = next((i for i, row in enumerate(self._table_rows) if self._detail_key(row) == key), -1)
        with QSignalBlocker(self.tbl_detail):
            if index >= 0:
                self.tbl_detail.selectRow(index)
                if scroll:
                    self.tbl_detail.scrollToItem(self.tbl_detail.item(index, 0))
            else:
                self.tbl_detail.clearSelection()
                self.tbl_detail.setCurrentCell(-1, -1)

    def _on_detail_row_selected(self, index: int, *_previous) -> None:
        if 0 <= index < len(self._table_rows):
            row = self._table_rows[index]
            self._selected_manager_row = row
            location = row.get("ma_vi_tri") or row.get("ma_khu_vuc")
            if location:
                self.scene_3d.locate(location, row.get("bien_so_xe") or row.get("ten_khu_vuc") or location)

    @staticmethod
    def _manager_status_label(row: Dict[str, Any]) -> str:
        state = row.get("trang_thai_vi_tri")
        if row.get("ma_loai_xe") == VehicleTypes.XE_MAY.value and state != SlotStatus.NGUNG_SU_DUNG.value:
            return f"{row['so_xe_dang_gui']} / {row['tong_so_cho']} xe"
        return SLOT_STATE_STYLES.get(state, {}).get("label", "—")


def _fmt_vnd(val: Any) -> str:
    try:
        return f"{int(round(float(val or 0))):,} đ".replace(",", ".")
    except (TypeError, ValueError):
        return "0 đ"


class TrafficPeriod(NamedTuple):
    tick: str
    time: str
    entered: int
    exited: int
    reported: int | None = None


_CUSTOMER_COUNT_FIELDS = ("cu_dan_oto", "cu_dan_xemay", "cu_dan_tong", "vang_lai_oto", "vang_lai_xemay", "vang_lai_tong")
_STATISTICS_THEME = Path(__file__).resolve().parents[1] / "theme/manager-statistics.qss"
_STATISTICS_GREEN = "#1F6F54"
_STATISTICS_GOLD_TEXT = "#815516"


def _period_labels(day: str, hour: int | None = None) -> tuple[str, str]:
    date = QDate.fromString(day, "yyyy-MM-dd")
    full_date = date.toString("dd-MM-yyyy") if date.isValid() else day
    if hour is not None:
        return f"{hour:02d}h", f"{full_date} · {hour:02d}:00–{hour + 1:02d}:00"
    return date.toString("dd/MM") if date.isValid() else day, f"{full_date} · 00:00–24:00"


class ManagerStatsView(QWidget):
    """Màn hình 1.8 (Quản lý) & 4.7 (Admin Read-Only): Thống kê lượt xe, cư dân vs vãng lai & doanh thu."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        read_only: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = ManagerStatsController(self, socket_client)
        self.read_only = read_only
        self.setObjectName("ManagerStatistics")
        self._backdrop = ArrivalBackdrop()
        apply_resident_emerald_stylesheet(self, _STATISTICS_THEME)
        self._build_ui()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._backdrop is not None:
            self._backdrop.paint(self)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(*(0, 12, 0, 0) if self.read_only else (20, 16, 20, 16))
        root.setSpacing(10)

        filter_card = SectionCard()
        filter_card.setStyleSheet("")
        filter_card.setObjectName("StatisticsFilter")
        filter_card.layout().setContentsMargins(14, 10, 14, 10)
        filters = QHBoxLayout()
        filters.setSpacing(8)
        calendar_glyph = QLabel()
        calendar_glyph.setPixmap(calendar_icon().pixmap(20, 20))
        filters.addWidget(calendar_glyph)

        today = _parking_today()
        self.dt_start = QDateEdit(today.addDays(-30), filter_card)
        self.dt_end = QDateEdit(today, filter_card)
        for label, field in (("Từ", self.dt_start), ("Đến", self.dt_end)):
            field.setCalendarPopup(True)
            field.setDisplayFormat("dd-MM-yyyy")
            field.setAccessibleName(f"{label} ngày")
            field.setMinimumWidth(116)
            field.setKeyboardTracking(False)
            _configure_parking_date_edit(field)
            field.dateChanged.connect(self._range_changed)
            filters.addWidget(QLabel(label))
            filters.addWidget(field)

        self.cbo_zone = QComboBox()
        self.cbo_zone.addItem("Tất cả khu vực", "")
        self.cbo_vehicle_type = QComboBox()
        self.cbo_vehicle_type.addItem("Tất cả loại xe", "")
        self.cbo_vehicle_type.addItem("Ô tô", "O_TO")
        self.cbo_vehicle_type.addItem("Xe máy", "XE_MAY")
        for label, field in (("Khu vực", self.cbo_zone), ("Loại xe", self.cbo_vehicle_type)):
            field.setAccessibleName(label)
            field.currentIndexChanged.connect(self.controller.refresh_stats)
            filters.addWidget(field)
        filters.addStretch()
        self.btn_today = set_button_variant(QPushButton("Hôm nay"), "default", "sm")
        self.btn_today.setCheckable(True)
        self.btn_today.clicked.connect(self._filter_today)
        filters.addWidget(self.btn_today)
        filter_card.body_layout.addLayout(filters)
        root.addWidget(filter_card)

        self.lbl_error = QLabel()
        self.lbl_error.setWordWrap(True)
        self.lbl_error.setObjectName("StatisticsError")
        self.lbl_error.hide()
        root.addWidget(self.lbl_error)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(10)
        self.card_turns = StatCard("Lượt xe vào/ra", "0 / 0", accent_color=Colors.ROYAL_BLUE)
        self.card_rev_total = StatCard("Tổng doanh thu", "0 đ", accent_color=Colors.SUCCESS)
        self.card_ratio = StatCard("Lượt gửi cư dân / vãng lai", "0 / 0", accent_color=Colors.INDIGO)
        self.card_vehicle_mix = StatCard("Lượt gửi ô tô / xe máy", "0 / 0", accent_color=Colors.EMERALD_TEAL)
        self.card_rev_change = StatCard("Chênh lệch doanh thu", "—", accent_color=Colors.WARNING)
        cards = (self.card_turns, self.card_rev_total, self.card_ratio, self.card_vehicle_mix, self.card_rev_change)
        self.card_rev_total.setProperty("revenue", True)
        self.card_rev_change.setProperty("revenue", True)
        for card in cards:
            card.setStyleSheet("")
            card.layout().setContentsMargins(12, 10, 12, 10)
            card.layout().setSpacing(4)
            card.layout().setAlignment(Qt.AlignmentFlag.AlignTop)
            for label, name in ((card.lbl_title, "StatisticsCardTitle"),
                                (card.lbl_value, "StatisticsCardValue"),
                                (card.lbl_sub, "StatisticsCardCaption")):
                label.setStyleSheet("")
                label.setObjectName(name)
                label.setWordWrap(True)
        for card in cards:
            kpi_row.addWidget(card, 1)
        root.addLayout(kpi_row)

        self.tabs = QTabWidget()
        self.tabs.setIconSize(QSize(19, 19))

        # Tab 1: 1.8.1 Lượt xe vào/ra
        tab1 = QWidget()
        t1_lay = QVBoxLayout(tab1)
        self.traffic_plot = self._add_stats_chart(t1_lay)
        self.tbl_turns = self._stats_table([
            "Thời gian", "Lượt vào", "Lượt ra", "Tổng lượt", "Chênh lệch", "Lượt ra theo báo cáo ca",
        ])
        self.tbl_turns.horizontalHeaderItem(4).setToolTip("Lượt vào trừ lượt ra trong khoảng thời gian")
        self.tbl_turns.horizontalHeaderItem(5).setToolTip("Báo cáo ca tổng hợp theo ngày")
        t1_lay.addWidget(self.tbl_turns, 2)
        self.tabs.addTab(tab1, vehicle_icon(), "Lượt vào/ra")

        # Tab 2: 1.8.2 Cư dân vs Vãng lai
        tab2 = QWidget()
        t2_lay = QVBoxLayout(tab2)
        self.customer_plot = self._add_stats_chart(t2_lay)
        self.tbl_compare = self._stats_table([
            "Thời gian", "Ô tô cư dân", "Xe máy cư dân", "Tổng cư dân",
            "Ô tô vãng lai", "Xe máy vãng lai", "Tổng vãng lai",
        ])
        for column in (3, 6):
            self.tbl_compare.horizontalHeaderItem(column).setToolTip("Tổng lượt có thể gồm xe chưa xác định được loại")
        t2_lay.addWidget(self.tbl_compare, 2)
        self.tabs.addTab(tab2, people_icon(), "Cư dân và vãng lai")

        # Tab 3: 1.8.3 Doanh thu
        tab3 = QWidget()
        t3_lay = QVBoxLayout(tab3)
        self.revenue_plot = self._add_stats_chart(t3_lay)
        self.tbl_revenue = self._stats_table([
            "Thời gian", "Doanh thu cư dân", "Doanh thu vãng lai", "Tổng doanh thu",
        ])
        self.tbl_revenue.horizontalHeaderItem(1).setToolTip("Doanh thu phí tháng cư dân theo hóa đơn toàn bãi")
        t3_lay.addWidget(self.tbl_revenue, 2)
        self.tabs.addTab(tab3, payment_icon(), "Doanh thu")

        for layout in (t1_lay, t2_lay, t3_lay):
            layout.setContentsMargins(10, 8, 10, 10)
            layout.setSpacing(8)

        root.addWidget(self.tabs, 1)

    @staticmethod
    def _add_stats_chart(layout: QVBoxLayout) -> DashboardPlot:
        plot = DashboardPlot(height=250)
        plot.setObjectName("StatisticsPlot")
        scroll = QScrollArea()
        scroll.setObjectName("StatisticsChart")
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(plot)
        plot.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        scroll.setFixedHeight(plot.height() + scroll.horizontalScrollBar().sizeHint().height() + 2)
        layout.addWidget(scroll)
        return plot

    @staticmethod
    def _stats_table(headers: List[str]) -> FittedTable:
        table = FittedTable(headers)
        table.verticalHeader().setDefaultSectionSize(34)
        for column in range(1, table.columnCount()):
            table.horizontalHeaderItem(column).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return table

    def refresh_data(self) -> None:
        return self.controller.refresh_data()

    def set_zone_options(self, rows: List[Dict[str, Any]]) -> None:
        selected = self.cbo_zone.currentData()
        zones = sorted(
            (row for row in rows if row.get("ma_khu_vuc") and not is_replaced_car_zone(row)),
            key=lambda row: (row.get("ma_loai_xe") != VehicleTypes.O_TO.value,
                             (row.get("ten_khu_vuc") or row["ma_khu_vuc"]).casefold()),
        )
        with QSignalBlocker(self.cbo_zone):
            self.cbo_zone.clear()
            self.cbo_zone.addItem("Tất cả khu vực", "")
            for row in zones:
                code = row["ma_khu_vuc"]
                self.cbo_zone.addItem(row.get("ten_khu_vuc") or code, code)
            self.cbo_zone.setCurrentIndex(max(0, self.cbo_zone.findData(selected)))

    def _range_changed(self, date: QDate) -> None:
        self.btn_today.setChecked(False)
        if self.dt_start.date() > self.dt_end.date():
            self._set_dates(date)
        self.controller.refresh_stats()

    def _set_dates(self, date: QDate) -> None:
        with QSignalBlocker(self.dt_start), QSignalBlocker(self.dt_end):
            self.dt_start.setDate(date)
            self.dt_end.setDate(date)

    def _filter_today(self) -> None:
        self.btn_today.setChecked(True)
        self._set_dates(_parking_today())
        self.controller.refresh_stats()

    def show_stats_error(self, message: str = "") -> None:
        self.lbl_error.setText(message)
        self.lbl_error.setVisible(bool(message))

    def apply_stats_data(
        self,
        turns_data: Dict[str, Any],
        compare_data: Dict[str, Any],
        revenue_data: Dict[str, Any],
        previous_revenue: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Cập nhật các chỉ số, biểu đồ và bảng đối chiếu."""
        # KPI
        self.card_turns.set_value(
            f"{turns_data.get('tong_luot_vao', 0)} / {turns_data.get('tong_luot_ra', 0)}" if turns_data else "—",
        )
        residents = int(compare_data.get("tong_cu_dan") or 0)
        visitors = int(compare_data.get("tong_vang_lai") or 0)
        self.card_ratio.set_value(f"{residents} / {visitors}" if compare_data else "—")
        cars = int(compare_data.get("cu_dan_oto") or 0) + int(compare_data.get("vang_lai_oto") or 0)
        motorcycles = int(compare_data.get("cu_dan_xemay") or 0) + int(compare_data.get("vang_lai_xemay") or 0)
        unspecified = residents + visitors - cars - motorcycles
        self.card_vehicle_mix.set_value(f"{cars} / {motorcycles}" if compare_data else "—",
                                        f"{unspecified} lượt chưa rõ loại xe" if unspecified > 0 else "")
        self._apply_revenue_cards(revenue_data, previous_revenue)
        self._apply_traffic_periods(turns_data)
        self._apply_customer_periods(compare_data)
        self._apply_revenue_periods(revenue_data)

    def _apply_traffic_periods(self, data: Dict[str, Any]) -> None:
        daily = data.get("series") or []
        entered = int(data.get("tong_luot_vao") or 0)
        exited = int(data.get("tong_luot_ra") or 0)
        reported = sum(int(row.get("bao_cao_ca") or 0) for row in daily)
        periods = []
        if hourly := data.get("hourly_series"):
            day = str(data.get("start_date") or "")
            for row in hourly:
                tick, time = _period_labels(day, int(row["gio"]))
                periods.append(TrafficPeriod(tick, time,
                                             int(row["luot_vao"]), int(row["luot_ra"])))
            unassigned_in = entered - sum(row.entered for row in periods)
            unassigned_out = exited - sum(row.exited for row in periods)
            if unassigned_in > 0 or unassigned_out > 0:
                day_text = QDate.fromString(day, "yyyy-MM-dd").toString("dd-MM-yyyy")
                periods.append(TrafficPeriod("Chưa rõ giờ", f"{day_text} · Chưa rõ giờ",
                                             max(0, unassigned_in), max(0, unassigned_out)))
        else:
            for row in daily:
                tick, time = _period_labels(str(row.get("ngay") or ""))
                periods.append(TrafficPeriod(tick, time, int(row.get("luot_vao") or 0),
                                             int(row.get("luot_ra") or 0), int(row.get("bao_cao_ca") or 0)))

        self.traffic_plot.show_traffic_periods([BarPeriod(row.tick, row.time, (row.entered, row.exited)) for row in periods])
        rows = [TrafficPeriod("", "Tổng kỳ", entered, exited, reported), *periods] if periods else []
        values = []
        for row in rows:
            delta = row.entered - row.exited
            values.append((row.time, row.entered, row.exited, row.entered + row.exited,
                           f"{delta:+,}".replace(",", ".") if delta else 0, row.reported))
        self._fill_stats_table(self.tbl_turns, values, {1: _STATISTICS_GREEN, 2: _STATISTICS_GOLD_TEXT})

    def _apply_customer_periods(self, data: Dict[str, Any]) -> None:
        daily = data.get("series") or []
        totals = [sum(int(row.get(field) or 0) for row in daily) for field in _CUSTOMER_COUNT_FIELDS]
        hourly = data.get("hourly_series") or []
        day = str(data.get("start_date") or "")
        periods, details = [], []
        for row in hourly or daily:
            tick, time = (_period_labels(day, int(row["gio"])) if hourly
                          else _period_labels(str(row.get("ngay") or "")))
            counts = [int(row.get(field) or 0) for field in _CUSTOMER_COUNT_FIELDS]
            periods.append(BarPeriod(tick, time, (counts[2], counts[5])))
            details.append((time, *counts))

        if hourly:
            remaining = [max(0, total - sum(int(row.get(field) or 0) for row in hourly))
                         for field, total in zip(_CUSTOMER_COUNT_FIELDS, totals)]
            if remaining[2] or remaining[5]:
                # Có báo cáo bổ sung loại xe nhưng không đủ căn cứ gắn loại xe vào phần chưa rõ giờ.
                for index in (0, 3):
                    if remaining[index] + remaining[index + 1] > remaining[index + 2]:
                        remaining[index:index + 2] = [None, None]
                day_text = QDate.fromString(day, "yyyy-MM-dd").toString("dd-MM-yyyy")
                time = f"{day_text} · Chưa rõ giờ"
                periods.append(BarPeriod("Chưa rõ giờ", time, (remaining[2], remaining[5])))
                details.append((time, *remaining))

        self.customer_plot.show_customer_periods(periods)
        rows = [("Tổng kỳ", *totals), *details] if periods else []
        colors = {1: _STATISTICS_GREEN, 2: _STATISTICS_GREEN, 3: _STATISTICS_GREEN,
                  4: _STATISTICS_GOLD_TEXT, 5: _STATISTICS_GOLD_TEXT, 6: _STATISTICS_GOLD_TEXT}
        self._fill_stats_table(self.tbl_compare, rows, colors)

    def _apply_revenue_periods(self, data: Dict[str, Any]) -> None:
        series = data.get("series") or []
        hourly = data.get("group_by") == "hour"
        day = str(data.get("start_date") or "")
        if hourly:
            by_hour = {row["period"]: row for row in series}
            periods_and_rows = [(_period_labels(day, hour), by_hour.get(f"{day}T{hour:02d}:00", {}))
                                for hour in range(24)]
        else:
            periods_and_rows = [(_period_labels(str(row.get("period") or "")), row) for row in series]

        unassigned = Decimal(str(data.get("doanh_thu_vang_lai_chua_ro_gio") or 0))
        if hourly and unassigned > 0:
            date = QDate.fromString(day, "yyyy-MM-dd").toString("dd-MM-yyyy")
            periods_and_rows.append((("Chưa rõ giờ", f"{date} · Chưa rõ giờ"), {"doanh_thu_vang_lai": unassigned}))

        periods, details = [], []
        for (tick, time), row in periods_and_rows:
            resident = Decimal(str(row.get("doanh_thu_cu_dan") or 0))
            visitor = Decimal(str(row.get("doanh_thu_vang_lai") or 0))
            periods.append(BarPeriod(tick, time, (resident, visitor)))
            details.append((time, resident, visitor, resident + visitor))
        self.revenue_plot.show_revenue_periods(periods)

        if data.get("tong_doanh_thu") is not None:
            detail_total = ("Tổng kỳ", Decimal(str(data.get("doanh_thu_cu_dan") or 0)),
                            Decimal(str(data.get("doanh_thu_vang_lai") or 0)), Decimal(str(data["tong_doanh_thu"])))
            details.insert(0, detail_total)
        self._fill_stats_table(self.tbl_revenue, details, {1: _STATISTICS_GREEN, 2: _STATISTICS_GOLD_TEXT})

    @staticmethod
    def _fill_stats_table(table: FittedTable, rows, colors) -> None:
        table.setRowCount(len(rows))
        for i, values in enumerate(rows):
            for column, value in enumerate(values):
                if isinstance(value, Decimal):
                    text = amount_text(value)
                elif isinstance(value, int):
                    text = f"{value:,}".replace(",", ".")
                else:
                    text = "—" if value is None else str(value)
                item = QTableWidgetItem(text)
                if column in colors:
                    item.setForeground(QColor(colors[column]))
                if column:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if i == 0:
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                    item.setBackground(QColor("#E5EEE8"))
                table.setItem(i, column, item)
        table.fit_columns()

    def _apply_revenue_cards(self, revenue: Dict[str, Any], previous: Optional[Dict[str, Any]]) -> None:
        previous = previous or {}
        current_amount = revenue.get("tong_doanh_thu")
        previous_amount = previous.get("tong_doanh_thu")
        current = Decimal(str(current_amount or 0))
        resident = Decimal(str(revenue.get("doanh_thu_cu_dan") or 0))
        visitor = Decimal(str(revenue.get("doanh_thu_vang_lai") or 0))
        grouped = bool(self.cbo_zone.currentData() or self.cbo_vehicle_type.currentData())
        resident_label = "Cư dân (toàn bãi)" if grouped else "Cư dân"
        self.card_rev_total.set_value(
            amount_text(current) if current_amount is not None else "—",
            f"{resident_label}: {amount_text(resident)}\nVãng lai: {amount_text(visitor)}" if current_amount is not None else "",
        )

        self.card_rev_change.setToolTip("")
        if current_amount is None or previous_amount is None:
            self.card_rev_change.set_value("—", "Chưa có số liệu so sánh")
            return

        prior = Decimal(str(previous_amount))
        change = current - prior
        amount = ("+" if change > 0 else "") + amount_text(change)
        reference = "hôm qua" if self.btn_today.isChecked() else "kỳ trước"
        if prior:
            percent = (change / prior * 100).quantize(Decimal("0.1"))
            percent_text = f"{percent:+.1f}%".replace(".", ",") if percent else "0%"
            caption = f"{percent_text} so với {reference}"
        else:
            caption = f"{reference.capitalize()} chưa có doanh thu"
        self.card_rev_change.set_value(amount, caption)
        start = QDate.fromString(str(previous.get("start_date") or ""), "yyyy-MM-dd")
        end = QDate.fromString(str(previous.get("end_date") or ""), "yyyy-MM-dd")
        if start.isValid() and end.isValid():
            period = start.toString("dd-MM-yyyy")
            if end != start:
                period += f" → {end.toString('dd-MM-yyyy')}"
            self.card_rev_change.setToolTip(f"Kỳ trước ({period}) · {amount_text(prior)}")


def _pixmap_from_b64(b64_text: str) -> Optional[QPixmap]:
    if not b64_text:
        return None
    raw = str(b64_text).strip()
    if raw.startswith("data:image/") and "," in raw:
        raw = raw.split(",", 1)[1]
    try:
        data = base64.b64decode(raw)
        pix = QPixmap()
        if pix.loadFromData(data):
            return pix
    except Exception:
        return None
    return None


class HistoryDetailDialog(QDialog):
    """Hộp thoại 1.9.3: Xem chi tiết lượt gửi kèm 2 ảnh đối chiếu cổng vào & cổng ra."""

    def __init__(self, session_data: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        code = str(session_data.get("ma_luot_gui") or "-")
        self.setWindowTitle(f"Chi tiết Lượt gửi {code}")
        self.setWindowIcon(calendar_icon())
        self.setObjectName("MonitorSlotDetail")
        apply_resident_emerald_stylesheet(self, PARKING_MONITOR_THEME)
        self.setMinimumSize(720, 520)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        exited = session_data.get("trang_thai") == "da_ra_bai" or bool(session_data.get("thoi_gian_ra"))
        title = f"Lượt gửi: {code}"
        status = "Đã ra bãi" if exited else "Đang gửi"
        top_card = emerald_card(title, vehicle_icon(), subtitle=status)
        plate = str(session_data.get("bien_so_xe") or "---")
        plate_label = QLabel(plate)
        plate_label.setTextFormat(Qt.TextFormat.PlainText)
        plate_label.setObjectName("MonitorSlotPlate")
        top_card.add_header_widget(plate_label)

        form = QFormLayout()
        form.setSpacing(6)
        nv_vao = session_data.get("ten_nhan_vien_vao") or session_data.get("ma_nhan_vien_vao") or "-"
        nv_ra = session_data.get("ten_nhan_vien_ra") or session_data.get("ma_nhan_vien_ra") or "-"
        area = session_data.get("ten_khu_vuc") or session_data.get("ma_khu_vuc")
        slot = session_data.get("ma_vi_tri")
        location = session_data.get("ten_vi_tri") or (f"Ô {slot}" if slot else "")
        guest = {"cu_dan": "Cư dân", "vang_lai": "Vãng lai"}.get(session_data.get("loai_khach"), "—")
        vehicle = {VehicleTypes.O_TO.value: "Ô tô", VehicleTypes.XE_MAY.value: "Xe máy"}.get(
            session_data.get("ma_loai_xe"), "—"
        )
        fields = [("Khu vực", area or "—")]
        if location and location != area:
            fields.append(("Vị trí", location))
        for label, key in (("Chủ xe", "ho_ten_chu_xe"), ("Căn hộ", "ma_can_ho")):
            if session_data.get(key):
                fields.append((label, session_data[key]))
        paid = session_data.get("tien_thu")
        fields.extend((
            ("Loại khách / Loại xe", f"{guest} · {vehicle}"),
            ("Thời gian vào", _format_parking_time(session_data.get("thoi_gian_vao")) or "—"),
            ("Thời gian ra", _format_parking_time(session_data.get("thoi_gian_ra")) or "Chưa ra bãi"),
            ("Nhân viên vào / ra:", f"{nv_vao} / {nv_ra}"),
            ("Thanh toán", _fmt_vnd(paid) if exited and paid is not None else "—"),
        ))
        for label, value in fields:
            text = QLabel()
            text.setTextFormat(Qt.TextFormat.PlainText)
            text.setWordWrap(True)
            text.setText(str(value))
            form.addRow(label, text)
        top_card.body_layout.addLayout(form)
        root.addWidget(top_card)

        # Khung 2 ảnh đối chiếu cổng vào & cổng ra
        imgs_row = QHBoxLayout()
        imgs_row.setSpacing(12)
        for title, b64_key in (("Ảnh cổng VÀO", "anh_vao"), ("Ảnh cổng RA", "anh_ra")):
            img_card = emerald_card(title, camera_icon())
            lbl_img = QLabel("Chưa có ảnh ghi nhận")
            lbl_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl_img.setMinimumSize(280, 190)
            lbl_img.setObjectName("MonitorHistoryPhoto")
            pix = _pixmap_from_b64(str(session_data.get(b64_key) or ""))
            if pix is not None:
                lbl_img.setPixmap(
                    pix.scaled(
                        300,
                        200,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            img_card.body_layout.addWidget(lbl_img)
            imgs_row.addWidget(img_card, 1)
        root.addLayout(imgs_row, 1)

        btn_close = QPushButton("Đóng")
        set_button_variant(btn_close, "default", "sm")
        btn_close.clicked.connect(self.accept)
        root.addWidget(btn_close, 0, Qt.AlignmentFlag.AlignRight)


class ManagerHistoryView(QWidget):
    """Tra cứu lịch sử xe vào/ra trong Giám sát bãi xe của Quản lý và Admin."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        read_only: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = ManagerHistoryController(self, socket_client)
        self.read_only = read_only
        self._items: List[Dict[str, Any]] = []
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 12, 0, 0)
        root.setSpacing(12)

        self.lbl_sub = QLabel()
        self.lbl_sub.setStyleSheet(f"font-size: 12.5px; color: {Colors.TEXT_MUTED};")
        self.lbl_sub.hide()

        filter_card = SectionCard(parent=self)
        filter_card.setStyleSheet("""
            QComboBox, QDateEdit { padding: 7px 10px; border-radius: 8px; }
            QComboBox::drop-down, QDateEdit::drop-down {
                subcontrol-origin: padding; subcontrol-position: top right;
                width: 20px; border: none; background: transparent;
            }
            QComboBox::down-arrow, QDateEdit::down-arrow {
                image: url(:/qt-project.org/styles/commonstyle/images/arrow-down-16.png);
                width: 12px; height: 12px;
            }
        """)
        f_row = QHBoxLayout()
        f_row.setSpacing(10)

        self.cbo_mode = QComboBox(filter_card)
        self.cbo_mode.addItem("Lịch sử xe vào", "entries")
        self.cbo_mode.addItem("Lịch sử xe ra", "exits")
        self.cbo_mode.currentIndexChanged.connect(self.controller.refresh_data)

        self.txt_plate = QLineEdit()
        self.txt_plate.setPlaceholderText("Nhập biển số và nhấn Enter")
        self.txt_plate.returnPressed.connect(self.controller.refresh_data)

        self.cbo_guest = QComboBox(filter_card)
        self.cbo_guest.addItem("Tất cả khách", "")
        self.cbo_guest.addItem("Cư dân", "cu_dan")
        self.cbo_guest.addItem("Vãng lai", "vang_lai")

        today = _parking_today()
        self.dt_start = QDateEdit(today.addDays(-30), filter_card)
        self.dt_end = QDateEdit(today, filter_card)
        for date_edit in (self.dt_start, self.dt_end):
            date_edit.setCalendarPopup(True)
            date_edit.setDisplayFormat("dd-MM-yyyy")
            _configure_parking_date_edit(date_edit)
            date_edit.setKeyboardTracking(False)
            date_edit.dateChanged.connect(self.refresh_data)

        for combo in (self.cbo_mode, self.cbo_guest):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.cbo_guest.currentIndexChanged.connect(self.refresh_data)

        f_row.addWidget(self.cbo_mode)
        f_row.addWidget(self.txt_plate, 1)
        f_row.addWidget(self.cbo_guest)
        f_row.addWidget(QLabel("Từ:"))
        f_row.addWidget(self.dt_start)
        f_row.addWidget(QLabel("Đến:"))
        f_row.addWidget(self.dt_end)
        self.btn_today = set_button_variant(QPushButton("Hôm nay"), "default", "sm")
        self.btn_today.clicked.connect(self._filter_today)
        f_row.addWidget(self.btn_today)
        filter_card.body_layout.addLayout(f_row)
        root.addWidget(filter_card)
        root.addWidget(self.lbl_sub)

        list_card = emerald_card("Kết quả tra cứu", search_icon())
        columns = ["Mã lượt", "Biển số", "Loại khách", "Loại xe", "Vị trí", "Giờ vào", "Giờ ra", "Thanh toán", "Trạng thái"]
        self.tbl_history = FittedTable(columns)
        self.tbl_history.horizontalHeaderItem(len(columns) - 1).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.tbl_history.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.tbl_history.cellClicked.connect(lambda _row, _column: self.controller._open_selected_detail())
        self.tbl_history.itemActivated.connect(lambda _item: self.controller._open_selected_detail())
        list_card.body_layout.addWidget(self.tbl_history, 1)
        root.addWidget(list_card, 1)

    def _filter_today(self) -> None:
        today = _parking_today()
        with QSignalBlocker(self.dt_start), QSignalBlocker(self.dt_end):
            self.dt_start.setDate(today)
            self.dt_end.setDate(today)
        self.refresh_data()

    def refresh_data(self) -> None:
        return self.controller.refresh_data()

    def show_history_error(self, message: str) -> None:
        self.lbl_sub.setText(message)
        self.lbl_sub.show()

    def apply_history_items(self, items: List[Dict[str, Any]], mode: str = "entries") -> None:
        self._items = list(items)
        self.lbl_sub.hide()
        self.tbl_history.setRowCount(len(self._items))
        for i, row in enumerate(self._items):
            resident = row.get("loai_khach") == "cu_dan"
            exit_time = row.get("thoi_gian_ra")
            departed = row.get("trang_thai") == "da_ra_bai" or bool(exit_time)
            paid = 0 if resident else row.get("tien_thu")
            vehicle_type = str(row.get("ma_loai_xe") or "")
            values = [row.get("ma_luot_gui"), row.get("bien_so_xe"), "Cư dân" if resident else "Vãng lai"]
            time_format = "HH:mm:ss dd-MM-yyyy"
            position = row.get("ma_vi_tri")
            if vehicle_type == VehicleTypes.XE_MAY.value:
                position = row.get("ten_khu_vuc") or row.get("ma_khu_vuc")
            values += [
                {VehicleTypes.O_TO.value: "Ô tô", VehicleTypes.XE_MAY.value: "Xe máy"}.get(vehicle_type, vehicle_type),
                position,
                _format_parking_time(row.get("thoi_gian_vao"), time_format),
                _format_parking_time(exit_time, time_format),
                _fmt_vnd(paid) if departed and paid not in (None, "") else None,
            ]
            for column, value in enumerate(values):
                self.tbl_history.setItem(i, column, QTableWidgetItem(str(value or "—")))
            badge = StatusBadge("Đã ra bãi" if departed else "Đang gửi", "trong" if departed else "dang_co_xe",
                                variants=PARKING_BADGE_STYLES)
            badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            cell = QWidget()
            cell.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout = QHBoxLayout(cell)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignCenter)
            item = QTableWidgetItem()
            item.setSizeHint(QSize(badge.sizeHint().width() + 24, 0))
            self.tbl_history.setItem(i, len(values), item)
            self.tbl_history.setCellWidget(i, len(values), cell)
        self.tbl_history.fit_columns()

    def _open_selected_detail(self) -> None:
        return self.controller._open_selected_detail()


_EMERGENCY_PRESETS = (
    ("Cháy hoặc khói", "Báo cháy tại bãi xe",
     "Phát hiện dấu hiệu cháy hoặc khói tại bãi xe. Rời khu vực theo lối thoát hiểm và làm theo hướng dẫn của nhân viên."),
    ("Ngập hầm", "Cảnh báo ngập hầm",
     "Hầm xe có nguy cơ ngập. Tạm dừng xuống hầm, di chuyển đến nơi an toàn và chờ hướng dẫn."),
    ("Mất điện", "Mất điện tại bãi xe",
     "Bãi xe đang mất điện. Tạm dừng di chuyển phương tiện và làm theo hướng dẫn của nhân viên tại cổng."),
    ("Nghi rò rỉ khí", "Nghi có rò rỉ khí tại bãi xe",
     "Rời khu vực có mùi bất thường và báo Ban Quản lý từ nơi an toàn."),
    ("Sơ tán khẩn", "Yêu cầu sơ tán khỏi bãi xe",
     "Di chuyển theo lối thoát hiểm đến điểm tập trung được hướng dẫn. Tạm dừng việc lấy xe."),
)


_NOTICE_GROUP_LABELS = {
    NotifyRecipientGroups.TAT_CA.value: "Cư dân và nhân viên",
    NotifyRecipientGroups.CU_DAN.value: "Cư dân",
    NotifyRecipientGroups.NHAN_VIEN.value: "Nhân viên",
    NotifyRecipientGroups.CA_NHAN.value: "Cá nhân",
}

_MANAGER_NOTICES_THEME = Path(__file__).resolve().parents[1] / "theme/manager-notices.qss"
_NOTICE_LEVEL_ACCENTS = {
    NotifyLevels.QUAN_TRONG.value: "#815516",
    NotifyLevels.KHAN_CAP.value: "#842F2B",
}

def _notice_table(headers: List[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    style_table(table)
    table.setWordWrap(True)
    table.setTextElideMode(Qt.TextElideMode.ElideNone)
    header = table.horizontalHeader()
    header.setStretchLastSection(False)
    header.setSectionsMovable(False)
    header.setTextElideMode(Qt.TextElideMode.ElideNone)
    header.setMinimumSectionSize(max(96, *(header.sectionSizeHint(index) for index in range(len(headers)))))
    header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.setItemDelegate(WrappedTableTextDelegate(table))
    rows = table.verticalHeader()
    rows.setMinimumSectionSize(rows.defaultSectionSize())
    rows.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    return table


@contextmanager
def _update_notice_rows(table: QTableWidget, count: int):
    rows = table.verticalHeader()
    table.setUpdatesEnabled(False)
    rows.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    try:
        table.setRowCount(count)
        yield
    finally:
        rows.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.setUpdatesEnabled(True)


class _NoticeDialog(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self._backdrop = ArrivalBackdrop()
        self.setObjectName("ManagerNoticeDialog")
        self.setWindowIcon(notification_icon())

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        self._backdrop.paint(self)


class ComposeNoticeDialog(_NoticeDialog):
    def __init__(self, controller: ManagerNotifyController, parent: QWidget) -> None:
        super().__init__(parent)
        self.controller = controller
        self.setWindowTitle("Soạn thông báo")
        self.resize(600, 460)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        card = SectionCard()
        card.setStyleSheet("")
        root.addWidget(card, 1)

        self.form = QFormLayout()
        self.form.setSpacing(10)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.txt_title = QLineEdit()
        self.txt_content = QTextEdit()
        self.txt_content.setAcceptRichText(False)
        self.txt_content.setMinimumHeight(130)
        self.cbo_type, self.cbo_level, self.cbo_group = QComboBox(), QComboBox(), QComboBox()
        for combo, labels in ((self.cbo_type, NOTICE_TYPES), (self.cbo_level, LEVELS), (self.cbo_group, _NOTICE_GROUP_LABELS)):
            for code, label in labels.items():
                combo.addItem(label, code)
        self.cbo_type.setCurrentIndex(self.cbo_type.findData(NotifyTypes.BAO_TRI_KY_THUAT.value))
        self.cbo_level.setCurrentIndex(self.cbo_level.findData(NotifyLevels.BINH_THUONG.value))
        self.txt_target_id = QLineEdit()
        for label, control in (("Tiêu đề", self.txt_title), ("Người nhận", self.cbo_group),
                               ("Mã tài khoản", self.txt_target_id), ("Loại thông báo", self.cbo_type),
                               ("Mức độ", self.cbo_level), ("Nội dung", self.txt_content)):
            control.setAccessibleName(label)
            self.form.addRow(label, control)
        card.body_layout.addLayout(self.form, 1)

        actions = QHBoxLayout()
        actions.addStretch()
        close = set_button_variant(QPushButton("Hủy"), "default", "sm")
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        self.btn_send = set_button_variant(QPushButton("Gửi thông báo"), "primary", "sm")
        self.btn_send.setAutoDefault(False)
        self.btn_send.clicked.connect(self._send)
        actions.addWidget(close)
        actions.addWidget(self.btn_send)
        root.addLayout(actions)

        self.cbo_group.currentIndexChanged.connect(self._update_form)
        self.txt_title.textChanged.connect(self._update_form)
        self.txt_content.textChanged.connect(self._update_form)
        self.txt_target_id.textChanged.connect(self._update_form)
        self._update_form()

    def _update_form(self) -> None:
        personal = self.cbo_group.currentData() == NotifyRecipientGroups.CA_NHAN.value
        self.form.setRowVisible(self.txt_target_id, personal)
        complete = self.txt_title.text().strip() and self.txt_content.toPlainText().strip()
        self.btn_send.setEnabled(bool(complete and (not personal or self.txt_target_id.text().strip())))

    def _send(self) -> None:
        if not self.btn_send.isEnabled():
            return
        group = self.cbo_group.currentData()
        payload = {
            "tieu_de": self.txt_title.text().strip(),
            "noi_dung": self.txt_content.toPlainText().strip(),
            "loai_thong_bao": self.cbo_type.currentData(),
            "muc_do": self.cbo_level.currentData(),
            "nhom_nguoi_nhan": group,
            "ma_tai_khoan_ca_nhan": self.txt_target_id.text().strip() if group == NotifyRecipientGroups.CA_NHAN.value else None,
            "chi_cu_dan_va_nhan_vien": group == NotifyRecipientGroups.TAT_CA.value,
        }
        self.btn_send.setEnabled(False)
        sent = False
        try:
            sent = self.controller.send_notice(payload, self)
        finally:
            if not sent:
                self._update_form()
        if sent:
            self.accept()


class SentNoticeDetailDialog(_NoticeDialog):
    read_only = True

    def __init__(self, notice: Dict[str, Any], parent: QWidget) -> None:
        super().__init__(parent)
        self.notice_id = notice.get("ma_thong_bao")
        self._recipients: List[Dict[str, Any]] = []
        self.setWindowTitle("Chi tiết thông báo")
        self.resize(760, 580)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)

        message = emerald_card("Thông báo", notification_icon())
        self.title = message.title_label
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setWordWrap(True)
        self.sent_time = QLabel()
        self.sent_time.setObjectName("NoticeSentTime")
        self.content = QTextEdit()
        self.content.setReadOnly(True)
        self.content.setAccessibleName("Nội dung thông báo")
        self.content.setFixedHeight(112)
        for widget in (self.sent_time, self.content):
            message.body_layout.addWidget(widget)
        root.addWidget(message)

        recipients = emerald_card("Người nhận", people_icon())
        self.cbo_receipt_filter = QComboBox()
        self.cbo_receipt_filter.setAccessibleName("Trạng thái nhận")
        self.cbo_receipt_filter.addItem("Tất cả", "")
        self.cbo_receipt_filter.addItem("Đã nhận", NotifyAckStatus.DA_TIEP_NHAN.value)
        self.cbo_receipt_filter.addItem("Chưa nhận", NotifyAckStatus.CHUA_TIEP_NHAN.value)
        recipients.add_header_widget(self.cbo_receipt_filter)
        self.tbl_recipients = _notice_table(["Tài khoản", "Họ tên", "Vai trò", "Kết quả gửi", "Nhận / Đọc"])
        recipients.body_layout.addWidget(self.tbl_recipients, 1)
        self.cbo_receipt_filter.currentIndexChanged.connect(self._render_recipients)
        root.addWidget(recipients, 1)

        close = set_button_variant(QPushButton("Đóng"), "default", "sm")
        close.clicked.connect(self.accept)
        root.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
        self.set_notice(notice)

    def set_notice(self, notice: Dict[str, Any]) -> None:
        self.title.setText(str(notice.get("tieu_de") or "—"))
        self.sent_time.setText(_format_parking_time(notice.get("thoi_gian_gui"), "HH:mm:ss dd-MM-yyyy") or "—")
        content = str(notice.get("noi_dung") or "—")
        if self.content.toPlainText() != content:
            self.content.setPlainText(content)
        self._recipients = notice.get("recipients") or []
        self._render_recipients()

    def _render_recipients(self) -> None:
        status = self.cbo_receipt_filter.currentData()
        recipients = [recipient for recipient in self._recipients
                      if not status or (recipient.get("trang_thai_tiep_nhan") or NotifyAckStatus.CHUA_TIEP_NHAN.value) == status]
        table = self.tbl_recipients
        with _update_notice_rows(table, len(recipients)):
            for row, recipient in enumerate(recipients):
                role = ROLE_THEMES.get(recipient.get("vai_tro"))
                sent = recipient.get("trang_thai_gui") == "gui_thanh_cong"
                acknowledged = recipient.get("trang_thai_tiep_nhan") == NotifyAckStatus.DA_TIEP_NHAN.value
                read = "Đã đọc" if recipient.get("da_doc") else "Chưa đọc"
                values = (
                    str(recipient.get("ten_dang_nhap") or recipient.get("ma_tai_khoan_nhan") or "—"),
                    str(recipient.get("ho_ten_nhan") or "—"),
                    role.label if role else "—",
                    "Thành công" if sent else "Thất bại",
                    f"{'Đã tiếp nhận' if acknowledged else 'Chưa tiếp nhận'} · {read}",
                )
                for column, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    if column == 3:
                        item.setForeground(QColor(Colors.SUCCESS_TEXT if sent else Colors.ERROR_TEXT))
                    table.setItem(row, column, item)


class ManagerNotifyView(QWidget):
    """Màn hình 1.10 Quản lý Thông báo & Cảnh báo Khẩn cấp (Workflow 01)."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        read_only: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = ManagerNotifyController(self, socket_client)
        self.read_only = read_only
        self.setObjectName("ManagerNotices")
        self._backdrop = ArrivalBackdrop()
        apply_resident_emerald_stylesheet(self, _MANAGER_NOTICES_THEME)
        self._sent_items: List[Dict[str, Any]] = []
        self.notice_compose: Optional[ComposeNoticeDialog] = None
        self.notice_detail: Optional[SentNoticeDetailDialog] = None
        self.emergency_buttons: List[QPushButton] = []
        self._build_ui()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        self._backdrop.paint(self)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)

        if not self.read_only:
            emergency = emerald_card("Cảnh báo khẩn", alert_icon("#815516"),
                                     subtitle="Bấm để gửi ngay tới cư dân và nhân viên.")
            emergency.setProperty("urgent", True)
            buttons = QHBoxLayout()
            buttons.setSpacing(8)
            for label, title, content in _EMERGENCY_PRESETS:
                button = set_button_variant(QPushButton(label), "danger", "md")
                button.setToolTip(content)
                button.clicked.connect(lambda _checked=False, t=title, c=content: self.controller.send_emergency(t, c))
                self.emergency_buttons.append(button)
                buttons.addWidget(button, 1)
            emergency.body_layout.addLayout(buttons)
            root.addWidget(emergency)

        if self.read_only:
            sent_card = SectionCard()
            sent_card.setStyleSheet("")
        else:
            sent_card = emerald_card("Thông báo đã gửi", notification_icon())
            self.btn_compose = set_button_variant(QPushButton("Soạn thông báo"), "primary", "sm")
            self.btn_compose.clicked.connect(self._open_compose)
            sent_card.add_header_widget(self.btn_compose)
        self.tbl_sent = _notice_table(["Tiêu đề", "Phân loại", "Nhóm nhận", "Gửi / Lỗi", "Nhận / Đọc", "Giờ gửi"])
        self.tbl_sent.horizontalHeaderItem(1).setToolTip("Loại thông báo và mức độ")
        self.tbl_sent.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.tbl_sent.cellClicked.connect(self._open_sent_detail)
        self.tbl_sent.itemActivated.connect(lambda item: self._open_sent_detail(item.row()))
        sent_card.body_layout.addWidget(self.tbl_sent, 1)
        root.addWidget(sent_card, 1)

    def refresh_data(self) -> None:
        return self.controller.refresh_data()

    def apply_sent_items(self, items: List[Dict[str, Any]]) -> None:
        self._sent_items = list(items)
        with _update_notice_rows(self.tbl_sent, len(self._sent_items)):
            for i, it in enumerate(self._sent_items):
                notice_type = NOTICE_TYPES.get(it.get("loai_thong_bao"), "—")
                level = LEVELS.get(it.get("muc_do"), "—")
                classification = notice_type if notice_type == level else f"{notice_type} / {level}"
                group = it.get("nhom_nguoi_nhan")
                group_label = _NOTICE_GROUP_LABELS.get(group, "—")
                if group == NotifyRecipientGroups.TAT_CA.value and any(
                    recipient.get("vai_tro") not in (Roles.CU_DAN.value, Roles.NHAN_VIEN.value)
                    for recipient in (it.get("recipients") or [])
                ):
                    group_label = "Tất cả tài khoản"
                values = (
                    str(it.get("tieu_de") or "—"), classification,
                    group_label,
                    f"{it.get('so_gui_thanh_cong', 0)} / {it.get('so_gui_that_bai', 0)}",
                    f"{it.get('so_da_tiep_nhan', 0)} / {it.get('so_da_doc', 0)}",
                    _format_parking_time(it.get("thoi_gian_gui"), "HH:mm:ss dd-MM-yyyy") or "—",
                )
                for column, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    if column == 1:
                        accent = _NOTICE_LEVEL_ACCENTS.get(it.get("muc_do"))
                        if accent:
                            item.setForeground(QColor(accent))
                            font = self.tbl_sent.font()
                            font.setBold(True)
                            item.setFont(font)
                    self.tbl_sent.setItem(i, column, item)

        if self.notice_detail is not None:
            for item in self._sent_items:
                if item.get("ma_thong_bao") == self.notice_detail.notice_id:
                    self.notice_detail.set_notice(item)
                    break

    def _open_sent_detail(self, row: int, _column: int = 0) -> None:
        if self.notice_detail is not None or not 0 <= row < len(self._sent_items):
            return
        dialog = SentNoticeDetailDialog(self._sent_items[row], self)
        self.notice_detail = dialog
        dialog.finished.connect(lambda: setattr(self, "notice_detail", None))
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()

    def _open_compose(self) -> None:
        if self.read_only or self.notice_compose is not None:
            return
        dialog = ComposeNoticeDialog(self.controller, self)
        self.notice_compose = dialog
        dialog.finished.connect(lambda: setattr(self, "notice_compose", None))
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()
