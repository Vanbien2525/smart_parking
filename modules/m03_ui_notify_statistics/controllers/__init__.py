"""Package Controllers của Module M03 — UI, Thông báo & Thống kê.

Phụ trách: Trần Văn Minh (@VanMinh11033)
"""

from typing import Any, Dict, Optional, Tuple

from modules.m03_ui_notify_statistics.controllers.monitor_stats_controller import (
    MonitorStatsController,
)
from modules.m03_ui_notify_statistics.controllers.notify_controller import (
    NotifyController,
)
from modules.m03_ui_notify_statistics.models import (
    MonitorRepository,
    NotificationRepository,
    StatisticsRepository,
)
from modules.m03_ui_notify_statistics.services import (
    MonitorService,
    NotificationService,
    StatisticsService,
)


def register_m03_routes(
    router: Any,
    session_manager: Any,
    file_logger: Any,
    state_store: Any = None,
    db_provider: Any = None,
) -> Dict[str, Any]:
    """Khởi tạo toàn bộ Repositories, Services và đăng ký Controllers của M03 vào Router."""
    # 1. Repositories
    notify_repo = NotificationRepository(db_provider=db_provider)
    monitor_repo = MonitorRepository(db_provider=db_provider)
    stats_repo = StatisticsRepository(db_provider=db_provider)

    # 2. Services
    notify_service = NotificationService(
        repository=notify_repo,
        session_manager=session_manager,
        file_logger=file_logger,
    )
    monitor_service = MonitorService(
        repository=monitor_repo,
        state_store=state_store,
        file_logger=file_logger,
    )
    stats_service = StatisticsService(
        repository=stats_repo,
        file_logger=file_logger,
        state_store=state_store,
    )

    # 3. Controllers
    notify_controller = NotifyController(service=notify_service)
    notify_controller.register_routes(router)

    monitor_stats_controller = MonitorStatsController(
        monitor_service=monitor_service,
        statistics_service=stats_service,
    )
    monitor_stats_controller.register_routes(router)

    return {
        "notify_controller": notify_controller,
        "monitor_stats_controller": monitor_stats_controller,
        "notify_service": notify_service,
        "monitor_service": monitor_service,
        "statistics_service": stats_service,
    }


__all__ = [
    "NotifyController",
    "MonitorStatsController",
    "register_m03_routes",
]
