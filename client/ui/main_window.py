"""Khung cửa sổ chính MainWindow dùng chung cho cả 4 vai trò.

Facade re-exporting từ modules.m03_ui_notify_statistics.client.views.main_window
đảm bảo tương thích ngược 100% cho entrypoint client.main và các luồng kiểm thử cũ.
"""

try:
    from modules.m03_ui_notify_statistics.client.views.main_window import (
        MainWindow,
    )

    __all__ = ["MainWindow"]
except ImportError:
    __all__ = []
