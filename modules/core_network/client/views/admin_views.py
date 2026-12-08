"""Cụm giao diện Admin Read-Only (4.2 – 4.8) gắn ReadOnlyBanner chuẩn Design DNA."""

from modules.core_network.client.controllers.admin import (
    AdminAccountsController, AdminLogsController, AdminSessionsController, AdminSystemOverviewController,
)
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QDateTime, QElapsedTimer, QSize, QTimer, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.shared.admin_logs import LOG_RESULT_LABELS, account_lock_event, account_state, log_display_fields
from modules.core_network.shared.constants import AccountStatus
from modules.monitoring_notify_stats.client.theme.components import (
    EmptyStateWidget,
    FittedTable,
    ReadOnlyBanner,
    SectionCard,
    StatCard,
    StatusBadge,
    WrappedTableTextDelegate,
    set_button_variant,
    style_table,
)
from modules.monitoring_notify_stats.client.theme.resident_media import (
    alert_icon, connection_icon, database_icon, invoice_icon, lock_icon, people_icon, profile_icon, search_icon, server_icon,
)
from modules.monitoring_notify_stats.client.theme.role_shell import apply_resident_emerald_stylesheet, emerald_card
from modules.monitoring_notify_stats.client.theme.tokens import PARKING_BADGE_STYLES

_ADMIN_THEME = Path(__file__).with_name("admin.qss")
_EMERALD = "#1F6F54"
_MUTED = "#465E52"
_GOLD_TEXT = "#815516"
_ERROR_TEXT = "#842F2B"

_MUTATION_KEYWORDS = (
    "thêm",
    "tạo",
    "sửa",
    "cập nhật",
    "xóa",
    "duyệt",
    "từ chối",
    "thu hồi",
    "phát hành",
    "khóa",
    "mở khóa",
    "ngừng",
    "kích hoạt",
    "gửi",
    "chốt",
    "lưu",
    "thanh toán",
)


def _format_log_time(value: Any, date_time_format: str = "HH:mm:ss dd-MM-yyyy") -> str:
    text = str(value or "")
    stamp = QDateTime.fromString(text.replace(" ", "T", 1), Qt.DateFormat.ISODate)
    return stamp.toString(date_time_format) if stamp.isValid() else text or "—"


