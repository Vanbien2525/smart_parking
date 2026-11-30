"""Client Controller điều phối Cửa sổ chính MainWindow và sự kiện Push Real-time (M03).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: UI Shell dùng chung, lắng nghe Push WebSocket / TCP, điều phối Topbar/Sidebar.
Quy tắc:
- Kế thừa BaseClientController từ shared.base.
- Không phụ thuộc cứng vào PySide6 (sử dụng callback listeners).
"""

from typing import Any, Callable, Dict, List, Optional

from shared.base import BaseClientController
from shared.protocol import Actions, PushEvents


class MainWindowController(BaseClientController):
    """Client Controller phụ trách UI Shell và phân phối sự kiện mạng cho MainWindow."""

    def __init__(self, socket_client: Any) -> None:
        super().__init__(socket_client=socket_client)
        self._push_listeners: Dict[str, List[Callable[[Dict[str, Any]], None]]] = {
            PushEvents.EMERGENCY_ALERT: [],
            PushEvents.NORMAL_NOTIFICATION: [],
            PushEvents.SESSION_REVOKED: [],
            PushEvents.PARKING_STATE_CHANGED: [],
        }
        self._setup_push_handling()

    def _setup_push_handling(self) -> None:
        """Đăng ký hook lắng nghe push từ SocketClient nếu socket client hỗ trợ."""
        if self.socket_client is not None and hasattr(self.socket_client, "add_push_listener"):
            self.socket_client.add_push_listener(self._on_raw_push_received)

    def add_listener(self, event: str, callback: Callable[[Dict[str, Any]], None]) -> None:
        """Đăng ký hàm lắng nghe sự kiện push từ Server."""
        self._push_listeners.setdefault(event, []).append(callback)

    def _on_raw_push_received(self, event: str, data: Dict[str, Any]) -> None:
        """Phân phối sự kiện push tới các view hoặc controller con."""
        listeners = self._push_listeners.get(event, [])
        for callback in listeners:
            try:
                callback(data)
            except Exception:
                pass

    def check_connection(self) -> Dict[str, Any]:
        """Gửi PING kiểm tra kết nối Server và đo độ trễ mạng."""
        return self.call(Actions.PING)

    def get_unread_notification_count(self) -> int:
        """Lấy nhanh số lượng thông báo chưa đọc từ hộp thư."""
        try:
            res = self.call(Actions.NOTIFY_MY_INBOX, {"only_unread": True, "auto_ack": False})
            if res.get("ok"):
                return int(res.get("data", {}).get("unread_count", 0))
        except Exception:
            pass
        return 0

    def logout(self) -> Dict[str, Any]:
        """Yêu cầu đăng xuất tài khoản khỏi hệ thống."""
        return self.call(Actions.AUTH_LOGOUT)
