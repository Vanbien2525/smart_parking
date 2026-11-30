"""Giao diện Hộp thư Thông báo của Cư dân (3.6.1 – 3.6.3).

Facade re-exporting từ modules.m03_ui_notify_statistics.client.views.resident_notify_view
đảm bảo tương thích ngược 100% cho toàn bộ giao diện và luồng kiểm thử cũ.
"""

try:
    from modules.m03_ui_notify_statistics.client.views.resident_notify_view import (
        ResidentNotifyView,
    )

    __all__ = ["ResidentNotifyView"]
except ImportError:
    __all__ = []
