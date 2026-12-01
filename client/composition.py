from typing import Any, Optional
from PySide6.QtWidgets import QTabWidget
from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.client.views.admin_views import (
    AdminAccountsView,
    AdminLogsView,
    AdminReadOnlyWrapper,
    AdminSessionsView,
)
from modules.auth_infra_billing.client.views.profile_view import ProfileView
from modules.core_network.client.views.dashboard_view import DashboardView
from modules.auth_infra_billing.client.views.finance_view import FinanceView
from modules.auth_infra_billing.client.views.hr_view import HRView
from modules.auth_infra_billing.client.views.infra_pricing_view import InfraPricingView
from modules.monitoring_notify_stats.client.views.stats_history_view import (
    ManagerHistoryView,
    ManagerMonitorView,
    ManagerNotifyView,
    ManagerStatsView,
)
from modules.vehicle_slots.client.views.vehicle_approval_view import VehicleApprovalView
from modules.auth_infra_billing.client.views.bills_payment_view import BillsPaymentView
from modules.vehicle_slots.client.views.extra_slot_view import ExtraSlotView
from modules.monitoring_notify_stats.client.views.resident_notify_view import ResidentNotifyView
from modules.vehicle_slots.client.views.vehicle_lookup_view import VehicleLookupView
from modules.vehicle_slots.client.views.vehicle_view import ResidentVehicleView
from modules.gate_ai_ocr.client.views.gate_in_view import GateInView
from modules.gate_ai_ocr.client.views.gate_out_view import GateOutView
from modules.gate_ai_ocr.client.views.shift_revenue_view import ShiftRevenueView
from modules.gate_ai_ocr.client.views.staff_lookup_view import StaffLookupView
from modules.monitoring_notify_stats.client.views.staff_monitor_notify_view import (
    StaffMonitorView,
    StaffNotifyInboxView,
)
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
    view = ProfileView(socket_client=socket_client, vai_tro=window.vai_tro)
    view.logout_requested.connect(window._on_logout_clicked)
    return view


