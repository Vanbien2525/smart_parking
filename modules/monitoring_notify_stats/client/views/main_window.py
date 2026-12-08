from modules.monitoring_notify_stats.client.controllers.main_window import MainWindowController
from typing import Any, Dict, List, Optional, Tuple
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QMainWindow, QPushButton,
                               QScrollArea, QSizePolicy, QStackedWidget, QTabWidget,
                               QToolButton, QVBoxLayout, QWidget)
from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.client.views.admin_views import AdminReadOnlyWrapper
from modules.monitoring_notify_stats.client.theme.components import EmergencyBanner, RoleBadge, set_button_variant
from modules.monitoring_notify_stats.client.theme.resident_media import logout_icon
from modules.monitoring_notify_stats.client.theme.role_shell import (
    ArrivalPageStack,
    add_emerald_topbar_icon,
    apply_design_stylesheet,
    apply_porcelain_stylesheet,
    apply_staff_stylesheet,
    phone_window_size,
)
from modules.monitoring_notify_stats.client.theme.tokens import Colors, Layout
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions


class MainWindow(QMainWindow):
    """Cửa sổ làm việc trung tâm điều phối 4 vai trò và Push Notification thời gian thực."""

    logout_requested = Signal()
    session_revoked = Signal(str)
    parking_state_pushed = Signal(dict)
    notification_pushed = Signal(str, dict)

    def __init__(
        self,
        session_info: Optional[Dict[str, Any]] = None,
        socket_client: Optional[SocketClient] = None,
        extra_views: Optional[Dict[str, QWidget]] = None,
        parent: Optional[QWidget] = None,
        *, populate_pages, phone_mode: bool = False,
    ) -> None:
        super().__init__(parent)
        self.session_info: Dict[str, Any] = dict(session_info or {})
        self.controller = MainWindowController(self, socket_client)
        self._extra_views: Dict[str, QWidget] = dict(extra_views or {})

        self.vai_tro: str = str(self.session_info.get("vai_tro") or Roles.CU_DAN.value)
        self.setProperty("emeraldShell", self.vai_tro in (
            Roles.QUAN_LY.value, Roles.CU_DAN.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value,
        ))
        self.phone_mode = phone_mode and self.vai_tro == Roles.CU_DAN.value
        user = self.session_info.get("user") or self.session_info
        self.ho_ten: str = str(
            user.get("ho_ten")
            or user.get("ten_dang_nhap")
            or "Người dùng"
        )

        self._sidebar_collapsed = False
        self._unread_count = int(self.session_info.get("unread_notifications") or 0)
        self._nav_buttons: Dict[str, QPushButton | QToolButton] = {}
        self._nav_full_labels: Dict[str, str] = {}
        self._nav_short_labels: Dict[str, str] = {}
        self._group_labels: List[QLabel] = []
        self._pages: Dict[str, QWidget] = {}
        self._page_titles: Dict[str, Tuple[str, str]] = {}
        self._current_group: Optional[str] = None
        self._current_key: Optional[str] = None
        self._handling_revoked = False
        self._initial_data_ready = False
        self._loaded_views: set[QWidget] = set()

        self.setWindowTitle(f"Smart Parking Chung cư Đào Tiên — {self.ho_ten}")
        if self.phone_mode:
            self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, False)
            self.setFixedSize(phone_window_size(self.screen()))
            self.setProperty("residentPhone", True)
        else:
            self.resize(1380, 860)
        apply_design_stylesheet(self)

        self._build_shell()
        populate_pages(self, socket_client)
        if self.vai_tro == Roles.NHAN_VIEN.value:
            self.setProperty("staffShell", True)
            apply_staff_stylesheet(self)
        elif self.vai_tro == Roles.CU_DAN.value:
            apply_porcelain_stylesheet(self)
        self._bind_socket_signals()
        self.controller._sync_connection_indicator()
        self._refresh_unread_badge()

    # --------------------------------------------------------------------------
    # DỰNG KHUNG SHELL (SIDEBAR + TOPBAR + EMERGENCY BANNER + STACKED PAGES)
    # --------------------------------------------------------------------------
    def _build_sidebar(self) -> None:
        self.sidebar = QWidget()
        self.lbl_sidebar_user = None
        if self.phone_mode:
            self.sidebar.setObjectName("ResidentBottomNav")
            self._nav_container = QHBoxLayout(self.sidebar)
            self._nav_container.setContentsMargins(4, 4, 4, 4)
            self._nav_container.setSpacing(2)
            return

        self.sidebar.setObjectName("Sidebar")
        if self.vai_tro in (Roles.QUAN_LY.value, Roles.ADMIN.value):
            self.sidebar.setProperty("emeraldSidebar", True)
        self.sidebar.setFixedWidth(Layout.SIDEBAR_WIDTH)
        sidebar_lay = QVBoxLayout(self.sidebar)
        sidebar_lay.setContentsMargins(0, 14, 0, 14)
        sidebar_lay.setSpacing(6)

        self._sidebar_brand_row = brand_row = QHBoxLayout()
        brand_row.setContentsMargins(14, 2, 12, 8)
        self._sidebar_brand = QWidget()
        brand_col = QVBoxLayout(self._sidebar_brand)
        brand_col.setContentsMargins(0, 0, 0, 0)
        brand_col.setSpacing(2)
        self.lbl_brand = QLabel("SMART PARKING")
        self.lbl_brand.setObjectName("SidebarBrandTitle")
        self.lbl_sub = QLabel("CHUNG CƯ ĐÀO TIÊN")
        self.lbl_sub.setObjectName("SidebarBrandSubtitle")
        brand_col.addWidget(self.lbl_brand)
        brand_col.addWidget(self.lbl_sub)
        brand_row.addWidget(self._sidebar_brand, 1)

        self.btn_collapse = QPushButton("«")
        self.btn_collapse.setObjectName("SidebarCollapseBtn")
        self.btn_collapse.setToolTip("Thu gọn / Mở rộng thanh điều hướng")
        self.btn_collapse.setFixedSize(32, 30)
        self.btn_collapse.clicked.connect(self.toggle_sidebar)
        brand_row.addWidget(self.btn_collapse, alignment=Qt.AlignmentFlag.AlignHCenter)
        sidebar_lay.addLayout(brand_row)

        nav_scroll = QScrollArea()
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        nav_scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        nav_host = QWidget()
        self._nav_container = QVBoxLayout(nav_host)
        self._nav_container.setContentsMargins(0, 0, 0, 0)
        self._nav_container.setSpacing(2)
        self._nav_container.addStretch(1)
        nav_scroll.setWidget(nav_host)
        sidebar_lay.addWidget(nav_scroll, 1)

        if self.vai_tro == Roles.ADMIN.value:
            self.lbl_sidebar_user = QLabel(f"Tài khoản: {self.ho_ten}")
            self.lbl_sidebar_user.setObjectName("SidebarBrandSubtitle")
            self.lbl_sidebar_user.setContentsMargins(16, 6, 16, 0)
            self.lbl_sidebar_user.setWordWrap(True)
            sidebar_lay.addWidget(self.lbl_sidebar_user)

    def _build_shell(self) -> None:
        root_host = QWidget(self)
        root_host.setObjectName("AppWorkspace")
        root_layout = QVBoxLayout(root_host) if self.phone_mode else QHBoxLayout(root_host)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self._build_sidebar()
        if not self.phone_mode:
            root_layout.addWidget(self.sidebar)

        # 2. Cột phải: Topbar + EmergencyBanner + StackedWidget
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)

        self.topbar = QWidget()
        self.topbar.setObjectName("Topbar")
        self.topbar.setFixedHeight(Layout.TOPBAR_HEIGHT)
        topbar_lay = QHBoxLayout(self.topbar)
        topbar_lay.setContentsMargins(12 if self.phone_mode else 20, 6, 12 if self.phone_mode else 20, 6)
        topbar_lay.setSpacing(10)
        self.lbl_topbar_icon = add_emerald_topbar_icon(topbar_lay, compact=self.phone_mode) if self.property("emeraldShell") else None

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.lbl_topbar_title = QLabel("")
        self.lbl_topbar_title.setObjectName("TopbarTitle")
        self.lbl_topbar_title.setTextFormat(Qt.TextFormat.PlainText)
        if self.phone_mode:
            self.lbl_topbar_title.setWordWrap(True)
            self.lbl_topbar_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.lbl_topbar_subtitle = QLabel("")
        self.lbl_topbar_subtitle.setObjectName("TopbarSubtitle")
        title_col.addWidget(self.lbl_topbar_title)
        title_col.addWidget(self.lbl_topbar_subtitle)
        topbar_lay.addLayout(title_col, 1)

        self.role_badge = RoleBadge(self.vai_tro)
        topbar_lay.addWidget(self.role_badge)
        if self.vai_tro == Roles.ADMIN.value:
            self.role_badge.setStyleSheet("")
            self.role_badge.setObjectName("AdminRoleBadge")

        self.lbl_socket_dot = QLabel("●")
        self.lbl_socket_dot.setStyleSheet(f"color: {Colors.WARNING}; font-size: 13px;")
        self.lbl_socket_status = QLabel("Chưa kết nối")
        self.lbl_socket_status.setProperty("class", "MutedText")
        topbar_lay.addWidget(self.lbl_socket_dot)
        topbar_lay.addWidget(self.lbl_socket_status)

        self.btn_bell = QPushButton("Thông báo (0)")
        set_button_variant(self.btn_bell, "default", "sm")
        self.btn_bell.clicked.connect(self._open_notifications_page)
        topbar_lay.addWidget(self.btn_bell)

        self.btn_logout = QPushButton("Đăng xuất")
        set_button_variant(self.btn_logout, "ghost", "sm")
        self.btn_logout.clicked.connect(self.controller._on_logout_clicked)
        for control in (self.lbl_socket_dot, self.lbl_socket_status, self.btn_bell):
            control.hide()
        if self.vai_tro != Roles.ADMIN.value:
            self.role_badge.hide()
        self.btn_logout.setObjectName("SidebarLogout")
        self.btn_logout.setIcon(logout_icon())
        self.btn_logout.setIconSize(QSize(18, 18))
        self.btn_logout.setToolTip("Đăng xuất")
        self.btn_logout.setAccessibleName("Đăng xuất")
        if self.phone_mode:
            topbar_lay.addWidget(self.btn_logout)
        else:
            self.sidebar.layout().addWidget(self.btn_logout)

        right_col.addWidget(self.topbar)

        self.emergency_banner = EmergencyBanner(self)
        self.emergency_banner.acknowledged.connect(self.controller._ack_emergency_by_id)
        right_col.addWidget(self.emergency_banner)

        self.stack = ArrivalPageStack() if self.vai_tro in (Roles.CU_DAN.value, Roles.ADMIN.value) else QStackedWidget()
        right_col.addWidget(self.stack, 1)

        right_host = QWidget()
        right_host.setLayout(right_col)
        root_layout.addWidget(right_host, 1)
        if self.phone_mode:
            root_layout.addWidget(self.sidebar)
        self.setCentralWidget(root_host)

    def toggle_sidebar(self) -> None:
        """Thu gọn (72px) hoặc mở rộng (256px) thanh Sidebar."""
        if self.phone_mode:
            return
        self._sidebar_collapsed = not self._sidebar_collapsed
        width = Layout.SIDEBAR_COLLAPSED_WIDTH if self._sidebar_collapsed else Layout.SIDEBAR_WIDTH
        self.sidebar.setFixedWidth(width)
        self._sidebar_brand.setVisible(not self._sidebar_collapsed)
        self._sidebar_brand_row.setContentsMargins(*(0, 2, 0, 8) if self._sidebar_collapsed else (14, 2, 12, 8))
        if self.lbl_sidebar_user is not None:
            self.lbl_sidebar_user.setVisible(not self._sidebar_collapsed)
        if self.btn_logout.parentWidget() is self.sidebar:
            self.btn_logout.setText("" if self._sidebar_collapsed else self.btn_logout.accessibleName())
        self.btn_collapse.setText("»" if self._sidebar_collapsed else "«")

        for grp in self._group_labels:
            grp.setVisible(not self._sidebar_collapsed)

        for key, btn in self._nav_buttons.items():
            if self._sidebar_collapsed:
                btn.setText(self._nav_short_labels.get(key, key[:3]))
            else:
                btn.setText(self._nav_full_labels.get(key, key))

        if self.property("emeraldShell"):
            self.sidebar.setProperty("collapsed", self._sidebar_collapsed)
            for btn in (*self._nav_buttons.values(), self.btn_logout):
                btn.style().unpolish(btn)
                btn.style().polish(btn)
                btn.update()

    def add_nav_page(
        self,
        key: str,
        nav_label: str,
        page_title: str,
        page_subtitle: str,
        widget: QWidget,
        group_label: Optional[str] = None,
        *,
        icon: Optional[QIcon] = None,
        phone_label: str = "",
        short_label: Optional[str] = None,
    ) -> None:
        """Đăng ký một trang chức năng vào Sidebar và Stack."""
        insert_idx = self._nav_container.count() if self.phone_mode else max(0, self._nav_container.count() - 1)
        if group_label and group_label != self._current_group:
            self._current_group = group_label
            lbl_group = QLabel(group_label)
            lbl_group.setObjectName("SidebarGroupLabel")
            self._nav_container.insertWidget(insert_idx, lbl_group)
            lbl_group.setVisible(not self._sidebar_collapsed)
            self._group_labels.append(lbl_group)
            insert_idx += 1

        if short_label is None:
            short_label = nav_label.split(" ", 1)[0] if " " in nav_label else nav_label[:3]
            if icon is not None:
                short_label = ""
        if self.phone_mode:
            btn = QToolButton()
            btn.setText(phone_label or nav_label)
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            btn.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            btn.setObjectName("ResidentNavTab")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            btn = QPushButton(short_label if self._sidebar_collapsed else nav_label)
        plain_nav_label = nav_label.replace("&&", "&")
        btn.setToolTip(plain_nav_label)
        btn.setAccessibleName(plain_nav_label if self.phone_mode or icon is None else page_title)
        if icon is not None:
            btn.setIcon(icon)
            btn.setIconSize(QSize(18, 18))
            btn.setProperty("hasNavIcon", True)
        btn.setProperty("class", "SidebarNavBtn")
        btn.setProperty("active", "false")
        btn.clicked.connect(lambda _checked=False, k=key: self.select_page(k))
        self._nav_container.insertWidget(insert_idx, btn, 1 if self.phone_mode else 0)

        self._nav_buttons[key] = btn
        self._nav_full_labels[key] = nav_label
        self._nav_short_labels[key] = short_label
        self._pages[key] = widget
        self._page_titles[key] = (page_title, page_subtitle)
        self.stack.addWidget(widget)

        target = widget.child_widget if isinstance(widget, AdminReadOnlyWrapper) else widget
        if isinstance(target, QTabWidget):
            target.currentChanged.connect(lambda _index: self._load_visible_page(key))

        if len(self._pages) == 1:
            self.select_page(key)

    def select_page(self, key: str) -> None:
        """Chuyển màn hình hiển thị và cập nhật tiêu đề Topbar."""
        widget = self._pages.get(key)
        if widget is None:
            return
        if self._current_key and self._current_key != key:
            prev_widget = self._pages.get(self._current_key)
            if prev_widget is not None and hasattr(prev_widget, "stop_camera"):
                try:
                    prev_widget.stop_camera()
                except Exception:
                    pass
        self._current_key = key
        self.stack.setCurrentWidget(widget)
        title, subtitle = self._page_titles.get(key, ("", ""))
        if self.lbl_topbar_icon is not None:
            self.lbl_topbar_icon.setPixmap(self._nav_buttons[key].icon().pixmap(20, 20))
        self.lbl_topbar_title.setText(title)
        self.lbl_topbar_subtitle.setText(subtitle)
        self.lbl_topbar_subtitle.setVisible(bool(subtitle))
        for btn_key, btn in self._nav_buttons.items():
            btn.setProperty("active", "true" if btn_key == key else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        self._load_visible_page(key)

    def get_page(self, key: str) -> Optional[QWidget]:
        return self._pages.get(key)

    def set_page_title(self, key: str, title: str) -> None:
        if key in self._page_titles:
            _, subtitle = self._page_titles[key]
            self._page_titles[key] = (title, subtitle)
            if key == self._current_key:
                self.lbl_topbar_title.setText(title)

    def page_keys(self) -> List[str]:
        return list(self._pages.keys())


    # --------------------------------------------------------------------------
    # KẾT NỐI SOCKET & XỬ LÝ SERVER PUSH REAL-TIME
    # --------------------------------------------------------------------------
    def _bind_socket_signals(self) -> None:
        return self.controller._bind_socket_signals()


    def set_unread_count(self, count: int) -> None:
        self._unread_count = max(0, int(count))
        self._refresh_unread_badge()

    def _refresh_unread_badge(self) -> None:
        self.btn_bell.setText(f"Thông báo ({self._unread_count})")
        if self._unread_count > 0:
            set_button_variant(self.btn_bell, "danger", "sm")
        else:
            set_button_variant(self.btn_bell, "default", "sm")

    def _open_notifications_page(self) -> None:
        target_map = {
            Roles.QUAN_LY.value: "1.10_notify",
            Roles.NHAN_VIEN.value: "2.7_notify",
            Roles.CU_DAN.value: "3.6_notify",
            Roles.ADMIN.value: "4.9_notify_ro",
        }
        key = target_map.get(self.vai_tro)
        if key and key in self._pages:
            self.select_page(key)


    def _refresh_notify_views(self) -> None:
        for key in ("1.10_notify", "2.7_notify", "3.6_notify", "4.9_notify_ro"):
            page = self._pages.get(key)
            if page is not None and hasattr(page, "refresh_data"):
                try:
                    page.refresh_data()
                except Exception:
                    pass

    def _stop_all_cameras(self) -> None:
        for page in self._pages.values():
            if hasattr(page, "stop_camera"):
                try:
                    page.stop_camera()
                except Exception:
                    pass

    def _on_logout_clicked(self) -> None:
        return self.controller._on_logout_clicked()

    def closeEvent(self, event: Any) -> None:
        self._stop_all_cameras()
        super().closeEvent(event)

    def load_initial_data(self) -> None:
        """Nạp trang đang mở. Các trang và tab khác nạp dữ liệu khi được chọn."""
        first_load = not self._initial_data_ready
        self._initial_data_ready = True
        client = self.controller.socket_client
        if first_load and isinstance(client, SocketClient):
            with client.initial_page_load():
                if self._current_key == "2.2_gate_in" and client.is_connected():
                    # Trang mở camera cục bộ. Kiểm tra TCP một lần khi vào trang.
                    client.call(Actions.PING, timeout=3.0)
                self._load_visible_page(self._current_key)
        else:
            self._load_visible_page(self._current_key)

    def invalidate_pages(self, keys) -> None:
        """Tải lại trang đang xem, đánh dấu các trang khác để tải khi được mở."""
        for key in keys:
            page = self._pages.get(key)
            target = page.child_widget if isinstance(page, AdminReadOnlyWrapper) else page
            if isinstance(target, QTabWidget):
                for index in range(target.count()):
                    self._loaded_views.discard(target.widget(index))
            else:
                self._loaded_views.discard(target)
        if self._current_key in keys:
            self._load_visible_page(self._current_key)

    def _load_visible_page(self, key: Optional[str]) -> None:
        if not self._initial_data_ready or key != self._current_key:
            return
        page = self.stack.currentWidget()
        target = page.child_widget if isinstance(page, AdminReadOnlyWrapper) else page
        if isinstance(target, QTabWidget):
            target = target.currentWidget()
        if hasattr(target, "refresh_data") and (target not in self._loaded_views or self.vai_tro == Roles.CU_DAN.value):
            try:
                target.refresh_data()
            except Exception:
                return
            self._loaded_views.add(target)
