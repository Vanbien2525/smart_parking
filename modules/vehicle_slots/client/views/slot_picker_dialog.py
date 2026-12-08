"""Hộp thoại chọn trực quan Ô đỗ Ô tô / Khu vực Xe máy & Xem ảnh Cà-vẹt phóng to/xoay.

Dùng chung cho:
- Quản lý duyệt yêu cầu đăng ký phương tiện (`1.4.2` — Workflow 05)
- Quản lý duyệt yêu cầu mua thêm chỗ đỗ ô tô (`1.4.16`)
- Xem ảnh cà-vẹt độ phân giải gốc có Zoom / Xoay (`ZoomableCavetDialog`)
"""

import base64
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QIcon, QPixmap, QTransform
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QScroller,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from modules.core_network.client.network.socket_client import SocketClient
from modules.monitoring_notify_stats.client.theme.components import (
    StatusBadge,
    set_button_variant,
)
from modules.monitoring_notify_stats.client.theme.resident_media import invoice_icon, parking_icon
from modules.monitoring_notify_stats.client.theme.tokens import Colors, Fonts, PARKING_BADGE_STYLES, SLOT_STATE_STYLES
from modules.monitoring_notify_stats.client.theme.role_shell import (
    apply_resident_emerald_stylesheet, emerald_card, resident_phone_dialog_size,
)
from modules.core_network.shared.constants import VehicleTypes
from modules.vehicle_slots.client.controllers.slot_picker import SlotPickerController


_APPROVAL_THEME = Path(__file__).with_name("request-approval.qss")
_SLOT_STYLES = {
    "success": PARKING_BADGE_STYLES["trong"],
    "primary": {"bg": "#F3E7CB", "border": "#D9B061", "text": "#694515"},
    "danger": PARKING_BADGE_STYLES["ngung_su_dung"],
    "neutral": PARKING_BADGE_STYLES["neutral"],
}


