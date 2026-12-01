from typing import Any, Dict, List, Optional
from modules.core_network.shared.constants import SlotStatus



def _resolve_db(db_provider: Any = None) -> Any:
    """Lấy module/provider DB nếu đã sẵn sàng; trả về None nếu chưa khởi tạo."""
    if db_provider is not None:
        return db_provider
    try:
        from modules.auth_infra_billing.database import db as default_db

        return default_db
    except ImportError:
        return None


def _safe_fetch_one(db: Any, sql: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
    if db is None:
        return None
    try:
        return db.fetch_one(sql, params)
    except Exception:
        return None


def _safe_fetch_all(db: Any, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
    if db is None:
        return []
    try:
        return db.fetch_all(sql, params)
    except Exception:
        return []


def collect_parking_capacity(db: Any, state_store) -> Dict[str, Any]:
    """1.1.2 Xe đang gửi và chỗ còn trống theo khu vực & vị trí đỗ."""
    zones = _safe_fetch_all(
        db,
        """
        SELECT ma_khu_vuc, ten_khu_vuc, ma_loai_xe, tong_so_cho, so_xe_dang_gui, trang_thai_khu_vuc
        FROM khu_vuc
        ORDER BY ma_khu_vuc
        """,
    )
    slot_stats = _safe_fetch_all(
        db,
        """
        SELECT trang_thai_vi_tri, COUNT(*) AS so_luong
        FROM vi_tri_do
        GROUP BY trang_thai_vi_tri
        """,
    )
    resident_in_row = _safe_fetch_one(
        db,
        "SELECT COUNT(*) AS so_luong FROM quan_ly_phuong_tien_ra_vao WHERE dang_trong_bai = TRUE",
    )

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

    visitor_in_count = state_store.count_open_visitors()
    resident_in_count = int((resident_in_row or {}).get("so_luong") or 0)
    tong_suc_chua = sum(int(z.get("tong_so_cho") or 0) for z in zones)
    tong_dang_gui_khu_vuc = sum(int(z.get("so_xe_dang_gui") or 0) for z in zones)
    tong_xe_dang_gui = max(tong_dang_gui_khu_vuc, resident_in_count + visitor_in_count)
    cho_con_trong = max(0, tong_suc_chua - tong_xe_dang_gui) if tong_suc_chua > 0 else slot_counts[SlotStatus.TRONG.value]

    return {
        "tong_suc_chua": tong_suc_chua,
        "tong_xe_dang_gui": tong_xe_dang_gui,
        "xe_cu_dan_dang_gui": resident_in_count,
        "xe_vang_lai_dang_gui": visitor_in_count,
        "cho_con_trong": cho_con_trong,
        "chi_tiet_vi_tri": slot_counts,
        "khu_vuc": zones,
    }
