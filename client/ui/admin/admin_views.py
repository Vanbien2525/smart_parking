"""Cụm giao diện Admin Read-Only (4.2 – 4.8) gắn ReadOnlyBanner chuẩn Design DNA.

Facade re-exporting trực tiếp từ modules.m01_core_network.client.views.admin_views
đảm bảo tương thích ngược 100% cho các import phía Desktop Client.
"""

from modules.m01_core_network.client.views.admin_views import (
    AccountDetailDialog,
    AdminAccountsView,
    AdminLogsView,
    AdminReadOnlyWrapper,
    AdminSessionsView,
    SessionDetailDialog,
)

__all__ = [
    "AccountDetailDialog",
    "AdminAccountsView",
    "SessionDetailDialog",
    "AdminSessionsView",
    "AdminLogsView",
    "AdminReadOnlyWrapper",
]
