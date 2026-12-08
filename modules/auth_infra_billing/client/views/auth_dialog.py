"""Khung ảnh nền và lớp kính dùng chung cho đăng nhập và khôi phục mật khẩu."""

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import QBoxLayout, QDialog, QFrame, QLabel, QLineEdit, QVBoxLayout, QWidget

from modules.monitoring_notify_stats.client.theme.role_shell import phone_window_size


_ASSETS = Path(__file__).resolve().parents[1] / "assets"


class AuthDialog(QDialog):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._phone_mode = False
        self._resizable_limit = self.maximumSize()
        self._backgrounds: dict[bool, QPixmap] = {}
        self.setWindowTitle(title)
        self.setObjectName("LuxuryLogin")
        self.setModal(True)
        self.setStyleSheet((_ASSETS / "login.qss").read_text(encoding="utf-8"))

        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self._root_layout.setSpacing(0)
        self._content_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._root_layout.addLayout(self._content_layout, 1)

        brand = QWidget(self)
        self._brand_layout = QVBoxLayout(brand)
        self._brand_layout.setContentsMargins(0, 0, 0, 0)
        self._brand_layout.setSpacing(5)
        rule = QFrame(brand)
        rule.setObjectName("LoginBrandRule")
        rule.setFixedSize(40, 2)
        self._brand_layout.addWidget(rule)
        self._brand_layout.addSpacing(8)
        name = QLabel("Smart Parking", brand)
        name.setObjectName("LoginBrand")
        self._brand_layout.addWidget(name)
        estate = QLabel("CHUNG CƯ ĐÀO TIÊN", brand)
        estate.setObjectName("LoginEstate")
        self._brand_layout.addWidget(estate)
        self._content_layout.addWidget(brand, 1)

        self._form = QFrame(self)
        self._form.setObjectName("LoginForm")
        self._content_layout.addWidget(self._form)
        self._form_layout = QVBoxLayout(self._form)
        self._form_layout.setSpacing(0)

    @property
    def phone_mode(self) -> bool:
        return self._phone_mode

    def _default_phone_mode(self) -> bool:
        screen = self.screen()
        return screen is not None and screen.availableGeometry().width() < 760

    def _set_auth_layout(self, phone: bool, size: QSize | None = None) -> None:
        self._phone_mode = phone
        if phone not in self._backgrounds:
            filename = "login-arrival.png" if phone else "login-arrival-wide.png"
            self._backgrounds[phone] = QPixmap(str(_ASSETS / filename))

        if not phone:
            self.setMaximumSize(self._resizable_limit)
            self.setMinimumSize(710, 0)
        direction = QBoxLayout.Direction.TopToBottom if phone else QBoxLayout.Direction.LeftToRight
        self._content_layout.setDirection(direction)
        self._content_layout.setSpacing(12 if phone else 24)
        margins = (14, 20, 14, 20) if phone else (36, 22, 35, 14)
        self._content_layout.setContentsMargins(*margins)
        brand_alignment = Qt.AlignmentFlag.AlignTop if phone else Qt.AlignmentFlag.AlignBottom
        self._brand_layout.setAlignment(Qt.AlignmentFlag.AlignLeft | brand_alignment)
        self._content_layout.setAlignment(
            self._form, Qt.AlignmentFlag.AlignBottom if phone else Qt.AlignmentFlag.AlignVCenter
        )
        if phone:
            self._form.setMinimumWidth(0)
            self._form.setMaximumWidth(self._resizable_limit.width())
        else:
            self._form.setFixedWidth(356)
        form_margins = (18, 19, 18, 15) if phone else (24, 23, 24, 17)
        self._form_layout.setContentsMargins(*form_margins)

        screen = self.screen()
        self._root_layout.activate()
        if phone:
            self.setFixedSize(size if size is not None else phone_window_size(screen))
        else:
            if size is None:
                size = QSize(830, 520)
            if screen is not None:
                available = screen.availableGeometry()
                size = size.boundedTo(QSize(max(1, available.width() - 24), max(1, available.height() - 48)))
            self.resize(size)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        bounds = QRectF(self.rect())
        painter.fillRect(bounds, QColor("#E4E8EB"))

        photo = self._backgrounds.get(self._phone_mode)
        if photo is not None and not photo.isNull():
            scale = max(bounds.width() / photo.width(), bounds.height() / photo.height())
            width = bounds.width() / scale
            height = bounds.height() / scale
            crop = QRectF((photo.width() - width) / 2, (photo.height() - height) / 2, width, height)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(bounds, photo, crop)

        if self._phone_mode:
            light = QLinearGradient(0, 0, 0, bounds.height() * 0.22)
        else:
            light = QLinearGradient(0, bounds.height(), 0, bounds.height() * 0.72)
        light.setColorAt(0, QColor(248, 251, 253, 225))
        light.setColorAt(1, QColor(248, 251, 253, 0))
        painter.fillRect(bounds, light)

    @staticmethod
    def _add_field(layout: QVBoxLayout, text: str, field: QLineEdit) -> None:
        caption = QLabel(text)
        caption.setObjectName("LoginFieldLabel")
        caption.setBuddy(field)
        layout.addWidget(caption)
        layout.addSpacing(7)
        layout.addWidget(field)
