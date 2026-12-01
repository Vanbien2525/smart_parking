"""Tầng Server Controller cho Dashboard Quản lý (1.1) & Cụm Admin Read-Only (4.2–4.4) (M01).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ:
- manager.dashboard_summary (1.1.1 – 1.1.4)
- admin.list_accounts, admin.get_account, admin.account_status_history (4.2.1 – 4.2.5)
- admin.list_sessions, admin.get_session (4.3.1 – 4.3.2)
- admin.query_logs (4.4.1 – 4.4.3)
Quy tắc:
- Kế thừa BaseController từ shared.base.
- Bóc tách payload, kiểm tra phân quyền RBAC và ủy quyền sang Service layer.
- Toàn bộ actions M01 là chỉ đọc (is_mutation=False). Không import PySide6.
"""

from typing import Any, Dict, Optional

from modules.m01_core_network.services.audit_service import AuditService
from modules.m01_core_network.services.dashboard_summary_service import (
    DashboardSummaryService,
)
from modules.m01_core_network.services.session_service import SessionService
from shared.base import BaseController
from shared.constants import Roles
from shared.protocol import Actions


class MonitorAdminController(BaseController):
    """Server Controller điều phối Dashboard Quản lý (1.1) và Giám sát hệ thống Admin (4.2–4.4)."""

    def __init__(
        self,
        dashboard_service: DashboardSummaryService,
        audit_service: AuditService,
        session_service: SessionService,
        router: Optional[Any] = None,
    ) -> None:
        super().__init__(router=router)
        self.dashboard_service = dashboard_service
        self.audit_service = audit_service
        self.session_service = session_service

    # ==========================================================================
    # DASHBOARD QUẢN LÝ (1.1)
    # ==========================================================================
    def handle_dashboard_summary(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.1.1 – 1.1.4: Tổng hợp 4 khối KPI Dashboard cho Quản lý & Admin (4.5)."""
        return self.dashboard_service.get_dashboard_summary(payload)

    # ==========================================================================
    # ADMIN XEM TÀI KHOẢN (4.2)
    # ==========================================================================
    def handle_admin_list_accounts(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """4.2.1 / 4.2.3 / 4.2.4: Danh sách tài khoản hệ thống."""
        return self.audit_service.list_accounts(payload)

    def handle_admin_get_account(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """4.2.2 / 4.2.3 / 4.2.4: Chi tiết tài khoản & đăng nhập gần nhất."""
        return self.audit_service.get_account_detail(payload)

    def handle_admin_account_history(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """4.2.5: Lịch sử trạng thái khóa/mở khóa tài khoản."""
        return self.audit_service.get_account_status_history(payload)

    # ==========================================================================
    # ADMIN XEM PHIÊN KẾT NỐI RAM (4.3)
    # ==========================================================================
    def handle_admin_list_sessions(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """4.3.1: Danh sách phiên kết nối TCP trên RAM Server."""
        return self.session_service.list_sessions(payload)

    def handle_admin_get_session(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """4.3.2: Chi tiết một phiên kết nối theo session_id."""
        return self.session_service.get_session_detail(payload)

    # ==========================================================================
    # ADMIN XEM NHẬT KÝ JSONL (4.4)
    # ==========================================================================
    def handle_admin_query_logs(
        self, _session: Any, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """4.4.1 – 4.4.3: Truy vấn nhật ký audit, auth và error."""
        return self.audit_service.query_logs(payload)

    # ==========================================================================
    # ROUTE REGISTRATION
    # ==========================================================================
    def register_routes(self, router: Any) -> None:
        """Đăng ký 7 routes Dashboard & Admin Read-Only của M01 lên Server Router."""
        self.router = router

        router.register(
            Actions.DASHBOARD_SUMMARY,
            self.handle_dashboard_summary,
            allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.ADMIN_LIST_ACCOUNTS,
            self.handle_admin_list_accounts,
            allowed_roles=[Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.ADMIN_GET_ACCOUNT,
            self.handle_admin_get_account,
            allowed_roles=[Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.ADMIN_ACCOUNT_HISTORY,
            self.handle_admin_account_history,
            allowed_roles=[Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.ADMIN_LIST_SESSIONS,
            self.handle_admin_list_sessions,
            allowed_roles=[Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.ADMIN_GET_SESSION,
            self.handle_admin_get_session,
            allowed_roles=[Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.ADMIN_QUERY_LOGS,
            self.handle_admin_query_logs,
            allowed_roles=[Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
