from PySide6.QtWidgets import QDialog, QInputDialog, QMessageBox
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.constants import PricingGroups, VehicleRequestTypes
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController
from modules.vehicle_slots.client.controllers.slot_picker import SlotPickerController


class ResidentVehicleController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(Actions.VEHICLE_RESIDENT_LIST, {})
        if resp.get("ok") and isinstance(resp.get("data"), dict):
            view.set_data(resp["data"])

    def slot_options(self, moving=False, *, buying=False):
        if self.socket_client is None or not self.socket_client.is_connected():
            return {}, "Chưa kết nối tới Server."
        payload = {"slot_options": True, "moving": moving}
        if buying:
            payload["buying"] = True
        resp = self.socket_client.call(Actions.VEHICLE_RESIDENT_LIST, payload)
        if not resp.get("ok"):
            return {}, str(resp.get("error") or "Không tải được danh sách chỗ đỗ.")
        return resp.get("data") or {}, None

    def _make_request_dialog(self, vehicle=None, *, stored_photos=None, reactivating=False) -> QDialog:
        from modules.vehicle_slots.client.views.vehicle_view import VehicleRequestDialog

        options, error = self.slot_options(moving=vehicle is not None and not reactivating)
        dialog = VehicleRequestDialog(
            vehicle=vehicle, parent=self.view, options=options,
            load_purchase_options=self._load_purchase_options if vehicle is None else None,
            stored_photos=stored_photos, reactivating=reactivating,
        )
        if error:
            ToastNotification.show_toast(dialog, error, variant="danger", from_top=True)
        return dialog

    def load_vehicle_photos(self, vehicle):
        return SlotPickerController(self.socket_client).vehicle_photos(vehicle)

    def _load_purchase_options(self):
        options, error = self.slot_options(buying=True)
        if error or not options.get("O_TO"):
            return {}, 0.0, error or "Hiện chưa có ô đỗ trống để mua thêm."
        resp = self.socket_client.call(Actions.SLOT_REQUEST_RESIDENT_DATA, {})
        if not resp.get("ok"):
            return {}, 0.0, str(resp.get("error") or "Không tải được thông tin mua thêm ô đỗ.")
        pricing = (resp.get("data") or {}).get("pricing") or {}
        return options, pricing.get(PricingGroups.CHO_OTO_MUA_THEM.value) or 0.0, None

    def _open_register_dialog(self, *, buying=False) -> None:
        view = self.view
        dlg = self._make_request_dialog()
        if buying:
            dlg.select_purchase()
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if self.socket_client is None:
            return
        action = Actions.SLOT_REQUEST_SUBMIT if dlg.buying else Actions.VEHICLE_SUBMIT_REQUEST
        resp = self.socket_client.call(action, dlg.get_payload(), timeout=10.0)
        if not resp.get("ok"):
            ToastNotification.show_toast(
                view, str(resp.get("error") or "Gửi yêu cầu thất bại."), variant="danger", from_top=True,
            )
            return
        message = "Đã gửi yêu cầu mua thêm ô đỗ." if dlg.buying else "Đã gửi yêu cầu đăng ký xe."
        ToastNotification.show_toast(view, message, variant="success", from_top=True)
        self.refresh_data()
        view.tabs.setCurrentIndex(1)

    def _open_edit_dialog(self, vehicle, stored_photos=None) -> None:
        photos = stored_photos if stored_photos is not None else self.load_vehicle_photos(vehicle)
        dlg = self._make_request_dialog(vehicle=vehicle, stored_photos=photos)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        self._submit_action(Actions.VEHICLE_SUBMIT_REQUEST, dlg.get_payload(),
                            "Đã gửi yêu cầu chỉnh sửa thông tin xe.", show_history=True)

    def _open_reactivation_dialog(self, vehicle) -> None:
        dlg = self._make_request_dialog(vehicle=vehicle, reactivating=True)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        self._submit_action(Actions.VEHICLE_SUBMIT_REQUEST, dlg.get_payload(),
                            "Đã gửi yêu cầu hoạt động trở lại.", show_history=True)

    def _submit_stop_vehicle(self, vehicle) -> None:
        view = self.view
        reason, ok = QInputDialog.getText(
            view,
            "Ngừng hoạt động",
            f"Nhập lý do ngừng hoạt động xe {vehicle.get('bien_so_xe')}:",
        )
        if not ok:
            return
        self._submit_action(
            Actions.VEHICLE_SUBMIT_REQUEST,
            {
                "loai_yeu_cau": VehicleRequestTypes.NGUNG_DANG_KY.value,
                "ma_phuong_tien": vehicle["ma_phuong_tien"],
                "ly_do": reason.strip() or "Cư dân không còn nhu cầu sử dụng",
            },
            "Đã gửi yêu cầu ngừng hoạt động.", show_history=True,
        )

    def cancel_request(self, request) -> None:
        if QMessageBox.question(self.view, "Hủy yêu cầu", "Bạn muốn hủy yêu cầu đang chờ duyệt?") != QMessageBox.StandardButton.Yes:
            return
        extra_slot = "ma_yeu_cau_cho" in request
        action = Actions.SLOT_REQUEST_CANCEL if extra_slot else Actions.VEHICLE_CANCEL_REQUEST
        key = "ma_yeu_cau_cho" if extra_slot else "ma_yeu_cau_xe"
        self._submit_action(action, {key: request[key]}, "Đã hủy yêu cầu.")

    def delete_vehicle(self, vehicle) -> None:
        confirmed = QMessageBox.question(
            self.view, "Xóa xe", f"Xóa xe {vehicle['bien_so_xe']} khỏi danh sách? Lịch sử yêu cầu vẫn được lưu.",
        )
        if confirmed == QMessageBox.StandardButton.Yes:
            self._submit_action(Actions.VEHICLE_DELETE, {"ma_phuong_tien": vehicle["ma_phuong_tien"]},
                                "Đã xóa xe khỏi danh sách.")

    def _submit_action(self, action, payload, message, *, show_history=False) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            ToastNotification.show_toast(view, "Chưa kết nối tới Server.", variant="warning", from_top=True)
            return
        resp = self.socket_client.call(action, payload, timeout=10.0)
        if not resp.get("ok"):
            ToastNotification.show_toast(
                view, str(resp.get("error") or "Thao tác thất bại."), variant="danger", from_top=True,
            )
            return
        ToastNotification.show_toast(view, message, variant="success", from_top=True)
        self.refresh_data()
        if show_history:
            view.tabs.setCurrentIndex(1)
