"""Tầng Nghiệp vụ (Service) Quản lý Phiên Kết nối RAM & Server Push (M01).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: 4.3.1 (Danh sách phiên đang kết nối), 4.3.2 (Chi tiết phiên),
           Heartbeat/Touch, Timeout Reaper và Thu hồi phiên (Revoke).
Quy tắc:
- Kế thừa BaseService từ shared.base.
- Ném BusinessError khi dữ liệu đầu vào không hợp lệ hoặc phiên không tồn tại.
- Không chứa mã PySide6, an toàn 100% trên Headless Server.
"""

from typing import Any, Dict, Iterable, List, Optional

from modules.m01_core_network.models.session_model import SessionQueryFilter
from shared.base import BaseService, BusinessError


class SessionService(BaseService):
    """Điều phối nghiệp vụ tra cứu và quản lý vòng đời phiên kết nối trên SessionManager."""

    def __init__(
        self,
        session_manager: Any,
        file_logger: Optional[Any] = None,
    ) -> None:
        super().__init__(file_logger=file_logger)
        self.session_manager = session_manager

    def list_sessions(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """4.3.1: Lấy danh sách các phiên kết nối TCP đang hoạt động trên RAM Server."""
        query = SessionQueryFilter.from_payload(payload)
        if self.session_manager is None:
            return {"total": 0, "items": []}

        sessions = self.session_manager.list_sessions(
            vai_tro=query.vai_tro or None,
            ten_dang_nhap=query.ten_dang_nhap or None,
            authenticated_only=query.authenticated_only,
        )
        return {
            "total": len(sessions),
            "items": sessions,
        }

    def get_session_detail(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """4.3.2: Lấy chi tiết một phiên kết nối theo `session_id`."""
        data = payload or {}
        session_id = str(data.get("session_id") or "").strip()
        if not session_id:
            raise BusinessError("Thiếu `session_id` để xem chi tiết phiên kết nối.")
        if self.session_manager is None:
            raise BusinessError(f"Phiên kết nối '{session_id}' không còn tồn tại trên RAM.")

        target = self.session_manager.get_session(session_id)
        if target is None:
            raise BusinessError(f"Phiên kết nối '{session_id}' không còn tồn tại trên RAM.")
        return {"session": target.to_public_dict()}

    def list_sessions_for_account(self, ma_tai_khoan: int) -> List[Dict[str, Any]]:
        """Lấy toàn bộ phiên đang mở thuộc một tài khoản (phục vụ Admin 4.2.2)."""
        if self.session_manager is None:
            return []
        target_id = int(ma_tai_khoan)
        return [
            s
            for s in self.session_manager.list_sessions()
            if s.get("ma_tai_khoan") == target_id
        ]

    def touch_session(self, session_id: str) -> None:
        if self.session_manager is not None:
            self.session_manager.touch(session_id)

    def revoke_user_sessions(self, ma_tai_khoan: int, reason: str) -> int:
        if self.session_manager is None:
            return 0
        return int(self.session_manager.revoke_user_sessions(ma_tai_khoan, reason=reason))

    def push_to_users(
        self,
        account_ids: Iterable[int],
        event: str,
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, List[int]]:
        if self.session_manager is None:
            return {"gui_thanh_cong": [], "gui_that_bai": list(account_ids)}
        return self.session_manager.push_to_users(account_ids, event, data)

    def push_to_roles(
        self,
        roles: Iterable[str],
        event: str,
        data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, List[int]]:
        if self.session_manager is None:
            return {"gui_thanh_cong": [], "gui_that_bai": []}
        return self.session_manager.push_to_roles(roles, event, data)

    def reap_stale_sessions(self) -> List[str]:
        if self.session_manager is None:
            return []
        return list(self.session_manager.reap_stale_sessions_once())
