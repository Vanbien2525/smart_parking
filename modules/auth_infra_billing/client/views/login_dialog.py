"""Màn hình Đăng nhập hệ thống Smart Parking — Chung cư Đào Tiên (PySide6)."""

from typing import Any, Dict, Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QToolButton,
    QWidget,
)

from modules.auth_infra_billing.client.controllers.login_dialog import LoginDialogController
from modules.auth_infra_billing.client.views.auth_dialog import AuthDialog
from modules.core_network.client.network.socket_client import SocketClient


def _device_icon(phone: bool) -> QIcon:
    pixmap = QPixmap(48, 48)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor("#293949"), 1.9)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    if phone:
        painter.drawRoundedRect(QRectF(7, 2.5, 10, 19), 2, 2)
        painter.drawLine(QPointF(10.5, 18.25), QPointF(13.5, 18.25))
    else:
        painter.drawRoundedRect(QRectF(4.5, 4.75, 15, 12), 1.5, 1.5)
        painter.drawRoundedRect(QRectF(2.25, 18.5, 19.5, 2), 0.8, 0.8)
    painter.end()
    return QIcon(pixmap)


class LoginDialog(AuthDialog):
    """Hộp thoại Đăng nhập dùng chung cho 4 vai trò (1.2.1, 2.1.1, 3.1.1, 4.1.1)."""

    login_succeeded = Signal(dict)

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__("Đăng nhập — Smart Parking Chung cư Đào Tiên", parent)
        self.controller = LoginDialogController(self, socket_client)
        self.login_result: Optional[Dict[str, Any]] = None

        self._build_ui()
        self._set_layout_mode(self._default_phone_mode())
        self.txt_username.setFocus()

    def _build_ui(self) -> None:
        form = self._form
        layout = self._form_layout

        self._mode_heading = heading = QHBoxLayout()
        heading.setSpacing(12)
        title = QLabel("Đăng nhập", form)
        title.setObjectName("LoginHeading")
        heading.addWidget(title, 1)
        self.btn_layout_mode = QToolButton(form)
        self.btn_layout_mode.setObjectName("LoginLayoutSwitch")
        self.btn_layout_mode.setIconSize(QSize(12, 12))
        self.btn_layout_mode.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.btn_layout_mode.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_layout_mode.clicked.connect(self._toggle_layout_mode)
        layout.addLayout(heading)
        layout.addSpacing(24)

        self.txt_username = QLineEdit(form)
        self.txt_username.setProperty("loginField", True)
        self.txt_username.setMinimumHeight(47)
        self.txt_username.setPlaceholderText("Nhập tên đăng nhập")
        self._add_field(layout, "Tên đăng nhập", self.txt_username)
        layout.addSpacing(17)

        self.txt_password = QLineEdit(form)
        self.txt_password.setProperty("loginField", True)
        self.txt_password.setMinimumHeight(47)
        self.txt_password.setEchoMode(QLineEdit.EchoMode.Password)
        self.txt_password.setPlaceholderText("Nhập mật khẩu")
        self.txt_password.setTextMargins(0, 0, 56, 0)

        self.btn_toggle_pw = QPushButton("Hiện", self.txt_password)
        self.btn_toggle_pw.setObjectName("LoginPasswordToggle")
        self.btn_toggle_pw.setAccessibleName("Hiện mật khẩu")
        self.btn_toggle_pw.setAutoDefault(False)
        self.btn_toggle_pw.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_toggle_pw.setCheckable(True)
        self.btn_toggle_pw.setMinimumSize(44, 40)
        self.btn_toggle_pw.toggled.connect(self._toggle_password_visibility)

        password_actions = QHBoxLayout(self.txt_password)
        password_actions.setContentsMargins(0, 0, 7, 0)
        password_actions.addStretch(1)
        password_actions.addWidget(self.btn_toggle_pw)
        self._add_field(layout, "Mật khẩu", self.txt_password)
        layout.addSpacing(18)

        self.lbl_error = QLabel(form)
        self.lbl_error.setObjectName("LoginError")
        self.lbl_error.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_error.setWordWrap(True)
        self.lbl_error.hide()
        layout.addWidget(self.lbl_error)

        self.btn_login = QPushButton("Đăng nhập", form)
        self.btn_login.setObjectName("LoginSubmit")
        self.btn_login.setMinimumHeight(48)
        self.btn_login.setDefault(True)
        self.btn_login.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_login.clicked.connect(self.controller._on_login_clicked)
        layout.addWidget(self.btn_login)
        layout.addSpacing(10)

        self.btn_forgot = QPushButton("Quên mật khẩu?", form)
        self.btn_forgot.setObjectName("LoginForgot")
        self.btn_forgot.setAutoDefault(False)
        self.btn_forgot.setMinimumHeight(44)
        self.btn_forgot.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_forgot.clicked.connect(self._open_forgot_password)
        layout.addWidget(self.btn_forgot, alignment=Qt.AlignmentFlag.AlignHCenter)

        self._mode_footer = QHBoxLayout()
        self._mode_footer.addStretch(1)
        self._root_layout.addLayout(self._mode_footer)

        self.setTabOrder(self.txt_username, self.txt_password)
        self.setTabOrder(self.txt_password, self.btn_toggle_pw)
        self.setTabOrder(self.btn_toggle_pw, self.btn_login)
        self.setTabOrder(self.btn_login, self.btn_forgot)

    def _toggle_layout_mode(self) -> None:
        self._set_layout_mode(not self._phone_mode)

    def _set_layout_mode(self, phone: bool) -> None:
        self._mode_heading.removeWidget(self.btn_layout_mode)
        self._mode_footer.removeWidget(self.btn_layout_mode)
        footer_margins = (0, 0, 0, 0) if phone else (0, 0, 9, 8)
        self._mode_footer.setContentsMargins(*footer_margins)
        button_size = 44 if phone else 32
        self.btn_layout_mode.setFixedSize(button_size, button_size)
        button_layout = self._mode_heading if phone else self._mode_footer
        button_layout.addWidget(self.btn_layout_mode)
        self.setTabOrder(self.btn_forgot, self.btn_layout_mode)

        label = "Chuyển sang chế độ laptop" if phone else "Chuyển sang chế độ điện thoại"
        self.btn_layout_mode.setIcon(_device_icon(phone=not phone))
        self.btn_layout_mode.setToolTip(label)
        self.btn_layout_mode.setAccessibleName(label)

        self._set_auth_layout(phone)

    def _toggle_password_visibility(self, checked: bool) -> None:
        self.txt_password.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self.btn_toggle_pw.setText("Ẩn" if checked else "Hiện")
        self.btn_toggle_pw.setAccessibleName("Ẩn mật khẩu" if checked else "Hiện mật khẩu")

    def _show_error(self, message: str) -> None:
        self.lbl_error.setText(message)
        self.lbl_error.setVisible(True)

    def _clear_error(self) -> None:
        self.lbl_error.clear()
        self.lbl_error.setVisible(False)

    def _open_forgot_password(self) -> None:
        from modules.auth_infra_billing.client.views.forgot_password_dialog import ForgotPasswordOTPDialog

        if not self.controller._connect_server():
            return
        client = self.controller.socket_client
        try:
            dlg = ForgotPasswordOTPDialog(socket_client=client, parent=self)
            dlg.exec()
            dlg.deleteLater()
        finally:
            client.disconnect()
