"""Tầng Nghiệp vụ (Service) cho Giám sát Bãi xe 2D/3D (M03).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: 1.6 & 2.6 (Bản đồ bãi xe, ô đỗ trống/đang đỗ, tổng hợp trạng thái đỗ thời gian thực)
Quy tắc:
- Kế thừa BaseService từ shared.base.
- Kết hợp dữ liệu từ PostgreSQL (xe cư dân) và StateStore RAM (xe vãng lai).
- Không import PySide6 / GUI, an toàn trên Headless Server.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from modules.m03_ui_notify_statistics.models.monitor_repository import MonitorRepository
from shared.base import BaseService
from shared.constants import SlotStatus


class MonitorService(BaseService):
    """Xử lý nghiệp vụ theo dõi ô đỗ và tổng hợp dữ liệu bản đồ 2D/3D."""

    def __init__(
        self,
        repository: MonitorRepository,
        state_store: Any = None,
        file_logger: Optional[Any] = None,
    ) -> None:
        super().__init__(file_logger=file_logger)
        self.repository = repository
        self.state_store = state_store

    def _get_visitor_sessions(self) -> List[Dict[str, Any]]:
        """Lấy danh sách các lượt gửi vãng lai đang mở từ StateStore."""
        if self.state_store is not None and hasattr(self.state_store, "list_open_visitor_sessions"):
            return self.state_store.list_open_visitor_sessions()
        return []

    def _count_open_visitors(self) -> int:
        if self.state_store is not None and hasattr(self.state_store, "count_open_visitors"):
            return int(self.state_store.count_open_visitors())
        return len(self._get_visitor_sessions())

    def collect_active_parking_items(
        self,
        ma_khu_vuc: str = "",
        bien_so_xe: str = "",
        loai_khach: str = "",
        ma_loai_xe: str = "",
    ) -> List[Dict[str, Any]]:
        """Gộp danh sách xe cư dân đang trong bãi (CSDL) và xe vãng lai (StateStore)."""
        items: List[Dict[str, Any]] = []
        plate_filter = bien_so_xe.strip().upper()
        zone_filter = ma_khu_vuc.strip().upper()
        type_filter = ma_loai_xe.strip().upper()
        guest_filter = loai_khach.strip().lower()

        if guest_filter in ("", "cu_dan"):
            resident_items = self.repository.get_active_resident_parkings(
                ma_khu_vuc=zone_filter,
                bien_so_xe=plate_filter,
                ma_loai_xe=type_filter,
            )
            items.extend(resident_items)

        if guest_filter in ("", "vang_lai"):
            visitor_rows = self._get_visitor_sessions()
            for row in visitor_rows:
                items.append(
                    {
                        "ma_luot_gui": row.get("ma_luot_gui") or "",
                        "loai_khach": "vang_lai",
                        "bien_so_xe": row.get("bien_so_xe") or "",
                        "ma_loai_xe": row.get("ma_loai_xe") or "",
                        "ma_khu_vuc": row.get("ma_khu_vuc") or "",
                        "ma_vi_tri": row.get("ma_vi_tri") or "",
                        "thoi_gian_vao": str(row.get("thoi_gian_vao") or ""),
                        "ten_chu_xe": "Khách vãng lai",
                        "ma_can_ho": "-",
                        "ten_hang_dong_xe": "",
                    }
                )

        filtered: List[Dict[str, Any]] = []
        for it in items:
            if zone_filter and str(it.get("ma_khu_vuc") or "").upper() != zone_filter:
                continue
            if type_filter and str(it.get("ma_loai_xe") or "").upper() != type_filter:
                continue
            if plate_filter and plate_filter not in str(it.get("bien_so_xe") or "").upper():
                continue
            filtered.append(it)

        filtered.sort(key=lambda x: str(x.get("thoi_gian_vao") or ""), reverse=True)
        return filtered

    def collect_parking_capacity(self) -> Dict[str, Any]:
        """Tổng hợp năng lực bãi xe, số xe đang gửi và các ô trống."""
        zones = self.repository.get_all_zones()
        slot_stats = self.repository.get_slot_stats()
        resident_in_count = self.repository.count_active_resident_parkings()
        visitor_in_count = self._count_open_visitors()

        slot_counts = {
            SlotStatus.TRONG.value: 0,
            SlotStatus.DA_PHAN_CHO.value: 0,
            SlotStatus.DANG_CO_XE.value: 0,
            SlotStatus.NGUNG_SU_DUNG.value: 0,
        }
        for row in slot_stats:
            status = str(row.get("trang_thai_vi_tri") or "")
            if status in slot_counts:
                slot_counts[status] = int(row.get("so_luong") or 0)

        tong_suc_chua = sum(int(z.get("tong_so_cho") or 0) for z in zones)
        tong_dang_gui_khu_vuc = sum(int(z.get("so_xe_dang_gui") or 0) for z in zones)
        tong_xe_dang_gui = max(tong_dang_gui_khu_vuc, resident_in_count + visitor_in_count)
        cho_con_trong = (
            max(0, tong_suc_chua - tong_xe_dang_gui)
            if tong_suc_chua > 0
            else slot_counts[SlotStatus.TRONG.value]
        )

        return {
            "tong_suc_chua": tong_suc_chua,
            "tong_xe_dang_gui": tong_xe_dang_gui,
            "xe_cu_dan_dang_gui": resident_in_count,
            "xe_vang_lai_dang_gui": visitor_in_count,
            "cho_con_trong": cho_con_trong,
            "chi_tiet_vi_tri": slot_counts,
            "khu_vuc": zones,
        }

    # ==========================================================================
    # 1.6.1: XE ĐANG GỬI
    # ==========================================================================
    def get_active_parkings(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Xem danh sách xe đang gửi trong bãi (cư dân + khách vãng lai)."""
        items = self.collect_active_parking_items(
            ma_khu_vuc=str(payload.get("ma_khu_vuc") or ""),
            bien_so_xe=str(payload.get("bien_so_xe") or ""),
            loai_khach=str(payload.get("loai_khach") or ""),
            ma_loai_xe=str(payload.get("ma_loai_xe") or ""),
        )
        res_cnt = sum(1 for x in items if x.get("loai_khach") == "cu_dan")
        vis_cnt = sum(1 for x in items if x.get("loai_khach") == "vang_lai")
        return {
            "total": len(items),
            "resident_count": res_cnt,
            "visitor_count": vis_cnt,
            "items": items,
        }

    # ==========================================================================
    # 1.6.2: CHỖ ĐỖ ĐANG TRỐNG
    # ==========================================================================
    def get_available_slots(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Xem các chỗ đỗ đang trống (hoặc đã phân chỗ nhưng chưa đỗ xe)."""
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        include_allocated = bool(payload.get("include_allocated", False))
        rows = self.repository.get_available_slots(
            ma_khu_vuc=ma_khu_vuc,
            include_allocated=include_allocated,
        )
        return {
            "total": len(rows),
            "items": rows,
        }

    # ==========================================================================
    # 1.6.3: VỊ TRÍ ĐANG CÓ XE ĐỖ
    # ==========================================================================
    def get_occupied_slots(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Xem các vị trí đang có xe kèm biển số và thông tin xe."""
        overview = self.get_overview_map(payload)
        bien_so_filter = str(payload.get("bien_so_xe") or "").strip().upper()
        occupied = [
            s
            for s in overview.get("slots", [])
            if s.get("trang_thai_vi_tri") == SlotStatus.DANG_CO_XE.value
            and (
                not bien_so_filter
                or bien_so_filter in str(s.get("bien_so_xe") or "").upper()
            )
        ]
        return {
            "total": len(occupied),
            "items": occupied,
        }

    # ==========================================================================
    # 1.6.4 & 2.6: BẢN ĐỒ TỔNG QUAN 2D/3D
    # ==========================================================================
    def get_overview_map(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Trả về toàn bộ dữ liệu khu vực và ô đỗ được làm giàu để dựng 2D/3D."""
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        status_filter = str(payload.get("trang_thai_vi_tri") or "").strip()

        zones = self.repository.get_all_zones()
        raw_slots = self.repository.get_raw_slots(
            ma_khu_vuc=ma_khu_vuc,
            status_filter=status_filter,
        )

        active_items = self.collect_active_parking_items()
        active_by_slot: Dict[str, Dict[str, Any]] = {}
        for item in active_items:
            slot_code = str(item.get("ma_vi_tri") or "").strip()
            if slot_code:
                active_by_slot[slot_code] = item

        alloc_rows = self.repository.get_allocated_slots()
        alloc_by_slot: Dict[str, Dict[str, Any]] = {
            str(r.get("ma_vi_tri")): r for r in alloc_rows if r.get("ma_vi_tri")
        }

        enriched_slots: List[Dict[str, Any]] = []
        counts = {
            SlotStatus.TRONG.value: 0,
            SlotStatus.DA_PHAN_CHO.value: 0,
            SlotStatus.DANG_CO_XE.value: 0,
            SlotStatus.NGUNG_SU_DUNG.value: 0,
        }
        for s in raw_slots:
            code = str(s.get("ma_vi_tri") or "")
            st = str(s.get("trang_thai_vi_tri") or SlotStatus.TRONG.value)
            if st in counts:
                counts[st] += 1

            active = active_by_slot.get(code)
            alloc = alloc_by_slot.get(code)
            bien_so = (active or {}).get("bien_so_xe") or (alloc or {}).get("bien_so_xe") or ""
            ten_chu = (active or {}).get("ten_chu_xe") or (alloc or {}).get("ten_chu_xe") or ""
            ma_can_ho = (active or {}).get("ma_can_ho") or (alloc or {}).get("ma_can_ho") or ""

            enriched_slots.append(
                {
                    **s,
                    "bien_so_xe": bien_so,
                    "loai_khach": (active or {}).get("loai_khach") or ("cu_dan" if alloc else ""),
                    "ten_chu_xe": ten_chu,
                    "ma_can_ho": ma_can_ho,
                    "thoi_gian_vao": (active or {}).get("thoi_gian_vao") or "",
                }
            )

        cap_summary = self.collect_parking_capacity()
        return {
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "zones": zones,
            "slots": enriched_slots,
            "active_parkings": active_items,
            "summary": {
                "tong_suc_chua": cap_summary.get("tong_suc_chua", 0),
                "tong_xe_dang_gui": cap_summary.get("tong_xe_dang_gui", 0),
                "xe_cu_dan_dang_gui": cap_summary.get("xe_cu_dan_dang_gui", 0),
                "xe_vang_lai_dang_gui": cap_summary.get("xe_vang_lai_dang_gui", 0),
                "cho_con_trong": cap_summary.get("cho_con_trong", 0),
                **counts,
            },
        }
