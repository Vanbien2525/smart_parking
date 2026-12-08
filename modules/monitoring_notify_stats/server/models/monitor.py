from modules.auth_infra_billing.database.parking_history import parking_image_base64, parking_sessions, recorded_parking_exits
from modules.auth_infra_billing.database.reporting import (
    _resolve_db, _safe_fetch_all, _safe_fetch_one, collect_operational_capacity, collect_parking_capacity,
)
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from itertools import chain
from typing import Any, Dict, List
from modules.core_network.server.services.file_logger import FileLogger, _to_date
from modules.core_network.server.network.router import BusinessError
from modules.core_network.server.models.session_manager import ClientSession, SessionManager
from modules.core_network.server.models.state_store import StateStore
from modules.core_network.shared.constants import SlotStatus, TransactionStatus, VehicleTypes
from modules.core_network.shared.validators import normalize_plate


def _report_scope(day, row):
    return (day, str(row.get("ma_khu_vuc") or "").upper(),
            str(row.get("ma_nhan_vien_ra") or row.get("ma_nhan_vien") or ""), str(row.get("ca_lam_viec") or ""))


def _unmatched_shift_totals(reports, details):
    """Trừ giao dịch đã có chi tiết rồi chỉ bù phần còn thiếu của từng báo cáo ca."""
    gaps = {scope: max(0, total - details.get(scope, 0)) for scope, total in reports.items()}
    scopes_by_area = defaultdict(list)
    for scope in gaps:
        scopes_by_area[scope[:2]].append(scope)

    # Nhật ký cũ có thể thiếu mã nhân viên hoặc loại ca. Đối chiếu trong cùng ngày và khu vực.
    partial = [(scope, total) for scope, total in details.items() if scope not in reports and not all(scope[2:])]
    for scope, total in sorted(partial, key=lambda item: sum(bool(value) for value in item[0][2:]), reverse=True):
        for candidate in scopes_by_area[scope[:2]]:
            if any(known and known != actual for known, actual in zip(scope[2:], candidate[2:])):
                continue
            covered = min(total, gaps[candidate])
            gaps[candidate] -= covered
            total -= covered
            if not total:
                break
    return gaps