class AdminSystemOverviewView(QWidget):
    read_only = True

    def __init__(self, socket_client: Optional[SocketClient] = None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        apply_resident_emerald_stylesheet(self, _ADMIN_THEME)
        self.controller = AdminSystemOverviewController(self, socket_client)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(12)

        metrics = QHBoxLayout()
        metrics.setSpacing(12)
        self.card_server = StatCard("Máy chủ", "—")
        self.card_database = StatCard("Cơ sở dữ liệu", "—")
        self.card_sessions = StatCard("Phiên đang kết nối", "—")
        for card, icon in ((self.card_server, server_icon), (self.card_database, database_icon),
                           (self.card_sessions, connection_icon)):
            card.setStyleSheet("")
            card.lbl_title.setStyleSheet("")
            card.lbl_title.setObjectName("AdminMetricTitle")
            card.lbl_value.setStyleSheet("")
            card.lbl_value.setObjectName("AdminMetricValue")
            header = QHBoxLayout()
            glyph = QLabel()
            glyph.setObjectName("AdminMetricIcon")
            glyph.setFixedSize(32, 32)
            glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
            glyph.setPixmap(icon().pixmap(20, 20))
            card.layout().removeWidget(card.lbl_title)
            header.addWidget(card.lbl_title, 1)
            header.addWidget(glyph)
            card.layout().insertLayout(0, header)
            metrics.addWidget(card, 1)
        root.addLayout(metrics)

        errors = emerald_card("Lỗi gần đây", alert_icon())
        self.tbl_errors = QTableWidget(0, 4)
        self.tbl_errors.setHorizontalHeaderLabels(["Thời gian", "Nguồn", "Mã lỗi", "Nội dung"])
        style_table(self.tbl_errors)
        self.tbl_errors.setTextElideMode(Qt.TextElideMode.ElideNone)
        self.tbl_errors.setItemDelegate(WrappedTableTextDelegate(self.tbl_errors))
        header = self.tbl_errors.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        header.resizeSection(0, 158)
        header.resizeSection(1, 155)
        header.resizeSection(2, 180)
        self.tbl_errors.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        errors.body_layout.addWidget(self.tbl_errors, 1)
        self.tbl_errors.hide()
        self.lbl_empty = QLabel("Đang tải trạng thái hệ thống…")
        self.lbl_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_empty.setWordWrap(True)
        self.lbl_empty.setObjectName("AdminMuted")
        errors.body_layout.addWidget(self.lbl_empty, 1)
        root.addWidget(errors, 1)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(30_000)
        self._refresh_timer.timeout.connect(lambda: self.controller.refresh_data(periodic=True))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._refresh_timer.start()

    def hideEvent(self, event) -> None:
        self._refresh_timer.stop()
        super().hideEvent(event)

    def refresh_data(self) -> None:
        self.controller.refresh_data()

    @staticmethod
    def _set_status(card: StatCard, text: str, color: str) -> None:
        card.set_value(text)
        card.lbl_value.setStyleSheet(f"color: {color};")

    def apply_system_data(self, data: Dict[str, Any], *, server_status="Hoạt động", message="") -> None:
        server_color = _EMERALD if server_status == "Hoạt động" else _ERROR_TEXT
        self._set_status(self.card_server, server_status, server_color)
        database = data.get("db_connected")
        if database is None:
            self._set_status(self.card_database, "—", _MUTED)
        elif database:
            self._set_status(self.card_database, "Đã kết nối", _EMERALD)
        else:
            self._set_status(self.card_database, "Mất kết nối", _ERROR_TEXT)
        sessions = data.get("connected_sessions")
        self.card_sessions.set_value(str(sessions) if sessions is not None else "—")

        recent = data.get("recent_errors")
        errors = recent or []
        self.tbl_errors.setRowCount(len(errors))
        for row, entry in enumerate(errors):
            values = (_format_log_time(entry.get("timestamp")), entry.get("nguon"), entry.get("ma_loi"), entry.get("noi_dung"))
            for column, value in enumerate(values):
                self.tbl_errors.setItem(row, column, QTableWidgetItem(str(value or "—")))
        self.tbl_errors.setVisible(bool(errors))
        self.lbl_empty.setText(message or ("Không tải được nhật ký lỗi." if recent is None else "Chưa ghi nhận lỗi."))
        self.lbl_empty.setVisible(not errors)


# ==============================================================================
# 4.2.1 - 4.2.5: ADMIN QUẢN LÝ TÀI KHOẢN HỆ THỐNG (CHỈ XEM)
# ==============================================================================
_ADMIN_ROLE_LABELS = {"quan_ly": "Quản lý", "nhan_vien": "Nhân viên", "cu_dan": "Cư dân", "admin": "Admin"}
_ACCOUNT_STATUSES = {
    AccountStatus.HOAT_DONG.value: ("Đang hoạt động", _EMERALD),
    AccountStatus.TAM_KHOA.value: ("Tạm khóa", _ERROR_TEXT),
}
_ACCOUNT_POSITIONS = {"nhan_vien_bai_xe": "Nhân viên bãi xe", "quan_ly_chung_cu": "Quản lý chung cư"}
_MATRIX_ROLES = ("cu_dan", "nhan_vien", "quan_ly", "admin")
_MATRIX_LEVELS = {
    "manage": ("Quản lý", "success", "Quản lý cấu hình hoặc dữ liệu nghiệp vụ trong nhóm này."),
    "approve": ("Phê duyệt", "approval", "Duyệt hoặc từ chối yêu cầu."),
    "operate": ("Thao tác", "primary", "Thực hiện các nghiệp vụ được cấp cho vai trò này."),
    "view": ("Chỉ xem", "info", "Xem dữ liệu trong phạm vi được cấp."),
    "none": ("—", "neutral", "Không có quyền trong nhóm này."),
}
_MATRIX_BADGE_STYLES = {
    "success": {"bg": _EMERALD, "border": _EMERALD, "text": "#F5F4F0"},
    "approval": {"bg": "#F3E7CB", "border": "#D9B061", "text": _GOLD_TEXT},
    "primary": PARKING_BADGE_STYLES["trong"],
    "info": {"bg": "#FCFBF8", "border": "#A8BFB2", "text": _MUTED},
    "neutral": PARKING_BADGE_STYLES["neutral"],
}
_ACCOUNT_ACCESS = {
    "cu_dan": (
        "Gửi yêu cầu và tra cứu phương tiện, chỗ đỗ của mình.",
        "Xem và thanh toán hóa đơn, tra cứu biên lai của mình.",
        "Xem thông báo, cập nhật hồ sơ và đổi mật khẩu cá nhân.",
    ),
    "nhan_vien": (
        "Kiểm soát xe vào/ra, tra cứu phương tiện và giám sát bãi xe trong ca được xếp.",
        "Thu phí, xác nhận thu tiền mặt hóa đơn cư dân và chốt ca.",
        "Xem thông báo, cập nhật hồ sơ và đổi mật khẩu cá nhân.",
    ),
    "quan_ly": (
        "Duyệt yêu cầu và quản lý khu vực, vị trí đỗ cùng bảng giá.",
        "Quản lý cư dân, nhân viên, xếp ca và giám sát xe vào/ra.",
        "Xem giao dịch thanh toán và thống kê doanh thu, gửi thông báo.",
        "Cập nhật hồ sơ và đổi mật khẩu cá nhân.",
    ),
    "admin": (
        "Chỉ xem tình trạng hệ thống, nhật ký, phiên kết nối và tài khoản.",
        "Chỉ xem dữ liệu bãi xe, yêu cầu, cư dân, nhân sự, thanh toán và thông báo.",
        "Đổi mật khẩu cá nhân.",
    ),
}


class AccountDetailDialog(QDialog):
    """Dialog chi tiết tài khoản (4.2.2), trạng thái khóa (4.2.4) & lịch sử (4.2.5)."""

    read_only = True

    def __init__(
        self,
        detail_data: Dict[str, Any],
        history_items: Optional[List[Dict[str, Any]]],
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        apply_resident_emerald_stylesheet(self, _ADMIN_THEME)
        self.setWindowTitle("Chi tiết tài khoản")
        self.setWindowIcon(profile_icon())
        self.setMinimumSize(760, 510)
        self.resize(960, 640)
        self.account_id = (detail_data.get("account") or {}).get("ma_tai_khoan")
        self.fields = {}
        self._build_ui()
        self.apply_detail(detail_data, history_items)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        def add_fields(card: SectionCard, labels) -> QFormLayout:
            form = QFormLayout()
            form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
            form.setVerticalSpacing(8)
            for label in labels:
                text = QLabel()
                text.setAccessibleName(label)
                text.setTextFormat(Qt.TextFormat.PlainText)
                text.setWordWrap(True)
                text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                form.addRow(label, text)
                self.fields[label] = text
            card.body_layout.addLayout(form)
            return form

        info = emerald_card("Thông tin cá nhân", profile_icon())
        add_fields(info, ("Tài khoản", "Mã tài khoản", "Họ tên", "Email", "Số điện thoại", "Số CCCD", "Địa chỉ", "Căn hộ / Chức vụ"))
        access = emerald_card("Vai trò & quyền truy cập", lock_icon())
        self._access_form = add_fields(access, ("Vai trò", "Trạng thái", "Lý do khóa", "Đăng nhập gần nhất"))
        self._permissions = QLabel()
        self._permissions.setAccessibleName("Quyền theo vai trò")
        self._permissions.setWordWrap(True)
        access.body_layout.addWidget(self._permissions)
        access.body_layout.addStretch(1)
        info.body_layout.addStretch(1)

        summary = QHBoxLayout()
        summary.setSpacing(12)
        summary.addWidget(info, 1)
        summary.addWidget(access, 1)
        root.addLayout(summary)

        hist_card = emerald_card("Lịch sử khóa/mở khóa", invoice_icon())
        self._history_table = FittedTable(["Thời gian", "Người thực hiện", "Thao tác", "Trước", "Sau", "Lý do"])
        self._history_status = QLabel()
        hist_card.body_layout.addWidget(self._history_status, 0, Qt.AlignmentFlag.AlignTop)
        hist_card.body_layout.addWidget(self._history_table, 1)
        root.addWidget(hist_card, 1)

        btn_close = QPushButton("Đóng")
        set_button_variant(btn_close, "default", "sm")
        btn_close.clicked.connect(self.accept)
        root.addWidget(btn_close, 0, Qt.AlignmentFlag.AlignRight)

    def apply_detail(self, detail_data: Dict[str, Any], history_items: Optional[List[Dict[str, Any]]]) -> None:
        account = detail_data.get("account") or {}
        role = account.get("vai_tro")
        status = account.get("trang_thai")
        position = account.get("chuc_vu")
        last_login = detail_data.get("last_login") or {}
        login_summary = "Chưa ghi nhận"
        if last_login:
            login_summary = _format_log_time(last_login.get("timestamp"), "HH:mm:ss dd-MM-yy")
            if last_login.get("ip_address"):
                login_summary += f" · {last_login['ip_address']}"

        values = {
            "Tài khoản": account.get("ten_dang_nhap"), "Mã tài khoản": account.get("ma_tai_khoan"),
            "Họ tên": account.get("ho_ten"), "Email": account.get("email"),
            "Số điện thoại": account.get("so_dien_thoai"), "Số CCCD": account.get("so_cccd"),
            "Địa chỉ": account.get("dia_chi"),
            "Căn hộ / Chức vụ": account.get("ma_can_ho") or _ACCOUNT_POSITIONS.get(position, position),
            "Vai trò": _ADMIN_ROLE_LABELS.get(role, role),
            "Trạng thái": _ACCOUNT_STATUSES.get(status, (status, None))[0],
            "Lý do khóa": account.get("ly_do_khoa"), "Đăng nhập gần nhất": login_summary,
        }
        for label, value in values.items():
            self.fields[label].setText(str(value or "—"))
        self._access_form.setRowVisible(self.fields["Lý do khóa"], bool(values["Lý do khóa"]))
        permissions = _ACCOUNT_ACCESS.get(role, ())
        self._permissions.setText("\n".join(f"• {entry}" for entry in permissions))
        self._permissions.setVisible(bool(permissions))

        history = [(record, event) for record in (history_items or []) if (event := account_lock_event(record))]
        table = self._history_table
        table.setRowCount(len(history))
        for row, (record, event) in enumerate(history):
            before = account_state(record.get("gia_tri_cu"))
            after = account_state(record.get("gia_tri_moi"))
            result = record.get("gia_tri_moi")
            values = (
                _format_log_time(record.get("timestamp"), "HH:mm:ss dd-MM-yy"),
                record.get("ho_ten") or record.get("ten_dang_nhap"), event,
                _ACCOUNT_STATUSES.get(before, (before, None))[0], _ACCOUNT_STATUSES.get(after, (after, None))[0],
                result.get("ly_do_khoa") if isinstance(result, dict) else None,
            )
            for column, value in enumerate(values):
                table.setItem(row, column, QTableWidgetItem(str(value or "—")))
        table.setVisible(bool(history))
        if history:
            table.fit_columns()
        self._history_status.setText("Không tải được lịch sử khóa/mở khóa." if history_items is None
                                     else "Chưa có lịch sử khóa/mở khóa.")
        self._history_status.setVisible(not history)


class AdminAccountsView(QWidget):
    """Danh sách tài khoản và lịch sử trạng thái ở chế độ chỉ xem."""

    read_only = True

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        apply_resident_emerald_stylesheet(self, _ADMIN_THEME)
        self.controller = AdminAccountsController(self, socket_client)
        self._accounts: List[Dict[str, Any]] = []
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)

        self.tabs = QTabWidget()
        self.tabs.setIconSize(QSize(18, 18))
        self.tabs.addTab(self._build_account_list(), people_icon(), "Tài khoản")
        self.tabs.addTab(self._build_access_matrix(), lock_icon(), "Quyền truy cập")
        self.tabs.currentChanged.connect(self.refresh_data)
        root.addWidget(self.tabs, 1)

    def _build_account_list(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 12, 0, 0)
        root.setSpacing(10)

        filter_card = SectionCard()
        filter_card.setStyleSheet("")
        filter_row = QHBoxLayout()
        filter_row.setSpacing(10)

        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Tìm theo tài khoản, họ tên hoặc email")
        self.txt_search.setAccessibleName("Tìm tài khoản")
        self.txt_search.returnPressed.connect(self.refresh_data)

        self.cbo_role = QComboBox()
        self.cbo_role.setAccessibleName("Vai trò")
        self.cbo_role.addItem("Tất cả vai trò", "")
        for role, label in _ADMIN_ROLE_LABELS.items():
            self.cbo_role.addItem(label, role)
        self.cbo_role.currentIndexChanged.connect(self.refresh_data)

        self.cbo_status = QComboBox()
        self.cbo_status.setAccessibleName("Trạng thái")
        self.cbo_status.addItem("Tất cả trạng thái", "")
        for status, (label, _) in _ACCOUNT_STATUSES.items():
            self.cbo_status.addItem(label, status)
        self.cbo_status.currentIndexChanged.connect(self.refresh_data)

        self.btn_query = set_button_variant(QPushButton(), "default", "sm")
        self.btn_query.setIcon(search_icon())
        self.btn_query.setIconSize(QSize(20, 20))
        self.btn_query.setAccessibleName("Tra cứu tài khoản")
        self.btn_query.setToolTip("Tra cứu tài khoản")
        self.btn_query.clicked.connect(self.refresh_data)

        filter_row.addWidget(self.txt_search, 1)
        filter_row.addWidget(self.cbo_role)
        filter_row.addWidget(self.cbo_status)
        filter_row.addWidget(self.btn_query)
        filter_card.body_layout.addLayout(filter_row)
        root.addWidget(filter_card)

        self.lbl_status = QLabel()
        self.lbl_status.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_status.setWordWrap(True)
        self.lbl_status.hide()
        root.addWidget(self.lbl_status)

        self.tbl_accounts = FittedTable(["Tài khoản", "Họ tên", "Vai trò", "Trạng thái"])
        self.tbl_accounts.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.tbl_accounts.cellClicked.connect(lambda row, _column: self.open_selected_detail(row))
        self.tbl_accounts.itemActivated.connect(lambda item: self.open_selected_detail(item.row()))
        root.addWidget(self.tbl_accounts, 1)
        return page

    @staticmethod
    def _permission_badge(level: str) -> StatusBadge:
        label, variant, explanation = _MATRIX_LEVELS.get(level, _MATRIX_LEVELS["none"])
        badge = StatusBadge(label, variant, variants=_MATRIX_BADGE_STYLES)
        badge.setToolTip(explanation)
        return badge

    def _build_access_matrix(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 12, 0, 0)
        root.setSpacing(10)

        legend_card = SectionCard()
        legend_card.setStyleSheet("")
        legend = QHBoxLayout()
        legend.addWidget(QLabel("Mức quyền"))
        for level in _MATRIX_LEVELS:
            legend.addWidget(self._permission_badge(level))
        legend.addStretch(1)
        legend_card.body_layout.addLayout(legend)
        root.addWidget(legend_card)

        self.lbl_access_status = QLabel()
        self.lbl_access_status.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_access_status.setWordWrap(True)
        self.lbl_access_status.hide()
        root.addWidget(self.lbl_access_status)

        self.tbl_permissions = FittedTable(["Chức năng", *(_ADMIN_ROLE_LABELS[role] for role in _MATRIX_ROLES)])
        self.tbl_permissions.setAccessibleName("Ma trận quyền truy cập")
        self.tbl_permissions.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        for column in range(1, self.tbl_permissions.columnCount()):
            self.tbl_permissions.horizontalHeaderItem(column).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        root.addWidget(self.tbl_permissions, 1)

        scope = QLabel("Quyền theo vai trò được áp dụng cùng trạng thái tài khoản, ca làm việc và phạm vi dữ liệu.")
        scope.setWordWrap(True)
        scope.setObjectName("AdminMuted")
        root.addWidget(scope)
        return page

    def set_access_matrix(self, items: List[Dict[str, Any]], message: str = "") -> None:
        table = self.tbl_permissions
        table.setRowCount(len(items))
        for row, feature in enumerate(items):
            scope = feature.get("scope") or ""
            name = QTableWidgetItem(str(feature.get("label") or "—"))
            name.setToolTip(scope)
            table.setItem(row, 0, name)
            rights = feature.get("rights") or {}
            for column, role in enumerate(_MATRIX_ROLES, 1):
                badge = self._permission_badge(rights.get(role, "none"))
                cell = QWidget()
                layout = QHBoxLayout(cell)
                layout.setContentsMargins(6, 0, 6, 0)
                layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignCenter)
                table.setCellWidget(row, column, cell)
                badge.ensurePolished()
                item = QTableWidgetItem()
                item.setData(Qt.ItemDataRole.AccessibleTextRole, badge.text())
                item.setToolTip(scope)
                item.setSizeHint(QSize(badge.sizeHint().width() + 24, 0))
                table.setItem(row, column, item)
        table.fit_columns()
        self.lbl_access_status.setText(message or "Chưa có dữ liệu quyền truy cập.")
        self.lbl_access_status.setVisible(not items)

    def refresh_data(self) -> None:
        if self.tabs.currentIndex() == 1:
            self.controller.refresh_access_matrix()
        else:
            self.controller.refresh_data()

    def set_accounts(self, items: List[Dict[str, Any]], message: str = "") -> None:
        self._accounts = items
        table = self.tbl_accounts
        table.clearSelection()
        table.setRowCount(len(items))
        for row, account in enumerate(items):
            role = account.get("vai_tro")
            status = account.get("trang_thai")
            label, color = _ACCOUNT_STATUSES.get(status, (status, None))
            fields = (
                account.get("ten_dang_nhap"),
                account.get("ho_ten"),
                _ADMIN_ROLE_LABELS.get(role, role),
                label,
            )
            for column, value in enumerate(fields):
                table.setItem(row, column, QTableWidgetItem(str(value or "—")))
            if color:
                table.item(row, len(fields) - 1).setForeground(QColor(color))
        table.fit_columns()

        self.show_account_status(message or ("Không tìm thấy tài khoản phù hợp." if not items else ""))

    def show_account_status(self, message: str) -> None:
        self.lbl_status.setText(message)
        self.lbl_status.setVisible(bool(message))

    def open_selected_detail(self, row: int) -> None:
        self.controller.open_selected_detail(row)


