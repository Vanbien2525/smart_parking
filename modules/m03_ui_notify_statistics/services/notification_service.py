"""Tầng Nghiệp vụ (Service) cho Thông báo & Cảnh báo Khẩn cấp — Workflow 01 (M03).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: 1.10, 2.7, 3.6 (Soạn nháp RAM, phát tán Push Socket, Retry, Hộp thư, ACK)
Quy tắc:
- Kế thừa BaseService từ shared.base.
- Ném BusinessError cho các vi phạm nghiệp vụ để tầng Controller trả mã lỗi chuẩn.
- Giao dịch ACID trọn vẹn, không import PySide6 / UI.
"""

from datetime import datetime
import threading
from typing import Any, Dict, List, Optional, Set
import uuid

from modules.m03_ui_notify_statistics.models.notification_repository import (
    NotificationRepository,
)
from shared.base import BaseService, BusinessError
from shared.constants import (
    NotifyAckStatus,
    NotifyLevels,
    NotifyRecipientGroups,
    NotifySendStatus,
    NotifyTypes,
    Roles,
)
from shared.protocol import PushEvents

_VALID_TYPES: Set[str] = {e.value for e in NotifyTypes}
_VALID_LEVELS: Set[str] = {e.value for e in NotifyLevels}
_VALID_GROUPS: Set[str] = {e.value for e in NotifyRecipientGroups}


