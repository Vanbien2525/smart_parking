from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class StaffLookupController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.lbl_sub.setText("Chưa kết nối tới Server — không thể tra cứu.")
            return
        resp = self.socket_client.call(
            Actions.GATE_LOOKUP_VEHICLE,
            {
                "search_plate": view.txt_search.text().strip(),
                "trang_thai_filter": str(view.cbo_status.currentData() or "all"),
                "loai_khach_filter": str(view.cbo_guest.currentData() or "all"),
                "include_images": True,
            },
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view, str(resp.get("error") or "Lỗi tra cứu xe."), variant="danger")
            return
        view.apply_lookup_data(resp.get("data") or {})
