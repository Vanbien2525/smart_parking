"""Client Controller cho Giám sát Bãi xe 2D/3D (M03).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: 1.6 & 2.6 (Bản đồ tổng quan 2D/3D, xe đang đỗ, ô đỗ trống/đầy).
Quy tắc:
- Kế thừa BaseClientController từ shared.base.
"""

from typing import Any, Dict, Optional

from shared.base import BaseClientController
from shared.protocol import Actions


class MonitorClientController(BaseClientController):
    """Client Controller đóng gói các truy vấn dữ liệu giám sát bãi xe."""

    def get_overview_map(
        self,
        ma_khu_vuc: str = "",
        trang_thai_vi_tri: str = "",
    ) -> Dict[str, Any]:
        """Lấy toàn bộ dữ liệu khu vực và ô đỗ được làm giàu phục vụ vẽ 2D/3D."""
        payload: Dict[str, Any] = {}
        if ma_khu_vuc:
            payload["ma_khu_vuc"] = ma_khu_vuc
        if trang_thai_vi_tri:
            payload["trang_thai_vi_tri"] = trang_thai_vi_tri
        return self.call(Actions.MONITOR_OVERVIEW_MAP, payload)

    def get_active_parkings(
        self, filters: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """Xem danh sách xe đang gửi (cư dân + vãng lai)."""
        return self.call(Actions.MONITOR_ACTIVE_PARKINGS, filters or {})

    def get_available_slots(
        self,
        ma_khu_vuc: str = "",
        include_allocated: bool = False,
    ) -> Dict[str, Any]:
        """Xem các chỗ đỗ đang còn trống."""
        payload: Dict[str, Any] = {"include_allocated": include_allocated}
        if ma_khu_vuc:
            payload["ma_khu_vuc"] = ma_khu_vuc
        return self.call(Actions.MONITOR_AVAILABLE_SLOTS, payload)

    def get_occupied_slots(
        self,
        ma_khu_vuc: str = "",
        bien_so_xe: str = "",
    ) -> Dict[str, Any]:
        """Xem các vị trí đang có xe đỗ."""
        payload: Dict[str, Any] = {}
        if ma_khu_vuc:
            payload["ma_khu_vuc"] = ma_khu_vuc
        if bien_so_xe:
            payload["bien_so_xe"] = bien_so_xe
        return self.call(Actions.MONITOR_OCCUPIED_SLOTS, payload)
