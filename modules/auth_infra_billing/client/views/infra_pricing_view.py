"""Giao diện 3 Tab: Khu vực (1.4.5–9), Vị trí đỗ (1.4.10–14) & Bảng giá (1.5)."""

from modules.auth_infra_billing.client.controllers.infra_pricing import InfraPricingController
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from PySide6.QtCore import QDateTime, QSignalBlocker, QSize, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHeaderView,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.core_network.client.network.socket_client import SocketClient
from modules.monitoring_notify_stats.client.theme.components import (
    FittedTable, ReadOnlyBanner, SectionCard, StatusBadge, ToastNotification, WrappedTableTextDelegate, set_button_variant, style_table,
)
from modules.monitoring_notify_stats.client.theme.resident_media import camera_icon, location_icon, parking_icon, price_tag_icon, profile_icon, search_icon, vehicle_icon
from modules.monitoring_notify_stats.client.theme.role_shell import ArrivalBackdrop, apply_resident_emerald_stylesheet, emerald_card
from modules.monitoring_notify_stats.client.theme.tokens import Colors, Fonts, PARKING_BADGE_STYLES, SLOT_STATE_STYLES
from modules.core_network.shared.constants import (
    MONTHLY_RATE_VEHICLES, PricingGroups, PricingStatus, PricingUnits, SlotStatus, VehicleTypes, ZoneStatus,
    ZONE_STATUS_REASON_MAX_LENGTH,
    is_replaced_car_zone,
)
from modules.core_network.shared.protocol import Actions
from modules.vehicle_slots.client.views.slot_picker_dialog import ZoomableCavetDialog
from modules.vehicle_slots.client.views.vehicle_view import VehiclePhotoPanel


_ZONE_VEHICLE_LABELS = {VehicleTypes.O_TO.value: "Ô tô", VehicleTypes.XE_MAY.value: "Xe máy"}
_ZONE_STATUS_BADGES = {
    ZoneStatus.HOAT_DONG.value: ("Đang hoạt động", "success"),
    ZoneStatus.NGUNG_SU_DUNG.value: ("Ngừng sử dụng", "danger"),
}
_SLOT_BADGE_VARIANTS = {"trong": "success", "da_phan_cho": "primary", "dang_co_xe": "danger", "ngung_su_dung": "neutral"}
_SLOT_VEHICLE_STATUS = {
    "dang_hoat_dong": "Đang hoạt động", "ngung_hoat_dong": "Ngừng hoạt động",
    "cho_duyet": "Chờ duyệt", "ngung_hieu_luc": "Hết hiệu lực",
}
_PRICING_GROUP_LABELS = {
    PricingGroups.CHO_OTO_MAC_DINH.value: "Chỗ ô tô mặc định",
    PricingGroups.CHO_OTO_MUA_THEM.value: "Chỗ ô tô mua thêm",
    PricingGroups.XE_MAY_CU_DAN.value: "Xe máy cư dân",
    PricingGroups.KHACH_VANG_LAI.value: "Khách vãng lai",
}
_PRICING_UNIT_LABELS = {PricingUnits.THANG.value: "Tháng", PricingUnits.GIO.value: "Giờ", PricingUnits.LUOT.value: "Lượt"}
_VISITOR_UNIT_LABELS = {**_PRICING_UNIT_LABELS, PricingUnits.THANG.value: "Ngày (24 giờ)"}
_PRICING_STATUS_BADGES = {
    PricingStatus.DANG_AP_DUNG.value: ("Đang áp dụng", "success"),
    PricingStatus.NGUNG_AP_DUNG.value: ("Ngừng áp dụng", "danger"),
    "cho_ap_dung": ("Chờ áp dụng", "warning"),
    "chua_hieu_luc": ("Chưa hiệu lực", "neutral"),
}
_PRICING_THEME = Path(__file__).resolve().parents[1] / "assets" / "manager-pricing.qss"
_PRICING_BADGE_STYLES = {
    "neutral": {"bg": "#F0F3EF", "border": "#D0DCD4", "text": "#465E52"},
    "success": {"bg": "#D8E4DF", "border": "#A8BFB2", "text": "#1F6F54"},
    "warning": {"bg": "#F3E7CB", "border": "#D9B061", "text": "#694515"},
    "danger": {"bg": "#F4D8D4", "border": "#DDA49C", "text": "#842F2B"},
}


def _fmt_vnd(val: Any) -> str:
    try:
        whole, _, cents = f"{Decimal(str(val or 0)):,.2f}".partition(".")
        whole = whole.replace(",", ".")
        return f"{whole} đ" if cents == "00" else f"{whole},{cents} đ"
    except (InvalidOperation, TypeError, ValueError):
        return "0 đ"


def _pricing_time(value: Any) -> str:
    if not value:
        return "—"
    raw = str(value)
    stamp = QDateTime.fromString(raw.replace(" ", "T", 1), Qt.DateFormat.ISODate)
    return stamp.toString("HH:mm:ss dd-MM-yyyy") if stamp.isValid() else raw


def _pricing_display(pricing: Dict[str, Any]) -> Dict[str, str]:
    units = (_VISITOR_UNIT_LABELS if pricing.get("nhom_ap_dung") == PricingGroups.KHACH_VANG_LAI.value
             else _PRICING_UNIT_LABELS)
    return {
        "ma_bang_gia": str(pricing.get("ma_bang_gia") or "—"),
        "ma_loai_xe": _ZONE_VEHICLE_LABELS.get(pricing.get("ma_loai_xe"), pricing.get("ten_loai_xe") or "—"),
        "nhom_ap_dung": _PRICING_GROUP_LABELS.get(pricing.get("nhom_ap_dung"), "—"),
        "don_vi_tinh": units.get(pricing.get("don_vi_tinh"), "—"),
        "muc_phi": _fmt_vnd(pricing.get("muc_phi")),
        "thoi_gian_bat_dau": _pricing_time(pricing.get("thoi_gian_bat_dau")),
        "thoi_gian_ket_thuc": _pricing_time(pricing.get("thoi_gian_ket_thuc")),
    }


class ZoneFormDialog(QDialog):
    """Hộp thoại 1.4.5 / 1.4.7: Thêm mới hoặc Cập nhật khu vực bãi xe."""

    def __init__(
        self, zone: Optional[Dict[str, Any]] = None, parent: Optional[QWidget] = None
    ) -> None:
        super().__init__(parent)
        self._is_edit = zone is not None
        self.setWindowTitle("Sửa thông tin khu vực" if self._is_edit else "Thêm khu vực mới")
        self.setWindowIcon(location_icon())
        self.setMinimumWidth(420)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.txt_code = QLineEdit(str((zone or {}).get("ma_khu_vuc") or ""))
        self.txt_code.setReadOnly(self._is_edit)
        self.txt_name = QLineEdit(str((zone or {}).get("ten_khu_vuc") or ""))

        self.cbo_type = QComboBox()
        for code, label in _ZONE_VEHICLE_LABELS.items():
            self.cbo_type.addItem(label, code)
        if zone and zone.get("ma_loai_xe"):
            idx = self.cbo_type.findData(zone["ma_loai_xe"])
            if idx >= 0:
                self.cbo_type.setCurrentIndex(idx)
        self.cbo_type.setEnabled(not self._is_edit)

        self.spn_total = QSpinBox()
        self.spn_total.setRange(0, 5000)
        self.spn_total.setValue(int(zone.get("tong_so_cho") or 0) if zone is not None else 20)
        self.spn_total.setToolTip("Sức chứa hầm ô tô tự cập nhật theo số ô trong Quản lý vị trí đỗ.")
        self.cbo_type.currentIndexChanged.connect(self._sync_capacity)
        self._sync_capacity()

        form.addRow("Mã khu vực (*):", self.txt_code)
        form.addRow("Tên khu vực (*):", self.txt_name)
        form.addRow("Loại xe (*):", self.cbo_type)
        form.addRow("Tổng số chỗ:", self.spn_total)
        root.addLayout(form)

        row = QHBoxLayout()
        row.addStretch(1)
        btn_cancel = QPushButton("Hủy")
        set_button_variant(btn_cancel, "default", "sm")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Lưu khu vực" if self._is_edit else "Thêm khu vực")
        set_button_variant(btn_ok, "primary", "md")
        btn_ok.clicked.connect(self.accept)
        row.addWidget(btn_cancel)
        row.addWidget(btn_ok)
        root.addLayout(row)

    def get_payload(self) -> Dict[str, Any]:
        payload = {
            "ma_khu_vuc": self.txt_code.text().strip().upper(),
            "ten_khu_vuc": self.txt_name.text().strip(),
            "ma_loai_xe": self.cbo_type.currentData(),
        }
        if self.cbo_type.currentData() == VehicleTypes.XE_MAY.value:
            payload["tong_so_cho"] = self.spn_total.value()
        return payload

    def _sync_capacity(self) -> None:
        is_car = self.cbo_type.currentData() == VehicleTypes.O_TO.value
        self.spn_total.setReadOnly(is_car)
        if not self._is_edit:
            self.spn_total.setValue(0 if is_car else 20)


