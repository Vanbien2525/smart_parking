"""Facade Handler nghiệp vụ cho Dashboard Quản lý (1.1), Admin (4.2–4.4) [M01]
và Giám sát / Thống kê / Lịch sử (1.6, 1.8, 1.9, 2.6) [M03].

Lớp bọc tương thích ngược (Facade Adapter):
- Nghiệp vụ M01 (Dashboard 1.1 & Admin 4.2–4.4) ủy quyền sang `modules.m01_core_network` (Nguyễn Văn Biên).
- Nghiệp vụ M03 (Giám sát, Thống kê, Lịch sử 1.6, 1.8, 1.9, 2.6) ủy quyền sang `modules.m03_ui_notify_statistics` (Trần Văn Minh).
"""

from typing import Any, Dict, List, Optional

from server.core.file_logger import FileLogger
from server.core.router import BusinessError, Router
from server.core.session_manager import ClientSession, SessionManager
from server.core.state_store import StateStore
from shared.constants import Roles
from shared.protocol import Actions


def _resolve_db(db_provider: Any = None) -> Any:
    """Lấy module/provider DB nếu đã sẵn sàng; trả về None nếu chưa khởi tạo."""
    if db_provider is not None:
        return db_provider
    try:
        from server import db as default_db

        return default_db
    except ImportError:
        return None


