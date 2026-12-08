"""Ghép lịch sử cổng và giao dịch ra theo cùng mã lượt gửi."""

import base64
from datetime import datetime, timedelta
from pathlib import Path

from modules.auth_infra_billing.database.reporting import _safe_fetch_all
from modules.core_network.server.services.file_logger import _to_date
from modules.core_network.shared.constants import ParkingHistoryStatus
from modules.core_network.shared.validators import normalize_plate
from server.config import BASE_DIR


def parking_sessions(file_logger, db, *, start_date="", end_date="", stay_id=""):
    filters = {"ma_luot_gui": stay_id} if stay_id else None
    logs = file_logger.query_logs("parking_history", start_date=start_date, end_date=end_date,
                                  filters=filters, limit=0)
    merged = {}
    for row in reversed(logs):
        _merge_event(merged, row)
    for row in recorded_parking_exits(db, start_date, end_date, stay_id):
        _merge_event(merged, row)

    return sorted(merged.values(),
                  key=lambda row: str(row.get("thoi_gian_vao") or row.get("timestamp") or "").replace(" ", "T", 1),
                  reverse=True)


def parking_image_base64(value):
    text = str(value or "").strip()
    if not text:
        return ""
    if text.startswith("data:image/"):
        return text.partition(",")[2]
    try:
        path = BASE_DIR / Path(text)
        if path.is_file():
            return base64.b64encode(path.read_bytes()).decode("ascii")
    except (OSError, ValueError):
        pass
    try:
        base64.b64decode(text, validate=True)
    except ValueError:
        return ""
    return text


def _merge_event(merged, row):
    plate = normalize_plate(str(row.get("bien_so_xe") or ""))
    stay_id = str(row.get("ma_luot_gui") or "")
    key = (stay_id or str(row.get("timestamp") or ""), plate)
    earlier = merged.get(key, {})
    departing = row.get("trang_thai") == ParkingHistoryStatus.DA_RA_BAI.value or bool(row.get("thoi_gian_ra"))
    fields = {k: v for k, v in row.items() if v not in (None, "")}
    if departing:
        combined = {**earlier, **fields}
        combined["trang_thai"] = ParkingHistoryStatus.DA_RA_BAI.value
        combined["thoi_gian_ra"] = row.get("thoi_gian_ra") or earlier.get("thoi_gian_ra") or row.get("timestamp") or ""
        amount = row.get("tien_thu")
        if amount in (None, ""):
            amount = earlier.get("tien_thu")
        combined["tien_thu"] = 0.0 if combined.get("loai_khach") == "cu_dan" else amount
    elif earlier.get("trang_thai") == ParkingHistoryStatus.DA_RA_BAI.value:
        combined = {**fields, **earlier}
    else:
        combined = {**earlier, **fields, "trang_thai": ParkingHistoryStatus.DANG_GUI.value, "tien_thu": None}
    merged[key] = combined


def recorded_parking_exits(db, start_date, end_date, stay_id="", *, strict=False):
    conditions, params = ["TRUE"], []
    if first_day := _to_date(start_date):
        conditions.append("thoi_gian_ra >= %s")
        params.append(first_day)
    if last_day := _to_date(end_date):
        conditions.append("thoi_gian_ra < %s")
        params.append(last_day + timedelta(days=1))
    if stay_id:
        conditions.append("ma_luot_gui = %s")
        params.append(stay_id)
    statement = f"""
        SELECT ma_luot_gui, ma_nhan_vien, thoi_gian_ra, tien_thu, chi_tiet
        FROM giao_dich_ra_theo_ca WHERE {' AND '.join(conditions)}
    """
    rows = db.fetch_all(statement, tuple(params)) if strict else _safe_fetch_all(db, statement, tuple(params))
    for row in rows:
        details = row.get("chi_tiet") or {}
        if not details.get("bien_so_xe"):
            continue
        exited_at = row["thoi_gian_ra"]
        if isinstance(exited_at, datetime):
            exited_at = exited_at.isoformat(timespec="seconds")
        yield {**details, "ma_luot_gui": row["ma_luot_gui"], "thoi_gian_ra": exited_at, "timestamp": exited_at,
               "tien_thu": float(row["tien_thu"]), "ma_nhan_vien_ra": row["ma_nhan_vien"],
               "trang_thai": ParkingHistoryStatus.DA_RA_BAI.value}