class CavetPreviewWidget(QWidget):
    """Khung hiển thị ảnh cà-vẹt hỗ trợ Phóng to (+), Thu nhỏ (-), Xoay 90° & Reset."""

    def __init__(self, parent: Optional[QWidget] = None, *, phone_mode: bool = False, themed: bool = False) -> None:
        super().__init__(parent)
        self._phone_mode = phone_mode
        self._base_pixmap: Optional[QPixmap] = None
        self._zoom = 1.0
        self._angle = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(8)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(6)

        self.btn_zoom_out = QPushButton("−" if phone_mode else "- Thu nhỏ")
        self.btn_zoom_in = QPushButton("+" if phone_mode else "+ Phóng to")
        if phone_mode:
            self.btn_zoom_out.setAccessibleName("Thu nhỏ")
            self.btn_zoom_in.setAccessibleName("Phóng to")
        self.btn_rotate = QPushButton("Xoay 90°")
        self.btn_reset = QPushButton("Mặc định")
        for btn in (self.btn_zoom_out, self.btn_zoom_in, self.btn_rotate, self.btn_reset):
            set_button_variant(btn, "default", "sm")

        self.lbl_zoom = QLabel("100%")
        family = '"Times New Roman"' if phone_mode or themed else Fonts.MONO_FAMILY
        self.lbl_zoom.setStyleSheet(f"font-family: {family}; font-size: 12px; color: {Colors.TEXT_MUTED};")

        self.btn_zoom_out.clicked.connect(lambda: self._adjust_zoom(-0.2))
        self.btn_zoom_in.clicked.connect(lambda: self._adjust_zoom(0.2))
        self.btn_rotate.clicked.connect(self._rotate_90)
        self.btn_reset.clicked.connect(self._reset_transform)

        toolbar.addWidget(self.btn_zoom_out)
        toolbar.addWidget(self.btn_zoom_in)
        toolbar.addWidget(self.btn_rotate)
        toolbar.addWidget(self.btn_reset)
        toolbar.addStretch(1)
        toolbar.addWidget(self.lbl_zoom)
        root.addLayout(toolbar)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumHeight(260)
        if themed:
            self.scroll.setObjectName("ApprovalCavetPreview")
        else:
            self.scroll.setStyleSheet(
                f"QScrollArea {{ background-color: {Colors.BG_ELEVATED}; "
                f"border: 1px solid {Colors.BORDER}; border-radius: 10px; }}"
            )

        self.lbl_image = QLabel("Chưa có ảnh cà-vẹt")
        self.lbl_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_image.setStyleSheet(f"color: {Colors.TEXT_MUTED}; padding: 16px;")
        self.scroll.setWidget(self.lbl_image)
        if themed:
            self.scroll.viewport().setAutoFillBackground(False)
            self.lbl_image.setAutoFillBackground(False)
        if phone_mode:
            self.lbl_image.setWordWrap(True)
            QScroller.grabGesture(self.scroll.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        root.addWidget(self.scroll, 1)

    def set_base64_image(self, b64_str: str) -> bool:
        """Nạp ảnh từ chuỗi Base64."""
        if not b64_str:
            self.clear_image("Chưa có dữ liệu ảnh cà-vẹt")
            return False
        text = b64_str.strip()
        if text.startswith("data:") and ";base64," in text:
            text = text.split(";base64,", 1)[1]
        try:
            raw = base64.b64decode(text)
        except Exception:
            self.clear_image("Dữ liệu ảnh Base64 không hợp lệ")
            return False
        pix = QPixmap()
        if not pix.loadFromData(raw):
            self.clear_image("Không giải mã được định dạng ảnh")
            return False
        self.set_pixmap(pix)
        return True

    def set_pixmap(self, pixmap: QPixmap) -> None:
        self._base_pixmap = pixmap
        self._zoom = 1.0
        self._angle = 0
        self._render_pixmap()

    def clear_image(self, message: str = "Chưa có ảnh cà-vẹt") -> None:
        self._base_pixmap = None
        self.lbl_image.setPixmap(QPixmap())
        self.lbl_image.setText(message)
        self.lbl_zoom.setText("100%")

    def _adjust_zoom(self, delta: float) -> None:
        self._zoom = max(0.4, min(3.0, round(self._zoom + delta, 2)))
        self._render_pixmap()

    def _rotate_90(self) -> None:
        self._angle = (self._angle + 90) % 360
        self._render_pixmap()

    def _reset_transform(self) -> None:
        self._zoom = 1.0
        self._angle = 0
        self._render_pixmap()

    def _render_pixmap(self) -> None:
        self.lbl_zoom.setText(f"{int(round(self._zoom * 100))}%")
        if self._base_pixmap is None or self._base_pixmap.isNull():
            return
        transformed = self._base_pixmap
        if self._angle != 0:
            transformed = transformed.transformed(
                QTransform().rotate(self._angle),
                Qt.TransformationMode.SmoothTransformation,
            )
        fit_width = self.window().width() - 72 if self._phone_mode else 540
        target_w = max(80, int(min(transformed.width(), fit_width) * self._zoom))
        target_h = max(80, int(min(transformed.height(), 420) * self._zoom))
        scaled = transformed.scaled(
            target_w,
            target_h,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.lbl_image.setText("")
        self.lbl_image.setPixmap(scaled)


class ZoomableCavetDialog(QDialog):
    """Hộp thoại phóng to & đối chiếu ảnh cà-vẹt (dùng cho Quản lý & Cư dân)."""

    def __init__(
        self,
        title: str = "Ảnh Giấy Đăng Ký Xe (Cà-vẹt)",
        image_base64: str = "",
        socket_client: Optional[SocketClient] = None,
        ma_phuong_tien: Optional[int] = None,
        duong_dan_cavet: str = "",
        parent: Optional[QWidget] = None,
        *,
        images: Optional[List[str]] = None,
        icon: QIcon | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        phone = bool(getattr(parent, "phone_mode", False))
        if icon is not None:
            self.setObjectName("ApprovalCavetDialog")
            self.setWindowIcon(icon)
            apply_resident_emerald_stylesheet(self, _APPROVAL_THEME, phone_mode=phone)
        if phone:
            self.resize(resident_phone_dialog_size(parent))
        else:
            self.setMinimumSize(680, 540)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(*(10, 12, 10, 12) if phone else (18, 16, 18, 16))
        root.setSpacing(12)

        self.preview = CavetPreviewWidget(self, phone_mode=phone, themed=icon is not None)
        root.addWidget(self.preview, 1)

        if images:
            if len(images) > 1:
                picker = QComboBox()
                picker.addItems([f"Ảnh {index + 1} / {len(images)}" for index in range(len(images))])
                picker.currentIndexChanged.connect(lambda index: self.preview.set_base64_image(images[index]))
                root.insertWidget(0, picker)
            self.preview.set_base64_image(images[0])
        elif image_base64:
            self.preview.set_base64_image(image_base64)
        elif socket_client is not None and (ma_phuong_tien is not None or duong_dan_cavet):
            controller = SlotPickerController(socket_client)
            try:
                resp = controller.registration_image(ma_phuong_tien, duong_dan_cavet)
                if resp.get("ok") and isinstance(resp.get("data"), dict):
                    self.preview.set_base64_image(str(resp["data"].get("image_base64") or ""))
                else:
                    self.preview.clear_image(str(resp.get("error") or "Không tải được ảnh cà-vẹt."))
            except Exception as exc:
                self.preview.clear_image(f"Lỗi kết nối khi tải ảnh: {exc}")

        btn_close = QPushButton("Đóng")
        set_button_variant(btn_close, "default", "sm")
        btn_close.clicked.connect(self.accept)
        root.addWidget(btn_close, 0, Qt.AlignmentFlag.AlignRight)


class InteractiveSlotPicker(QWidget):
    """Widget chọn Ô đỗ ô tô trực quan hoặc Khu vực xe máy khả dụng."""

    selection_changed = Signal(str)

    def __init__(self, ma_loai_xe: str = VehicleTypes.O_TO.value, parent: Optional[QWidget] = None, *, columns: int = 4) -> None:
        super().__init__(parent)
        self._columns = columns
        self._ma_loai_xe = str(ma_loai_xe or VehicleTypes.O_TO.value).upper()
        self._selected_code: Optional[str] = None
        self._zones: List[Dict[str, Any]] = []
        self._slots: List[Dict[str, Any]] = []
        self._tile_buttons: Dict[str, QPushButton] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)
        self.lbl_instruction = QLabel("")
        self.lbl_instruction.setStyleSheet(f"font-size: 12.5px; color: {Colors.TEXT_SECONDARY};")
        top_bar.addWidget(self.lbl_instruction, 1)

        self.cbo_zone = QComboBox()
        self.cbo_zone.currentIndexChanged.connect(self._render_items)
        top_bar.addWidget(self.cbo_zone)
        root.addLayout(top_bar)

        self.legend_host = QWidget()
        legend_lay = QGridLayout(self.legend_host)
        legend_lay.setContentsMargins(0, 0, 0, 0)
        legend_lay.setSpacing(8)
        for index, (label, variant) in enumerate((
            ("Trống (Chọn được)", "success"), ("Suất sẵn của căn hộ", "primary"),
            ("Đang có xe / Đã cấp khác", "danger"), ("Ngừng dùng / Vãng lai", "neutral"),
        )):
            legend_lay.addWidget(StatusBadge(label, variant, variants=_SLOT_STYLES), index // 2, index % 2)
        root.addWidget(self.legend_host)

        self.scroll = QScrollArea()
        self.scroll.setObjectName("ApprovalSlotGrid")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._content_host = QWidget()
        self._grid_or_list = QVBoxLayout(self._content_host)
        self._grid_or_list.setContentsMargins(2, 2, 2, 2)
        self._grid_or_list.setSpacing(8)
        self.scroll.setWidget(self._content_host)
        self.scroll.viewport().setAutoFillBackground(False)
        self._content_host.setAutoFillBackground(False)
        root.addWidget(self.scroll, 1)

        self.lbl_selected = QLabel("Chưa chọn vị trí / khu vực")
        self.lbl_selected.setObjectName("ApprovalSelectedSlot")
        root.addWidget(self.lbl_selected)

    def set_data(self, assignable_data: Dict[str, Any], requested_code: Optional[str] = None) -> None:
        self._ma_loai_xe = str(assignable_data.get("ma_loai_xe") or self._ma_loai_xe).upper()
        self._zones = list(assignable_data.get("zones") or [])
        self._slots = list(assignable_data.get("slots") or [])
        self._selected_code = None

        self.cbo_zone.blockSignals(True)
        self.cbo_zone.clear()
        if self._ma_loai_xe == VehicleTypes.O_TO.value:
            self.lbl_instruction.setText("Chọn ô đỗ trống (xanh) hoặc suất sẵn của căn hộ (vàng).")
            self.lbl_instruction.setWordWrap(True)
            self.cbo_zone.setVisible(True)
            self.legend_host.setVisible(True)
            self.cbo_zone.addItem("Tất cả khu vực ô tô", "")
            for z in self._zones:
                self.cbo_zone.addItem(f"{z.get('ten_khu_vuc')} ({z.get('ma_khu_vuc')})", z.get("ma_khu_vuc"))
        else:
            self.lbl_instruction.setText("Chọn một khu vực đỗ Xe máy đang hoạt động để phân công:")
            self.cbo_zone.setVisible(False)
            self.legend_host.setVisible(False)
        self.cbo_zone.blockSignals(False)

        # Nếu căn hộ có sẵn ô mua thêm chưa gắn xe, tự gợi ý chọn ô đầu tiên
        if self._ma_loai_xe == VehicleTypes.O_TO.value:
            pre = assignable_data.get("preallocated_slots") or []
            if pre:
                self._selected_code = str(pre[0].get("ma_vi_tri") or "")
        elif self._zones:
            self._selected_code = str(self._zones[0].get("ma_khu_vuc") or "")

        if requested_code:
            self.lbl_instruction.setText(f"Chỗ cư dân đã đăng ký: {requested_code}")
            if self._ma_loai_xe == VehicleTypes.O_TO.value:
                self._slots = [dict(s, assignable=s.get("assignable") and s["ma_vi_tri"] == requested_code)
                               for s in self._slots]
                available = any(s["assignable"] for s in self._slots)
            else:
                self._zones = [z for z in self._zones if z["ma_khu_vuc"] == requested_code]
                available = bool(self._zones)
            self._selected_code = requested_code if available else None

        self._render_items()
        self._update_selected_banner()

    def selected_code(self) -> Optional[str]:
        return self._selected_code

    def _clear_layout(self) -> None:
        self._tile_buttons.clear()
        while self._grid_or_list.count():
            item = self._grid_or_list.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _render_items(self) -> None:
        self._clear_layout()
        if self._ma_loai_xe == VehicleTypes.XE_MAY.value:
            self._render_moto_zones()
        else:
            self._render_car_slots()

    def _render_car_slots(self) -> None:
        zone_filter = str(self.cbo_zone.currentData() or "").strip()
        filtered = [
            s for s in self._slots
            if not zone_filter or str(s.get("ma_khu_vuc") or "") == zone_filter
        ]
        if not filtered:
            self._grid_or_list.addWidget(QLabel("Không có ô đỗ ô tô khả dụng trong khu vực này."))
            self._grid_or_list.addStretch(1)
            return

        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(10)

        cols = self._columns
        for idx, slot in enumerate(filtered):
            code = str(slot.get("ma_vi_tri") or "")
            status = str(slot.get("trang_thai_vi_tri") or "trong")
            is_pre = bool(slot.get("is_apartment_preallocated"))
            assignable = bool(slot.get("assignable"))
            plate = str(slot.get("bien_so_xe") or "").strip()

            btn = QPushButton()
            btn.setMinimumSize(112, 68)
            btn.setCursor(
                Qt.CursorShape.PointingHandCursor if assignable else Qt.CursorShape.ForbiddenCursor
            )
            btn.setEnabled(assignable)

            if is_pre:
                sub = "Suất sẵn CH"
                style = _SLOT_STYLES["primary"]
            elif assignable:
                sub = "Trống"
                style = _SLOT_STYLES["success"]
            else:
                sub = plate or SLOT_STATE_STYLES.get(status, SLOT_STATE_STYLES["ngung_su_dung"])["label"]
                style = _SLOT_STYLES["neutral" if status in ("ngung_su_dung", "trong") else "danger"]

            btn.setText(f"{code}\n{sub}")
            btn.setProperty("base_bg", style["bg"])
            btn.setProperty("base_border", style["border"])
            btn.setProperty("base_fg", style["text"])
            btn.clicked.connect(lambda _c=False, c=code: self._on_pick(c))
            self._tile_buttons[code] = btn
            self._style_tile(btn, selected=(code == self._selected_code))
            grid.addWidget(btn, idx // cols, idx % cols)

        self._grid_or_list.addWidget(grid_host)
        self._grid_or_list.addStretch(1)

    def _render_moto_zones(self) -> None:
        if not self._zones:
            self._grid_or_list.addWidget(QLabel("Không có khu vực xe máy đang hoạt động."))
            self._grid_or_list.addStretch(1)
            return

        for z in self._zones:
            code = str(z.get("ma_khu_vuc") or "")
            name = str(z.get("ten_khu_vuc") or code)
            total = max(1, int(z.get("tong_so_cho") or 1))
            used = int(z.get("so_xe_dang_gui") or 0)
            free = max(0, total - used)

            card = QFrame()
            is_sel = code == self._selected_code
            card.setStyleSheet(
                f"QFrame {{ background-color: {'#D8E4DF' if is_sel else '#FCFBF8'}; "
                f"border: {'2px solid #1F6F54' if is_sel else '1px solid #BECFC6'}; "
                f"border-radius: 10px; }}"
            )
            lay = QVBoxLayout(card)
            lay.setContentsMargins(14, 10, 14, 10)
            lay.setSpacing(6)

            row = QHBoxLayout()
            lbl = QLabel(f"{name} ({code})")
            lbl.setStyleSheet(f"font-size: 13.5px; font-weight: 700; color: {Colors.TEXT_PRIMARY}; border: none;")
            btn_pick = QPushButton("Đang chọn" if is_sel else "Chọn khu vực này")
            set_button_variant(btn_pick, "primary" if is_sel else "default", "sm")
            btn_pick.clicked.connect(lambda _c=False, c=code: self._on_pick_zone(c))
            row.addWidget(lbl, 1)
            row.addWidget(btn_pick)
            lay.addLayout(row)

            bar = QProgressBar()
            bar.setRange(0, total)
            bar.setValue(min(used, total))
            bar.setFormat(f"Đang gửi: {used}/{total} chỗ (Còn trống: {free})")
            lay.addWidget(bar)
            self._grid_or_list.addWidget(card)

        self._grid_or_list.addStretch(1)

    def _style_tile(self, btn: QPushButton, selected: bool) -> None:
        bg = btn.property("base_bg")
        border = "#1F6F54" if selected else btn.property("base_border")
        fg = btn.property("base_fg")
        bw = "3px" if selected else "1.5px"
        btn.setStyleSheet(
            f"QPushButton {{ font-size: 13px; font-weight: 700; "
            f"background-color: {bg}; color: {fg}; border: {bw} solid {border}; border-radius: 8px; padding: 6px; }}"
            f"QPushButton:hover:enabled {{ border: 2px solid {Colors.TEXT_PRIMARY}; }}"
        )

    def _on_pick(self, code: str) -> None:
        self._selected_code = code
        for tile_code, btn in self._tile_buttons.items():
            self._style_tile(btn, selected=(tile_code == code))
        self._update_selected_banner()
        self.selection_changed.emit(code)

    def _on_pick_zone(self, code: str) -> None:
        self._selected_code = code
        self._render_items()
        self._update_selected_banner()
        self.selection_changed.emit(code)

    def _update_selected_banner(self) -> None:
        if not self._selected_code:
            self.lbl_selected.setText("Chưa chọn vị trí / khu vực")
            return
        prefix = "Ô đỗ đã chọn:" if self._ma_loai_xe == VehicleTypes.O_TO.value else "Khu vực đã chọn:"
        self.lbl_selected.setText(f"{prefix} {self._selected_code}")


class SlotPickerDialog(QDialog):
    """Hộp thoại duyệt & gán chỗ đỗ trực quan (dùng cho 1.4.2 và 1.4.16)."""

    def __init__(
        self,
        title: str,
        ma_loai_xe: str = VehicleTypes.O_TO.value,
        ma_can_ho: str = "",
        summary_info: Optional[Dict[str, Any]] = None,
        socket_client: Optional[SocketClient] = None,
        assignable_data: Optional[Dict[str, Any]] = None,
        cavet_base64: str = "",
        ma_phuong_tien: Optional[int] = None,
        show_cavet_panel: bool = True,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setObjectName("ApprovalSlotPicker")
        self.setWindowIcon(parking_icon())
        apply_resident_emerald_stylesheet(self, _APPROVAL_THEME)
        self.setMinimumSize(960 if show_cavet_panel else 620, 620)
        self.setModal(True)

        self._ma_loai_xe = str(ma_loai_xe or VehicleTypes.O_TO.value).upper()
        controller = SlotPickerController(socket_client)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        info = summary_info or {}
        header_card = emerald_card(
            title, parking_icon(),
            subtitle=(
                f"Căn hộ: {ma_can_ho or info.get('ma_can_ho', '-')} · "
                f"Chủ xe: {info.get('ten_cu_dan', '-')} · "
                f"Loại xe: {self._ma_loai_xe}"
            ),
        )
        if info.get("bien_so_xe"):
            plate = QLabel(str(info["bien_so_xe"]))
            plate.setTextFormat(Qt.TextFormat.PlainText)
            plate.setObjectName("ApprovalSlotPlate")
            header_card.add_header_widget(plate)
        root.addWidget(header_card)

        self.picker = InteractiveSlotPicker(ma_loai_xe=self._ma_loai_xe, parent=self, columns=3 if show_cavet_panel else 4)
        self.cavet_preview: Optional[CavetPreviewWidget] = None

        if show_cavet_panel:
            splitter = QSplitter(Qt.Orientation.Horizontal)
            left_card = emerald_card(
                "Đối chiếu Giấy đăng ký xe (Cà-vẹt)", invoice_icon(),
                subtitle=f"Xe: {info.get('ten_hang_dong_xe', '-')} · Màu: {info.get('mau_xe', '-')}",
            )
            self.cavet_preview = CavetPreviewWidget(self, themed=True)
            left_card.body_layout.addWidget(self.cavet_preview, 1)
            splitter.addWidget(left_card)

            right_card = emerald_card(
                "Chọn Vị trí / Khu vực phân bổ", parking_icon(),
                subtitle="Hỗ trợ chọn ô trống hoặc suất căn hộ đã mua sẵn",
            )
            right_card.body_layout.addWidget(self.picker, 1)
            splitter.addWidget(right_card)
            splitter.setSizes([430, 500])
            root.addWidget(splitter, 1)
        else:
            pick_card = emerald_card(
                "Chọn Ô đỗ Ô tô trống để cấp cho Căn hộ", parking_icon(),
                subtitle=f"Nhu cầu vị trí cư dân ghi chú: {info.get('nhu_cau_vi_tri', '-')}",
            )
            pick_card.body_layout.addWidget(self.picker, 1)
            root.addWidget(pick_card, 1)

        btn_row = QHBoxLayout()
        btn_row.addStretch(1)
        btn_cancel = QPushButton("Hủy")
        set_button_variant(btn_cancel, "default", "sm")
        btn_cancel.clicked.connect(self.reject)
        self.btn_confirm = QPushButton("Xác nhận duyệt & Gán chỗ")
        set_button_variant(self.btn_confirm, "success", "md")
        self.btn_confirm.clicked.connect(self._on_confirm)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(self.btn_confirm)
        root.addLayout(btn_row)

        requested = info.get("ma_vi_tri_mong_muon") or (info.get("chi_tiet_dang_ky") or {}).get("cho")
        if assignable_data is not None:
            self.picker.set_data(assignable_data, requested)
        elif controller.connected():
            try:
                resp = controller.available_spaces(self._ma_loai_xe, ma_can_ho)
                if resp.get("ok") and isinstance(resp.get("data"), dict):
                    self.picker.set_data(resp["data"], requested)
            except Exception:
                pass

        if self.cavet_preview is not None:
            if cavet_base64:
                self.cavet_preview.set_base64_image(cavet_base64)
            elif controller.connected() and ma_phuong_tien is not None:
                try:
                    c_resp = controller.registration_image(ma_phuong_tien)
                    if c_resp.get("ok") and isinstance(c_resp.get("data"), dict):
                        self.cavet_preview.set_base64_image(str(c_resp["data"].get("image_base64") or ""))
                except Exception:
                    pass

        self._sync_confirm_state()
        self.picker.selection_changed.connect(lambda _c: self._sync_confirm_state())

    def _sync_confirm_state(self) -> None:
        self.btn_confirm.setEnabled(bool(self.picker.selected_code()))

    def _on_confirm(self) -> None:
        if self.picker.selected_code():
            self.accept()

    def selected_slot_code(self) -> Optional[str]:
        if self._ma_loai_xe == VehicleTypes.O_TO.value:
            return self.picker.selected_code()
        return None

    def selected_zone_code(self) -> Optional[str]:
        if self._ma_loai_xe == VehicleTypes.XE_MAY.value:
            return self.picker.selected_code()
        return None
