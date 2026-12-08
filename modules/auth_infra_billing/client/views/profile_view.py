"""Màn hình Hồ sơ cá nhân & Đổi mật khẩu dùng chung 4 vai trò (1.2, 2.1, 3.1, 4.1)."""

from pathlib import Path
from typing import Any, Dict, Optional

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from modules.auth_infra_billing.client.controllers.profile import ProfileController
from modules.core_network.client.network.socket_client import SocketClient
from modules.monitoring_notify_stats.client.theme.components import SectionCard, StatusBadge, set_button_variant
from modules.monitoring_notify_stats.client.theme.resident_media import image_upload, lock_icon, photo, profile_icon
from modules.monitoring_notify_stats.client.theme.role_shell import (
    ArrivalBackdrop, apply_resident_emerald_stylesheet, compact_resident_card, emerald_card, resident_scroll_layout,
)
from modules.monitoring_notify_stats.client.theme.tokens import PARKING_BADGE_STYLES
from modules.core_network.shared.constants import Roles


_RESIDENT_PROFILE_QSS = Path(__file__).resolve().parents[1] / "assets" / "resident-profile.qss"
_PROFILE_STATUS_STYLES = {
    "success": PARKING_BADGE_STYLES["hoat_dong"],
    "danger": PARKING_BADGE_STYLES["ngung_su_dung"],
    "neutral": PARKING_BADGE_STYLES["neutral"],
}


