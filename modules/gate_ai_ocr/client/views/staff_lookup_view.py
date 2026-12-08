"""Màn hình 2.5.1–2.5.3 Tra cứu Phương tiện tại chốt bảo vệ kèm lịch sử ảnh cổng vào/ra (Thành viên 5: Ny)."""

import base64
from datetime import datetime
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
    QFrame,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.shared.constants import VehicleTypes
from modules.gate_ai_ocr.client.controllers.staff_lookup import StaffLookupController
from modules.gate_ai_ocr.client.views.gate_theme import GatePage
from modules.monitoring_notify_stats.client.theme.components import set_button_variant, style_table
from modules.monitoring_notify_stats.client.theme.resident_media import profile_icon, vehicle_icon
from modules.monitoring_notify_stats.client.theme.role_shell import emerald_card


def _format_lookup_time(value: str) -> str:
    if not value:
        return "-"
    try:
        return datetime.fromisoformat(value).strftime("%H:%M:%S %d/%m/%Y")
    except ValueError:
        return value


def _configure_lookup_table(table: QTableWidget) -> None:
    style_table(table)
    table.setWordWrap(False)
    table.setTextElideMode(Qt.TextElideMode.ElideNone)
    table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    header = table.horizontalHeader()
    header.setStretchLastSection(False)
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)


def _status_item(text: str, color: str) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    item.setForeground(QColor(color))
    return item


