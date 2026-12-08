from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List
from modules.auth_infra_billing.database.reporting import monthly_prices, visitor_price
from modules.auth_infra_billing.database.staff_schedule import work_now
from modules.auth_infra_billing.parking_slot_search import search_parking_slots
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.network.router import BusinessError
from modules.core_network.server.models.state_store import StateStore
from modules.core_network.shared.constants import (
    MONTHLY_RATE_VEHICLES,
    PricingGroups,
    PricingStatus,
    PricingUnits,
    SlotGroups,
    SlotStatus,
    VehicleTypes,
    ZoneStatus,
    ZONE_STATUS_REASON_MAX_LENGTH,
)


def _resolve_db(db_provider: Any = None) -> Any:
    if db_provider is not None:
        return db_provider
    from modules.auth_infra_billing.database import db as default_db

    return default_db


def _pricing_fee(value: Any) -> float:
    try:
        fee = Decimal(str(value))
    except InvalidOperation as exc:
        raise BusinessError("Mức phí phải là số hợp lệ.") from exc
    if not fee.is_finite() or not 0 <= fee <= Decimal("9999999999.99"):
        raise BusinessError("Mức phí phải là số không âm và nằm trong giới hạn cho phép.")
    if fee != fee.quantize(Decimal("0.01")):
        raise BusinessError("Mức phí chỉ được có tối đa hai chữ số thập phân.")
    return float(fee)


def _pricing_start(value: Any) -> datetime:
    try:
        start = datetime.fromisoformat(str(value))
    except ValueError as exc:
        raise BusinessError("Thời điểm bắt đầu áp dụng bảng giá không hợp lệ.") from exc
    if start.tzinfo is not None:
        return start.astimezone(timezone(timedelta(hours=7))).replace(tzinfo=None)
    return start


