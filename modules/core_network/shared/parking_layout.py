"""Trạng thái và sức chứa dùng chung cho các sơ đồ bãi xe."""

from collections import Counter, defaultdict

from modules.core_network.shared.constants import SlotStatus, VehicleTypes, ZoneStatus, is_replaced_car_zone


CAPACITY_KEYS = ("capacity", "occupied", "free", "assigned", "stopped")


def slot_on_map(slot: dict, zone_stopped: bool) -> dict:
    state = slot.get("trang_thai_vi_tri") or SlotStatus.TRONG.value
    registered = bool(slot.get("da_dang_ky") or slot.get("ma_phan_bo")) or state == SlotStatus.DA_PHAN_CHO.value
    occupied = bool(slot.get("dang_trong_bai")) or state == SlotStatus.DANG_CO_XE.value
    if zone_stopped:
        state = SlotStatus.NGUNG_SU_DUNG.value
    elif occupied and state != SlotStatus.NGUNG_SU_DUNG.value:
        state = SlotStatus.DANG_CO_XE.value
    elif registered and state == SlotStatus.TRONG.value:
        state = SlotStatus.DA_PHAN_CHO.value
    return {**slot, "trang_thai_vi_tri": state, "da_dang_ky": registered, "dang_trong_bai": occupied}


def current_parking_overview(data: dict) -> dict:
    zones = {zone["ma_khu_vuc"]: zone for zone in (data.get("zones") or [])
             if zone.get("ma_khu_vuc") and not is_replaced_car_zone(zone)}
    slots = [slot_on_map(slot, zones[slot["ma_khu_vuc"]].get("trang_thai_khu_vuc") == ZoneStatus.NGUNG_SU_DUNG.value)
             for slot in (data.get("slots") or []) if slot.get("ma_khu_vuc") in zones and slot.get("ma_vi_tri")]
    overview = {**data, "zones": list(zones.values()), "slots": slots}
    if "active_parkings" in data:
        overview["active_parkings"] = [row for row in (data["active_parkings"] or []) if row.get("ma_khu_vuc") in zones]
    return overview


def parking_zone_capacity(zone: dict, slots: list[dict], motorcycles: int) -> dict:
    if zone.get("ma_loai_xe") == VehicleTypes.O_TO.value:
        states = Counter(SlotStatus.DANG_CO_XE.value if slot["dang_trong_bai"] else slot["trang_thai_vi_tri"]
                         for slot in slots)
        return {"capacity": len(slots), "occupied": states[SlotStatus.DANG_CO_XE.value],
                "free": states[SlotStatus.TRONG.value], "assigned": states[SlotStatus.DA_PHAN_CHO.value],
                "stopped": states[SlotStatus.NGUNG_SU_DUNG.value]}
    capacity = int(zone.get("tong_so_cho") or 0)
    remaining = max(0, capacity - motorcycles)
    stopped = remaining if zone.get("trang_thai_khu_vuc") == ZoneStatus.NGUNG_SU_DUNG.value else 0
    return {"capacity": capacity, "occupied": motorcycles, "free": remaining - stopped,
            "assigned": 0, "stopped": stopped}


def parking_zone_snapshots(data: dict) -> tuple[dict, dict, dict]:
    slots_by_zone = defaultdict(list)
    for slot in data.get("slots") or []:
        slots_by_zone[slot["ma_khu_vuc"]].append(slot)
    active = Counter(row["ma_khu_vuc"] for row in (data.get("active_parkings") or [])
                     if row.get("ma_khu_vuc") and row.get("ma_loai_xe") == VehicleTypes.XE_MAY.value)
    reported = {zone["code"]: zone for zone in ((data.get("summary") or {}).get("operational") or {}).get("zones", [])}
    zones = {}
    counts = {}
    for zone in data.get("zones") or []:
        code = zone["ma_khu_vuc"]
        motorcycles = active[code] if "active_parkings" in data else int(zone.get("so_xe_dang_gui") or 0)
        counts[code] = reported.get(code) or parking_zone_capacity(zone, slots_by_zone[code], motorcycles)
        zones[code] = {**zone, "ten_khu_vuc": zone.get("ten_khu_vuc") or code,
                       "so_xe_dang_gui": counts[code]["occupied"], "tong_so_cho": counts[code]["capacity"]}
    return zones, slots_by_zone, counts
