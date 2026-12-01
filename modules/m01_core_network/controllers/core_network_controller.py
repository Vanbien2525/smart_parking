"""Tầng Server Controller cho Hạ tầng Mạng Lõi & Heartbeat (M01).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: system.ping (Heartbeat giữ phiên & đo độ trễ).
Quy tắc:
- Kế thừa BaseController từ shared.base.
- Tuyệt đối không chứa SQL hay PySide6.
"""

from typing import Any, Dict, Optional

from modules.m01_core_network.services.network_core_service import NetworkCoreService
from shared.base import BaseController
from shared.protocol import Actions


class CoreNetworkController(BaseController):
    """Server Controller tiếp nhận các yêu cầu hạ tầng mạng cơ bản (PING/Heartbeat)."""

    def __init__(
        self,
        network_service: NetworkCoreService,
        router: Optional[Any] = None,
    ) -> None:
        super().__init__(router=router)
        self.network_service = network_service

    def handle_ping(
        self, session: Any, _payload: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Phản hồi gói system.ping để duy trì last_heartbeat trên SessionManager."""
        return self.network_service.build_ping_response(session)

    def register_routes(self, router: Any) -> None:
        """Đăng ký route PING lên Server Router."""
        self.router = router
        router.register(
            Actions.PING,
            self.handle_ping,
            allowed_roles=None,
            is_mutation=False,
            require_auth=False,
        )
