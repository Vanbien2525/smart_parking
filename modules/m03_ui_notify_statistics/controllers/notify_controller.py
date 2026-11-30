"""Tầng Server Controller cho Thông báo & Cảnh báo Khẩn cấp — Workflow 01 (M03).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: 1.10, 2.7, 3.6 (NOTIFY_SAVE_DRAFT, NOTIFY_PUBLISH, NOTIFY_RETRY_FAILED, NOTIFY_LIST_SENT,
            NOTIFY_MY_INBOX, NOTIFY_GET_DETAIL, NOTIFY_MARK_READ, NOTIFY_ACK_EMERGENCY)
Quy tắc:
- Kế thừa BaseController từ shared.base.
- Bóc tách payload, phân quyền RBAC và chuyển giao xử lý cho NotificationService.
- Tuyệt đối không chứa SQL trực tiếp hoặc mã PySide6.
"""

from typing import Any, Dict, List, Optional

from modules.m03_ui_notify_statistics.services.notification_service import (
    NotificationService,
)
from shared.base import BaseController
from shared.constants import Roles
from shared.protocol import Actions


class NotifyController(BaseController):
    """Server Controller tiếp nhận các yêu cầu mạng liên quan đến thông báo."""

    def __init__(
        self,
        service: NotificationService,
        router: Optional[Any] = None,
    ) -> None:
        super().__init__(router=router)
        self.service = service

    # Bổ trợ tương thích với các bộ kiểm thử hoặc truy vấn trực tiếp bản nháp RAM
    def get_draft(self, draft_id: str) -> Optional[Dict[str, Any]]:
        return self.service.get_draft(draft_id)

    def list_drafts(self, ma_tai_khoan: Optional[int] = None) -> List[Dict[str, Any]]:
        return self.service.list_drafts(ma_tai_khoan)

    # ==========================================================================
    # ACTION HANDLERS
    # ==========================================================================
    def handle_save_draft(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """1.10.1: Lưu bản nháp thông báo lên RAM Server."""
        return self.service.save_draft(session, payload)

    def handle_publish(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """1.10.2: Phát thông báo Push và lưu CSDL."""
        return self.service.publish(session, payload)

    def handle_retry_failed(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """1.10.2 (Retry): Thử gửi lại thông báo thất bại."""
        return self.service.retry_failed(session, payload)

    def handle_list_sent(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """1.10.3: Danh sách thông báo đã gửi kèm thống kê."""
        return self.service.list_sent(session, payload)

    def handle_my_inbox(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """2.7.1 & 3.6.1: Hộp thư cá nhân."""
        return self.service.get_my_inbox(session, payload)

    def handle_get_detail(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """2.7.2 & 3.6.2: Xem chi tiết thông báo trong hộp thư."""
        return self.service.get_detail(session, payload)

    def handle_mark_read(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """2.7.3 & 3.6.3: Đánh dấu đã đọc."""
        return self.service.mark_read(session, payload)

    def handle_ack_emergency(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Workflow 01 ACK: Xác nhận đã tiếp nhận thông báo khẩn cấp."""
        return self.service.ack_emergency(session, payload)

    # ==========================================================================
    # ROUTE REGISTRATION
    # ==========================================================================
    def register_routes(self, router: Any) -> None:
        """Đăng ký toàn bộ 8 routes nghiệp vụ thông báo lên Server Router."""
        self.router = router

        router.register(
            Actions.NOTIFY_SAVE_DRAFT,
            self.handle_save_draft,
            allowed_roles=[Roles.QUAN_LY.value],
            is_mutation=True,
            require_auth=True,
        )
        router.register(
            Actions.NOTIFY_PUBLISH,
            self.handle_publish,
            allowed_roles=[Roles.QUAN_LY.value],
            is_mutation=True,
            require_auth=True,
        )
        router.register(
            Actions.NOTIFY_RETRY_FAILED,
            self.handle_retry_failed,
            allowed_roles=[Roles.QUAN_LY.value],
            is_mutation=True,
            require_auth=True,
        )
        router.register(
            Actions.NOTIFY_LIST_SENT,
            self.handle_list_sent,
            allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.NOTIFY_MY_INBOX,
            self.handle_my_inbox,
            allowed_roles=[
                Roles.NHAN_VIEN.value,
                Roles.CU_DAN.value,
                Roles.QUAN_LY.value,
                Roles.ADMIN.value,
            ],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.NOTIFY_GET_DETAIL,
            self.handle_get_detail,
            allowed_roles=[
                Roles.NHAN_VIEN.value,
                Roles.CU_DAN.value,
                Roles.QUAN_LY.value,
                Roles.ADMIN.value,
            ],
            is_mutation=False,
            require_auth=True,
        )
        router.register(
            Actions.NOTIFY_MARK_READ,
            self.handle_mark_read,
            allowed_roles=[Roles.NHAN_VIEN.value, Roles.CU_DAN.value, Roles.QUAN_LY.value],
            is_mutation=True,
            require_auth=True,
        )
        router.register(
            Actions.NOTIFY_ACK_EMERGENCY,
            self.handle_ack_emergency,
            allowed_roles=[Roles.NHAN_VIEN.value, Roles.CU_DAN.value, Roles.QUAN_LY.value],
            is_mutation=True,
            require_auth=True,
        )
