from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class StaffLookupController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            ToastNotification.show_toast(view, "Chưa kết nối tới Server — không thể tra cứu.", variant="danger")
            return
        resp = self.socket_client.call(
            Actions.GATE_LOOKUP_VEHICLE,
            {
                "search_plate": view.txt_search.text().strip(),
                "trang_thai_filter": str(view.cbo_status.currentData() or "all"),
                "loai_khach_filter": str(view.cbo_guest.currentData() or "all"),
                "include_images": False,
            },
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view, str(resp.get("error") or "Lỗi tra cứu xe."), variant="danger")
            return
        view.apply_lookup_data(resp.get("data") or {})

    def load_turn_images(self, turn):
        stay_id = turn.get("ma_luot_gui")
        if not stay_id or self.socket_client is None or not self.socket_client.is_connected():
            return
        response = self.socket_client.call(Actions.HISTORY_SESSION_DETAIL, {"ma_luot_gui": stay_id})
        if response.get("ok"):
            session = (response.get("data") or {}).get("session") or {}
            turn.update(anh_vao_base64=session.get("anh_vao"), anh_ra_base64=session.get("anh_ra"))
