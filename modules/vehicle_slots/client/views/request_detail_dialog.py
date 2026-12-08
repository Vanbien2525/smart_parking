"""Hồ sơ yêu cầu và thao tác duyệt dành cho quản lý."""

import json
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from modules.core_network.shared.constants import RequestStatus
from modules.monitoring_notify_stats.client.theme.components import set_button_variant
from modules.monitoring_notify_stats.client.theme.resident_media import approval_icon, camera_icon, parking_icon, profile_icon, vehicle_icon
from modules.monitoring_notify_stats.client.theme.role_shell import apply_resident_emerald_stylesheet, emerald_card
from modules.vehicle_slots.client.views.slot_picker_dialog import ZoomableCavetDialog


EXTRA_SLOT_REQUEST = "mua_them_cho"
REQUEST_APPROVAL_THEME = Path(__file__).with_name("request-approval.qss")
REQUEST_TYPE_LABELS = {
    "dang_ky_moi": "Đăng ký xe",
    "chinh_sua_thong_tin": "Chỉnh sửa thông tin",
    "ngung_dang_ky": "Ngừng hoạt động",
    "hoat_dong_lai": "Hoạt động trở lại",
    EXTRA_SLOT_REQUEST: "Mua chỗ đỗ",
}
REQUEST_STATUS_BADGES = {
    "cho_duyet": ("Chờ duyệt", "warning"),
    "da_duyet": ("Đã duyệt", "success"),
    "tu_choi": ("Từ chối", "danger"),
    "da_huy": ("Đã hủy", "neutral"),
}
_VEHICLE_TYPES = {"O_TO": "Ô tô", "XE_MAY": "Xe máy"}
_VEHICLE_STATUS = {"cho_duyet": "Chờ duyệt", "dang_hoat_dong": "Đang hoạt động",
                   "ngung_hoat_dong": "Ngừng hoạt động", "ngung_hieu_luc": "Hết hiệu lực"}


def submitted_at(value) -> str:
    text = str(value or "—")
    try:
        return datetime.fromisoformat(text).strftime("%H:%M:%S %d/%m/%Y")
    except ValueError:
        return text


def _mapping(value) -> dict:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def _label(value) -> QLabel:
    label = QLabel()
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setText("—" if value is None or value == "" else str(value))
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.setWordWrap(True)
    return label


def request_status_badge(status) -> QLabel:
    text, variant = REQUEST_STATUS_BADGES.get(status, ("—", "neutral"))
    badge = QLabel(text)
    badge.setObjectName("RequestStatusBadge")
    badge.setProperty("variant", variant)
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
    return badge


