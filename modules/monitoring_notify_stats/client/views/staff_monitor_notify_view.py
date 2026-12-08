"""Giám sát sức chứa và vị trí đỗ theo khu vực."""

from collections import Counter
from typing import Any, Dict, Optional

from PySide6.QtCore import QSignalBlocker
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from modules.core_network.client.network.socket_client import SocketClient
from modules.monitoring_notify_stats.client.controllers.staff_monitor_notify import StaffMonitorController
from modules.monitoring_notify_stats.client.views.stats_history_view import SlotDetailDialog
from modules.monitoring_notify_stats.client.theme.components import StatCard
from modules.monitoring_notify_stats.client.theme.resident_media import location_icon, parking_icon
from modules.monitoring_notify_stats.client.theme.role_shell import ArrivalPage, PARKING_MONITOR_THEME, emerald_card
from modules.core_network.shared.constants import SlotStatus, VehicleTypes, ZoneStatus
from modules.core_network.shared.parking_layout import current_parking_overview, parking_zone_snapshots
from modules.vehicle_slots.client.views.resident_garage_scene import REGISTERED_SLOT_COLOR, STATUS, ResidentGarageScene


_CAPACITY_STATES = (
    (SlotStatus.DANG_CO_XE.value, "Đang có xe", STATUS["dang_co_xe"]),
    (SlotStatus.DA_PHAN_CHO.value, "Đã đăng ký", REGISTERED_SLOT_COLOR),
    (SlotStatus.TRONG.value, "Trống", STATUS["trong"]),
    (SlotStatus.NGUNG_SU_DUNG.value, "Ngừng dùng", STATUS["ngung_su_dung"]),
)


