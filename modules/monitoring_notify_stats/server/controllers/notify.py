from typing import Any, Dict
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.network.router import Router
from modules.core_network.server.models.session_manager import ClientSession, SessionManager
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions
from modules.monitoring_notify_stats.server.models.notify import NotifyModel


class NotifyController:
    def __init__(self, model: NotifyModel) -> None:
        self.model = model

    def publish(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        draft_id = str(payload.get("draft_id") or "").strip()
        merged_payload = dict(payload)
        return self.model.publish(session, payload, draft_id, merged_payload)

    def retry_failed(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        raw_id = payload.get("ma_thong_bao")
        return self.model.retry_failed(session, payload, raw_id)

    def save_draft(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.save_draft(session, payload)

    def list_sent(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.list_sent(_session, payload)

    def my_inbox(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.my_inbox(session, payload)

    def get_detail(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.get_detail(session, raw_ma_thong_bao=payload.get("ma_thong_bao"))

    def mark_read(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.mark_read(session, payload)

    def ack_emergency(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.ack_emergency(session, raw_ma_thong_bao=payload.get("ma_thong_bao"))


def register_notify_routes(
    router: Router,
    session_manager: SessionManager,
    file_logger: FileLogger,
    db_provider: Any = None,
) -> NotifyModel:
    """Đăng ký các route Thông báo (1.10, 2.7, 3.6) lên Router."""
    model = NotifyModel(
        session_manager=session_manager,
        file_logger=file_logger,
        db_provider=db_provider,
    )
    controller = NotifyController(model)
    router.register(
        Actions.NOTIFY_SAVE_DRAFT,
        controller.save_draft,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.NOTIFY_PUBLISH,
        controller.publish,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.NOTIFY_RETRY_FAILED,
        controller.retry_failed,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.NOTIFY_LIST_SENT,
        controller.list_sent,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.NOTIFY_MY_INBOX,
        controller.my_inbox,
        allowed_roles=[Roles.NHAN_VIEN.value, Roles.CU_DAN.value, Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.NOTIFY_GET_DETAIL,
        controller.get_detail,
        allowed_roles=[Roles.NHAN_VIEN.value, Roles.CU_DAN.value, Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.NOTIFY_MARK_READ,
        controller.mark_read,
        allowed_roles=[Roles.NHAN_VIEN.value, Roles.CU_DAN.value, Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.NOTIFY_ACK_EMERGENCY,
        controller.ack_emergency,
        allowed_roles=[Roles.NHAN_VIEN.value, Roles.CU_DAN.value, Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    return model
