from typing import Optional
from PySide6.QtWidgets import QInputDialog, QMessageBox
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class ShiftRevenueController(ViewController):
    def refresh_data(self, ma_ca_lam_viec: Optional[str] = None) -> bool:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            if view.isVisible():
                ToastNotification.show_toast(view, "Chưa kết nối tới Server.", variant="danger")
            return False
        payload = {"ma_ca_lam_viec": ma_ca_lam_viec} if ma_ca_lam_viec else {}
        resp = self.socket_client.call(Actions.SHIFT_GET_REVENUE, payload)
        if not resp.get("ok"):
            ToastNotification.show_toast(
                view,
                str(resp.get("error") or "Không thể tải doanh thu ca."),
                variant="danger",
            )
            return False
        view.apply_shift_data(resp.get("data") or {})
        return True

    def refresh_schedule(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(Actions.SHIFT_LIST_SCHEDULE, {"thang": view.schedule.month()})
        if resp.get("ok"):
            view.schedule.set_shifts((resp.get("data") or {}).get("items") or [])
        else:
            ToastNotification.show_toast(
                view, str(resp.get("error") or "Không thể tải lịch làm việc."), variant="danger",
            )

    def _on_close_shift_clicked(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            ToastNotification.show_toast(view, "Chưa kết nối tới Server.", variant="danger")
            return
        confirm = QMessageBox.question(
            view,
            "Xác nhận chốt ca trực",
            f"Bạn có chắc chắn muốn chốt ca {view._current_shift.get('ten_ca', '')} "
            f"({view.card_total.lbl_value.text()})?",
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        note, ok = QInputDialog.getText(
            view,
            "Ghi chú bàn giao ca",
            "Nhập ghi chú bàn giao cuối ca (có thể bỏ trống):",
        )
        if not ok:
            return

        resp = self.socket_client.call(
            Actions.SHIFT_CLOSE,
            {
                "ma_ca_lam_viec": view._current_shift.get("ma_ca_lam_viec"),
                "ghi_chu": note.strip(),
            },
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view, str(resp.get("error") or "Không thể chốt ca."), variant="danger")
            return

        ToastNotification.show_toast(
            view,
            str((resp.get("data") or {}).get("message") or "Đã chốt ca thành công."),
            variant="success",
            duration_ms=4500,
        )
        view.refresh_data()