class ProfileView(QWidget):
    """Màn hình Xem/Cập nhật hồ sơ cá nhân & Đổi mật khẩu cho cả 4 vai trò."""

    logout_requested = Signal()

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        vai_tro: str = Roles.CU_DAN.value,
        parent: Optional[QWidget] = None,
        *, phone_mode: bool = False,
    ) -> None:
        super().__init__(parent)
        self.controller = ProfileController(self, socket_client)
        self.vai_tro = vai_tro
        self.phone_mode = phone_mode and vai_tro == Roles.CU_DAN.value
        self._profile: Dict[str, Any] = {}
        self._profile_name: Optional[QLabel] = None
        self._staff_position: Optional[QLabel] = None
        self._admin_contact_fields: list[tuple[QLineEdit, QWidget]] = []
        self._backdrop = ArrivalBackdrop() if vai_tro != Roles.CU_DAN.value else None
        self._build_ui()
        self._profile_inputs = {
            "ho_ten": self.txt_ho_ten,
            "so_cccd": self.txt_cccd,
            "so_dien_thoai": self.txt_phone,
            "email": self.txt_email,
            "dia_chi": self.txt_dia_chi,
        }
        self.set_role_mode(vai_tro)

    def _build_ui(self) -> None:
        resident = self.vai_tro == Roles.CU_DAN.value
        manager = self.vai_tro == Roles.QUAN_LY.value
        admin = self.vai_tro == Roles.ADMIN.value
        staff = not resident and not admin
        name = "ManagerProfile" if manager else "StaffProfile" if staff else "AdminProfile" if admin else "ResidentProfile"
        self.setObjectName(name)
        apply_resident_emerald_stylesheet(self, _RESIDENT_PROFILE_QSS, phone_mode=self.phone_mode)
        root = resident_scroll_layout(self) if self.phone_mode else QVBoxLayout(self)
        margins = (20, 16, 20, 16) if manager or admin else (24, 22, 24, 22)
        if self.phone_mode:
            margins = (12, 12, 12, 12)
        root.setContentsMargins(*margins)
        root.setSpacing(16)

        self.lbl_username = QLabel("—")
        self.lbl_username.setObjectName("ProfileUsername")
        self.lbl_username.setTextFormat(Qt.TextFormat.PlainText)
        self.badge_status = StatusBadge("—", "neutral", variants=_PROFILE_STATUS_STYLES)
        self.lbl_unit = QLabel("—")
        root.addWidget(self._build_identity(staff=staff, admin=admin))

        cols = QVBoxLayout() if self.phone_mode else QHBoxLayout()
        cols.setSpacing(16)
        if admin:
            self.profile_card = emerald_card("Thông tin hồ sơ", profile_icon())
        elif manager:
            self.profile_card = emerald_card("Thông tin liên hệ", profile_icon())
        else:
            self.profile_card = SectionCard()
            self.profile_card.setAccessibleName("Thông tin hồ sơ")
        self.profile_card.setStyleSheet("")

        self.txt_ho_ten = QLineEdit()
        self.txt_cccd = QLineEdit()
        self.txt_phone = QLineEdit()
        self.txt_email = QLineEdit()
        self.txt_dia_chi = QLineEdit()

        contact_fields = (
            ("Họ và tên", self.txt_ho_ten),
            ("Số CCCD/CMND", self.txt_cccd),
            ("Số điện thoại", self.txt_phone),
            ("Email (nhận OTP)", self.txt_email),
            ("Địa chỉ", self.txt_dia_chi),
        )
        form = QGridLayout()
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(12)
        positions = ((0, 0, 2), (1, 0, 1), (1, 1, 1), (2, 0, 2), (3, 0, 2))
        if self.phone_mode:
            positions = tuple((row, 0, 2) for row in range(len(contact_fields)))
        for (label, field), (row, col, span) in zip(contact_fields, positions):
            if admin:
                field.setPlaceholderText("—")
            if admin and row > 0:
                group = QWidget()
                group.setLayout(self._field_column(label, field))
                group.hide()
                self._admin_contact_fields.append((field, group))
                form.addWidget(group, row + 1, col, 1, span)
            else:
                form.addLayout(self._field_column(label, field), row, col, 1, span)
        if admin:
            self.txt_account_id = QLineEdit()
            self.txt_account_id.setReadOnly(True)
            self.txt_account_id.setPlaceholderText("—")
            form.addLayout(self._field_column("Mã tài khoản", self.txt_account_id), 1, 0, 1, 2)
        form.setColumnStretch(0, 1)
        form.setColumnStretch(1, 1)
        self.profile_card.body_layout.addLayout(form)
        if not self.phone_mode:
            self.profile_card.body_layout.addStretch(1)

        if not admin:
            save_row = QHBoxLayout()
            save_row.addStretch(1)
            self.btn_save_profile = set_button_variant(QPushButton("Lưu thay đổi"), "primary", "md")
            self.btn_save_profile.clicked.connect(self.controller._on_save_profile)
            save_row.addWidget(self.btn_save_profile)
            self.profile_card.body_layout.addLayout(save_row)

        self.pw_card = emerald_card("Đổi mật khẩu", lock_icon())
        self.txt_old_pw = QLineEdit()
        self.txt_old_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_new_pw = QLineEdit()
        self.txt_new_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_confirm_pw = QLineEdit()
        self.txt_confirm_pw.setEchoMode(QLineEdit.EchoMode.Password)

        password_fields = (
            ("Mật khẩu hiện tại", self.txt_old_pw),
            ("Mật khẩu mới", self.txt_new_pw),
            ("Xác nhận mật khẩu", self.txt_confirm_pw),
        )
        pw_form = QVBoxLayout()
        pw_form.setSpacing(12)
        for label, field in password_fields:
            pw_form.addLayout(self._field_column(label, field))
        self.pw_card.body_layout.addLayout(pw_form)
        if admin:
            self.txt_confirm_pw.returnPressed.connect(self.controller._on_change_password)

        self.lbl_pw_msg = QLabel("")
        self.lbl_pw_msg.setWordWrap(True)
        self.lbl_pw_msg.setVisible(False)
        self.pw_card.body_layout.addWidget(self.lbl_pw_msg)

        pw_btn_row = QHBoxLayout()
        pw_btn_row.addStretch(1)
        self.btn_change_pw = QPushButton("Cập nhật mật khẩu")
        set_button_variant(self.btn_change_pw, "teal", "md")
        self.btn_change_pw.clicked.connect(self.controller._on_change_password)
        pw_btn_row.addWidget(self.btn_change_pw)
        if not self.phone_mode:
            self.pw_card.body_layout.addStretch(1)
        self.pw_card.body_layout.addLayout(pw_btn_row)

        if self.phone_mode:
            for card in (self.profile_card, self.pw_card):
                compact_resident_card(card)
        cols.addWidget(self.profile_card, 3)
        cols.addWidget(self.pw_card, 2)
        root.addLayout(cols)
        root.addStretch(1)

    def _build_identity(self, *, staff: bool, admin: bool) -> QFrame:
        identity = QFrame(self)
        identity.setObjectName("ResidentIdentity")
        layout = QGridLayout(identity) if self.phone_mode else QHBoxLayout(identity)
        layout.setContentsMargins(*(10, 10, 10, 10) if self.phone_mode else (19, 15, 19, 15))
        layout.setSpacing(8 if self.phone_mode else 16)

        self.pending_avatar = None
        if admin:
            self.avatar = QLabel(identity)
            self.avatar.setObjectName("ResidentAvatar")
            self.avatar.setFixedSize(68, 68)
            self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.avatar.setAccessibleName("Ảnh đại diện")
        else:
            self.avatar = QPushButton(identity)
            self.avatar.setObjectName("ResidentAvatar")
            self.avatar.setToolTip("Chọn ảnh đại diện")
            self.avatar.setAccessibleName("Chọn ảnh đại diện")
            self.avatar.setCursor(Qt.CursorShape.PointingHandCursor)
            self.avatar.clicked.connect(self._choose_avatar)
        self._default_avatar = profile_icon()
        self._display_avatar(None)
        if self.phone_mode:
            layout.addWidget(self.avatar, 0, 0, 2, 1, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            layout.setColumnStretch(1, 1)
        else:
            layout.addWidget(self.avatar, alignment=Qt.AlignmentFlag.AlignVCenter)

        account = QVBoxLayout()
        account.setSpacing(5)
        self._profile_name = QLabel("Tài khoản", identity)
        self._profile_name.setObjectName("ResidentProfileName")
        self._profile_name.setTextFormat(Qt.TextFormat.PlainText)
        self._profile_name.setWordWrap(True)
        account.addWidget(self._profile_name)
        detail = QVBoxLayout() if self.phone_mode else QHBoxLayout()
        detail.setSpacing(10)
        self.lbl_username.setAccessibleName("Tên đăng nhập")
        self.lbl_username.setWordWrap(self.phone_mode)
        detail.addWidget(self.lbl_username)
        if self.phone_mode:
            detail.addWidget(self.badge_status, alignment=Qt.AlignmentFlag.AlignLeft)
        else:
            detail.addWidget(self.badge_status)
            detail.addStretch(1)
        account.addLayout(detail)
        if self.phone_mode:
            layout.addLayout(account, 0, 1)
        else:
            layout.addLayout(account, 1)

        apartment = QFrame(identity)
        apartment.setObjectName("ResidentApartment")
        if self.phone_mode:
            apartment.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        unit_label = "Vai trò" if admin else "Căn hộ"
        if staff:
            unit_label = "Mã quản lý" if self.vai_tro == Roles.QUAN_LY.value else "Mã nhân viên"
        subtitle = QLabel(unit_label, apartment)
        subtitle.setObjectName("ResidentUnitLabel")
        self.lbl_unit.setObjectName("ResidentUnitValue")
        self.lbl_unit.setTextFormat(Qt.TextFormat.PlainText)
        unit = QVBoxLayout(apartment)
        if self.phone_mode:
            unit.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        unit.setContentsMargins(*(12, 8, 12, 8) if self.phone_mode else (16, 8, 16, 8))
        unit.setSpacing(2)
        unit.addWidget(subtitle)
        unit.addWidget(self.lbl_unit)
        if staff:
            self._staff_position = QLabel(apartment)
            self._staff_position.setObjectName("ResidentUnitLabel")
            self._staff_position.setTextFormat(Qt.TextFormat.PlainText)
            self._staff_position.hide()
            unit.addWidget(self._staff_position)
        if self.phone_mode:
            unit_row = QHBoxLayout()
            unit_row.addWidget(apartment)
            unit_row.addStretch(1)
            layout.addLayout(unit_row, 1, 1)
        else:
            layout.addWidget(apartment, alignment=Qt.AlignmentFlag.AlignVCenter)
        return identity

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._backdrop is not None:
            self._backdrop.paint(self)

    @staticmethod
    def _field_column(label: str, field: QLineEdit) -> QVBoxLayout:
        layout = QVBoxLayout()
        layout.setSpacing(6)
        caption = QLabel(label)
        caption.setObjectName("ResidentFieldLabel")
        caption.setBuddy(field)
        field.setAccessibleName(label)
        layout.addWidget(caption)
        layout.addWidget(field)
        return layout

    def set_role_mode(self, vai_tro: str) -> None:
        """Khóa chỉnh sửa hồ sơ nếu là Admin (4.1.7 chỉ xem)."""
        self.vai_tro = vai_tro
        is_admin = vai_tro == Roles.ADMIN.value
        for field in (
            self.txt_ho_ten,
            self.txt_cccd,
            self.txt_phone,
            self.txt_email,
            self.txt_dia_chi,
        ):
            field.setReadOnly(is_admin)
        if hasattr(self, "btn_save_profile"):
            self.btn_save_profile.setEnabled(not is_admin)
            self.btn_save_profile.setVisible(not is_admin)

    def profile_changes(self) -> Dict[str, str]:
        return {key: widget.text().strip() for key, widget in self._profile_inputs.items()
                if widget.text().strip() != str(self._profile.get(key) or "").strip()}

    def apply_profile(self, profile: Dict[str, Any], *, preserve_edits: bool = False) -> None:
        """Đổ dữ liệu hồ sơ từ Server lên các ô hiển thị."""
        edits = self.profile_changes() if preserve_edits else {}
        self._profile = dict(profile)
        vai_tro = str(profile.get("vai_tro") or self.vai_tro)
        self.set_role_mode(vai_tro)

        username = str(profile.get("ten_dang_nhap") or "—")
        name = str(profile.get("ho_ten") or username)
        self._profile_name.setText(name)
        self.lbl_username.setText(username)
        self.lbl_username.setVisible(vai_tro != Roles.ADMIN.value or name != username)
        self._display_avatar(self.pending_avatar or profile.get("anh_dai_dien"))
        status = str(profile.get("trang_thai") or "hoat_dong")
        status_label = {"hoat_dong": "Hoạt động", "tam_khoa": "Tạm khóa"}.get(status, status)
        self.badge_status.setText(status_label)
        self.badge_status.set_variant("success" if status == "hoat_dong" else "danger")

        if vai_tro == Roles.ADMIN.value:
            unit = "Admin"
        elif vai_tro == Roles.CU_DAN.value:
            unit = str(profile.get("ma_can_ho") or "—")
        elif self._staff_position is not None:
            unit = str(profile.get("ma_nhan_vien_code") or "—")
            position = str(profile.get("chuc_vu") or "")
            self._staff_position.setText({"nhan_vien_bai_xe": "Nhân viên bãi xe",
                                          "quan_ly_chung_cu": "Quản lý chung cư"}.get(position, position))
            self._staff_position.setVisible(bool(position))
        else:
            unit = str(profile.get("ma_nhan_vien_code") or "—")
        self.lbl_unit.setText(unit)

        for key, widget in self._profile_inputs.items():
            if key not in edits:
                widget.setText(str(profile.get(key) or ""))
        if hasattr(self, "txt_account_id"):
            self.txt_account_id.setText(str(profile.get("ma_tai_khoan") or ""))
            for field, group in self._admin_contact_fields:
                group.setVisible(bool(field.text().strip()))

    def _display_avatar(self, encoded):
        pix = photo(encoded, 68, 68, 34)
        size = 33 if pix.isNull() else 64
        if isinstance(self.avatar, QLabel):
            self.avatar.setPixmap(self._default_avatar.pixmap(size, size) if pix.isNull() else pix)
        else:
            self.avatar.setIconSize(QSize(size, size))
            self.avatar.setIcon(self._default_avatar if pix.isNull() else QIcon(pix))

    def _choose_avatar(self):
        if self.vai_tro == Roles.ADMIN.value:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Chọn ảnh đại diện", "", "Ảnh (*.png *.jpg *.jpeg)")
        if path:
            try:
                self.pending_avatar = image_upload(path, 320)
                self._display_avatar(self.pending_avatar)
            except ValueError as exc:
                self.controller._show_save_result(str(exc), "danger")

    def refresh_data(self) -> None:
        return self.controller.refresh_data()


    def _on_logout_clicked(self) -> None:
        return self.controller._on_logout_clicked()