def _populate_manager_pages(window: MainWindow, socket_client: Optional[SocketClient]) -> None:
    ex = window._extra_views
    finance_ro = ex.get("4.7_finance_ro")
    if finance_ro is None:
        fin_tabs = QTabWidget()
        fin_tabs.addTab(ManagerStatsView(socket_client=socket_client, read_only=True), "4.7.1–4.7.3 Thống kê & Doanh thu")
        fin_tabs.addTab(FinanceView(socket_client=socket_client, read_only=True), "4.7.4 Thu phí & Công nợ")
        finance_ro = fin_tabs

    parking_ro = ex.get("4.8_parking_ro")
    if parking_ro is None:
        park_tabs = QTabWidget()
        park_tabs.addTab(ManagerMonitorView(socket_client=socket_client, read_only=True), "4.8.1–4.8.2 Giám sát bãi 2D/3D")
        park_tabs.addTab(ManagerHistoryView(socket_client=socket_client, read_only=True), "4.8.3 Lịch sử xe vào/ra")
        parking_ro = park_tabs

    slots_manager_widget = ex.get("1.4_slots")
    if slots_manager_widget is None:
        slots_tabs = QTabWidget()
        slots_tabs.addTab(
            VehicleApprovalView(socket_client=socket_client, read_only=False),
            "1.4.1–4, 1.4.15–19 Duyệt xe & Mua thêm chỗ",
        )
        slots_tabs.addTab(
            InfraPricingView(socket_client=socket_client, read_only=False, initial_tab=0),
            "1.4.5–14 Khu vực & Ô đỗ",
        )
        slots_manager_widget = slots_tabs

    specs = [
        ("1.1_dashboard", "1.1 Dashboard tổng quan", "Dashboard Quản lý chung cư (1.1)",
         "Tổng quan yêu cầu chờ duyệt, sức chứa, doanh thu và cảnh báo",
         ex.get("1.1_dashboard") or DashboardView(socket_client=socket_client, read_only=False),
         "VẬN HÀNH & TỔNG QUAN"),
        ("1.2_profile", "1.2 Hồ sơ & Mật khẩu", "Tài khoản Quản lý (1.2)",
         "Cập nhật thông tin cá nhân và đổi mật khẩu bảo mật",
         ex.get("1.2_profile") or _make_profile_view(window, socket_client),
         "VẬN HÀNH & TỔNG QUAN"),
        ("1.3_staff_resident", "1.3 Cư dân & Nhân sự", "Quản lý Cư dân & Nhân sự (1.3)",
         "Tạo, tìm kiếm, chỉnh sửa và khóa/mở khóa tài khoản",
         ex.get("1.3_staff_resident") or HRView(socket_client=socket_client, read_only=False),
         "NGHIỆP VỤ QUẢN LÝ"),
        ("1.4_slots", "1.4 Duyệt xe & Vị trí", "Duyệt xe, Khu vực & Vị trí đỗ (1.4)",
         "Duyệt đăng ký xe, mua thêm chỗ, thu hồi chỗ và quản lý khu vực/ô đỗ",
         slots_manager_widget,
         "NGHIỆP VỤ QUẢN LÝ"),
        ("1.5_pricing", "1.5 Bảng giá gửi xe", "Cấu hình Bảng giá gửi xe (1.5)",
         "Thiết lập đơn giá tháng và vãng lai cho Ô tô / Xe máy",
         ex.get("1.5_pricing") or InfraPricingView(socket_client=socket_client, read_only=False, initial_tab=2),
         "NGHIỆP VỤ QUẢN LÝ"),
        ("1.6_monitor", "1.6 Giám sát bãi 2D/3D", "Giám sát Bãi xe 2D & Sa bàn 3D (1.6)",
         "Theo dõi xe đang gửi, chỗ trống và tương tác sơ đồ 2D/3D",
         ex.get("1.6_monitor") or ManagerMonitorView(socket_client=socket_client, read_only=False),
         "GIÁM SÁT & THỐNG KÊ"),
        ("1.7_billing", "1.7 Theo dõi thu phí", "Theo dõi Thu phí & Công nợ (1.7)",
         "Phát hành hóa đơn tháng, đối soát phải thu và đã thu",
         ex.get("1.7_billing") or FinanceView(socket_client=socket_client, read_only=False),
         "GIÁM SÁT & THỐNG KÊ"),
        ("1.8_stats", "1.8 Thống kê & Doanh thu", "Thống kê Biểu đồ & Doanh thu (1.8)",
         "Phân tích lượt xe vào/ra, cư dân vs vãng lai và doanh thu",
         ex.get("1.8_stats") or ManagerStatsView(socket_client=socket_client, read_only=False),
         "GIÁM SÁT & THỐNG KÊ"),
        ("1.9_history", "1.9 Lịch sử vào / ra", "Tra cứu Lịch sử Xe Vào / Ra (1.9)",
         "Đối chiếu ảnh cổng vào/ra và lịch sử lượt gửi",
         ex.get("1.9_history") or ManagerHistoryView(socket_client=socket_client, read_only=False),
         "GIÁM SÁT & THỐNG KÊ"),
        ("1.10_notify", "1.10 Thông báo chung cư", "Phát Thông báo & Cảnh báo Khẩn (1.10)",
         "Soạn nháp, phát thông báo Push real-time và thử gửi lại",
         ex.get("1.10_notify") or ManagerNotifyView(socket_client=socket_client, read_only=False),
         "THÔNG BÁO KHẨN CẤP"),
    ]
    for key, nav, title, sub, widget, grp in specs:
        window.add_nav_page(key, nav, title, sub, widget, group_label=grp)


