"""Định vị phương tiện cư dân trên sơ đồ bãi xe."""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QScroller,
    QHeaderView,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.core_network.client.network.socket_client import SocketClient
from modules.monitoring_notify_stats.client.theme.components import (
    EmptyStateWidget,
    PlateBadge,
    SectionCard,
    StatusBadge,
    set_button_variant,
    style_table,
)
from modules.monitoring_notify_stats.client.theme.role_shell import (
    apply_resident_emerald_stylesheet, compact_resident_card, resident_scroll_layout,
)
from modules.vehicle_slots.client.controllers.vehicle_lookup import VehicleLookupController
from modules.vehicle_slots.client.views.resident_garage_scene import STATUS, ResidentGarageScene


_LOOKUP_QSS = Path(__file__).with_name("resident-lookup.qss")


def _format_trip_time(value: Any, *, missing: str = "-") -> str:
    if not value:
        return missing
    try:
        return datetime.fromisoformat(str(value)).strftime("%H:%M:%S %d-%m-%Y")
    except ValueError:
        return str(value)


class VehicleStatusCard(QFrame):
    """Thẻ trạng thái phương tiện trực quan cho Cư dân."""

    locate_requested = Signal(dict)

    def __init__(
        self,
        vehicle: Dict[str, Any],
        selected: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.vehicle = vehicle
        in_yard = bool(vehicle.get("dang_trong_bai"))
        self.setObjectName("VehicleLocationCard")
        self.setProperty("vehicleSelected", selected)

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        # Hàng 1: Biển số + Badge trong bãi / ngoài bãi + Badge đăng ký
        top = QHBoxLayout()
        top.setSpacing(8)
        plate = PlateBadge(str(vehicle.get("bien_so_xe") or "---"))
        plate.setObjectName("LocationPlate")
        plate.setStyleSheet("")
        top.addWidget(plate)
        presence = StatusBadge("Trong bãi" if in_yard else "Ngoài bãi")
        presence.setObjectName("VehiclePresence")
        presence.setProperty("inGarage", in_yard)
        presence.setStyleSheet("")
        top.addWidget(presence)

        top.addStretch(1)
        root.addLayout(top)
        registration = {"cho_duyet": "Chờ duyệt", "ngung_hoat_dong": "Ngừng hoạt động",
                        "ngung_hieu_luc": "Hết hiệu lực"}.get(vehicle.get("trang_thai_xe"))
        if registration:
            root.addWidget(QLabel(registration))

        # Hàng 2: Tên xe & vị trí đỗ
        lbl_name = QLabel(
            f"{vehicle.get('ten_hang_dong_xe', '-')} · Màu: {vehicle.get('mau_xe') or '-'} "
            f"({vehicle.get('ten_loai_xe') or vehicle.get('ma_loai_xe', '')})"
        )
        lbl_name.setObjectName("LocationVehicleName")
        lbl_name.setWordWrap(True)
        root.addWidget(lbl_name)

        slot_code = vehicle.get("ma_vi_tri_co_dinh")
        zone_name = vehicle.get("ten_khu_vuc") or vehicle.get("ma_khu_vuc_phan_cong") or "Chưa phân khu"
        if slot_code:
            loc_txt = f"Vị trí cố định: Ô {slot_code} — {zone_name}"
        else:
            loc_txt = f"Khu vực đỗ: {zone_name}"
        lbl_loc = QLabel(loc_txt)
        lbl_loc.setObjectName("LocationSlot")
        lbl_loc.setWordWrap(True)
        root.addWidget(lbl_loc)

        # Hàng 3: Thời gian vào / ra gần nhất
        t_in = _format_trip_time(vehicle.get("thoi_gian_vao"), missing="Chưa có lượt vào")
        t_out = _format_trip_time(vehicle.get("thoi_gian_ra"), missing="Chưa có lượt ra")
        lbl_time = QLabel(f"Vào gần nhất: {t_in}\nRa gần nhất: {t_out}")
        lbl_time.setTextFormat(Qt.TextFormat.PlainText)
        lbl_time.setWordWrap(True)
        lbl_time.setObjectName("LocationTime")
        root.addWidget(lbl_time)

        # Hàng 4: Nút định vị
        actions = QHBoxLayout()
        actions.setSpacing(8)
        btn_locate = QPushButton("Định vị")
        set_button_variant(btn_locate, "primary", "sm")
        btn_locate.clicked.connect(lambda: self.locate_requested.emit(self.vehicle))

        actions.addWidget(btn_locate)
        actions.addStretch(1)
        root.addLayout(actions)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.locate_requested.emit(self.vehicle)
        super().mouseReleaseEvent(event)


class VehicleLookupView(QWidget):
    """Danh sách xe, bản đồ liên thông và lịch sử của xe đang chọn."""

    lookup_requested = Signal(str)

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        parent: Optional[QWidget] = None,
        *, phone_mode: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ResidentVehicleLookup")
        self.phone_mode = phone_mode
        apply_resident_emerald_stylesheet(self, _LOOKUP_QSS, phone_mode=phone_mode)
        self.controller = VehicleLookupController(self, socket_client)
        self._vehicles: List[Dict[str, Any]] = []
        self._selected_vehicle_id: Optional[int] = None
        self._build_ui()

    def _build_ui(self) -> None:
        phone = self.phone_mode
        root = resident_scroll_layout(self) if phone else QVBoxLayout(self)
        root.setContentsMargins(*(12, 12, 12, 12) if phone else (24, 22, 24, 22))
        root.setSpacing(10 if phone else 16)

        columns = QVBoxLayout() if phone else QHBoxLayout()
        columns.setSpacing(root.spacing())
        left_card = SectionCard(title="Danh sách phương tiện")
        if not phone:
            left_card.setFixedWidth(320)
        self.cards_scroll = QScrollArea()
        self.cards_scroll.setObjectName("LocationScroll")
        self.cards_scroll.setWidgetResizable(True)
        self.cards_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._cards_host = QWidget()
        self._cards_host.setObjectName("LocationList")
        self._cards_lay = QVBoxLayout(self._cards_host)
        self._cards_lay.setContentsMargins(2, 2, 2, 2)
        self._cards_lay.setSpacing(10)
        self._cards_lay.addStretch(1)
        self.cards_scroll.setWidget(self._cards_host)
        self._cards_host.setAutoFillBackground(False)
        self.cards_scroll.viewport().setAutoFillBackground(False)
        if phone:
            self.cards_scroll.setFixedHeight(170)
            self.cards_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            QScroller.grabGesture(self.cards_scroll.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        left_card.body_layout.addWidget(self.cards_scroll, 1)
        columns.addWidget(left_card)

        right_host = QWidget()
        right_lay = QVBoxLayout(right_host)
        right_lay.setContentsMargins(0, 0, 0, 0)
        right_lay.setSpacing(10)

        map_card = SectionCard(title="Sơ đồ bãi xe")
        self.scene_3d = ResidentGarageScene(mark_registered=True, label_font="Times New Roman")
        if phone:
            self.scene_3d.setMinimumWidth(0)
        self.map_warning = QLabel("Server đang gửi sơ đồ giới hạn. Khởi động lại Server để tải đủ các khu.")
        self.map_warning.setWordWrap(True)
        self.map_warning.setObjectName("LocationMapWarning")
        self.map_warning.hide()
        map_card.body_layout.addWidget(self.map_warning)
        map_card.body_layout.addWidget(self.scene_3d, 1)
        legend = (
            ("trong", "Trống"),
            ("dang_co_xe", "Đang đỗ"),
            ("ngung_su_dung", "Ngừng dùng"),
        )
        legend_label = QLabel("　".join(
            f'<span style="color:{STATUS[state]}">●</span> {label}' for state, label in legend
        ))
        legend_label.setWordWrap(phone)
        map_card.body_layout.addWidget(legend_label)
        right_lay.addWidget(map_card, 3)

        hist_card = SectionCard(title="Lịch sử ra vào")
        self.tbl_history = QTableWidget(0, 5)
        self.tbl_history.setHorizontalHeaderLabels(
            ["Mã lượt", "Thời gian vào", "Thời gian ra", "Khu vực / Ô", "Trạng thái"]
        )
        style_table(self.tbl_history)
        header = self.tbl_history.horizontalHeader()
        if phone:
            self.tbl_history.setMinimumHeight(170)
            header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
            for column, width in ((0, 60), (3, 76), (4, 92)):
                self.tbl_history.setColumnWidth(column, width)
            QScroller.grabGesture(self.tbl_history.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        else:
            header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for column in (1, 2):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        hist_card.body_layout.addWidget(self.tbl_history, 1)
        right_lay.addWidget(hist_card, 2)

        for card in (left_card, map_card, hist_card):
            card.setStyleSheet("")
            card.title_label.setStyleSheet("")
            if phone:
                compact_resident_card(card)

        columns.addWidget(right_host, 1)
        root.addLayout(columns, 1)

    def refresh_data(self) -> None:
        self.lookup_requested.emit("")

    def set_data(self, data: Dict[str, Any]) -> None:
        self.map_warning.setVisible(data.get("map_scope") not in ("all_active_zones", "current_zones"))
        self._vehicles = sorted(data.get("vehicles") or [], key=lambda v: not v.get("dang_trong_bai"))
        zones = data.get("zone_info") or {}
        self.scene_3d.set_layout(data.get("zone_maps") or {}, zones)

        if self._vehicles and (
            self._selected_vehicle_id is None
            or not any(v.get("ma_phuong_tien") == self._selected_vehicle_id for v in self._vehicles)
        ):
            self._selected_vehicle_id = self._vehicles[0].get("ma_phuong_tien")

        self._render_cards()
        selected = next(
            (v for v in self._vehicles if v.get("ma_phuong_tien") == self._selected_vehicle_id),
            None,
        )
        self._show_vehicle(selected)

    def _render_cards(self) -> None:
        while self._cards_lay.count():
            item = self._cards_lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.deleteLater()

        if not self._vehicles:
            empty = EmptyStateWidget(
                title="Chưa có phương tiện",
                description="Đăng ký xe tại mục Phương tiện & chỗ đỗ.",
            )
            empty.setObjectName("LocationEmpty")
            empty.setStyleSheet("")
            self._cards_lay.addWidget(empty)
            self._cards_lay.addStretch(1)
            return

        for v in self._vehicles:
            card = VehicleStatusCard(
                vehicle=v,
                selected=(v.get("ma_phuong_tien") == self._selected_vehicle_id),
            )
            card.locate_requested.connect(self._on_locate_vehicle)
            self._cards_lay.addWidget(card)
        self._cards_lay.addStretch(1)

    def _on_locate_vehicle(self, vehicle: Dict[str, Any]) -> None:
        self._selected_vehicle_id = vehicle.get("ma_phuong_tien")
        self._render_cards()
        self._show_vehicle(vehicle, locate=True)
        if self.phone_mode:
            self.findChild(QScrollArea, "ResidentPageScroll").ensureWidgetVisible(self.scene_3d, 0, 12)

    def select_vehicle(self, vehicle_id):
        selected = next((v for v in self._vehicles if v.get("ma_phuong_tien") == vehicle_id), None)
        if selected:
            self._on_locate_vehicle(selected)

    def _show_vehicle(self, vehicle, *, locate=False):
        if not vehicle:
            self._selected_vehicle_id = None
            self.scene_3d.clear_focus()
            self.tbl_history.setRowCount(0)
            return
        slot = vehicle.get("ma_vi_tri_co_dinh")
        zone = vehicle.get("ma_khu_vuc_phan_cong")
        is_moto = vehicle.get("ma_loai_xe") == "XE_MAY"
        target = zone if is_moto else slot
        if not vehicle.get("dang_trong_bai") or target not in self.scene_3d.targets:
            self.scene_3d.clear_focus()
        elif locate:
            place = (vehicle.get("ten_khu_vuc") or zone) if is_moto else slot
            plate = vehicle.get("bien_so_xe") or ""
            self.scene_3d.locate(target, f"{plate} · {place}")
        elif self.scene_3d.focused_code != target:
            self.scene_3d.clear_focus()

        history = list(vehicle.get("recent_history") or [])[:10]
        self.tbl_history.setRowCount(len(history))
        for idx, h in enumerate(history):
            self.tbl_history.setItem(idx, 0, QTableWidgetItem(str(h.get("ma_luot_gui") or "-")))
            self.tbl_history.setItem(idx, 1, QTableWidgetItem(_format_trip_time(h.get("thoi_gian_vao"))))
            self.tbl_history.setItem(idx, 2, QTableWidgetItem(_format_trip_time(h.get("thoi_gian_ra"))))
            loc = h.get("ma_vi_tri") or h.get("ten_khu_vuc") or h.get("ma_khu_vuc") or "-"
            self.tbl_history.setItem(idx, 3, QTableWidgetItem(str(loc)))
            state = h.get("trang_thai") or "—"
            self.tbl_history.setItem(idx, 4, QTableWidgetItem(
                {"dang_gui": "Trong bãi", "da_ra_bai": "Đã ra bãi"}.get(state, state)))
