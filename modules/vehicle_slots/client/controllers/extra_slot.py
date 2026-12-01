from PySide6.QtWidgets import QDialog
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.constants import PricingGroups
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class ExtraSlotController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(Actions.SLOT_REQUEST_RESIDENT_DATA, {})
        if resp.get("ok") and isinstance(resp.get("data"), dict):
            view.set_data(resp["data"])

    def _open_request_dialog(self) -> None:
        view = self.view
        from modules.vehicle_slots.client.views.extra_slot_view import ExtraSlotRequestDialog

        extra_fee = float(view._pricing.get(PricingGroups.CHO_OTO_MUA_THEM.value) or 0.0)
        dlg = ExtraSlotRequestDialog(extra_fee=extra_fee, parent=view)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if self.socket_client is None:
            return
        resp = self.socket_client.call(Actions.SLOT_REQUEST_SUBMIT, dlg.get_payload())
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error") or "Gửi yêu cầu thất bại."), variant="danger")
            return
        ToastNotification.show_toast(view.window(), "Đã gửi yêu cầu mua thêm chỗ đỗ ô tô.", variant="success")
        self.refresh_data()
        view.tabs.setCurrentIndex(1)
