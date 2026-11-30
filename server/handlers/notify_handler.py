"""Facade Handler Thông báo & Cảnh báo Khẩn cấp — Workflow 01 (1.10, 2.7, 3.6).

Lớp bọc tương thích ngược (Facade Adapter):
Ủy quyền toàn bộ xử lý nghiệp vụ sang Module M03 (modules.m03_ui_notify_statistics)
do Trần Văn Minh (@VanMinh11033) đảm nhận theo kiến trúc Modular MVC.
"""

from typing import Any, Dict, List, Optional

from modules.m03_ui_notify_statistics.controllers.notify_controller import (
    NotifyController,
)
from modules.m03_ui_notify_statistics.models.notification_repository import (
    NotificationRepository,
)
from modules.m03_ui_notify_statistics.services.notification_service import (
    NotificationService,
)
from server.core.file_logger import FileLogger
from server.core.router import BusinessError, Router
from server.core.session_manager import ClientSession, SessionManager
from shared.constants import (
    NotifyLevels,
    NotifyRecipientGroups,
    NotifyTypes,
)
from shared.protocol import Actions, PushEvents

_VALID_TYPES = {e.value for e in NotifyTypes}
_VALID_LEVELS = {e.value for e in NotifyLevels}
_VALID_GROUPS = {e.value for e in NotifyRecipientGroups}


class NotifyHandler:
    """Facade Adapter điều phối thông báo, ủy quyền cho NotificationService và NotifyController (M03)."""

    def __init__(
        self,
        session_manager: SessionManager,
        file_logger: FileLogger,
        db_provider: Any = None,
    ) -> None:
        self.session_manager = session_manager
        self.file_logger = file_logger
        self._db_provider = db_provider

        # Khởi tạo các tầng Modular MVC M03
        self.repository = NotificationRepository(db_provider=db_provider)
        self.service = NotificationService(
            repository=self.repository,
            session_manager=session_manager,
            file_logger=file_logger,
        )
        self.controller = NotifyController(service=self.service)

        # Thuộc tính nội bộ để tương thích ngược 100% với các test cũ
        self._draft_lock = self.service._draft_lock
        self._drafts = self.service._drafts

    def _db(self) -> Any:
        return self.repository.db

    def handle_save_draft(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.controller.handle_save_draft(session, payload)

    def get_draft(self, draft_id: str) -> Optional[Dict[str, Any]]:
        return self.controller.get_draft(draft_id)

    def list_drafts(self, ma_tai_khoan: Optional[int] = None) -> List[Dict[str, Any]]:
        return self.controller.list_drafts(ma_tai_khoan)

    def handle_publish(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.controller.handle_publish(session, payload)

    def handle_retry_failed(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.controller.handle_retry_failed(session, payload)

    def handle_list_sent(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.controller.handle_list_sent(session, payload)

    def handle_my_inbox(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.controller.handle_my_inbox(session, payload)

    def handle_get_detail(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.controller.handle_get_detail(session, payload)

    def handle_mark_read(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.controller.handle_mark_read(session, payload)

    def handle_ack_emergency(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.controller.handle_ack_emergency(session, payload)


def register_notify_routes(
    router: Router,
    session_manager: SessionManager,
    file_logger: FileLogger,
    db_provider: Any = None,
) -> NotifyHandler:
    """Đăng ký các route Thông báo (1.10, 2.7, 3.6) lên Router thông qua NotifyController."""
    handler = NotifyHandler(
        session_manager=session_manager,
        file_logger=file_logger,
        db_provider=db_provider,
    )
    handler.controller.register_routes(router)
    return handler
