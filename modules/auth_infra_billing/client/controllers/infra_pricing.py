from typing import Any, Dict
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class InfraPricingController(ViewController):
    def refresh_zones(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.INFRA_LIST_ZONES, {"keyword": view.txt_zone_kw.text().strip()}
        )
        if resp.get("ok") and resp.get("data"):
            view.set_zones(resp["data"].get("items") or [])

    def refresh_slots(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.INFRA_LIST_SLOTS,
            {
                "keyword": view.txt_slot_kw.text().strip(),
                "ma_khu_vuc": view.cbo_slot_zone.currentData(),
                "trang_thai_vi_tri": view.cbo_slot_status.currentData(),
            },
        )
        if resp.get("ok") and resp.get("data"):
            view.set_slots(resp["data"].get("items") or [])

    def refresh_pricing(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.PRICING_LIST,
            {
                "nhom_ap_dung": view.cbo_price_group.currentData(),
                "trang_thai_gia": view.cbo_price_status.currentData(),
            },
        )
        if resp.get("ok") and resp.get("data"):
            view.set_pricing_list(resp["data"].get("items") or [])

    def _call_action(self, action: str, payload: Dict[str, Any], ok_msg: str) -> bool:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return False
        resp = self.socket_client.call(action, payload)
        if not resp.get("ok"):
            ToastNotification.show_toast(
                view.window(),
                str(resp.get("error") or "Thao tác thất bại."),
                variant="danger",
            )
            return False
        ToastNotification.show_toast(view.window(), ok_msg, variant="success")
        return True
