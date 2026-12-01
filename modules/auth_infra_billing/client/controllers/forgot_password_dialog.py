from typing import Optional
from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.shared.protocol import Actions
from modules.core_network.shared.validators import validate_email
from modules.core_network.client.controllers.view_controller import ViewController


class ForgotPasswordOTPDialogController(ViewController):
    def _require_connected_client(self) -> Optional[SocketClient]:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view._show_feedback("Chưa kết nối tới TCP Socket Server.", is_error=True)
            return None
        return self.socket_client

    def _on_send_otp(self) -> None:
        view = self.view
        view._clear_feedback()
        email = view.txt_email.text().strip().lower()
        if not validate_email(email):
            view._show_feedback("Vui lòng nhập địa chỉ email hợp lệ.", is_error=True)
            return
        client = self._require_connected_client()
        if client is None:
            return

        view.btn_send_otp.setEnabled(False)
        try:
            resp = client.call(Actions.AUTH_REQUEST_OTP, {"email": email}, timeout=15.0)
        finally:
            view.btn_send_otp.setEnabled(True)

        if not resp.get("ok"):
            view._show_feedback(str(resp.get("error") or "Không gửi được mã OTP."), is_error=True)
            return

        data = resp.get("data") or {}
        view._ma_yeu_cau_otp = str(data.get("ma_yeu_cau_otp") or "")
        cooldown = int(data.get("resend_cooldown") or 60)
        view.lbl_otp_target.setText(f"Mã OTP đã được gửi tới: {data.get('email', email)}")
        view._set_step(1)
        view._start_cooldown(cooldown)
        view._show_feedback("Đã gửi mã OTP qua Email thành công.", is_error=False)

    def _on_resend_otp(self) -> None:
        view = self.view
        view._clear_feedback()
        client = self._require_connected_client()
        if client is None:
            return
        resp = client.call(
            Actions.AUTH_RESEND_OTP,
            {"ma_yeu_cau_otp": view._ma_yeu_cau_otp},
            timeout=15.0,
        )
        if not resp.get("ok"):
            view._show_feedback(str(resp.get("error") or "Không thể gửi lại OTP."), is_error=True)
            return
        data = resp.get("data") or {}
        view._start_cooldown(int(data.get("resend_cooldown") or 60))
        view._show_feedback("Đã gửi lại mã OTP mới vào email của bạn.", is_error=False)

    def _on_verify_otp(self) -> None:
        view = self.view
        view._clear_feedback()
        otp_code = view.txt_otp.text().strip()
        if len(otp_code) != 6 or not otp_code.isdigit():
            view._show_feedback("Mã OTP phải gồm đúng 6 chữ số.", is_error=True)
            return
        client = self._require_connected_client()
        if client is None:
            return

        resp = client.call(
            Actions.AUTH_VERIFY_OTP,
            {"ma_yeu_cau_otp": view._ma_yeu_cau_otp, "ma_otp": otp_code},
            timeout=8.0,
        )
        if not resp.get("ok"):
            view._show_feedback(str(resp.get("error") or "Mã OTP không đúng."), is_error=True)
            return

        data = resp.get("data") or {}
        view._reset_token = str(data.get("reset_token") or "")
        view._countdown_timer.stop()
        view._set_step(2)
        view._show_feedback("Xác minh OTP hợp lệ. Hãy nhập mật khẩu mới.", is_error=False)

    def _on_reset_password(self) -> None:
        view = self.view
        view._clear_feedback()
        new_pw = view.txt_new_pw.text()
        confirm_pw = view.txt_confirm_pw.text()
        if len(new_pw) < 6:
            view._show_feedback("Mật khẩu mới phải có ít nhất 6 ký tự.", is_error=True)
            return
        if new_pw != confirm_pw:
            view._show_feedback("Mật khẩu xác nhận không khớp.", is_error=True)
            return
        client = self._require_connected_client()
        if client is None:
            return

        resp = client.call(
            Actions.AUTH_RESET_PASSWORD,
            {
                "reset_token": view._reset_token,
                "mat_khau_moi": new_pw,
                "xac_nhan": confirm_pw,
            },
            timeout=8.0,
        )
        if not resp.get("ok"):
            view._show_feedback(str(resp.get("error") or "Đặt lại mật khẩu thất bại."), is_error=True)
            return
        view.accept()
