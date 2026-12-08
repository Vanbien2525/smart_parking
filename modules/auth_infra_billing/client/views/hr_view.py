"""Giao diện Quản lý Nhân sự 1.3 (Cư dân & Nhân viên), hỗ trợ read_only cho Admin."""

from modules.auth_infra_billing.client.controllers.hr import HRController
from modules.auth_infra_billing.client.views.staff_schedule_dialog import PERSONNEL_THEME, StaffScheduleDialog
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.core_network.client.network.socket_client import SocketClient
from modules.monitoring_notify_stats.client.theme.components import FittedTable, SectionCard, StatusBadge, set_button_variant
from modules.monitoring_notify_stats.client.theme.resident_media import calendar_icon, people_icon, photo, profile_icon, search_icon
from modules.monitoring_notify_stats.client.theme.role_shell import ArrivalBackdrop, apply_resident_emerald_stylesheet, emerald_card
from modules.core_network.shared.constants import AccountStatus
from modules.core_network.shared.protocol import Actions


_ACCOUNT_STATUS = {
    AccountStatus.HOAT_DONG.value: ("Đang hoạt động", "success"),
    AccountStatus.TAM_KHOA.value: ("Tạm khóa", "danger"),
}
_ACCOUNT_BADGE_STYLES = {
    "neutral": {"bg": "#F0F3EF", "border": "#D0DCD4", "text": "#465E52"},
    "success": {"bg": "#D8E4DF", "border": "#A8BFB2", "text": "#1F6F54"},
    "danger": {"bg": "#F4D8D4", "border": "#DDA49C", "text": "#842F2B"},
}
_STAFF_POSITIONS = {"nhan_vien_bai_xe": "Nhân viên bãi xe", "quan_ly_chung_cu": "Quản lý chung cư"}