class ZoneDetailDialog(QDialog):
    """Thông tin và thao tác quản lý của một khu vực."""

    def __init__(self, zone: Dict[str, Any], parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Chi tiết khu vực")
        self.setWindowIcon(location_icon())
        self.setMinimumWidth(520)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        self.card = emerald_card("Chi tiết khu vực", location_icon())
        self.card.title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.card.title_label.setWordWrap(True)
        self.status = StatusBadge("—", variants=PARKING_BADGE_STYLES)
        self.card.add_header_widget(self.status)
        self.form = QFormLayout()
        self.form.setSpacing(8)
        self.fields = {}
        for key, label in (("ma_khu_vuc", "Mã khu"), ("ma_loai_xe", "Loại xe"),
                           ("tong_so_cho", "Tổng số chỗ"), ("so_xe_dang_gui", "Xe đang gửi"),
                           ("ly_do_ngung", "Lý do ngừng"), ("ly_do_hoat_dong_lai", "Lý do hoạt động lại")):
            value = QLabel()
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setWordWrap(True)
            self.fields[key] = value
            self.form.addRow(label, value)
        self.reason = QLineEdit()
        self.reason.setMaxLength(ZONE_STATUS_REASON_MAX_LENGTH)
        self.reason.setAccessibleName("Lý do thay đổi trạng thái")
        self.form.addRow("Lý do", self.reason)
        self.card.body_layout.addLayout(self.form)
        root.addWidget(self.card)

        actions = QHBoxLayout()
        close = QPushButton("Đóng")
        set_button_variant(close, "default", "sm")
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        actions.addStretch()
        self.btn_edit = QPushButton("Sửa khu vực")
        self.btn_stop = QPushButton("Ngừng hoạt động")
        self.btn_start = QPushButton("Hoạt động lại")
        for button, variant in ((self.btn_edit, "teal"), (self.btn_stop, "danger"), (self.btn_start, "success")):
            set_button_variant(button, variant, "sm")
            button.setAutoDefault(False)
            actions.addWidget(button)
        root.addLayout(actions)
        self.zone: Dict[str, Any] = {}
        self.reason.textChanged.connect(self._sync_zone_actions)
        self.set_zone(zone)

    def set_zone(self, zone: Dict[str, Any]) -> None:
        previous_state = self.zone.get("trang_thai_khu_vuc")
        self.zone = zone
        self.card.title_label.setText(str(zone.get("ten_khu_vuc") or zone.get("ma_khu_vuc") or "—"))
        state = zone.get("trang_thai_khu_vuc")
        label, _ = _ZONE_STATUS_BADGES.get(state, ("—", "neutral"))
        self.status.setText(label)
        self.status.set_variant(state)
        for key, field in self.fields.items():
            value = zone.get(key)
            if key == "ma_loai_xe":
                value = _ZONE_VEHICLE_LABELS.get(value, value)
            field.setText(str(value) if value not in (None, "") else "—")
        self.form.setRowVisible(self.fields["ly_do_ngung"], state == ZoneStatus.NGUNG_SU_DUNG.value and bool(zone.get("ly_do_ngung")))
        self.form.setRowVisible(self.fields["ly_do_hoat_dong_lai"], state == ZoneStatus.HOAT_DONG.value and bool(zone.get("ly_do_hoat_dong_lai")))
        if state != previous_state:
            self.reason.clear()
        action = "ngừng hoạt động" if state == ZoneStatus.HOAT_DONG.value else "hoạt động lại"
        self.reason.setPlaceholderText(f"Nhập lý do {action} (bắt buộc)")
        self._sync_zone_actions()

    def _sync_zone_actions(self) -> None:
        state = self.zone.get("trang_thai_khu_vuc")
        occupied = int(self.zone.get("so_xe_dang_gui") or 0) > 0
        has_reason = bool(self.reason.text().strip())
        self.btn_stop.setEnabled(state == ZoneStatus.HOAT_DONG.value and not occupied and has_reason)
        self.btn_stop.setToolTip("Khu vực còn xe đang gửi." if occupied else "")
        supports_reason = "ly_do_hoat_dong_lai" in self.zone
        self.btn_start.setEnabled(state == ZoneStatus.NGUNG_SU_DUNG.value and supports_reason and has_reason)
        self.btn_start.setToolTip("Cần cập nhật Server để lưu lý do hoạt động lại." if not supports_reason else "")


class SlotFormDialog(QDialog):
    """Hộp thoại 1.4.10 / 1.4.12: Thêm mới hoặc Sửa thông tin vị trí đỗ."""

    def __init__(
        self,
        zones: List[Dict[str, Any]],
        slot: Optional[Dict[str, Any]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._is_edit = slot is not None
        self.setWindowTitle("Sửa vị trí đỗ" if self._is_edit else "Thêm vị trí đỗ mới")
        self.setWindowIcon(parking_icon())
        self.setMinimumWidth(420)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.txt_code = QLineEdit(str((slot or {}).get("ma_vi_tri") or ""))
        self.txt_code.setReadOnly(self._is_edit)

        self.cbo_zone = QComboBox()
        car_zones = [zone for zone in zones if zone.get("ma_loai_xe") == VehicleTypes.O_TO.value and (
            zone.get("trang_thai_khu_vuc") == ZoneStatus.HOAT_DONG.value
            or (slot is not None and zone.get("ma_khu_vuc") == slot.get("ma_khu_vuc"))
        )]
        for zone in sorted(car_zones, key=lambda z: z.get("ten_khu_vuc") or z["ma_khu_vuc"]):
            code = zone["ma_khu_vuc"]
            self.cbo_zone.addItem(zone.get("ten_khu_vuc") or code, code)
        self.cbo_zone.setPlaceholderText("Chọn hầm ô tô")
        self.cbo_zone.setCurrentIndex(-1)
        if slot and slot.get("ma_khu_vuc"):
            idx = self.cbo_zone.findData(slot["ma_khu_vuc"])
            if idx >= 0:
                self.cbo_zone.setCurrentIndex(idx)
        self.cbo_zone.setEnabled(not self._is_edit)

        self.txt_name = QLineEdit(str((slot or {}).get("ten_vi_tri") or ""))

        form.addRow("Mã vị trí (*):", self.txt_code)
        form.addRow("Hầm ô tô (*):", self.cbo_zone)
        form.addRow("Tên vị trí (*):", self.txt_name)
        root.addLayout(form)

        row = QHBoxLayout()
        row.addStretch(1)
        btn_cancel = QPushButton("Hủy")
        set_button_variant(btn_cancel, "default", "sm")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Lưu vị trí" if self._is_edit else "Thêm vị trí")
        set_button_variant(btn_ok, "primary", "md")
        btn_ok.clicked.connect(self.accept)
        if not self._is_edit:
            btn_ok.setEnabled(self.cbo_zone.currentData() is not None)
            self.cbo_zone.currentIndexChanged.connect(lambda: btn_ok.setEnabled(self.cbo_zone.currentData() is not None))
        row.addWidget(btn_cancel)
        row.addWidget(btn_ok)
        root.addLayout(row)

    def get_payload(self) -> Dict[str, Any]:
        return {
            "ma_vi_tri": self.txt_code.text().strip().upper(),
            "ma_khu_vuc": self.cbo_zone.currentData() or "",
            "ten_vi_tri": self.txt_name.text().strip() or self.txt_code.text().strip().upper(),
        }


class PricingFormDialog(QDialog):
    """Hộp thoại 1.5.1 / 1.5.2: Tạo mới hoặc Sửa mức phí bảng giá."""

    def __init__(
        self, pricing: Optional[Dict[str, Any]] = None, parent: Optional[QWidget] = None
    ) -> None:
        super().__init__(parent)
        self._is_edit = pricing is not None
        themed = parent is not None and bool(parent.property("managerPricing"))
        title = "Sửa bảng giá" if self._is_edit else "Tạo bảng giá mới"
        self.setWindowTitle(title)
        if themed:
            self.setWindowIcon(price_tag_icon())
        self.setMinimumWidth(420)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.cbo_type = QComboBox()
        for code, label in _ZONE_VEHICLE_LABELS.items():
            self.cbo_type.addItem(label, code)
        if pricing and pricing.get("ma_loai_xe"):
            idx = self.cbo_type.findData(pricing["ma_loai_xe"])
            if idx >= 0:
                self.cbo_type.setCurrentIndex(idx)
        self.cbo_type.setEnabled(not self._is_edit)

        self.cbo_group = QComboBox()
        for code, label in _PRICING_GROUP_LABELS.items():
            self.cbo_group.addItem(label, code)
        if pricing and pricing.get("nhom_ap_dung"):
            idx = self.cbo_group.findData(pricing["nhom_ap_dung"])
            if idx >= 0:
                self.cbo_group.setCurrentIndex(idx)
        self.cbo_group.setEnabled(not self._is_edit)

        self.cbo_unit = QComboBox()
        units = (_VISITOR_UNIT_LABELS if self.cbo_group.currentData() == PricingGroups.KHACH_VANG_LAI.value
                 else _PRICING_UNIT_LABELS)
        for code, label in units.items():
            self.cbo_unit.addItem(label, code)
        if pricing and pricing.get("don_vi_tinh"):
            idx = self.cbo_unit.findData(pricing["don_vi_tinh"])
            if idx >= 0:
                self.cbo_unit.setCurrentIndex(idx)
        self.cbo_unit.setEnabled(not self._is_edit)
        if not self._is_edit:
            self.cbo_group.currentIndexChanged.connect(self._sync_applicable_fields)
            self._sync_applicable_fields()

        self.spn_fee = QDoubleSpinBox()
        self.spn_fee.setRange(0, 9_999_999_999.99)
        self.spn_fee.setDecimals(2)
        self.spn_fee.setSingleStep(10_000)
        fee = (pricing or {}).get("muc_phi")
        self.spn_fee.setValue(float(fee) if fee is not None else 100_000)

        form.addRow("Loại phương tiện:", self.cbo_type)
        form.addRow("Nhóm áp dụng:", self.cbo_group)
        form.addRow("Đơn vị tính:", self.cbo_unit)
        form.addRow("Mức phí (VNĐ):", self.spn_fee)
        if themed:
            card = emerald_card(title, price_tag_icon())
            card.body_layout.addLayout(form)
            root.addWidget(card)
        else:
            root.addLayout(form)

        row = QHBoxLayout()
        row.addStretch(1)
        btn_cancel = QPushButton("Hủy")
        set_button_variant(btn_cancel, "default", "sm")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Lưu mức giá" if self._is_edit else "Tạo bảng giá")
        set_button_variant(btn_ok, "primary", "md")
        btn_ok.clicked.connect(self.accept)
        row.addWidget(btn_cancel)
        row.addWidget(btn_ok)
        root.addLayout(row)

    def _sync_applicable_fields(self) -> None:
        required_type = MONTHLY_RATE_VEHICLES.get(self.cbo_group.currentData())
        if required_type:
            self.cbo_type.setCurrentIndex(self.cbo_type.findData(required_type))
        self.cbo_type.setEnabled(required_type is None)
        self.cbo_unit.clear()
        if required_type:
            self.cbo_unit.addItem(_PRICING_UNIT_LABELS[PricingUnits.THANG.value], PricingUnits.THANG.value)
        else:
            for unit in (PricingUnits.GIO, PricingUnits.LUOT, PricingUnits.THANG):
                self.cbo_unit.addItem(_VISITOR_UNIT_LABELS[unit.value], unit.value)
        self.cbo_unit.setEnabled(required_type is None)

    def get_payload(self, ma_bang_gia: Optional[int] = None) -> Dict[str, Any]:
        if self._is_edit:
            return {"ma_bang_gia": ma_bang_gia, "muc_phi": self.spn_fee.value()}
        return {
            "ma_loai_xe": self.cbo_type.currentData(),
            "nhom_ap_dung": self.cbo_group.currentData(),
            "don_vi_tinh": self.cbo_unit.currentData(),
            "muc_phi": self.spn_fee.value(),
        }


class PricingDetailDialog(QDialog):
    def __init__(self, pricing: Dict[str, Any], parent: QWidget, *, read_only: bool = False) -> None:
        super().__init__(parent)
        themed = bool(parent.property("managerPricing"))
        self.setWindowTitle("Chi tiết bảng giá")
        if themed:
            self.setProperty("managerPricing", True)
            self.setWindowIcon(price_tag_icon())
        self.setMinimumWidth(480)
        self.read_only = read_only
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)
        self.card = emerald_card("Bảng giá", price_tag_icon()) if themed else SectionCard(title="Bảng giá")
        self.status = StatusBadge("—", variants=_PRICING_BADGE_STYLES if themed else None)
        self.card.add_header_widget(self.status)
        form = QFormLayout()
        form.setSpacing(8)
        self.fields = {}
        for key, label in (("ma_loai_xe", "Loại xe"), ("nhom_ap_dung", "Nhóm áp dụng"), ("don_vi_tinh", "Đơn vị tính"),
                           ("muc_phi", "Mức phí"), ("thoi_gian_bat_dau", "Bắt đầu áp dụng"),
                           ("thoi_gian_ket_thuc", "Kết thúc áp dụng")):
            value = QLabel()
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setWordWrap(True)
            if themed and key == "muc_phi":
                value.setObjectName("PricingDetailAmount")
            form.addRow(label, value)
            self.fields[key] = value
        self.card.body_layout.addLayout(form)
        root.addWidget(self.card)

        actions = QHBoxLayout()
        close = set_button_variant(QPushButton("Đóng"), "default", "sm")
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        actions.addStretch()
        if not read_only:
            self.btn_edit = set_button_variant(QPushButton("Sửa bảng giá"), "teal", "sm")
            self.btn_stop = set_button_variant(QPushButton("Ngừng áp dụng"), "danger", "sm")
            for button in (self.btn_edit, self.btn_stop):
                button.setAutoDefault(False)
                actions.addWidget(button)
        root.addLayout(actions)
        self.set_pricing(pricing)

    def set_pricing(self, pricing: Dict[str, Any]) -> None:
        self.pricing = pricing
        data = _pricing_display(pricing)
        self.card.title_label.setText(f"Bảng giá #{data['ma_bang_gia']}")
        status = pricing.get("trang_thai_gia")
        label, variant = _PRICING_STATUS_BADGES.get(pricing.get("trang_thai_hieu_luc", status), ("—", "neutral"))
        self.status.setText(label)
        self.status.set_variant(variant)
        for key, field in self.fields.items():
            field.setText(data[key])
        if not self.read_only:
            self.btn_stop.setEnabled(status == PricingStatus.DANG_AP_DUNG.value)


class ParkingSlotDetailDialog(QDialog):
    """Thông tin và thao tác quản lý của một vị trí đỗ."""

    def __init__(self, slot: Dict[str, Any], parent: QWidget,
                 load_photos: Callable[[Dict[str, Any]], tuple[str, list[str]]]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Chi tiết vị trí")
        self.setWindowIcon(parking_icon())
        self.setMinimumWidth(560)
        self._load_photos = load_photos
        self._photo_key = None
        self.slot: Dict[str, Any] = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)
        scroll = QScrollArea()
        scroll.setObjectName("ParkingSlotDetailScroll")
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        content = QWidget()
        details = QVBoxLayout(content)
        details.setContentsMargins(0, 0, 2, 0)
        details.setSpacing(10)
        scroll.setWidget(content)
        content.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        root.addWidget(scroll, 1)
        self.resize(640, min(650, self.screen().availableGeometry().height() - 54))

        self.card = emerald_card("Ô đỗ", parking_icon())
        self.card.title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.card.title_label.setWordWrap(True)
        self.status = StatusBadge("—", variants=PARKING_BADGE_STYLES)
        self.card.add_header_widget(self.status)
        self.form = QFormLayout()
        self.form.setSpacing(8)
        self.fields: Dict[str, QLabel] = {}
        for key, label in (("ma_vi_tri", "Mã vị trí"), ("ma_khu_vuc", "Khu vực"), ("ma_loai_xe", "Loại xe"),
                           ("can_ho_so_huu", "Căn hộ được cấp"), ("ly_do_ngung", "Lý do ngừng"),
                           ("ly_do_hoat_dong_lai", "Lý do kích hoạt lại")):
            self._add_field(self.form, key, label)
        self.card.body_layout.addLayout(self.form)
        details.addWidget(self.card)

        self.vehicle_card = emerald_card("Thông tin xe", vehicle_icon())
        vehicle_form = QFormLayout()
        vehicle_form.setSpacing(8)
        for key, label in (("bien_so_xe", "Biển số"), ("loai_xe", "Loại xe"), ("ten_hang_dong_xe", "Hãng / Dòng xe"),
                           ("mau_xe", "Màu xe"), ("trang_thai_xe", "Trạng thái đăng ký"),
                           ("loai_khach", "Đối tượng"), ("tinh_trang_gui", "Tình trạng gửi"), ("thoi_gian_vao", "Giờ vào")):
            self._add_field(vehicle_form, key, label)
        self.vehicle_card.body_layout.addLayout(vehicle_form)
        self._photo_layout = QVBoxLayout()
        self.vehicle_card.body_layout.addLayout(self._photo_layout)

        self.resident_card = emerald_card("Thông tin cư dân", profile_icon())
        resident_form = QFormLayout()
        resident_form.setSpacing(8)
        for key, label in (("ten_chu_xe", "Họ tên"), ("ma_can_ho", "Căn hộ"), ("so_dien_thoai", "Số điện thoại")):
            self._add_field(resident_form, key, label)
        self.resident_card.body_layout.addLayout(resident_form)
        details.addWidget(self.resident_card)
        details.addWidget(self.vehicle_card)
        details.addStretch()

        form = QFormLayout()
        self.reason = QLineEdit()
        self.reason.setMaxLength(ZONE_STATUS_REASON_MAX_LENGTH)
        self.reason.setPlaceholderText("Bắt buộc khi ngừng hoạt động, kích hoạt lại hoặc thu hồi")
        self.reason.setAccessibleName("Lý do thay đổi vị trí")
        form.addRow("Lý do", self.reason)
        root.addLayout(form)

        actions = QHBoxLayout()
        close = QPushButton("Đóng")
        close.clicked.connect(self.reject)
        self.btn_edit = QPushButton("Sửa vị trí")
        self.btn_stop = QPushButton("Ngừng hoạt động")
        self.btn_start = QPushButton("Kích hoạt lại")
        self.btn_revoke = QPushButton("Thu hồi")
        for button, variant in ((close, "default"), (self.btn_edit, "teal"), (self.btn_stop, "danger"),
                                (self.btn_start, "success"), (self.btn_revoke, "danger")):
            set_button_variant(button, variant, "sm")
            button.setAutoDefault(False)
            actions.addWidget(button)
            if button is close:
                actions.addStretch()
        root.addLayout(actions)
        self.reason.textChanged.connect(self._sync_actions)
        self.set_slot(slot)

    def _add_field(self, form: QFormLayout, key: str, label: str) -> None:
        value = QLabel()
        value.setTextFormat(Qt.TextFormat.PlainText)
        value.setWordWrap(True)
        self.fields[key] = value
        form.addRow(label, value)

    def set_slot(self, slot: Dict[str, Any]) -> None:
        old_action_state = (self.slot.get("trang_thai_vi_tri"), self.slot.get("can_ho_so_huu"))
        self.slot = slot
        self.card.subtitle_label.setText(str(slot.get("ten_vi_tri") or slot.get("ma_vi_tri") or ""))
        self.card.subtitle_label.setTextFormat(Qt.TextFormat.PlainText)
        self.card.subtitle_label.setVisible(bool(self.card.subtitle_label.text()))
        state = slot.get("trang_thai_vi_tri")
        self.status.setText(SLOT_STATE_STYLES.get(state, {}).get("label", "—"))
        self.status.set_variant(state)
        occupied = state == SlotStatus.DANG_CO_XE.value
        vehicle = slot.get("vehicle") or {}
        resident = vehicle.get("loai_khach") == "cu_dan"
        vehicle_type = vehicle.get("ma_loai_xe") or slot.get("ma_loai_xe")
        arrival = str(vehicle.get("thoi_gian_vao") or "")
        stamp = QDateTime.fromString(arrival.replace(" ", "T", 1), Qt.DateFormat.ISODate)
        fields = {
            **slot, **vehicle,
            "ma_khu_vuc": slot.get("ten_khu_vuc") or slot.get("ma_khu_vuc"),
            "ly_do_ngung": slot.get("ly_do_khu_vuc_ngung") or slot.get("ly_do_ngung"),
            "ma_loai_xe": _ZONE_VEHICLE_LABELS.get(slot.get("ma_loai_xe")),
            "loai_xe": _ZONE_VEHICLE_LABELS.get(vehicle_type),
            "trang_thai_xe": _SLOT_VEHICLE_STATUS.get(vehicle.get("trang_thai_xe")),
            "loai_khach": "Cư dân" if resident else "Vãng lai" if vehicle else None,
            "tinh_trang_gui": "Đang gửi" if vehicle.get("dang_trong_bai", occupied) else "Chưa có xe tại vị trí",
            "thoi_gian_vao": stamp.toString("HH:mm:ss dd/MM/yyyy") if stamp.isValid() else arrival,
        }
        for key, field in self.fields.items():
            field.setText(str(fields.get(key) or "—"))
        self.form.setRowVisible(self.fields["ly_do_ngung"], bool(fields["ly_do_ngung"]))
        self.form.setRowVisible(self.fields["ly_do_hoat_dong_lai"], bool(slot.get("ly_do_hoat_dong_lai")))
        self.vehicle_card.setVisible(bool(vehicle) or occupied)
        self.resident_card.setVisible(resident)
        if vehicle:
            self._show_photos(vehicle)
        elif self._photo_layout.count():
            self._photo_layout.takeAt(0).widget().deleteLater()
            self._photo_key = None
        if old_action_state != (state, slot.get("can_ho_so_huu")):
            self.reason.clear()
        self._sync_actions()

    def _sync_actions(self) -> None:
        state = self.slot.get("trang_thai_vi_tri")
        occupied = state == SlotStatus.DANG_CO_XE.value
        stopped = state == SlotStatus.NGUNG_SU_DUNG.value
        zone_stopped = self.slot.get("trang_thai_khu_vuc") == ZoneStatus.NGUNG_SU_DUNG.value
        has_reason = bool(self.reason.text().strip())
        supports_activation_reason = "ly_do_hoat_dong_lai" in self.slot
        self.btn_stop.setEnabled(has_reason and not occupied and not stopped)
        self.btn_start.setEnabled(has_reason and stopped and not zone_stopped and supports_activation_reason)
        self.btn_revoke.setEnabled(has_reason and bool(self.slot.get("can_ho_so_huu")) and not occupied)
        self.btn_start.setToolTip("Kích hoạt lại khu vực trước." if zone_stopped else "")
        self.btn_stop.setToolTip("Chờ xe rời vị trí." if occupied else "")
        self.btn_revoke.setToolTip("Chỉ thu hồi sau khi xe rời ô đỗ." if occupied else "")

    def _show_photos(self, vehicle: Dict[str, Any]) -> None:
        media = vehicle.get("ho_so_xe") or {}
        key = (vehicle.get("ma_phuong_tien"), vehicle.get("ma_luot_gui"), vehicle.get("bien_so_xe"),
               media.get("anh_xe"), vehicle.get("duong_dan_cavet"), tuple(media.get("anh_cavet_bo_sung") or []))
        if key == self._photo_key:
            return

        self._photo_key = key
        if self._photo_layout.count():
            widget = self._photo_layout.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        photo, documents = self._load_photos(vehicle)
        panel = VehiclePhotoPanel(editable=False)
        panel.set_vehicle_photo(photo)
        panel.set_document_photos(documents)
        panel.btn_photo.setEnabled(not panel.btn_photo.icon().isNull())
        panel.btn_docs.setEnabled(not panel.btn_docs.icon().isNull())
        panel.btn_photo.clicked.connect(lambda: self._open_photo("Ảnh xe", [photo]))
        panel.btn_docs.clicked.connect(lambda: self._open_photo("Ảnh cà-vẹt", documents))
        self._photo_layout.addWidget(panel)

    def _open_photo(self, title: str, images: list[str]) -> None:
        dialog = ZoomableCavetDialog(title, images=images, parent=self, icon=camera_icon())
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()


class InfraPricingView(QWidget):
    """Màn hình 3 Tab: Khu vực (1.4.5–9), Vị trí (1.4.10–14) & Bảng giá (1.5)."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        read_only: bool = False,
        initial_tab: int = 0,
        parent: Optional[QWidget] = None,
        *,
        section: Optional[str] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = InfraPricingController(self, socket_client)
        self.read_only = read_only
        self.section = section
        self._pricing_backdrop = None
        if self._uses_compact_pricing():
            self.setObjectName("ManagerPricing")
            self.setProperty("managerPricing", True)
            self._pricing_backdrop = ArrivalBackdrop()
            apply_resident_emerald_stylesheet(self, _PRICING_THEME)
        self._zones: List[Dict[str, Any]] = []
        self._archived_zone_codes: set[str] = set()
        self._slots: List[Dict[str, Any]] = []
        self._pricings: List[Dict[str, Any]] = []
        self.zone_detail: Optional[ZoneDetailDialog] = None
        self.slot_detail: Optional[ParkingSlotDetailDialog] = None
        self.pricing_detail: Optional[PricingDetailDialog] = None
        self._build_ui()
        if section is None and 0 <= initial_tab < self.tabs.count():
            self.tabs.setCurrentIndex(initial_tab)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._pricing_backdrop is not None:
            self._pricing_backdrop.paint(self)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        margins = (20, 18, 20, 18)
        parking_tab = self.section in ("zones", "slots")
        if parking_tab:
            margins = (0, 12, 0, 0)
        elif self._uses_compact_pricing():
            margins = (0, 12, 0, 0) if self.read_only else (20, 16, 20, 16)
        root.setContentsMargins(*margins)
        root.setSpacing(14)

        if self.read_only and self.section is None:
            root.addWidget(ReadOnlyBanner(self))

        panels = {
            "zones": ("Khu vực đỗ xe", self._build_zones_tab),
            "slots": ("Vị trí / Ô đỗ", self._build_slots_tab),
            "pricing": ("Cấu hình Bảng giá", self._build_pricing_tab),
        }
        if self.section is not None:
            root.addWidget(panels[self.section][1](), 1)
            return

        lbl_title = QLabel("Hạ tầng Bãi giữ xe & Cấu hình Bảng giá")
        lbl_title.setStyleSheet(
            f"font-family: {Fonts.HEADING_FAMILY}; font-size: 21px; font-weight: 700; color: {Colors.TEXT_PRIMARY};"
        )
        root.addWidget(lbl_title)

        self.tabs = QTabWidget()
        for title, build_panel in panels.values():
            self.tabs.addTab(build_panel(), title)
        root.addWidget(self.tabs, 1)

    def _mark_mutation(self, btn: QPushButton) -> QPushButton:
        btn.setProperty("is_mutation", True)
        if self.read_only:
            btn.setEnabled(False)
            btn.setVisible(False)
        return btn

    def _build_zones_tab(self) -> QWidget:
        host = QWidget()
        lay = QVBoxLayout(host)
        parking_tab = self.section == "zones"
        manager_tab = parking_tab and not self.read_only
        lay.setContentsMargins(0, 0 if parking_tab else 10, 0, 0)
        card = SectionCard() if parking_tab else SectionCard(
            title="Quản lý Khu vực đỗ xe",
            subtitle="Khu vực chỉ được ngừng sử dụng khi không còn xe đang gửi (so_xe_dang_gui == 0)",
        )
        if parking_tab:
            card.setStyleSheet("")
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.txt_zone_kw = QLineEdit()
        self.txt_zone_kw.setPlaceholderText("Tìm theo mã hoặc tên khu vực…")
        bar.addWidget(self.txt_zone_kw, 2)
        if parking_tab:
            self.txt_zone_kw.setAccessibleName("Tìm khu vực")
            search = self.txt_zone_kw.addAction(search_icon(), QLineEdit.ActionPosition.LeadingPosition)
            search.setText("Tìm khu vực")
            search.triggered.connect(self.controller.refresh_zones)
            self.txt_zone_kw.returnPressed.connect(self.controller.refresh_zones)
        else:
            self.btn_zone_refresh = QPushButton("Tìm / Làm mới")
            set_button_variant(self.btn_zone_refresh, "default", "sm")
            self.btn_zone_refresh.clicked.connect(self.controller.refresh_zones)
            bar.addWidget(self.btn_zone_refresh)

        self.btn_zone_add = self._mark_mutation(QPushButton("Thêm khu vực"))
        set_button_variant(self.btn_zone_add, "primary", "sm")
        self.btn_zone_add.clicked.connect(self._create_zone)

        bar.addWidget(self.btn_zone_add)
        if not manager_tab and not self.read_only:
            for text, variant, handler in (
                ("Sửa khu vực", "teal", self._update_zone), ("Ngừng sử dụng", "danger", self._deactivate_zone),
                ("Kích hoạt lại", "success", self._activate_zone),
            ):
                button = self._mark_mutation(QPushButton(text))
                set_button_variant(button, variant, "sm")
                button.clicked.connect(handler)
                bar.addWidget(button)
        card.body_layout.addLayout(bar)

        self.tbl_zones = QTableWidget(0, 7)
        self.tbl_zones.setHorizontalHeaderLabels(
            ["Mã khu", "Tên khu vực", "Loại xe", "Tổng chỗ", "Đang gửi", "Trạng thái", "Lý do"]
        )
        style_table(self.tbl_zones)
        if parking_tab:
            header = self.tbl_zones.horizontalHeader()
            header.setStretchLastSection(False)
            header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            header.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
            for column in (1, 6):
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
                self.tbl_zones.setItemDelegateForColumn(column, WrappedTableTextDelegate(self.tbl_zones))
            header.setTextElideMode(Qt.TextElideMode.ElideNone)
            self.tbl_zones.setTextElideMode(Qt.TextElideMode.ElideNone)
            self.tbl_zones.setWordWrap(True)
            for column in (2, 3, 4, 5):
                self.tbl_zones.horizontalHeaderItem(column).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            rows = self.tbl_zones.verticalHeader()
            rows.setMinimumSectionSize(rows.defaultSectionSize())
            rows.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            if manager_tab:
                self.tbl_zones.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
                self.tbl_zones.cellClicked.connect(self._open_zone_detail)
                self.tbl_zones.itemActivated.connect(lambda item: self._open_zone_detail(item.row()))
        card.body_layout.addWidget(self.tbl_zones, 1)
        lay.addWidget(card, 1)
        return host

    def _build_slots_tab(self) -> QWidget:
        host = QWidget()
        lay = QVBoxLayout(host)
        manager_tab = self._uses_slot_details()
        parking_tab = self.section == "slots"
        lay.setContentsMargins(0, 0 if parking_tab else 10, 0, 0)
        card = SectionCard() if parking_tab else SectionCard(
            title="Quản lý Vị trí / Ô đỗ xe cụ thể",
            subtitle="Vị trí đang có xe (dang_co_xe) không được phép ngừng sử dụng",
        )
        if parking_tab:
            card.setStyleSheet("")
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.txt_slot_kw = QLineEdit()
        self.txt_slot_kw.setPlaceholderText("Tìm theo mã / tên vị trí...")
        self.cbo_slot_zone = QComboBox()
        self.cbo_slot_zone.addItem("Tất cả khu vực", "")
        self.cbo_slot_status = QComboBox()
        self.cbo_slot_status.addItem("Tất cả trạng thái", "")
        self.cbo_slot_status.addItem("Trống", "trong")
        self.cbo_slot_status.addItem("Đã phân chỗ", "da_phan_cho")
        self.cbo_slot_status.addItem("Đang có xe", "dang_co_xe")
        self.cbo_slot_status.addItem("Ngừng sử dụng", "ngung_su_dung")

        self.btn_slot_add = self._mark_mutation(QPushButton("Thêm vị trí"))
        set_button_variant(self.btn_slot_add, "primary", "sm")
        self.btn_slot_add.clicked.connect(self._create_slot)

        bar.addWidget(self.txt_slot_kw, 2)
        bar.addWidget(self.cbo_slot_zone, 1)
        bar.addWidget(self.cbo_slot_status, 1)
        if parking_tab:
            self.txt_slot_kw.setAccessibleName("Tìm vị trí")
            if manager_tab:
                self.txt_slot_kw.setPlaceholderText("Mã ô, tên vị trí, biển số hoặc căn hộ…")
            search = self.txt_slot_kw.addAction(search_icon(), QLineEdit.ActionPosition.LeadingPosition)
            search.setText("Tìm vị trí")
            search.triggered.connect(self.refresh_slots)
            self.txt_slot_kw.returnPressed.connect(self.refresh_slots)
            self.cbo_slot_zone.currentIndexChanged.connect(self.refresh_slots)
            self.cbo_slot_status.currentIndexChanged.connect(self.refresh_slots)
        else:
            self.btn_slot_refresh = QPushButton("Tìm / Làm mới")
            set_button_variant(self.btn_slot_refresh, "default", "sm")
            self.btn_slot_refresh.clicked.connect(self.refresh_slots)
            bar.addWidget(self.btn_slot_refresh)
        bar.addWidget(self.btn_slot_add)
        if not manager_tab and not self.read_only:
            for text, variant, handler in (
                ("Sửa vị trí", "teal", self._update_slot), ("Ngừng vị trí", "danger", self._deactivate_slot),
                ("Kích hoạt lại", "success", self._activate_slot),
            ):
                button = self._mark_mutation(QPushButton(text))
                set_button_variant(button, variant, "sm")
                button.clicked.connect(handler)
                bar.addWidget(button)
        card.body_layout.addLayout(bar)

        self.tbl_slots = QTableWidget(0, 7)
        self.tbl_slots.setHorizontalHeaderLabels(
            ["Mã ô", "Khu vực", "Tên vị trí", "Biển số" if manager_tab else "Nhóm",
             "Căn hộ sở hữu", "Trạng thái", "Lý do ngừng"]
        )
        style_table(self.tbl_slots)
        if parking_tab:
            self._fit_slot_columns()
        if manager_tab:
            self.tbl_slots.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
            self.tbl_slots.cellClicked.connect(self._open_slot_detail)
            self.tbl_slots.itemActivated.connect(lambda item: self._open_slot_detail(item.row()))
        card.body_layout.addWidget(self.tbl_slots, 1)
        lay.addWidget(card, 1)
        return host

    def _uses_slot_details(self) -> bool:
        return self.section == "slots" and not self.read_only

    def _fit_slot_columns(self) -> None:
        table = self.tbl_slots
        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionsMovable(False)
        header.setTextElideMode(Qt.TextElideMode.ElideNone)
        header.setMinimumSectionSize(max(96, header.sectionSizeHint(2), header.sectionSizeHint(6)))
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        for column in (2, 6):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        for column, width in ((0, 96), (1, 106), (3, 130), (4, 126), (5, 140)):
            table.setColumnWidth(column, max(width, header.sectionSizeHint(column)))
        table.setTextElideMode(Qt.TextElideMode.ElideNone)
        table.setWordWrap(True)
        table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        table.setItemDelegate(WrappedTableTextDelegate(table))
        rows = table.verticalHeader()
        rows.setMinimumSectionSize(rows.defaultSectionSize())
        rows.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)

    def _uses_compact_pricing(self) -> bool:
        return self.section == "pricing"

    def _build_pricing_tab(self) -> QWidget:
        compact = self._uses_compact_pricing()
        card = SectionCard() if compact else SectionCard(
            title="Cấu hình Bảng giá dịch vụ gửi xe",
            subtitle="Thay đổi bảng giá chỉ áp dụng cho hóa đơn/giao dịch mới, không làm sai lệch hóa đơn cũ",
        )
        if compact:
            card.setStyleSheet("")
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.cbo_price_group = QComboBox()
        self.cbo_price_group.addItem("Tất cả nhóm áp dụng", "")
        for code, label in _PRICING_GROUP_LABELS.items():
            self.cbo_price_group.addItem(label, code)

        self.cbo_price_status = QComboBox()
        self.cbo_price_status.addItem("Tất cả trạng thái", "")
        for code, (label, _) in _PRICING_STATUS_BADGES.items():
            self.cbo_price_status.addItem(label, code)

        for combo in (self.cbo_price_group, self.cbo_price_status):
            if compact:
                combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
            bar.addWidget(combo, 0 if compact else 1)
            combo.currentIndexChanged.connect(self.controller.refresh_pricing)
        bar.addStretch(1)
        if not self.read_only:
            self.btn_price_add = self._mark_mutation(QPushButton("Tạo bảng giá"))
            set_button_variant(self.btn_price_add, "primary", "sm")
            if compact:
                self.btn_price_add.setIcon(price_tag_icon("#F5F4F0"))
                self.btn_price_add.setIconSize(QSize(18, 18))
            self.btn_price_add.clicked.connect(self._create_pricing)
            bar.addWidget(self.btn_price_add)
        card.body_layout.addLayout(bar)

        self.tbl_pricing = FittedTable(
            ["Mã bảng giá", "Loại xe", "Nhóm áp dụng", "Đơn vị tính", "Mức phí", "Bắt đầu áp dụng", "Trạng thái"]
        )
        for column in (0, 1, 3, 5, 6):
            self.tbl_pricing.horizontalHeaderItem(column).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        if compact:
            self.tbl_pricing.horizontalHeaderItem(2).setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.tbl_pricing.horizontalHeaderItem(4).setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.tbl_pricing.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.tbl_pricing.cellClicked.connect(self._open_pricing_detail)
        self.tbl_pricing.itemActivated.connect(lambda item: self._open_pricing_detail(item.row()))
        card.body_layout.addWidget(self.tbl_pricing, 1)
        if compact:
            return card
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 10, 0, 0)
        lay.addWidget(card, 1)
        return host

    def refresh_data(self) -> None:
        if self.section != "pricing":
            self.refresh_zones()
        if self.section in (None, "slots"):
            self.refresh_slots()
        if self.section in (None, "pricing"):
            self.refresh_pricing()

    def refresh_zones(self) -> None:
        return self.controller.refresh_zones()

    def set_zones(self, items: List[Dict[str, Any]]) -> None:
        if self.section != "pricing":
            self._archived_zone_codes = {zone["ma_khu_vuc"] for zone in items if is_replaced_car_zone(zone)}
            items = [zone for zone in items if zone.get("ma_khu_vuc") not in self._archived_zone_codes]
        self._zones = items
        if self.section in (None, "slots"):
            current_zone = self.cbo_slot_zone.currentData()
            self.cbo_slot_zone.blockSignals(True)
            self.cbo_slot_zone.clear()
            self.cbo_slot_zone.addItem("Tất cả khu vực", "")
            zones = items
            if self._uses_slot_details():
                zones = sorted(items, key=lambda z: (z.get("ma_loai_xe") != VehicleTypes.O_TO.value,
                                                      z.get("ten_khu_vuc") or z["ma_khu_vuc"]))
            for z in zones:
                code = z["ma_khu_vuc"]
                name = z.get("ten_khu_vuc") or code
                self.cbo_slot_zone.addItem(name if self._uses_slot_details() else f"{code} — {name}", code)
            if current_zone:
                idx = self.cbo_slot_zone.findData(current_zone)
                if idx >= 0:
                    self.cbo_slot_zone.setCurrentIndex(idx)
            self.cbo_slot_zone.blockSignals(False)
        if self.section not in (None, "zones"):
            return

        parking_tab = self.section == "zones"
        status_width = 0
        self.tbl_zones.setRowCount(len(items))
        for idx, z in enumerate(items):
            status = str(z.get("trang_thai_khu_vuc") or "hoat_dong")
            kind = z.get("ma_loai_xe") or ""
            vehicle = _ZONE_VEHICLE_LABELS.get(kind, kind) if parking_tab else kind
            fields = (z.get("ma_khu_vuc") or "", z.get("ten_khu_vuc") or "", vehicle,
                      z.get("tong_so_cho") or 0, z.get("so_xe_dang_gui") or 0)
            for column, value in enumerate(fields):
                item = QTableWidgetItem(str(value))
                if parking_tab and column in (2, 3, 4):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.tbl_zones.setItem(idx, column, item)
            label, variant = (_ZONE_STATUS_BADGES.get(status, ("—", "neutral")) if parking_tab else
                              (status, "success" if status == ZoneStatus.HOAT_DONG.value else "neutral"))
            badge = (StatusBadge(label, status, variants=PARKING_BADGE_STYLES) if parking_tab
                     else StatusBadge(label, variant))
            badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self.tbl_zones.setCellWidget(idx, 5, badge)
            if parking_tab:
                badge.ensurePolished()
                status_width = max(status_width, badge.sizeHint().width())
            reason_key = "ly_do_hoat_dong_lai" if status == ZoneStatus.HOAT_DONG.value else "ly_do_ngung"
            reason = str(z.get(reason_key) or "—")
            item = QTableWidgetItem(reason)
            item.setToolTip(reason)
            self.tbl_zones.setItem(idx, 6, item)

        if parking_tab:
            # Chừa khoảng đệm của ô ngoài kích thước nhãn trạng thái.
            header_width = self.tbl_zones.horizontalHeader().sectionSizeHint(5)
            self.tbl_zones.setColumnWidth(5, max(header_width, status_width + 24))

        if self.zone_detail is not None:
            code = self.zone_detail.zone.get("ma_khu_vuc")
            updated = next((zone for zone in items if zone.get("ma_khu_vuc") == code), None)
            if code in self._archived_zone_codes:
                self.zone_detail.reject()
            elif updated is not None:
                self.zone_detail.set_zone(updated)

    def refresh_slots(self) -> None:
        return self.controller.refresh_slots()

    def set_slots(self, items: List[Dict[str, Any]]) -> None:
        selected = (self._selected_slot() or {}).get("ma_vi_tri")
        items = [slot for slot in items if slot.get("ma_khu_vuc") not in self._archived_zone_codes]
        self._slots = items
        manager_tab = self._uses_slot_details()
        parking_tab = self.section == "slots"
        rows = self.tbl_slots.verticalHeader()
        status_width = 0
        with QSignalBlocker(self.tbl_slots):
            if parking_tab:
                rows.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
            self.tbl_slots.setRowCount(len(items))
            for idx, s in enumerate(items):
                status = str(s.get("trang_thai_vi_tri") or "trong")
                zone = s.get("ten_khu_vuc") if manager_tab else None
                vehicle = s.get("vehicle") or {}
                identity = vehicle.get("bien_so_xe") if manager_tab else s.get("nhom_vi_tri")
                fields = (s.get("ma_vi_tri"), zone or s.get("ma_khu_vuc"), s.get("ten_vi_tri"), identity, s.get("can_ho_so_huu"))
                for column, value in enumerate(fields):
                    self.tbl_slots.setItem(idx, column, QTableWidgetItem(str(value or "—")))
                label = SLOT_STATE_STYLES.get(status, {}).get("label", "—") if parking_tab else status
                badge = (StatusBadge(label, status, variants=PARKING_BADGE_STYLES) if parking_tab
                         else StatusBadge(label, _SLOT_BADGE_VARIANTS.get(status, "neutral")))
                badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                if parking_tab:
                    cell = QWidget()
                    cell.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                    layout = QHBoxLayout(cell)
                    layout.setContentsMargins(3, 2, 3, 2)
                    layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignCenter)
                    self.tbl_slots.setCellWidget(idx, 5, cell)
                    badge.ensurePolished()
                    status_width = max(status_width, cell.sizeHint().width())
                else:
                    self.tbl_slots.setCellWidget(idx, 5, badge)
                reason = s.get("ly_do_khu_vuc_ngung") or s.get("ly_do_ngung") or s.get("ly_do_hoat_dong_lai") or "—"
                self.tbl_slots.setItem(idx, 6, QTableWidgetItem(str(reason)))
            if parking_tab:
                self.tbl_slots.setColumnWidth(5, max(self.tbl_slots.columnWidth(5), status_width + 24))
                rows.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            row = next((idx for idx, slot in enumerate(items) if slot.get("ma_vi_tri") == selected), -1)
            if row >= 0:
                self.tbl_slots.selectRow(row)
            else:
                self.tbl_slots.setCurrentCell(-1, -1)
                self.tbl_slots.clearSelection()
        if self.slot_detail is not None:
            code = self.slot_detail.slot.get("ma_vi_tri")
            updated = next((slot for slot in items if slot.get("ma_vi_tri") == code), None)
            if updated is None:
                self.slot_detail.reject()
            else:
                self.slot_detail.set_slot(updated)

    def _selected_slot(self) -> Optional[Dict[str, Any]]:
        row = self.tbl_slots.currentRow()
        if self.tbl_slots.selectedItems() and 0 <= row < len(self._slots):
            return self._slots[row]
        return None

    def _open_slot_detail(self, row: int, _column: int = 0) -> None:
        if self.read_only or self.slot_detail is not None or not 0 <= row < len(self._slots):
            return
        dialog = ParkingSlotDetailDialog(self._slots[row], self, self.controller.load_slot_photos)
        self.slot_detail = dialog
        dialog.btn_edit.clicked.connect(self._update_slot)
        dialog.btn_stop.clicked.connect(self._deactivate_slot)
        dialog.btn_start.clicked.connect(self._activate_slot)
        dialog.btn_revoke.clicked.connect(self._revoke_slot)
        dialog.finished.connect(self._close_slot_detail)
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()

    def _close_slot_detail(self) -> None:
        self.slot_detail = None

    def _slot_for_action(self) -> Optional[Dict[str, Any]]:
        return self.slot_detail.slot if self.slot_detail is not None else self._selected_slot()

    def _slot_action_reason(self, action: str) -> str:
        if self.slot_detail is not None:
            return self.slot_detail.reason.text().strip()
        reason, accepted = QInputDialog.getText(self, action, f"Lý do {action.lower()}")
        return reason.strip() if accepted else ""

    def _send_slot_action(self, action: str, payload: Dict[str, Any], success: str) -> None:
        detail = self.slot_detail
        if self.controller._call_action(action, payload, success, error_parent=detail):
            if detail is not None:
                detail.reason.clear()
            self.refresh_slots()

    def _revoke_slot(self) -> None:
        detail = self.slot_detail
        if detail is None or not detail.btn_revoke.isEnabled():
            return
        reason = detail.reason.text().strip()
        if not reason:
            return
        allocation = self.controller.load_slot_allocation(detail.slot)
        if allocation is None:
            return
        if allocation.get("dang_trong_bai") or allocation.get("trang_thai_vi_tri") == SlotStatus.DANG_CO_XE.value:
            ToastNotification.show_toast(detail, "Chỉ thu hồi sau khi xe rời ô đỗ.", variant="warning")
            self.refresh_slots()
            return

        self._send_slot_action(Actions.ALLOCATION_REVOKE, {
            "ma_phan_bo": allocation["ma_phan_bo"], "ly_do_thu_hoi": reason,
        }, "Đã thu hồi chỗ đỗ.")

    def refresh_pricing(self) -> None:
        return self.controller.refresh_pricing()

    def set_pricing_list(self, items: List[Dict[str, Any]]) -> None:
        self._pricings = items
        themed = self._uses_compact_pricing()
        table = self.tbl_pricing
        table.setRowCount(len(items))
        for idx, p in enumerate(items):
            data = _pricing_display(p)
            for column, key in enumerate(("ma_bang_gia", "ma_loai_xe", "nhom_ap_dung", "don_vi_tinh", "muc_phi", "thoi_gian_bat_dau")):
                item = QTableWidgetItem(data[key])
                item.setTextAlignment(Qt.AlignmentFlag(table.horizontalHeaderItem(column).textAlignment()))
                if themed and key == "muc_phi":
                    item.setForeground(QColor("#1F6F54"))
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                table.setItem(idx, column, item)
            status = p.get("trang_thai_hieu_luc", p.get("trang_thai_gia"))
            label, variant = _PRICING_STATUS_BADGES.get(status, ("—", "neutral"))
            badge = StatusBadge(label, variant, variants=_PRICING_BADGE_STYLES if themed else None)
            cell = QWidget()
            cell.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout = QHBoxLayout(cell)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignCenter)
            table.setCellWidget(idx, 6, cell)
            badge.ensurePolished()
            item = QTableWidgetItem()
            item.setData(Qt.ItemDataRole.AccessibleTextRole, label)
            item.setSizeHint(QSize(badge.sizeHint().width() + 24, 0))
            table.setItem(idx, 6, item)
        table.fit_columns()
        if self.pricing_detail is not None:
            price_id = self.pricing_detail.pricing["ma_bang_gia"]
            pricing = next((p for p in items if p["ma_bang_gia"] == price_id), None)
            if pricing is None:
                self.pricing_detail.reject()
            else:
                self.pricing_detail.set_pricing(pricing)


    def _create_zone(self) -> None:
        dlg = ZoneFormDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            if self.controller._call_action(Actions.INFRA_CREATE_ZONE, dlg.get_payload(), "Đã thêm khu vực mới."):
                self.refresh_zones()

    def _open_zone_detail(self, row: int, _column: int = 0) -> None:
        if self.read_only or self.zone_detail is not None or not 0 <= row < len(self._zones):
            return
        dialog = ZoneDetailDialog(self._zones[row], self)
        self.zone_detail = dialog
        dialog.btn_edit.clicked.connect(self._update_zone)
        dialog.btn_stop.clicked.connect(self._deactivate_zone)
        dialog.btn_start.clicked.connect(self._activate_zone)
        dialog.finished.connect(self._close_zone_detail)
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()

    def _close_zone_detail(self) -> None:
        self.zone_detail = None

    def _zone_for_action(self) -> Optional[Dict[str, Any]]:
        if self.zone_detail is not None:
            return self.zone_detail.zone
        row = self.tbl_zones.currentRow()
        return self._zones[row] if 0 <= row < len(self._zones) else None

    def _refresh_after_zone_action(self) -> None:
        if self.zone_detail is not None:
            self.zone_detail.accept()
        self.refresh_zones()

    def _update_zone(self) -> None:
        zone = self._zone_for_action()
        if zone is None:
            return
        dlg = ZoneFormDialog(zone=zone, parent=self.zone_detail or self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            if self.controller._call_action(Actions.INFRA_UPDATE_ZONE, dlg.get_payload(), "Đã cập nhật khu vực."):
                self._refresh_after_zone_action()

    def _zone_status_reason(self, action: str) -> str:
        if self.zone_detail is not None:
            return self.zone_detail.reason.text().strip()
        reason, accepted = QInputDialog.getText(self, action, f"Lý do {action.lower()}")
        return reason.strip() if accepted else ""

    def _deactivate_zone(self) -> None:
        zone = self._zone_for_action()
        if zone is None:
            return
        reason = self._zone_status_reason("Ngừng hoạt động")
        if reason:
            if self.controller._call_action(
                Actions.INFRA_DEACTIVATE_ZONE,
                {"ma_khu_vuc": zone["ma_khu_vuc"], "ly_do_ngung": reason},
                "Đã ngừng hoạt động khu vực.",
            ):
                self._refresh_after_zone_action()

    def _activate_zone(self) -> None:
        zone = self._zone_for_action()
        if zone is None:
            return
        if "ly_do_hoat_dong_lai" not in zone:
            ToastNotification.show_toast(self, "Cần cập nhật Server để lưu lý do hoạt động lại.", variant="warning")
            return
        reason = self._zone_status_reason("Hoạt động lại")
        if reason and self.controller._call_action(
            Actions.INFRA_ACTIVATE_ZONE,
            {"ma_khu_vuc": zone["ma_khu_vuc"], "ly_do_hoat_dong_lai": reason},
            "Khu vực đã hoạt động lại.",
        ):
            self._refresh_after_zone_action()

    def _create_slot(self) -> None:
        dlg = SlotFormDialog(zones=self._zones, parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            if self.controller._call_action(Actions.INFRA_CREATE_SLOT, dlg.get_payload(), "Đã thêm vị trí đỗ mới."):
                self.refresh_zones()
                self.refresh_slots()

    def _update_slot(self) -> None:
        slot = self._slot_for_action()
        if slot is None:
            return
        dlg = SlotFormDialog(zones=self._zones, slot=slot, parent=self.slot_detail or self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            if self.controller._call_action(Actions.INFRA_UPDATE_SLOT, dlg.get_payload(), "Đã cập nhật vị trí đỗ.",
                                            error_parent=self.slot_detail):
                self.refresh_slots()

    def _deactivate_slot(self) -> None:
        slot = self._slot_for_action()
        if slot is None:
            return
        reason = self._slot_action_reason("Ngừng hoạt động")
        if reason:
            self._send_slot_action(Actions.INFRA_DEACTIVATE_SLOT, {
                "ma_vi_tri": slot["ma_vi_tri"], "ly_do_ngung": reason,
            }, "Đã ngừng sử dụng vị trí.")

    def _activate_slot(self) -> None:
        slot = self._slot_for_action()
        if slot is None:
            return
        if "ly_do_hoat_dong_lai" not in slot:
            ToastNotification.show_toast(self.slot_detail or self, "Cần cập nhật Server để lưu lý do kích hoạt lại.",
                                         variant="warning")
            return
        reason = self._slot_action_reason("Kích hoạt lại")
        if reason:
            self._send_slot_action(Actions.INFRA_ACTIVATE_SLOT, {
                "ma_vi_tri": slot["ma_vi_tri"], "ly_do_hoat_dong_lai": reason,
            }, "Đã kích hoạt lại vị trí.")

    def _create_pricing(self) -> None:
        if self.read_only:
            return
        dlg = PricingFormDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            if self.controller._call_action(Actions.PRICING_CREATE, dlg.get_payload(), "Đã tạo bảng giá mới."):
                self.refresh_pricing()

    def _open_pricing_detail(self, row: int, _column: int = 0) -> None:
        if self.pricing_detail is not None or not 0 <= row < len(self._pricings):
            return
        detail = PricingDetailDialog(self._pricings[row], self, read_only=self.read_only)
        self.pricing_detail = detail
        if not self.read_only:
            detail.btn_edit.clicked.connect(self._update_pricing)
            detail.btn_stop.clicked.connect(self._deactivate_pricing)
        detail.finished.connect(lambda: setattr(self, "pricing_detail", None))
        detail.finished.connect(detail.deleteLater)
        detail.open()

    def _update_pricing(self) -> None:
        detail = self.pricing_detail
        if self.read_only or detail is None:
            return
        dlg = PricingFormDialog(pricing=detail.pricing, parent=detail)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._send_pricing_action(
                Actions.PRICING_UPDATE,
                dlg.get_payload(ma_bang_gia=detail.pricing["ma_bang_gia"]),
                "Đã cập nhật mức phí.",
            )

    def _deactivate_pricing(self) -> None:
        detail = self.pricing_detail
        if self.read_only or detail is None or not detail.btn_stop.isEnabled():
            return
        self._send_pricing_action(
            Actions.PRICING_DEACTIVATE,
            {"ma_bang_gia": detail.pricing["ma_bang_gia"]},
            "Đã ngừng áp dụng bảng giá.",
        )

    def _send_pricing_action(self, action, payload, message: str) -> None:
        detail = self.pricing_detail
        data = self.controller._call_change(action, payload, message, error_parent=detail)
        if data is None:
            return
        if detail is not None and data.get("pricing"):
            detail.set_pricing(data["pricing"])
        self.refresh_pricing()
