"""Tầng Server Controller cho Giám sát 2D/3D, Thống kê & Lịch sử (M03).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: 1.6, 1.8, 1.9, 2.6 (MONITOR_*, STATS_*, HISTORY_*)
Quy tắc:
- Kế thừa BaseController từ shared.base.
- Tiếp nhận payload, kiểm tra quyền và ủy quyền xử lý cho MonitorService & StatisticsService.
- Không import PySide6 / GUI, an toàn trên Headless Server.
"""

from typing import Any, Dict, Optional

from modules.m03_ui_notify_statistics.services.monitor_service import MonitorService
from modules.m03_ui_notify_statistics.services.statistics_service import (
    StatisticsService,
)
from shared.base import BaseController
from shared.constants import Roles
from shared.protocol import Actions


class MonitorStatsController(BaseController):
    """Server Controller điều phối các yêu cầu giám sát bãi xe, thống kê và tra cứu lịch sử."""

    def __init__(
        self,
        monitor_service: MonitorService,
        statistics_service: StatisticsService,
        router: Optional[Any] = None,
    ) -> None:
        super().__init__(router=router)
        self.monitor_service = monitor_service
        self.statistics_service = statistics_service

    # ==========================================================================
    # MONITOR HANDLERS (1.6 & 2.6)
    # ==========================================================================
    def handle_monitor_active_parkings(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.6.1: Danh sách xe đang gửi (cư dân + vãng lai)."""
        return self.monitor_service.get_active_parkings(payload)

    def handle_monitor_available_slots(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.6.2: Các chỗ đỗ còn trống."""
        return self.monitor_service.get_available_slots(payload)

    def handle_monitor_occupied_slots(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.6.3: Các ô đỗ đang có xe."""
        return self.monitor_service.get_occupied_slots(payload)

    def handle_monitor_overview_map(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.6.4 & 2.6: Bản đồ tổng quan 2D/3D."""
        return self.monitor_service.get_overview_map(payload)

    # ==========================================================================
    # STATS HANDLERS (1.8)
    # ==========================================================================
    def handle_stats_vehicle_turns(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.8.1: Thống kê lượt xe vào/ra."""
        return self.statistics_service.get_vehicle_turns(payload)

    def handle_stats_resident_vs_visitor(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.8.2: So sánh cư dân vs vãng lai."""
        return self.statistics_service.get_resident_vs_visitor(payload)

    def handle_stats_revenue(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.8.3: Thống kê doanh thu theo kỳ."""
        return self.statistics_service.get_revenue_statistics(payload)

    # ==========================================================================
    # HISTORY HANDLERS (1.9)
    # ==========================================================================
    def handle_history_entries(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.9.1: Lịch sử xe vào."""
        return self.statistics_service.get_history_entries(payload)

    def handle_history_exits(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.9.2: Lịch sử xe ra."""
        return self.statistics_service.get_history_exits(payload)

    def handle_history_session_detail(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.9.3: Chi tiết lượt gửi kèm 2 ảnh đối chiếu."""
        return self.statistics_service.get_history_session_detail(payload)

    # ==========================================================================
    # ROUTE REGISTRATION
    # ==========================================================================
    def register_routes(self, router: Any) -> None:
        """Đăng ký toàn bộ 10 routes Giám sát, Thống kê và Lịch sử lên Router."""
        self.router = router

        router.register(
            Actions.MONITOR_ACTIVE_PARKINGS,
            self.handle_monitor_active_parkings,
            allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.MONITOR_AVAILABLE_SLOTS,
            self.handle_monitor_available_slots,
            allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.MONITOR_OCCUPIED_SLOTS,
            self.handle_monitor_occupied_slots,
            allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.MONITOR_OVERVIEW_MAP,
            self.handle_monitor_overview_map,
            allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.STATS_VEHICLE_TURNS,
            self.handle_stats_vehicle_turns,
            allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.STATS_RESIDENT_VS_VISITOR,
            self.handle_stats_resident_vs_visitor,
            allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.STATS_REVENUE,
            self.handle_stats_revenue,
            allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.HISTORY_ENTRIES,
            self.handle_history_entries,
            allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value, Roles.NHAN_VIEN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.HISTORY_EXITS,
            self.handle_history_exits,
            allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value, Roles.NHAN_VIEN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.HISTORY_SESSION_DETAIL,
            self.handle_history_session_detail,
            allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value, Roles.NHAN_VIEN.value],
            is_mutation=False,
            require_auth=True,
        )
