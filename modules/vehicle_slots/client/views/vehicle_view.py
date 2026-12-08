"""Màn hình phương tiện và chỗ đỗ của cư dân."""

from datetime import datetime
from pathlib import Path

from modules.vehicle_slots.client.controllers.vehicle import ResidentVehicleController
from PySide6.QtCore import QSignalBlocker, QSize, Qt
from PySide6.QtGui import QIcon
from modules.monitoring_notify_stats.client.theme.resident_media import image_upload, invoice_icon, photo, vehicle_icon

from PySide6.QtWidgets import QAbstractItemView, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QScroller, QTabWidget, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout, QWidget

from modules.vehicle_slots.client.views.slot_picker_dialog import ZoomableCavetDialog
from modules.monitoring_notify_stats.client.theme.components import StatCard, ToastNotification, set_button_variant, style_table
from modules.monitoring_notify_stats.client.theme.role_shell import (
    apply_resident_emerald_stylesheet, resident_phone_dialog_size, resident_scroll_layout,
)
from modules.core_network.shared.validators import validate_license_plate

_VEHICLE_QSS = Path(__file__).with_name("resident-vehicles.qss")

_REQ_TYPE_LABELS = {
    "dang_ky_moi": "Đăng ký mới",
    "chinh_sua_thong_tin": "Chỉnh sửa thông tin",
    "ngung_dang_ky": "Ngừng hoạt động",
    "hoat_dong_lai": "Hoạt động trở lại",
}


VEHICLE_STATUS = {"dang_hoat_dong": "Đang hoạt động", "cho_duyet": "Chờ duyệt",
                  "ngung_hoat_dong": "Ngừng hoạt động", "ngung_hieu_luc": "Hết hiệu lực"}
REQUEST_STATUS = {"cho_duyet": "Chờ duyệt", "da_duyet": "Đã duyệt", "tu_choi": "Từ chối", "da_huy": "Đã hủy"}
TYPES = {"O_TO": "Ô tô", "XE_MAY": "Xe máy"}


def location(vehicle):
    return (vehicle.get("ma_vi_tri_co_dinh") or vehicle.get("ma_khu_vuc_phan_cong")
            or ((vehicle.get("ho_so_xe") or {}).get("cho") if vehicle.get("trang_thai_xe") == "cho_duyet" else None)
            or "Chưa phân bổ")


class VehiclePhotoPanel(QFrame):
    _PHOTO_TILE_SIZE = 148

    def __init__(self, *, editable, phone_mode=False):
        super().__init__()
        self.editable = editable
        self._tile_size = 104 if phone_mode else self._PHOTO_TILE_SIZE
        self.setObjectName("VehiclePhotoPanel")
        columns = QHBoxLayout(self)
        columns.setContentsMargins(14, 12, 14, 12)
        columns.setSpacing(14)
        self.btn_photo, _ = self._add_photo_tile(columns, "Ảnh xe")
        divider = QFrame()
        divider.setObjectName("VehiclePhotoDivider")
        divider.setFixedWidth(1)
        columns.addWidget(divider)
        self.btn_docs, self.docs_caption = self._add_photo_tile(columns, "Ảnh cà-vẹt")

    def _add_photo_tile(self, columns, title):
        column = QVBoxLayout()
        column.setSpacing(8)
        caption = QLabel(title)
        caption.setObjectName("VehiclePhotoCaption")
        column.addWidget(caption, 0, Qt.AlignmentFlag.AlignHCenter)
        button = QToolButton()
        button.setText("+  Chọn ảnh" if self.editable else "Chưa có ảnh")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        button.setObjectName("VehiclePhotoTile")
        button.setAccessibleName(f"Chọn {title.lower()}" if self.editable else title)
        button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedSize(self._tile_size, self._tile_size)
        thumbnail_size = self._tile_size - 2
        button.setIconSize(QSize(thumbnail_size, thumbnail_size))
        column.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
        columns.addLayout(column, 1)
        return button, caption

    def set_vehicle_photo(self, photo_data):
        self._set_photo(self.btn_photo, photo_data, "ảnh xe")

    def set_document_photos(self, photos):
        if photos:
            self._set_photo(self.btn_docs, photos[0], "ảnh cà-vẹt")
        self.docs_caption.setText("Ảnh cà-vẹt" if len(photos) <= 1 else f"Ảnh cà-vẹt ({len(photos)})")

    def _set_photo(self, button, photo_data, name):
        if not photo_data:
            return
        size = button.iconSize()
        preview = photo(photo_data, size.width(), size.height(), 9)
        if preview.isNull():
            return
        description = f"{'Đổi' if self.editable else 'Xem'} {name}"
        button.setText("")
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        button.setAccessibleName(description)
        button.setToolTip(description)
        button.setProperty("hasPhoto", True)
        button.style().unpolish(button)
        button.style().polish(button)
        button.setIcon(QIcon(preview))


