"""Widget Sa bàn Bãi giữ xe 3D tương tác bằng QPainter 3D Projection thuần PySide6.

Facade re-exporting từ modules.m03_ui_notify_statistics.client.views.parking_3d_widget
đảm bảo tương thích ngược 100% cho mọi vị trí import cũ trong dự án.
"""

try:
    from modules.m03_ui_notify_statistics.client.views.parking_3d_widget import (
        Parking3DSceneWidget,
    )

    __all__ = ["Parking3DSceneWidget"]
except ImportError:
    __all__ = []
