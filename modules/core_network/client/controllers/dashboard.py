from datetime import datetime, timedelta, timezone

from PySide6.QtCore import QDate, QDateTime

from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController
from modules.monitoring_notify_stats.client.theme.components import ToastNotification


_PARKING_TZ = timezone(timedelta(hours=7))


class DashboardController(ViewController):
    def refresh_data(self) -> None:
        """Gọi API `manager.dashboard_summary` từ Server và cập nhật giao diện."""
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            self._show_error("Chưa kết nối tới máy chủ.")
            return

        resp = self.socket_client.call(Actions.DASHBOARD_SUMMARY, {})
        if not resp.get("ok"):
            self._show_error(str(resp.get("error") or "Không thể tải Tổng quan."))
            return
        data = resp.get("data") or {}
        view.apply_dashboard_data(data)
        if not view.read_only:
            if view.selected_revenue_period() != "month":
                today = QDateTime.currentDateTimeUtc().toOffsetFromUtc(7 * 3600).date()
                month_summary = self.socket_client.call(Actions.STATS_REVENUE, {
                    "start_date": QDate(today.year(), today.month(), 1).toString("yyyy-MM-dd"),
                    "end_date": today.toString("yyyy-MM-dd"),
                    "group_by": "month",
                })
                view.apply_month_revenue(month_summary.get("data") if month_summary.get("ok") else None)
            self.refresh_revenue()
            self.refresh_traffic()
            self.refresh_shift()

    def refresh_revenue(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.apply_revenue_data(None)
            return
        period = view.selected_revenue_period()
        now = QDateTime.currentDateTimeUtc().toOffsetFromUtc(7 * 3600)
        params, comparison = self._revenue_ranges(period, now.date())
        resp = self.socket_client.call(Actions.STATS_REVENUE, params)
        data = resp.get("data") if resp.get("ok") else None
        if period == "month":
            view.apply_month_revenue(data)
        if data:
            previous = self.socket_client.call(Actions.STATS_REVENUE, comparison)
            previous_data = previous.get("data") if previous.get("ok") else None
            view.apply_revenue_data(
                {**data, **params, "last_hour": now.time().hour()},
                {**previous_data, **comparison} if previous_data else None,
            )
        else:
            view.apply_revenue_data(None)
            self._show_error(str(resp.get("error") or "Không thể tải doanh thu."))

    @staticmethod
    def _revenue_ranges(period: str, today: QDate) -> tuple[dict, dict]:
        if period == "day":
            group_by = "hour"
            start = today
            previous_start = previous_end = today.addDays(-1)
        elif period == "month":
            group_by = "day"
            start = QDate(today.year(), today.month(), 1)
            previous_start = start.addMonths(-1)
            previous_end = today.addMonths(-1)
        else:
            group_by = "month"
            start = QDate(today.year(), 1, 1)
            previous_start = start.addYears(-1)
            previous_end = today.addYears(-1)

        def params(first: QDate, last: QDate) -> dict:
            return {"start_date": first.toString("yyyy-MM-dd"),
                    "end_date": last.toString("yyyy-MM-dd"), "group_by": group_by}

        return params(start, today), params(previous_start, previous_end)

    def refresh_traffic(self) -> None:
        today = QDateTime.currentDateTimeUtc().toOffsetFromUtc(7 * 3600).date()
        params = {"start_date": today.addDays(-6).toString("yyyy-MM-dd"),
                  "end_date": today.toString("yyyy-MM-dd")}
        resp = self.socket_client.call(Actions.STATS_VEHICLE_TURNS, params)
        data = resp.get("data") if resp.get("ok") else None
        self.view.apply_traffic_data({**data, **params} if data else None)

    def refresh_shift(self) -> None:
        if self.socket_client is None or not self.socket_client.is_connected():
            self.view.apply_shift_overview(None, None)
            return

        now = datetime.now(_PARKING_TZ).replace(tzinfo=None)
        month = QDate(now.year, now.month, 1)
        schedules = self._read_shifts(month, now)
        if schedules is None:
            self.view.apply_shift_overview(None, None)
            return
        current = [shift for shift in schedules if shift["start"] <= now < shift["end"]]
        next_shift = next((shift for shift in schedules if shift["start"] > now), None)
        if next_shift is None and now.day == month.daysInMonth():
            following = self._read_shifts(month.addMonths(1), now) or []
            next_shift = next((shift for shift in following if shift["start"] > now), None)
        self.view.apply_shift_overview(current, next_shift)

    def _read_shifts(self, month, now):
        response = self.socket_client.call(Actions.SHIFT_LIST_SCHEDULE, {"thang": month.toString("yyyy-MM")})
        if not response.get("ok"):
            return None
        shifts = []
        for row in (response.get("data") or {}).get("items") or []:
            status = row.get("trang_thai_ca")
            if not row.get("ma_lich_ca") or status not in ("dang_mo", "da_xep"):
                continue
            try:
                start = datetime.fromisoformat(str(row.get("gio_bat_dau")))
                end = datetime.fromisoformat(str(row.get("gio_ket_thuc")))
            except ValueError:
                continue
            if end > now:
                shifts.append({"name": row.get("ho_ten") or "Nhân viên", "start": start, "end": end,
                               "working": status == "dang_mo"})
        return sorted(shifts, key=lambda shift: shift["start"])

    def _show_error(self, message: str) -> None:
        view = self.view
        if view.read_only:
            view.lbl_subtitle.setText(message)
        elif view.isVisible():
            ToastNotification.show_toast(view, message, variant="danger", from_top=True)
