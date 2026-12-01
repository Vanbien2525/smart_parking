from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class LoginDialogController(ViewController):
    def _bind_socket_signals(self) -> None:
        view = self.view
        if self.socket_client is not None:
            self.socket_client.connection_state_changed.connect(view._on_connection_changed)

    def _sync_connection_badge(self) -> None:
        view = self.view
        if self.socket_client is not None and self.socket_client.is_connected():
            view.badge_conn.setText(f"Online · {self.socket_client.host}:{self.socket_client.port}")
            view.badge_conn.set_variant("success")
        else:
            view.badge_conn.setText("Chưa kết nối Server")
            view.badge_conn.set_variant("warning")

    def _reconnect_server(self) -> None:
        view = self.view
        if self.socket_client is None:
            view._show_error("Chưa khởi tạo SocketClient.")
            return
        host = view.txt_host.text().strip() or "127.0.0.1"
        try:
            port = int(view.txt_port.text().strip() or "5555")
        except ValueError:
            view._show_error("Port kết nối phải là số nguyên.")
            return
        view._clear_error()
        ok = self.socket_client.connect_to_server(host=host, port=port, timeout=4.0)
        if not ok:
            view._show_error(f"Không thể kết nối tới {host}:{port}.")

    def _on_login_clicked(self) -> None:
        view = self.view
        view._clear_error()
        username = view.txt_username.text().strip()
        password = view.txt_password.text()
        if not username or not password:
            view._show_error("Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.")
            return
        if self.socket_client is None:
            view._show_error("Chưa cấu hình SocketClient.")
            return
        if not self.socket_client.is_connected():
            self._reconnect_server()
            if not self.socket_client.is_connected():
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
            view._show_error(str(resp.get("error") or "Đăng nhập thất bại."))
            return

        view.login_result = resp.get("data") or {}
        view.login_succeeded.emit(view.login_result)
        view.accept()
