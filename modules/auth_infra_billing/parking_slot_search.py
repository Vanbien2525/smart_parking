"""Tìm vị trí từ danh sách đã kèm thông tin xe."""

import re
from typing import Any


def search_parking_slots(slots: list[dict[str, Any]], keyword: str) -> list[dict[str, Any]]:
    term = keyword.strip().casefold()
    if not term:
        return slots

    compact = re.sub(r"[^a-z0-9]", "", term)
    plate_search = compact and re.fullmatch(r"[a-z0-9.\s-]+", term)
    matches = []
    for slot in slots:
        vehicle = slot.get("vehicle") or {}
        plate = str(vehicle.get("bien_so_xe") or "").casefold()
        fields = (slot.get("ma_vi_tri"), slot.get("ten_vi_tri"), plate, slot.get("can_ho_so_huu"),
                  vehicle.get("ma_can_ho"), slot.get("ma_khu_vuc"), slot.get("ten_khu_vuc"))
        if any(term in str(value or "").casefold() for value in fields) or (
            plate_search and compact in re.sub(r"[^a-z0-9]", "", plate)
        ):
            matches.append(slot)
    return matches