# ==============================================================================
# 4.3.1 - 4.3.2: ADMIN XEM PHIÊN KẾT NỐI TRÊN RAM
# ==============================================================================
_SESSION_TIME_FORMAT = "HH:mm:ss dd-MM-yy"


def _session_elapsed_seconds(session: Dict[str, Any]) -> int | None:
    seconds = session.get("duration_seconds")
    if not isinstance(seconds, int):
        connected = QDateTime.fromString(str(session.get("connected_at") or ""), Qt.DateFormat.ISODate)
        heartbeat = QDateTime.fromString(str(session.get("last_heartbeat") or ""), Qt.DateFormat.ISODate)
        idle = session.get("idle_seconds")
        if not (connected.isValid() and heartbeat.isValid() and isinstance(idle, int)):
            return None
        seconds = connected.secsTo(heartbeat) + idle
    return max(0, seconds)


def _session_duration(seconds: int) -> str:
    days, seconds = divmod(seconds, 86400)
    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)
    elapsed = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{days} ngày {elapsed}" if days else elapsed


class SessionDetailDialog(QDialog):
    """Dialog 4.3.2: Chi tiết phiên kết nối TCP trên RAM Server."""

    read_only = True

    def __init__(self, session_data: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        apply_resident_emerald_stylesheet(self, _ADMIN_THEME)
        self.setWindowTitle("Chi tiết phiên kết nối")
        self.setWindowIcon(connection_icon())
        self.setMinimumWidth(460)
        self.session_id = session_data.get("session_id")
        self.ended = False
        self._fields = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)
        form = QFormLayout()
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(10)
        for label, key in (
            ("Tài khoản", "ten_dang_nhap"),
            ("Vai trò", "vai_tro"),
            ("IP", "ip_address"),
            ("Giờ kết nối", "connected_at"),
            ("Thời lượng phiên", "duration_seconds"),
            ("Hoạt động gần nhất", "last_heartbeat"),
        ):
            text = QLabel()
            text.setTextFormat(Qt.TextFormat.PlainText)
            text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            form.addRow(label, text)
            self._fields[key] = text
        card = emerald_card("Thông tin kết nối", connection_icon())
        card.body_layout.addLayout(form)
        self._status = QLabel()
        self._status.hide()
        card.body_layout.addWidget(self._status)
        root.addWidget(card)

        btn_close = QPushButton("Đóng")
        set_button_variant(btn_close, "default", "sm")
        btn_close.clicked.connect(self.accept)
        root.addWidget(btn_close, 0, Qt.AlignmentFlag.AlignRight)

        self._elapsed = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._update_duration)
        self.finished.connect(self._timer.stop)
        self.apply_session(session_data)
        self._timer.start()

    def apply_session(self, data: Dict[str, Any]) -> None:
        fields = {
            **data,
            "vai_tro": _ADMIN_ROLE_LABELS.get(data.get("vai_tro"), data.get("vai_tro")),
            "connected_at": _format_log_time(data.get("connected_at"), _SESSION_TIME_FORMAT),
            "last_heartbeat": _format_log_time(data.get("last_heartbeat"), _SESSION_TIME_FORMAT),
        }
        for key, label in self._fields.items():
            if key != "duration_seconds":
                value = fields.get(key)
                label.setText("—" if value in (None, "") else str(value))
        self._duration_seconds = _session_elapsed_seconds(data)
        self._elapsed.start()
        self._update_duration()

    def _update_duration(self) -> None:
        if self._duration_seconds is None:
            self._fields["duration_seconds"].setText("—")
        else:
            duration = self._duration_seconds + self._elapsed.elapsed() // 1000
            self._fields["duration_seconds"].setText(_session_duration(duration))

    def show_ended(self) -> None:
        self.ended = True
        self._timer.stop()
        self._status.setText("Phiên kết nối đã kết thúc.")
        self._status.show()


