"""Client Controller cho Dashboard Tổng quan Quản lý 1.1 (M01).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Quy tắc:
- Kế thừa BaseClientController từ shared.base.
- Không phụ thuộc PySide6 (chạy kiểm thử headless 100%).
"""

from typing import Any, Dict, Optional

from shared.base import BaseClientController
from shared.protocol import Actions


class DashboardClientController(BaseClientController):
    """Client Controller điều phối dữ liệu Dashboard Quản lý (1.1.1 – 1.1.4)."""

    @staticmethod
    def format_vnd(amount: Any) -> str:
        """Định dạng tiền tệ VND chuẩn giao diện."""
        try:
            return f"{int(round(float(amount or 0))):,} đ".replace(",", ".")
        except (TypeError, ValueError):
            return "0 đ"

    def fetch_dashboard_summary(
        self, ky_thu_thang_nam: Optional[str] = None
    ) -> Dict[str, Any]:
        """Gọi API `manager.dashboard_summary` lấy 4 khối KPI từ Server."""
        payload: Dict[str, Any] = {}
        if ky_thu_thang_nam:
            payload["ky_thu_thang_nam"] = ky_thu_thang_nam
        return self.call(Actions.DASHBOARD_SUMMARY, payload)

    def ping_server(self) -> Dict[str, Any]:
        """Gửi gói `system.ping` kiểm tra trạng thái kết nối."""
        return self.call(Actions.PING, {})
