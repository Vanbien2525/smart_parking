from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.constants import NotifyLevels, NotifyRecipientGroups, NotifyTypes
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class ManagerMonitorController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.lbl_sub.setText("Chưa kết nối Server — không thể tải dữ liệu giám sát.")
            view.lbl_sub.show()
            return

        ov_resp = self.socket_client.call(Actions.MONITOR_OVERVIEW_MAP, {"include_capacity": True})
        if ov_resp.get("ok"):
            view.apply_overview_data(ov_resp.get("data") or {})
        else:
            view.lbl_sub.setText(str(ov_resp.get("error") or "Không thể tải sơ đồ bãi xe."))
            view.lbl_sub.show()

class ManagerStatsController(ViewController):
    def refresh_data(self) -> None:
        self.refresh_stats(reload_zones=True)

    def refresh_stats(self, *, reload_zones: bool = False) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.apply_stats_data({}, {}, {})
            view.show_stats_error("Chưa kết nối tới máy chủ.")
            return

        zone_error = ""
        if reload_zones:
            zones_resp = self.socket_client.call(Actions.INFRA_LIST_ZONES, {})
            if zones_resp.get("ok"):
                view.set_zone_options((zones_resp.get("data") or {}).get("items") or [])
            else:
                zone_error = str(zones_resp.get("error") or "Không thể tải danh sách khu vực.")

        start, end = view.dt_start.date(), view.dt_end.date()
        show_hours = start == end
        payload = {
            "start_date": start.toString("yyyy-MM-dd"),
            "end_date": end.toString("yyyy-MM-dd"),
            "ma_khu_vuc": str(view.cbo_zone.currentData() or ""),
            "ma_loai_xe": str(view.cbo_vehicle_type.currentData() or ""),
            "group_by": "hour" if show_hours else "day",
        }
        count_filters = {**payload, "include_hourly": show_hours}
        turns_resp = self.socket_client.call(Actions.STATS_VEHICLE_TURNS, count_filters)
        cmp_resp = self.socket_client.call(Actions.STATS_RESIDENT_VS_VISITOR, count_filters)
        rev_resp = self.socket_client.call(Actions.STATS_REVENUE, payload)

        previous_revenue = None
        if rev_resp.get("ok"):
            previous_end = start.addDays(-1)
            previous_start = previous_end.addDays(-start.daysTo(end))
            previous = self.socket_client.call(Actions.STATS_REVENUE, {
                **payload,
                "start_date": previous_start.toString("yyyy-MM-dd"),
                "end_date": previous_end.toString("yyyy-MM-dd"),
            })
            if previous.get("ok"):
                previous_revenue = previous.get("data")

        failed = next((response for response in (turns_resp, cmp_resp, rev_resp) if not response.get("ok")), None)
        stats_error = str(failed.get("error") or "Không thể tải đầy đủ số liệu thống kê.") if failed is not None else ""
        view.show_stats_error(zone_error or stats_error)
        view.apply_stats_data(
            turns_data=(turns_resp.get("data") or {}) if turns_resp.get("ok") else {},
            compare_data=(cmp_resp.get("data") or {}) if cmp_resp.get("ok") else {},
            revenue_data=(rev_resp.get("data") or {}) if rev_resp.get("ok") else {},
            previous_revenue=previous_revenue,
        )


class ManagerHistoryController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.show_history_error("Chưa kết nối Server — không thể tải lịch sử.")
            return

        mode = str(view.cbo_mode.currentData() or "entries")
        action = Actions.HISTORY_EXITS if mode == "exits" else Actions.HISTORY_ENTRIES
        payload = {
            "bien_so_xe": view.txt_plate.text().strip(),
            "loai_khach": str(view.cbo_guest.currentData() or ""),
            "start_date": view.dt_start.date().toString("yyyy-MM-dd"),
            "end_date": view.dt_end.date().toString("yyyy-MM-dd"),
            "limit": 200,
            "include_images": False,
        }
        resp = self.socket_client.call(action, payload)
        if not resp.get("ok"):
            view.show_history_error(f"Lỗi tải lịch sử: {resp.get('error')}")
            return
        data = resp.get("data") or {}
        view.apply_history_items(data.get("items") or [], mode=mode)

    def _open_selected_detail(self) -> None:
        view = self.view
        from modules.monitoring_notify_stats.client.views.stats_history_view import HistoryDetailDialog

        row_idx = view.tbl_history.currentRow()
        if row_idx < 0 or row_idx >= len(view._items):
            return
        selected = view._items[row_idx]
        detail = dict(selected)
        if self.socket_client is not None and self.socket_client.is_connected():
            resp = self.socket_client.call(
                Actions.HISTORY_SESSION_DETAIL,
                {"ma_luot_gui": selected.get("ma_luot_gui")},
            )
            if resp.get("ok"):
                detail = (resp.get("data") or {}).get("session") or detail
        dlg = HistoryDetailDialog(detail, parent=view)
        dlg.exec()
        dlg.deleteLater()


class ManagerNotifyController(ViewController):
    def __init__(self, view, socket_client) -> None:
        super().__init__(view, socket_client)
        self._sending = False

    def send_emergency(self, title: str, content: str) -> None:
        self._publish({
            "tieu_de": title,
            "noi_dung": content,
            "loai_thong_bao": NotifyTypes.KHAN_CAP.value,
            "muc_do": NotifyLevels.KHAN_CAP.value,
            "nhom_nguoi_nhan": NotifyRecipientGroups.TAT_CA.value,
            "chi_cu_dan_va_nhan_vien": True,
        }, label="cảnh báo")

    def send_notice(self, payload, dialog) -> bool:
        return self._publish(payload, label="thông báo", error_host=dialog)

    def _publish(self, payload, *, label: str, error_host=None) -> bool:
        view = self.view
        if view.read_only or self._sending:
            return False
        host = error_host if error_host is not None else view
        if self.socket_client is None or not self.socket_client.is_connected():
            ToastNotification.show_toast(host, "Chưa kết nối tới máy chủ.", variant="warning")
            return False

        self._sending = True
        for button in view.emergency_buttons:
            button.setEnabled(False)
        try:
            resp = self.socket_client.call(Actions.NOTIFY_PUBLISH, payload)
        finally:
            self._sending = False
            for button in view.emergency_buttons:
                button.setEnabled(True)
        if not resp.get("ok"):
            ToastNotification.show_toast(host, str(resp.get("error") or f"Gửi {label} thất bại."), variant="danger")
            return False
        data = resp.get("data") or {}
        ToastNotification.show_toast(
            view,
            f"Đã gửi {label} tới {data.get('tong_nguoi_nhan', 0)} tài khoản "
            f"({data.get('so_gui_thanh_cong', 0)} thành công, {data.get('so_gui_that_bai', 0)} lỗi).",
            variant="success" if int(data.get("so_gui_that_bai") or 0) == 0 else "warning",
        )
        self.refresh_data()
        return True

    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(Actions.NOTIFY_LIST_SENT, {})
        if not resp.get("ok"):
            return
        items = (resp.get("data") or {}).get("items") or []
        view.apply_sent_items(items)