class InfraPricingModel:

    def __init__(self, file_logger: FileLogger, db_provider: Any = None, *, state_store: StateStore | None = None) -> None:
        self.file_logger = file_logger
        self._db_provider = db_provider
        self._state_store = state_store

    def _db(self) -> Any:
        return _resolve_db(self._db_provider)

    def create_zone(self, session, payload, ma_khu_vuc, ten_khu_vuc, ma_loai_xe) -> Dict[str, Any]:
        """1.4.5: Thêm khu vực đỗ xe mới."""
        if not ma_khu_vuc or not ten_khu_vuc:
            raise BusinessError("Vui lòng nhập đầy đủ mã khu vực và tên khu vực.")
        if ma_loai_xe not in (VehicleTypes.O_TO.value, VehicleTypes.XE_MAY.value):
            raise BusinessError("Loại xe áp dụng phải là `O_TO` hoặc `XE_MAY`.")

        try:
            tong_so_cho = int(payload.get("tong_so_cho") or 0) if ma_loai_xe == VehicleTypes.XE_MAY.value else 0
        except (TypeError, ValueError) as exc:
            raise BusinessError("Tổng số chỗ phải là số nguyên không âm.") from exc
        if tong_so_cho < 0:
            raise BusinessError("Tổng số chỗ không được âm.")

        db = self._db()
        if db.fetch_one("SELECT ma_khu_vuc FROM khu_vuc WHERE ma_khu_vuc = %s", (ma_khu_vuc,)):
            raise BusinessError(f"Mã khu vực '{ma_khu_vuc}' đã tồn tại.")

        zone = db.execute_returning(
            """
            INSERT INTO khu_vuc (
                ma_khu_vuc, ten_khu_vuc, ma_loai_xe, tong_so_cho, so_xe_dang_gui, trang_thai_khu_vuc
            ) VALUES (%s, %s, %s, %s, 0, %s)
            RETURNING ma_khu_vuc, ten_khu_vuc, ma_loai_xe, tong_so_cho, so_xe_dang_gui,
                      trang_thai_khu_vuc, ly_do_ngung, ly_do_hoat_dong_lai
            """,
            (ma_khu_vuc, ten_khu_vuc, ma_loai_xe, tong_so_cho, ZoneStatus.HOAT_DONG.value),
        )
        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="THEM_KHU_VUC",
            doi_tuong="khu_vuc",
            ma_doi_tuong=ma_khu_vuc,
            gia_tri_cu=None,
            gia_tri_moi=zone,
        )
        return {"zone": zone}

    def list_zones(self, keyword, ma_loai_xe, trang_thai) -> Dict[str, Any]:
        """1.4.6: Xem danh sách khu vực lọc theo mã, tên, loại xe, trạng thái."""

        conditions = ["1=1"]
        params: List[Any] = []
        if keyword:
            like = f"%{keyword}%"
            conditions.append("(kv.ma_khu_vuc ILIKE %s OR kv.ten_khu_vuc ILIKE %s)")
            params.extend([like, like])
        if ma_loai_xe:
            conditions.append("kv.ma_loai_xe = %s")
            params.append(ma_loai_xe)
        if trang_thai:
            conditions.append("kv.trang_thai_khu_vuc = %s")
            params.append(trang_thai)

        where_sql = " AND ".join(conditions)
        rows = self._db().fetch_all(
            f"""
            SELECT kv.ma_khu_vuc,
                   kv.ten_khu_vuc,
                   kv.ma_loai_xe,
                   lpt.ten_loai_xe,
                   CASE WHEN kv.ma_loai_xe = 'O_TO' THEN slots.total ELSE kv.tong_so_cho END AS tong_so_cho,
                   CASE WHEN kv.ma_loai_xe = 'O_TO' THEN slots.occupied ELSE kv.so_xe_dang_gui END AS so_xe_dang_gui,
                   kv.trang_thai_khu_vuc,
                   kv.ly_do_ngung,
                   kv.ly_do_hoat_dong_lai
            FROM khu_vuc kv
            JOIN loai_phuong_tien lpt ON lpt.ma_loai_xe = kv.ma_loai_xe
            LEFT JOIN LATERAL (
                SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE vt.trang_thai_vi_tri = 'dang_co_xe') AS occupied
                FROM vi_tri_do vt WHERE vt.ma_khu_vuc = kv.ma_khu_vuc
            ) slots ON kv.ma_loai_xe = 'O_TO'
            WHERE {where_sql}
            ORDER BY kv.ma_khu_vuc ASC
            """,
            tuple(params),
        )
        return {"total": len(rows), "items": rows}

    def update_zone(self, session, payload, ma_khu_vuc) -> Dict[str, Any]:
        """1.4.7: Cập nhật tên khu vực và tổng số chỗ (không nhỏ hơn so_xe_dang_gui)."""
        if not ma_khu_vuc:
            raise BusinessError("Thiếu `ma_khu_vuc` để cập nhật.")

        with self._db().transaction() as tx:
            old = tx.fetch_one("SELECT * FROM khu_vuc WHERE ma_khu_vuc = %s FOR UPDATE", (ma_khu_vuc,))
            if not old:
                raise BusinessError(f"Không tìm thấy khu vực '{ma_khu_vuc}'.")

            ten_khu_vuc = str(
                payload.get("ten_khu_vuc") if payload.get("ten_khu_vuc") is not None else old["ten_khu_vuc"]
            ).strip()
            if not ten_khu_vuc:
                raise BusinessError("Tên khu vực không được để trống.")

            if old["ma_loai_xe"] == VehicleTypes.O_TO.value:
                tong_so_cho = self._count_slots(tx, ma_khu_vuc)
            else:
                try:
                    capacity = payload.get("tong_so_cho")
                    tong_so_cho = int(capacity if capacity is not None else old["tong_so_cho"])
                except (TypeError, ValueError) as exc:
                    raise BusinessError("Tổng số chỗ phải là số nguyên.") from exc
                so_xe_dang_gui = int(old.get("so_xe_dang_gui") or 0)
                if tong_so_cho < so_xe_dang_gui:
                    raise BusinessError(
                        f"Tổng số chỗ ({tong_so_cho}) không được nhỏ hơn số xe đang gửi ({so_xe_dang_gui})."
                    )

            updated = tx.execute_returning(
                """
                UPDATE khu_vuc
                SET ten_khu_vuc = %s, tong_so_cho = %s
                WHERE ma_khu_vuc = %s
                RETURNING ma_khu_vuc, ten_khu_vuc, ma_loai_xe, tong_so_cho, so_xe_dang_gui,
                          trang_thai_khu_vuc, ly_do_ngung, ly_do_hoat_dong_lai
                """,
                (ten_khu_vuc, tong_so_cho, ma_khu_vuc),
            )
        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="SUA_KHU_VUC",
            doi_tuong="khu_vuc",
            ma_doi_tuong=ma_khu_vuc,
            gia_tri_cu={"ten_khu_vuc": old["ten_khu_vuc"], "tong_so_cho": old["tong_so_cho"]},
            gia_tri_moi={"ten_khu_vuc": ten_khu_vuc, "tong_so_cho": tong_so_cho},
        )
        return {"zone": updated}

    @staticmethod
    def _status_reason(value: Any, action: str, subject: str) -> str:
        reason = value.strip() if isinstance(value, str) else ""
        if not reason:
            raise BusinessError(f"Vui lòng nhập lý do {action} {subject}.")
        if len(reason) > ZONE_STATUS_REASON_MAX_LENGTH:
            raise BusinessError(f"Lý do tối đa {ZONE_STATUS_REASON_MAX_LENGTH} ký tự.")
        return reason

    def deactivate_zone(self, session, ma_khu_vuc, ly_do_ngung) -> Dict[str, Any]:
        """1.4.8: Ngừng sử dụng khu vực (chỉ cho phép khi so_xe_dang_gui == 0 và không có ô đang có xe)."""
        if not ma_khu_vuc:
            raise BusinessError("Thiếu `ma_khu_vuc` để ngừng sử dụng.")
        ly_do_ngung = self._status_reason(ly_do_ngung, "ngừng hoạt động", "khu vực")

        with self._db().transaction() as tx:
            zone = tx.fetch_one("SELECT * FROM khu_vuc WHERE ma_khu_vuc = %s FOR UPDATE", (ma_khu_vuc,))
            if not zone:
                raise BusinessError(f"Không tìm thấy khu vực '{ma_khu_vuc}'.")
            if zone["trang_thai_khu_vuc"] != ZoneStatus.HOAT_DONG.value:
                raise BusinessError(f"Khu vực '{ma_khu_vuc}' đã ngừng hoạt động.")

            if int(zone.get("so_xe_dang_gui") or 0) > 0:
                raise BusinessError(
                    f"Khu vực '{ma_khu_vuc}' vẫn còn {zone['so_xe_dang_gui']} xe đang gửi, chưa thể ngừng sử dụng."
                )

            occupied = tx.fetch_one(
                "SELECT COUNT(*) AS cnt FROM vi_tri_do WHERE ma_khu_vuc = %s AND trang_thai_vi_tri = %s",
                (ma_khu_vuc, SlotStatus.DANG_CO_XE.value),
            )
            if occupied and int(occupied.get("cnt") or 0) > 0:
                raise BusinessError(
                    f"Khu vực '{ma_khu_vuc}' vẫn còn ô đỗ đang có xe, chưa thể ngừng sử dụng."
                )

            updated = tx.execute_returning(
                """
                UPDATE khu_vuc
                SET trang_thai_khu_vuc = %s, ly_do_ngung = %s, ly_do_hoat_dong_lai = NULL
                WHERE ma_khu_vuc = %s
                RETURNING ma_khu_vuc, ten_khu_vuc, ma_loai_xe, tong_so_cho, so_xe_dang_gui,
                          trang_thai_khu_vuc, ly_do_ngung, ly_do_hoat_dong_lai
                """,
                (ZoneStatus.NGUNG_SU_DUNG.value, ly_do_ngung, ma_khu_vuc),
            )
        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="NGUNG_KHU_VUC",
            doi_tuong="khu_vuc",
            ma_doi_tuong=ma_khu_vuc,
            gia_tri_cu={"trang_thai_khu_vuc": zone["trang_thai_khu_vuc"]},
            gia_tri_moi={"trang_thai_khu_vuc": ZoneStatus.NGUNG_SU_DUNG.value, "ly_do_ngung": ly_do_ngung},
        )
        return {"zone": updated}

    def activate_zone(self, session, ma_khu_vuc, ly_do_hoat_dong_lai) -> Dict[str, Any]:
        """1.4.9: Kích hoạt lại khu vực đỗ xe."""
        if not ma_khu_vuc:
            raise BusinessError("Thiếu `ma_khu_vuc` để kích hoạt.")
        ly_do_hoat_dong_lai = self._status_reason(ly_do_hoat_dong_lai, "hoạt động lại", "khu vực")

        with self._db().transaction() as tx:
            zone = tx.fetch_one("SELECT * FROM khu_vuc WHERE ma_khu_vuc = %s FOR UPDATE", (ma_khu_vuc,))
            if not zone:
                raise BusinessError(f"Không tìm thấy khu vực '{ma_khu_vuc}'.")
            if zone["trang_thai_khu_vuc"] != ZoneStatus.NGUNG_SU_DUNG.value:
                raise BusinessError(f"Khu vực '{ma_khu_vuc}' đang hoạt động.")

            updated = tx.execute_returning(
                """
                UPDATE khu_vuc
                SET trang_thai_khu_vuc = %s, ly_do_ngung = NULL, ly_do_hoat_dong_lai = %s
                WHERE ma_khu_vuc = %s
                RETURNING ma_khu_vuc, ten_khu_vuc, ma_loai_xe, tong_so_cho, so_xe_dang_gui,
                          trang_thai_khu_vuc, ly_do_ngung, ly_do_hoat_dong_lai
                """,
                (ZoneStatus.HOAT_DONG.value, ly_do_hoat_dong_lai, ma_khu_vuc),
            )
        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="KICH_HOAT_KHU_VUC",
            doi_tuong="khu_vuc",
            ma_doi_tuong=ma_khu_vuc,
            gia_tri_cu={"trang_thai_khu_vuc": zone["trang_thai_khu_vuc"]},
            gia_tri_moi={"trang_thai_khu_vuc": ZoneStatus.HOAT_DONG.value, "ly_do_hoat_dong_lai": ly_do_hoat_dong_lai},
        )
        return {"zone": updated}

    def create_slot(self, session, ma_vi_tri, ma_khu_vuc, ten_vi_tri, nhom_vi_tri) -> Dict[str, Any]:
        """1.4.10: Thêm ô đỗ mới vào khu vực và đồng bộ `tong_so_cho`."""

        if not ma_vi_tri or not ma_khu_vuc:
            raise BusinessError("Vui lòng nhập đầy đủ mã vị trí và mã khu vực.")
        valid_groups = (
            SlotGroups.VI_TRI_THUONG.value,
            SlotGroups.VI_TRI_DAU_BAI.value,
            SlotGroups.VI_TRI_VANG_LAI.value,
        )
        if nhom_vi_tri not in valid_groups:
            raise BusinessError("Nhóm vị trí không hợp lệ.")

        db = self._db()
        with db.transaction() as tx:
            zone = tx.fetch_one("SELECT * FROM khu_vuc WHERE ma_khu_vuc = %s FOR UPDATE", (ma_khu_vuc,))
            if not zone:
                raise BusinessError(f"Không tìm thấy khu vực '{ma_khu_vuc}'.")
            if zone["ma_loai_xe"] != VehicleTypes.O_TO.value or zone["trang_thai_khu_vuc"] != ZoneStatus.HOAT_DONG.value:
                raise BusinessError("Chỉ thêm vị trí trong hầm ô tô đang hoạt động.")
            if tx.fetch_one("SELECT ma_vi_tri FROM vi_tri_do WHERE ma_vi_tri = %s", (ma_vi_tri,)):
                raise BusinessError(f"Mã vị trí '{ma_vi_tri}' đã tồn tại.")

            slot = tx.execute_returning(
                """
                INSERT INTO vi_tri_do (
                    ma_vi_tri, ma_khu_vuc, ten_vi_tri, nhom_vi_tri, trang_thai_vi_tri, thoi_gian_cap_nhat
                ) VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
                RETURNING ma_vi_tri, ma_khu_vuc, ten_vi_tri, nhom_vi_tri, trang_thai_vi_tri, ly_do_ngung, thoi_gian_cap_nhat
                """,
                (ma_vi_tri, ma_khu_vuc, ten_vi_tri, nhom_vi_tri, SlotStatus.TRONG.value),
            )
            slot_count = self._count_slots(tx, ma_khu_vuc)
            if slot_count != int(zone.get("tong_so_cho") or 0):
                tx.execute(
                    "UPDATE khu_vuc SET tong_so_cho = %s WHERE ma_khu_vuc = %s",
                    (slot_count, ma_khu_vuc),
                )

        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="THEM_VI_TRI",
            doi_tuong="vi_tri_do",
            ma_doi_tuong=ma_vi_tri,
            gia_tri_cu=None,
            gia_tri_moi=slot,
        )
        return {"slot": slot}

    @staticmethod
    def _count_slots(tx, ma_khu_vuc) -> int:
        row = tx.fetch_one("SELECT COUNT(*) AS cnt FROM vi_tri_do WHERE ma_khu_vuc = %s", (ma_khu_vuc,))
        return int((row or {}).get("cnt") or 0)

    def list_slots(self, ma_khu_vuc, keyword, nhom_vi_tri, trang_thai, *, include_vehicle: bool = False) -> Dict[str, Any]:
        """1.4.11: Xem danh sách vị trí đỗ theo khu vực, mã, nhóm và trạng thái."""

        conditions = ["1=1"]
        params: List[Any] = []
        if ma_khu_vuc:
            conditions.append("v.ma_khu_vuc = %s")
            params.append(ma_khu_vuc)
        if keyword and not include_vehicle:
            like = f"%{keyword}%"
            conditions.append("(v.ma_vi_tri ILIKE %s OR v.ten_vi_tri ILIKE %s)")
            params.extend([like, like])
        if nhom_vi_tri:
            conditions.append("v.nhom_vi_tri = %s")
            params.append(nhom_vi_tri)
        if trang_thai:
            conditions.append("(CASE WHEN kv.trang_thai_khu_vuc = 'ngung_su_dung' THEN 'ngung_su_dung' ELSE v.trang_thai_vi_tri END) = %s")
            params.append(trang_thai)

        where_sql = " AND ".join(conditions)
        db = self._db()
        rows = db.fetch_all(
            f"""
            SELECT v.ma_vi_tri,
                   v.ma_khu_vuc,
                   kv.ten_khu_vuc,
                   kv.ma_loai_xe,
                   v.ten_vi_tri,
                   v.nhom_vi_tri,
                   CASE WHEN kv.trang_thai_khu_vuc = 'ngung_su_dung' THEN 'ngung_su_dung' ELSE v.trang_thai_vi_tri END AS trang_thai_vi_tri,
                   kv.trang_thai_khu_vuc,
                   kv.ly_do_ngung AS ly_do_khu_vuc_ngung,
                   v.ly_do_ngung,
                   v.ly_do_hoat_dong_lai,
                   v.thoi_gian_cap_nhat,
                   pb.ma_can_ho AS can_ho_so_huu
            FROM vi_tri_do v
            JOIN khu_vuc kv ON kv.ma_khu_vuc = v.ma_khu_vuc
            LEFT JOIN phan_bo_cho_do pb
                   ON pb.ma_vi_tri = v.ma_vi_tri AND pb.trang_thai_su_dung = 'dang_hieu_luc'
            WHERE {where_sql}
            ORDER BY v.ma_khu_vuc ASC, v.ma_vi_tri ASC
            """,
            tuple(params),
        )
        if include_vehicle and rows:
            self._add_slot_vehicles(db, rows)
            if keyword:
                rows = search_parking_slots(rows, keyword)
        return {"total": len(rows), "items": rows}

    def _add_slot_vehicles(self, db, slots: List[Dict[str, Any]]) -> None:
        residents = db.fetch_all(
            """
            SELECT ql.ma_vi_tri_co_dinh AS ma_vi_tri, ql.dang_trong_bai,
                   CASE WHEN ql.dang_trong_bai THEN ql.thoi_gian_vao END AS thoi_gian_vao,
                   pt.ma_phuong_tien, pt.bien_so_xe, pt.ma_loai_xe, pt.ten_hang_dong_xe, pt.mau_xe,
                   pt.trang_thai_xe, pt.duong_dan_cavet, pt.ho_so_xe,
                   cd.ho_ten AS ten_chu_xe, cd.ma_can_ho, cd.so_dien_thoai
            FROM quan_ly_phuong_tien_ra_vao ql
            JOIN phuong_tien pt ON pt.ma_phuong_tien = ql.ma_phuong_tien
            JOIN cu_dan cd ON cd.ma_cu_dan = pt.ma_cu_dan
            WHERE ql.ma_vi_tri_co_dinh = ANY(%s) AND NOT pt.da_xoa
            """,
            ([slot["ma_vi_tri"] for slot in slots],),
        )
        registered = {row["ma_vi_tri"]: {**row, "loai_khach": "cu_dan"} for row in residents}
        visitors = self._state_store.list_open_visitor_sessions() if self._state_store is not None else []
        parked = {row["ma_vi_tri"]: row for row in visitors if row.get("ma_vi_tri")}
        for slot in slots:
            code = slot["ma_vi_tri"]
            guest = parked.get(code)
            resident = registered.get(code)
            if (guest and slot.get("trang_thai_vi_tri") == SlotStatus.DANG_CO_XE.value
                    and not (resident and resident["dang_trong_bai"])):
                slot["vehicle"] = {key: guest.get(key) for key in ("ma_luot_gui", "bien_so_xe", "ma_loai_xe", "thoi_gian_vao")}
                slot["vehicle"].update(loai_khach="vang_lai", dang_trong_bai=True)
            else:
                slot["vehicle"] = resident

    def update_slot(self, session, payload, ma_vi_tri) -> Dict[str, Any]:
        """1.4.12: Sửa tên hiển thị và nhóm vị trí đỗ."""
        if not ma_vi_tri:
            raise BusinessError("Thiếu `ma_vi_tri` để cập nhật.")

        db = self._db()
        old = db.fetch_one("SELECT * FROM vi_tri_do WHERE ma_vi_tri = %s", (ma_vi_tri,))
        if not old:
            raise BusinessError(f"Không tìm thấy vị trí '{ma_vi_tri}'.")

        ten_vi_tri = str(
            payload.get("ten_vi_tri") if payload.get("ten_vi_tri") is not None else old["ten_vi_tri"]
        ).strip()
        nhom_vi_tri = str(
            payload.get("nhom_vi_tri") if payload.get("nhom_vi_tri") is not None else old["nhom_vi_tri"]
        ).strip()
        if not ten_vi_tri:
            raise BusinessError("Tên vị trí không được để trống.")
        if nhom_vi_tri not in (
            SlotGroups.VI_TRI_THUONG.value,
            SlotGroups.VI_TRI_DAU_BAI.value,
            SlotGroups.VI_TRI_VANG_LAI.value,
        ):
            raise BusinessError("Nhóm vị trí không hợp lệ.")

        updated = db.execute_returning(
            """
            UPDATE vi_tri_do
            SET ten_vi_tri = %s, nhom_vi_tri = %s, thoi_gian_cap_nhat = CURRENT_TIMESTAMP
            WHERE ma_vi_tri = %s
            RETURNING ma_vi_tri, ma_khu_vuc, ten_vi_tri, nhom_vi_tri, trang_thai_vi_tri, ly_do_ngung, thoi_gian_cap_nhat
            """,
            (ten_vi_tri, nhom_vi_tri, ma_vi_tri),
        )
        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="SUA_VI_TRI",
            doi_tuong="vi_tri_do",
            ma_doi_tuong=ma_vi_tri,
            gia_tri_cu={"ten_vi_tri": old["ten_vi_tri"], "nhom_vi_tri": old["nhom_vi_tri"]},
            gia_tri_moi={"ten_vi_tri": ten_vi_tri, "nhom_vi_tri": nhom_vi_tri},
        )
        return {"slot": updated}

    def deactivate_slot(self, session, ma_vi_tri, ly_do_ngung) -> Dict[str, Any]:
        """1.4.13: Ngừng sử dụng vị trí (chặn nếu trang_thai_vi_tri == 'dang_co_xe')."""
        if not ma_vi_tri:
            raise BusinessError("Thiếu `ma_vi_tri` để ngừng sử dụng.")
        ly_do_ngung = self._status_reason(ly_do_ngung, "ngừng hoạt động", "vị trí")

        with self._db().transaction() as tx:
            slot = tx.fetch_one("SELECT * FROM vi_tri_do WHERE ma_vi_tri = %s FOR UPDATE", (ma_vi_tri,))
            if not slot:
                raise BusinessError(f"Không tìm thấy vị trí '{ma_vi_tri}'.")
            if slot["trang_thai_vi_tri"] == SlotStatus.DANG_CO_XE.value:
                raise BusinessError(f"Vị trí '{ma_vi_tri}' đang có xe đỗ, không thể ngừng sử dụng.")
            if slot["trang_thai_vi_tri"] == SlotStatus.NGUNG_SU_DUNG.value:
                raise BusinessError(f"Vị trí '{ma_vi_tri}' đã ngừng sử dụng.")
            updated = tx.execute_returning(
                """
                UPDATE vi_tri_do
                SET trang_thai_vi_tri = %s, ly_do_ngung = %s, ly_do_hoat_dong_lai = NULL,
                    thoi_gian_cap_nhat = CURRENT_TIMESTAMP
                WHERE ma_vi_tri = %s
                RETURNING *
                """,
                (SlotStatus.NGUNG_SU_DUNG.value, ly_do_ngung, ma_vi_tri),
            )
        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="NGUNG_VI_TRI",
            doi_tuong="vi_tri_do",
            ma_doi_tuong=ma_vi_tri,
            gia_tri_cu={"trang_thai_vi_tri": slot["trang_thai_vi_tri"]},
            gia_tri_moi={"trang_thai_vi_tri": SlotStatus.NGUNG_SU_DUNG.value, "ly_do_ngung": ly_do_ngung},
        )
        return {"slot": updated}

    def activate_slot(self, session, ma_vi_tri, ly_do_hoat_dong_lai) -> Dict[str, Any]:
        """1.4.14: Kích hoạt lại vị trí (tự trả về da_phan_cho nếu đang được phân bổ hợp lệ)."""
        if not ma_vi_tri:
            raise BusinessError("Thiếu `ma_vi_tri` để kích hoạt lại.")
        ly_do_hoat_dong_lai = self._status_reason(ly_do_hoat_dong_lai, "kích hoạt lại", "vị trí")

        with self._db().transaction() as tx:
            slot = tx.fetch_one("SELECT * FROM vi_tri_do WHERE ma_vi_tri = %s FOR UPDATE", (ma_vi_tri,))
            if not slot:
                raise BusinessError(f"Không tìm thấy vị trí '{ma_vi_tri}'.")
            if slot["trang_thai_vi_tri"] != SlotStatus.NGUNG_SU_DUNG.value:
                raise BusinessError(f"Vị trí '{ma_vi_tri}' chưa ngừng sử dụng.")

            alloc = tx.fetch_one(
                """
                SELECT ma_phan_bo FROM phan_bo_cho_do
                WHERE ma_vi_tri = %s AND trang_thai_su_dung = 'dang_hieu_luc'
                LIMIT 1
                """,
                (ma_vi_tri,),
            )
            next_status = SlotStatus.DA_PHAN_CHO.value if alloc else SlotStatus.TRONG.value

            updated = tx.execute_returning(
                """
                UPDATE vi_tri_do
                SET trang_thai_vi_tri = %s, ly_do_ngung = NULL, ly_do_hoat_dong_lai = %s,
                    thoi_gian_cap_nhat = CURRENT_TIMESTAMP
                WHERE ma_vi_tri = %s
                RETURNING *
                """,
                (next_status, ly_do_hoat_dong_lai, ma_vi_tri),
            )
        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="KICH_HOAT_VI_TRI",
            doi_tuong="vi_tri_do",
            ma_doi_tuong=ma_vi_tri,
            gia_tri_cu={"trang_thai_vi_tri": slot["trang_thai_vi_tri"]},
            gia_tri_moi={"trang_thai_vi_tri": next_status, "ly_do_hoat_dong_lai": ly_do_hoat_dong_lai},
        )
        return {"slot": updated}

    @staticmethod
    def _validate_pricing_fields(
        ma_loai_xe: str,
        nhom_ap_dung: str,
        don_vi_tinh: str,
        raw_muc_phi: Any,
    ) -> float:
        if ma_loai_xe not in (VehicleTypes.O_TO.value, VehicleTypes.XE_MAY.value):
            raise BusinessError("Loại phương tiện phải là `O_TO` hoặc `XE_MAY`.")
        if don_vi_tinh not in tuple(unit.value for unit in PricingUnits):
            raise BusinessError("Đơn vị tính không hợp lệ.")
        if nhom_ap_dung == PricingGroups.KHACH_VANG_LAI.value:
            return _pricing_fee(raw_muc_phi)
        if nhom_ap_dung not in MONTHLY_RATE_VEHICLES:
            raise BusinessError("Nhóm áp dụng giá không hợp lệ.")
        if ma_loai_xe != MONTHLY_RATE_VEHICLES[nhom_ap_dung] or don_vi_tinh != PricingUnits.THANG.value:
            raise BusinessError("Giá của cư dân phải tính theo tháng và đúng loại xe của nhóm áp dụng.")
        return _pricing_fee(raw_muc_phi)

    def create_pricing(self, session, payload, ma_loai_xe, nhom_ap_dung, don_vi_tinh) -> Dict[str, Any]:
        """1.5.1: Tạo cấu hình bảng giá mới."""
        muc_phi = self._validate_pricing_fields(
            ma_loai_xe, nhom_ap_dung, don_vi_tinh, payload.get("muc_phi")
        )
        raw_start = payload.get("thoi_gian_bat_dau")
        thoi_gian_bat_dau = _pricing_start(raw_start) if raw_start else work_now()

        db = self._db()
        row = db.execute_returning(
            """
            INSERT INTO bang_gia (
                ma_loai_xe, nhom_ap_dung, don_vi_tinh, muc_phi, thoi_gian_bat_dau, trang_thai_gia
            ) VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING ma_bang_gia, ma_loai_xe, nhom_ap_dung, don_vi_tinh, muc_phi,
                      thoi_gian_bat_dau, thoi_gian_ket_thuc, trang_thai_gia
            """,
            (
                ma_loai_xe,
                nhom_ap_dung,
                don_vi_tinh,
                muc_phi,
                thoi_gian_bat_dau,
                PricingStatus.DANG_AP_DUNG.value,
            ),
        )
        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="TAO_BANG_GIA",
            doi_tuong="bang_gia",
            ma_doi_tuong=row["ma_bang_gia"],
            gia_tri_cu=None,
            gia_tri_moi=row,
        )
        return {"pricing": row}

    def update_pricing(self, session, payload, ma_bang_gia) -> Dict[str, Any]:
        """1.5.2: Sửa bảng giá (chỉ cập nhật bang_gia, giữ nguyên tiền hóa đơn/giao dịch cũ)."""
        if ma_bang_gia is None:
            raise BusinessError("Thiếu `ma_bang_gia` để cập nhật.")

        db = self._db()
        old = db.fetch_one("SELECT * FROM bang_gia WHERE ma_bang_gia = %s", (int(ma_bang_gia),))
        if not old:
            raise BusinessError(f"Không tìm thấy bảng giá mã {ma_bang_gia}.")

        raw_fee = payload.get("muc_phi")
        muc_phi = _pricing_fee(raw_fee if raw_fee is not None else old["muc_phi"])
        raw_start = payload.get("thoi_gian_bat_dau")
        thoi_gian_bat_dau = _pricing_start(raw_start) if raw_start else old["thoi_gian_bat_dau"]
        updated = db.execute_returning(
            """
            UPDATE bang_gia
            SET muc_phi = %s, thoi_gian_bat_dau = %s
            WHERE ma_bang_gia = %s
            RETURNING ma_bang_gia, ma_loai_xe, nhom_ap_dung, don_vi_tinh, muc_phi,
                      thoi_gian_bat_dau, thoi_gian_ket_thuc, trang_thai_gia
            """,
            (muc_phi, thoi_gian_bat_dau, int(ma_bang_gia)),
        )
        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="SUA_BANG_GIA",
            doi_tuong="bang_gia",
            ma_doi_tuong=int(ma_bang_gia),
            gia_tri_cu={"muc_phi": float(old["muc_phi"]), "thoi_gian_bat_dau": str(old["thoi_gian_bat_dau"])},
            gia_tri_moi={"muc_phi": muc_phi, "thoi_gian_bat_dau": str(thoi_gian_bat_dau)},
        )
        return {"pricing": updated}

    def deactivate_pricing(self, session, ma_bang_gia) -> Dict[str, Any]:
        """1.5.3: Ngừng áp dụng một cấu hình bảng giá."""
        if ma_bang_gia is None:
            raise BusinessError("Thiếu `ma_bang_gia` để ngừng áp dụng.")

        db = self._db()
        old = db.fetch_one("SELECT * FROM bang_gia WHERE ma_bang_gia = %s", (int(ma_bang_gia),))
        if not old:
            raise BusinessError(f"Không tìm thấy bảng giá mã {ma_bang_gia}.")
        if old["trang_thai_gia"] == PricingStatus.NGUNG_AP_DUNG.value:
            return {"pricing": old}

        updated = db.execute_returning(
            """
            UPDATE bang_gia
            SET trang_thai_gia = %s,
                thoi_gian_ket_thuc = COALESCE(thoi_gian_ket_thuc, %s)
            WHERE ma_bang_gia = %s
            RETURNING ma_bang_gia, ma_loai_xe, nhom_ap_dung, don_vi_tinh, muc_phi,
                      thoi_gian_bat_dau, thoi_gian_ket_thuc, trang_thai_gia
            """,
            (PricingStatus.NGUNG_AP_DUNG.value, work_now(), int(ma_bang_gia)),
        )
        self.file_logger.log_audit(
            ma_tai_khoan=session.ma_tai_khoan,
            ten_dang_nhap=session.ten_dang_nhap or "",
            vai_tro=session.vai_tro or "",
            loai_thao_tac="NGUNG_BANG_GIA",
            doi_tuong="bang_gia",
            ma_doi_tuong=int(ma_bang_gia),
            gia_tri_cu={"trang_thai_gia": old["trang_thai_gia"]},
            gia_tri_moi={"trang_thai_gia": PricingStatus.NGUNG_AP_DUNG.value},
        )
        return {"pricing": updated}

    def list_pricing(self, payload, nhom_ap_dung, ma_loai_xe, trang_thai_gia, tu_ngay) -> Dict[str, Any]:
        """1.5.4: Xem danh sách bảng giá lọc theo nhóm áp dụng, loại xe, trạng thái và thời gian."""
        den_ngay = str(payload.get("den_ngay") or "").strip()

        conditions = ["1=1"]
        params: List[Any] = []
        if nhom_ap_dung:
            conditions.append("bg.nhom_ap_dung = %s")
            params.append(nhom_ap_dung)
        if ma_loai_xe:
            conditions.append("bg.ma_loai_xe = %s")
            params.append(ma_loai_xe)
        if trang_thai_gia:
            conditions.append("bg.trang_thai_gia = %s")
            params.append(trang_thai_gia)
        if tu_ngay:
            conditions.append("bg.thoi_gian_bat_dau::date >= %s::date")
            params.append(tu_ngay)
        if den_ngay:
            conditions.append("bg.thoi_gian_bat_dau::date <= %s::date")
            params.append(den_ngay)

        where_sql = " AND ".join(conditions)
        db = self._db()
        rows = db.fetch_all(
            f"""
            SELECT bg.ma_bang_gia,
                   bg.ma_loai_xe,
                   lpt.ten_loai_xe,
                   bg.nhom_ap_dung,
                   bg.don_vi_tinh,
                   bg.muc_phi,
                   bg.thoi_gian_bat_dau,
                   bg.thoi_gian_ket_thuc,
                   bg.trang_thai_gia
            FROM bang_gia bg
            JOIN loai_phuong_tien lpt ON lpt.ma_loai_xe = bg.ma_loai_xe
            WHERE {where_sql}
            ORDER BY bg.trang_thai_gia ASC, bg.ma_bang_gia ASC
            """,
            tuple(params),
        )
        if rows:
            now = work_now()
            selected = list(monthly_prices(db, at=now).values())
            selected.extend(visitor_price(db, vehicle.value, at=now) for vehicle in VehicleTypes)
            selected_ids = {price.get("ma_bang_gia") for price in selected}
            for row in rows:
                status = row["trang_thai_gia"]
                if status == PricingStatus.DANG_AP_DUNG.value and row["ma_bang_gia"] not in selected_ids:
                    status = "cho_ap_dung" if _pricing_start(row["thoi_gian_bat_dau"]) > now else "chua_hieu_luc"
                row["trang_thai_hieu_luc"] = status
        return {"total": len(rows), "items": rows}
