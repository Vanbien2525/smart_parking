from PySide6.QtWidgets import QDialog, QInputDialog
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.constants import VehicleRequestTypes
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class ResidentVehicleController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(Actions.VEHICLE_RESIDENT_LIST, {})
        if resp.get("ok") and isinstance(resp.get("data"), dict):
            view.set_data(resp["data"])

    def _open_register_dialog(self) -> None:
        view = self.view
        from modules.vehicle_slots.client.views.vehicle_view import VehicleRequestDialog

        dlg = VehicleRequestDialog(parent=view)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if self.socket_client is None:
            return
        resp = self.socket_client.call(Actions.VEHICLE_SUBMIT_REQUEST, dlg.get_payload(), timeout=10.0)
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error") or "Gửi yêu cầu thất bại."), variant="danger")
            return
        ToastNotification.show_toast(view.window(), "Đã gửi yêu cầu đăng ký xe mới thành công.", variant="success")
        self.refresh_data()
        view.tabs.setCurrentIndex(1)

    def _open_edit_dialog(self) -> None:
        view = self.view
        from modules.vehicle_slots.client.views.vehicle_view import VehicleRequestDialog

        v = view._current_vehicle()
        if v is None or self.socket_client is None:
            return
        dlg = VehicleRequestDialog(vehicle=v, parent=view)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        resp = self.socket_client.call(Actions.VEHICLE_SUBMIT_REQUEST, dlg.get_payload(), timeout=10.0)
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error") or "Gửi yêu cầu thất bại."), variant="danger")
            return
        ToastNotification.show_toast(view.window(), "Đã gửi yêu cầu chỉnh sửa thông tin xe.", variant="success")
        self.refresh_data()
        view.tabs.setCurrentIndex(1)

    def _submit_stop_vehicle(self) -> None:
        view = self.view
        v = view._current_vehicle()
        if v is None or self.socket_client is None:
            return
        reason, ok = QInputDialog.getText(
            view,
            "Ngừng đăng ký xe (3.2.5)",
            f"Nhập lý do ngừng đăng ký xe {v.get('bien_so_xe')}:",
        )
        if not ok:
            return
        resp = self.socket_client.call(
            Actions.VEHICLE_SUBMIT_REQUEST,
            {
                "loai_yeu_cau": VehicleRequestTypes.NGUNG_DANG_KY.value,
                "ma_phuong_tien": v["ma_phuong_tien"],
                "ly_do": reason.strip() or "Cư dân không còn nhu cầu sử dụng",
            },
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error") or "Thao tác thất bại."), variant="danger")
            return
        ToastNotification.show_toast(view.window(), "Đã gửi yêu cầu ngừng đăng ký xe.", variant="info")
        self.refresh_data()
        view.tabs.setCurrentIndex(1)
