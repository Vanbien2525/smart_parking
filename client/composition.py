from typing import Any, Optional
from client.admin_window import build_admin_pages
from modules.core_network.client.network.socket_client import SocketClient
from modules.auth_infra_billing.client.views.profile_view import ProfileView
from modules.auth_infra_billing.client.views.cash_collection_view import CashCollectionView
from modules.core_network.client.views.dashboard_view import DashboardView
from modules.auth_infra_billing.client.views.finance_view import FinanceView
from modules.auth_infra_billing.client.views.hr_view import HRView
from modules.auth_infra_billing.client.views.infra_pricing_view import InfraPricingView
from modules.monitoring_notify_stats.client.views.stats_history_view import (
    ManagerMonitorView,
    ManagerNotifyView,
    ManagerStatsView,
)
from modules.vehicle_slots.client.views.vehicle_approval_view import VehicleApprovalView
from modules.auth_infra_billing.client.views.bills_payment_view import BillsPaymentView
from modules.monitoring_notify_stats.client.theme.resident_media import (
    approval_icon, gate_icon, invoice_icon, location_icon, notification_icon, overview_icon, parking_icon, payment_icon, people_icon, price_tag_icon, profile_icon,
    search_icon, shift_icon, statistics_icon, vehicle_icon,
)
from modules.monitoring_notify_stats.client.views.resident_overview import ResidentOverview
from modules.monitoring_notify_stats.client.views.resident_notify_view import ResidentNotifyView
from modules.vehicle_slots.client.views.vehicle_lookup_view import VehicleLookupView
from modules.vehicle_slots.client.views.vehicle_view import ResidentVehicleView
from modules.gate_ai_ocr.client.views.gate_in_view import GateInView
from modules.gate_ai_ocr.client.views.gate_out_view import GateOutView
from modules.gate_ai_ocr.client.views.shift_revenue_view import ShiftRevenueView
from modules.gate_ai_ocr.client.views.staff_lookup_view import StaffLookupView
from modules.monitoring_notify_stats.client.views.staff_monitor_notify_view import StaffMonitorView
from modules.core_network.shared.constants import Roles
from modules.monitoring_notify_stats.client.views.main_window import MainWindow


def _populate_role_pages(window: MainWindow, socket_client: Optional[SocketClient]) -> None:
    if window.vai_tro == Roles.QUAN_LY.value:
        _populate_manager_pages(window, socket_client)
    elif window.vai_tro == Roles.NHAN_VIEN.value:
        _populate_staff_pages(window, socket_client)
    elif window.vai_tro == Roles.ADMIN.value:
        _populate_admin_pages(window, socket_client)
    else:
        _populate_resident_pages(window, socket_client)


def _make_profile_view(window: MainWindow, socket_client: Optional[SocketClient]) -> ProfileView:
    view = ProfileView(socket_client=socket_client, vai_tro=window.vai_tro, phone_mode=window.phone_mode)
    view.logout_requested.connect(window.logout_requested)
    profile = window.session_info.get("user")
    if profile:
        view.apply_profile(profile)
        has_slot_counts = all(
            profile.get(field) is not None
            for field in ("so_cho_oto_mac_dinh", "so_cho_oto_mua_them")
        )
        if not profile.get("ma_can_ho") or has_slot_counts:
            window._loaded_views.add(view)
    return view


def _populate_manager_pages(window: MainWindow, socket_client: Optional[SocketClient]) -> None:
    ex = window._extra_views
    approvals = ex.get("1.4_slots") or VehicleApprovalView(socket_client=socket_client)

    dashboard = ex.get("1.1_dashboard") or DashboardView(socket_client=socket_client, read_only=False)
    if isinstance(dashboard, DashboardView):
        def open_approvals() -> None:
            if isinstance(approvals, VehicleApprovalView):
                approvals.show_pending_requests()
            window.select_page("1.4_slots")

        dashboard.approval_requested.connect(open_approvals)

    specs = [
        ("1.1_dashboard", "Tổng quan", "Tổng quan", overview_icon, dashboard),
        ("1.4_slots", "Duyệt yêu cầu", "Danh sách yêu cầu", approval_icon, approvals),
        ("1.6_monitor", "Giám sát bãi xe", "Giám sát bãi xe", parking_icon,
         ex.get("1.6_monitor") or ManagerMonitorView(socket_client=socket_client, history_view=ex.get("1.9_history"))),
        ("1.3_staff_resident", "Cư dân & Nhân sự", "Cư dân & Nhân sự", people_icon,
         ex.get("1.3_staff_resident") or HRView(socket_client=socket_client, read_only=False)),
        ("1.7_billing", "Theo dõi thanh toán", "Theo dõi thanh toán", payment_icon,
         ex.get("1.7_billing") or FinanceView(socket_client=socket_client, read_only=False)),
        ("1.5_pricing", "Bảng giá gửi xe", "Bảng giá gửi xe", price_tag_icon,
         ex.get("1.5_pricing") or InfraPricingView(socket_client=socket_client, section="pricing")),
        ("1.8_stats", "Thống kê & doanh thu", "Thống kê & doanh thu", statistics_icon,
         ex.get("1.8_stats") or ManagerStatsView(socket_client=socket_client, read_only=False)),
        ("1.10_notify", "Thông báo", "Thông báo", notification_icon,
         ex.get("1.10_notify") or ManagerNotifyView(socket_client=socket_client, read_only=False)),
        ("1.2_profile", "Thông tin cá nhân", "Thông tin cá nhân", profile_icon,
         ex.get("1.2_profile") or _make_profile_view(window, socket_client)),
    ]
    for key, nav, title, icon_factory, widget in specs:
        window.add_nav_page(key, nav.replace("&", "&&"), title, "", widget, icon=icon_factory())


