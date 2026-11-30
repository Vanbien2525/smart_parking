"""Client Controller cho Thống kê Biểu đồ & Tra cứu Lịch sử (M03).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: 1.8 & 1.9 (Thống kê lượt xe, cư dân vs vãng lai, doanh thu và đối chiếu ảnh vào/ra).
Quy tắc:
- Kế thừa BaseClientController từ shared.base.
"""

from typing import Any, Dict, Optional

from shared.base import BaseClientController
from shared.protocol import Actions


class StatisticsClientController(BaseClientController):
    """Client Controller đóng gói các truy vấn thống kê biểu đồ và lịch sử xe vào/ra."""

    def get_vehicle_turns(
        self,
        start_date: str = "",
        end_date: str = "",
        ma_khu_vuc: str = "",
    ) -> Dict[str, Any]:
        """1.8.1: Lấy chuỗi dữ liệu lượt xe vào/ra theo ngày."""
        payload: Dict[str, Any] = {
            "start_date": start_date,
            "end_date": end_date,
            "ma_khu_vuc": ma_khu_vuc,
        }
        return self.call(Actions.STATS_VEHICLE_TURNS, payload)

    def get_resident_vs_visitor(
        self,
        start_date: str = "",
        end_date: str = "",
        ma_khu_vuc: str = "",
        ma_loai_xe: str = "",
    ) -> Dict[str, Any]:
        """1.8.2: So sánh tỷ trọng lượt xe cư dân và vãng lai."""
        payload: Dict[str, Any] = {
            "start_date": start_date,
            "end_date": end_date,
            "ma_khu_vuc": ma_khu_vuc,
            "ma_loai_xe": ma_loai_xe,
        }
        return self.call(Actions.STATS_RESIDENT_VS_VISITOR, payload)

    def get_revenue_statistics(
        self,
        start_date: str = "",
        end_date: str = "",
        group_by: str = "day",
        ma_khu_vuc: str = "",
    ) -> Dict[str, Any]:
        """1.8.3: Báo cáo doanh thu phân tách cư dân và vãng lai."""
        payload: Dict[str, Any] = {
            "start_date": start_date,
            "end_date": end_date,
            "group_by": group_by,
            "ma_khu_vuc": ma_khu_vuc,
        }
        return self.call(Actions.STATS_REVENUE, payload)

    def get_history_entries(
        self, filters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """1.9.1: Tra cứu lịch sử xe vào bãi kèm ảnh nhận diện."""
        return self.call(Actions.HISTORY_ENTRIES, filters or {})

    def get_history_exits(
        self, filters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """1.9.2: Tra cứu lịch sử xe ra bãi kèm tiền thu và nhân viên xác nhận."""
        return self.call(Actions.HISTORY_EXITS, filters or {})

    def get_history_session_detail(self, ma_luot_gui: str) -> Dict[str, Any]:
        """1.9.3: Lấy chi tiết lượt gửi xe kèm 2 ảnh đối chiếu vào/ra."""
        return self.call(Actions.HISTORY_SESSION_DETAIL, {"ma_luot_gui": ma_luot_gui})
