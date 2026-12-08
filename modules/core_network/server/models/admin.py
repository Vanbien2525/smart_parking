from collections import Counter
from datetime import datetime
from typing import Any, Dict, List
from modules.auth_infra_billing.database.staff_schedule import work_now
from modules.auth_infra_billing.database.reporting import (
    _resolve_db, _safe_fetch_all, _safe_fetch_one, collect_operational_capacity, collect_parking_capacity,
    visitor_price,
)
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.network.router import BusinessError
from modules.core_network.server.models.session_manager import SessionManager
from modules.core_network.server.models.state_store import StateStore
from modules.core_network.shared.admin_logs import account_lock_event, LOG_RESULT_LABELS, log_display_fields, normalize_log_search
from modules.core_network.shared.constants import (
    InvoiceStatus,
    LogLevels,
    ParkingCustomerTypes,
    RequestStatus,
    Roles,
    SlotStatus,
    TransactionStatus,
    VehicleTypes,
    ZoneStatus,
)


class _SessionNotFound(BusinessError):
    error_code = "SESSION_NOT_FOUND"


class AdminDashboardModel:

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

    def system_overview(self) -> Dict[str, Any]:
        probe = _safe_fetch_one(self._db(), "SELECT 1 AS ok")
        try:
            errors = self.file_logger.query_logs("error", filters={"muc_do": LogLevels.ERROR.value}, limit=20)
            fields = ("timestamp", "nguon", "ma_loi", "noi_dung")
            recent_errors = [{key: entry.get(key, "") for key in fields} for entry in errors]
        except (OSError, UnicodeError):
            recent_errors = None
        return {
            "db_connected": bool(probe and probe.get("ok") == 1),
            "connected_sessions": len(self.session_manager.list_sessions()),
            "recent_errors": recent_errors,
        }

    def dashboard_summary(self, raw_ky_thu_thang_nam) -> Dict[str, Any]:
        """Tổng hợp 4 nhóm KPI Dashboard cho Quản lý chung cư (1.1.1 – 1.1.4)."""
        db = self._db()
        now = work_now()
        ky_thu = str(raw_ky_thu_thang_nam or now.strftime("%m/%Y"))
        today_str = now.date().isoformat()

        pending_requests = self._collect_pending_requests(db)
        parking_capacity = collect_parking_capacity(db, self.state_store)
        if parking_capacity["khu_vuc"]:
            parking_capacity["operational"] = collect_operational_capacity(db, self.state_store, parking_capacity["khu_vuc"])
        revenue_summary = self._collect_revenue_summary(db, ky_thu, today_str)
        system_alerts = self._collect_system_alerts(db)
        residents = _safe_fetch_one(db, "SELECT COUNT(*) AS total FROM cu_dan") or {}

        return {
            "generated_at": now.isoformat(timespec="seconds"),
            "db_connected": db is not None,
            "ky_thu_thang_nam": ky_thu,
            "pending_requests": pending_requests,   # 1.1.1
            "parking_capacity": parking_capacity,   # 1.1.2
            "revenue_summary": revenue_summary,     # 1.1.3
            "system_alerts": system_alerts,         # 1.1.4
            "resident_count": residents.get("total"),
            "parking_entries_today": self._collect_daily_entries(today_str),
            "visitor_prices": {
                kind.value: visitor_price(db, kind.value) for kind in VehicleTypes
            } if db is not None else {},
        }

    def _collect_daily_entries(self, today: str) -> Dict[str, int]:
        totals = {kind.value: 0 for kind in ParkingCustomerTypes}
        seen = set()
        for row in self.file_logger.query_logs("parking_history", start_date=today, end_date=today, limit=0):
            stay = row.get("ma_luot_gui")
            kind = row.get("loai_khach")
            if not stay or stay in seen or kind not in totals or str(row.get("thoi_gian_vao") or "")[:10] != today:
                continue
            seen.add(stay)
            totals[kind] += 1
        return totals

    def _collect_pending_requests(self, db: Any) -> Dict[str, Any]:
        """1.1.1 Yêu cầu đang chờ duyệt (đăng ký/sửa/ngừng xe & mua thêm chỗ)."""
        vehicle_reqs = _safe_fetch_all(
            db,
            """
            SELECT COUNT(*) OVER () AS tong_cho_duyet, y.ma_yeu_cau_xe AS ma_yeu_cau,
                   'dang_ky_xe' AS nhom_yeu_cau,
                   y.loai_yeu_cau, y.trang_thai_duyet,
                   y.ngay_gui_yeu_cau AS thoi_gian_gui,
                   cd.ho_ten AS ten_cu_dan,
                   cd.ma_can_ho,
                   pt.bien_so_xe
            FROM yeu_cau_dang_ky_xe y
            JOIN cu_dan cd ON cd.ma_cu_dan = y.ma_cu_dan
            LEFT JOIN phuong_tien pt ON pt.ma_phuong_tien = y.ma_phuong_tien
            WHERE y.trang_thai_duyet = %s
            ORDER BY y.ngay_gui_yeu_cau DESC, y.ma_yeu_cau_xe DESC
            LIMIT 20
            """,
            (RequestStatus.CHO_DUYET.value,),
        )
        slot_reqs = _safe_fetch_all(
            db,
            """
            SELECT COUNT(*) OVER () AS tong_cho_duyet, y.ma_yeu_cau_cho AS ma_yeu_cau,
                   'mua_them_cho' AS nhom_yeu_cau,
                   'mua_them_cho' AS loai_yeu_cau, y.trang_thai_duyet,
                   y.ngay_gui_yeu_cau AS thoi_gian_gui,
                   cd.ho_ten AS ten_cu_dan,
                   y.ma_can_ho,
                   y.nhu_cau_vi_tri AS bien_so_xe
            FROM yeu_cau_mua_them_cho y
            JOIN cu_dan cd ON cd.ma_cu_dan = y.ma_cu_dan
            WHERE y.trang_thai_duyet = %s
            ORDER BY y.ngay_gui_yeu_cau DESC, y.ma_yeu_cau_cho DESC
            LIMIT 20
            """,
            (RequestStatus.CHO_DUYET.value,),
        )
        combined = sorted(
            [*vehicle_reqs, *slot_reqs],
            key=lambda item: str(item.get("thoi_gian_gui") or ""),
            reverse=True,
        )
        vehicle_count = int(vehicle_reqs[0].get("tong_cho_duyet", len(vehicle_reqs))) if vehicle_reqs else 0
        slot_count = int(slot_reqs[0].get("tong_cho_duyet", len(slot_reqs))) if slot_reqs else 0
        return {
            "so_yeu_cau_xe": vehicle_count,
            "so_yeu_cau_mua_cho": slot_count,
            "tong_cho_duyet": vehicle_count + slot_count,
            "items": combined[:20],
        }


    def _collect_revenue_summary(
        self, db: Any, ky_thu: str, today_str: str
    ) -> Dict[str, Any]:
        """1.1.3 Doanh thu và phí cư dân (hóa đơn tháng + giao dịch + vãng lai)."""
        invoice_row = _safe_fetch_one(
            db,
            """
            SELECT
                COALESCE(SUM(tong_tien_phai_thu), 0) AS tong_phai_thu,
                COALESCE(SUM(CASE WHEN trang_thai_hoa_don = %s THEN tong_tien_phai_thu ELSE 0 END), 0) AS da_thu_cu_dan,
                COALESCE(SUM(CASE WHEN trang_thai_hoa_don IN (%s, %s) THEN tong_tien_phai_thu ELSE 0 END), 0) AS con_no_cu_dan,
                COUNT(CASE WHEN trang_thai_hoa_don = %s THEN 1 END) AS so_hoa_don_da_thu,
                COUNT(CASE WHEN trang_thai_hoa_don IN (%s, %s) THEN 1 END) AS so_hoa_don_chua_thu
            FROM hoa_don_thang
            WHERE ky_thu_thang_nam = %s
            """,
            (
                InvoiceStatus.DA_THANH_TOAN.value,
                InvoiceStatus.CHUA_THANH_TOAN.value,
                InvoiceStatus.QUA_HAN.value,
                InvoiceStatus.DA_THANH_TOAN.value,
                InvoiceStatus.CHUA_THANH_TOAN.value,
                InvoiceStatus.QUA_HAN.value,
                ky_thu,
            ),
        )
        visitor_row = _safe_fetch_one(
            db,
            """
            SELECT COALESCE(SUM(tong_tien_thu_vang_lai), 0) AS doanh_thu_vang_lai
            FROM bao_cao_luot_va_thu_phi
            WHERE ngay_ghi_nhan = %s
            """,
            (today_str,),
        )
        tx_month_row = _safe_fetch_one(
            db,
            """
            SELECT COALESCE(SUM(so_tien_thanh_toan), 0) AS tong_giao_dich_thanh_cong
            FROM giao_dich_thanh_toan g
            JOIN hoa_don_thang h ON h.ma_hoa_don = g.ma_hoa_don
            WHERE h.ky_thu_thang_nam = %s AND g.trang_thai_giao_dich = %s
            """,
            (ky_thu, TransactionStatus.THANH_TOAN_THANH_CONG.value),
        )

        da_thu_cu_dan = float((invoice_row or {}).get("da_thu_cu_dan") or 0)
        doanh_thu_vang_lai = float((visitor_row or {}).get("doanh_thu_vang_lai") or 0)
        return {
            "ky_thu_thang_nam": ky_thu,
            "tong_phai_thu_cu_dan": float((invoice_row or {}).get("tong_phai_thu") or 0),
            "da_thu_cu_dan": da_thu_cu_dan,
            "con_no_cu_dan": float((invoice_row or {}).get("con_no_cu_dan") or 0),
            "so_hoa_don_da_thu": int((invoice_row or {}).get("so_hoa_don_da_thu") or 0),
            "so_hoa_don_chua_thu": int((invoice_row or {}).get("so_hoa_don_chua_thu") or 0),
            "tong_giao_dich_thanh_cong": float((tx_month_row or {}).get("tong_giao_dich_thanh_cong") or 0),
            "doanh_thu_vang_lai_hom_nay": doanh_thu_vang_lai,
            "tong_doanh_thu_hien_thi": da_thu_cu_dan + doanh_thu_vang_lai,
        }

    def _collect_system_alerts(self, db: Any) -> Dict[str, Any]:
        """1.1.4 Cảnh báo hệ thống và bãi xe từ error_*.jsonl và khu_vuc/vi_tri_do."""
        recent_logs = self.file_logger.query_logs("error", limit=50)
        alert_items: List[Dict[str, Any]] = []

        for entry in recent_logs:
            level = str(entry.get("muc_do") or LogLevels.INFO.value)
            if level in (LogLevels.WARN.value, LogLevels.ERROR.value):
                alert_items.append(
                    {
                        "timestamp": entry.get("timestamp", ""),
                        "muc_do": level,
                        "nguon": entry.get("nguon", "system"),
                        "ma_loi": entry.get("ma_loi", ""),
                        "noi_dung": entry.get("noi_dung", ""),
                    }
                )

        stopped_zones = _safe_fetch_all(
            db,
            """
            SELECT ma_khu_vuc, ten_khu_vuc, ly_do_ngung
            FROM khu_vuc
            WHERE trang_thai_khu_vuc = %s
            """,
            (ZoneStatus.NGUNG_SU_DUNG.value,),
        )
        for z in stopped_zones:
            alert_items.append(
                {
                    "timestamp": datetime.now().isoformat(timespec="seconds"),
                    "muc_do": LogLevels.WARN.value,
                    "nguon": "khu_vuc",
                    "ma_loi": "ZONE_DISABLED",
                    "noi_dung": f"Khu vực {z.get('ma_khu_vuc')} đang ngừng sử dụng: {z.get('ly_do_ngung') or 'Không rõ lý do'}",
                }
            )

        stopped_slots = _safe_fetch_all(
            db,
            """
            SELECT COUNT(*) OVER () AS tong_vi_tri_ngung, ma_vi_tri, ma_khu_vuc, ly_do_ngung, thoi_gian_cap_nhat
            FROM vi_tri_do
            WHERE trang_thai_vi_tri = %s
            ORDER BY thoi_gian_cap_nhat DESC
            LIMIT 10
            """,
            (SlotStatus.NGUNG_SU_DUNG.value,),
        )
        for s in stopped_slots:
            alert_items.append(
                {
                    "timestamp": str(s.get("thoi_gian_cap_nhat") or ""),
                    "muc_do": LogLevels.WARN.value,
                    "nguon": "vi_tri_do",
                    "ma_loi": "SLOT_DISABLED",
                    "noi_dung": f"Vị trí {s.get('ma_vi_tri')} ({s.get('ma_khu_vuc')}) ngừng sử dụng: {s.get('ly_do_ngung') or 'Bảo trì'}",
                }
            )

        alert_items.sort(key=lambda item: str(item.get("timestamp") or ""), reverse=True)
        levels = Counter(item["muc_do"] for item in alert_items)
        if stopped_slots:
            levels[LogLevels.WARN.value] += int(stopped_slots[0].get("tong_vi_tri_ngung", len(stopped_slots))) - len(stopped_slots)
        return {
            "tong_canh_bao": sum(levels.values()),
            "theo_muc_do": dict(levels),
            "items": alert_items[:25],
        }

    def admin_list_accounts(
        self, raw_vai_tro, raw_only_managers, raw_trang_thai, raw_keyword, raw_ten_dang_nhap
    ) -> Dict[str, Any]:
        """4.2.1 / 4.2.3 / 4.2.4: Admin xem danh sách tài khoản hệ thống (ẩn mat_khau_bam)."""
        db = self._db()
        vai_tro = str(raw_vai_tro or "").strip()
        if raw_only_managers:
            vai_tro = Roles.QUAN_LY.value
        trang_thai = str(raw_trang_thai or "").strip()
        keyword = str(raw_keyword or raw_ten_dang_nhap or "").strip()

        conditions = ["1=1"]
        params: List[Any] = []
        if vai_tro:
            conditions.append("tk.vai_tro = %s")
            params.append(vai_tro)
        if trang_thai:
            conditions.append("tk.trang_thai = %s")
            params.append(trang_thai)
        if keyword:
            like = f"%{keyword}%"
            conditions.append(
                "(tk.ten_dang_nhap ILIKE %s OR COALESCE(cd.ho_ten, nv.ho_ten, '') ILIKE %s "
                "OR COALESCE(cd.email, nv.email, '') ILIKE %s)"
            )
            params.extend([like, like, like])

        where_sql = " AND ".join(conditions)
        rows = _safe_fetch_all(
            db,
            f"""
            SELECT tk.ma_tai_khoan,
                   tk.ten_dang_nhap,
                   tk.vai_tro,
                   tk.trang_thai,
                   tk.ly_do_khoa,
                   tk.ngay_tao,
                   COALESCE(cd.ho_ten, nv.ho_ten, tk.ten_dang_nhap) AS ho_ten,
                   COALESCE(cd.so_dien_thoai, nv.so_dien_thoai, '') AS so_dien_thoai,
                   COALESCE(cd.email, nv.email, '') AS email,
                   cd.ma_can_ho,
                   nv.ma_nhan_vien_code,
                   nv.chuc_vu
            FROM tai_khoan tk
            LEFT JOIN cu_dan cd ON cd.ma_tai_khoan = tk.ma_tai_khoan
            LEFT JOIN nhan_vien nv ON nv.ma_tai_khoan = tk.ma_tai_khoan
            WHERE {where_sql}
            ORDER BY tk.ma_tai_khoan ASC
            """,
            tuple(params),
        )
        return {
            "db_connected": db is not None,
            "total": len(rows),
            "items": rows,
        }

    def admin_get_account(self, ma_tai_khoan) -> Dict[str, Any]:
        """4.2.2 / 4.2.3 / 4.2.4: Admin xem chi tiết tài khoản, trạng thái khóa & đăng nhập gần nhất."""
        if ma_tai_khoan is None:
            raise BusinessError("Thiếu `ma_tai_khoan` để xem chi tiết.")

        db = self._db()
        account = _safe_fetch_one(
            db,
            """
            SELECT tk.ma_tai_khoan,
                   tk.ten_dang_nhap,
                   tk.vai_tro,
                   tk.trang_thai,
                   tk.ly_do_khoa,
                   tk.ngay_tao,
                   COALESCE(cd.ho_ten, nv.ho_ten, tk.ten_dang_nhap) AS ho_ten,
                   COALESCE(cd.so_cccd, nv.so_cccd, '') AS so_cccd,
                   COALESCE(cd.so_dien_thoai, nv.so_dien_thoai, '') AS so_dien_thoai,
                   COALESCE(cd.email, nv.email, '') AS email,
                   cd.ma_cu_dan,
                   cd.ma_can_ho,
                   COALESCE(cd.dia_chi, nv.dia_chi) AS dia_chi,
                   nv.ma_nhan_vien,
                   nv.ma_nhan_vien_code,
                   nv.chuc_vu
            FROM tai_khoan tk
            LEFT JOIN cu_dan cd ON cd.ma_tai_khoan = tk.ma_tai_khoan
            LEFT JOIN nhan_vien nv ON nv.ma_tai_khoan = tk.ma_tai_khoan
            WHERE tk.ma_tai_khoan = %s
            """,
            (int(ma_tai_khoan),),
        )
        if db is not None and account is None:
            raise BusinessError(f"Không tìm thấy tài khoản mã {ma_tai_khoan}.")

        last_login = self.file_logger.get_last_login_for_account(int(ma_tai_khoan))
        active_sessions = [
            s for s in self.session_manager.list_sessions()
            if s.get("ma_tai_khoan") == int(ma_tai_khoan)
        ]
        return {
            "db_connected": db is not None,
            "account": account,
            "last_login": last_login,
            "active_sessions": active_sessions,
        }

    def admin_account_history(self, ma_tai_khoan, start_date, end_date, limit) -> Dict[str, Any]:
        """4.2.5: Tra cứu lịch sử trạng thái (khóa/mở khóa) của tài khoản từ audit_*.jsonl."""

        filters: Dict[str, Any] = {"doi_tuong": "tai_khoan"}
        if ma_tai_khoan is not None and str(ma_tai_khoan).strip() != "":
            filters["ma_doi_tuong"] = int(ma_tai_khoan)

        items = self.file_logger.query_logs(
            "audit",
            start_date=start_date,
            end_date=end_date,
            filters=filters,
            limit=limit,
            predicate=lambda record: account_lock_event(record) is not None,
        )
        self._fill_log_actor_names(items)
        return {
            "total": len(items),
            "items": items,
        }

    def admin_list_sessions(self, vai_tro, ten_dang_nhap, authenticated_only) -> Dict[str, Any]:
        """4.3.1: Xem danh sách các phiên kết nối TCP đang hoạt động trên RAM Server."""
        sessions = self.session_manager.list_sessions(
            vai_tro=vai_tro,
            ten_dang_nhap=ten_dang_nhap,
            authenticated_only=authenticated_only,
        )
        return {
            "total": len(sessions),
            "items": sessions,
        }

    def admin_get_session(self, session_id) -> Dict[str, Any]:
        """4.3.2: Xem chi tiết một phiên kết nối theo `session_id`."""
        if not session_id:
            raise BusinessError("Thiếu `session_id` để xem chi tiết phiên kết nối.")
        target = self.session_manager.session_details(session_id)
        if target is None:
            raise _SessionNotFound("Phiên kết nối đã kết thúc.")
        return {"session": target}

    def admin_query_logs(self, payload, log_type) -> Dict[str, Any]:
        """Truy vấn riêng từng loại hoặc gộp nhật ký thao tác, đăng nhập và lỗi hệ thống."""
        system_log_types = ("audit", "auth", "error")
        if log_type not in (*system_log_types, "all", "parking_history"):
            raise BusinessError(f"Loại nhật ký không hợp lệ: '{log_type}'.")

        start_date = payload.get("start_date")
        end_date = payload.get("end_date")
        limit = int(payload.get("limit") or 200)
        is_system_log = log_type != "parking_history"
        keyword = normalize_log_search(str(payload.get("display_keyword") or "")) if is_system_log else ""
        outcome = str(payload.get("outcome") or "") if is_system_log else ""
        if outcome and outcome not in LOG_RESULT_LABELS:
            raise BusinessError("Bộ lọc kết quả nhật ký không hợp lệ.")
        result_label = LOG_RESULT_LABELS.get(outcome)

        filters: Dict[str, Any] = {}
        for key in (
            "ma_tai_khoan",
            "ten_dang_nhap",
            "vai_tro",
            "loai_thao_tac",
            "doi_tuong",
            "ket_qua",
            "muc_do",
            "nguon",
            "keyword",
        ):
            if payload.get(key) not in (None, ""):
                filters[key] = payload[key]

        def query(kind: str) -> List[Dict[str, Any]]:
            return self.file_logger.query_logs(
                log_type=kind, start_date=start_date, end_date=end_date, filters=filters,
                limit=0 if keyword or outcome else limit,
            )

        if log_type == "all":
            items = [{**item, "log_type": kind} for kind in system_log_types for item in query(kind)]
        else:
            items = query(log_type)

        if keyword:
            self._fill_log_actor_names(items)
        if keyword or outcome:
            matching_items = []
            for item in items:
                kind = item["log_type"] if log_type == "all" else log_type
                fields = log_display_fields(item, kind)
                if result_label and fields["ket_qua"] != result_label:
                    continue
                if keyword and not any(keyword in normalize_log_search(text) for text in fields.values()):
                    continue
                matching_items.append(item)
            items = matching_items

        if log_type == "all":
            items.sort(key=lambda item: str(item.get("timestamp") or "").replace(" ", "T", 1), reverse=True)
        if limit > 0:
            items = items[:limit]
        if is_system_log and not keyword:
            self._fill_log_actor_names(items)
        return {
            "log_type": log_type,
            "total": len(items),
            "items": items,
        }

    def _fill_log_actor_names(self, items: List[Dict[str, Any]]) -> None:
        account_ids = {
            item["ma_tai_khoan"] for item in items
            if not item.get("ho_ten") and isinstance(item.get("ma_tai_khoan"), int)
        }
        if not account_ids:
            return
        accounts = _safe_fetch_all(self._db(), """
            SELECT tk.ma_tai_khoan, COALESCE(cd.ho_ten, nv.ho_ten) AS ho_ten
            FROM tai_khoan tk
            LEFT JOIN cu_dan cd ON cd.ma_tai_khoan = tk.ma_tai_khoan
            LEFT JOIN nhan_vien nv ON nv.ma_tai_khoan = tk.ma_tai_khoan
            WHERE tk.ma_tai_khoan = ANY(%s)
        """, (list(account_ids),))
        names = {row["ma_tai_khoan"]: row["ho_ten"] for row in accounts if row.get("ho_ten")}
        for item in items:
            if not item.get("ho_ten") and isinstance(item.get("ma_tai_khoan"), int):
                name = names.get(item["ma_tai_khoan"])
                if name:
                    item["ho_ten"] = name
