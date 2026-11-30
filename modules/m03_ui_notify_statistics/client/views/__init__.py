"""Package Client Views của Module M03 — UI, Thông báo & Thống kê.

Phụ trách: Trần Văn Minh (@VanMinh11033)
Ghi chú: Bọc try-except ImportError để an toàn tuyệt đối trên Headless Server (Render/CI).
"""

try:
    from .parking_3d_widget import Parking3DSceneWidget
    from .stats_history_view import (
        ManagerHistoryView,
        ManagerMonitorView,
        ManagerNotifyView,
        ManagerStatsView,
        SlotDetailDialog,
    )
    from .staff_monitor_notify_view import (
        StaffMonitorView,
        StaffNotifyInboxView,
    )
    from .resident_notify_view import ResidentNotifyView
    from .main_window import MainWindow

    __all__ = [
        "Parking3DSceneWidget",
        "ManagerMonitorView",
        "ManagerStatsView",
        "ManagerHistoryView",
        "ManagerNotifyView",
        "SlotDetailDialog",
        "StaffMonitorView",
        "StaffNotifyInboxView",
        "ResidentNotifyView",
        "MainWindow",
    ]
except ImportError:
    __all__ = []
