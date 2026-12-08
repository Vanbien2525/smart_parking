from typing import Any, Dict
from PySide6.QtWidgets import QDialog
from modules.vehicle_slots.client.controllers.slot_picker import SlotPickerController
from modules.vehicle_slots.client.views.slot_picker_dialog import SlotPickerDialog
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.constants import RequestStatus, VehicleRequestTypes
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class VehicleApprovalController(ViewController):
    def _request_filters(self) -> Dict[str, Any]:
        view = self.view
        return {
            "trang_thai_duyet": view.cbo_v_status.currentData(),
            "loai_yeu_cau": view.cbo_v_type.currentData(),
            "ma_loai_xe": view.cbo_v_vehicle_type.currentData(),
            "keyword": view.txt_v_kw.text().strip(),
        }

    def refresh_requests(self) -> None:
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        filters = self._request_filters()
        kind = filters["loai_yeu_cau"]
        vehicles, purchases = [], []
        if kind != "mua_them_cho":
            response = self.socket_client.call(Actions.VEHICLE_MANAGER_LIST_REQUESTS, filters)
            if not response.get("ok"):
                self._show_load_error(response)
                return
            vehicles = (response.get("data") or {}).get("items") or []
        if kind in ("all", "mua_them_cho") and filters["ma_loai_xe"] != "XE_MAY":
            response = self.socket_client.call(Actions.SLOT_REQUEST_MANAGER_LIST, {
                "trang_thai_duyet": filters["trang_thai_duyet"], "keyword": filters["keyword"],
            })
            if not response.get("ok"):
                self._show_load_error(response)
                return
            purchases = (response.get("data") or {}).get("requests") or []
        self.view.set_requests(vehicles, purchases)

    def _show_load_error(self, response: Dict[str, Any]) -> None:
        ToastNotification.show_toast(
            self.view.window(), str(response.get("error") or "Không thể tải danh sách yêu cầu."), variant="danger"
        )

    def load_registration_image(self, vehicle_id, path) -> str:
        client = SlotPickerController(self.socket_client)
        if not path or not client.connected():
            return ""
        response = client.registration_image(vehicle_id, path)
        return (response.get("data") or {}).get("image_base64") or ""

    def approve_request(self, request: Dict[str, Any], dialog: QDialog) -> None:
        if not self._can_decide(request):
            return

        purchase = request.get("ma_yeu_cau_cho") is not None
        if purchase:
            action = Actions.SLOT_REQUEST_APPROVE
            payload = {"ma_yeu_cau_cho": request["ma_yeu_cau_cho"]}
        else:
            action = Actions.VEHICLE_APPROVE_REQUEST
            payload = {"ma_yeu_cau_xe": request["ma_yeu_cau_xe"]}

        requires_space = purchase or request.get("loai_yeu_cau") in (
            VehicleRequestTypes.DANG_KY_MOI.value, VehicleRequestTypes.HOAT_DONG_LAI.value,
        )
        if requires_space:
            picker = SlotPickerDialog(
                title="Cấp ô đỗ ô tô" if purchase else "Phân bổ chỗ đỗ",
                ma_loai_xe="O_TO" if purchase else str(request.get("ma_loai_xe") or "O_TO"),
                ma_can_ho=str(request.get("ma_can_ho") or ""),
                summary_info=request,
                socket_client=self.socket_client,
                ma_phuong_tien=request.get("ma_phuong_tien"),
                show_cavet_panel=not purchase,
                parent=dialog,
            )
            if picker.exec() != QDialog.DialogCode.Accepted:
                return
            slot, zone = picker.selected_slot_code(), picker.selected_zone_code()
            if purchase:
                if not slot:
                    return
                payload["ma_vi_tri"] = slot
            else:
                if slot:
                    payload["ma_vi_tri_co_dinh"] = slot
                if zone:
                    payload["ma_khu_vuc_phan_cong"] = zone
            if not slot and not zone:
                return

        self._save_decision(action, payload, dialog, "Đã duyệt yêu cầu.")

    def reject_request(self, request: Dict[str, Any], reason: str, dialog: QDialog) -> None:
        reason = reason.strip()
        if not reason or not self._can_decide(request):
            return
        if request.get("ma_yeu_cau_cho") is not None:
            action = Actions.SLOT_REQUEST_REJECT
            payload = {"ma_yeu_cau_cho": request["ma_yeu_cau_cho"], "ly_do_tu_choi": reason}
        else:
            action = Actions.VEHICLE_REJECT_REQUEST
            payload = {"ma_yeu_cau_xe": request["ma_yeu_cau_xe"], "ly_do_phan_hoi": reason}
        self._save_decision(action, payload, dialog, "Đã từ chối yêu cầu.")

    def _can_decide(self, request: Dict[str, Any]) -> bool:
        return (not self.view.read_only and request.get("trang_thai_duyet") == RequestStatus.CHO_DUYET.value
                and self.socket_client is not None)

    def _save_decision(self, action, payload, dialog: QDialog, success: str) -> None:
        response = self.socket_client.call(action, payload)
        if not response.get("ok"):
            ToastNotification.show_toast(
                dialog, str(response.get("error") or "Không thể xử lý yêu cầu."), variant="danger", from_top=True,
            )
            return
        dialog.accept()
        self.view.refresh_data()
        ToastNotification.show_toast(self.view.window(), success, variant="success", from_top=True)
