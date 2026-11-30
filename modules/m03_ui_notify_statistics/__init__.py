"""Module M03 — UI, Thông báo & Thống kê (Trần Văn Minh - @VanMinh11033).

Trách nhiệm:
- Model: NotificationRepository, MonitorRepository, StatisticsRepository.
- Service: NotificationService, MonitorService, StatisticsService.
- Server Controller: NotifyController, MonitorStatsController, register_m03_routes.
- Client Controller: MainWindowController, NotificationClientController, MonitorClientController, StatisticsClientController.
- Client View: MainWindow, Parking3DSceneWidget, ManagerViews, StaffViews, ResidentNotifyView.
"""

from .controllers import (
    MonitorStatsController,
    NotifyController,
    register_m03_routes,
)
from .models import (
    MonitorRepository,
    NotificationRepository,
    StatisticsRepository,
)
from .services import (
    MonitorService,
    NotificationService,
    StatisticsService,
)

__all__ = [
    "NotificationRepository",
    "MonitorRepository",
    "StatisticsRepository",
    "NotificationService",
    "MonitorService",
    "StatisticsService",
    "NotifyController",
    "MonitorStatsController",
    "register_m03_routes",
]