class StaffLookupView(GatePage):
    """Màn hình 2.5.1–2.5.3: Tra cứu biển số, trạng thái trong/ngoài bãi và ảnh vào/ra."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("StaffLookup")
        self.controller = StaffLookupController(self, socket_client)
        self._items: List[Dict[str, Any]] = []
        self._current_history: List[Dict[str, Any]] = []
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        filter_panel = QFrame()
        filter_panel.setObjectName("LookupFilters")
        filter_bar = QHBoxLayout(filter_panel)
        filter_bar.setContentsMargins(12, 10, 12, 10)
        filter_bar.setSpacing(10)
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Nhập biển số cần tìm (VD: 51H-888.99 hoặc 88899)...")
        self.txt_search.returnPressed.connect(self.controller.refresh_data)
        filter_bar.addWidget(self.txt_search, 2)

        self.cbo_status = QComboBox()
        self.cbo_status.addItem("Tất cả trạng thái", "all")
        self.cbo_status.addItem("Đang đỗ trong bãi", "dang_do_trong_bai")
        self.cbo_status.addItem("Ngoài bãi", "ngoai_bai")
        self.cbo_status.currentIndexChanged.connect(self.controller.refresh_data)
        filter_bar.addWidget(self.cbo_status, 1)

        self.cbo_guest = QComboBox()
        self.cbo_guest.addItem("Tất cả loại khách", "all")
        self.cbo_guest.addItem("Xe cư dân", "cu_dan")
        self.cbo_guest.addItem("Xe vãng lai", "vang_lai")
        self.cbo_guest.currentIndexChanged.connect(self.controller.refresh_data)
        filter_bar.addWidget(self.cbo_guest, 1)

        self.btn_search = QPushButton("Tìm kiếm")
        set_button_variant(self.btn_search, "primary", "md")
        self.btn_search.clicked.connect(self.controller.refresh_data)
        filter_bar.addWidget(self.btn_search)
        root.addWidget(filter_panel)

        panels = QHBoxLayout()
        panels.setSpacing(16)

        # Cột trái: Bảng danh sách phương tiện (2.5.2)
        list_card = emerald_card("Danh sách phương tiện", vehicle_icon())
        self.tbl_vehicles = QTableWidget(0, 7)
        self.tbl_vehicles.setHorizontalHeaderLabels(
            ["Biển số", "Loại xe", "Phân loại", "Trạng thái", "Vị trí / Khu vực", "Vào gần nhất", "Ra gần nhất"]
        )
        _configure_lookup_table(self.tbl_vehicles)
        self.tbl_vehicles.itemSelectionChanged.connect(self._on_vehicle_selected)
        list_card.body_layout.addWidget(self.tbl_vehicles, 1)
        panels.addWidget(list_card, 58)

        # Cột phải: Chi tiết + Lịch sử lượt gửi + Ảnh cổng vào/ra (2.5.3)
        detail_card = emerald_card("Chủ xe & lượt ra/vào", profile_icon())
        details = QFrame()
        details.setObjectName("LookupDetails")
        form = QFormLayout(details)
        form.setContentsMargins(12, 10, 12, 10)
        form.setSpacing(6)
        self.lbl_d_plate = QLabel("-")
        self.lbl_d_plate.setObjectName("LookupPlate")
        self.lbl_d_owner = QLabel("-")
        self.lbl_d_phone = QLabel("-")
        self.lbl_d_slot = QLabel("-")
        for value in (self.lbl_d_plate, self.lbl_d_owner, self.lbl_d_phone, self.lbl_d_slot):
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setWordWrap(True)
        form.addRow("Biển số:", self.lbl_d_plate)
        form.addRow("Chủ xe / Phân loại:", self.lbl_d_owner)
        form.addRow("Liên hệ:", self.lbl_d_phone)
        form.addRow("Vị trí / Khu vực:", self.lbl_d_slot)
        detail_card.body_layout.addWidget(details)

        self.tbl_history = QTableWidget(0, 5)
        self.tbl_history.setHorizontalHeaderLabels(
            ["Mã lượt", "Giờ vào", "Giờ ra", "Trạng thái", "Tiền thu"]
        )
        _configure_lookup_table(self.tbl_history)
        self.tbl_history.itemSelectionChanged.connect(self._on_history_selected)
        detail_card.body_layout.addWidget(self.tbl_history, 1)

        img_row = QHBoxLayout()
        img_row.setSpacing(10)

        self.lbl_img_in = QLabel("Chưa có ảnh vào")
        self.lbl_img_out = QLabel("Chưa có ảnh ra")
        for title, preview in (("Ảnh cổng vào", self.lbl_img_in), ("Ảnh cổng ra", self.lbl_img_out)):
            column = QVBoxLayout()
            caption = QLabel(title)
            caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
            caption.setProperty("class", "GateSectionTitle")
            preview.setObjectName("GatePhoto")
            preview.setAccessibleName(title)
            preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
            preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            preview.setFixedHeight(132)
            column.addWidget(caption)
            column.addWidget(preview)
            img_row.addLayout(column, 1)

        detail_card.body_layout.addLayout(img_row)
        panels.addWidget(detail_card, 48)
        root.addLayout(panels, 1)

    def refresh_data(self) -> None:
        return self.controller.refresh_data()

    def apply_lookup_data(self, data: Dict[str, Any]) -> None:
        old_vehicle = self.tbl_vehicles.currentRow()
        plate = self._items[old_vehicle].get("bien_so_xe") if 0 <= old_vehicle < len(self._items) else None
        old_turn = self.tbl_history.currentRow()
        stay_id = self._current_history[old_turn].get("ma_luot_gui") if 0 <= old_turn < len(self._current_history) else None
        items = list(data.get("items") or [])
        self._items = items

        self.tbl_vehicles.blockSignals(True)
        self.tbl_vehicles.setRowCount(len(items))
        for i, item in enumerate(items):
            vtype = "Ô tô" if item.get("ma_loai_xe") == VehicleTypes.O_TO.value else "Xe máy"
            in_yard = bool(item.get("dang_trong_bai"))
            slot_txt = str(item.get("ten_vi_tri") or item.get("ma_vi_tri") or item.get("ten_khu_vuc") or "-")
            self.tbl_vehicles.setItem(i, 0, QTableWidgetItem(str(item.get("bien_so_xe") or "")))
            self.tbl_vehicles.setItem(i, 1, QTableWidgetItem(vtype))
            self.tbl_vehicles.setItem(i, 2, QTableWidgetItem(str(item.get("phan_loai_text") or "")))
            status = _status_item("Đang trong bãi", "#1F6F54") if in_yard else _status_item("Ngoài bãi", "#465E52")
            self.tbl_vehicles.setItem(i, 3, status)
            self.tbl_vehicles.setItem(i, 4, QTableWidgetItem(slot_txt))
            history = item.get("history") or []
            for column, field in ((5, "thoi_gian_vao"), (6, "thoi_gian_ra")):
                value = item.get(f"{field}_gan_nhat") or next((turn[field] for turn in history if turn.get(field)), "")
                self.tbl_vehicles.setItem(i, column, QTableWidgetItem(_format_lookup_time(str(value))))
        self.tbl_vehicles.blockSignals(False)
        self.tbl_vehicles.resizeColumnsToContents()

        if items:
            row = next((i for i, item in enumerate(items) if item.get("bien_so_xe") == plate), 0)
            with QSignalBlocker(self.tbl_vehicles):
                self.tbl_vehicles.selectRow(row)
            self._show_vehicle_detail(items[row], stay_id if items[row].get("bien_so_xe") == plate else None)
        else:
            self._clear_detail()

    def _clear_detail(self) -> None:
        self._current_history = []
        self.lbl_d_plate.setText("-")
        self.lbl_d_owner.setText("-")
        self.lbl_d_phone.setText("-")
        self.lbl_d_slot.setText("-")
        self.tbl_history.setRowCount(0)
        self.lbl_img_in.clear()
        self.lbl_img_in.setText("Chưa có ảnh vào")
        self.lbl_img_out.clear()
        self.lbl_img_out.setText("Chưa có ảnh ra")

    def _on_vehicle_selected(self) -> None:
        row = self.tbl_vehicles.currentRow()
        if 0 <= row < len(self._items):
            self._show_vehicle_detail(self._items[row])

    def _show_vehicle_detail(self, item: Dict[str, Any], stay_id: Optional[str] = None) -> None:
        self.lbl_d_plate.setText(str(item.get("bien_so_xe") or "-"))
        owner_txt = str(item.get("ho_ten_chu_xe") or "-")
        if item.get("ma_can_ho"):
            owner_txt += f" (Căn hộ {item.get('ma_can_ho')})"
        self.lbl_d_owner.setText(owner_txt)
        self.lbl_d_phone.setText(str(item.get("so_dien_thoai") or "Không có"))
        slot_txt = f"{item.get('ten_vi_tri') or item.get('ma_vi_tri') or ''} · {item.get('ten_khu_vuc') or ''}".strip(" ·")
        self.lbl_d_slot.setText(slot_txt or "-")

        turns = list(item.get("history") or [])
        self._current_history = turns
        self.tbl_history.blockSignals(True)
        self.tbl_history.setRowCount(len(turns))
        for i, t in enumerate(turns):
            st = str(t.get("trang_thai") or "")
            self.tbl_history.setItem(i, 0, QTableWidgetItem(str(t.get("ma_luot_gui") or "-")))
            self.tbl_history.setItem(i, 1, QTableWidgetItem(_format_lookup_time(str(t.get("thoi_gian_vao") or ""))))
            time_out = t.get("thoi_gian_ra")
            self.tbl_history.setItem(i, 2, QTableWidgetItem(_format_lookup_time(str(time_out)) if time_out else "Đang gửi"))
            status = _status_item("Đang gửi", "#805619") if st == "dang_gui" else _status_item("Đã ra bãi", "#465E52")
            self.tbl_history.setItem(i, 3, status)
            paid = t.get("tien_thu")
            amount = f"{int(float(paid)):,} đ" if st == "da_ra_bai" and paid is not None else "—"
            self.tbl_history.setItem(i, 4, QTableWidgetItem(amount))
        self.tbl_history.blockSignals(False)
        self.tbl_history.resizeColumnsToContents()

        if turns:
            row = next((i for i, turn in enumerate(turns) if stay_id and turn.get("ma_luot_gui") == stay_id), 0)
            with QSignalBlocker(self.tbl_history):
                self.tbl_history.selectRow(row)
            self._show_turn_images(turns[row])
        else:
            self.lbl_img_in.clear()
            self.lbl_img_in.setText("Chưa có lịch sử vào")
            self.lbl_img_out.clear()
            self.lbl_img_out.setText("Chưa có lịch sử ra")

    def _on_history_selected(self) -> None:
        row = self.tbl_history.currentRow()
        if 0 <= row < len(self._current_history):
            self._show_turn_images(self._current_history[row])

    @staticmethod
    def _render_base64_to_label(label: QLabel, b64_str: str, empty_text: str) -> None:
        if not b64_str:
            label.clear()
            label.setText(empty_text)
            return
        try:
            raw = base64.b64decode(b64_str)
            pix = QPixmap()
            if pix.loadFromData(raw):
                label.setPixmap(
                    pix.scaled(
                        label.contentsRect().size(),
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
                return
        except Exception:
            pass
        label.clear()
        label.setText(empty_text)

    def _show_turn_images(self, turn: Dict[str, Any]) -> None:
        if "anh_vao_base64" not in turn and "anh_ra_base64" not in turn:
            self.controller.load_turn_images(turn)
        self._render_base64_to_label(
            self.lbl_img_in,
            str(turn.get("anh_vao_base64") or ""),
            "Không có ảnh cổng vào",
        )
        self._render_base64_to_label(
            self.lbl_img_out,
            str(turn.get("anh_ra_base64") or ""),
            "Không có ảnh cổng ra",
        )