def _populate_staff_pages(window: MainWindow, socket_client: Optional[SocketClient]) -> None:
    ex = window._extra_views
    staff_notify_view = ex.get("2.7_notify") or StaffNotifyInboxView(socket_client=socket_client)
    if hasattr(staff_notify_view, "unread_count_changed"):
        staff_notify_view.unread_count_changed.connect(window.set_unread_count)
    finance_ro = ex.get("4.7_finance_ro")
    if finance_ro is None:
        fin_tabs = QTabWidget()
        fin_tabs.addTab(ManagerStatsView(socket_client=socket_client, read_only=True), "4.7.1–4.7.3 Thống kê & Doanh thu")
        fin_tabs.addTab(FinanceView(socket_client=socket_client, read_only=True), "4.7.4 Thu phí & Công nợ")
        finance_ro = fin_tabs

    parking_ro = ex.get("4.8_parking_ro")
    if parking_ro is None:
        park_tabs = QTabWidget()
        park_tabs.addTab(ManagerMonitorView(socket_client=socket_client, read_only=True), "4.8.1–4.8.2 Giám sát bãi 2D/3D")
        park_tabs.addTab(ManagerHistoryView(socket_client=socket_client, read_only=True), "4.8.3 Lịch sử xe vào/ra")
        parking_ro = park_tabs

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
        ("2.1_profile", "2.1 Hồ sơ & Mật khẩu", "Tài khoản Nhân viên (2.1)",
         "Xem thông tin nhân viên trực bãi và đổi mật khẩu",
         ex.get("2.1_profile") or _make_profile_view(window, socket_client),
         "TÀI KHOẢN & CA TRỰC"),
        ("2.2_gate_in", "2.2 Kiểm soát Xe vào", "Cổng Vào Ticketless & OCR (2.2)",
         "Quét biển số tự động và ghi nhận xe vào bãi",
         gate_in_view,
         "KIỂM SOÁT CỔNG"),
        ("2.3_gate_out", "2.3 Kiểm soát Xe ra", "Cổng Ra & Tính phí Vãng lai (2.3)",
         "Đối chiếu biển số ra và thu phí khách vãng lai",
         gate_out_view,
         "KIỂM SOÁT CỔNG"),
        ("2.4_shift_revenue", "2.4 Tiền thu ca trực", "Đối chiếu Tiền thu Ca trực (2.4)",
         "Tổng hợp lượt xe và doanh thu tiền mặt / QR trong ca",
         shift_revenue_view,
         "KIỂM SOÁT CỔNG"),
        ("2.5_lookup", "2.5 Tra cứu xe bãi", "Tra cứu Phương tiện (2.5)",
         "Tìm xe đang gửi theo biển số, vị trí đỗ và ảnh cổng vào/ra",
         staff_lookup_view,
         "GIÁM SÁT & THÔNG BÁO"),
        ("2.6_monitor", "2.6 Giám sát bãi 2D/3D", "Giám sát Bãi xe 2D/3D (2.6)",
         "Theo dõi chỗ trống và trạng thái các ô đỗ theo thời gian thực",
         staff_monitor_view,
         "GIÁM SÁT & THÔNG BÁO"),
        ("2.7_notify", "2.7 Thông báo khẩn cấp", "Hộp thư Thông báo Nhân viên (2.7)",
         "Nhận cảnh báo khẩn cấp, đọc chi tiết và xác nhận tiếp nhận",
         staff_notify_view,
         "GIÁM SÁT & THÔNG BÁO"),
    ]
    for key, nav, title, sub, widget, grp in specs:
        window.add_nav_page(key, nav, title, sub, widget, group_label=grp)


