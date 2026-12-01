"""Client package của Module M01 — Hạ tầng Mạng, Dashboard & Admin.

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
"""

from .controllers import AdminClientController, DashboardClientController

__all__ = [
    "DashboardClientController",
    "AdminClientController",
]
