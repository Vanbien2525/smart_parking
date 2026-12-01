"""Tầng Nghiệp vụ (Service) Kiểm toán Tài khoản & Nhật ký Hệ thống Admin Read-Only (M01).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ:
- 4.2.1 – 4.2.5: Xem danh sách tài khoản, chi tiết, tài khoản Quản lý, trạng thái khóa & lịch sử.
- 4.4.1 – 4.4.3: Tra cứu nhật ký thao tác (audit), đăng nhập (auth) và lỗi hệ thống (error).
Quy tắc:
- Kế thừa BaseService từ shared.base.
- Tuyệt đối chỉ đọc, ẩn mật khẩu băm, không import PySide6.
"""

from typing import Any, Dict, Optional

from modules.m01_core_network.models.admin_query_repository import AdminQueryRepository
from modules.m01_core_network.models.audit_log_repository import AuditLogRepository
from modules.m01_core_network.services.session_service import SessionService
from shared.base import BaseService, BusinessError

_ALLOWED_LOG_FILTER_KEYS = (
    "ma_tai_khoan",
    "ten_dang_nhap",
    "vai_tro",
    "loai_thao_tac",
    "doi_tuong",
    "ket_qua",
    "muc_do",
    "nguon",
    "keyword",
)


class AuditService(BaseService):
    """Xử lý nghiệp vụ tra cứu tài khoản hệ thống và 4 loại nhật ký JSONL cho Admin."""

    def __init__(
        self,
        admin_repo: AdminQueryRepository,
        audit_repo: AuditLogRepository,
        session_service: SessionService,
        file_logger: Optional[Any] = None,
    ) -> None:
        super().__init__(file_logger=file_logger)
        self.admin_repo = admin_repo
        self.audit_repo = audit_repo
        self.session_service = session_service

    # ==========================================================================
    # NHÓM 4.2: ADMIN XEM & TRA CỨU TÀI KHOẢN HỆ THỐNG (4.2.1 – 4.2.5)
    # ==========================================================================
    def list_accounts(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """4.2.1 / 4.2.3 / 4.2.4: Danh sách tài khoản hệ thống (ẩn mat_khau_bam)."""
        data = payload or {}
        vai_tro = str(data.get("vai_tro") or "").strip()
        trang_thai = str(data.get("trang_thai") or "").strip()
        keyword = str(data.get("keyword") or data.get("ten_dang_nhap") or "").strip()
        only_managers = bool(data.get("only_managers", False))

        rows = self.admin_repo.list_accounts(
            vai_tro=vai_tro,
            trang_thai=trang_thai,
            keyword=keyword,
            only_managers=only_managers,
        )
        return {
            "db_connected": self.admin_repo.is_db_available(),
            "total": len(rows),
            "items": rows,
        }

    def get_account_detail(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """4.2.2 / 4.2.3 / 4.2.4: Chi tiết tài khoản, trạng thái khóa & đăng nhập gần nhất."""
        data = payload or {}
        ma_tai_khoan = data.get("ma_tai_khoan")
        if ma_tai_khoan is None or str(ma_tai_khoan).strip() == "":
            raise BusinessError("Thiếu `ma_tai_khoan` để xem chi tiết.")

        try:
            parsed_id = int(ma_tai_khoan)
        except (TypeError, ValueError) as exc:
            raise BusinessError("`ma_tai_khoan` phải là số nguyên.") from exc

        db_connected = self.admin_repo.is_db_available()
        account = self.admin_repo.get_account_detail(parsed_id)
        if db_connected and account is None:
            raise BusinessError(f"Không tìm thấy tài khoản mã {ma_tai_khoan}.")

        last_auth = self.audit_repo.get_last_auth_for_account(parsed_id)
        active_sessions = self.session_service.list_sessions_for_account(parsed_id)
        return {
            "db_connected": db_connected,
            "account": account,
            "last_login": last_auth,
            "active_sessions": active_sessions,
        }

    def get_account_status_history(
        self, payload: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """4.2.5: Tra cứu lịch sử trạng thái (khóa/mở khóa) của tài khoản từ audit_*.jsonl."""
        data = payload or {}
        ma_tai_khoan = data.get("ma_tai_khoan")
        parsed_id: Optional[int] = None
        if ma_tai_khoan is not None and str(ma_tai_khoan).strip() != "":
            try:
                parsed_id = int(ma_tai_khoan)
            except (TypeError, ValueError) as exc:
                raise BusinessError("`ma_tai_khoan` phải là số nguyên.") from exc

        start_date = data.get("start_date")
        end_date = data.get("end_date")
        limit = int(data.get("limit") or 100)

        items = self.audit_repo.query_account_status_history(
            ma_tai_khoan=parsed_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
        )
        return {
            "total": len(items),
            "items": items,
        }

    # ==========================================================================
    # NHÓM 4.4: ADMIN XEM NHẬT KÝ HỆ THỐNG (4.4.1 – 4.4.3)
    # ==========================================================================
    def query_logs(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """4.4.1 / 4.4.2 / 4.4.3: Truy vấn nhật ký thao tác, đăng nhập và lỗi hệ thống."""
        data = payload or {}
        log_type = str(data.get("log_type") or "audit").strip()
        if log_type not in AuditLogRepository.VALID_LOG_TYPES:
            raise BusinessError(f"Loại nhật ký không hợp lệ: '{log_type}'.")

        start_date = data.get("start_date")
        end_date = data.get("end_date")
        limit = int(data.get("limit") or 200)

        filters: Dict[str, Any] = {}
        for key in _ALLOWED_LOG_FILTER_KEYS:
            if data.get(key) not in (None, ""):
                filters[key] = data[key]

        items = self.audit_repo.query_logs(
            log_type=log_type,
            start_date=start_date,
            end_date=end_date,
            filters=filters,
            limit=limit,
        )
        return {
            "log_type": log_type,
            "total": len(items),
            "items": items,
        }
