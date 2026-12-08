"""Cửa sổ giao diện độc lập cho Quản lý chung cư (phân tách khỏi giao diện Admin)."""

from typing import Dict, Optional

from PySide6.QtWidgets import QWidget

from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.client.views.dashboard_view import DashboardView
from modules.auth_infra_billing.client.views.finance_view import FinanceView
from modules.auth_infra_billing.client.views.hr_view import HRView
from modules.auth_infra_billing.client.views.infra_pricing_view import InfraPricingView
from modules.auth_infra_billing.client.views.profile_view import ProfileView
from modules.core_network.shared.constants import Roles
from modules.monitoring_notify_stats.client.views.stats_history_view import (
    ManagerMonitorView,
    ManagerNotifyView,
    ManagerStatsView,
)
from modules.vehicle_slots.client.views.vehicle_approval_view import VehicleApprovalView
from modules.monitoring_notify_stats.client.theme.resident_media import (
    approval_icon, notification_icon, overview_icon, parking_icon, payment_icon, people_icon, price_tag_icon,
    profile_icon, statistics_icon,
)
from modules.monitoring_notify_stats.client.theme.role_shell import RolePortalWindow

_MANAGER_PAGES = (
    ("1.4_slots", "Duyệt yêu cầu", "Danh sách yêu cầu", approval_icon),
    ("1.6_monitor", "Giám sát bãi xe", "Giám sát bãi xe", parking_icon),
    ("1.3_staff_resident", "Cư dân & Nhân sự", "Cư dân & Nhân sự", people_icon),
    ("1.7_billing", "Theo dõi thanh toán", "Theo dõi thanh toán", payment_icon),
    ("1.5_pricing", "Bảng giá gửi xe", "Bảng giá gửi xe", price_tag_icon),
    ("1.8_stats", "Thống kê & doanh thu", "Thống kê & doanh thu", statistics_icon),
    ("1.10_notify", "Thông báo", "Thông báo", notification_icon),
    ("1.2_profile", "Thông tin cá nhân", "Thông tin cá nhân", profile_icon),
)


class ManagerWindow(RolePortalWindow):
    """Cửa sổ làm việc riêng của Quản lý chung cư (chỉ chứa nhóm màn hình 1.x)."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        extra_views: Optional[Dict[str, QWidget]] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(
            window_title="Smart Parking Đào Tiên — Cổng Quản Lý Chung Cư",
            brand_subtitle="CHUNG CƯ ĐÀO TIÊN",
            role_badge_text="",
            parent=parent,
            emerald_sidebar=True,
        )
        self.socket_client = socket_client
        self.dashboard_view = DashboardView(socket_client=socket_client, read_only=False)
        self.add_nav_page(
            key="1.1_dashboard",
            nav_label="Tổng quan",
            page_title="Tổng quan",
            page_subtitle="",
            widget=self.dashboard_view,
            icon=overview_icon(),
        )

        custom_views = dict(extra_views or {})
        self.hr_view = custom_views.get("1.3_staff_resident") or HRView(
            socket_client=socket_client, read_only=False
        )
        self.vehicle_approval_view = custom_views.get("1.4_slots") or VehicleApprovalView(
            socket_client=socket_client
        )

        def open_approvals() -> None:
            if isinstance(self.vehicle_approval_view, VehicleApprovalView):
                self.vehicle_approval_view.show_pending_requests()
            self.select_page("1.4_slots")

        self.dashboard_view.approval_requested.connect(open_approvals)
        self.pricing_view = custom_views.get("1.5_pricing") or InfraPricingView(
            socket_client=socket_client, section="pricing"
        )
        self.finance_view = custom_views.get("1.7_billing") or FinanceView(
            socket_client=socket_client, read_only=False
        )
        self.monitor_view = custom_views.get("1.6_monitor") or ManagerMonitorView(
            socket_client=socket_client, history_view=custom_views.get("1.9_history")
        )
        self.history_view = getattr(self.monitor_view, "history_view", None)
        self.stats_view = custom_views.get("1.8_stats") or ManagerStatsView(
            socket_client=socket_client, read_only=False
        )
        self.notify_view = custom_views.get("1.10_notify") or ManagerNotifyView(
            socket_client=socket_client, read_only=False
        )
        self.profile_view = custom_views.get("1.2_profile") or ProfileView(
            socket_client=socket_client, vai_tro=Roles.QUAN_LY.value
        )
        custom_views.update({
            "1.3_staff_resident": self.hr_view,
            "1.4_slots": self.vehicle_approval_view,
            "1.5_pricing": self.pricing_view,
            "1.6_monitor": self.monitor_view,
            "1.7_billing": self.finance_view,
            "1.8_stats": self.stats_view,
            "1.10_notify": self.notify_view,
            "1.2_profile": self.profile_view,
        })

        for key, label, title, icon_factory in _MANAGER_PAGES:
            self.add_nav_page(
                key=key,
                nav_label=label.replace("&", "&&"),
                page_title=title,
                page_subtitle="",
                widget=custom_views[key],
                icon=icon_factory(),
            )

    def load_initial_data(self) -> None:
        """Nạp dữ liệu Dashboard & nghiệp vụ Quản lý qua TCP Socket."""
        self.dashboard_view.refresh_data()
        for view in (
            self.hr_view,
            self.vehicle_approval_view,
            self.pricing_view,
            self.monitor_view,
            self.finance_view,
            self.stats_view,
            self.notify_view,
            self.profile_view,
        ):
            if hasattr(view, "refresh_data"):
                view.refresh_data()
