from typing import Any, Dict
from PySide6.QtCore import QTimer
from modules.gate_ai_ocr.client.ai.camera_worker import encode_bgr_to_base64
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.constants import VehicleTypes
from modules.core_network.shared.protocol import Actions
from modules.core_network.shared.validators import normalize_plate
from modules.core_network.client.controllers.view_controller import ViewController


class GateInController(ViewController):
    def check_current_plate(self, detected_type: str = "") -> None:
        view = self.view
        plate = normalize_plate(view.txt_plate.text())
        if not plate:
            ToastNotification.show_toast(view, "Vui lòng nhập biển số xe.", variant="warning")
            return
        view.txt_plate.setText(plate)

        if self.socket_client is None or not self.socket_client.is_connected():
            ToastNotification.show_toast(view, "Chưa kết nối tới Server.", variant="danger")
            return

        payload: Dict[str, Any] = {"bien_so": plate}
        if detected_type:
            payload["loai_xe"] = detected_type

        resp = self.socket_client.call(Actions.GATE_IN_CHECK, payload)
        if not resp.get("ok"):
            view._apply_error_state(str(resp.get("error") or "Không thể kiểm tra biển số."))
            return
        view.apply_check_result(resp.get("data") or {})

    def confirm_gate_in(self) -> None:
        view = self.view
        if not view._check_data:
            return
        if self.socket_client is None or not self.socket_client.is_connected():
            ToastNotification.show_toast(view, "Chưa kết nối tới Server.", variant="danger")
            return

        plate = normalize_plate(view.txt_plate.text() or str(view._check_data.get("bien_so_xe") or ""))
        branch = str(view._check_data.get("phan_nhanh") or "vang_lai")
        payload: Dict[str, Any] = {
            "bien_so": plate,
            "loai_khach": branch,
            "gate_image_base64": encode_bgr_to_base64(view._captured_bgr),
        }
        if branch == "cu_dan":
            payload["ma_phuong_tien"] = view._check_data.get("ma_phuong_tien")
        else:
            vtype = str(view.cbo_vis_type.currentData() or VehicleTypes.O_TO.value)
            target = view.cbo_vis_assign.currentData() or {}
            payload["ma_loai_xe"] = vtype
            payload["ma_vi_tri"] = target.get("ma_vi_tri")
            payload["ma_khu_vuc"] = target.get("ma_khu_vuc")

        view.btn_open_gate.setEnabled(False)
        view.badge_barrier.setText("ĐANG MỞ BARIE...")
        view.badge_barrier.set_variant("info")

        resp = self.socket_client.call(Actions.GATE_IN_CONFIRM, payload)
        if not resp.get("ok"):
            view.badge_barrier.setText("LỖI MỞ CỔNG")
            view.badge_barrier.set_variant("danger")
            view.btn_open_gate.setEnabled(True)
            ToastNotification.show_toast(view, str(resp.get("error") or "Không thể mở cổng."), variant="danger")
            return

        data = resp.get("data") or {}
        view.badge_barrier.setText("ĐÃ QUA CỔNG")
        view.badge_barrier.set_variant("success")
        ToastNotification.show_toast(
            view,
            str(data.get("message") or f"Đã mở cổng cho xe {plate} vào bãi."),
            variant="success",
            duration_ms=4000,
        )
        view.gate_entry_completed.emit(data.get("entry") or {})
        QTimer.singleShot(1500, view._reset_after_entry)
