from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class DashboardController(ViewController):
    def refresh_data(self) -> None:
        """Gọi API `manager.dashboard_summary` từ Server và cập nhật giao diện."""
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.lbl_subtitle.setText("Chưa kết nối tới Server — hiển thị dữ liệu cục bộ.")
            return

        resp = self.socket_client.call(Actions.DASHBOARD_SUMMARY, {})
        if not resp.get("ok"):
            view.lbl_subtitle.setText(f"Lỗi tải Dashboard: {resp.get('error')}")
            return
        data = resp.get("data") or {}
        view.apply_dashboard_data(data)
