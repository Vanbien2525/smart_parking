"""Giao diện Mục 1.1 Dashboard tổng quan Quản lý chung cư (PySide6).

Facade re-exporting trực tiếp từ modules.m01_core_network.client.views.dashboard_view
đảm bảo tương thích ngược 100% cho các import phía Desktop Client.
"""

from modules.m01_core_network.client.views.dashboard_view import DashboardView

__all__ = ["DashboardView"]
