from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class ManagerMonitorController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.lbl_sub.setText("Chưa kết nối Server — không thể tải dữ liệu giám sát.")
            return

        ma_khu_vuc = str(view.cbo_zone.currentData() or "")
        req_payload = {"ma_khu_vuc": ma_khu_vuc} if ma_khu_vuc else {}

        ov_resp = self.socket_client.call(Actions.MONITOR_OVERVIEW_MAP, req_payload)
        if ov_resp.get("ok"):
            view.apply_overview_data(ov_resp.get("data") or {})

        act_resp = self.socket_client.call(Actions.MONITOR_ACTIVE_PARKINGS, req_payload)
        if act_resp.get("ok"):
            view._active_items = (act_resp.get("data") or {}).get("items") or []

        av_resp = self.socket_client.call(
            Actions.MONITOR_AVAILABLE_SLOTS, {**req_payload, "include_allocated": True}
        )
        if av_resp.get("ok"):
            view._available_items = (av_resp.get("data") or {}).get("items") or []

        occ_resp = self.socket_client.call(Actions.MONITOR_OCCUPIED_SLOTS, req_payload)
        if occ_resp.get("ok"):
            view._occupied_items = (occ_resp.get("data") or {}).get("items") or []

        view._render_table()


class ManagerStatsController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.lbl_sub.setText("Chưa kết nối Server — không thể tải thống kê.")
            return

        payload = {
            "start_date": view.dt_start.date().toString("yyyy-MM-dd"),
            "end_date": view.dt_end.date().toString("yyyy-MM-dd"),
            "ma_khu_vuc": str(view.cbo_zone.currentData() or ""),
            "ma_loai_xe": str(view.cbo_vehicle_type.currentData() or ""),
            "group_by": str(view.cbo_group.currentData() or "day"),
        }
        turns_resp = self.socket_client.call(Actions.STATS_VEHICLE_TURNS, payload)
        cmp_resp = self.socket_client.call(Actions.STATS_RESIDENT_VS_VISITOR, payload)
        rev_resp = self.socket_client.call(Actions.STATS_REVENUE, payload)

        view.apply_stats_data(
            turns_data=(turns_resp.get("data") or {}) if turns_resp.get("ok") else {},
            compare_data=(cmp_resp.get("data") or {}) if cmp_resp.get("ok") else {},
            revenue_data=(rev_resp.get("data") or {}) if rev_resp.get("ok") else {},
        )


class ManagerHistoryController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.lbl_sub.setText("Chưa kết nối Server — không thể tải lịch sử.")
            return

        mode = str(view.cbo_mode.currentData() or "entries")
        action = Actions.HISTORY_EXITS if mode == "exits" else Actions.HISTORY_ENTRIES
        payload = {
            "bien_so_xe": view.txt_plate.text().strip(),
            "loai_khach": str(view.cbo_guest.currentData() or ""),
            "start_date": view.dt_start.date().toString("yyyy-MM-dd"),
            "end_date": view.dt_end.date().toString("yyyy-MM-dd"),
            "limit": 200,
        }
        resp = self.socket_client.call(action, payload)
        if not resp.get("ok"):
            view.lbl_sub.setText(f"Lỗi tải lịch sử: {resp.get('error')}")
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


class ManagerNotifyController(ViewController):
    def _on_save_draft(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            ToastNotification.show_toast(view, "Chưa kết nối tới Server.", variant="warning")
            return
        resp = self.socket_client.call(Actions.NOTIFY_SAVE_DRAFT, view._collect_form_payload())
        if not resp.get("ok"):
            ToastNotification.show_toast(view, str(resp.get("error") or "Lỗi lưu nháp."), variant="danger")
            return
        data = resp.get("data") or {}
        view._draft_id = str(data.get("draft_id") or "")
        view.lbl_draft_status.setText(f"Đã lưu nháp: {view._draft_id}")
        ToastNotification.show_toast(view, f"Đã lưu nháp {view._draft_id}.", variant="success")

    def _on_publish(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            ToastNotification.show_toast(view, "Chưa kết nối tới Server.", variant="warning")
            return
        resp = self.socket_client.call(Actions.NOTIFY_PUBLISH, view._collect_form_payload())
        if not resp.get("ok"):
            ToastNotification.show_toast(view, str(resp.get("error") or "Gửi thông báo thất bại."), variant="danger")
            return
        data = resp.get("data") or {}
        view._draft_id = None
        view.lbl_draft_status.setText("Đã phát hành thông báo.")
        ToastNotification.show_toast(
            view,
            f"Đã phát thông báo tới {data.get('tong_nguoi_nhan', 0)} tài khoản "
            f"(OK: {data.get('so_gui_thanh_cong', 0)}, Lỗi: {data.get('so_gui_that_bai', 0)}).",
            variant="success" if int(data.get("so_gui_that_bai") or 0) == 0 else "warning",
        )
        self.refresh_data()

    def _on_retry_selected(self) -> None:
        view = self.view
        row_idx = view.tbl_sent.currentRow()
        if row_idx < 0 or row_idx >= len(view._sent_items):
            ToastNotification.show_toast(view, "Vui lòng chọn thông báo cần thử gửi lại.", variant="warning")
            return
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        nid = view._sent_items[row_idx].get("ma_thong_bao")
        resp = self.socket_client.call(
            Actions.NOTIFY_RETRY_FAILED,
            {"ma_thong_bao": nid, "include_unacked": True},
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view, str(resp.get("error") or "Thử gửi lại thất bại."), variant="danger")
            return
        data = resp.get("data") or {}
        ToastNotification.show_toast(
            view,
            f"Đã thử gửi lại {data.get('retried_count', 0)} lượt (Thành công: {data.get('so_gui_thanh_cong', 0)}).",
            variant="success",
        )
        self.refresh_data()

    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(Actions.NOTIFY_LIST_SENT, {})
        if not resp.get("ok"):
            return
        items = (resp.get("data") or {}).get("items") or []
        view.apply_sent_items(items)