class VehicleRequestDialog(QDialog):
    def __init__(self, vehicle=None, parent=None, options=None, *, load_purchase_options=None, stored_photos=None, reactivating=False):
        super().__init__(parent)
        self.phone_mode = bool(getattr(parent, "phone_mode", False))
        apply_resident_emerald_stylesheet(self, _VEHICLE_QSS, phone_mode=self.phone_mode)
        self.vehicle = vehicle or {}
        self.options = options or {}
        self.editing = vehicle is not None
        self.reactivating = reactivating
        self._load_purchase_options = load_purchase_options
        self._purchase_options = None
        self._selection_by_mode = {}
        self.buying = False
        self.images = []
        self.vehicle_image = ""
        self.setWindowTitle("Hoạt động trở lại" if reactivating else
                            "Cập nhật phương tiện" if self.editing else "Đăng ký xe & chỗ đỗ")
        self.setWindowIcon(vehicle_icon())
        if self.phone_mode:
            self.resize(resident_phone_dialog_size(parent))
        else:
            self.setMinimumWidth(510)
        root = resident_scroll_layout(self) if self.phone_mode else QVBoxLayout(self)
        root.setContentsMargins(*(12, 12, 12, 12) if self.phone_mode else (20, 18, 20, 16))
        root.setSpacing(16)

        self.form = form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(7)
        if self.phone_mode:
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        root.addLayout(form)
        if not self.editing and load_purchase_options is not None:
            self.mode = QComboBox()
            self.mode.addItem("Đăng ký xe mới", False)
            self.mode.addItem("Mua thêm ô đỗ", True)
            form.addRow("Thao tác", self.mode)

        self.cbo_type = QComboBox()
        for code, label in TYPES.items():
            self.cbo_type.addItem(label, code)
        if self.editing:
            self.cbo_type.setCurrentIndex(self.cbo_type.findData(vehicle.get("ma_loai_xe")))
            self.cbo_type.setEnabled(False)
        form.addRow("Loại phương tiện", self.cbo_type)
        self.txt_plate = QLineEdit(self.vehicle.get("bien_so_xe") or "")
        self.txt_brand = QLineEdit(self.vehicle.get("ten_hang_dong_xe") or "")
        self.txt_color = QLineEdit(self.vehicle.get("mau_xe") or "")
        self.txt_note = QLineEdit((self.vehicle.get("ho_so_xe") or {}).get("ghi_chu") or "")
        self.txt_note.setPlaceholderText("Ghi chú nếu có")
        form.addRow("Biển số", self.txt_plate)
        form.addRow("Hãng xe", self.txt_brand)
        form.addRow("Màu xe", self.txt_color)
        self.garage = QComboBox()
        self.garage.setPlaceholderText("Chọn hầm ô tô")
        form.addRow("Hầm ô tô", self.garage)
        self.slots = QComboBox()
        if self.phone_mode:
            for combo in (self.garage, self.slots):
                combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                combo.setMinimumContentsLength(10)
        self.slot_label = QLabel()
        form.addRow(self.slot_label, self.slots)
        self._fill_garages()
        self.garage.currentIndexChanged.connect(self._fill_slots)
        self.cbo_type.currentIndexChanged.connect(self._update_parking_fields)
        self._update_parking_fields()

        self.photo_panel = VehiclePhotoPanel(editable=True, phone_mode=self.phone_mode)
        self.btn_photo = self.photo_panel.btn_photo
        self.btn_docs = self.photo_panel.btn_docs
        self.btn_photo.clicked.connect(lambda: self._pick(False))
        self.btn_docs.clicked.connect(lambda: self._pick(True))
        if stored_photos:
            vehicle_photo, documents = stored_photos
            self.photo_panel.set_vehicle_photo(vehicle_photo)
            self.photo_panel.set_document_photos(documents)
        root.addWidget(self.photo_panel)
        note = QLabel("Ghi chú")
        note.setBuddy(self.txt_note)
        self.note_panel = QWidget()
        note_layout = QVBoxLayout(self.note_panel)
        note_layout.setContentsMargins(0, 0, 0, 0)
        note_layout.setSpacing(5)
        note_layout.addWidget(note)
        note_layout.addWidget(self.txt_note)
        root.addWidget(self.note_panel)
        if reactivating:
            for field in (self.txt_plate, self.txt_brand, self.txt_color):
                field.setReadOnly(True)
            self.photo_panel.hide()
            self.note_panel.hide()

        if hasattr(self, "mode"):
            self.purchase_panel = QWidget()
            purchase_form = QFormLayout(self.purchase_panel)
            purchase_form.setContentsMargins(0, 0, 0, 0)
            if self.phone_mode:
                purchase_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            self.purchase_price = QLabel()
            self.purchase_price.setWordWrap(True)
            self.purchase_reason = QLineEdit()
            self.purchase_reason.setMaxLength(255)
            purchase_form.addRow(self.purchase_price)
            purchase_form.addRow("Lý do mua thêm", self.purchase_reason)
            self.purchase_panel.hide()
            root.addWidget(self.purchase_panel)

        self.save = save = QPushButton("Gửi yêu cầu cập nhật" if self.editing else "Đăng ký xe && chỗ đỗ")
        if reactivating:
            save.setText("Gửi yêu cầu hoạt động trở lại")
        set_button_variant(save, "primary", "md")
        save.clicked.connect(self._submit)
        cancel = QPushButton("Hủy")
        set_button_variant(cancel, "default", "md")
        cancel.clicked.connect(self.reject)
        actions = QHBoxLayout()
        actions.setSpacing(10)
        actions.addStretch()
        actions.addWidget(cancel)
        actions.addWidget(save)
        root.addLayout(actions)

        if hasattr(self, "mode"):
            self.mode.currentIndexChanged.connect(self._apply_request_mode)

    def select_purchase(self):
        self.mode.setCurrentIndex(self.mode.findData(True))

    def _apply_request_mode(self):
        self._selection_by_mode[self.buying] = (self.garage.currentData(), self.slots.currentData())
        self.buying = bool(self.mode.currentData())
        error = None
        if self.buying and self._purchase_options is None:
            options, fee, error = self._load_purchase_options()
            if not error:
                self._purchase_options = options
                monthly_fee = f"{fee:,.2f}".rstrip("0").rstrip(".").translate(str.maketrans(".,", ",."))
                self.purchase_price.setText(
                    f"Đơn giá {monthly_fee} đ/tháng. Ô được cấp cho căn hộ sau khi quản lý duyệt."
                )
            else:
                self.purchase_price.setText(error)

        for field in (self.cbo_type, self.txt_plate, self.txt_brand, self.txt_color):
            self.form.setRowVisible(field, not self.buying)
        self.photo_panel.setVisible(not self.buying)
        self.note_panel.setVisible(not self.buying)
        self.purchase_panel.setVisible(self.buying)
        self.save.setText("Gửi yêu cầu mua thêm" if self.buying else "Đăng ký xe && chỗ đỗ")
        self.save.setEnabled(not self.buying or self._purchase_options is not None)

        garage, slot = self._selection_by_mode.get(self.buying, (None, None))
        with QSignalBlocker(self.garage):
            self.garage.clear()
            self._fill_garages()
            if garage is not None:
                self.garage.setCurrentIndex(self.garage.findData(garage))
        self._update_parking_fields()
        if slot is not None:
            self.slots.setCurrentIndex(self.slots.findData(slot))
        self.layout().activate()
        if not self.phone_mode:
            self.resize(self.width(), self.sizeHint().height())
        if error:
            ToastNotification.show_toast(self, error, variant="danger", from_top=True)

    def _fill_garages(self):
        parking_options = (self._purchase_options or {}) if self.buying else self.options
        car_options = parking_options.get("O_TO", [])
        zones = parking_options.get("car_zones")
        if zones is None:
            labels = dict.fromkeys(row["label"] for row in car_options)
            zones = [{"code": label, "label": label} for label in labels]
        self._current_garage = self.vehicle.get("ma_khu_vuc_phan_cong")
        available_zones = {row.get("zone_code", row["label"]) for row in car_options}
        for zone in zones:
            if not self.editing or self.reactivating or zone["code"] == self._current_garage or zone["code"] in available_zones:
                self.garage.addItem(zone["label"], zone["code"])
        index = self.garage.findData(self._current_garage)
        if self.vehicle.get("ma_vi_tri_co_dinh") and index < 0:
            label = self.vehicle.get("ten_khu_vuc") or "Hầm hiện tại"
            index = self.garage.findText(label)
            if index < 0:
                self.garage.addItem(label, self._current_garage or label)
                index = self.garage.count() - 1
            self._current_garage = self.garage.itemData(index)
        self.garage.setCurrentIndex(index)

    def _update_parking_fields(self):
        is_car = self.buying or self.cbo_type.currentData() == "O_TO"
        self.form.setRowVisible(self.garage, is_car)
        self.slot_label.setText("Ô đỗ cố định" if is_car else "Khu xe máy")
        self._fill_slots()

    def _fill_slots(self):
        self.slots.clear()
        if self.buying or self.cbo_type.currentData() == "O_TO":
            self._fill_car_slots()
        else:
            self._fill_motorcycle_zones()

    def _fill_car_slots(self):
        garage = self.garage.currentData()
        if garage is None:
            self.slots.setPlaceholderText("Chọn hầm trước")
            self.slots.setEnabled(False)
            return
        current_slot = self.vehicle.get("ma_vi_tri_co_dinh") if garage == self._current_garage and not self.reactivating else None
        if current_slot:
            self.slots.addItem(f"{current_slot} (hiện tại)", current_slot)
        parking_options = (self._purchase_options or {}) if self.buying else self.options
        for row in parking_options.get("O_TO", []):
            if row.get("zone_code", row["label"]) == garage and row["code"] != current_slot:
                label = f"{row['code']} · Đã cấp cho căn hộ" if row.get("prepaid") else row["code"]
                self.slots.addItem(label, row["code"])
        empty_text = "Hầm này chưa có ô khả dụng của căn hộ" if self.editing and not self.reactivating else "Hầm này không còn ô trống"
        self.slots.setPlaceholderText("Chọn ô đỗ" if self.slots.count() else empty_text)
        self.slots.setEnabled(self.slots.count() > 0)
        self.slots.setCurrentIndex(0 if current_slot else -1)

    def _fill_motorcycle_zones(self):
        self.slots.setEnabled(True)
        self.slots.setPlaceholderText("")
        rows = self.options.get("XE_MAY", [])
        current = self.vehicle.get("ma_khu_vuc_phan_cong")
        if current:
            current_label = next(
                (row["label"] for row in rows if row["code"] == current),
                self.vehicle.get("ten_khu_vuc") or current,
            )
            self.slots.addItem(f"{current_label} (hiện tại)", current)
        first_available = 0 if current else -1
        for row in rows:
            if row["code"] == current:
                continue
            label = row["label"]
            if not row.get("assignable", True):
                self.slots.addItem(f"{label} (đã đầy)", None)
                self.slots.model().item(self.slots.count() - 1).setEnabled(False)
            else:
                if first_available == -1:
                    first_available = self.slots.count()
                self.slots.addItem(label, row["code"])
        if first_available == -1:
            self.slots.insertItem(0, "Chưa có chỗ đỗ khả dụng", None)
            first_available = 0
        self.slots.setCurrentIndex(first_available)

    def _has_valid_plate(self):
        ok, _ = validate_license_plate(self.txt_plate.text().strip(), self.cbo_type.currentData())
        return ok

    def _pick(self, documents):
        if documents:
            paths, _ = QFileDialog.getOpenFileNames(self, "Chọn ảnh cà-vẹt", "", "Ảnh (*.jpg *.jpeg *.png)")
        else:
            path, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh xe", "", "Ảnh (*.jpg *.jpeg *.png)")
            paths = [path] if path else []
        if not paths:
            return
        try:
            images = [image_upload(path) for path in paths]
            size = sum(map(len, images)) + (len(self.vehicle_image) if documents else sum(map(len, self.images)))
            if size > 15 * 1024 * 1024:
                raise ValueError("Tổng dung lượng ảnh vượt giới hạn gửi. Vui lòng chọn ảnh nhỏ hơn.")
        except ValueError as exc:
            ToastNotification.show_toast(self, str(exc), variant="danger", from_top=True)
            return
        if documents:
            self.images = images
            self.photo_panel.set_document_photos(images)
        else:
            self.vehicle_image = images[0]
            self.photo_panel.set_vehicle_photo(self.vehicle_image)

    def _submit(self):
        error = ""
        if self.buying:
            if not self.garage.currentData():
                error = "Vui lòng chọn hầm ô tô."
            elif not self.slots.currentData():
                error = "Vui lòng chọn ô đỗ còn trống."
            elif not self.purchase_reason.text().strip():
                error = "Vui lòng nhập lý do mua thêm ô đỗ."
        elif not self.reactivating and (not self._has_valid_plate() or not self.txt_brand.text().strip()):
            error = "Vui lòng kiểm tra biển số và hãng xe."
        elif self.cbo_type.currentData() == "O_TO" and self.garage.currentData() is None:
            error = "Vui lòng chọn hầm ô tô."
        elif not self.slots.currentData():
            error = ("Vui lòng chọn ô đã cấp cho căn hộ và chưa gán cho xe khác."
                     if self.editing and not self.reactivating and self.cbo_type.currentData() == "O_TO"
                     else "Vui lòng chọn chỗ đỗ còn trống.")
        elif not self.editing and (not self.images or not self.vehicle_image):
            error = "Vui lòng chọn ảnh xe và ít nhất một ảnh cà-vẹt."
        if error:
            ToastNotification.show_toast(self, error, variant="warning", from_top=True)
            return
        self.accept()

    def get_payload(self):
        if self.reactivating:
            return {
                "loai_yeu_cau": "hoat_dong_lai",
                "ma_phuong_tien": self.vehicle["ma_phuong_tien"],
                "cho_dang_ky": self.slots.currentData(),
            }
        if self.buying:
            return {
                "ma_vi_tri": self.slots.currentData(),
                "ly_do_mua_them": self.purchase_reason.text().strip(),
            }
        data = {"loai_yeu_cau": "chinh_sua_thong_tin" if self.editing else "dang_ky_moi",
                "ma_loai_xe": self.cbo_type.currentData(), "bien_so_xe": self.txt_plate.text().strip(),
                "ten_hang_dong_xe": self.txt_brand.text().strip(), "mau_xe": self.txt_color.text().strip(),
                "ghi_chu": self.txt_note.text().strip(), "cho_dang_ky": self.slots.currentData()}
        if self.editing:
            data["ma_phuong_tien"] = self.vehicle["ma_phuong_tien"]
        if self.vehicle_image:
            data["anh_xe_base64"] = self.vehicle_image
        if self.images:
            data.update(cavet_image_base64=self.images[0], anh_cavet_bo_sung=self.images[1:])
        return data