class RequestDetailDialog(QDialog):
    def __init__(self, request: dict, controller, parent: QWidget, *, read_only: bool = False) -> None:
        super().__init__(parent)
        self.setObjectName("RequestDetail")
        apply_resident_emerald_stylesheet(self, REQUEST_APPROVAL_THEME)
        self.request = request
        self.controller = controller
        self.read_only = read_only
        self.purchase = request.get("ma_yeu_cau_cho") is not None
        self.kind = EXTRA_SLOT_REQUEST if self.purchase else request.get("loai_yeu_cau")
        self.pending = request.get("trang_thai_duyet") == RequestStatus.CHO_DUYET.value
        self._images: dict[str, str] = {}
        title = REQUEST_TYPE_LABELS.get(self.kind, "Chi tiết yêu cầu")
        self.setWindowTitle(title)
        self.setWindowIcon(approval_icon())
        available = self.screen().availableGeometry()
        self.resize(min(820, available.width() - 36), min(730, available.height() - 54))

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)
        header = emerald_card(title, approval_icon())
        header.title_label.setObjectName("RequestDetailTitle")
        header.title_label.setWordWrap(True)
        header.add_header_widget(request_status_badge(request.get("trang_thai_duyet")))
        request_id = request.get("ma_yeu_cau_cho") if self.purchase else request.get("ma_yeu_cau_xe")
        metadata = _label(f"Yêu cầu #{request_id} · {submitted_at(request.get('ngay_gui_yeu_cau'))}")
        metadata.setObjectName("RequestDetailMeta")
        header.body_layout.addWidget(metadata)
        root.addWidget(header)

        scroll = QScrollArea()
        scroll.setObjectName("RequestDetailScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        self.body = QVBoxLayout(content)
        self.body.setContentsMargins(0, 0, 4, 0)
        self.body.setSpacing(10)
        scroll.setWidget(content)
        content.setAutoFillBackground(False)
        scroll.viewport().setAutoFillBackground(False)
        root.addWidget(scroll, 1)
        self._add_resident()
        if self.purchase:
            self._add_purchase()
        else:
            self._add_vehicle()
        if not self.pending:
            feedback = request.get("ly_do_tu_choi") or request.get("ly_do_phan_hoi")
            reviewer = request.get("ten_quan_ly_duyet")
            if feedback or reviewer:
                self._add_fields("Kết quả xử lý", (("Người xử lý", reviewer), ("Phản hồi", feedback)), icon=approval_icon())
        self.body.addStretch()

        self._build_actions(root)

    def _add_fields(self, title, fields, *, icon, columns=1) -> None:
        card = emerald_card(title, icon)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(8)
        for index, (name, value) in enumerate(fields):
            row, column = divmod(index, columns)
            caption = QLabel(name)
            caption.setObjectName("RequestFieldLabel")
            grid.addWidget(caption, row, column * 2, alignment=Qt.AlignmentFlag.AlignTop)
            grid.addWidget(_label(value), row, column * 2 + 1, alignment=Qt.AlignmentFlag.AlignTop)
        for column in range(columns):
            grid.setColumnStretch(column * 2 + 1, 1)
        card.body_layout.addLayout(grid)
        self.body.addWidget(card)

    def _add_resident(self) -> None:
        request = self.request
        fields = [("Họ và tên", request.get("ten_cu_dan")), ("Căn hộ", request.get("ma_can_ho")),
                  ("Tòa nhà", request.get("toa_nha")), ("Tầng", request.get("so_tang")),
                  ("Số điện thoại", request.get("so_dien_thoai"))]
        if self.kind == "chinh_sua_thong_tin":
            fields.extend((("CCCD/CMND", request.get("so_cccd")), ("Email", request.get("email")),
                           ("Địa chỉ", request.get("dia_chi"))))
        self._add_fields("Thông tin cư dân", fields, icon=profile_icon(), columns=2 if self.width() >= 650 else 1)

    def _add_purchase(self) -> None:
        request = self.request
        preferred = request.get("ma_vi_tri_mong_muon") or request.get("ma_o_yeu_cau")
        garage = request.get("ten_khu_vuc_mong_muon")
        if not preferred and not garage:
            garage = request.get("nhu_cau_vi_tri")
        fields = [("Hầm yêu cầu", garage), ("Ô đỗ yêu cầu", preferred or "Chưa chọn ô"),
                  ("Lý do mua chỗ đỗ", request.get("ly_do_mua_them"))]
        if request.get("ma_vi_tri_duoc_duyet"):
            fields.extend((("Hầm được cấp", request.get("ten_khu_vuc")),
                           ("Ô đỗ được cấp", request["ma_vi_tri_duoc_duyet"])))
        self._add_fields("Chỗ đỗ ô tô", fields, icon=parking_icon())

    def _add_vehicle(self) -> None:
        request = self.request
        details = _mapping(request.get("chi_tiet_dang_ky"))
        if self.kind == "chinh_sua_thong_tin":
            self._add_edit(details)
            return

        registered = _mapping(details.get("thong_tin_xe"))
        vehicle = {**request, **registered}
        media = _mapping(request.get("ho_so_xe"))
        if self.kind == "dang_ky_moi":
            media = details if registered else {**media, **details}
        kind = vehicle.get("ma_loai_xe")
        is_car = kind == "O_TO"
        wanted = details.get("cho") or request.get("vi_tri_mong_muon")
        note = media.get("ghi_chu", request.get("noi_dung_thay_doi") if self.kind == "dang_ky_moi" else None)
        fields = [("Loại xe", _VEHICLE_TYPES.get(kind, request.get("ten_loai_xe"))),
                  ("Biển số", vehicle.get("bien_so_xe")), ("Hãng xe", vehicle.get("ten_hang_dong_xe")),
                  ("Màu xe", vehicle.get("mau_xe")), ("Ghi chú", note)]
        if self.kind != "dang_ky_moi":
            in_yard = request.get("dang_trong_bai")
            fields.extend((("Trạng thái xe", _VEHICLE_STATUS.get(vehicle.get("trang_thai_xe"))),
                           ("Ghi nhận trong bãi", None if in_yard is None else "Có" if in_yard else "Không")))
        if self.kind != "dang_ky_moi" or not wanted:
            fields.append(("Hầm đang gán" if is_car else "Khu vực đang gán",
                           request.get("ten_khu_vuc_phan_cong") or request.get("ma_khu_vuc_phan_cong")))
            if is_car:
                fields.append(("Ô đỗ đang gán", request.get("ma_vi_tri_co_dinh")))
        if wanted:
            garage = request.get("ten_khu_vuc_mong_muon")
            fields.append(("Hầm yêu cầu" if is_car else "Khu vực yêu cầu", garage or (None if is_car else wanted)))
            if is_car:
                fields.append(("Ô đỗ yêu cầu", wanted))
        if self.kind == "ngung_dang_ky":
            fields.append(("Lý do ngừng hoạt động", request.get("noi_dung_thay_doi")))
        self._add_fields("Thông tin xe", fields, icon=vehicle_icon())
        self._add_photos("Ảnh hồ sơ", self._photo_paths(vehicle, media))

    def _add_edit(self, details: dict) -> None:
        request = self.request
        changes = _mapping(request.get("noi_dung_thay_doi"))
        snapshot = _mapping(request.get("ho_so_truoc_dang_ky"))
        known_original = bool(snapshot) or self.pending
        original = snapshot or request
        media = _mapping(original.get("ho_so_xe"))
        proposed = {**original, **changes}
        proposed_media = {**media, **details}
        is_car = original.get("ma_loai_xe") == "O_TO"
        zone = (request.get("ten_khu_vuc_goc" if snapshot else "ten_khu_vuc_phan_cong")
                or original.get("ma_khu_vuc_phan_cong"))
        unchanged = [("Loại xe", _VEHICLE_TYPES.get(original.get("ma_loai_xe"), request.get("ten_loai_xe")))]
        differences = []

        def compare(label, old, new, submitted):
            if submitted and (not known_original or (old or "") != (new or "")):
                differences.append((label, old if known_original else "Chưa lưu thông tin gốc", new))
            else:
                unchanged.append((label, old))

        for field, name in (("bien_so_xe", "Biển số"), ("ten_hang_dong_xe", "Hãng xe"), ("mau_xe", "Màu xe")):
            compare(name, original.get(field), proposed.get(field), field in changes)
        compare("Ghi chú", media.get("ghi_chu"), details.get("ghi_chu", changes.get("ghi_chu")),
                "ghi_chu" in details or "ghi_chu" in changes)
        wanted = details.get("cho") or request.get("vi_tri_mong_muon")
        compare("Hầm ô tô" if is_car else "Khu vực xe máy", zone,
                request.get("ten_khu_vuc_mong_muon") or (None if is_car else wanted), bool(wanted))
        if is_car:
            compare("Ô đỗ", original.get("ma_vi_tri_co_dinh"), wanted, bool(wanted))
        unchanged.append(("Trạng thái xe", _VEHICLE_STATUS.get(original.get("trang_thai_xe"))))
        if not changes and request.get("noi_dung_thay_doi"):
            unchanged.append(("Nội dung đề nghị", request["noi_dung_thay_doi"]))
        if differences:
            card = emerald_card("Thông tin thay đổi", vehicle_icon())
            grid = QGridLayout()
            grid.setHorizontalSpacing(18)
            grid.setVerticalSpacing(9)
            grid.setColumnStretch(1, 1)
            grid.setColumnStretch(2, 1)
            for col, text in enumerate(("Thông tin", "Thông tin gốc", "Sau chỉnh sửa")):
                heading = _label(text)
                heading.setObjectName("RequestFieldLabel")
                grid.addWidget(heading, 0, col)
            for row, values in enumerate(differences, 1):
                for col, text in enumerate(values):
                    grid.addWidget(_label(text), row, col)
            card.body_layout.addLayout(grid)
            self.body.addWidget(card)
        self._add_fields("Thông tin xe", unchanged, icon=vehicle_icon())

        existing = self._photo_paths(original, media)
        updated = self._photo_paths(proposed, proposed_media)
        changed_photo_groups = {name for name in existing if existing[name] != updated[name]}
        if not known_original:
            if "anh_xe" in details:
                changed_photo_groups.add("Ảnh xe")
            if "duong_dan_cavet" in changes or "anh_cavet_bo_sung" in details:
                changed_photo_groups.add("Ảnh cà-vẹt")
        self._add_photos("Ảnh hồ sơ", {name: paths for name, paths in existing.items() if name not in changed_photo_groups})
        if changed_photo_groups:
            self._add_photos("Ảnh gốc",
                             {name: paths if known_original else () for name, paths in existing.items()
                              if name in changed_photo_groups},
                             empty="Chưa có ảnh" if known_original else "Chưa lưu ảnh gốc")
            self._add_photos("Ảnh sau chỉnh sửa", {name: paths for name, paths in updated.items() if name in changed_photo_groups})

    @staticmethod
    def _photo_paths(vehicle: dict, media: dict) -> dict:
        return {"Ảnh xe": (media.get("anh_xe"),),
                "Ảnh cà-vẹt": (vehicle.get("duong_dan_cavet"), *(media.get("anh_cavet_bo_sung") or []))}

    def _add_photos(self, title, groups, *, empty="Chưa có ảnh") -> None:
        if not groups:
            return
        card = emerald_card(title, camera_icon())
        grid = QGridLayout()
        grid.setSpacing(9)
        tile = 0
        for name, paths in groups.items():
            paths = [path for path in paths if path] or [None]
            for index, path in enumerate(paths, 1):
                caption = f"{name} {index}" if len(paths) > 1 else name
                if path and path not in self._images:
                    self._images[path] = self.controller.load_registration_image(self.request.get("ma_phuong_tien"), path)
                encoded = self._images.get(path, "")
                pixmap = QPixmap()
                if encoded:
                    pixmap.loadFromData(QByteArray.fromBase64(encoded.encode("ascii")))
                if pixmap.isNull():
                    widget = _label(f"{caption} · {'Không tải được ảnh' if path else empty}")
                else:
                    widget = QToolButton()
                    widget.setObjectName("RequestPhoto")
                    widget.setText(caption)
                    widget.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
                    widget.setIconSize(QSize(158, 105))
                    widget.setIcon(QIcon(pixmap.scaled(widget.iconSize(), Qt.AspectRatioMode.KeepAspectRatio,
                                                      Qt.TransformationMode.SmoothTransformation)))
                    widget.setCursor(Qt.CursorShape.PointingHandCursor)
                    widget.clicked.connect(lambda _checked=False, image=encoded, name=caption:
                                           ZoomableCavetDialog(name, image_base64=image, parent=self, icon=camera_icon()).exec())
                grid.addWidget(widget, tile // 3, tile % 3)
                tile += 1
        card.body_layout.addLayout(grid)
        self.body.addWidget(card)

    def _build_actions(self, root) -> None:
        buttons = QHBoxLayout()
        close = QPushButton("Đóng")
        set_button_variant(close, "default", "md")
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        buttons.addStretch()
        if self.pending and not self.read_only:
            self.reason_panel = QWidget()
            self.reason_panel.setObjectName("RequestRejectReason")
            form = QFormLayout(self.reason_panel)
            form.setContentsMargins(12, 8, 12, 8)
            self.reject_reason = QLineEdit()
            self.reject_reason.setMaxLength(255)
            self.reject_reason.returnPressed.connect(self._reject_request)
            self.reject_error = _label("Vui lòng nhập lý do từ chối.")
            self.reject_error.setObjectName("RequestRejectError")
            self.reject_error.hide()
            form.addRow("Lý do từ chối", self.reject_reason)
            form.addRow("", self.reject_error)
            self.reason_panel.hide()
            root.addWidget(self.reason_panel)

            self.btn_reject = QPushButton("Từ chối")
            set_button_variant(self.btn_reject, "danger", "md")
            self.btn_reject.setAutoDefault(False)
            self.btn_reject.clicked.connect(self._reject_request)
            self.btn_approve = QPushButton("Duyệt")
            self.btn_approve.setObjectName("ApproveRequest")
            set_button_variant(self.btn_approve, "primary", "md")
            self.btn_approve.setAutoDefault(False)
            self.btn_approve.clicked.connect(lambda: self.controller.approve_request(self.request, self))
            buttons.addWidget(self.btn_reject)
            buttons.addWidget(self.btn_approve)
        root.addLayout(buttons)

    def _reject_request(self) -> None:
        if self.read_only:
            return
        if self.reason_panel.isHidden():
            self.reason_panel.show()
            self.btn_reject.setText("Xác nhận từ chối")
            self.reject_reason.setFocus()
            return
        reason = self.reject_reason.text().strip()
        if not reason:
            self.reject_error.show()
            self.reject_reason.setFocus()
            return
        self.reject_error.hide()
        self.controller.reject_request(self.request, reason, self)
