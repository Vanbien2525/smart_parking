from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class StaffMonitorController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.lbl_sub.setText("Chưa kết nối Server — không thể tải sơ đồ.")
            return
        ma_khu_vuc = str(view.cbo_zone.currentData() or "")
        resp = self.socket_client.call(
            Actions.MONITOR_OVERVIEW_MAP,
            {"ma_khu_vuc": ma_khu_vuc} if ma_khu_vuc else {},
        )
        if resp.get("ok"):
            view.apply_overview_data(resp.get("data") or {})


class StaffNotifyInboxController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.lbl_sub.setText("Chưa kết nối Server — không thể tải hộp thư.")
            return
        resp = self.socket_client.call(
            Actions.NOTIFY_MY_INBOX,
            {
                "only_unread": view.chk_only_unread.isChecked(),
                "loai_thong_bao": str(view.cbo_type.currentData() or ""),
            },
        )
        if not resp.get("ok"):
            view.lbl_sub.setText(f"Lỗi tải thông báo: {resp.get('error')}")
            return
        view.apply_inbox_data(resp.get("data") or {})

    def _on_row_selected(self) -> None:
        view = self.view
        row_idx = view.tbl_inbox.currentRow()
        if 0 <= row_idx < len(view._items):
            item = view._items[row_idx]
            if self.socket_client is not None and self.socket_client.is_connected():
                resp = self.socket_client.call(
                    Actions.NOTIFY_GET_DETAIL,
                    {"ma_thong_bao": item.get("ma_thong_bao")},
                )
                if resp.get("ok"):
                    item = (resp.get("data") or {}).get("notification") or item
            view._show_detail(item)

    def _on_ack_selected(self) -> None:
        view = self.view
        if not view._selected_item or self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.NOTIFY_ACK_EMERGENCY,
            {"ma_thong_bao": view._selected_item.get("ma_thong_bao")},
        )
        if resp.get("ok"):
            ToastNotification.show_toast(view, "Đã xác nhận tiếp nhận thông báo.", variant="success")
            self.refresh_data()

    def _on_mark_read_selected(self) -> None:
        view = self.view
        if not view._selected_item or self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.NOTIFY_MARK_READ,
            {"ma_thong_bao": view._selected_item.get("ma_thong_bao")},
        )
        if resp.get("ok"):
            ToastNotification.show_toast(view, "Đã đánh dấu đã đọc.", variant="success")
            self.refresh_data()

    def _on_mark_all_read(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(Actions.NOTIFY_MARK_READ, {"mark_all": True})
        if resp.get("ok"):
            ToastNotification.show_toast(view, "Đã đánh dấu đọc toàn bộ thông báo.", variant="success")
            self.refresh_data()
