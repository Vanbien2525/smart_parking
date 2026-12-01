from modules.auth_infra_billing.database.reporting import _resolve_db, _safe_fetch_all, _safe_fetch_one, collect_parking_capacity
import base64
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.network.router import BusinessError
from modules.core_network.server.models.session_manager import ClientSession, SessionManager
from modules.core_network.server.models.state_store import StateStore
from modules.core_network.shared.constants import SlotStatus, TransactionStatus
from server.config import BASE_DIR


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
                   so_xe_dang_gui, trang_thai_khu_vuc, ly_do_ngung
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
            SELECT pb.ma_vi_tri,
                   pb.ma_can_ho,
                   pb.loai_cho_cap,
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
                    "bien_so_xe": bien_so,
                    "loai_khach": (active or {}).get("loai_khach") or ("cu_dan" if alloc else ""),
                    "ten_chu_xe": ten_chu,
                    "ma_can_ho": ma_can_ho,
                    "thoi_gian_vao": (active or {}).get("thoi_gian_vao") or "",
                }
            )

        cap_summary = collect_parking_capacity(db, self.state_store)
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

    def stats_vehicle_turns(self, start_date, end_date, ma_khu_vuc) -> Dict[str, Any]:
        """1.8.1: Thống kê lượt xe vào/ra theo ngày và khu vực."""

        history_rows = self._query_all_parking_history(start_date, end_date, ma_khu_vuc)
        by_day: Dict[str, Dict[str, Any]] = {}

        for rec in history_rows:
            in_day = str(rec.get("thoi_gian_vao") or rec.get("timestamp") or "")[:10]
            if in_day and self._in_date_range(in_day, start_date, end_date):
                bucket = by_day.setdefault(
                    in_day, {"ngay": in_day, "luot_vao": 0, "luot_ra": 0, "bao_cao_ca": 0}
                )
                bucket["luot_vao"] += 1

            out_raw = rec.get("thoi_gian_ra")
            if out_raw or rec.get("trang_thai") == "da_ra_bai":
                out_day = str(out_raw or rec.get("timestamp") or "")[:10]
                if out_day and self._in_date_range(out_day, start_date, end_date):
                    bucket = by_day.setdefault(
                        out_day, {"ngay": out_day, "luot_vao": 0, "luot_ra": 0, "bao_cao_ca": 0}
                    )
                    bucket["luot_ra"] += 1

        db = self._db()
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

        report_rows = _safe_fetch_all(
            db,
            f"""
            SELECT ngay_ghi_nhan,
                   COALESCE(SUM(so_luot_oto_vang_lai + so_luot_xemay_vang_lai + so_luot_xe_cu_dan), 0) AS tong_luot
            FROM bao_cao_luot_va_thu_phi
            WHERE {" AND ".join(conds)}
            GROUP BY ngay_ghi_nhan
            ORDER BY ngay_ghi_nhan ASC
            """,
            tuple(params),
        )
        for rr in report_rows:
            d = str(rr.get("ngay_ghi_nhan") or "")[:10]
            if not d:
                continue
            rep_turns = int(rr.get("tong_luot") or 0)
            bucket = by_day.setdefault(
                d, {"ngay": d, "luot_vao": 0, "luot_ra": 0, "bao_cao_ca": 0}
            )
            bucket["bao_cao_ca"] += rep_turns
            if bucket["luot_vao"] == 0 and bucket["luot_ra"] == 0 and rep_turns > 0:
                bucket["luot_vao"] = rep_turns
                bucket["luot_ra"] = rep_turns

        series = [by_day[k] for k in sorted(by_day.keys())]
        tong_vao = sum(int(x["luot_vao"]) for x in series)
        tong_ra = sum(int(x["luot_ra"]) for x in series)
        return {
            "start_date": start_date,
            "end_date": end_date,
            "ma_khu_vuc": ma_khu_vuc,
            "tong_luot_vao": tong_vao,
            "tong_luot_ra": tong_ra,
            "tong_luot": tong_vao + tong_ra,
            "series": series,
        }

    def stats_resident_vs_visitor(self, start_date, end_date, ma_khu_vuc, ma_loai_xe) -> Dict[str, Any]:
        """1.8.2: Thống kê so sánh lượt xe Cư dân vs Khách vãng lai theo loại xe và ngày."""

        history_rows = self._query_all_parking_history(start_date, end_date, ma_khu_vuc)
        by_day: Dict[str, Dict[str, int]] = {}

        for rec in history_rows:
            v_type = str(rec.get("ma_loai_xe") or "").upper()
            if ma_loai_xe and v_type != ma_loai_xe:
                continue
            day = str(rec.get("thoi_gian_vao") or rec.get("timestamp") or "")[:10]
            if not day or not self._in_date_range(day, start_date, end_date):
                continue
            b = by_day.setdefault(
                day,
                {
                    "ngay": day,
                    "cu_dan_oto": 0,
                    "cu_dan_xemay": 0,
                    "cu_dan_tong": 0,
                    "vang_lai_oto": 0,
                    "vang_lai_xemay": 0,
                    "vang_lai_tong": 0,
                },
            )
            guest = str(rec.get("loai_khach") or "").lower()
            if guest == "cu_dan":
                if v_type == "XE_MAY":
                    b["cu_dan_xemay"] += 1
                else:
                    b["cu_dan_oto"] += 1
                b["cu_dan_tong"] += 1
            elif guest == "vang_lai":
                if v_type == "XE_MAY":
                    b["vang_lai_xemay"] += 1
                else:
                    b["vang_lai_oto"] += 1
                b["vang_lai_tong"] += 1

        db = self._db()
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

        report_rows = _safe_fetch_all(
            db,
            f"""
            SELECT ngay_ghi_nhan,
                   COALESCE(SUM(so_luot_oto_vang_lai), 0) AS vl_oto,
                   COALESCE(SUM(so_luot_xemay_vang_lai), 0) AS vl_xemay,
                   COALESCE(SUM(so_luot_xe_cu_dan), 0) AS cd_tong
            FROM bao_cao_luot_va_thu_phi
            WHERE {" AND ".join(conds)}
            GROUP BY ngay_ghi_nhan
            ORDER BY ngay_ghi_nhan ASC
            """,
            tuple(params),
        )
        for rr in report_rows:
            day = str(rr.get("ngay_ghi_nhan") or "")[:10]
            if not day:
                continue
            b = by_day.setdefault(
                day,
                {
                    "ngay": day,
                    "cu_dan_oto": 0,
                    "cu_dan_xemay": 0,
                    "cu_dan_tong": 0,
                    "vang_lai_oto": 0,
                    "vang_lai_xemay": 0,
                    "vang_lai_tong": 0,
                },
            )
            rep_vl_oto = int(rr.get("vl_oto") or 0) if ma_loai_xe in ("", "O_TO") else 0
            rep_vl_xm = int(rr.get("vl_xemay") or 0) if ma_loai_xe in ("", "XE_MAY") else 0
            rep_cd = int(rr.get("cd_tong") or 0)
            if rep_vl_oto > b["vang_lai_oto"]:
                b["vang_lai_oto"] = rep_vl_oto
            if rep_vl_xm > b["vang_lai_xemay"]:
                b["vang_lai_xemay"] = rep_vl_xm
            b["vang_lai_tong"] = b["vang_lai_oto"] + b["vang_lai_xemay"]
            if rep_cd > b["cu_dan_tong"]:
                b["cu_dan_tong"] = rep_cd

        series = [by_day[k] for k in sorted(by_day.keys())]
        tong_cd = sum(x["cu_dan_tong"] for x in series)
        tong_vl = sum(x["vang_lai_tong"] for x in series)
        return {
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

    def stats_revenue(self, payload, start_date, end_date, group_by) -> Dict[str, Any]:
        """1.8.3: Thống kê doanh thu theo ngày/tháng tách rõ phí cư dân và vãng lai."""
        if group_by not in ("day", "month"):
            group_by = "day"
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()

        db = self._db()
        by_period: Dict[str, Dict[str, Any]] = {}

        def _period_key(date_text: str) -> str:
            d = (date_text or "")[:10]
            if not d:
                return ""
            return d[:7] if group_by == "month" else d

        # 1. Doanh thu phí tháng cư dân (giao_dich_thanh_toan thành công)
        tx_conds = ["trang_thai_giao_dich = %s"]
        tx_params: List[Any] = [TransactionStatus.THANH_TOAN_THANH_CONG.value]
        if start_date:
            tx_conds.append("DATE(thoi_gian_giao_dich) >= %s")
            tx_params.append(start_date[:10])
        if end_date:
            tx_conds.append("DATE(thoi_gian_giao_dich) <= %s")
            tx_params.append(end_date[:10])

        tx_rows = _safe_fetch_all(
            db,
            f"""
            SELECT DATE(thoi_gian_giao_dich) AS ngay_gd,
                   COALESCE(SUM(so_tien_thanh_toan), 0) AS tong_tien
            FROM giao_dich_thanh_toan
            WHERE {" AND ".join(tx_conds)}
            GROUP BY DATE(thoi_gian_giao_dich)
            ORDER BY ngay_gd ASC
            """,
            tuple(tx_params),
        )
        for tr in tx_rows:
            pk = _period_key(str(tr.get("ngay_gd") or ""))
            if not pk:
                continue
            bucket = by_period.setdefault(
                pk, {"period": pk, "doanh_thu_cu_dan": 0.0, "doanh_thu_vang_lai": 0.0, "tong_doanh_thu": 0.0}
            )
            bucket["doanh_thu_cu_dan"] += float(tr.get("tong_tien") or 0)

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

        rep_rows = _safe_fetch_all(
            db,
            f"""
            SELECT ngay_ghi_nhan,
                   COALESCE(SUM(tong_tien_thu_vang_lai), 0) AS tien_vang_lai
            FROM bao_cao_luot_va_thu_phi
            WHERE {" AND ".join(rep_conds)}
            GROUP BY ngay_ghi_nhan
            ORDER BY ngay_ghi_nhan ASC
            """,
            tuple(rep_params),
        )
        report_visitor_by_period: Dict[str, float] = {}
        for rr in rep_rows:
            pk = _period_key(str(rr.get("ngay_ghi_nhan") or ""))
            if pk:
                report_visitor_by_period[pk] = report_visitor_by_period.get(pk, 0.0) + float(
                    rr.get("tien_vang_lai") or 0
                )

        hist_visitor_by_period: Dict[str, float] = {}
        for rec in self._query_all_parking_history(start_date, end_date, ma_khu_vuc):
            if str(rec.get("loai_khach") or "").lower() != "vang_lai":
                continue
            out_day = str(rec.get("thoi_gian_ra") or rec.get("timestamp") or "")[:10]
            if not out_day or not self._in_date_range(out_day, start_date, end_date):
                continue
            pk = _period_key(out_day)
            if pk:
                hist_visitor_by_period[pk] = hist_visitor_by_period.get(pk, 0.0) + float(
                    rec.get("tien_thu") or 0
                )

        all_vis_periods = set(report_visitor_by_period.keys()) | set(hist_visitor_by_period.keys())
        for pk in all_vis_periods:
            vis_amount = max(
                report_visitor_by_period.get(pk, 0.0),
                hist_visitor_by_period.get(pk, 0.0),
            )
            bucket = by_period.setdefault(
                pk, {"period": pk, "doanh_thu_cu_dan": 0.0, "doanh_thu_vang_lai": 0.0, "tong_doanh_thu": 0.0}
            )
            bucket["doanh_thu_vang_lai"] += vis_amount

        series: List[Dict[str, Any]] = []
        for pk in sorted(by_period.keys()):
            b = by_period[pk]
            b["tong_doanh_thu"] = b["doanh_thu_cu_dan"] + b["doanh_thu_vang_lai"]
            series.append(b)

        total_cd = sum(x["doanh_thu_cu_dan"] for x in series)
        total_vl = sum(x["doanh_thu_vang_lai"] for x in series)
        return {
            "group_by": group_by,
            "start_date": start_date,
            "end_date": end_date,
            "doanh_thu_cu_dan": total_cd,
            "doanh_thu_vang_lai": total_vl,
            "tong_doanh_thu": total_cd + total_vl,
            "series": series,
        }

    @staticmethod
    def _resolve_image_base64(value: Any) -> str:
        """Trả về chuỗi Base64 của ảnh từ raw base64 hoặc đường dẫn file trên đĩa."""
        if not value:
            return ""
        text = str(value).strip()
        if not text:
            return ""
        if text.startswith("data:image/"):
            return text.split(",", 1)[1] if "," in text else text
        candidate = Path(text)
        if candidate.is_file():
            try:
                return base64.b64encode(candidate.read_bytes()).decode("ascii")
            except OSError:
                return ""
        # Nếu nằm tương đối dưới thư mục project/storage
        rel = BASE_DIR / text
        if rel.is_file():
            try:
                return base64.b64encode(rel.read_bytes()).decode("ascii")
            except OSError:
                return ""
        return text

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
        raw = self.file_logger.query_logs(
            "parking_history",
            start_date=start_date or None,
            end_date=end_date or None,
            limit=0,
        )
        # query_logs trả mới nhất trước -> duyệt đảo ngược (cũ -> mới) để dòng mới ghi đè đúng
        merged: Dict[str, Dict[str, Any]] = {}
        for rec in reversed(raw):
            sid = str(rec.get("ma_luot_gui") or "").strip()
            if not sid:
                sid = f"AUTO-{rec.get('bien_so_xe', '')}-{rec.get('timestamp', '')}"
            existing = merged.get(sid, {})
            combined = dict(existing)
            for k, v in rec.items():
                if v not in (None, "") or k not in combined:
                    combined[k] = v
            merged[sid] = combined

        plate_kw = bien_so_xe.strip().upper()
        zone_kw = ma_khu_vuc.strip().upper()
        guest_kw = loai_khach.strip().lower()
        type_kw = ma_loai_xe.strip().upper()

        results: List[Dict[str, Any]] = []
        for item in merged.values():
            if plate_kw and plate_kw not in str(item.get("bien_so_xe") or "").upper():
                continue
            if zone_kw and str(item.get("ma_khu_vuc") or "").upper() != zone_kw:
                continue
            if guest_kw and str(item.get("loai_khach") or "").lower() != guest_kw:
                continue
            if type_kw and str(item.get("ma_loai_xe") or "").upper() != type_kw:
                continue
            results.append(item)

        results.sort(
            key=lambda x: str(x.get("thoi_gian_vao") or x.get("timestamp") or ""),
            reverse=True,
        )
        return results

    def history_entries(self, payload, start_date, end_date, ma_khu_vuc, bien_so_xe) -> Dict[str, Any]:
        """1.9.1: Xem lịch sử xe vào từ parking_history_*.jsonl."""
        loai_khach = str(payload.get("loai_khach") or "").strip()
        ma_loai_xe = str(payload.get("ma_loai_xe") or "").strip()
        limit = int(payload.get("limit") or 200)

        sessions = self._merged_parking_sessions(
            start_date=start_date,
            end_date=end_date,
            ma_khu_vuc=ma_khu_vuc,
            bien_so_xe=bien_so_xe,
            loai_khach=loai_khach,
            ma_loai_xe=ma_loai_xe,
        )
        items: List[Dict[str, Any]] = []
        for s in sessions[:limit]:
            items.append(
                {
                    "ma_luot_gui": s.get("ma_luot_gui") or "",
                    "loai_khach": s.get("loai_khach") or "",
                    "bien_so_xe": s.get("bien_so_xe") or "",
                    "ma_loai_xe": s.get("ma_loai_xe") or "",
                    "ma_khu_vuc": s.get("ma_khu_vuc") or "",
                    "ma_vi_tri": s.get("ma_vi_tri") or "",
                    "thoi_gian_vao": s.get("thoi_gian_vao") or s.get("timestamp") or "",
                    "anh_vao": self._resolve_image_base64(s.get("anh_vao")),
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
            key=lambda x: str(x.get("thoi_gian_ra") or x.get("timestamp") or ""),
            reverse=True,
        )

        items: List[Dict[str, Any]] = []
        for s in exited[:limit]:
            items.append(
                {
                    "ma_luot_gui": s.get("ma_luot_gui") or "",
                    "loai_khach": s.get("loai_khach") or "",
                    "bien_so_xe": s.get("bien_so_xe") or "",
                    "ma_loai_xe": s.get("ma_loai_xe") or "",
                    "ma_khu_vuc": s.get("ma_khu_vuc") or "",
                    "ma_vi_tri": s.get("ma_vi_tri") or "",
                    "thoi_gian_vao": s.get("thoi_gian_vao") or "",
                    "thoi_gian_ra": s.get("thoi_gian_ra") or s.get("timestamp") or "",
                    "tien_thu": float(s.get("tien_thu") or 0),
                    "anh_ra": self._resolve_image_base64(s.get("anh_ra")),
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

        sessions = self._merged_parking_sessions()
        target = next((s for s in sessions if str(s.get("ma_luot_gui") or "") == ma_luot_gui), None)
        if target is None:
            # Kiểm tra thêm trong StateStore phòng trường hợp chưa ghi file log
            for v in self.state_store.list_open_visitor_sessions():
                if str(v.get("ma_luot_gui") or "") == ma_luot_gui:
                    target = v
                    break

        if target is None:
            raise BusinessError(f"Không tìm thấy lượt gửi '{ma_luot_gui}'.")

        db = self._db()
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
            "anh_vao": self._resolve_image_base64(target.get("anh_vao")),
            "anh_ra": self._resolve_image_base64(target.get("anh_ra")),
            "ten_nhan_vien_vao": nv_vao_name,
            "ten_nhan_vien_ra": nv_ra_name,
            "tien_thu": float(target.get("tien_thu") or 0),
        }
        return {"session": detail}
