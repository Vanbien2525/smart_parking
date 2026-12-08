"""Gửi tín hiệu tải lại sau khi một thao tác đã hoàn tất."""

from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions, PushEvents


_OFFICE = (Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value)
_REQUEST_MESSAGES = {
    Actions.VEHICLE_SUBMIT_REQUEST: ("Có yêu cầu phương tiện mới.", ""),
    Actions.SLOT_REQUEST_SUBMIT: ("Có yêu cầu mua thêm ô đỗ.", ""),
    Actions.VEHICLE_APPROVE_REQUEST: ("", "Yêu cầu phương tiện của bạn đã được duyệt."),
    Actions.VEHICLE_REJECT_REQUEST: ("", "Yêu cầu phương tiện của bạn đã bị từ chối."),
    Actions.SLOT_REQUEST_APPROVE: ("", "Yêu cầu mua thêm ô đỗ của căn hộ đã được duyệt."),
    Actions.SLOT_REQUEST_REJECT: ("", "Yêu cầu mua thêm ô đỗ của căn hộ đã bị từ chối."),
}


def publish_change(sessions, session, action, result):
    if action == Actions.AUTH_LOGIN:
        if session.vai_tro == Roles.NHAN_VIEN.value:
            sessions.push_to_roles(_OFFICE, PushEvents.DATA_CHANGED, {"topics": ["shifts"]},
                                   exclude_account=session.ma_tai_khoan)
        return
    namespace = action.partition(".")[0]
    if namespace in ("vehicle", "slot_request", "allocation"):
        request = result.get("request") or {}
        allocation = result.get("allocation") or {}
        manager_message, resident_message = _REQUEST_MESSAGES.get(action, ("", ""))
        topics = ["vehicles", "logs"]
        if action in (Actions.VEHICLE_APPROVE_REQUEST, Actions.SLOT_REQUEST_APPROVE, Actions.ALLOCATION_REVOKE):
            topics.append("parking")
        notice = {"topics": topics}
        if manager_message:
            sessions.push_to_roles((Roles.QUAN_LY.value,), PushEvents.DATA_CHANGED, {
                **notice, "message": manager_message,
            })
            sessions.push_to_roles(_OFFICE[1:], PushEvents.DATA_CHANGED, notice)
        else:
            sessions.push_to_roles(_OFFICE, PushEvents.DATA_CHANGED, notice)

        if namespace == "vehicle":
            resident = request.get("ma_cu_dan") or session.ma_cu_dan
            apartment = result.get("ma_can_ho") or session.ma_can_ho
            sessions.push_to_residents(PushEvents.DATA_CHANGED, {
                "topics": topics, "message": resident_message,
            }, resident=resident)
            if apartment:
                sessions.push_to_residents(PushEvents.DATA_CHANGED, notice, apartment=apartment,
                                           exclude_resident=resident)
        else:
            sessions.push_to_residents(PushEvents.DATA_CHANGED, {
                "topics": topics, "message": resident_message,
            }, apartment=request.get("ma_can_ho") or allocation.get("ma_can_ho") or session.ma_can_ho)
        return

    if namespace == "billing":
        topics = {"topics": ["billing", "logs"]}
        sessions.push_to_roles(_OFFICE, PushEvents.DATA_CHANGED, topics)
        if action == Actions.BILLING_GENERATE_MONTHLY:
            sessions.push_to_roles((Roles.CU_DAN.value,), PushEvents.DATA_CHANGED, topics)
        else:
            sessions.push_to_residents(
                PushEvents.DATA_CHANGED, topics, apartment=result.get("ma_can_ho") or session.ma_can_ho,
            )
    elif namespace in ("infra", "pricing"):
        topics = ["infra", "parking", "logs"] if namespace == "infra" else ["pricing", "logs"]
        sessions.push_to_roles((*_OFFICE, Roles.CU_DAN.value), PushEvents.DATA_CHANGED, {"topics": topics})
    elif namespace == "hr" or action == Actions.AUTH_UPDATE_PROFILE:
        topics = ["accounts", "sessions", "logs"]
        if action == Actions.HR_CREATE_RESIDENT:
            topics.append("residents_created")
        if action == Actions.HR_UPDATE_STAFF or (action == Actions.AUTH_UPDATE_PROFILE and session.vai_tro == Roles.NHAN_VIEN.value):
            topics.append("shifts")
        sessions.push_to_roles(_OFFICE, PushEvents.DATA_CHANGED, {"topics": topics})
        if action == Actions.AUTH_UPDATE_PROFILE and session.ma_tai_khoan is not None:
            sessions.push_to_users((session.ma_tai_khoan,), PushEvents.DATA_CHANGED, {"topics": ["profile"]},
                                   exclude_session_id=session.session_id)
    elif namespace == "shift":
        sessions.push_to_roles(_OFFICE, PushEvents.DATA_CHANGED, {"topics": ["shifts", "billing", "logs"]})
    elif action in (Actions.NOTIFY_SAVE_DRAFT, Actions.NOTIFY_PUBLISH, Actions.NOTIFY_RETRY_FAILED,
                    Actions.NOTIFY_ACK_EMERGENCY, Actions.NOTIFY_MARK_READ):
        sessions.push_to_roles((Roles.QUAN_LY.value, Roles.ADMIN.value), PushEvents.DATA_CHANGED, {
            "topics": ["sent_notices", "logs"],
        })
        if (action in (Actions.NOTIFY_ACK_EMERGENCY, Actions.NOTIFY_MARK_READ)
                and session.vai_tro in (Roles.CU_DAN.value, Roles.NHAN_VIEN.value)
                and session.ma_tai_khoan is not None):
            sessions.push_to_users((session.ma_tai_khoan,), PushEvents.DATA_CHANGED, {"topics": ["inbox"]},
                                   exclude_session_id=session.session_id)
    elif namespace == "auth":
        sessions.push_to_roles((Roles.ADMIN.value,), PushEvents.DATA_CHANGED, {"topics": ["logs"]})


def publish_session_change(sessions, *, exclude_session_id=None):
    sessions.push_to_roles((Roles.ADMIN.value,), PushEvents.DATA_CHANGED, {"topics": ["sessions", "logs"]},
                           exclude_session_id=exclude_session_id)