class MonitorAdminHandler:
    """Facade Adapter điều phối API Dashboard/Admin (M01) và Monitor/Stats/History (M03)."""

    def __init__(
        self,
        session_manager: SessionManager,
        file_logger: FileLogger,
        state_store: StateStore,
        db_provider: Any = None,
    ) -> None:
        self.session_manager = session_manager
        self.file_logger = file_logger
        self.state_store = state_store
        self._db_provider = db_provider

        # ----------------------------------------------------------------------
        # Khởi tạo Modular MVC M01 (Nguyễn Văn Biên — Hỗ trợ: Trần Văn Minh)
        # ----------------------------------------------------------------------
        from modules.m01_core_network.controllers import MonitorAdminController
        from modules.m01_core_network.models import (
            AdminQueryRepository,
            AuditLogRepository,
        )
        from modules.m01_core_network.services import (
            AuditService,
            DashboardSummaryService,
            SessionService,
        )

        self._m01_admin_repo = AdminQueryRepository(db_provider=db_provider)
        self._m01_audit_repo = AuditLogRepository(file_logger=file_logger)
        self._m01_session_service = SessionService(
            session_manager=session_manager,
            file_logger=file_logger,
        )
        self._m01_audit_service = AuditService(
            admin_repo=self._m01_admin_repo,
            audit_repo=self._m01_audit_repo,
            session_service=self._m01_session_service,
            file_logger=file_logger,
        )
        self._m01_dashboard_service = DashboardSummaryService(
            admin_repo=self._m01_admin_repo,
            audit_repo=self._m01_audit_repo,
            state_store=state_store,
            file_logger=file_logger,
        )
        self._m01_controller = MonitorAdminController(
            dashboard_service=self._m01_dashboard_service,
            audit_service=self._m01_audit_service,
            session_service=self._m01_session_service,
        )

        # ----------------------------------------------------------------------
        # Bảo toàn Modular MVC M03 đã tích hợp qua PR #7 (Trần Văn Minh)
        # ----------------------------------------------------------------------
        from modules.m03_ui_notify_statistics.controllers import MonitorStatsController
        from modules.m03_ui_notify_statistics.models import (
            MonitorRepository,
            StatisticsRepository,
        )
        from modules.m03_ui_notify_statistics.services import (
            MonitorService,
            StatisticsService,
        )

        self._m03_monitor_repo = MonitorRepository(db_provider=db_provider)
        self._m03_stats_repo = StatisticsRepository(db_provider=db_provider)
        self._m03_monitor_service = MonitorService(
            repository=self._m03_monitor_repo,
            state_store=state_store,
            file_logger=file_logger,
        )
        self._m03_stats_service = StatisticsService(
            repository=self._m03_stats_repo,
            file_logger=file_logger,
            state_store=state_store,
        )
        self._m03_controller = MonitorStatsController(
            monitor_service=self._m03_monitor_service,
            statistics_service=self._m03_stats_service,
        )

    def _db(self) -> Any:
        return _resolve_db(self._db_provider)

    # ==========================================================================
    # NHÓM 1.1: DASHBOARD TỔNG QUAN QUẢN LÝ (ỦY QUYỀN M01)
    # ==========================================================================
    def handle_dashboard_summary(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.1.1 – 1.1.4: Tổng hợp 4 nhóm KPI Dashboard cho Quản lý chung cư (M01)."""
        return self._m01_controller.handle_dashboard_summary(session, payload)

    def _collect_pending_requests(self, _db: Any = None) -> Dict[str, Any]:
        return self._m01_dashboard_service.collect_pending_requests()

    def _collect_parking_capacity(self, _db: Any = None) -> Dict[str, Any]:
        return self._m01_dashboard_service.collect_parking_capacity()

    def _collect_revenue_summary(
        self, _db: Any, ky_thu: str, today_str: str
    ) -> Dict[str, Any]:
        return self._m01_dashboard_service.collect_revenue_summary(ky_thu, today_str)

    def _collect_system_alerts(self, _db: Any = None) -> Dict[str, Any]:
        return self._m01_dashboard_service.collect_system_alerts()

    # ==========================================================================
    # NHÓM 4.2: ADMIN XEM & TRA CỨU TÀI KHOẢN HỆ THỐNG (ỦY QUYỀN M01)
    # ==========================================================================
    def handle_admin_list_accounts(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """4.2.1 / 4.2.3 / 4.2.4: Admin xem danh sách tài khoản hệ thống (M01)."""
        return self._m01_controller.handle_admin_list_accounts(session, payload)

    def handle_admin_get_account(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """4.2.2 / 4.2.3 / 4.2.4: Admin xem chi tiết tài khoản & đăng nhập gần nhất (M01)."""
        return self._m01_controller.handle_admin_get_account(session, payload)

    def handle_admin_account_history(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """4.2.5: Tra cứu lịch sử trạng thái tài khoản từ audit_*.jsonl (M01)."""
        return self._m01_controller.handle_admin_account_history(session, payload)

    # ==========================================================================
    # NHÓM 4.3: ADMIN XEM PHIÊN KẾT NỐI TRÊN RAM (ỦY QUYỀN M01)
    # ==========================================================================
    def handle_admin_list_sessions(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """4.3.1: Xem danh sách các phiên kết nối TCP trên RAM Server (M01)."""
        return self._m01_controller.handle_admin_list_sessions(session, payload)

    def handle_admin_get_session(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """4.3.2: Xem chi tiết một phiên kết nối theo `session_id` (M01)."""
        return self._m01_controller.handle_admin_get_session(session, payload)

    # ==========================================================================
    # NHÓM 4.4: ADMIN XEM NHẬT KÝ HỆ THỐNG (ỦY QUYỀN M01)
    # ==========================================================================
    def handle_admin_query_logs(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """4.4.1 / 4.4.2 / 4.4.3: Truy vấn nhật ký audit, auth và error (M01)."""
        return self._m01_controller.handle_admin_query_logs(session, payload)

    # ==========================================================================
    # NHÓM 1.6 & 2.6: GIÁM SÁT BÃI XE 2D/3D (ỦY QUYỀN M03 - TRẦN VĂN MINH)
    # ==========================================================================
    def _collect_active_parking_items(
        self,
        db: Any = None,
        ma_khu_vuc: str = "",
        bien_so_xe: str = "",
        loai_khach: str = "",
        ma_loai_xe: str = "",
    ) -> List[Dict[str, Any]]:
        """Ủy quyền sang MonitorService của M03."""
        return self._m03_monitor_service.collect_active_parking_items(
            ma_khu_vuc=ma_khu_vuc,
            bien_so_xe=bien_so_xe,
            loai_khach=loai_khach,
            ma_loai_xe=ma_loai_xe,
        )

    def handle_monitor_active_parkings(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.6.1: Xem danh sách xe đang gửi trong bãi (M03)."""
        return self._m03_controller.handle_monitor_active_parkings(session, payload)

    def handle_monitor_available_slots(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.6.2: Xem các chỗ đỗ đang trống (M03)."""
        return self._m03_controller.handle_monitor_available_slots(session, payload)

    def handle_monitor_occupied_slots(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.6.3: Xem các vị trí đang có xe kèm biển số (M03)."""
        return self._m03_controller.handle_monitor_occupied_slots(session, payload)

    def handle_monitor_overview_map(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.6.4 & 2.6: Bản đồ tổng quan 2D/3D (M03)."""
        return self._m03_controller.handle_monitor_overview_map(session, payload)

    # ==========================================================================
    # NHÓM 1.8: THỐNG KÊ LƯỢT XE, CƯ DÂN VS VÃNG LAI & DOANH THU (ỦY QUYỀN M03)
    # ==========================================================================
    def handle_stats_vehicle_turns(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.8.1: Thống kê lượt xe vào/ra (M03)."""
        return self._m03_controller.handle_stats_vehicle_turns(session, payload)

    def handle_stats_resident_vs_visitor(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.8.2: So sánh lượt xe Cư dân vs Vãng lai (M03)."""
        return self._m03_controller.handle_stats_resident_vs_visitor(session, payload)

    def handle_stats_revenue(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.8.3: Thống kê doanh thu theo kỳ (M03)."""
        return self._m03_controller.handle_stats_revenue(session, payload)

    # ==========================================================================
    # NHÓM 1.9: TRA CỨU LỊCH SỬ XE VÀO, XE RA & CHI TIẾT (ỦY QUYỀN M03)
    # ==========================================================================
    def handle_history_entries(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.9.1: Lịch sử xe vào (M03)."""
        return self._m03_controller.handle_history_entries(session, payload)

    def handle_history_exits(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.9.2: Lịch sử xe ra (M03)."""
        return self._m03_controller.handle_history_exits(session, payload)

    def handle_history_session_detail(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.9.3: Chi tiết lượt gửi kèm 2 ảnh đối chiếu (M03)."""
        return self._m03_controller.handle_history_session_detail(session, payload)


def register_monitor_admin_routes(
    router: Router,
    session_manager: SessionManager,
    file_logger: FileLogger,
    state_store: StateStore,
    db_provider: Any = None,
) -> MonitorAdminHandler:
    """Đăng ký các route M01 (Dashboard/Admin) và M03 (Monitor/Stats/History) lên Router."""
    handler = MonitorAdminHandler(
        session_manager=session_manager,
        file_logger=file_logger,
        state_store=state_store,
        db_provider=db_provider,
    )
    # Routes M01
    handler._m01_controller.register_routes(router)
    # Routes M03
    handler._m03_controller.register_routes(router)
    return handler
