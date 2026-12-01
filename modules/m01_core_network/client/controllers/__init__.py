"""Package Client Controllers của Module M01 — Dashboard & Admin Read-Only.

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
"""

from .admin_controller import AdminClientController
from .dashboard_controller import DashboardClientController

__all__ = [
    "DashboardClientController",
    "AdminClientController",
]
