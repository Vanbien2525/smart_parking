"""Lịch ca sử dụng giờ địa phương Việt Nam ở cả PostgreSQL và ứng dụng."""

from datetime import date, datetime, time, timedelta, timezone

from modules.core_network.server.network.router import BusinessError


def work_now():
    return datetime.now(timezone(timedelta(hours=7))).replace(tzinfo=None)


def start_shift(db, staff_id, now):
    return db.execute_returning(
        """
        UPDATE lich_ca_nhan_vien
        SET bat_dau_thuc_te = COALESCE(bat_dau_thuc_te, %s)
        WHERE ma_nhan_vien = %s AND gio_bat_dau <= %s AND %s < gio_ket_thuc
        RETURNING ma_lich_ca
        """,
        (now, staff_id, now, now),
    )


def get_shift(db, schedule_id, staff_id):
    return db.fetch_one(
        """
        SELECT ma_lich_ca, gio_bat_dau, gio_ket_thuc, bat_dau_thuc_te
        FROM lich_ca_nhan_vien WHERE ma_lich_ca = %s AND ma_nhan_vien = %s
        """,
        (schedule_id, staff_id),
    )


def month_bounds(month):
    try:
        start = date.fromisoformat(f"{month}-01")
    except (ValueError, TypeError) as exc:
        raise BusinessError("Tháng làm việc phải có dạng YYYY-MM.") from exc
    end = (start + timedelta(days=31)).replace(day=1)
    return start, end


def list_shifts(db, start, end, staff_id=None):
    employee = "AND l.ma_nhan_vien = %s" if staff_id is not None else ""
    params = (end, start, staff_id) if staff_id is not None else (end, start)
    return db.fetch_all(
        f"""
        SELECT l.ma_lich_ca, l.ma_nhan_vien, l.gio_bat_dau, l.gio_ket_thuc, l.bat_dau_thuc_te,
               nv.ho_ten, nv.so_dien_thoai
        FROM lich_ca_nhan_vien l JOIN nhan_vien nv USING (ma_nhan_vien)
        WHERE l.gio_bat_dau < %s AND l.gio_ket_thuc > %s {employee}
        ORDER BY l.gio_bat_dau, nv.ho_ten, l.ma_lich_ca
        """,
        params,
    )


def _lock_employee(tx, staff_id):
    if not tx.fetch_one(
        """
        SELECT nv.ma_nhan_vien FROM nhan_vien nv JOIN tai_khoan tk USING (ma_tai_khoan)
        WHERE nv.ma_nhan_vien = %s AND tk.vai_tro = 'nhan_vien' FOR UPDATE OF nv
        """,
        (staff_id,),
    ):
        raise BusinessError("Không tìm thấy nhân viên bãi xe.")


def save_shifts(db, staff_id, first_day, last_day, start_time, end_time, schedule_id=None):
    try:
        first = date.fromisoformat(str(first_day))
        last = date.fromisoformat(str(last_day or first_day))
        start = time.fromisoformat(str(start_time))
        end = time.fromisoformat(str(end_time))
    except ValueError as exc:
        raise BusinessError("Ngày hoặc giờ làm việc không hợp lệ.") from exc
    if last < first or (first.year, first.month) != (last.year, last.month):
        raise BusinessError("Khoảng ngày phải theo thứ tự và nằm trong cùng một tháng.")
    if start.tzinfo or end.tzinfo or start == end:
        raise BusinessError("Giờ bắt đầu và kết thúc phải khác nhau, theo giờ Việt Nam.")
    if schedule_id and last != first:
        raise BusinessError("Khi sửa, chỉ chọn một ngày làm việc.")

    now = work_now()
    with db.transaction() as tx:
        _lock_employee(tx, staff_id)
        if schedule_id:
            _require_editable_shift(tx, staff_id, schedule_id, now)
        for offset in range((last - first).days + 1):
            day = first + timedelta(days=offset)
            start_at = datetime.combine(day, start)
            end_at = datetime.combine(day, end) + timedelta(days=int(end < start))
            if end_at <= now:
                raise BusinessError("Không thể tạo ca đã kết thúc.")
            if tx.fetch_one(
                """
                SELECT ma_lich_ca FROM lich_ca_nhan_vien
                WHERE ma_nhan_vien = %s AND gio_bat_dau < %s AND gio_ket_thuc > %s
                    AND ma_lich_ca <> %s LIMIT 1
                """,
                (staff_id, end_at, start_at, schedule_id or 0),
            ):
                raise BusinessError(f"Ca ngày {day:%d/%m/%Y} trùng giờ với ca đã có.")
            if schedule_id:
                tx.execute(
                    "UPDATE lich_ca_nhan_vien SET gio_bat_dau = %s, gio_ket_thuc = %s WHERE ma_lich_ca = %s",
                    (start_at, end_at, schedule_id),
                )
            else:
                tx.execute(
                    "INSERT INTO lich_ca_nhan_vien (ma_nhan_vien, gio_bat_dau, gio_ket_thuc) VALUES (%s, %s, %s)",
                    (staff_id, start_at, end_at),
                )
    return (last - first).days + 1


def _require_editable_shift(tx, staff_id, schedule_id, now):
    row = tx.fetch_one(
        """
        SELECT ma_lich_ca FROM lich_ca_nhan_vien
        WHERE ma_lich_ca = %s AND ma_nhan_vien = %s
            AND bat_dau_thuc_te IS NULL AND gio_ket_thuc > %s FOR UPDATE
        """,
        (schedule_id, staff_id, now),
    )
    if not row:
        raise BusinessError("Chỉ có thể thay đổi ca chưa bắt đầu và chưa hết giờ.")


def delete_shift(db, staff_id, schedule_id):
    with db.transaction() as tx:
        _lock_employee(tx, staff_id)
        _require_editable_shift(tx, staff_id, schedule_id, work_now())
        tx.execute("DELETE FROM lich_ca_nhan_vien WHERE ma_lich_ca = %s", (schedule_id,))
