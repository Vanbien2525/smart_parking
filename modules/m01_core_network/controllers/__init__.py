"""Package Controllers của Module M01 — Hạ tầng Mạng, Dashboard & Admin Read-Only.

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
"""

from typing import Any, Dict

from modules.m01_core_network.controllers.core_network_controller import (
    CoreNetworkController,
)
from modules.m01_core_network.controllers.monitor_admin_controller import (
    MonitorAdminController,
)
from modules.m01_core_network.models import (
    AdminQueryRepository,
    AuditLogRepository,
)
from modules.m01_core_network.services import (
    AuditService,
    DashboardSummaryService,
    NetworkCoreService,
    SessionService,
)


def register_m01_routes(
    router: Any,
    session_manager: Any,
    file_logger: Any,
    state_store: Any = None,
    db_provider: Any = None,
    include_ping: bool = True,
) -> Dict[str, Any]:
    """Khởi tạo trọn gói Repositories, Services và Controllers của M01 rồi đăng ký vào Router."""
    admin_repo = AdminQueryRepository(db_provider=db_provider)
    audit_repo = AuditLogRepository(file_logger=file_logger)

    session_service = SessionService(
        session_manager=session_manager,
        file_logger=file_logger,
    )
    audit_service = AuditService(
        admin_repo=admin_repo,
        audit_repo=audit_repo,
        session_service=session_service,
        file_logger=file_logger,
    )
    dashboard_service = DashboardSummaryService(
        admin_repo=admin_repo,
        audit_repo=audit_repo,
        state_store=state_store,
        file_logger=file_logger,
    )
    network_service = NetworkCoreService(
        session_manager=session_manager,
        state_store=state_store,
        file_logger=file_logger,
    )

    core_controller = CoreNetworkController(network_service=network_service)
    if include_ping:
        core_controller.register_routes(router)

    monitor_admin_controller = MonitorAdminController(
        dashboard_service=dashboard_service,
        audit_service=audit_service,
        session_service=session_service,
    )
    monitor_admin_controller.register_routes(router)

    return {
        "core_controller": core_controller,
        "monitor_admin_controller": monitor_admin_controller,
        "admin_repo": admin_repo,
        "audit_repo": audit_repo,
        "session_service": session_service,
        "audit_service": audit_service,
        "dashboard_service": dashboard_service,
        "network_service": network_service,
    }


__all__ = [
    "CoreNetworkController",
    "MonitorAdminController",
    "register_m01_routes",
]
