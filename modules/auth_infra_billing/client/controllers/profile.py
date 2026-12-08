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
        profile = (resp.get("data") or {}).get("profile")
        if resp.get("ok") and profile:
            view.apply_profile(profile, preserve_edits=True)

    def _on_save_profile(self) -> None:
        view = self.view
        if view.vai_tro == Roles.ADMIN.value:
            return
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        avatar = getattr(view, "pending_avatar", None)
        changes = view.profile_changes()
        if avatar:
            changes["anh_dai_dien"] = avatar
        resp = self.socket_client.call(Actions.AUTH_UPDATE_PROFILE, changes)
        if not resp.get("ok"):
            self._show_save_result(str(resp.get("error") or "Không cập nhật được hồ sơ."), "danger")
            return
        profile = (resp.get("data") or {}).get("profile") or {}
        if avatar and profile.get("anh_dai_dien") != avatar:
            message = "Máy chủ chưa xác nhận lưu ảnh đại diện. Ảnh vẫn ở chế độ xem trước."
            if "anh_dai_dien" not in profile:
                message = "Máy chủ chưa hỗ trợ lưu ảnh đại diện. Hãy khởi động lại Server rồi thử lưu lại."
            self._show_save_result(message, "danger")
            return
        if avatar:
            view.pending_avatar = None
        view.apply_profile(profile)
        self._show_save_result("Đã lưu thông tin hồ sơ cá nhân.", "success")

    def _show_save_result(self, message: str, variant: str) -> None:
        view = self.view
        use_top_toast = view.vai_tro != Roles.ADMIN.value
        ToastNotification.show_toast(
            view if use_top_toast else view.window(), message, variant=variant, from_top=use_top_toast,
        )

    def _on_change_password(self) -> None:
        view = self.view
        view.lbl_pw_msg.setVisible(False)
        if self.socket_client is None or not self.socket_client.is_connected():
            self._show_password_result("Chưa kết nối tới máy chủ.", success=False)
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
            self._show_password_result(str(resp.get("error") or "Đổi mật khẩu thất bại."), success=False)
            return

        view.txt_old_pw.clear()
        view.txt_new_pw.clear()
        view.txt_confirm_pw.clear()
        self._show_password_result("Đổi mật khẩu thành công.", success=True)

    def _show_password_result(self, message: str, *, success: bool) -> None:
        view = self.view
        if view.vai_tro != Roles.ADMIN.value:
            self._show_save_result(message, "success" if success else "danger")
            return
        color = Colors.SUCCESS_TEXT if success else Colors.ERROR_TEXT
        view.lbl_pw_msg.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600; border: none;")
        view.lbl_pw_msg.setText(message)
        view.lbl_pw_msg.setVisible(True)

    def _on_logout_clicked(self) -> None:
        view = self.view
        if self.socket_client is not None and self.socket_client.is_connected():
            self.socket_client.call(Actions.AUTH_LOGOUT, {})
        view.logout_requested.emit()
