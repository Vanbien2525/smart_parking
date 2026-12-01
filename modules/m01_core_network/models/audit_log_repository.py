"""Tầng Model / Repository cho Truy vấn 4 loại Nhật ký JSONL (M01).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: 1.1.4 (Cảnh báo lỗi hệ thống), 4.2.2 (Đăng nhập gần nhất), 4.2.5 (Lịch sử khóa/mở TK), 4.4.1–4.4.3 (Nhật ký JSONL).
Quy tắc:
- Đóng gói FileLogger (append-only JSONL theo ngày).
- Tuyệt đối không import PySide6 hoặc mã giao diện.
"""

from typing import Any, Dict, List, Optional

from shared.constants import LogLevels


class AuditLogRepository:
    """Kho truy xuất và ghi nhận 4 loại nhật ký hệ thống (audit, auth, error, parking_history)."""

    VALID_LOG_TYPES = ("audit", "auth", "error", "parking_history")

    def __init__(self, file_logger: Any) -> None:
        self.file_logger = file_logger

    def query_logs(
        self,
        log_type: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 200,
    ) -> List[Dict[str, Any]]:
        """Truy vấn nhật ký JSONL theo loại, khoảng ngày và bộ lọc."""
        if self.file_logger is None:
            return []
        return self.file_logger.query_logs(
            log_type=log_type,
            start_date=start_date,
            end_date=end_date,
            filters=filters,
            limit=limit,
        )

    def get_last_auth_for_account(self, ma_tai_khoan: int) -> Optional[Dict[str, Any]]:
        """Lấy lần đăng nhập gần nhất của tài khoản từ auth_*.jsonl (Admin 4.2.2)."""
        if self.file_logger is None:
            return None
        return self.file_logger.get_last_auth_for_account(int(ma_tai_khoan))

    def query_account_status_history(
        self,
        ma_tai_khoan: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        """Truy vấn lịch sử trạng thái khóa/mở khóa tài khoản từ audit_*.jsonl (Admin 4.2.5)."""
        filters: Dict[str, Any] = {"doi_tuong": "tai_khoan"}
        if ma_tai_khoan is not None and str(ma_tai_khoan).strip() != "":
            filters["ma_doi_tuong"] = int(ma_tai_khoan)
        return self.query_logs(
            log_type="audit",
            start_date=start_date,
            end_date=end_date,
            filters=filters,
            limit=limit,
        )

    def query_recent_error_alerts(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Lấy các bản ghi WARN / ERROR gần nhất từ error_*.jsonl phục vụ Dashboard 1.1.4."""
        recent_logs = self.query_logs("error", limit=limit)
        alerts: List[Dict[str, Any]] = []
        for entry in recent_logs:
            level = str(entry.get("muc_do") or LogLevels.INFO.value)
            if level in (LogLevels.WARN.value, LogLevels.ERROR.value):
                alerts.append(
                    {
                        "timestamp": entry.get("timestamp", ""),
                        "muc_do": level,
                        "nguon": entry.get("nguon", "system"),
                        "ma_loi": entry.get("ma_loi", ""),
                        "noi_dung": entry.get("noi_dung", ""),
                    }
                )
        return alerts
