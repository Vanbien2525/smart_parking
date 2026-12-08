"""Wizard 3 bước khôi phục mật khẩu qua OTP Email (1.2.3, 2.1.3, 3.1.3, 4.1.3–4.1.6)."""

from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from modules.auth_infra_billing.client.controllers.forgot_password_dialog import ForgotPasswordOTPDialogController
from modules.auth_infra_billing.client.views.auth_dialog import AuthDialog
from modules.core_network.client.network.socket_client import SocketClient
from modules.monitoring_notify_stats.client.theme.tokens import Colors


class ForgotPasswordOTPDialog(AuthDialog):
    """Hộp thoại Wizard 3 bước khôi phục mật khẩu bằng mã OTP gửi qua Email."""

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__("Khôi phục mật khẩu — Smart Parking", parent)
        self.controller = ForgotPasswordOTPDialogController(self, socket_client)
        self._ma_yeu_cau_otp: str = ""
        self._reset_token: str = ""
        self._cooldown_remaining: int = 0

        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(1000)
        self._countdown_timer.timeout.connect(self._on_tick_cooldown)

        self._build_ui()
        self._set_step(0)
        if isinstance(parent, AuthDialog):
            self._set_auth_layout(parent._phone_mode, parent.size())
        else:
            self._set_auth_layout(self._default_phone_mode())

    def _build_ui(self) -> None:
        layout = self._form_layout
        title = QLabel("Quên mật khẩu", self._form)
        title.setObjectName("RecoveryHeading")
        title.setWordWrap(True)
        layout.addWidget(title)
        layout.addSpacing(13)

        step_row = QHBoxLayout()
        step_row.setSpacing(5)
        self._step_labels = [QLabel(text, self._form) for text in ("1. Email", "2. OTP", "3. Mật khẩu")]
        for label in self._step_labels:
            label.setObjectName("RecoveryStep")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            step_row.addWidget(label, 1)
        layout.addLayout(step_row)
        layout.addSpacing(17)

        self.stack = QStackedWidget(self._form)
        self.stack.addWidget(self._build_step1_email())
        self.stack.addWidget(self._build_step2_otp())
        self.stack.addWidget(self._build_step3_reset())
        layout.addWidget(self.stack)

        self.lbl_feedback = QLabel(self._form)
        self.lbl_feedback.setWordWrap(True)
        self.lbl_feedback.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_feedback.hide()
        layout.addWidget(self.lbl_feedback)
        layout.addSpacing(6)

        back = self._button("Quay lại đăng nhập", self._form, "LoginForgot")
        back.clicked.connect(self.reject)
        layout.addWidget(back, alignment=Qt.AlignmentFlag.AlignHCenter)

    def _build_step1_email(self) -> QWidget:
        page, layout = self._step_page()
        self.txt_email = self._input(page, "Nhập email đã đăng ký")
        self.txt_email.setInputMethodHints(Qt.InputMethodHint.ImhEmailCharactersOnly)
        self.txt_email.returnPressed.connect(self.controller._on_send_otp)
        self._add_field(layout, "Địa chỉ email", self.txt_email)
        layout.addSpacing(8)
        layout.addWidget(self._hint("Mã OTP sẽ được gửi tới email này.", page))
        layout.addSpacing(15)
        self.btn_send_otp = self._button("Gửi mã OTP", page)
        self.btn_send_otp.clicked.connect(self.controller._on_send_otp)
        layout.addWidget(self.btn_send_otp)
        layout.addStretch(1)
        return page

    def _build_step2_otp(self) -> QWidget:
        page, layout = self._step_page()
        self.lbl_otp_target = self._hint("Nhập mã OTP đã gửi qua email.", page)
        layout.addWidget(self.lbl_otp_target)
        layout.addSpacing(10)
        self.txt_otp = self._input(page, "Nhập 6 chữ số")
        self.txt_otp.setObjectName("RecoveryCode")
        self.txt_otp.setMaxLength(6)
        self.txt_otp.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.txt_otp.setInputMethodHints(Qt.InputMethodHint.ImhDigitsOnly)
        self.txt_otp.returnPressed.connect(self.controller._on_verify_otp)
        self._add_field(layout, "Mã xác thực", self.txt_otp)
        layout.addSpacing(15)

        self.btn_verify_otp = self._button("Xác minh OTP", page)
        self.btn_verify_otp.clicked.connect(self.controller._on_verify_otp)
        layout.addWidget(self.btn_verify_otp)

        self.btn_resend = self._button("Gửi lại OTP", page, "LoginForgot")
        self.btn_resend.clicked.connect(self.controller._on_resend_otp)
        layout.addWidget(self.btn_resend, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        return page

    def _build_step3_reset(self) -> QWidget:
        page, layout = self._step_page()
        self.txt_new_pw = self._input(page, "Tối thiểu 6 ký tự")
        self.txt_new_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self._add_field(layout, "Mật khẩu mới", self.txt_new_pw)
        layout.addSpacing(12)
        self.txt_confirm_pw = self._input(page, "Nhập lại mật khẩu mới")
        self.txt_confirm_pw.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_confirm_pw.returnPressed.connect(self.controller._on_reset_password)
        self._add_field(layout, "Xác nhận mật khẩu", self.txt_confirm_pw)
        layout.addSpacing(15)
        self.btn_reset_pw = self._button("Đặt lại mật khẩu", page)
        self.btn_reset_pw.clicked.connect(self.controller._on_reset_password)
        layout.addWidget(self.btn_reset_pw)
        layout.addStretch(1)
        return page

    @staticmethod
    def _step_page() -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        return page, layout

    @staticmethod
    def _input(parent: QWidget, placeholder: str) -> QLineEdit:
        field = QLineEdit(parent)
        field.setProperty("loginField", True)
        field.setMinimumHeight(44)
        field.setPlaceholderText(placeholder)
        return field

    @staticmethod
    def _hint(text: str, parent: QWidget) -> QLabel:
        label = QLabel(text, parent)
        label.setObjectName("RecoveryHint")
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        return label

    @staticmethod
    def _button(text: str, parent: QWidget, object_name: str = "LoginSubmit") -> QPushButton:
        button = QPushButton(text, parent)
        button.setObjectName(object_name)
        button.setMinimumHeight(44)
        button.setAutoDefault(False)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        return button

    def _set_step(self, step_index: int) -> None:
        for idx, label in enumerate(self._step_labels):
            phase = "current" if idx == step_index else "done" if idx < step_index else "pending"
            label.setProperty("phase", phase)
            label.style().unpolish(label)
            label.style().polish(label)
            policy = QSizePolicy.Policy.Preferred if idx == step_index else QSizePolicy.Policy.Ignored
            self.stack.widget(idx).setSizePolicy(QSizePolicy.Policy.Expanding, policy)
        self.stack.setCurrentIndex(step_index)
        self.stack.updateGeometry()
        (self.txt_email, self.txt_otp, self.txt_new_pw)[step_index].setFocus()

    def _show_feedback(self, message: str, is_error: bool = True) -> None:
        if is_error:
            bg, text, border = Colors.ERROR_BG, Colors.ERROR_TEXT, Colors.ERROR_BORDER
        else:
            bg, text, border = Colors.SUCCESS_BG, Colors.SUCCESS_TEXT, Colors.SUCCESS_BORDER
        self.lbl_feedback.setStyleSheet(
            f"background-color: {bg}; color: {text}; border: 1px solid {border}; "
            "border-radius: 6px; padding: 7px 9px; margin-top: 8px; font-size: 12px;"
        )
        self.lbl_feedback.setText(message)
        self.lbl_feedback.setVisible(True)

    def _clear_feedback(self) -> None:
        self.lbl_feedback.setVisible(False)
        self.lbl_feedback.clear()

    def _start_cooldown(self, seconds: int) -> None:
        self._cooldown_remaining = max(0, int(seconds))
        self._update_resend_button()
        if self._cooldown_remaining > 0:
            self._countdown_timer.start()
        else:
            self._countdown_timer.stop()

    def _on_tick_cooldown(self) -> None:
        self._cooldown_remaining = max(0, self._cooldown_remaining - 1)
        self._update_resend_button()
        if self._cooldown_remaining <= 0:
            self._countdown_timer.stop()

    def _update_resend_button(self) -> None:
        if self._cooldown_remaining > 0:
            self.btn_resend.setEnabled(False)
            self.btn_resend.setText(f"Gửi lại sau ({self._cooldown_remaining}s)")
        else:
            self.btn_resend.setEnabled(True)
            self.btn_resend.setText("Gửi lại OTP")

    def done(self, result: int) -> None:
        self._countdown_timer.stop()
        super().done(result)