class _VehicleTable(QTableWidget):
    """Giãn cột theo khung bảng, đồng thời giữ độ rộng tối thiểu cho nội dung."""

    def __init__(self, headers, minimum_widths, *, phone_mode=False):
        super().__init__(0, len(headers))
        self._minimum_widths = minimum_widths
        self._phone_mode = phone_mode
        self.setHorizontalHeaderLabels(headers)
        style_table(self)
        header = self.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.setSectionsMovable(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        rows = self.verticalHeader()
        rows.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        rows.setMinimumSectionSize(rows.defaultSectionSize())
        self.setWordWrap(True)
        self.setTextElideMode(Qt.TextElideMode.ElideNone)
        for column, width in enumerate(minimum_widths):
            self.setColumnWidth(column, width)
        if phone_mode:
            self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            QScroller.grabGesture(self.viewport(), QScroller.ScrollerGestureType.TouchGesture)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._phone_mode:
            self.resizeRowsToContents()
            return
        minimum_total = sum(self._minimum_widths)
        total_width = max(minimum_total, self.viewport().width())
        if total_width == self.horizontalHeader().length():
            return

        minimum_edge = previous_edge = 0
        for column, width in enumerate(self._minimum_widths):
            minimum_edge += width
            edge = total_width * minimum_edge // minimum_total
            self.setColumnWidth(column, edge - previous_edge)
            previous_edge = edge
        self.resizeRowsToContents()


class ResidentVehicleView(QWidget):
    def __init__(self, socket_client=None, parent=None, *, phone_mode=False):
        super().__init__(parent)
        self.setObjectName("ResidentVehicles")
        self.phone_mode = phone_mode
        apply_resident_emerald_stylesheet(self, _VEHICLE_QSS, phone_mode=phone_mode)
        self.controller = ResidentVehicleController(self, socket_client)
        self._vehicles = []
        self._requests = []
        self._visible = []
        self._extra_requests = []
        self._visible_requests = []
        self._latest = {}
        self._unassigned_car_slots = []
        root = QVBoxLayout(self)
        root.setContentsMargins(*(12, 12, 12, 12) if phone_mode else (24, 22, 24, 22))
        root.setSpacing(10 if phone_mode else 16)
        kpis = QHBoxLayout()
        kpis.setSpacing(6 if phone_mode else 14)
        self.counts = [StatCard(label, "0") for label in ("Ô tô", "Xe máy", "Chỗ đỗ")]
        for card in self.counts:
            card.setStyleSheet("")
            card.lbl_value.setStyleSheet("")
            card.lbl_value.setObjectName("ResidentVehicleCount")
            if phone_mode:
                card.layout().setContentsMargins(9, 7, 9, 7)
                card.lbl_sub.setWordWrap(True)
            card.layout().addStretch(1)
            kpis.addWidget(card, 1)
        root.addLayout(kpis)
        actions = QGridLayout() if phone_mode else QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Tìm biển số, hãng xe, chỗ đỗ…")
        self.search.textChanged.connect(self._filter)
        if phone_mode:
            actions.addWidget(self.search, 0, 0, 1, 2)
            actions.setColumnStretch(0, 1)
            actions.setColumnStretch(1, 1)
        else:
            actions.addWidget(self.search)
        self.filters = []
        for index, (title, choices) in enumerate((("Loại xe", TYPES), ("Trạng thái yêu cầu", REQUEST_STATUS),
                                                  ("Trạng thái xe", VEHICLE_STATUS))):
            combo = QComboBox()
            if phone_mode:
                combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                combo.setMinimumContentsLength(8)
            combo.addItem(title, "")
            for code, label in choices.items():
                combo.addItem(label, code)
            combo.currentIndexChanged.connect(self._filter)
            if phone_mode:
                actions.addWidget(combo, 1 + index // 2, index % 2)
            else:
                actions.addWidget(combo)
            self.filters.append(combo)
        self.btn_register = QPushButton("Đăng ký xe" if phone_mode else "Đăng ký xe && chỗ đỗ")
        set_button_variant(self.btn_register, "primary", "md")
        self.btn_register.clicked.connect(self.controller._open_register_dialog)
        if phone_mode:
            actions.addWidget(self.btn_register, 2, 1)
        else:
            actions.addWidget(self.btn_register)
        root.addLayout(actions)
        self.tabs = QTabWidget()
        self.tbl_vehicles = _VehicleTable(
            ("Loại xe", "Biển số", "Hãng xe", "Màu", "Chỗ đỗ", "Duyệt đăng ký", "Trạng thái xe"),
            (65, 92, 110, 65, 58, 90, 105) if phone_mode else (104, 115, 170, 85, 105, 137, 150),
            phone_mode=phone_mode,
        )
        if phone_mode:
            for column in (0, 2, 3, 5):
                self.tbl_vehicles.setColumnHidden(column, True)
            self.tbl_vehicles.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.tbl_vehicles.cellClicked.connect(self._detail)

        self.tabs.addTab(self.tbl_vehicles, "Danh sách xe")
        self.tbl_requests = _VehicleTable(
            ("Biển số", "Yêu cầu", "Chỗ yêu cầu", "Ngày gửi", "Trạng thái", "Phản hồi"),
            (94, 110, 95, 115, 92, 130) if phone_mode else (116, 155, 118, 133, 122, 190),
            phone_mode=phone_mode,
        )
        requests_page = QWidget()
        history = QVBoxLayout(requests_page)
        history.setContentsMargins(0, 0, 0, 0)
        history.addWidget(self.tbl_requests)
        self.btn_cancel_request = QPushButton("Hủy yêu cầu")
        set_button_variant(self.btn_cancel_request, "warning", "sm")
        self.btn_cancel_request.setEnabled(False)
        self.btn_cancel_request.clicked.connect(self._cancel_history_request)
        self.tbl_requests.itemSelectionChanged.connect(self._sync_cancel_button)
        history.addWidget(self.btn_cancel_request, alignment=Qt.AlignmentFlag.AlignRight)
        self.tabs.addTab(requests_page, "Lịch sử yêu cầu")
        root.addWidget(self.tabs, 1)

    def refresh_data(self):
        self.controller.refresh_data()

    def set_data(self, data):
        self._vehicles = data.get("vehicles") or []
        self._requests = data.get("requests") or []
        self._latest = {}
        for req in self._requests:
            self._latest.setdefault(req["ma_phuong_tien"], req)
        self._extra_requests = data.get("extra_slot_requests") or []
        quota = data.get("quota") or {}
        self._unassigned_car_slots = quota.get("unassigned_allocations") or []
        counts = [sum(v.get("ma_loai_xe") == kind for v in self._vehicles) for kind in TYPES]
        for card, value in zip(self.counts[:2], counts):
            card.set_value(str(value))
        fixed = quota.get("fixed_slots", 0)
        extra = quota.get("extra_slots", 0)
        self.counts[2].set_value(str(fixed + extra), f"{fixed} ô cố định + {extra} ô mua thêm")
        self._filter()

    @staticmethod
    def _row(table, i, values):
        for col, value in enumerate(values):
            text = str(value or "—")
            item = QTableWidgetItem(text)
            item.setToolTip(text)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            table.setItem(i, col, item)
        table.resizeRowToContents(i)

    @staticmethod
    def _matches(filters, codes, cells, keyword):
        return (all(not value or value == code for value, code in zip(filters, codes))
                and keyword in " ".join(str(value or "") for value in cells).casefold())

    def _filter(self):
        keyword = self.search.text().casefold().strip()
        filters = [combo.currentData() for combo in self.filters]
        self._visible = []
        self.tbl_vehicles.setRowCount(0)
        for v in self._vehicles:
            r = self._latest.get(v.get("ma_phuong_tien"), {})
            status = v.get("trang_thai_xe")
            approval = r.get("trang_thai_duyet") or ("cho_duyet" if status == "cho_duyet" else "da_duyet")
            codes = (v.get("ma_loai_xe"), approval, status)
            cells = [TYPES.get(codes[0]), v.get("bien_so_xe"), v.get("ten_hang_dong_xe"), v.get("mau_xe"),
                     location(v), REQUEST_STATUS.get(approval), VEHICLE_STATUS.get(status)]
            if not self._matches(filters, codes, cells, keyword):
                continue
            row = len(self._visible)
            self._visible.append(v)
            self.tbl_vehicles.insertRow(row)
            self._row(self.tbl_vehicles, row, cells)

        self._visible_requests = []
        self.tbl_requests.setRowCount(0)
        requests = sorted((*self._requests, *self._extra_requests),
                          key=lambda request: str(request.get("ngay_gui_yeu_cau") or ""), reverse=True)
        for request in requests:
            extra = "ma_yeu_cau_cho" in request or "nhu_cau_vi_tri" in request
            state = request.get("trang_thai_duyet")
            codes = ("O_TO" if extra else request.get("ma_loai_xe"), state, request.get("trang_thai_xe"))
            date = request.get("ngay_gui_yeu_cau")
            try:
                display_date = datetime.fromisoformat(str(date)).strftime("%d/%m/%Y %H:%M")
            except ValueError:
                display_date = date
            if extra:
                cells = ["Căn hộ", "Mua thêm ô đỗ", request.get("ma_vi_tri_duoc_duyet") or request.get("nhu_cau_vi_tri"),
                         display_date, REQUEST_STATUS.get(state), request.get("ly_do_tu_choi")]
            else:
                cells = [request.get("bien_so_xe"), _REQ_TYPE_LABELS.get(request.get("loai_yeu_cau")),
                         request.get("vi_tri_mong_muon") or (request.get("chi_tiet_dang_ky") or {}).get("cho"),
                         display_date, REQUEST_STATUS.get(state), request.get("ly_do_phan_hoi")]
            searchable = [*cells, TYPES.get(codes[0]), request.get("ten_hang_dong_xe")]
            if self._matches(filters, codes, searchable, keyword):
                row = len(self._visible_requests)
                self._visible_requests.append(request)
                self.tbl_requests.insertRow(row)
                self._row(self.tbl_requests, row, cells)
        self._sync_cancel_button()

    @staticmethod
    def _can_cancel(request):
        return bool(request and request.get("trang_thai_duyet") == "cho_duyet" and request.get("co_the_huy", True))

    def _selected_history_request(self):
        index = self.tbl_requests.currentRow()
        return self._visible_requests[index] if 0 <= index < len(self._visible_requests) else None

    def _sync_cancel_button(self):
        self.btn_cancel_request.setEnabled(self._can_cancel(self._selected_history_request()))

    def _cancel_history_request(self):
        request = self._selected_history_request()
        if self._can_cancel(request):
            self.controller.cancel_request(request)

    def show_request(self, request):
        self.tabs.setCurrentIndex(1)
        for index, item in enumerate(self._visible_requests):
            if item.get("ma_yeu_cau_xe") == request["ma_yeu_cau_xe"]:
                self.tbl_requests.selectRow(index)
                break

    def show_vehicle(self, vehicle):
        self.search.setText(vehicle["bien_so_xe"])
        for i, row in enumerate(self._visible):
            if row.get("ma_phuong_tien") == vehicle.get("ma_phuong_tien"):
                self.tbl_vehicles.selectRow(i)
                self._detail(i, 0)
                break

    def _detail(self, row, col):
        vehicle = self._visible[row]
        dialog = QDialog(self)
        dialog.phone_mode = self.phone_mode
        dialog.setWindowTitle(f"Chi tiết phương tiện · {vehicle['bien_so_xe']}")
        dialog.setWindowIcon(vehicle_icon())
        layout = resident_scroll_layout(dialog) if self.phone_mode else QVBoxLayout(dialog)
        layout.setContentsMargins(*(12, 12, 12, 12) if self.phone_mode else (20, 16, 20, 16))
        layout.setSpacing(14)
        form = QFormLayout()
        if self.phone_mode:
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        layout.addLayout(form)

        def add_detail(label, text):
            value = QLabel(text)
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setWordWrap(True)
            form.addRow(label, value)

        for index in range(self.tbl_vehicles.columnCount()):
            add_detail(self.tbl_vehicles.horizontalHeaderItem(index).text(),
                       self.tbl_vehicles.item(row, index).text())
        media = vehicle.get("ho_so_xe") or {}
        add_detail("Ghi chú", media.get("ghi_chu") or "—")
        if vehicle.get("ma_loai_xe") == "O_TO" and self._unassigned_car_slots:
            add_detail("Ô của căn hộ chưa gán xe", ", ".join(
                slot["ma_vi_tri"] for slot in self._unassigned_car_slots
            ))

        stored_photos = self.controller.load_vehicle_photos(vehicle)
        car_photo, documents = stored_photos
        photos = VehiclePhotoPanel(editable=False, phone_mode=self.phone_mode)
        photos.set_vehicle_photo(car_photo)
        photos.set_document_photos(documents)
        photos.btn_photo.setEnabled(not photos.btn_photo.icon().isNull())
        photos.btn_docs.setEnabled(not photos.btn_docs.icon().isNull())
        photos.btn_photo.clicked.connect(
            lambda: ZoomableCavetDialog("Ảnh xe", image_base64=car_photo, parent=dialog, icon=vehicle_icon()).exec()
        )
        photos.btn_docs.clicked.connect(
            lambda: ZoomableCavetDialog("Ảnh cà-vẹt", images=documents, parent=dialog, icon=invoice_icon()).exec()
        )
        layout.addWidget(photos)

        buttons = QVBoxLayout() if self.phone_mode else QHBoxLayout()
        layout.addLayout(buttons)
        close = QPushButton("Đóng")
        set_button_variant(close, "default", "sm")
        close.clicked.connect(dialog.reject)
        buttons.addWidget(close)
        buttons.addStretch(1)

        pending = next((request for request in self._requests
                        if request.get("ma_phuong_tien") == vehicle.get("ma_phuong_tien")
                        and self._can_cancel(request)), None)
        status = vehicle.get("trang_thai_xe")
        actions = []
        if pending:
            actions.append(("Hủy yêu cầu", True, "warning", lambda: self.controller.cancel_request(pending)))
        elif status == "dang_hoat_dong" and not vehicle.get("co_yeu_cau_cho_duyet"):
            actions.extend([
                ("Cập nhật", True, "primary", lambda: self.controller._open_edit_dialog(vehicle, stored_photos)),
                ("Ngừng hoạt động", not vehicle.get("dang_trong_bai"), "warning",
                 lambda: self.controller._submit_stop_vehicle(vehicle)),
            ])
        elif status == "ngung_hoat_dong" and not vehicle.get("co_yeu_cau_cho_duyet"):
            actions.extend([
                ("Hoạt động trở lại", True, "primary", lambda: self.controller._open_reactivation_dialog(vehicle)),
                ("Xóa xe", True, "warning", lambda: self.controller.delete_vehicle(vehicle)),
            ])
        for label, enabled, variant, callback in actions:
            button = QPushButton(label)
            set_button_variant(button, variant, "sm")
            button.setEnabled(bool(enabled))
            button.clicked.connect(dialog.accept)
            button.clicked.connect(callback)
            buttons.addWidget(button)
        if self.phone_mode:
            dialog.resize(resident_phone_dialog_size(self))
        else:
            dialog.resize(590, dialog.sizeHint().height())
        dialog.exec()
