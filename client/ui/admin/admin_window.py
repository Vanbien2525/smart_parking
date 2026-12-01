"""Cửa sổ giao diện độc lập cho System Admin Read-Only (tách biệt khỏi Quản lý).

Facade re-exporting trực tiếp từ modules.m01_core_network.client.views.admin_window
đảm bảo tương thích ngược 100% cho các import phía Desktop Client.
"""

from modules.m01_core_network.client.views.admin_window import AdminWindow

__all__ = ["AdminWindow"]
