"""Menu và màn hình chỉ xem của Admin."""

from typing import Dict, Optional

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import QPushButton, QTabWidget, QWidget

from modules.auth_infra_billing.client.views.finance_view import FinanceView
from modules.auth_infra_billing.client.views.hr_view import HRView
from modules.auth_infra_billing.client.views.infra_pricing_view import InfraPricingView
from modules.auth_infra_billing.client.views.profile_view import ProfileView
from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.client.views.admin_views import (
    AdminAccountsView, AdminLogsView, AdminReadOnlyWrapper, AdminSessionsView, AdminSystemOverviewView,
)
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions
from modules.monitoring_notify_stats.client.theme.components import set_button_variant
from modules.monitoring_notify_stats.client.theme.resident_media import (
    approval_icon, calendar_icon, connection_icon, invoice_icon, location_icon, lock_icon, logout_icon,
    notification_icon, overview_icon, parking_icon, payment_icon, people_icon, price_tag_icon, profile_icon,
    statistics_icon, vehicle_icon,
)
from modules.monitoring_notify_stats.client.theme.role_shell import (
    PARKING_MONITOR_THEME, RolePortalWindow, apply_resident_emerald_stylesheet,
)
from modules.monitoring_notify_stats.client.views.stats_history_view import (
    ManagerHistoryView, ManagerMonitorView, ManagerNotifyView, ManagerStatsView,
)
from modules.vehicle_slots.client.views.vehicle_approval_view import VehicleApprovalView


def _tabs(*pages):
    tabs = QTabWidget()
    for title, widget in pages:
        tabs.addTab(widget, title)
    return tabs


def build_admin_pages(socket_client, extra_views=None):
    views = extra_views or {}
    parking = views.get("4.8_parking_ro")
    if parking is None:
        parking = _tabs(
            ("Sơ đồ bãi xe", ManagerMonitorView(socket_client, read_only=True)),
            ("Khu vực", InfraPricingView(socket_client, read_only=True, section="zones")),
            ("Vị trí đỗ", InfraPricingView(socket_client, read_only=True, section="slots")),
            ("Lịch sử vào/ra", ManagerHistoryView(socket_client, read_only=True)),
        )
        parking.setObjectName("ManagerMonitorTabs")
        parking.setIconSize(QSize(18, 18))
        for index, icon in enumerate((parking_icon, location_icon, vehicle_icon, calendar_icon)):
            parking.setTabIcon(index, icon())
        apply_resident_emerald_stylesheet(parking, PARKING_MONITOR_THEME)
    finance = views.get("4.7_finance_ro")
    if finance is None:
        finance = _tabs(
            ("Thống kê && doanh thu", ManagerStatsView(socket_client, read_only=True)),
            ("Thanh toán && biên lai", FinanceView(socket_client, read_only=True)),
            ("Bảng giá gửi xe", InfraPricingView(socket_client, read_only=True, section="pricing")),
        )
        finance.setIconSize(QSize(18, 18))
        for index, icon in enumerate((statistics_icon, invoice_icon, price_tag_icon)):
            finance.setTabIcon(index, icon())
    custom_overview = views.get("4.5_dashboard_ro")
    overview = (AdminReadOnlyWrapper("Tổng quan hệ thống", custom_overview) if custom_overview is not None
                else AdminSystemOverviewView(socket_client))
    return [
        ("4.5_dashboard_ro", "Tổng quan hệ thống", overview_icon, overview),
        ("4.4_logs", "Nhật ký hệ thống", invoice_icon, views.get("4.4_logs") or AdminLogsView(socket_client)),
        ("4.3_sessions", "Phiên kết nối", connection_icon, views.get("4.3_sessions") or AdminSessionsView(socket_client)),
        ("4.2_accounts", "Tài khoản & quyền truy cập", lock_icon, views.get("4.2_accounts") or AdminAccountsView(socket_client)),
        ("4.8_parking_ro", "Giám sát bãi xe", parking_icon, AdminReadOnlyWrapper("Giám sát bãi xe", parking, compact=True)),
        ("4.10_requests_ro", "Yêu cầu cư dân", approval_icon, VehicleApprovalView(socket_client, read_only=True)),
        ("4.6_infra_ro", "Cư dân & Nhân sự", people_icon, AdminReadOnlyWrapper(
            "Cư dân & Nhân sự", views.get("4.6_infra_ro") or HRView(socket_client, read_only=True), compact=True,
        )),
        ("4.7_finance_ro", "Thanh toán & doanh thu", payment_icon, AdminReadOnlyWrapper("Thanh toán & doanh thu", finance, compact=True)),
        ("4.9_notify_ro", "Thông báo", notification_icon, ManagerNotifyView(socket_client, read_only=True)),
        ("4.1_profile", "Thông tin cá nhân", profile_icon,
         views.get("4.1_profile") or ProfileView(socket_client, vai_tro=Roles.ADMIN.value)),
    ]


class AdminWindow(RolePortalWindow):
    """Cửa sổ giám sát độc lập của Admin."""

    logout_requested = Signal()

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        extra_read_only_views: Optional[Dict[str, QWidget]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(
            window_title="Smart Parking Đào Tiên — Cổng Admin",
            brand_subtitle="CỔNG ADMIN",
            role_badge_text="Admin chỉ xem",
            parent=parent,
            emerald_sidebar=True,
        )
        self.socket_client = socket_client
        for key, title, icon, widget in build_admin_pages(socket_client, extra_read_only_views):
            self.add_nav_page(key, title.replace("&", "&&"), title, "", widget, icon=icon())

        self.accounts_view = self._pages["4.2_accounts"]
        self.sessions_view = self._pages["4.3_sessions"]
        self.logs_view = self._pages["4.4_logs"]
        self.dashboard_readonly_view = self._pages["4.5_dashboard_ro"]
        self.ro_hr_view = self._pages["4.6_infra_ro"].child_widget
        self.ro_vehicle_approval_view = self._pages["4.10_requests_ro"]
        finance = self._pages["4.7_finance_ro"]
        parking = self._pages["4.8_parking_ro"]
        self.ro_stats_view = finance.findChild(ManagerStatsView)
        self.ro_finance_view = finance.findChild(FinanceView)
        self.ro_infra_pricing_view = finance.findChild(InfraPricingView)
        self.ro_monitor_view = parking.findChild(ManagerMonitorView)
        self.ro_history_view = parking.findChild(ManagerHistoryView)
        self.ro_notify_view = self._pages["4.9_notify_ro"]

        self.btn_logout = set_button_variant(QPushButton("Đăng xuất"), "ghost", "sm")
        self.btn_logout.setObjectName("SidebarLogout")
        self.btn_logout.setIcon(logout_icon())
        self.btn_logout.setIconSize(QSize(18, 18))
        self.btn_logout.clicked.connect(self._logout)
        self._sidebar_layout.addWidget(self.btn_logout)

    def _logout(self) -> None:
        if self.socket_client is not None and self.socket_client.is_connected():
            self.socket_client.call(Actions.AUTH_LOGOUT, {}, timeout=4.0)
        self.logout_requested.emit()
        self.close()

    def load_initial_data(self) -> None:
        for page in self._pages.values():
            target = page.child_widget if isinstance(page, AdminReadOnlyWrapper) else page
            views = [target.widget(i) for i in range(target.count())] if isinstance(target, QTabWidget) else [target]
            for view in views:
                if hasattr(view, "refresh_data"):
                    view.refresh_data()
