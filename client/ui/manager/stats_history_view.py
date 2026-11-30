"""Cụm giao diện Quản lý của Thành viên 3 (Minh).

Facade re-exporting từ modules.m03_ui_notify_statistics.client.views.stats_history_view
đảm bảo tương thích ngược 100% cho toàn bộ giao diện và luồng kiểm thử cũ.
"""

try:
    from modules.m03_ui_notify_statistics.client.views.stats_history_view import (
        HistoryDetailDialog,
        ManagerHistoryView,
        ManagerMonitorView,
        ManagerNotifyView,
        ManagerStatsView,
        SlotDetailDialog,
    )

    __all__ = [
        "SlotDetailDialog",
        "ManagerMonitorView",
        "ManagerStatsView",
        "HistoryDetailDialog",
        "ManagerHistoryView",
        "ManagerNotifyView",
    ]
except ImportError:
    __all__ = []