class StaffMonitorView(ArrivalPage):
    """Giám sát bãi xe dành cho nhân viên."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(PARKING_MONITOR_THEME, parent)
        self.controller = StaffMonitorController(self, socket_client)
        self._overview: Dict[str, Any] = {}
        self._visible_slots: Dict[str, Dict[str, Any]] = {}
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        self.zone_card = emerald_card("Sức chứa theo từng khu vực", location_icon())
        self.cbo_zone = QComboBox()
        self.cbo_zone.setAccessibleName("Lọc theo khu vực")
        self.cbo_zone.addItem("Tất cả khu vực", "")
        self.cbo_zone.currentIndexChanged.connect(self._on_area_changed)
        self.zone_card.add_header_widget(self.cbo_zone)

        # KPI 2.6.1
        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(12)
        self.card_capacity = StatCard("Tổng sức chứa", "—")
        self.card_free = StatCard("Trống", "—")
        self.card_in = StatCard("Xe đang gửi", "—")
        for card, kind in zip((self.card_capacity, self.card_free, self.card_in), ("capacity", "free", "occupied")):
            card.setStyleSheet("")
            card.setProperty("monitorStat", kind)
            card.lbl_title.setStyleSheet("")
            card.lbl_title.setObjectName("MonitorStatTitle")
            card.lbl_value.setStyleSheet("")
            card.lbl_value.setObjectName("MonitorStatValue")
            kpi_row.addWidget(card, 1)
        root.addLayout(kpi_row)

        self.zone_scroll = QScrollArea()
        self.zone_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.zone_scroll.setWidgetResizable(True)
        zone_content = QWidget()
        self.zone_bars_layout = QGridLayout(zone_content)
        self.zone_bars_layout.setContentsMargins(0, 0, 2, 0)
        self.zone_bars_layout.setSpacing(10)
        for column in range(3):
            self.zone_bars_layout.setColumnStretch(column, 1)
        self.zone_scroll.setWidget(zone_content)
        self.zone_card.body_layout.addWidget(self.zone_scroll)
        root.addWidget(self.zone_card)

        map_card = emerald_card("Sơ đồ bãi xe", parking_icon())
        self.scene_3d = ResidentGarageScene(mark_registered=True, label_font="Times New Roman")
        self.scene_3d.slot_clicked.connect(self._on_slot_clicked)
        map_card.body_layout.addWidget(self.scene_3d, 1)
        legend = QHBoxLayout()
        legend.setSpacing(16)
        for _, title, color in _CAPACITY_STATES:
            marker = QPixmap(10, 10)
            marker.fill(QColor(color))
            swatch = QLabel()
            swatch.setPixmap(marker)
            label = QLabel(title)
            label.setObjectName("MonitorLegendLabel")
            item = QHBoxLayout()
            item.setSpacing(6)
            item.addWidget(swatch)
            item.addWidget(label)
            legend.addLayout(item)
        legend.addStretch(1)
        map_card.body_layout.addLayout(legend)
        root.addWidget(map_card, 1)
        self._render_overview()

    def _on_slot_clicked(self, code: str) -> None:
        slot = self._visible_slots.get(code)
        if slot is not None:
            SlotDetailDialog(slot, parent=self, page_style=PARKING_MONITOR_THEME).exec()

    def _on_area_changed(self) -> None:
        self._render_overview()
        self.scene_3d.reset_view()

    def refresh_data(self) -> None:
        return self.controller.refresh_data()

    def apply_overview_data(self, data: Dict[str, Any]) -> None:
        first_load = not self._overview
        self._overview = current_parking_overview(data)
        selected = self.cbo_zone.currentData()
        with QSignalBlocker(self.cbo_zone):
            self.cbo_zone.clear()
            self.cbo_zone.addItem("Tất cả khu vực", "")
            for zone in self._ordered_zones():
                code = zone["ma_khu_vuc"]
                self.cbo_zone.addItem(zone.get("ten_khu_vuc") or code, code)
            self.cbo_zone.setCurrentIndex(max(0, self.cbo_zone.findData(selected)))
        self._render_overview()
        if first_load:
            self.scene_3d.reset_view()

    def _ordered_zones(self) -> list[dict]:
        return sorted(self._overview.get("zones") or [], key=lambda zone: (
            zone.get("ma_loai_xe") == VehicleTypes.XE_MAY.value, zone.get("ten_khu_vuc") or zone["ma_khu_vuc"],
        ))

    def _render_overview(self) -> None:
        zones, slots_by_area, counts_by_area = parking_zone_snapshots(self._overview)
        selected = self.cbo_zone.currentData()
        totals = [0, 0, 0]
        while self.zone_bars_layout.count():
            item = self.zone_bars_layout.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        scene_zones, maps = {}, {}
        for index, area in enumerate(self._ordered_zones()):
            code = area["ma_khu_vuc"]
            counts = counts_by_area[code]
            capacity, free, used = counts["capacity"], counts["free"], counts["occupied"]
            stopped = area.get("trang_thai_khu_vuc") == ZoneStatus.NGUNG_SU_DUNG.value
            registered = sum(
                bool(slot.get("da_dang_ky")) for slot in slots_by_area[code]
            )
            if (not selected and not stopped) or selected == code:
                totals[0] += capacity
                totals[1] += free
                totals[2] += used
            if not selected or selected == code:
                scene_zones[code] = zones[code]
                if area["ma_loai_xe"] == VehicleTypes.O_TO.value:
                    maps[code] = sorted(slots_by_area[code], key=lambda slot: slot["ma_vi_tri"])
            box = QFrame()
            box.setObjectName("MonitorZone")
            box.setProperty("selectedZone", selected == code)
            v = QVBoxLayout(box)
            v.setContentsMargins(12, 8, 12, 8)
            v.setSpacing(5)
            lbl = QLabel(zones[code]["ten_khu_vuc"])
            lbl.setObjectName("MonitorZoneName")
            v.addWidget(lbl)
            text = f"Sức chứa: {capacity} · Trống: {free} · Đang gửi: {used}"
            if area["ma_loai_xe"] == VehicleTypes.O_TO.value:
                text += f" · Đã đăng ký: {registered}"
            if stopped:
                text = f"Ngừng dùng · {capacity} chỗ"
            figures = QLabel(text)
            figures.setObjectName("MonitorZoneFigures")
            figures.setWordWrap(True)
            v.addWidget(figures)
            v.addWidget(self._capacity_bar(Counter({SlotStatus.TRONG.value: free, SlotStatus.DANG_CO_XE.value: used,
                                                    SlotStatus.DA_PHAN_CHO.value: counts["assigned"],
                                                    SlotStatus.NGUNG_SU_DUNG.value: counts["stopped"]})))
            self.zone_bars_layout.addWidget(box, index // 3, index % 3)
        self.zone_scroll.setVisible(bool(zones))
        self.zone_scroll.setFixedHeight(min(160, self.zone_bars_layout.sizeHint().height()))

        for card, total in zip((self.card_capacity, self.card_free, self.card_in), totals):
            card.set_value(str(total) if self._overview else "—")

        self._visible_slots = {slot["ma_vi_tri"]: slot for slots in maps.values() for slot in slots}
        self.scene_3d.set_layout(maps, scene_zones)

    @staticmethod
    def _capacity_bar(counts: Counter) -> QFrame:
        bar = QFrame()
        bar.setFixedHeight(10)
        bar.setStyleSheet("background-color: #E0E8E2; border-radius: 4px;")
        parts = QHBoxLayout(bar)
        parts.setContentsMargins(0, 0, 0, 0)
        parts.setSpacing(1)
        for state, title, color in _CAPACITY_STATES:
            if counts[state]:
                segment = QFrame()
                name = "Đã đăng ký, chưa có xe" if state == SlotStatus.DA_PHAN_CHO.value else title
                segment.setAccessibleName(f"{name}: {counts[state]}")
                segment.setToolTip(segment.accessibleName())
                segment.setStyleSheet(f"background-color: {color}; border-radius: 4px;")
                parts.addWidget(segment, counts[state])
        return bar
