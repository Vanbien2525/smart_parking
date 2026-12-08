from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional
from modules.auth_infra_billing.database.staff_schedule import work_now
from modules.core_network.shared.constants import (
    MONTHLY_RATE_VEHICLES, PricingGroups, PricingStatus, PricingUnits, SlotStatus, VehicleTypes, ZoneStatus,
)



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


def monthly_prices(db: Any, *, at=None) -> Dict[str, Dict[str, Any]]:
    current = at if at is not None else work_now()
    rows = db.fetch_all(
        """
        SELECT ma_bang_gia, nhom_ap_dung, ma_loai_xe, muc_phi
        FROM bang_gia WHERE trang_thai_gia = %s AND don_vi_tinh = %s
          AND nhom_ap_dung IN (%s, %s, %s)
          AND thoi_gian_bat_dau <= %s AND (thoi_gian_ket_thuc IS NULL OR thoi_gian_ket_thuc > %s)
        ORDER BY thoi_gian_bat_dau DESC, ma_bang_gia DESC
        """,
        (PricingStatus.DANG_AP_DUNG.value, PricingUnits.THANG.value, *MONTHLY_RATE_VEHICLES, current, current),
    )
    selected: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        group = row["nhom_ap_dung"]
        if MONTHLY_RATE_VEHICLES.get(group) == row.get("ma_loai_xe"):
            selected.setdefault(group, row)
    return selected


def monthly_rates(db: Any, *, at=None) -> Dict[str, float]:
    prices = monthly_prices(db, at=at)
    return {group: float(prices[group]["muc_phi"]) if group in prices else 0.0 for group in MONTHLY_RATE_VEHICLES}


def visitor_price(db: Any, vehicle_type: str, *, at=None) -> Dict[str, Any]:
    current = at if at is not None else work_now()
    price = db.fetch_one(
        """
        SELECT ma_bang_gia, don_vi_tinh, muc_phi
        FROM bang_gia
        WHERE ma_loai_xe = %s AND nhom_ap_dung = %s AND trang_thai_gia = %s
          AND thoi_gian_bat_dau <= %s AND (thoi_gian_ket_thuc IS NULL OR thoi_gian_ket_thuc > %s)
        ORDER BY thoi_gian_bat_dau DESC, ma_bang_gia DESC
        LIMIT 1
        """,
        (vehicle_type, PricingGroups.KHACH_VANG_LAI.value, PricingStatus.DANG_AP_DUNG.value, current, current),
    )
    if price:
        return price
    if vehicle_type == VehicleTypes.O_TO.value:
        return {"don_vi_tinh": PricingUnits.GIO.value, "muc_phi": 25000}
    return {"don_vi_tinh": PricingUnits.LUOT.value, "muc_phi": 5000}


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

def collect_operational_capacity(db: Any, state_store, zones: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Phân loại chỗ đỗ tại các khu hoạt động theo loại xe và trạng thái."""
    slot_states = defaultdict(Counter)
    for row in db.fetch_all(
        """
        SELECT ma_khu_vuc, trang_thai_vi_tri, COUNT(*) AS so_luong
        FROM vi_tri_do GROUP BY ma_khu_vuc, trang_thai_vi_tri
        """,
    ):
        slot_states[row["ma_khu_vuc"]][row["trang_thai_vi_tri"]] = int(row["so_luong"])

    motorcycles = Counter(
        {row["ma_khu_vuc"]: int(row["so_luong"]) for row in db.fetch_all(
            """
            SELECT ql.ma_khu_vuc_phan_cong AS ma_khu_vuc, COUNT(*) AS so_luong
            FROM quan_ly_phuong_tien_ra_vao ql JOIN phuong_tien pt USING (ma_phuong_tien)
            WHERE ql.dang_trong_bai = TRUE AND pt.ma_loai_xe = %s
            GROUP BY ql.ma_khu_vuc_phan_cong
            """,
            (VehicleTypes.XE_MAY.value,),
        )}
    )
    motorcycles.update(
        visitor.get("ma_khu_vuc") for visitor in state_store.list_open_visitor_sessions()
        if visitor.get("ma_loai_xe") == VehicleTypes.XE_MAY.value
    )

    detailed_zones = []
    totals = Counter({"capacity": 0, "occupied": 0, "free": 0, "assigned": 0, "stopped": 0})
    for zone in zones:
        if zone.get("trang_thai_khu_vuc") == ZoneStatus.NGUNG_SU_DUNG.value:
            continue
        code = zone["ma_khu_vuc"]
        vehicle_type = zone["ma_loai_xe"]
        if vehicle_type == VehicleTypes.O_TO.value:
            states = slot_states[code]
            counts = {
                "capacity": sum(states.values()), "occupied": states[SlotStatus.DANG_CO_XE.value],
                "free": states[SlotStatus.TRONG.value], "assigned": states[SlotStatus.DA_PHAN_CHO.value],
                "stopped": states[SlotStatus.NGUNG_SU_DUNG.value],
            }
        else:
            capacity = int(zone.get("tong_so_cho") or 0)
            occupied = motorcycles[code]
            counts = {"capacity": capacity, "occupied": occupied, "free": max(0, capacity - occupied),
                      "assigned": 0, "stopped": 0}
        detailed_zones.append({"code": code, "name": zone.get("ten_khu_vuc") or code,
                               "vehicle_type": vehicle_type, **counts})
        totals.update(counts)
    return {"zones": detailed_zones, **totals}