class CreateResidentDialog(QDialog):
    """Hộp thoại 1.3.1: Tạo tài khoản cư dân (chọn căn hộ có sẵn hoặc nhập mã mới)."""

    def __init__(
        self,
        apartments: Optional[List[Dict[str, Any]]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tạo tài khoản cư dân")
        self.setWindowIcon(profile_icon())
        self.setMinimumWidth(460)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.txt_ho_ten = QLineEdit()
        self.txt_cccd = QLineEdit()
        self.txt_sdt = QLineEdit()
        self.txt_email = QLineEdit()
        self.txt_dia_chi = QLineEdit()
        self.txt_dia_chi.setMaxLength(255)

        self.cbo_can_ho = QComboBox()
        self.cbo_can_ho.setEditable(True)
        self.cbo_can_ho.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        for apt in apartments or []:
            code = str(apt.get("ma_can_ho") or "")
            if code:
                self.cbo_can_ho.addItem(code, code)
        self.cbo_can_ho.setCurrentIndex(-1)
        if self.cbo_can_ho.lineEdit() is not None:
            self.cbo_can_ho.lineEdit().setPlaceholderText("Chọn hoặc nhập mới VD: A12-05")

        self.txt_toa = QLineEdit()
        self.txt_toa.setPlaceholderText("Tùy chọn (tự tách nếu bỏ trống)")
        self.txt_tang = QLineEdit()
        self.txt_tang.setPlaceholderText("Tùy chọn (tự tách nếu bỏ trống)")

        self.txt_username = QLineEdit()
        self.txt_password = QLineEdit()
        self.txt_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_password.setText("123456")

        form.addRow("Họ và tên (*):", self.txt_ho_ten)
        form.addRow("Số CCCD (*):", self.txt_cccd)
        form.addRow("Số điện thoại (*):", self.txt_sdt)
        form.addRow("Email (*):", self.txt_email)
        form.addRow("Mã căn hộ (*):", self.cbo_can_ho)
        form.addRow("Tòa nhà:", self.txt_toa)
        form.addRow("Số tầng:", self.txt_tang)
        form.addRow("Địa chỉ:", self.txt_dia_chi)
        form.addRow("Tên đăng nhập (*):", self.txt_username)
        form.addRow("Mật khẩu ban đầu (*):", self.txt_password)
        root.addLayout(form)

        row = QHBoxLayout()
        row.addStretch(1)
        btn_cancel = QPushButton("Hủy")
        set_button_variant(btn_cancel, "default", "sm")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Tạo tài khoản")
        set_button_variant(btn_ok, "primary", "md")
        btn_ok.clicked.connect(self.accept)
        row.addWidget(btn_cancel)
        row.addWidget(btn_ok)
        root.addLayout(row)

    def get_payload(self) -> Dict[str, Any]:
        return {
            "ho_ten": self.txt_ho_ten.text().strip(),
            "so_cccd": self.txt_cccd.text().strip(),
            "so_dien_thoai": self.txt_sdt.text().strip(),
            "email": self.txt_email.text().strip(),
            "ma_can_ho": self.cbo_can_ho.currentText().strip().upper(),
            "toa_nha": self.txt_toa.text().strip() or None,
            "so_tang": self.txt_tang.text().strip() or None,
            "dia_chi": self.txt_dia_chi.text().strip(),
            "ten_dang_nhap": self.txt_username.text().strip(),
            "mat_khau_ban_dau": self.txt_password.text(),
        }


class _AccountDetailDialog(QDialog):
    def __init__(self, title, avatar_label, fields, parent=None, *, read_only=False, icon=None):
        super().__init__(parent)
        self.account: Dict[str, Any] = {}
        self.read_only = read_only
        apply_resident_emerald_stylesheet(self, PERSONNEL_THEME)
        self.setWindowTitle(title)
        icon = profile_icon() if icon is None else icon
        self.setWindowIcon(icon)
        self.setMinimumWidth(560)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        card = emerald_card("Thông tin tài khoản", icon)
        self.name = card.title_label
        self.name.setTextFormat(Qt.TextFormat.PlainText)
        self.name.setWordWrap(True)
        self.status = StatusBadge("—", variants=_ACCOUNT_BADGE_STYLES)
        card.add_header_widget(self.status)

        self.avatar = QLabel("Chưa có ảnh đại diện")
        self.avatar.setAccessibleName(avatar_label)
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar.setWordWrap(True)
        self.avatar.setFixedSize(124, 124)
        self.avatar.setObjectName("PersonnelAvatar")
        self.form = QFormLayout()
        self.form.setSpacing(8)
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.fields = {}
        for key, label in fields:
            field = QLabel()
            field.setTextFormat(Qt.TextFormat.PlainText)
            field.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            field.setWordWrap(True)
            self.form.addRow(label, field)
            self.fields[key] = field
        self.lock_reason = QLabel()
        self.lock_reason.setTextFormat(Qt.TextFormat.PlainText)
        self.lock_reason.setWordWrap(True)
        self.form.addRow("Lý do khóa", self.lock_reason)
        body = QHBoxLayout()
        body.setSpacing(18)
        body.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignTop)
        body.addLayout(self.form, 1)
        card.body_layout.addLayout(body)
        root.addWidget(card)

        self.actions = QHBoxLayout()
        btn_close = QPushButton("Đóng")
        set_button_variant(btn_close, "default", "sm")
        btn_close.setAutoDefault(False)
        btn_close.clicked.connect(self.accept)
        self.actions.addWidget(btn_close)
        self.actions.addStretch()
        if not self.read_only:
            self.reason = QLineEdit()
            self.reason.setMaxLength(255)
            self.reason.setAccessibleName("Lý do ngừng hoạt động")
            self.reason.setPlaceholderText("Nhập lý do ngừng hoạt động (bắt buộc)")
            card.body_layout.addWidget(self.reason)
            self.btn_deactivate = set_button_variant(QPushButton("Ngừng hoạt động"), "danger", "sm")
            self.btn_activate = set_button_variant(QPushButton("Kích hoạt lại"), "success", "sm")
            for button in (self.btn_deactivate, self.btn_activate):
                button.setAutoDefault(False)
                self.actions.addWidget(button)
            self.reason.textChanged.connect(self._sync_actions)
        root.addLayout(self.actions)

    def _show_profile(self, profile: Dict[str, Any], fields: Dict[str, Any]) -> None:
        previous = self.account.get("trang_thai")
        self.account.update(profile)
        self._show_account_status(previous)
        self.name.setText(str(self.account.get("ho_ten") or "Thông tin tài khoản"))
        for key, label in self.fields.items():
            label.setText(str(fields.get(key) or "—"))
        try:
            pixmap = photo(self.account.get("anh_dai_dien"), 124, 124, 12)
        except (TypeError, ValueError):
            pixmap = None
        if pixmap is not None and not pixmap.isNull():
            self.avatar.setPixmap(pixmap)
        else:
            self.avatar.setText("Chưa có ảnh đại diện")

    def set_account_status(self, account: Dict[str, Any]) -> None:
        previous = self.account.get("trang_thai")
        self.account.update({key: account[key] for key in ("trang_thai", "ly_do_khoa") if key in account})
        self._show_account_status(previous)

    def _show_account_status(self, previous) -> None:
        state = self.account.get("trang_thai")
        label, variant = _ACCOUNT_STATUS.get(state, ("—", "neutral"))
        self.status.setText(label)
        self.status.set_variant(variant)
        reason = str(self.account.get("ly_do_khoa") or "")
        self.lock_reason.setText(reason)
        self.form.setRowVisible(self.lock_reason, state == AccountStatus.TAM_KHOA.value and bool(reason))
        if not self.read_only:
            if state != previous:
                self.reason.clear()
            self.reason.setVisible(state == AccountStatus.HOAT_DONG.value)
            self._sync_actions()

    def _sync_actions(self) -> None:
        state = self.account.get("trang_thai")
        can_change = self.account.get("ma_tai_khoan") is not None
        self.btn_deactivate.setEnabled(can_change and state == AccountStatus.HOAT_DONG.value and bool(self.reason.text().strip()))
        self.btn_activate.setEnabled(can_change and state == AccountStatus.TAM_KHOA.value)


_CONTACT_FIELDS = (
    ("so_cccd", "Số CCCD"), ("so_dien_thoai", "Số điện thoại"), ("email", "Email"), ("dia_chi", "Địa chỉ"),
)


class ResidentDetailDialog(_AccountDetailDialog):
    def __init__(self, resident: Dict[str, Any], parent: Optional[QWidget] = None, *, read_only: bool = False) -> None:
        fields = (("ma_cu_dan", "Mã cư dân"), ("ten_dang_nhap", "Tên đăng nhập"), ("ma_can_ho", "Căn hộ"),
                  ("so_cho_oto_mac_dinh", "Định mức ô tô"), *_CONTACT_FIELDS)
        super().__init__("Chi tiết cư dân", "Ảnh đại diện cư dân", fields, parent, read_only=read_only)
        self.resident = self.account
        self.set_resident(resident)

    def set_resident(self, resident: Dict[str, Any]) -> None:
        data = {**self.account, **resident}
        fields = {
            **data,
            "ma_can_ho": f"{data.get('ma_can_ho', '—')} (Tòa {data.get('toa_nha', '—')}, tầng {data.get('so_tang', '—')})",
            "so_cho_oto_mac_dinh": f"{data.get('so_cho_oto_mac_dinh', 1)} mặc định + {data.get('so_cho_oto_mua_them', 0)} mua thêm",
        }
        self._show_profile(resident, fields)


class StaffDetailDialog(_AccountDetailDialog):
    def __init__(self, staff: Dict[str, Any], parent: Optional[QWidget] = None, *, read_only: bool = False) -> None:
        fields = (("ma_nhan_vien_code", "Mã nhân viên"), ("ten_dang_nhap", "Tên đăng nhập"),
                  ("chuc_vu", "Chức vụ"), *_CONTACT_FIELDS)
        super().__init__("Chi tiết nhân viên", "Ảnh đại diện nhân viên", fields, parent, read_only=read_only,
                         icon=people_icon())
        self.staff = self.account
        schedule_label = "Lịch làm việc" if self.read_only else "Xếp ca"
        self.btn_schedule = set_button_variant(QPushButton(schedule_label), "default", "sm")
        self.btn_schedule.setIcon(calendar_icon())
        self.btn_schedule.setIconSize(QSize(17, 17))
        self.btn_schedule.setAutoDefault(False)
        self.actions.insertWidget(2, self.btn_schedule)
        self.set_staff(staff)

    def set_staff(self, staff: Dict[str, Any]) -> None:
        data = {**self.account, **staff}
        fields = {**data, "chuc_vu": _STAFF_POSITIONS.get(data.get("chuc_vu"), data.get("chuc_vu"))}
        self._show_profile(staff, fields)
        has_staff = self.staff.get("ma_nhan_vien") is not None
        self.btn_schedule.setEnabled(has_staff and self.staff.get("chuc_vu") == "nhan_vien_bai_xe")


class StaffFormDialog(QDialog):
    """Hộp thoại tạo tài khoản nhân viên."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Thêm nhân viên mới")
        self.setWindowIcon(people_icon())
        self.setMinimumWidth(450)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.txt_code = QLineEdit()
        self.txt_ho_ten = QLineEdit()
        self.txt_cccd = QLineEdit()
        self.txt_sdt = QLineEdit()
        self.txt_email = QLineEdit()

        self.cbo_chuc_vu = QComboBox()
        for position, label in _STAFF_POSITIONS.items():
            self.cbo_chuc_vu.addItem(label, position)

        self.txt_username = QLineEdit()
        self.txt_password = QLineEdit("123456")
        self.txt_password.setEchoMode(QLineEdit.EchoMode.Password)

        form.addRow("Mã nhân viên (*):", self.txt_code)
        form.addRow("Họ và tên (*):", self.txt_ho_ten)
        form.addRow("Chức vụ (*):", self.cbo_chuc_vu)
        form.addRow("Số CCCD (*):", self.txt_cccd)
        form.addRow("Số điện thoại (*):", self.txt_sdt)
        form.addRow("Email (*):", self.txt_email)
        form.addRow("Tên đăng nhập (*):", self.txt_username)
        form.addRow("Mật khẩu ban đầu (*):", self.txt_password)
        root.addLayout(form)

        row = QHBoxLayout()
        row.addStretch(1)
        btn_cancel = QPushButton("Hủy")
        set_button_variant(btn_cancel, "default", "sm")
        btn_cancel.clicked.connect(self.reject)
        btn_ok = QPushButton("Thêm nhân viên")
        set_button_variant(btn_ok, "primary", "md")
        btn_ok.clicked.connect(self.accept)
        row.addWidget(btn_cancel)
        row.addWidget(btn_ok)
        root.addLayout(row)

    def get_payload(self) -> Dict[str, Any]:
        return {
            "ho_ten": self.txt_ho_ten.text().strip(),
            "chuc_vu": self.cbo_chuc_vu.currentData(),
            "so_cccd": self.txt_cccd.text().strip(),
            "so_dien_thoai": self.txt_sdt.text().strip(),
            "email": self.txt_email.text().strip(),
            "ma_nhan_vien_code": self.txt_code.text().strip().upper(),
            "ten_dang_nhap": self.txt_username.text().strip(),
            "mat_khau_ban_dau": self.txt_password.text(),
        }


class HRView(QWidget):
    """Màn hình 1.3 Quản lý Nhân sự (Cư dân & Nhân viên), hỗ trợ read_only cho Admin."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        read_only: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = HRController(self, socket_client)
        self.read_only = read_only
        self.setObjectName("ManagerPersonnel")
        self._backdrop = ArrivalBackdrop()
        apply_resident_emerald_stylesheet(self, PERSONNEL_THEME)
        self._residents: List[Dict[str, Any]] = []
        self._apartments: List[Dict[str, Any]] = []
        self._staff_list: List[Dict[str, Any]] = []
        self.resident_detail: Optional[ResidentDetailDialog] = None
        self.staff_detail: Optional[StaffDetailDialog] = None
        self._build_ui()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        self._backdrop.paint(self)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        if self.read_only:
            root.setContentsMargins(0, 0, 0, 0)
        else:
            root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        self.tabs = QTabWidget(self)
        self.tabs.setObjectName("PersonnelTabs")
        self.tabs.setIconSize(QSize(18, 18))
        self.tabs.addTab(self._build_resident_tab(), profile_icon(), "Tài khoản Cư dân")
        self.tabs.addTab(self._build_staff_tab(), people_icon(), "Hồ sơ Nhân viên")
        root.addWidget(self.tabs, 1)

    @staticmethod
    def _add_search(field: QLineEdit, label: str, refresh) -> None:
        field.setAccessibleName(label)
        action = field.addAction(search_icon(), QLineEdit.ActionPosition.LeadingPosition)
        action.setText(label)
        action.triggered.connect(refresh)
        field.returnPressed.connect(refresh)

    @staticmethod
    def _set_status(table: FittedTable, row: int, label: str, variant: str) -> None:
        badge = StatusBadge(label, variant, variants=_ACCOUNT_BADGE_STYLES)
        table.setCellWidget(row, 6, badge)
        badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        badge.ensurePolished()
        item = QTableWidgetItem()
        item.setSizeHint(QSize(badge.sizeHint().width() + 24, 0))
        table.setItem(row, 6, item)

    def _build_resident_tab(self) -> QWidget:
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(12)

        card = SectionCard()
        card.setStyleSheet("")

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.txt_res_search = QLineEdit()
        self.txt_res_search.setPlaceholderText("Tìm theo tên, mã căn hộ, SĐT, email...")
        self.cbo_res_status = QComboBox()
        self.cbo_res_status.addItem("Tất cả trạng thái", "")
        for status, (label, _) in _ACCOUNT_STATUS.items():
            self.cbo_res_status.addItem(label, status)
        self.cbo_res_status.currentIndexChanged.connect(self.controller.refresh_residents)

        bar.addWidget(self.txt_res_search, 2)
        bar.addWidget(self.cbo_res_status)
        self._add_search(self.txt_res_search, "Tìm cư dân", self.controller.refresh_residents)
        if not self.read_only:
            self.btn_res_create = set_button_variant(QPushButton("Tạo cư dân"), "primary", "sm")
            self.btn_res_create.setProperty("is_mutation", True)
            self.btn_res_create.clicked.connect(self._create_resident)
            bar.addWidget(self.btn_res_create)
        card.body_layout.addLayout(bar)

        self.tbl_residents = FittedTable(
            ["Mã CĐ", "Tên đăng nhập", "Họ tên", "Căn hộ", "SĐT", "Email", "Trạng thái"]
        )
        self.tbl_residents.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.tbl_residents.cellClicked.connect(lambda row, _column: self.controller._view_selected_resident(row))
        self.tbl_residents.itemActivated.connect(lambda item: self.controller._view_selected_resident(item.row()))
        card.body_layout.addWidget(self.tbl_residents, 1)
        lay.addWidget(card, 1)
        return host

    def _build_staff_tab(self) -> QWidget:
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 12, 0, 0)
        lay.setSpacing(12)

        card = SectionCard()
        card.setStyleSheet("")

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.txt_staff_search = QLineEdit()
        self.txt_staff_search.setPlaceholderText("Tìm theo tên, mã NV, tên đăng nhập...")
        self.cbo_staff_pos = QComboBox()
        self.cbo_staff_pos.addItem("Tất cả chức vụ", "")
        for position, label in _STAFF_POSITIONS.items():
            self.cbo_staff_pos.addItem(label, position)
        self.cbo_staff_pos.currentIndexChanged.connect(self.controller.refresh_staff)

        bar.addWidget(self.txt_staff_search, 2)
        bar.addWidget(self.cbo_staff_pos)
        self._add_search(self.txt_staff_search, "Tìm nhân viên", self.controller.refresh_staff)
        if not self.read_only:
            self.btn_staff_create = set_button_variant(QPushButton("Thêm nhân viên"), "primary", "sm")
            self.btn_staff_create.setProperty("is_mutation", True)
            self.btn_staff_create.clicked.connect(self._create_staff)
            bar.addWidget(self.btn_staff_create)
        card.body_layout.addLayout(bar)

        self.tbl_staff = FittedTable(
            ["Mã NV", "Tên đăng nhập", "Họ tên", "Chức vụ", "SĐT", "Email", "Trạng thái"]
        )
        self.tbl_staff.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.tbl_staff.cellClicked.connect(lambda row, _column: self.controller._view_selected_staff(row))
        self.tbl_staff.itemActivated.connect(lambda item: self.controller._view_selected_staff(item.row()))
        card.body_layout.addWidget(self.tbl_staff, 1)
        lay.addWidget(card, 1)
        return host

    def refresh_data(self) -> None:
        self.refresh_residents()
        self.refresh_staff()
        self.controller.refresh_resident_detail()
        self.controller.refresh_staff_detail()

    def refresh_residents(self) -> None:
        return self.controller.refresh_residents()

    def set_residents(self, items: List[Dict[str, Any]]) -> None:
        self._residents = items
        self.tbl_residents.setRowCount(len(items))
        for idx, r in enumerate(items):
            label, variant = _ACCOUNT_STATUS.get(r.get("trang_thai"), ("—", "neutral"))
            self.tbl_residents.setItem(idx, 0, QTableWidgetItem(str(r.get("ma_cu_dan") or "")))
            self.tbl_residents.setItem(idx, 1, QTableWidgetItem(str(r.get("ten_dang_nhap") or "")))
            self.tbl_residents.setItem(idx, 2, QTableWidgetItem(str(r.get("ho_ten") or "")))
            self.tbl_residents.setItem(idx, 3, QTableWidgetItem(str(r.get("ma_can_ho") or "")))
            self.tbl_residents.setItem(idx, 4, QTableWidgetItem(str(r.get("so_dien_thoai") or "")))
            self.tbl_residents.setItem(idx, 5, QTableWidgetItem(str(r.get("email") or "")))
            self._set_status(self.tbl_residents, idx, label, variant)
        self.tbl_residents.fit_columns()
        if self.resident_detail is not None:
            selected_id = self.resident_detail.resident.get("ma_cu_dan")
            updated = next((row for row in items if row.get("ma_cu_dan") == selected_id), None)
            if updated is not None:
                self.resident_detail.set_account_status(updated)

    def refresh_staff(self) -> None:
        return self.controller.refresh_staff()

    def set_staff_list(self, items: List[Dict[str, Any]]) -> None:
        self._staff_list = items
        self.tbl_staff.setRowCount(len(items))
        for idx, s in enumerate(items):
            label, variant = _ACCOUNT_STATUS.get(s.get("trang_thai"), ("—", "neutral"))
            self.tbl_staff.setItem(idx, 0, QTableWidgetItem(str(s.get("ma_nhan_vien_code") or "")))
            self.tbl_staff.setItem(idx, 1, QTableWidgetItem(str(s.get("ten_dang_nhap") or "")))
            self.tbl_staff.setItem(idx, 2, QTableWidgetItem(str(s.get("ho_ten") or "")))
            position = s.get("chuc_vu") or ""
            self.tbl_staff.setItem(idx, 3, QTableWidgetItem(_STAFF_POSITIONS.get(position, position)))
            self.tbl_staff.setItem(idx, 4, QTableWidgetItem(str(s.get("so_dien_thoai") or "")))
            self.tbl_staff.setItem(idx, 5, QTableWidgetItem(str(s.get("email") or "")))
            self._set_status(self.tbl_staff, idx, label, variant)
        self.tbl_staff.fit_columns()

    def _open_staff_schedule(self, detail: StaffDetailDialog) -> None:
        if detail.btn_schedule.isEnabled():
            schedule = StaffScheduleDialog(detail.staff, self.controller.socket_client, detail, read_only=self.read_only)
            schedule.exec()
            schedule.deleteLater()

    def _selected_resident(self, row: int | None = None) -> Optional[Dict[str, Any]]:
        if row is None:
            row = self.tbl_residents.currentRow()
        if row < 0 or row >= len(self._residents):
            return None
        return self._residents[row]

    def _selected_staff(self, row: int | None = None) -> Optional[Dict[str, Any]]:
        if row is None:
            row = self.tbl_staff.currentRow()
        if row < 0 or row >= len(self._staff_list):
            return None
        return self._staff_list[row]


    def _create_resident(self) -> None:
        if self.read_only:
            return
        dlg = CreateResidentDialog(apartments=self._apartments, parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if self.controller._call_and_notify(Actions.HR_CREATE_RESIDENT, dlg.get_payload(), "Đã tạo tài khoản cư dân mới."):
            self.refresh_residents()


    def _create_staff(self) -> None:
        if self.read_only:
            return
        dlg = StaffFormDialog(parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if self.controller._call_and_notify(Actions.HR_CREATE_STAFF, dlg.get_payload(), "Đã thêm nhân viên mới."):
            self.refresh_staff()