def _populate_resident_pages(window: MainWindow, socket_client: Optional[SocketClient]) -> None:
    ex = window._extra_views
    res_notify_view = ex.get("3.6_notify") or ResidentNotifyView(socket_client=socket_client)
    if hasattr(res_notify_view, "unread_count_changed"):
        res_notify_view.unread_count_changed.connect(window.set_unread_count)

    specs = [
        ("3.1_profile", "3.1 Hồ sơ & Mật khẩu", "Hồ sơ Cư dân & Căn hộ (3.1)",
         "Quản lý thông tin liên hệ và bảo mật tài khoản",
         ex.get("3.1_profile") or _make_profile_view(window, socket_client),
         "CĂN HỘ & TÀI KHOẢN"),
        ("3.2_my_vehicles", "3.2 Xe của tôi", "Đăng ký & Quản lý Phương tiện (3.2)",
         "Đăng ký xe mới kèm ảnh cà-vẹt và theo dõi duyệt",
         ex.get("3.2_my_vehicles") or ResidentVehicleView(socket_client=socket_client),
         "PHƯƠNG TIỆN & CHỖ ĐỖ"),
        ("3.3_buy_slots", "3.3 Mua thêm chỗ ô tô", "Yêu cầu Mua thêm Chỗ đỗ Ô tô (3.3)",
         "Gửi yêu cầu mua thêm chỗ đỗ và theo dõi chỗ được cấp",
         ex.get("3.3_buy_slots") or ExtraSlotView(socket_client=socket_client),
         "PHƯƠNG TIỆN & CHỖ ĐỖ"),
        ("3.4_track_vehicle", "3.4 Tra cứu & Định vị xe", "Tra cứu & Định vị Xe đang gửi (3.4)",
         "Xem xe đang ở trong bãi, vị trí đỗ 2D/3D và lịch sử gửi",
         ex.get("3.4_track_vehicle") or VehicleLookupView(socket_client=socket_client),
         "PHƯƠNG TIỆN & CHỖ ĐỖ"),
        ("3.5_bills", "3.5 Hóa đơn & Thanh toán", "Hóa đơn Tháng & Thanh toán QR (3.5)",
         "Xem hóa đơn hàng tháng, thanh toán QR hoặc xem biên nhận",
         ex.get("3.5_bills") or BillsPaymentView(socket_client=socket_client),
         "TÀI CHÍNH & THÔNG BÁO"),
        ("3.6_notify", "3.6 Hộp thư thông báo", "Thông báo từ Ban Quản Lý (3.6)",
         "Nhận cảnh báo khẩn cấp, kết quả duyệt hồ sơ và đánh dấu đã đọc",
         res_notify_view,
         "TÀI CHÍNH & THÔNG BÁO"),
    ]
    for key, nav, title, sub, widget, grp in specs:
        window.add_nav_page(key, nav, title, sub, widget, group_label=grp)


