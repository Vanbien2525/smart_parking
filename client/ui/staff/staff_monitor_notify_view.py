"""Giao diện Nhân viên của Thành viên 3 (Minh).

Facade re-exporting từ modules.m03_ui_notify_statistics.client.views.staff_monitor_notify_view
đảm bảo tương thích ngược 100% cho toàn bộ giao diện và luồng kiểm thử cũ.
"""

try:
    from modules.m03_ui_notify_statistics.client.views.staff_monitor_notify_view import (
        StaffMonitorView,
        StaffNotifyInboxView,
    )

    __all__ = [
        "StaffMonitorView",
        "StaffNotifyInboxView",
    ]
except ImportError:
    __all__ = []
