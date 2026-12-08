from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class LoginDialogController(ViewController):
    def _connect_server(self) -> bool:
        view = self.view
        view._clear_error()
        if self.socket_client is None:
            view._show_error("Chưa khởi tạo SocketClient.")
            return False
        if self.socket_client.is_connected():
            return True
        ok = self.socket_client.connect_to_server(timeout=4.0)
        if not ok:
            view._show_error(f"Không thể kết nối tới máy chủ {self.socket_client.host}.")
        return ok

    def _on_login_clicked(self) -> None:
        view = self.view
        view._clear_error()
        username = view.txt_username.text().strip()
        password = view.txt_password.text()
        if not username or not password:
            view._show_error("Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.")
            return
        if not self._connect_server():
            return

        view.btn_login.setEnabled(False)
        try:
            resp = self.socket_client.call(
                Actions.AUTH_LOGIN,
                {"ten_dang_nhap": username, "mat_khau": password},
                timeout=8.0,
            )
        finally:
            view.btn_login.setEnabled(True)

        if not resp.get("ok"):
            self.socket_client.disconnect()
            view._show_error(str(resp.get("error") or "Đăng nhập thất bại."))
            return

        view.login_result = resp.get("data") or {}
        view.login_succeeded.emit(view.login_result)
        view.accept()
