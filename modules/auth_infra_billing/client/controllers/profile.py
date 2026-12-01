from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.monitoring_notify_stats.client.theme.tokens import Colors
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class ProfileController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(Actions.AUTH_GET_PROFILE, {})
        if resp.get("ok") and resp.get("data"):
            view.apply_profile(resp["data"].get("profile") or {})

    def _on_save_profile(self) -> None:
        view = self.view
        if view.vai_tro == Roles.ADMIN.value:
            return
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.AUTH_UPDATE_PROFILE,
            {
                "ho_ten": view.txt_ho_ten.text().strip(),
                "so_cccd": view.txt_cccd.text().strip(),
                "so_dien_thoai": view.txt_phone.text().strip(),
                "email": view.txt_email.text().strip(),
                "dia_chi": view.txt_dia_chi.text().strip(),
            },
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(
                view.window(),
                str(resp.get("error") or "Không cập nhật được hồ sơ."),
                variant="danger",
            )
            return
        view.apply_profile((resp.get("data") or {}).get("profile") or {})
        ToastNotification.show_toast(view.window(), "Đã lưu thông tin hồ sơ cá nhân.", variant="success")

    def _on_change_password(self) -> None:
        view = self.view
        view.lbl_pw_msg.setVisible(False)
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.AUTH_CHANGE_PASSWORD,
            {
                "mat_khau_hien_tai": view.txt_old_pw.text(),
                "mat_khau_moi": view.txt_new_pw.text(),
                "xac_nhan_mat_khau": view.txt_confirm_pw.text(),
            },
        )
        if not resp.get("ok"):
            view.lbl_pw_msg.setStyleSheet(f"color: {Colors.ERROR_TEXT}; font-size: 12px; font-weight: 600; border: none;")
            view.lbl_pw_msg.setText(str(resp.get("error") or "Đổi mật khẩu thất bại."))
            view.lbl_pw_msg.setVisible(True)
            return

        view.txt_old_pw.clear()
        view.txt_new_pw.clear()
        view.txt_confirm_pw.clear()
        view.lbl_pw_msg.setStyleSheet(f"color: {Colors.SUCCESS_TEXT}; font-size: 12px; font-weight: 600; border: none;")
        view.lbl_pw_msg.setText("Đổi mật khẩu thành công.")
        view.lbl_pw_msg.setVisible(True)

    def _on_logout_clicked(self) -> None:
        view = self.view
        if self.socket_client is not None and self.socket_client.is_connected():
            self.socket_client.call(Actions.AUTH_LOGOUT, {})
        view.logout_requested.emit()
