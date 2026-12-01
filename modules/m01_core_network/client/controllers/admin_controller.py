"""Client Controller cho Cụm Màn hình Admin Read-Only 4.2 – 4.4 (M01).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Quy tắc:
- Kế thừa BaseClientController từ shared.base.
- Không phụ thuộc PySide6 (chạy kiểm thử headless 100%).
"""

from typing import Any, Dict, Optional

from shared.base import BaseClientController
from shared.protocol import Actions


class AdminClientController(BaseClientController):
    """Client Controller đóng gói các cuộc gọi API tra cứu của System Admin."""

    # ==========================================================================
    # 4.2: TÀI KHOẢN HỆ THỐNG (READ-ONLY)
    # ==========================================================================
    def list_accounts(
        self,
        keyword: str = "",
        vai_tro: str = "",
        trang_thai: str = "",
        only_managers: bool = False,
    ) -> Dict[str, Any]:
        """4.2.1 / 4.2.3 / 4.2.4: Lấy danh sách tài khoản theo bộ lọc."""
        payload = {
            "keyword": keyword.strip(),
            "vai_tro": vai_tro,
            "trang_thai": trang_thai,
            "only_managers": bool(only_managers),
        }
        return self.call(Actions.ADMIN_LIST_ACCOUNTS, payload)

    def get_account_detail(self, ma_tai_khoan: int) -> Dict[str, Any]:
        """4.2.2 / 4.2.4: Lấy chi tiết tài khoản và lần đăng nhập gần nhất."""
        return self.call(Actions.ADMIN_GET_ACCOUNT, {"ma_tai_khoan": int(ma_tai_khoan)})

    def get_account_history(
        self,
        ma_tai_khoan: Optional[int] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 100,
    ) -> Dict[str, Any]:
        """4.2.5: Tra cứu lịch sử khóa/mở khóa tài khoản từ audit_*.jsonl."""
        payload: Dict[str, Any] = {"limit": int(limit)}
        if ma_tai_khoan is not None:
            payload["ma_tai_khoan"] = int(ma_tai_khoan)
        if start_date:
            payload["start_date"] = start_date
        if end_date:
            payload["end_date"] = end_date
        return self.call(Actions.ADMIN_ACCOUNT_HISTORY, payload)

    # ==========================================================================
    # 4.3: PHIÊN KẾT NỐI TCP TRÊN RAM SERVER
    # ==========================================================================
    def list_sessions(
        self,
        ten_dang_nhap: str = "",
        vai_tro: str = "",
        authenticated_only: bool = False,
    ) -> Dict[str, Any]:
        """4.3.1: Lấy danh sách phiên đang kết nối trên RAM Server."""
        return self.call(
            Actions.ADMIN_LIST_SESSIONS,
            {
                "ten_dang_nhap": ten_dang_nhap.strip(),
                "vai_tro": vai_tro,
                "authenticated_only": bool(authenticated_only),
            },
        )

    def get_session_detail(self, session_id: str) -> Dict[str, Any]:
        """4.3.2: Lấy chi tiết một phiên kết nối theo session_id."""
        return self.call(Actions.ADMIN_GET_SESSION, {"session_id": session_id})

    # ==========================================================================
    # 4.4: TRA CỨU 3 LOẠI NHẬT KÝ JSONL
    # ==========================================================================
    def query_logs(
        self,
        log_type: str = "audit",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        keyword: Optional[str] = None,
        limit: int = 200,
    ) -> Dict[str, Any]:
        """4.4.1 – 4.4.3: Truy vấn nhật ký thao tác, đăng nhập hoặc lỗi hệ thống."""
        return self.call(
            Actions.ADMIN_QUERY_LOGS,
            {
                "log_type": log_type,
                "start_date": start_date or None,
                "end_date": end_date or None,
                "keyword": keyword or None,
                "limit": int(limit),
            },
        )
