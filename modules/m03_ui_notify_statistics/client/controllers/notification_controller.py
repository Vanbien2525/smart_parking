"""Client Controller cho Thông báo & Cảnh báo Khẩn cấp — Workflow 01 (M03).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: Soạn nháp, gửi thông báo Push, Retry, đọc hộp thư, ACK khẩn cấp.
Quy tắc:
- Kế thừa BaseClientController từ shared.base.
"""

from typing import Any, Dict, List, Optional

from shared.base import BaseClientController
from shared.protocol import Actions


class NotificationClientController(BaseClientController):
    """Client Controller đóng gói các cuộc gọi API thông báo tới Server."""

    def save_draft(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Lưu bản nháp thông báo trên RAM Server."""
        return self.call(Actions.NOTIFY_SAVE_DRAFT, payload)

    def publish_notification(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Phát hành thông báo và đẩy Push tới người nhận."""
        return self.call(Actions.NOTIFY_PUBLISH, payload)

    def retry_failed(
        self,
        ma_thong_bao: int,
        include_unacked: bool = False,
        simulate_failed_account_ids: Optional[List[int]] = None,
    ) -> Dict[str, Any]:
        """Thử gửi lại thông báo tới người nhận chưa thành công."""
        payload: Dict[str, Any] = {
            "ma_thong_bao": int(ma_thong_bao),
            "include_unacked": include_unacked,
        }
        if simulate_failed_account_ids:
            payload["simulate_failed_account_ids"] = simulate_failed_account_ids
        return self.call(Actions.NOTIFY_RETRY_FAILED, payload)

    def list_sent_notifications(
        self, filters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Lấy danh sách thông báo đã phát hành kèm thống kê chi tiết."""
        return self.call(Actions.NOTIFY_LIST_SENT, filters or {})

    def get_my_inbox(
        self,
        only_unread: bool = False,
        loai_thong_bao: str = "",
        auto_ack: bool = True,
    ) -> Dict[str, Any]:
        """Xem hộp thư cá nhân của tài khoản hiện tại."""
        payload: Dict[str, Any] = {
            "only_unread": only_unread,
            "loai_thong_bao": loai_thong_bao,
            "auto_ack": auto_ack,
        }
        return self.call(Actions.NOTIFY_MY_INBOX, payload)

    def get_notification_detail(self, ma_thong_bao: int) -> Dict[str, Any]:
        """Xem chi tiết nội dung thông báo trong hộp thư."""
        return self.call(Actions.NOTIFY_GET_DETAIL, {"ma_thong_bao": int(ma_thong_bao)})

    def mark_as_read(
        self, ma_thong_bao: Optional[int] = None, mark_all: bool = False
    ) -> Dict[str, Any]:
        """Đánh dấu thông báo đã đọc."""
        payload: Dict[str, Any] = {"mark_all": mark_all}
        if ma_thong_bao is not None:
            payload["ma_thong_bao"] = int(ma_thong_bao)
        return self.call(Actions.NOTIFY_MARK_READ, payload)

    def ack_emergency(self, ma_thong_bao: int) -> Dict[str, Any]:
        """Xác nhận đã tiếp nhận thông báo khẩn cấp từ Banner/Dialog."""
        return self.call(Actions.NOTIFY_ACK_EMERGENCY, {"ma_thong_bao": int(ma_thong_bao)})