class NotificationService(BaseService):
    """Xử lý toàn bộ logic nghiệp vụ soạn nháp, phát thông báo, retry và hộp thư."""

    def __init__(
        self,
        repository: NotificationRepository,
        session_manager: Any,
        file_logger: Optional[Any] = None,
    ) -> None:
        super().__init__(file_logger=file_logger)
        self.repository = repository
        self.session_manager = session_manager
        self._draft_lock = threading.RLock()
        self._drafts: Dict[str, Dict[str, Any]] = {}

    @staticmethod
    def validate_notify_fields(payload: Dict[str, Any]) -> Dict[str, Any]:
        """Xác thực tính hợp lệ của các trường thông tin thông báo."""
        tieu_de = str(payload.get("tieu_de") or "").strip()
        noi_dung = str(payload.get("noi_dung") or "").strip()
        loai_thong_bao = str(payload.get("loai_thong_bao") or NotifyTypes.BAO_TRI_KY_THUAT.value).strip()
        muc_do = str(payload.get("muc_do") or NotifyLevels.BINH_THUONG.value).strip()
        nhom_nguoi_nhan = str(payload.get("nhom_nguoi_nhan") or NotifyRecipientGroups.TAT_CA.value).strip()
        ma_tai_khoan_ca_nhan = payload.get("ma_tai_khoan_ca_nhan")

        if not tieu_de:
            raise BusinessError("Vui lòng nhập tiêu đề thông báo.")
        if len(tieu_de) > 200:
            raise BusinessError("Tiêu đề thông báo tối đa 200 ký tự.")
        if not noi_dung:
            raise BusinessError("Vui lòng nhập nội dung thông báo.")
        if len(noi_dung) > 1000:
            raise BusinessError("Nội dung thông báo tối đa 1000 ký tự.")
        if loai_thong_bao not in _VALID_TYPES:
            raise BusinessError(f"Loại thông báo không hợp lệ: '{loai_thong_bao}'.")
        if muc_do not in _VALID_LEVELS:
            raise BusinessError(f"Mức độ thông báo không hợp lệ: '{muc_do}'.")
        if nhom_nguoi_nhan not in _VALID_GROUPS:
            raise BusinessError(f"Nhóm người nhận không hợp lệ: '{nhom_nguoi_nhan}'.")

        parsed_target_id: Optional[int] = None
        if nhom_nguoi_nhan == NotifyRecipientGroups.CA_NHAN.value:
            if ma_tai_khoan_ca_nhan in (None, ""):
                raise BusinessError("Vui lòng chọn hoặc nhập mã tài khoản khi gửi cá nhân.")
            try:
                parsed_target_id = int(ma_tai_khoan_ca_nhan)
            except (TypeError, ValueError) as exc:
                raise BusinessError("Mã tài khoản cá nhân phải là số nguyên.") from exc

        return {
            "tieu_de": tieu_de,
            "noi_dung": noi_dung,
            "loai_thong_bao": loai_thong_bao,
            "muc_do": muc_do,
            "nhom_nguoi_nhan": nhom_nguoi_nhan,
            "ma_tai_khoan_ca_nhan": parsed_target_id,
        }

    # ==========================================================================
    # 1.10.1: QUẢN LÝ BẢN NHÁP TRÊN RAM SERVER
    # ==========================================================================
    def save_draft(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Lưu bản nháp thông báo tạm trên RAM Server."""
        fields = self.validate_notify_fields(payload)
        draft_id = str(payload.get("draft_id") or "").strip() or f"DRAFT-{uuid.uuid4().hex[:8].upper()}"
        now_iso = datetime.now().isoformat(timespec="seconds")

        draft_record: Dict[str, Any] = {
            "draft_id": draft_id,
            "ma_tai_khoan_tao": session.ma_tai_khoan,
            "ma_nguoi_gui": getattr(session, "ma_nhan_vien", None),
            "ten_nguoi_tao": getattr(session, "ho_ten", None) or getattr(session, "ten_dang_nhap", "") or "",
            "updated_at": now_iso,
            **fields,
        }
        with self._draft_lock:
            self._drafts[draft_id] = draft_record
            total_drafts = len(self._drafts)

        return {
            "draft_id": draft_id,
            "draft": dict(draft_record),
            "total_drafts": total_drafts,
        }

    def get_draft(self, draft_id: str) -> Optional[Dict[str, Any]]:
        with self._draft_lock:
            item = self._drafts.get(draft_id)
            return dict(item) if item is not None else None

    def list_drafts(self, ma_tai_khoan: Optional[int] = None) -> List[Dict[str, Any]]:
        with self._draft_lock:
            items = list(self._drafts.values())
        if ma_tai_khoan is not None:
            items = [d for d in items if d.get("ma_tai_khoan_tao") == ma_tai_khoan]
        items.sort(key=lambda d: str(d.get("updated_at") or ""), reverse=True)
        return [dict(d) for d in items]

    def _resolve_sender_nhan_vien_id(self, session: Any) -> int:
        if getattr(session, "ma_nhan_vien", None) is not None:
            return int(session.ma_nhan_vien)
        if getattr(session, "ma_tai_khoan", None) is not None:
            nv_id = self.repository.resolve_sender_nhan_vien_id(int(session.ma_tai_khoan))
            if nv_id is not None:
                return nv_id
        raise BusinessError("Tài khoản hiện tại chưa gắn hồ sơ nhân viên/quản lý để gửi thông báo.")

    @staticmethod
    def resolve_push_event(loai_thong_bao: str, muc_do: str) -> str:
        if (
            loai_thong_bao == NotifyTypes.KHAN_CAP.value
            or muc_do == NotifyLevels.KHAN_CAP.value
        ):
            return PushEvents.EMERGENCY_ALERT
        return PushEvents.NORMAL_NOTIFICATION

    def _has_broken_socket(self, account_id: int, push_result: Dict[str, List[int]]) -> bool:
        if not hasattr(self.session_manager, "list_sessions"):
            return False
        active_for_user = [
            s
            for s in self.session_manager.list_sessions(authenticated_only=True)
            if s.get("ma_tai_khoan") == account_id
        ]
        return bool(active_for_user) and account_id in push_result.get("gui_that_bai", [])

    # ==========================================================================
    # 1.10.2: PHÁT THÔNG BÁO PUSH REAL-TIME (WORKFLOW 01)
    # ==========================================================================
    def publish(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Phát hành thông báo: lưu CSDL, gửi Socket Push tới người nhận và ghi audit."""
        draft_id = str(payload.get("draft_id") or "").strip()
        merged_payload = dict(payload)
        if draft_id:
            draft = self.get_draft(draft_id)
            if draft is None:
                raise BusinessError(f"Không tìm thấy bản nháp '{draft_id}'.")
            for k in (
                "tieu_de",
                "noi_dung",
                "loai_thong_bao",
                "muc_do",
                "nhom_nguoi_nhan",
                "ma_tai_khoan_ca_nhan",
            ):
                if merged_payload.get(k) in (None, ""):
                    merged_payload[k] = draft.get(k)

        fields = self.validate_notify_fields(merged_payload)
        ma_nguoi_gui = self._resolve_sender_nhan_vien_id(session)

        raw_sim_fail = payload.get("simulate_failed_account_ids") or []
        sim_failed_ids = {int(x) for x in raw_sim_fail if x not in (None, "")}

        with self.repository.transaction() as tx:
            targets = self.repository.fetch_target_accounts(
                nhom_nguoi_nhan=fields["nhom_nguoi_nhan"],
                ma_tai_khoan_ca_nhan=fields["ma_tai_khoan_ca_nhan"],
                sender_account_id=getattr(session, "ma_tai_khoan", None),
                db_conn=tx,
            )
            if not targets:
                raise BusinessError("Không tìm thấy tài khoản người nhận đang hoạt động phù hợp.")

            thong_bao = self.repository.insert_notification(
                ma_nguoi_gui=ma_nguoi_gui,
                tieu_de=fields["tieu_de"],
                noi_dung=fields["noi_dung"],
                loai_thong_bao=fields["loai_thong_bao"],
                muc_do=fields["muc_do"],
                nhom_nguoi_nhan=fields["nhom_nguoi_nhan"],
                db_conn=tx,
            )
            ma_thong_bao = int(thong_bao["ma_thong_bao"])

            push_event = self.resolve_push_event(fields["loai_thong_bao"], fields["muc_do"])
            push_data = {
                "ma_thong_bao": ma_thong_bao,
                "tieu_de": fields["tieu_de"],
                "noi_dung": fields["noi_dung"],
                "loai_thong_bao": fields["loai_thong_bao"],
                "muc_do": fields["muc_do"],
                "nhom_nguoi_nhan": fields["nhom_nguoi_nhan"],
                "ten_nguoi_gui": getattr(session, "ho_ten", None)
                or getattr(session, "ten_dang_nhap", "")
                or "Ban Quản Lý",
                "thoi_gian_gui": str(thong_bao.get("thoi_gian_gui") or datetime.now().isoformat(timespec="seconds")),
            }

            push_candidate_ids = [
                int(t["ma_tai_khoan"])
                for t in targets
                if int(t["ma_tai_khoan"]) not in sim_failed_ids
            ]
            push_result = self.session_manager.push_to_users(push_candidate_ids, push_event, push_data)

            recipient_rows: List[Dict[str, Any]] = []
            success_count = 0
            failed_count = 0
            online_pushed_count = 0

            for target in targets:
                acc_id = int(target["ma_tai_khoan"])
                is_failed = acc_id in sim_failed_ids or self._has_broken_socket(acc_id, push_result)
                send_status = (
                    NotifySendStatus.GUI_THAT_BAI.value
                    if is_failed
                    else NotifySendStatus.GUI_THANH_CONG.value
                )
                if is_failed:
                    failed_count += 1
                else:
                    success_count += 1
                    if acc_id in push_result.get("gui_thanh_cong", []):
                        online_pushed_count += 1

                rec = self.repository.insert_recipient(
                    ma_thong_bao=ma_thong_bao,
                    ma_tai_khoan_nhan=acc_id,
                    trang_thai_gui=send_status,
                    trang_thai_tiep_nhan=NotifyAckStatus.CHUA_TIEP_NHAN.value,
                    db_conn=tx,
                )
                recipient_rows.append(rec)

        if draft_id:
            with self._draft_lock:
                self._drafts.pop(draft_id, None)

        self.log_audit(
            ma_tai_khoan=getattr(session, "ma_tai_khoan", None),
            ten_dang_nhap=getattr(session, "ten_dang_nhap", "") or "",
            vai_tro=getattr(session, "vai_tro", "") or "",
            loai_thao_tac="PHAT_THONG_BAO",
            doi_tuong="thong_bao",
            ma_doi_tuong=ma_thong_bao,
            gia_tri_cu=None,
            gia_tri_moi={
                "tieu_de": fields["tieu_de"],
                "loai_thong_bao": fields["loai_thong_bao"],
                "muc_do": fields["muc_do"],
                "nhom_nguoi_nhan": fields["nhom_nguoi_nhan"],
                "tong_nguoi_nhan": len(recipient_rows),
                "gui_thanh_cong": success_count,
                "gui_that_bai": failed_count,
            },
        )

        return {
            "thong_bao": thong_bao,
            "push_event": push_event,
            "tong_nguoi_nhan": len(recipient_rows),
            "so_gui_thanh_cong": success_count,
            "so_gui_that_bai": failed_count,
            "so_online_da_push": online_pushed_count,
            "so_da_tiep_nhan": 0,
            "so_chua_tiep_nhan": len(recipient_rows),
            "recipients": recipient_rows,
        }

    # ==========================================================================
    # 1.10.2 (Retry): GỬI LẠI THÔNG BÁO CHO NGƯỜI NHẬN THẤT BẠI
    # ==========================================================================
    def retry_failed(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Gửi lại thông báo cho các tài khoản gửi thất bại hoặc chưa tiếp nhận."""
        raw_id = payload.get("ma_thong_bao")
        if raw_id in (None, ""):
            raise BusinessError("Thiếu `ma_thong_bao` để thử gửi lại.")
        try:
            ma_thong_bao = int(raw_id)
        except (TypeError, ValueError) as exc:
            raise BusinessError("`ma_thong_bao` phải là số nguyên.") from exc

        include_unacked = bool(payload.get("include_unacked", False))
        raw_sim_fail = payload.get("simulate_failed_account_ids") or []
        sim_failed_ids = {int(x) for x in raw_sim_fail if x not in (None, "")}

        with self.repository.transaction() as tx:
            tb = self.repository.get_notification_by_id(ma_thong_bao, db_conn=tx)
            if tb is None:
                raise BusinessError(f"Không tìm thấy thông báo mã {ma_thong_bao}.")

            rows = self.repository.get_recipients_by_notification(ma_thong_bao, db_conn=tx)
            retry_targets = [
                r
                for r in rows
                if r.get("trang_thai_gui") == NotifySendStatus.GUI_THAT_BAI.value
                or (
                    include_unacked
                    and r.get("trang_thai_tiep_nhan") == NotifyAckStatus.CHUA_TIEP_NHAN.value
                )
            ]
            if not retry_targets:
                return {
                    "ma_thong_bao": ma_thong_bao,
                    "retried_count": 0,
                    "so_gui_thanh_cong": 0,
                    "so_gui_that_bai": 0,
                    "recipients": [],
                }

            push_event = self.resolve_push_event(
                str(tb.get("loai_thong_bao") or ""),
                str(tb.get("muc_do") or ""),
            )
            push_data = {
                "ma_thong_bao": ma_thong_bao,
                "tieu_de": tb.get("tieu_de"),
                "noi_dung": tb.get("noi_dung"),
                "loai_thong_bao": tb.get("loai_thong_bao"),
                "muc_do": tb.get("muc_do"),
                "nhom_nguoi_nhan": tb.get("nhom_nguoi_nhan"),
                "ten_nguoi_gui": getattr(session, "ho_ten", None)
                or getattr(session, "ten_dang_nhap", "")
                or "Ban Quản Lý",
                "thoi_gian_gui": str(tb.get("thoi_gian_gui") or ""),
                "is_retry": True,
            }

            candidate_ids = [
                int(r["ma_tai_khoan_nhan"])
                for r in retry_targets
                if int(r["ma_tai_khoan_nhan"]) not in sim_failed_ids
            ]
            push_result = self.session_manager.push_to_users(candidate_ids, push_event, push_data)

            updated_rows: List[Dict[str, Any]] = []
            success_count = 0
            failed_count = 0
            for rec in retry_targets:
                acc_id = int(rec["ma_tai_khoan_nhan"])
                is_failed = acc_id in sim_failed_ids or self._has_broken_socket(acc_id, push_result)
                new_status = (
                    NotifySendStatus.GUI_THAT_BAI.value
                    if is_failed
                    else NotifySendStatus.GUI_THANH_CONG.value
                )
                if is_failed:
                    failed_count += 1
                else:
                    success_count += 1

                updated = self.repository.update_recipient_retry(
                    int(rec["ma_tiep_nhan"]),
                    new_status,
                    db_conn=tx,
                )
                if updated:
                    updated_rows.append(updated)

        self.log_audit(
            ma_tai_khoan=getattr(session, "ma_tai_khoan", None),
            ten_dang_nhap=getattr(session, "ten_dang_nhap", "") or "",
            vai_tro=getattr(session, "vai_tro", "") or "",
            loai_thao_tac="GUI_LAI_THONG_BAO",
            doi_tuong="thong_bao",
            ma_doi_tuong=ma_thong_bao,
            gia_tri_cu=None,
            gia_tri_moi={
                "retried_count": len(updated_rows),
                "so_gui_thanh_cong": success_count,
                "so_gui_that_bai": failed_count,
            },
        )

        return {
            "ma_thong_bao": ma_thong_bao,
            "retried_count": len(updated_rows),
            "so_gui_thanh_cong": success_count,
            "so_gui_that_bai": failed_count,
            "recipients": updated_rows,
        }

    # ==========================================================================
    # 1.10.3: DANH SÁCH THÔNG BÁO ĐÃ PHÁT KÈM THỐNG KÊ
    # ==========================================================================
    def list_sent(self, _session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Danh sách thông báo đã phát hành kèm thống kê tổng hợp số lượng."""
        nhom = str(payload.get("nhom_nguoi_nhan") or "").strip()
        loai = str(payload.get("loai_thong_bao") or "").strip()
        muc_do = str(payload.get("muc_do") or "").strip()
        start_date = str(payload.get("start_date") or "").strip()
        end_date = str(payload.get("end_date") or "").strip()
        keyword = str(payload.get("keyword") or "").strip()
        ma_thong_bao = payload.get("ma_thong_bao")

        conditions = ["1=1"]
        params: List[Any] = []
        if ma_thong_bao not in (None, ""):
            conditions.append("tb.ma_thong_bao = %s")
            params.append(int(ma_thong_bao))
        if nhom:
            conditions.append("tb.nhom_nguoi_nhan = %s")
            params.append(nhom)
        if loai:
            conditions.append("tb.loai_thong_bao = %s")
            params.append(loai)
        if muc_do:
            conditions.append("tb.muc_do = %s")
            params.append(muc_do)
        if start_date:
            conditions.append("DATE(tb.thoi_gian_gui) >= %s")
            params.append(start_date[:10])
        if end_date:
            conditions.append("DATE(tb.thoi_gian_gui) <= %s")
            params.append(end_date[:10])
        if keyword:
            like = f"%{keyword}%"
            conditions.append("(tb.tieu_de ILIKE %s OR tb.noi_dung ILIKE %s)")
            params.extend([like, like])

        notices = self.repository.list_sent_notifications(
            where_sql=" AND ".join(conditions),
            params=params,
        )
        rec_rows = self.repository.get_all_recipients_detail()
        rec_by_notice: Dict[int, List[Dict[str, Any]]] = {}
        for rec in rec_rows:
            rec_by_notice.setdefault(int(rec["ma_thong_bao"]), []).append(rec)

        items: List[Dict[str, Any]] = []
        for tb in notices:
            nid = int(tb["ma_thong_bao"])
            recs = rec_by_notice.get(nid, [])
            tong = len(recs)
            ok_cnt = sum(1 for r in recs if r.get("trang_thai_gui") == NotifySendStatus.GUI_THANH_CONG.value)
            fail_cnt = sum(1 for r in recs if r.get("trang_thai_gui") == NotifySendStatus.GUI_THAT_BAI.value)
            ack_cnt = sum(1 for r in recs if r.get("trang_thai_tiep_nhan") == NotifyAckStatus.DA_TIEP_NHAN.value)
            read_cnt = sum(1 for r in recs if bool(r.get("da_doc")))
            retry_sum = sum(int(r.get("so_lan_gui_lai") or 0) for r in recs)
            items.append(
                {
                    **tb,
                    "tong_nguoi_nhan": tong,
                    "so_gui_thanh_cong": ok_cnt,
                    "so_gui_that_bai": fail_cnt,
                    "so_da_tiep_nhan": ack_cnt,
                    "so_chua_tiep_nhan": max(0, tong - ack_cnt),
                    "so_da_doc": read_cnt,
                    "tong_so_lan_gui_lai": retry_sum,
                    "recipients": recs,
                }
            )

        return {
            "total": len(items),
            "items": items,
        }

    # ==========================================================================
    # 2.7 & 3.6: HỘP THƯ THÔNG BÁO CỦA CÁ NHÂN
    # ==========================================================================
    def get_my_inbox(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Xem hộp thư của tài khoản hiện tại kèm tự động cập nhật tiếp nhận."""
        uid = getattr(session, "ma_tai_khoan", None)
        if uid is None:
            raise BusinessError("Phiên chưa xác thực tài khoản.")
        uid = int(uid)

        only_unread = bool(payload.get("only_unread", False))
        loai = str(payload.get("loai_thong_bao") or "").strip()
        auto_ack = bool(payload.get("auto_ack", True))

        with self.repository.transaction() as tx:
            if auto_ack and getattr(session, "vai_tro", None) != Roles.ADMIN.value:
                self.repository.auto_ack_inbox(uid, db_conn=tx)
            rows = self.repository.get_user_inbox(uid, db_conn=tx)

        filtered = rows
        if only_unread:
            filtered = [r for r in filtered if not bool(r.get("da_doc"))]
        if loai:
            filtered = [r for r in filtered if r.get("loai_thong_bao") == loai]

        unread_count = sum(1 for r in rows if not bool(r.get("da_doc")))
        emergency_unread = sum(
            1
            for r in rows
            if not bool(r.get("da_doc"))
            and (
                r.get("loai_thong_bao") == NotifyTypes.KHAN_CAP.value
                or r.get("muc_do") == NotifyLevels.KHAN_CAP.value
            )
        )
        return {
            "total": len(filtered),
            "unread_count": unread_count,
            "emergency_unread_count": emergency_unread,
            "items": filtered,
        }

    def get_detail(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Xem chi tiết một thông báo trong hộp thư cá nhân."""
        uid = getattr(session, "ma_tai_khoan", None)
        if uid is None:
            raise BusinessError("Phiên chưa xác thực tài khoản.")
        raw_id = payload.get("ma_thong_bao")
        if raw_id in (None, ""):
            raise BusinessError("Thiếu `ma_thong_bao` để xem chi tiết.")
        ma_thong_bao = int(raw_id)

        detail = self.repository.get_user_notification_detail(ma_thong_bao, int(uid))
        if detail is None:
            raise BusinessError("Không tìm thấy thông báo trong hộp thư của bạn.")
        return {"notification": detail}

    def mark_read(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Đánh dấu thông báo đã đọc (đơn lẻ hoặc tất cả)."""
        uid = getattr(session, "ma_tai_khoan", None)
        if uid is None:
            raise BusinessError("Phiên chưa xác thực tài khoản.")
        uid = int(uid)
        mark_all = bool(payload.get("mark_all", False))

        if mark_all:
            affected = self.repository.mark_all_as_read(uid)
            return {"mark_all": True, "updated_count": affected}

        raw_id = payload.get("ma_thong_bao")
        if raw_id in (None, ""):
            raise BusinessError("Thiếu `ma_thong_bao` để đánh dấu đã đọc.")
        ma_thong_bao = int(raw_id)

        updated = self.repository.mark_as_read(ma_thong_bao, uid)
        if updated is None:
            raise BusinessError("Không tìm thấy bản ghi thông báo của bạn để đánh dấu đã đọc.")
        return {"recipient": updated}

    def ack_emergency(self, session: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Xác nhận đã tiếp nhận thông báo khẩn cấp (ACK Workflow 01)."""
        uid = getattr(session, "ma_tai_khoan", None)
        if uid is None:
            raise BusinessError("Phiên chưa xác thực tài khoản.")
        raw_id = payload.get("ma_thong_bao")
        if raw_id in (None, ""):
            raise BusinessError("Thiếu `ma_thong_bao` để xác nhận tiếp nhận.")
        ma_thong_bao = int(raw_id)

        updated = self.repository.ack_emergency(ma_thong_bao, int(uid))
        if updated is None:
            raise BusinessError("Không tìm thấy thông báo cần xác nhận tiếp nhận.")
        return {"recipient": updated}
