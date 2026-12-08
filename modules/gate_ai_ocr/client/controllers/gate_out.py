from PySide6.QtCore import QTimer
from modules.gate_ai_ocr.client.ai.camera_worker import encode_bgr_to_base64
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.constants import PaymentMethods
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class GateOutController(ViewController):
    def lookup_plate(self, plate: str) -> bool:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view._apply_error_state("Chưa kết nối tới máy chủ.")
            return False

        resp = self.socket_client.call(Actions.GATE_OUT_CHECK, {"bien_so": plate})
        if not resp.get("ok"):
            view._apply_error_state(str(resp.get("error") or "Không tìm thấy xe trong bãi."))
            return False
        view.apply_out_check_data(resp.get("data") or {})
        return True

    def confirm_gate_out(self) -> None:
        view = self.view
        if not view.btn_confirm_exit.isEnabled() or not view._out_data:
            return
        plate = str(view._out_data.get("bien_so_xe") or "")
        if not plate:
            return
        if self.socket_client is None or not self.socket_client.is_connected():
            ToastNotification.show_toast(view, "Chưa kết nối tới Server.", variant="danger")
            return

        method = (
            PaymentMethods.CHUYEN_KHOAN_QR.value
            if view.rad_qr.isChecked()
            else PaymentMethods.TIEN_MAT.value
        )
        payload = {
            "bien_so": plate,
            "loai_khach": view._out_data.get("loai_khach"),
            "phuong_thuc_thanh_toan": method,
            "gate_out_image_base64": encode_bgr_to_base64(view._captured_bgr),
        }
        if view._out_data.get("loai_khach") == "vang_lai":
            payload["so_tien_du_kien"] = view._out_data["so_tien_phai_thu"]

        view.btn_confirm_exit.setEnabled(False)
        view.btn_capture_ocr.setEnabled(False)
        view.badge_barrier.setText("ĐANG MỞ BARIE...")
        view.badge_barrier.set_variant("info")

        resp = self.socket_client.call(Actions.GATE_OUT_CONFIRM, payload)
        if not resp.get("ok"):
            view.btn_capture_ocr.setEnabled(True)
            if resp.get("error_code") == "GATE_FEE_CHANGED":
                view.badge_barrier.setText("ĐANG ĐÓNG")
                view.badge_barrier.set_variant("neutral")
                if self.lookup_plate(plate):
                    ToastNotification.show_toast(view, str(resp["error"]), variant="danger", from_top=True)
                return
            view.badge_barrier.setText("LỖI MỞ CỔNG")
            view.badge_barrier.set_variant("danger")
            view.btn_confirm_exit.setEnabled(True)
            ToastNotification.show_toast(view, str(resp.get("error") or "Không thể xác nhận xe ra."), variant="danger")
            return

        view._out_data = None
        view._update_payment_qr()
        data = resp.get("data") or {}
        view.badge_barrier.setText("ĐÃ QUA CỔNG")
        view.badge_barrier.set_variant("success")
        ToastNotification.show_toast(
            view,
            str(data.get("message") or f"Đã mở cổng ra cho xe {plate}."),
            variant="success",
            duration_ms=4000,
            from_top=True,
        )
        view.gate_exit_completed.emit(data.get("exit") or {})
        QTimer.singleShot(1500, view._reset_after_exit)
