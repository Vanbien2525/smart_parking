from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class StaffMonitorController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            if view.isVisible():
                ToastNotification.show_toast(view, "Chưa kết nối Server — không thể tải sơ đồ.", variant="danger")
            return
        resp = self.socket_client.call(Actions.MONITOR_OVERVIEW_MAP, {"include_capacity": True})
        if resp.get("ok"):
            view.apply_overview_data(resp.get("data") or {})
        elif view.isVisible():
            ToastNotification.show_toast(view, str(resp.get("error") or "Không thể tải sơ đồ."), variant="danger")
