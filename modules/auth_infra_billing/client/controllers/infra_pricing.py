from typing import Any, Dict
from modules.auth_infra_billing.parking_slot_search import search_parking_slots
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController
from modules.vehicle_slots.client.controllers.slot_picker import SlotPickerController


class InfraPricingController(ViewController):
    def load_slot_allocation(self, slot: Dict[str, Any]) -> Dict[str, Any] | None:
        if self.socket_client is None or not self.socket_client.is_connected():
            ToastNotification.show_toast(self.view, "Chưa kết nối tới máy chủ.", variant="warning")
            return None

        response = self.socket_client.call(Actions.SLOT_REQUEST_MANAGER_LIST, {"keyword": slot["ma_vi_tri"]})
        if not response.get("ok"):
            message = str(response.get("error") or "Không tải được phân bổ ô đỗ.")
            ToastNotification.show_toast(self.view, message, variant="danger")
            return None

        allocations = (response.get("data") or {}).get("allocations") or []
        allocation = next((row for row in allocations if row.get("ma_vi_tri") == slot["ma_vi_tri"]
                           and row.get("ma_can_ho") == slot.get("can_ho_so_huu")
                           and row.get("ma_phan_bo") is not None), None)
        if allocation is None:
            ToastNotification.show_toast(self.view, "Phân bổ ô đỗ đã thay đổi.", variant="warning")
            self.refresh_slots()
        return allocation

    def refresh_zones(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        keyword = view.txt_zone_kw.text().strip() if view.section in (None, "zones") else ""
        resp = self.socket_client.call(Actions.INFRA_LIST_ZONES, {"keyword": keyword})
        if resp.get("ok") and resp.get("data"):
            view.set_zones(resp["data"].get("items") or [])

    def refresh_slots(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        include_vehicle = view.section == "slots" and not view.read_only
        keyword = view.txt_slot_kw.text().strip()
        resp = self.socket_client.call(
            Actions.INFRA_LIST_SLOTS,
            {
                "keyword": "" if include_vehicle else keyword,
                "ma_khu_vuc": view.cbo_slot_zone.currentData(),
                "trang_thai_vi_tri": view.cbo_slot_status.currentData(),
                "include_vehicle": include_vehicle,
            },
        )
        if resp.get("ok") and resp.get("data"):
            items = resp["data"].get("items") or []
            view.set_slots(search_parking_slots(items, keyword) if include_vehicle else items)

    def load_slot_photos(self, vehicle: Dict[str, Any]) -> tuple[str, list[str]]:
        if vehicle.get("ma_phuong_tien") is not None:
            return SlotPickerController(self.socket_client).vehicle_photos(vehicle)
        if vehicle.get("ma_luot_gui") and self.socket_client is not None and self.socket_client.is_connected():
            response = self.socket_client.call(Actions.HISTORY_SESSION_DETAIL, {"ma_luot_gui": vehicle["ma_luot_gui"]})
            session = (response.get("data") or {}).get("session") or {}
            return session.get("anh_vao") or "", []
        return "", []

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

    def _call_action(self, action: str, payload: Dict[str, Any], ok_msg: str, *, error_parent=None) -> bool:
        return self._call_change(action, payload, ok_msg, error_parent=error_parent) is not None

    def _call_change(self, action: str, payload: Dict[str, Any], ok_msg: str, *, error_parent=None) -> Dict[str, Any] | None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            if error_parent is not None:
                ToastNotification.show_toast(error_parent, "Chưa kết nối tới máy chủ.", variant="warning")
            return None
        resp = self.socket_client.call(action, payload)
        if not resp.get("ok"):
            ToastNotification.show_toast(
                error_parent or view.window(),
                str(resp.get("error") or "Thao tác thất bại."),
                variant="danger",
            )
            return None
        ToastNotification.show_toast(view.window(), ok_msg, variant="success")
        return resp.get("data") or {}