class ParkingMonitorModel:

    def __init__(
        self,
        session_manager: SessionManager,
        file_logger: FileLogger,
        state_store: StateStore,
        db_provider: Any = None,
    ) -> None:
        self.session_manager = session_manager
        self.file_logger = file_logger
        self.state_store = state_store
        self._db_provider = db_provider

    def _db(self) -> Any:
        return _resolve_db(self._db_provider)

    def _collect_active_parking_items(
        self,
        db: Any,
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
            resident_rows = _safe_fetch_all(
                db,
                """
                SELECT ql.ma_quan_ly_xe,
                       ql.ma_phuong_tien,
                       COALESCE(v.ma_khu_vuc, ql.ma_khu_vuc_phan_cong) AS ma_khu_vuc,
                       ql.ma_vi_tri_co_dinh AS ma_vi_tri,
                       ql.thoi_gian_vao,
                       pt.bien_so_xe,
                       pt.ma_loai_xe,
                       pt.ten_hang_dong_xe,
                       pt.mau_xe,
                       cd.ho_ten AS ten_chu_xe,
                       cd.ma_can_ho
                FROM quan_ly_phuong_tien_ra_vao ql
                JOIN phuong_tien pt ON pt.ma_phuong_tien = ql.ma_phuong_tien
                JOIN cu_dan cd ON cd.ma_cu_dan = pt.ma_cu_dan
                LEFT JOIN vi_tri_do v ON v.ma_vi_tri = ql.ma_vi_tri_co_dinh
                WHERE ql.dang_trong_bai = TRUE
                ORDER BY ql.thoi_gian_vao DESC NULLS LAST, pt.bien_so_xe ASC
                """,
            )
            for row in resident_rows:
                items.append(
                    {
                        "ma_luot_gui": f"CD-{row.get('ma_quan_ly_xe')}",
                        "loai_khach": "cu_dan",
                        "bien_so_xe": row.get("bien_so_xe") or "",
                        "ma_loai_xe": row.get("ma_loai_xe") or "",
                        "ma_khu_vuc": row.get("ma_khu_vuc") or "",
                        "ma_vi_tri": row.get("ma_vi_tri") or "",
                        "thoi_gian_vao": str(row.get("thoi_gian_vao") or ""),
                        "ten_chu_xe": row.get("ten_chu_xe") or "",
                        "ma_can_ho": row.get("ma_can_ho") or "",
                        "ten_hang_dong_xe": row.get("ten_hang_dong_xe") or "",
                    }
                )

        if guest_filter in ("", "vang_lai"):
            visitor_rows = self.state_store.list_open_visitor_sessions()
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

    def monitor_active_parkings(
        self, raw_ma_khu_vuc, raw_bien_so_xe, raw_loai_khach, raw_ma_loai_xe
    ) -> Dict[str, Any]:
        """1.6.1: Xem danh sách xe đang gửi trong bãi (cư dân + khách vãng lai)."""
        db = self._db()
        items = self._collect_active_parking_items(
            db,
            ma_khu_vuc=str(raw_ma_khu_vuc or ""),
            bien_so_xe=str(raw_bien_so_xe or ""),
            loai_khach=str(raw_loai_khach or ""),
            ma_loai_xe=str(raw_ma_loai_xe or ""),
        )
        res_cnt = sum(1 for x in items if x.get("loai_khach") == "cu_dan")
        vis_cnt = sum(1 for x in items if x.get("loai_khach") == "vang_lai")
        return {
            "total": len(items),
            "resident_count": res_cnt,
            "visitor_count": vis_cnt,
            "items": items,
        }

    def monitor_available_slots(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.6.2: Xem các chỗ đỗ đang trống (hoặc đã phân chỗ nhưng hiện chưa có xe đỗ)."""
        db = self._db()
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        include_allocated = bool(payload.get("include_allocated", False))
        allowed_statuses = (
            [SlotStatus.TRONG.value, SlotStatus.DA_PHAN_CHO.value]
            if include_allocated
            else [SlotStatus.TRONG.value]
        )

        placeholders = ", ".join(["%s"] * len(allowed_statuses))
        conditions = [f"v.trang_thai_vi_tri IN ({placeholders})"]
        params: List[Any] = list(allowed_statuses)
        if ma_khu_vuc:
            conditions.append("v.ma_khu_vuc = %s")
            params.append(ma_khu_vuc)

        where_sql = " AND ".join(conditions)
        rows = _safe_fetch_all(
            db,
            f"""
            SELECT v.ma_vi_tri,
                   v.ma_khu_vuc,
                   kv.ten_khu_vuc,
                   kv.ma_loai_xe,
                   v.ten_vi_tri,
                   v.nhom_vi_tri,
                   v.trang_thai_vi_tri,
                   v.thoi_gian_cap_nhat
            FROM vi_tri_do v
            JOIN khu_vuc kv ON kv.ma_khu_vuc = v.ma_khu_vuc
            WHERE {where_sql}
            ORDER BY v.ma_khu_vuc ASC, v.ma_vi_tri ASC
            """,
            tuple(params),
        )
        return {
            "total": len(rows),
            "items": rows,
        }

    def monitor_occupied_slots(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.6.3: Xem các vị trí đang có xe kèm biển số & thông tin xe đang đỗ."""
        overview = self.monitor_overview_map(_session, payload)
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

    def monitor_overview_map(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """1.6.4 & 2.6.1 / 2.6.2: Trả về tổng quan khu vực và toàn bộ ô đỗ để render 2D/3D."""
        db = self._db()
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        status_filter = str(payload.get("trang_thai_vi_tri") or "").strip()

        zones = _safe_fetch_all(
            db,
            """
            SELECT ma_khu_vuc, ten_khu_vuc, ma_loai_xe, tong_so_cho,
                   so_xe_dang_gui, trang_thai_khu_vuc, ly_do_ngung, ly_do_hoat_dong_lai
            FROM khu_vuc
            ORDER BY ma_khu_vuc ASC
            """,
        )

        slot_conditions = ["1=1"]
        slot_params: List[Any] = []
        if ma_khu_vuc:
            slot_conditions.append("v.ma_khu_vuc = %s")
            slot_params.append(ma_khu_vuc)
        if status_filter:
            slot_conditions.append("v.trang_thai_vi_tri = %s")
            slot_params.append(status_filter)

        raw_slots = _safe_fetch_all(
            db,
            f"""
            SELECT v.ma_vi_tri,
                   v.ma_khu_vuc,
                   kv.ten_khu_vuc,
                   kv.ma_loai_xe,
                   v.ten_vi_tri,
                   v.nhom_vi_tri,
                   v.trang_thai_vi_tri,
                   v.ly_do_ngung,
                   v.thoi_gian_cap_nhat
            FROM vi_tri_do v
            JOIN khu_vuc kv ON kv.ma_khu_vuc = v.ma_khu_vuc
            WHERE {" AND ".join(slot_conditions)}
            ORDER BY v.ma_khu_vuc ASC, v.ma_vi_tri ASC
            """,
            tuple(slot_params),
        )

        # Map biển số đang đỗ hoặc đã phân chỗ vào từng vị trí
        active_items = self._collect_active_parking_items(db)
        active_by_slot: Dict[str, Dict[str, Any]] = {}
        for item in active_items:
            slot_code = str(item.get("ma_vi_tri") or "").strip()
            if slot_code:
                active_by_slot[slot_code] = item

        alloc_rows = _safe_fetch_all(
            db,
            """
            SELECT pb.ma_phan_bo,
                   pb.ma_vi_tri,
                   pb.ma_can_ho,
                   pb.loai_cho_cap,
                   pb.ngay_cap,
                   pt.bien_so_xe,
                   cd.ho_ten AS ten_chu_xe
            FROM phan_bo_cho_do pb
            LEFT JOIN quan_ly_phuong_tien_ra_vao ql ON ql.ma_vi_tri_co_dinh = pb.ma_vi_tri
            LEFT JOIN phuong_tien pt ON pt.ma_phuong_tien = ql.ma_phuong_tien
            LEFT JOIN cu_dan cd ON cd.ma_cu_dan = pt.ma_cu_dan
            WHERE pb.trang_thai_su_dung = 'dang_hieu_luc'
            """,
        )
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
                    "da_dang_ky": alloc is not None or st == SlotStatus.DA_PHAN_CHO.value,
                    "ma_phan_bo": (alloc or {}).get("ma_phan_bo"),
                    "can_ho_duoc_cap": (alloc or {}).get("ma_can_ho") or "",
                    "loai_cho_cap": (alloc or {}).get("loai_cho_cap") or "",
                    "ngay_cap": (alloc or {}).get("ngay_cap"),
                    "dang_trong_bai": active is not None,
                    "bien_so_xe": bien_so,
                    "loai_khach": (active or {}).get("loai_khach") or ("cu_dan" if alloc else ""),
                    "ten_chu_xe": ten_chu,
                    "ma_can_ho": ma_can_ho,
                    "thoi_gian_vao": (active or {}).get("thoi_gian_vao") or "",
                }
            )

        cap_summary = collect_parking_capacity(db, self.state_store)
        summary = {
            "tong_suc_chua": cap_summary.get("tong_suc_chua", 0),
            "tong_xe_dang_gui": cap_summary.get("tong_xe_dang_gui", 0),
            "xe_cu_dan_dang_gui": cap_summary.get("xe_cu_dan_dang_gui", 0),
            "xe_vang_lai_dang_gui": cap_summary.get("xe_vang_lai_dang_gui", 0),
            "cho_con_trong": cap_summary.get("cho_con_trong", 0),
            **counts,
        }
        if payload.get("include_capacity"):
            summary["operational"] = collect_operational_capacity(db, self.state_store, zones) if zones else {}
        return {
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "zones": zones,
            "slots": enriched_slots,
            "active_parkings": active_items,
            "summary": summary,
        }

    @staticmethod
    def _in_date_range(day_str: str, start_date: str, end_date: str) -> bool:
        d = (day_str or "")[:10]
        if not d:
            return False
        if start_date and d < start_date[:10]:
            return False
        if end_date and d > end_date[:10]:
            return False
        return True

    def _query_all_parking_history(
        self,
        start_date: str = "",
        end_date: str = "",
        ma_khu_vuc: str = "",
    ) -> List[Dict[str, Any]]:
        filters: Dict[str, Any] = {}
        if ma_khu_vuc:
            filters["ma_khu_vuc"] = ma_khu_vuc
        return self.file_logger.query_logs(
            "parking_history",
            start_date=start_date or None,
            end_date=end_date or None,
            filters=filters,
            limit=0,
        )

    @staticmethod
    def _event_hour(stamp: str) -> int | None:
        if len(stamp) < 16:
            return None
        try:
            return datetime.fromisoformat(stamp).hour
        except ValueError:
            return None

    def _statistics_events(self, db, start_date, end_date, ma_khu_vuc, ma_loai_xe):
        records = chain(recorded_parking_exits(db, start_date, end_date, strict=True),
                        self._query_all_parking_history(start_date, end_date, ma_khu_vuc))
        recorded_entries = set()
        for row in records:
            if ma_khu_vuc and str(row.get("ma_khu_vuc") or "").upper() != ma_khu_vuc:
                continue
            if ma_loai_xe and str(row.get("ma_loai_xe") or "").upper() != ma_loai_xe:
                continue
            entered = row.get("thoi_gian_vao") or (row.get("timestamp") if row.get("trang_thai") == "dang_gui" else "")
            if entered:
                recorded_entries.add((normalize_plate(str(row.get("bien_so_xe") or "")), str(entered).replace(" ", "T", 1)[:19]))
            yield row

        for active in self._collect_active_parking_items(db, ma_khu_vuc=ma_khu_vuc, ma_loai_xe=ma_loai_xe):
            stamp = str(active.get("thoi_gian_vao") or "").replace(" ", "T", 1)[:19]
            key = (normalize_plate(active["bien_so_xe"]), stamp)
            if key[0] and self._in_date_range(stamp, start_date, end_date) and key not in recorded_entries:
                yield active

    def stats_vehicle_turns(self, start_date, end_date, ma_khu_vuc, ma_loai_xe="", *, include_hourly=False) -> Dict[str, Any]:
        """1.8.1: Thống kê lượt xe vào/ra theo ngày, khu vực và loại xe."""

        db = self._db()
        by_day: Dict[str, Dict[str, Any]] = {}
        hourly = []
        if include_hourly and start_date == end_date and _to_date(start_date):
            hourly = [{"gio": hour, "luot_vao": 0, "luot_ra": 0} for hour in range(24)]
        entries = set()
        exits = set()
        exit_details = defaultdict(int)

        for rec in self._statistics_events(db, start_date, end_date, ma_khu_vuc, ma_loai_xe):
            stay = rec.get("ma_luot_gui")
            state = rec.get("trang_thai")
            timestamp = rec.get("timestamp")
            entered = rec.get("thoi_gian_vao") or (timestamp if state == "dang_gui" else "")
            exited = rec.get("thoi_gian_ra") or (timestamp if state == "da_ra_bai" else "")
            for field, stamp, seen in (("luot_vao", entered, entries), ("luot_ra", exited, exits)):
                stamp = str(stamp or "")
                if (stay and stay in seen) or not self._in_date_range(stamp, start_date, end_date):
                    continue
                day = stamp[:10]
                bucket = by_day.setdefault(day, {"ngay": day, "luot_vao": 0, "luot_ra": 0, "bao_cao_ca": 0})
                bucket[field] += 1
                if field == "luot_ra" and (not ma_loai_xe or rec.get("loai_khach") == "vang_lai"):
                    exit_details[_report_scope(day, rec)] += 1
                if stay:
                    seen.add(stay)
                if hourly and (hour := self._event_hour(stamp)) is not None:
                    hourly[hour][field] += 1

        conds = ["1=1"]
        params: List[Any] = []
        if start_date:
            conds.append("ngay_ghi_nhan >= %s")
            params.append(start_date[:10])
        if end_date:
            conds.append("ngay_ghi_nhan <= %s")
            params.append(end_date[:10])
        if ma_khu_vuc:
            conds.append("ma_khu_vuc = %s")
            params.append(ma_khu_vuc)

        report_turns = {
            VehicleTypes.O_TO.value: "so_luot_oto_vang_lai",
            VehicleTypes.XE_MAY.value: "so_luot_xemay_vang_lai",
        }.get(ma_loai_xe, "so_luot_oto_vang_lai + so_luot_xemay_vang_lai + so_luot_xe_cu_dan")
        report_rows = db.fetch_all(
            f"""
            SELECT ngay_ghi_nhan, ma_khu_vuc, ma_nhan_vien, ca_lam_viec,
                   COALESCE(SUM({report_turns}), 0) AS tong_luot
            FROM bao_cao_luot_va_thu_phi
            WHERE {" AND ".join(conds)}
            GROUP BY ngay_ghi_nhan, ma_khu_vuc, ma_nhan_vien, ca_lam_viec
            ORDER BY ngay_ghi_nhan ASC
            """,
            tuple(params),
        )
        reports = {}
        for rr in report_rows:
            d = str(rr.get("ngay_ghi_nhan") or "")[:10]
            if not d:
                continue
            rep_turns = int(rr.get("tong_luot") or 0)
            bucket = by_day.setdefault(
                d, {"ngay": d, "luot_vao": 0, "luot_ra": 0, "bao_cao_ca": 0}
            )
            bucket["bao_cao_ca"] += rep_turns
            reports[_report_scope(d, rr)] = rep_turns
        for scope, gap in _unmatched_shift_totals(reports, exit_details).items():
            by_day[scope[0]]["luot_ra"] += gap

        series = [by_day[k] for k in sorted(by_day.keys())]
        tong_vao = sum(int(x["luot_vao"]) for x in series)
        tong_ra = sum(int(x["luot_ra"]) for x in series)
        result = {
            "start_date": start_date,
            "end_date": end_date,
            "ma_khu_vuc": ma_khu_vuc,
            "tong_luot_vao": tong_vao,
            "tong_luot_ra": tong_ra,
            "tong_luot": tong_vao + tong_ra,
            "series": series,
        }
        if hourly:
            result["hourly_series"] = hourly
        return result

    def stats_resident_vs_visitor(self, start_date, end_date, ma_khu_vuc, ma_loai_xe, *, include_hourly=False) -> Dict[str, Any]:
        """1.8.2: Thống kê lượt gửi theo thời điểm vào bãi, nhóm khách và loại xe."""

        db = self._db()
        by_day: Dict[str, Dict[str, int]] = {}
        types = {VehicleTypes.O_TO.value: "oto", VehicleTypes.XE_MAY.value: "xemay"}
        count_fields = dict.fromkeys(("cu_dan_oto", "cu_dan_xemay", "cu_dan_tong",
                                      "vang_lai_oto", "vang_lai_xemay", "vang_lai_tong"), 0)
        hourly = []
        if include_hourly and start_date == end_date and _to_date(start_date):
            hourly = [{"gio": hour, **count_fields} for hour in range(24)]
        seen_entries = set()

        for rec in self._statistics_events(db, start_date, end_date, ma_khu_vuc, ma_loai_xe):
            v_type = str(rec.get("ma_loai_xe") or "").upper()
            guest = str(rec.get("loai_khach") or "").lower()
            if guest not in ("cu_dan", "vang_lai"):
                continue
            stay = rec.get("ma_luot_gui")
            state = rec.get("trang_thai")
            stamp = str(rec.get("thoi_gian_vao") or (rec.get("timestamp") if state == "dang_gui" else "") or "")
            day = stamp[:10]
            kind = types.get(v_type)
            field = f"{guest}_{kind}" if kind else None
            if not self._in_date_range(day, start_date, end_date) or (stay and stay in seen_entries):
                continue
            if stay:
                seen_entries.add(stay)
            bucket = by_day.setdefault(day, {"ngay": day, **count_fields})
            hour = self._event_hour(stamp) if hourly else None
            for target in (bucket,) if hour is None else (bucket, hourly[hour]):
                target[f"{guest}_tong"] += 1
                if field:
                    target[field] += 1

        series = [by_day[k] for k in sorted(by_day.keys())]
        tong_cd = sum(x["cu_dan_tong"] for x in series)
        tong_vl = sum(x["vang_lai_tong"] for x in series)
        result = {
            "start_date": start_date,
            "end_date": end_date,
            "ma_khu_vuc": ma_khu_vuc,
            "ma_loai_xe": ma_loai_xe,
            "cu_dan_oto": sum(x["cu_dan_oto"] for x in series),
            "cu_dan_xemay": sum(x["cu_dan_xemay"] for x in series),
            "tong_cu_dan": tong_cd,
            "vang_lai_oto": sum(x["vang_lai_oto"] for x in series),
            "vang_lai_xemay": sum(x["vang_lai_xemay"] for x in series),
            "tong_vang_lai": tong_vl,
            "series": series,
        }
        if hourly:
            result["hourly_series"] = hourly
        return result

    def stats_revenue(self, payload, start_date, end_date, group_by) -> Dict[str, Any]:
        """Thống kê doanh thu theo giờ, ngày hoặc tháng cho cư dân và vãng lai."""
        if group_by not in ("hour", "day", "month"):
            group_by = "day"
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        ma_loai_xe = str(payload.get("ma_loai_xe") or "").strip().upper()

        db = self._db()
        zero = Decimal("0")
        residents: Dict[str, Decimal] = defaultdict(Decimal)
        visitors: Dict[str, Decimal] = defaultdict(Decimal)

        def _period_key(date_text: str) -> str:
            if group_by == "hour":
                hour = self._event_hour(date_text)
                return f"{date_text[:10]}T{hour:02d}:00" if hour is not None else ""
            return date_text[:7] if group_by == "month" else date_text[:10]

        # 1. Doanh thu phí tháng cư dân (giao_dich_thanh_toan thành công)
        tx_conds = ["trang_thai_giao_dich = %s"]
        tx_params: List[Any] = [TransactionStatus.THANH_TOAN_THANH_CONG.value]
        if start_date:
            tx_conds.append("DATE(thoi_gian_giao_dich) >= %s")
            tx_params.append(start_date[:10])
        if end_date:
            tx_conds.append("DATE(thoi_gian_giao_dich) <= %s")
            tx_params.append(end_date[:10])

        tx_period = "DATE_TRUNC('hour', thoi_gian_giao_dich)" if group_by == "hour" else "DATE(thoi_gian_giao_dich)"
        tx_rows = db.fetch_all(
            f"""
            SELECT {tx_period} AS ngay_gd,
                   COALESCE(SUM(so_tien_thanh_toan), 0) AS tong_tien
            FROM giao_dich_thanh_toan
            WHERE {" AND ".join(tx_conds)}
            GROUP BY {tx_period}
            ORDER BY ngay_gd ASC
            """,
            tuple(tx_params),
        )
        for tr in tx_rows:
            pk = _period_key(str(tr.get("ngay_gd") or ""))
            if not pk:
                continue
            residents[pk] += Decimal(str(tr.get("tong_tien") or 0))

        # 2. Doanh thu khách vãng lai (bao_cao_luot_va_thu_phi + fallback parking_history)
        rep_conds = ["1=1"]
        rep_params: List[Any] = []
        if start_date:
            rep_conds.append("ngay_ghi_nhan >= %s")
            rep_params.append(start_date[:10])
        if end_date:
            rep_conds.append("ngay_ghi_nhan <= %s")
            rep_params.append(end_date[:10])
        if ma_khu_vuc:
            rep_conds.append("ma_khu_vuc = %s")
            rep_params.append(ma_khu_vuc)
        # Tổng tiền ca chỉ phân loại được khi toàn bộ lượt vãng lai thuộc cùng một loại xe.
        if ma_loai_xe == VehicleTypes.O_TO.value:
            rep_conds.extend(("so_luot_oto_vang_lai > 0", "so_luot_xemay_vang_lai = 0"))
        elif ma_loai_xe == VehicleTypes.XE_MAY.value:
            rep_conds.extend(("so_luot_xemay_vang_lai > 0", "so_luot_oto_vang_lai = 0"))

        rep_rows = db.fetch_all(
            f"""
            SELECT ngay_ghi_nhan, ma_khu_vuc, ma_nhan_vien, ca_lam_viec,
                   COALESCE(SUM(tong_tien_thu_vang_lai), 0) AS tien_vang_lai
            FROM bao_cao_luot_va_thu_phi
            WHERE {" AND ".join(rep_conds)}
            GROUP BY ngay_ghi_nhan, ma_khu_vuc, ma_nhan_vien, ca_lam_viec
            ORDER BY ngay_ghi_nhan ASC
            """,
            tuple(rep_params),
        )
        reports = {}
        for rr in rep_rows:
            day = str(rr.get("ngay_ghi_nhan") or "")[:10]
            if day:
                reports[_report_scope(day, rr)] = Decimal(str(rr.get("tien_vang_lai") or 0))

        payments = defaultdict(Decimal)
        visitor_without_hour = zero
        for rec in self._visitor_payments(db, start_date, end_date, ma_khu_vuc, ma_loai_xe):
            timestamp = str(rec.get("thoi_gian_ra") or rec.get("timestamp") or "")
            day = timestamp[:10]
            amount = Decimal(str(rec.get("tien_thu") or 0))
            payments[_report_scope(day, rec)] += amount
            if period := _period_key(timestamp):
                visitors[period] += amount
            else:
                visitor_without_hour += amount
        for scope, amount in _unmatched_shift_totals(reports, payments).items():
            if not amount:
                continue
            if group_by == "hour":
                visitor_without_hour += amount
            else:
                visitors[_period_key(scope[0])] += amount

        series = []
        for period in sorted(residents.keys() | visitors.keys()):
            resident = residents.get(period, zero)
            visitor = visitors.get(period, zero)
            series.append({"period": period, "doanh_thu_cu_dan": float(resident), "doanh_thu_vang_lai": float(visitor),
                           "tong_doanh_thu": float(resident + visitor)})

        total_cd = sum(residents.values())
        total_vl = sum(visitors.values()) + visitor_without_hour
        result = {
            "group_by": group_by,
            "start_date": start_date,
            "end_date": end_date,
            "doanh_thu_cu_dan": float(total_cd),
            "doanh_thu_vang_lai": float(total_vl),
            "tong_doanh_thu": float(total_cd + total_vl),
            "series": series,
        }
        if group_by == "hour":
            result["doanh_thu_vang_lai_chua_ro_gio"] = float(visitor_without_hour)
        return result

    def _visitor_payments(self, db, start_date, end_date, ma_khu_vuc, ma_loai_xe):
        conditions = ["chi_tiet->>'loai_khach' = 'vang_lai'"]
        params: List[Any] = []
        if start_date:
            conditions.append("thoi_gian_ra >= %s::date")
            params.append(start_date[:10])
        if end_date:
            conditions.append("thoi_gian_ra < %s::date + INTERVAL '1 day'")
            params.append(end_date[:10])
        if ma_khu_vuc:
            conditions.append("chi_tiet->>'ma_khu_vuc' = %s")
            params.append(ma_khu_vuc)
        if ma_loai_xe:
            conditions.append("chi_tiet->>'ma_loai_xe' = %s")
            params.append(ma_loai_xe)
        ledger = db.fetch_all(
            f"""
            SELECT ma_luot_gui, thoi_gian_ra, tien_thu, ma_nhan_vien,
                   chi_tiet->>'ma_khu_vuc' AS ma_khu_vuc, chi_tiet->>'ca_lam_viec' AS ca_lam_viec
            FROM giao_dich_ra_theo_ca
            WHERE {" AND ".join(conditions)}
            """,
            tuple(params),
        )
        seen = {row["ma_luot_gui"] for row in ledger}
        yield from ledger
        for rec in self._query_all_parking_history(start_date, end_date, ma_khu_vuc):
            if rec.get("loai_khach") != "vang_lai" or rec.get("trang_thai") != "da_ra_bai":
                continue
            if ma_loai_xe and rec.get("ma_loai_xe") != ma_loai_xe:
                continue
            stay_id = rec.get("ma_luot_gui")
            if stay_id and stay_id in seen:
                continue
            timestamp = str(rec.get("thoi_gian_ra") or rec.get("timestamp") or "")
            if not self._in_date_range(timestamp, start_date, end_date):
                continue
            if stay_id:
                seen.add(stay_id)
            yield rec

    def _merged_parking_sessions(
        self,
        start_date: str = "",
        end_date: str = "",
        ma_khu_vuc: str = "",
        bien_so_xe: str = "",
        loai_khach: str = "",
        ma_loai_xe: str = "",
    ) -> List[Dict[str, Any]]:
        """Gộp các dòng log `dang_gui` và `da_ra_bai` cùng `ma_luot_gui` thành bản ghi đầy đủ."""
        sessions = parking_sessions(self.file_logger, self._db(), start_date=start_date, end_date=end_date)
        plate_kw = normalize_plate(bien_so_xe).replace("-", "").replace(".", "")
        zone_kw = ma_khu_vuc.strip().upper()
        guest_kw = loai_khach.strip().lower()
        type_kw = ma_loai_xe.strip().upper()

        results: List[Dict[str, Any]] = []
        for item in sessions:
            if plate_kw and plate_kw not in normalize_plate(str(item.get("bien_so_xe") or "")).replace("-", "").replace(".", ""):
                continue
            if zone_kw and str(item.get("ma_khu_vuc") or "").upper() != zone_kw:
                continue
            if guest_kw and str(item.get("loai_khach") or "").lower() != guest_kw:
                continue
            if type_kw and str(item.get("ma_loai_xe") or "").upper() != type_kw:
                continue
            results.append(item)

        return results

    def history_entries(self, payload, start_date, end_date, ma_khu_vuc, bien_so_xe) -> Dict[str, Any]:
        """1.9.1: Xem lịch sử xe vào từ parking_history_*.jsonl."""
        loai_khach = str(payload.get("loai_khach") or "").strip()
        ma_loai_xe = str(payload.get("ma_loai_xe") or "").strip()
        limit = int(payload.get("limit") or 200)
        include_images = payload.get("include_images", True)

        sessions = self._merged_parking_sessions(
            start_date=start_date,
            ma_khu_vuc=ma_khu_vuc,
            bien_so_xe=bien_so_xe,
            loai_khach=loai_khach,
            ma_loai_xe=ma_loai_xe,
        )
        # Ngày lọc theo lần vào; lần ra của cùng lượt có thể được ghi ở tệp ngày sau.
        first_day, last_day = _to_date(start_date), _to_date(end_date)
        matching_entries = []
        for s in sessions:
            entry_time = s.get("thoi_gian_vao") or s.get("timestamp") or ""
            entry_day = _to_date(entry_time)
            if entry_day and ((first_day and entry_day < first_day) or (last_day and entry_day > last_day)):
                continue
            matching_entries.append((s, entry_time))

        items: List[Dict[str, Any]] = []
        for s, entry_time in matching_entries[:limit]:
            departed = s.get("trang_thai") == "da_ra_bai" or bool(s.get("thoi_gian_ra"))
            paid = s.get("tien_thu")
            items.append(
                {
                    "ma_luot_gui": s.get("ma_luot_gui") or "",
                    "loai_khach": s.get("loai_khach") or "",
                    "bien_so_xe": s.get("bien_so_xe") or "",
                    "ma_loai_xe": s.get("ma_loai_xe") or "",
                    "ma_khu_vuc": s.get("ma_khu_vuc") or "",
                    "ten_khu_vuc": s.get("ten_khu_vuc") or "",
                    "ma_vi_tri": s.get("ma_vi_tri") or "",
                    "thoi_gian_vao": entry_time,
                    "thoi_gian_ra": (s.get("thoi_gian_ra") or s.get("timestamp") or "") if departed else "",
                    "tien_thu": float(paid) if departed and paid not in (None, "") else None,
                    "anh_vao": parking_image_base64(s.get("anh_vao")) if include_images else "",
                    "ma_nhan_vien_vao": s.get("ma_nhan_vien_vao"),
                    "trang_thai": s.get("trang_thai") or "dang_gui",
                }
            )
        return {
            "total": len(items),
            "items": items,
        }

    def history_exits(self, payload, start_date, end_date, ma_khu_vuc, bien_so_xe) -> Dict[str, Any]:
        """1.9.2: Xem lịch sử xe đã ra khỏi bãi kèm tiền thu và nhân viên xác nhận."""
        loai_khach = str(payload.get("loai_khach") or "").strip()
        ma_loai_xe = str(payload.get("ma_loai_xe") or "").strip()
        limit = int(payload.get("limit") or 200)
        include_images = payload.get("include_images", True)

        sessions = self._merged_parking_sessions(
            start_date=start_date,
            end_date=end_date,
            ma_khu_vuc=ma_khu_vuc,
            bien_so_xe=bien_so_xe,
            loai_khach=loai_khach,
            ma_loai_xe=ma_loai_xe,
        )
        exited = [
            s
            for s in sessions
            if s.get("trang_thai") == "da_ra_bai" or bool(s.get("thoi_gian_ra"))
        ]
        exited.sort(
            key=lambda x: str(x.get("thoi_gian_ra") or x.get("timestamp") or "").replace(" ", "T", 1),
            reverse=True,
        )

        items: List[Dict[str, Any]] = []
        for s in exited[:limit]:
            paid = s.get("tien_thu")
            items.append(
                {
                    "ma_luot_gui": s.get("ma_luot_gui") or "",
                    "loai_khach": s.get("loai_khach") or "",
                    "bien_so_xe": s.get("bien_so_xe") or "",
                    "ma_loai_xe": s.get("ma_loai_xe") or "",
                    "ma_khu_vuc": s.get("ma_khu_vuc") or "",
                    "ten_khu_vuc": s.get("ten_khu_vuc") or "",
                    "ma_vi_tri": s.get("ma_vi_tri") or "",
                    "thoi_gian_vao": s.get("thoi_gian_vao") or "",
                    "thoi_gian_ra": s.get("thoi_gian_ra") or s.get("timestamp") or "",
                    "tien_thu": float(paid) if paid not in (None, "") else None,
                    "anh_ra": parking_image_base64(s.get("anh_ra")) if include_images else "",
                    "ma_nhan_vien_ra": s.get("ma_nhan_vien_ra"),
                    "trang_thai": s.get("trang_thai") or "da_ra_bai",
                }
            )
        return {
            "total": len(items),
            "items": items,
        }

    def history_session_detail(self, ma_luot_gui) -> Dict[str, Any]:
        """1.9.3: Xem chi tiết lượt gửi theo `ma_luot_gui` kèm 2 ảnh đối chiếu vào/ra."""
        if not ma_luot_gui:
            raise BusinessError("Thiếu `ma_luot_gui` để xem chi tiết lượt gửi.")

        db = self._db()
        sessions = parking_sessions(self.file_logger, db, stay_id=ma_luot_gui)
        target = next((s for s in sessions if str(s.get("ma_luot_gui") or "") == ma_luot_gui), None)
        if target is None:
            # Kiểm tra thêm trong StateStore phòng trường hợp chưa ghi file log
            for v in self.state_store.list_open_visitor_sessions():
                if str(v.get("ma_luot_gui") or "") == ma_luot_gui:
                    target = v
                    break

        if target is None:
            raise BusinessError(f"Không tìm thấy lượt gửi '{ma_luot_gui}'.")

        nv_vao_name = ""
        nv_ra_name = ""
        if target.get("ma_nhan_vien_vao") is not None:
            row_v = _safe_fetch_one(
                db,
                "SELECT ho_ten FROM nhan_vien WHERE ma_nhan_vien = %s",
                (int(target["ma_nhan_vien_vao"]),),
            )
            nv_vao_name = str((row_v or {}).get("ho_ten") or "")
        if target.get("ma_nhan_vien_ra") is not None:
            row_r = _safe_fetch_one(
                db,
                "SELECT ho_ten FROM nhan_vien WHERE ma_nhan_vien = %s",
                (int(target["ma_nhan_vien_ra"]),),
            )
            nv_ra_name = str((row_r or {}).get("ho_ten") or "")

        detail = {
            **target,
            "anh_vao": parking_image_base64(target.get("anh_vao")),
            "anh_ra": parking_image_base64(target.get("anh_ra")),
            "ten_nhan_vien_vao": nv_vao_name,
            "ten_nhan_vien_ra": nv_ra_name,
            "tien_thu": float(target["tien_thu"]) if target.get("tien_thu") is not None else None,
        }
        return {"session": detail}
