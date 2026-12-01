"""Package Client Views của Module M01 — Dashboard & Admin Read-Only.

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Lưu ý: Chỉ import trong môi trường Desktop Client có PySide6; Server headless không import package này.
"""

from .admin_views import (
    AccountDetailDialog,
    AdminAccountsView,
    AdminLogsView,
    AdminReadOnlyWrapper,
    AdminSessionsView,
    SessionDetailDialog,
)
from .admin_window import AdminWindow
from .dashboard_view import DashboardView

__all__ = [
    "DashboardView",
    "AccountDetailDialog",
    "AdminAccountsView",
    "SessionDetailDialog",
    "AdminSessionsView",
    "AdminLogsView",
    "AdminReadOnlyWrapper",
    "AdminWindow",
]
