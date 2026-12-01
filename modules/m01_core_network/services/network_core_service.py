"""Tầng Nghiệp vụ (Service) Điều phối Giao thức & Trạng thái Mạng Lõi (M01).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: Xử lý Ping/Pong Heartbeat và cung cấp thông tin trạng thái Router/Session/StateStore.
"""

from datetime import datetime
from typing import Any, Dict, Optional

from shared.base import BaseService


class NetworkCoreService(BaseService):
    """Dịch vụ hạ tầng mạng lõi: Heartbeat PING/PONG và chuẩn hóa thông số runtime."""

    def __init__(
        self,
        session_manager: Optional[Any] = None,
        state_store: Optional[Any] = None,
        file_logger: Optional[Any] = None,
    ) -> None:
        super().__init__(file_logger=file_logger)
        self.session_manager = session_manager
        self.state_store = state_store

    @staticmethod
    def build_ping_response(session: Any) -> Dict[str, Any]:
        """Tạo payload phản hồi chuẩn cho Action `system.ping`."""
        return {
            "pong": True,
            "server_time": datetime.now().isoformat(timespec="seconds"),
            "session_id": getattr(session, "session_id", ""),
        }

    def get_runtime_diagnostics(self, router: Optional[Any] = None) -> Dict[str, Any]:
        """Tổng hợp thông số runtime của lõi mạng (số action, số phiên online, xe vãng lai)."""
        actions_count = len(router.list_actions()) if router is not None and hasattr(router, "list_actions") else 0
        sessions_total = 0
        authenticated_total = 0
        if self.session_manager is not None and hasattr(self.session_manager, "list_sessions"):
            all_sessions = self.session_manager.list_sessions(authenticated_only=False)
            sessions_total = len(all_sessions)
            authenticated_total = sum(1 for s in all_sessions if s.get("ma_tai_khoan") is not None)

        open_visitors = (
            int(self.state_store.count_open_visitors())
            if self.state_store is not None and hasattr(self.state_store, "count_open_visitors")
            else 0
        )

        return {
            "registered_actions": actions_count,
            "active_sessions": sessions_total,
            "authenticated_sessions": authenticated_total,
            "open_visitor_sessions": open_visitors,
            "checked_at": datetime.now().isoformat(timespec="seconds"),
        }