class AdminSessionsView(QWidget):
    """Giao diện Admin 4.3.1 – 4.3.2: Danh sách phiên kết nối real-time từ RAM Server."""

    read_only = True

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        apply_resident_emerald_stylesheet(self, _ADMIN_THEME)
        self.controller = AdminSessionsController(self, socket_client)
        self._sessions: List[Dict[str, Any]] = []
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)

        filter_card = SectionCard()
        filter_card.setStyleSheet("")
        filters = QHBoxLayout()
        filters.setSpacing(10)
        self.txt_user = QLineEdit()
        self.txt_user.setPlaceholderText("Tìm theo tài khoản")
        self.txt_user.setAccessibleName("Tài khoản")
        self.txt_user.returnPressed.connect(self.refresh_data)

        self.cbo_role = QComboBox()
        self.cbo_role.setAccessibleName("Vai trò")
        self.cbo_role.addItem("Tất cả vai trò", "")
        for role, label in _ADMIN_ROLE_LABELS.items():
            self.cbo_role.addItem(label, role)
        self.cbo_role.currentIndexChanged.connect(self.refresh_data)

        self.btn_query = set_button_variant(QPushButton(), "default", "sm")
        self.btn_query.setIcon(search_icon())
        self.btn_query.setIconSize(QSize(20, 20))
        self.btn_query.setAccessibleName("Tra cứu phiên kết nối")
        self.btn_query.setToolTip("Tra cứu phiên kết nối")
        self.btn_query.clicked.connect(self.refresh_data)

        filters.addWidget(self.txt_user, 1)
        filters.addWidget(self.cbo_role)
        filters.addWidget(self.btn_query)
        filter_card.body_layout.addLayout(filters)
        root.addWidget(filter_card)

        self.lbl_status = QLabel()
        self.lbl_status.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_status.setWordWrap(True)
        self.lbl_status.hide()
        root.addWidget(self.lbl_status)

        self.tbl_sessions = FittedTable(["Tài khoản", "Vai trò", "IP", "Thời gian kết nối"])
        self.tbl_sessions.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.tbl_sessions.cellClicked.connect(lambda row, _column: self.open_selected_session(row))
        self.tbl_sessions.itemActivated.connect(lambda item: self.open_selected_session(item.row()))
        root.addWidget(self.tbl_sessions, 1)

    def refresh_data(self) -> None:
        return self.controller.refresh_data()

    def set_sessions(self, items: List[Dict[str, Any]], message: str = "") -> None:
        self._sessions = items
        table = self.tbl_sessions
        table.clearSelection()
        table.setRowCount(len(items))
        for row, session in enumerate(items):
            role = session.get("vai_tro")
            fields = (
                session.get("ten_dang_nhap"),
                _ADMIN_ROLE_LABELS.get(role, role),
                session.get("ip_address"),
                _format_log_time(session.get("connected_at"), _SESSION_TIME_FORMAT),
            )
            for column, value in enumerate(fields):
                table.setItem(row, column, QTableWidgetItem(str(value or "—")))
        table.fit_columns()

        self.show_session_status(message or ("Không tìm thấy phiên kết nối phù hợp." if not items else ""))

    def show_session_status(self, message: str) -> None:
        self.lbl_status.setText(message)
        self.lbl_status.setVisible(bool(message))

    def open_selected_session(self, row: int) -> None:
        self.controller.open_selected_session(row)