def _populate_staff_pages(window: MainWindow, socket_client: Optional[SocketClient]) -> None:
    ex = window._extra_views
    staff_notify_view = ex.get("2.7_notify") or ResidentNotifyView(socket_client=socket_client, staff_mode=True)
    if hasattr(staff_notify_view, "unread_count_changed"):
        staff_notify_view.unread_count_changed.connect(window.set_unread_count)
    gate_in_view = ex.get("2.2_gate_in") or GateInView(socket_client=socket_client)
    gate_out_view = ex.get("2.3_gate_out") or GateOutView(socket_client=socket_client)
    shift_revenue_view = ex.get("2.4_shift_revenue") or ShiftRevenueView(socket_client=socket_client)
    staff_lookup_view = ex.get("2.5_lookup") or StaffLookupView(socket_client=socket_client)
    staff_monitor_view = ex.get("2.6_monitor") or StaffMonitorView(socket_client=socket_client)

    def _sync_staff_views(_data: Any = None) -> None:
        for target_view in (shift_revenue_view, staff_lookup_view, staff_monitor_view):
            if hasattr(target_view, "refresh_data"):
                try:
                    target_view.refresh_data()
                except Exception:
                    pass

    if hasattr(gate_in_view, "gate_entry_completed"):
        gate_in_view.gate_entry_completed.connect(_sync_staff_views)
    if hasattr(gate_out_view, "gate_exit_completed"):
        gate_out_view.gate_exit_completed.connect(_sync_staff_views)

    specs = [
        ("2.2_gate_in", "Kiểm soát xe vào", gate_in_view),
        ("2.3_gate_out", "Kiểm soát xe ra", gate_out_view),
        ("2.5_lookup", "Tra cứu xe", staff_lookup_view),
        ("2.6_monitor", "Giám sát bãi xe", staff_monitor_view),
        ("2.4_shift_revenue", "Quản lý ca & doanh thu", shift_revenue_view),
        ("2.8_resident_cash", "Thu tiền mặt cư dân", ex.get("2.8_resident_cash") or CashCollectionView(socket_client)),
        ("2.7_notify", "Thông báo", staff_notify_view),
        ("2.1_profile", "Thông tin cá nhân", ex.get("2.1_profile") or _make_profile_view(window, socket_client)),
    ]
    nav_icons = {
        "2.2_gate_in": gate_icon(), "2.3_gate_out": gate_icon(outgoing=True),
        "2.5_lookup": search_icon(), "2.6_monitor": parking_icon(),
        "2.4_shift_revenue": shift_icon(), "2.8_resident_cash": invoice_icon(), "2.7_notify": notification_icon(),
        "2.1_profile": profile_icon(),
    }
    for key, title, widget in specs:
        window.add_nav_page(key, title.replace("&", "&&"), title, "", widget, icon=nav_icons.get(key))


def _populate_resident_pages(window: MainWindow, socket_client: Optional[SocketClient]) -> None:
    ex = window._extra_views
    phone = window.phone_mode
    overview = ex.get("resident_overview") or ResidentOverview(window, socket_client)
    inbox = ex.get("3.6_notify") or ResidentNotifyView(socket_client=socket_client, phone_mode=phone)
    if hasattr(inbox, "unread_count_changed"):
        inbox.unread_count_changed.connect(window.set_unread_count)
    if hasattr(inbox, "inbox_changed") and hasattr(overview, "set_notices"):
        inbox.inbox_changed.connect(overview.set_notices)
    specs = [
        ("resident_overview", "Tổng quan", "Tổng quan", overview_icon, overview),
        ("3.1_profile", "Thông tin cá nhân", "Hồ sơ", profile_icon, ex.get("3.1_profile") or _make_profile_view(window, socket_client)),
        ("3.2_my_vehicles", "Phương tiện & chỗ đỗ", "Xe & chỗ", vehicle_icon,
         ex.get("3.2_my_vehicles") or ResidentVehicleView(socket_client, phone_mode=phone)),
        ("3.4_track_vehicle", "Định vị xe", "Định vị", location_icon,
         ex.get("3.4_track_vehicle") or VehicleLookupView(socket_client, phone_mode=phone)),
        ("3.5_bills", "Hóa đơn", "Hóa đơn", invoice_icon,
         ex.get("3.5_bills") or BillsPaymentView(socket_client, phone_mode=phone)),
        ("3.6_notify", "Thông báo", "Thông báo", notification_icon, inbox),
    ]
    for key, title, short_title, icon, page in specs:
        page_title = f"Xin chào, {window.ho_ten}" if key == "resident_overview" else title
        window.add_nav_page(key, title.replace("&", "&&"), page_title, "", page, icon=icon(),
                            phone_label=short_title.replace("&", "&&"))


def _populate_admin_pages(window: MainWindow, socket_client: Optional[SocketClient]) -> None:
    views = dict(window._extra_views)
    if "4.1_profile" not in views:
        views["4.1_profile"] = _make_profile_view(window, socket_client)
    for key, title, icon, widget in build_admin_pages(socket_client, views):
        window.add_nav_page(key, title.replace("&", "&&"), title, "", widget, icon=icon())

def create_main_window(session_info=None, socket_client=None, extra_views=None, parent=None, *, phone_mode=False) -> MainWindow:
    return MainWindow(session_info, socket_client, extra_views, parent,
                      populate_pages=_populate_role_pages, phone_mode=phone_mode)
