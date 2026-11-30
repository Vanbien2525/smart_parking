"""Tầng Nghiệp vụ (Service) cho Thống kê Lượt xe, Doanh thu & Tra cứu Lịch sử (M03).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: 1.8 & 1.9 (Thống kê lượt xe, so sánh cư dân vs vãng lai, doanh thu và đối chiếu ảnh vào/ra)
Quy tắc:
- Kế thừa BaseService từ shared.base.
- Kết hợp dữ liệu từ PostgreSQL (báo cáo, thanh toán) và FileLogger (parking_history_*.jsonl).
- Không import PySide6 / GUI, an toàn trên Headless Server.
"""

import base64
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from modules.m03_ui_notify_statistics.models.statistics_repository import (
    StatisticsRepository,
)
from shared.base import BaseService, BusinessError


class StatisticsService(BaseService):
    """Xử lý nghiệp vụ thống kê biểu đồ 1.8 và tra cứu lịch sử 1.9."""

    def __init__(
        self,
        repository: StatisticsRepository,
        file_logger: Any = None,
        state_store: Any = None,
    ) -> None:
        super().__init__(file_logger=file_logger)
        self.repository = repository
        self.state_store = state_store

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
        if self.file_logger is not None and hasattr(self.file_logger, "query_logs"):
            return self.file_logger.query_logs(
                "parking_history",
                start_date=start_date or None,
                end_date=end_date or None,
                filters=filters,
                limit=0,
            )
        return []

    @staticmethod
    def resolve_image_base64(value: Any) -> str:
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
        rel = Path(__file__).resolve().parent.parent.parent.parent / text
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
        raw = []
        if self.file_logger is not None and hasattr(self.file_logger, "query_logs"):
            raw = self.file_logger.query_logs(
                "parking_history",
                start_date=start_date or None,
                end_date=end_date or None,
                limit=0,
            )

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

    # ==========================================================================
    # 1.8.1: THỐNG KÊ LƯỢT XE
    # ==========================================================================
    def get_vehicle_turns(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Thống kê lượt xe vào/ra theo ngày và khu vực."""
        start_date = str(payload.get("start_date") or "").strip()
        end_date = str(payload.get("end_date") or "").strip()
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()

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

        report_rows = self.repository.get_turns_from_reports(
            start_date=start_date,
            end_date=end_date,
            ma_khu_vuc=ma_khu_vuc,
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

    # ==========================================================================
    # 1.8.2: SO SÁNH CƯ DÂN VS VÃNG LAI
    # ==========================================================================
    def get_resident_vs_visitor(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Thống kê so sánh lượt xe Cư dân vs Khách vãng lai theo loại xe và ngày."""
        start_date = str(payload.get("start_date") or "").strip()
        end_date = str(payload.get("end_date") or "").strip()
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        ma_loai_xe = str(payload.get("ma_loai_xe") or "").strip().upper()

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

        report_rows = self.repository.get_resident_vs_visitor_reports(
            start_date=start_date,
            end_date=end_date,
            ma_khu_vuc=ma_khu_vuc,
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

    # ==========================================================================
    # 1.8.3: THỐNG KÊ DOANH THU
    # ==========================================================================
    def get_revenue_statistics(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Thống kê doanh thu theo ngày/tháng tách rõ phí cư dân và vãng lai."""
        start_date = str(payload.get("start_date") or "").strip()
        end_date = str(payload.get("end_date") or "").strip()
        group_by = str(payload.get("group_by") or "day").strip().lower()
        if group_by not in ("day", "month"):
            group_by = "day"
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()

        by_period: Dict[str, Dict[str, Any]] = {}

        def _period_key(date_text: str) -> str:
            d = (date_text or "")[:10]
            if not d:
                return ""
            return d[:7] if group_by == "month" else d

        # 1. Doanh thu phí tháng cư dân (giao_dich_thanh_toan)
        tx_rows = self.repository.get_monthly_resident_revenue(start_date, end_date)
        for tr in tx_rows:
            pk = _period_key(str(tr.get("ngay_gd") or ""))
            if not pk:
                continue
            bucket = by_period.setdefault(
                pk, {"period": pk, "doanh_thu_cu_dan": 0.0, "doanh_thu_vang_lai": 0.0, "tong_doanh_thu": 0.0}
            )
            bucket["doanh_thu_cu_dan"] += float(tr.get("tong_tien") or 0)

        # 2. Doanh thu khách vãng lai
        rep_rows = self.repository.get_visitor_report_revenue(start_date, end_date, ma_khu_vuc)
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

    # ==========================================================================
    # 1.9.1: LỊCH SỬ XE VÀO
    # ==========================================================================
    def get_history_entries(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Xem lịch sử xe vào từ parking_history_*.jsonl."""
        start_date = str(payload.get("start_date") or "").strip()
        end_date = str(payload.get("end_date") or "").strip()
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip()
        bien_so_xe = str(payload.get("bien_so_xe") or "").strip()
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
                    "anh_vao": self.resolve_image_base64(s.get("anh_vao")),
                    "ma_nhan_vien_vao": s.get("ma_nhan_vien_vao"),
                    "trang_thai": s.get("trang_thai") or "dang_gui",
                }
            )
        return {
            "total": len(items),
            "items": items,
        }

    # ==========================================================================
    # 1.9.2: LỊCH SỬ XE RA
    # ==========================================================================
    def get_history_exits(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Xem lịch sử xe đã ra khỏi bãi kèm tiền thu và ảnh ra."""
        start_date = str(payload.get("start_date") or "").strip()
        end_date = str(payload.get("end_date") or "").strip()
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip()
        bien_so_xe = str(payload.get("bien_so_xe") or "").strip()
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
                    "anh_ra": self.resolve_image_base64(s.get("anh_ra")),
                    "ma_nhan_vien_ra": s.get("ma_nhan_vien_ra"),
                    "trang_thai": s.get("trang_thai") or "da_ra_bai",
                }
            )
        return {
            "total": len(items),
            "items": items,
        }

    # ==========================================================================
    # 1.9.3: CHI TIẾT LƯỢT GỬI KÈM 2 ẢNH ĐỐI CHIẾU
    # ==========================================================================
    def get_history_session_detail(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Xem chi tiết lượt gửi theo `ma_luot_gui` kèm 2 ảnh đối chiếu vào/ra."""
        ma_luot_gui = str(payload.get("ma_luot_gui") or "").strip()
        if not ma_luot_gui:
            raise BusinessError("Thiếu `ma_luot_gui` để xem chi tiết lượt gửi.")

        sessions = self._merged_parking_sessions()
        target = next((s for s in sessions if str(s.get("ma_luot_gui") or "") == ma_luot_gui), None)
        if target is None and self.state_store is not None and hasattr(self.state_store, "list_open_visitor_sessions"):
            for v in self.state_store.list_open_visitor_sessions():
                if str(v.get("ma_luot_gui") or "") == ma_luot_gui:
                    target = v
                    break

        if target is None:
            raise BusinessError(f"Không tìm thấy lượt gửi '{ma_luot_gui}'.")

        nv_vao_name = ""
        nv_ra_name = ""
        if target.get("ma_nhan_vien_vao") is not None:
            nv_vao_name = self.repository.get_staff_name(int(target["ma_nhan_vien_vao"]))
        if target.get("ma_nhan_vien_ra") is not None:
            nv_ra_name = self.repository.get_staff_name(int(target["ma_nhan_vien_ra"]))

        detail = {
            **target,
            "anh_vao": self.resolve_image_base64(target.get("anh_vao")),
            "anh_ra": self.resolve_image_base64(target.get("anh_ra")),
            "ten_nhan_vien_vao": nv_vao_name,
            "ten_nhan_vien_ra": nv_ra_name,
            "tien_thu": float(target.get("tien_thu") or 0),
        }
        return {"session": detail}