# ==============================================================================
# 4.4.1 - 4.4.3: ADMIN XEM 3 LOẠI NHẬT KÝ HỆ THỐNG (JSONL)
# ==============================================================================
_LOG_TYPES = ("audit", "auth", "error")

_LOG_COLUMNS = (
    ("Thời gian", "timestamp", 135),
    ("Mức độ", "muc_do", 85),
    ("IP", "ip_address", 115),
    ("Tài khoản", "tai_khoan", 106),
    ("Gửi → nhận", "tuyen_gui", 0),
    ("Thao tác", "thao_tac", 127),
    ("Nội dung", "noi_dung", 0),
    ("Kết quả", "ket_qua", 96),
)

_LOG_COLORS = {
    LOG_RESULT_LABELS["thanh_cong"]: _EMERALD,
    LOG_RESULT_LABELS["that_bai"]: _ERROR_TEXT,
    "Thông tin": _MUTED,
    "Cảnh báo": _GOLD_TEXT,
    "Lỗi": _ERROR_TEXT,
}


class AdminLogsView(QWidget):
    """Danh sách nhật ký hệ thống ở chế độ chỉ xem."""

    read_only = True

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        apply_resident_emerald_stylesheet(self, _ADMIN_THEME)
        self.controller = AdminLogsController(self, socket_client)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)

        filter_card = SectionCard()
        filter_card.setStyleSheet("")
        filters = QHBoxLayout()
        filters.setSpacing(10)

        self.cbo_result = QComboBox()
        self.cbo_result.setAccessibleName("Kết quả")
        self.cbo_result.setToolTip("Lọc theo kết quả")
        self.cbo_result.addItem("Tất cả", None)
        for outcome, label in LOG_RESULT_LABELS.items():
            self.cbo_result.addItem(label, outcome)
        self.cbo_result.currentIndexChanged.connect(self.refresh_data)
        filters.addWidget(self.cbo_result)

        self.txt_start_date = QLineEdit()
        self.txt_start_date.setPlaceholderText("Từ ngày (DD-MM-YY)")
        self.txt_end_date = QLineEdit()
        self.txt_end_date.setPlaceholderText("Đến ngày (DD-MM-YY)")
        for field in (self.txt_start_date, self.txt_end_date):
            field.setMinimumWidth(field.fontMetrics().horizontalAdvance(field.placeholderText()) + 26)
        self.txt_keyword = QLineEdit()
        self.txt_keyword.setPlaceholderText("Tìm theo mọi cột")

        self.btn_query = set_button_variant(QPushButton(), "default", "sm")
        self.btn_query.setIcon(search_icon())
        self.btn_query.setIconSize(QSize(20, 20))
        self.btn_query.setAccessibleName("Tra cứu nhật ký")
        self.btn_query.setToolTip("Tra cứu nhật ký")
        self.btn_query.clicked.connect(self.refresh_data)

        for field, label, stretch in (
            (self.txt_start_date, "Từ ngày", 1),
            (self.txt_end_date, "Đến ngày", 1),
            (self.txt_keyword, "Từ khóa", 2),
        ):
            field.setAccessibleName(label)
            field.returnPressed.connect(self.refresh_data)
            filters.addWidget(field, stretch)
        filters.addWidget(self.btn_query)
        filter_card.body_layout.addLayout(filters)
        root.addWidget(filter_card)

        self.lbl_status = QLabel()
        self.lbl_status.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_status.setWordWrap(True)
        self.lbl_status.hide()
        root.addWidget(self.lbl_status)

        table = self.tbl_logs = QTableWidget(0, len(_LOG_COLUMNS))
        table.setHorizontalHeaderLabels([label for label, _, _ in _LOG_COLUMNS])
        style_table(table)
        table.setWordWrap(True)
        table.setTextElideMode(Qt.TextElideMode.ElideNone)
        table.setItemDelegate(WrappedTableTextDelegate(table))
        header = table.horizontalHeader()
        header.setStretchLastSection(False)
        header.setSectionsMovable(False)
        header.setTextElideMode(Qt.TextElideMode.ElideNone)
        stretch_columns = [column for column, (_, _, width) in enumerate(_LOG_COLUMNS) if not width]
        header.setMinimumSectionSize(max(85, *(header.sectionSizeHint(column) for column in stretch_columns)))
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        for column, (_, _, width) in enumerate(_LOG_COLUMNS):
            if width:
                table.setColumnWidth(column, max(width, header.sectionSizeHint(column)))
            else:
                header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table.verticalHeader().setMinimumSectionSize(table.verticalHeader().defaultSectionSize())
        root.addWidget(table, 1)

    def refresh_data(self) -> None:
        self.controller.refresh_data()

    def set_logs(self, items: List[Dict[str, Any]], message: str = "") -> None:
        records = [record for record in items if record.get("log_type") in _LOG_TYPES]
        table = self.tbl_logs
        rows = table.verticalHeader()
        # Khi thay danh sách đang hiện, Qt có thể đo lại toàn bộ chiều cao sau mỗi ô thay đổi.
        table.setUpdatesEnabled(False)
        rows.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        try:
            table.clearSelection()
            table.setRowCount(len(records))
            for row, record in enumerate(records):
                values = log_display_fields(record, record["log_type"])
                for column, (_, key, _) in enumerate(_LOG_COLUMNS):
                    cell = QTableWidgetItem(values[key])
                    if key in ("muc_do", "ket_qua"):
                        color = _LOG_COLORS.get(values[key])
                        if color:
                            cell.setForeground(QColor(color))
                    table.setItem(row, column, cell)
        finally:
            rows.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            table.setUpdatesEnabled(True)

        self.lbl_status.setText(message or "Không tìm thấy bản ghi phù hợp.")
        self.lbl_status.setVisible(not records)