def _populate_admin_pages(window: MainWindow, socket_client: Optional[SocketClient]) -> None:
    ex = window._extra_views

    infra_ro = ex.get("4.6_infra_ro")
    if infra_ro is None:
        tabs = QTabWidget()
        tabs.addTab(HRView(socket_client=socket_client, read_only=True), "4.6.1 Nhân sự & Cư dân")
        tabs.addTab(VehicleApprovalView(socket_client=socket_client, read_only=True), "4.6.2 Phương tiện & Chỗ đỗ")
        tabs.addTab(InfraPricingView(socket_client=socket_client, read_only=True), "4.6.3–4.6.4 Khu vực, Vị trí & Giá")
        infra_ro = tabs

    finance_ro = ex.get("4.7_finance_ro")
    if finance_ro is None:
        fin_tabs = QTabWidget()
        fin_tabs.addTab(ManagerStatsView(socket_client=socket_client, read_only=True), "4.7.1–4.7.3 Thống kê & Doanh thu")
        fin_tabs.addTab(FinanceView(socket_client=socket_client, read_only=True), "4.7.4 Thu phí & Công nợ")
        finance_ro = fin_tabs

    parking_ro = ex.get("4.8_parking_ro")
    if parking_ro is None:
        park_tabs = QTabWidget()
        park_tabs.addTab(ManagerMonitorView(socket_client=socket_client, read_only=True), "4.8.1–4.8.2 Giám sát bãi 2D/3D")
        park_tabs.addTab(ManagerHistoryView(socket_client=socket_client, read_only=True), "4.8.3 Lịch sử xe vào/ra")
        parking_ro = park_tabs

    specs = [
        ("4.1_profile", "4.1 Hồ sơ Admin", "Hồ sơ Quản trị Hệ thống (4.1)",
         "Xem hồ sơ cá nhân và đổi mật khẩu Admin",
         ex.get("4.1_profile") or _make_profile_view(window, socket_client),
         "GIÁM SÁT HỆ THỐNG"),
        ("4.2_accounts", "4.2 Tài khoản hệ thống", "Giám sát Tài khoản Hệ thống (4.2)",
         "Chỉ xem danh sách tài khoản, trạng thái khóa và lịch sử",
         ex.get("4.2_accounts") or AdminAccountsView(socket_client=socket_client),
         "GIÁM SÁT HỆ THỐNG"),
        ("4.3_sessions", "4.3 Phiên kết nối Socket", "Giám sát Phiên Kết nối Thực (4.3)",
         "Theo dõi các Client đang kết nối TCP Socket trên RAM Server",
         ex.get("4.3_sessions") or AdminSessionsView(socket_client=socket_client),
         "GIÁM SÁT HỆ THỐNG"),
        ("4.4_logs", "4.4 Nhật ký JSONL", "Tra cứu Nhật ký Hệ thống (4.4)",
         "Nhật ký thao tác (audit), đăng nhập (auth) và lỗi hệ thống (error)",
         ex.get("4.4_logs") or AdminLogsView(socket_client=socket_client),
         "GIÁM SÁT HỆ THỐNG"),
        ("4.5_dashboard_ro", "4.5 Dashboard (Chỉ xem)", "Dashboard Quản lý — Chỉ Xem (4.5)",
         "Quan sát số liệu vận hành thực tế ở chế độ chỉ đọc",
         AdminReadOnlyWrapper("4.5 Dashboard tổng quan (Chỉ xem)", ex.get("4.5_dashboard_ro") or DashboardView(socket_client=socket_client, read_only=True)),
         "BÁO CÁO READ-ONLY (4.5–4.8)"),
        ("4.6_infra_ro", "4.6 Hạ tầng & Giá (Chỉ xem)", "Hạ tầng & Bảng giá — Chỉ Xem (4.6)",
         "Xem khu vực, vị trí đỗ, nhân sự và bảng giá",
         AdminReadOnlyWrapper("4.6 Hạ tầng & Giá (Chỉ xem)", infra_ro),
         "BÁO CÁO READ-ONLY (4.5–4.8)"),
        ("4.7_finance_ro", "4.7 Thống kê & Phí (Chỉ xem)", "Thống kê & Thu phí — Chỉ Xem (4.7)",
         "Xem biểu đồ lượt xe, doanh thu và công nợ cư dân",
         AdminReadOnlyWrapper("4.7 Thống kê & Phí (Chỉ xem)", finance_ro),
         "BÁO CÁO READ-ONLY (4.5–4.8)"),
        ("4.8_parking_ro", "4.8 Bãi xe & Vào/Ra (Chỉ xem)", "Bãi xe & Lịch sử Vào/Ra — Chỉ Xem (4.8)",
         "Xem sơ đồ bãi xe 2D/3D và lịch sử xe vào/ra",
         AdminReadOnlyWrapper("4.8 Bãi xe & Vào/Ra (Chỉ xem)", parking_ro),
         "BÁO CÁO READ-ONLY (4.5–4.8)"),
    ]
    for key, nav, title, sub, widget, grp in specs:
        window.add_nav_page(key, nav, title, sub, widget, group_label=grp)

def create_main_window(session_info=None, socket_client=None, extra_views=None, parent=None) -> MainWindow:
    return MainWindow(session_info, socket_client, extra_views, parent, populate_pages=_populate_role_pages)