# ==============================================================================
# 4.5 - 4.8: KHUNG BỌC ADMIN READ-ONLY CHO CÁC MÀN HÌNH QUẢN LÝ
# ==============================================================================
class AdminReadOnlyWrapper(QWidget):
    """Khung bọc tái sử dụng các View nghiệp vụ ở chế độ Admin Read-Only (4.5–4.8)."""

    def __init__(
        self,
        title: str,
        child_widget: Optional[QWidget] = None,
        parent: Optional[QWidget] = None,
        *,
        compact: bool = False,
    ) -> None:
        super().__init__(parent)
        apply_resident_emerald_stylesheet(self, _ADMIN_THEME)
        self.child_widget = child_widget

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16 if compact else 18, 20, 16 if compact else 18)
        root.setSpacing(12)

        if not compact:
            root.addWidget(ReadOnlyBanner(self))
            lbl_title = QLabel(title)
            lbl_title.setObjectName("AdminPageHeading")
            root.addWidget(lbl_title)

        if child_widget is not None:
            self._enforce_read_only(child_widget)
            root.addWidget(child_widget, 1)
        else:
            root.addWidget(
                EmptyStateWidget(
                    title="Chưa ghép module giao diện chi tiết",
                    description="Màn hình sẽ tự động hiển thị ở chế độ chỉ xem sau khi ghép nhánh của các thành viên.",
                ),
                1,
            )

    @staticmethod
    def _enforce_read_only(widget: QWidget) -> None:
        """Vô hiệu hóa/ẩn các nút ghi trên widget con để đảm bảo an toàn tuyệt đối cho Admin."""
        if hasattr(widget, "read_only"):
            try:
                setattr(widget, "read_only", True)
            except Exception:
                pass

        for btn in widget.findChildren(QPushButton):
            text = (btn.text() or "").strip().lower()
            obj_name = (btn.objectName() or "").lower()
            if btn.property("is_mutation") is True or "mutation" in obj_name:
                btn.setEnabled(False)
                btn.setVisible(False)
                continue
            if any(kw in text for kw in _MUTATION_KEYWORDS):
                btn.setEnabled(False)
                btn.setVisible(False)
