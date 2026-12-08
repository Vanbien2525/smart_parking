"""Khung cửa sổ tách biệt theo từng vai trò (Sidebar + Topbar + Stacked Pages)."""

from math import hypot, isfinite
from pathlib import Path
from typing import Dict, Optional

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QScreen
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QScroller,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from modules.monitoring_notify_stats.client.theme.components import RoleBadge, SectionCard, StatCard
from modules.monitoring_notify_stats.client.theme.tokens import Layout

_QSS_PATH = Path(__file__).resolve().parent / "styles.qss"
_PORCELAIN_QSS_PATH = _QSS_PATH.with_name("porcelain.qss")
_RESIDENT_EMERALD_QSS_PATH = _QSS_PATH.with_name("resident-emerald.qss")
_RESIDENT_PHONE_QSS_PATH = _QSS_PATH.with_name("resident-phone.qss")
PARKING_MONITOR_THEME = _QSS_PATH.with_name("parking-monitor.qss")
_ARRIVAL_IMAGE = Path(__file__).resolve().parents[3] / "auth_infra_billing/client/assets/login-arrival-wide.png"


def apply_design_stylesheet(widget: Optional[QWidget] = None) -> None:
    """Nạp stylesheet Design DNA cho QApplication hoặc một widget độc lập."""
    if not _QSS_PATH.exists():
        return
    qss = _QSS_PATH.read_text(encoding="utf-8")
    app = QApplication.instance()
    if app is not None and not app.styleSheet():
        app.setStyleSheet(qss)
    elif widget is not None and not widget.styleSheet():
        widget.setStyleSheet(qss)


def apply_porcelain_stylesheet(window: QWidget, extra: str = "") -> None:
    porcelain = _PORCELAIN_QSS_PATH.read_text(encoding="utf-8")
    window.setStyleSheet(f"{window.styleSheet()}\n{porcelain}\n{extra}")


def apply_resident_emerald_stylesheet(widget: QWidget, page_style: Path, *, phone_mode: bool = False) -> None:
    """Phối màu các điều khiển dùng chung với kiểu trình bày của trang cư dân."""
    common = _RESIDENT_EMERALD_QSS_PATH.read_text(encoding="utf-8")
    phone = _RESIDENT_PHONE_QSS_PATH.read_text(encoding="utf-8") if phone_mode else ""
    widget.setStyleSheet(f"{common}\n{page_style.read_text(encoding='utf-8')}\n{phone}")


def resident_scroll_layout(widget: QWidget) -> QVBoxLayout:
    """Cuộn nội dung dài trên điện thoại, để lộ nền chung phía sau."""
    outer = QVBoxLayout(widget)
    outer.setContentsMargins(0, 0, 0, 0)
    scroll = QScrollArea(widget)
    scroll.setObjectName("ResidentPageScroll")
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    host = QWidget()
    scroll.setWidget(host)
    host.setAutoFillBackground(False)
    scroll.viewport().setAutoFillBackground(False)
    QScroller.grabGesture(scroll.viewport(), QScroller.ScrollerGestureType.TouchGesture)
    outer.addWidget(scroll)
    return QVBoxLayout(host)


def resident_phone_dialog_size(parent: QWidget) -> QSize:
    return QSize(392, 620).boundedTo(parent.window().size())


def phone_window_size(screen: QScreen | None) -> QSize:
    """Giữ chiều cao của khung 6,9 inch và nới chiều ngang khi màn hình đủ chỗ."""
    width, height = 6, 13
    units = 65
    room = None
    if screen is not None:
        dpi = screen.physicalDotsPerInch()
        if isfinite(dpi) and dpi > 0:
            units = max(54, round(6.9 * dpi / hypot(width, height)))
        room = screen.availableGeometry().size() - QSize(24, 56)
        units = max(1, min(units, room.width() // width, room.height() // height))
    preview_width = round(width * units * 1.10)
    if room is not None:
        preview_width = min(preview_width, max(1, room.width()))
    return QSize(preview_width, height * units)


def compact_resident_card(card: SectionCard) -> None:
    card.layout().setContentsMargins(12, 12, 12, 12)
    card.title_label.setWordWrap(True)
    card.subtitle_label.setWordWrap(True)


def apply_staff_stylesheet(window: QWidget) -> None:
    """Nạp giao diện nhân viên và thống nhất các khung dùng chung."""
    for card in window.findChildren(SectionCard):
        card.setStyleSheet("")
        card.layout().setStretchFactor(card.body_layout, 1)
    for component_type in (RoleBadge, StatCard):
        for component in window.findChildren(component_type):
            component.setStyleSheet("")
    apply_porcelain_stylesheet(window)


class ArrivalBackdrop:
    def __init__(self) -> None:
        self._image = QPixmap(str(_ARRIVAL_IMAGE))

    def paint(self, widget: QWidget) -> None:
        bounds = QRectF(widget.contentsRect())
        if bounds.isEmpty():
            return
        painter = QPainter(widget)
        painter.fillRect(bounds, QColor("#F5F4F0"))
        if self._image.isNull():
            return
        scale = max(bounds.width() / self._image.width(), bounds.height() / self._image.height())
        width, height = bounds.width() / scale, bounds.height() / scale
        crop = QRectF((self._image.width() - width) / 2, (self._image.height() - height) / 2, width, height)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(bounds, self._image, crop)
        painter.fillRect(bounds, QColor(245, 244, 240, 202))


class ArrivalPage(QWidget):
    def __init__(self, page_style: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._backdrop = ArrivalBackdrop()
        apply_resident_emerald_stylesheet(self, page_style)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        self._backdrop.paint(self)


def emerald_card(title: str, icon: QIcon, *, subtitle: str = "") -> SectionCard:
    card = SectionCard(title=title, subtitle=subtitle)
    card.setStyleSheet("")
    card.title_label.setStyleSheet("")
    card.subtitle_label.setStyleSheet("")
    card.layout().setStretchFactor(card.body_layout, 1)
    glyph = QLabel()
    glyph.setPixmap(icon.pixmap(22, 22))
    card.header_layout.insertWidget(0, glyph, alignment=Qt.AlignmentFlag.AlignVCenter)
    return card


class ArrivalPageStack(QStackedWidget):
    """Nền ảnh chung phía sau các trang trong cửa sổ."""

    def __init__(self) -> None:
        super().__init__()
        self._backdrop = ArrivalBackdrop()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        self._backdrop.paint(self)


def add_emerald_topbar_icon(layout: QHBoxLayout, *, compact: bool = False) -> QLabel:
    icon = QLabel()
    icon.setObjectName("EmeraldTopbarIcon")
    size = 28 if compact else 34
    icon.setFixedSize(size, size)
    icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(icon)
    return icon


class RolePortalWindow(QMainWindow):
    """Cửa sổ làm việc độc lập cho một vai trò cụ thể (phục vụ chạy & phát triển riêng)."""

    def __init__(
        self,
        window_title: str,
        brand_subtitle: str,
        role_badge_text: str,
        parent: Optional[QWidget] = None,
        *, emerald_sidebar: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(window_title)
        self.resize(1320, 820)
        if emerald_sidebar:
            self.setProperty("emeraldShell", True)
        apply_design_stylesheet(self)

        self._nav_buttons: Dict[str, QPushButton] = {}
        self._pages: Dict[str, QWidget] = {}
        self._page_titles: Dict[str, tuple[str, str]] = {}
        self._current_group: Optional[str] = None

        root_host = QWidget(self)
        root_host.setObjectName("AppWorkspace")
        root_layout = QHBoxLayout(root_host)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Sidebar tối cố định 256px
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        if emerald_sidebar:
            sidebar.setProperty("emeraldSidebar", True)
        sidebar.setFixedWidth(Layout.SIDEBAR_WIDTH)
        self._sidebar_layout = QVBoxLayout(sidebar)
        self._sidebar_layout.setContentsMargins(0, 16, 0, 16)
        self._sidebar_layout.setSpacing(4)

        brand_box = QVBoxLayout()
        brand_box.setContentsMargins(16, 4, 16, 12)
        brand_box.setSpacing(2)
        lbl_brand = QLabel("SMART PARKING")
        lbl_brand.setObjectName("SidebarBrandTitle")
        lbl_sub = QLabel(brand_subtitle)
        lbl_sub.setObjectName("SidebarBrandSubtitle")
        brand_box.addWidget(lbl_brand)
        brand_box.addWidget(lbl_sub)
        self._sidebar_layout.addLayout(brand_box)

        self._nav_container = QVBoxLayout()
        self._nav_container.setContentsMargins(0, 0, 0, 0)
        self._nav_container.setSpacing(2)
        self._sidebar_layout.addLayout(self._nav_container)
        self._sidebar_layout.addStretch(1)

        if role_badge_text:
            footer = QLabel(role_badge_text)
            footer.setObjectName("SidebarBrandSubtitle")
            footer.setContentsMargins(16, 8, 16, 0)
            self._sidebar_layout.addWidget(footer)
        root_layout.addWidget(sidebar)

        # Khu vực Topbar + Stack nội dung
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)

        topbar = QWidget()
        topbar.setObjectName("Topbar")
        topbar.setFixedHeight(Layout.TOPBAR_HEIGHT)
        topbar_lay = QHBoxLayout(topbar)
        topbar_lay.setContentsMargins(20, 8, 20, 8)
        topbar_lay.setSpacing(10)
        self.lbl_topbar_icon = add_emerald_topbar_icon(topbar_lay) if emerald_sidebar else None

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self.lbl_topbar_title = QLabel("")
        self.lbl_topbar_title.setObjectName("TopbarTitle")
        self.lbl_topbar_subtitle = QLabel("")
        self.lbl_topbar_subtitle.setObjectName("TopbarSubtitle")
        title_col.addWidget(self.lbl_topbar_title)
        title_col.addWidget(self.lbl_topbar_subtitle)
        topbar_lay.addLayout(title_col, 1)

        self.lbl_connection_info = QLabel(role_badge_text)
        self.lbl_connection_info.setProperty("class", "MutedText")
        if emerald_sidebar and role_badge_text:
            self.lbl_connection_info.setObjectName("AdminRoleBadge")
        topbar_lay.addWidget(self.lbl_connection_info)
        right_col.addWidget(topbar)

        self.stack = ArrivalPageStack() if emerald_sidebar else QStackedWidget()
        right_col.addWidget(self.stack, 1)

        right_host = QWidget()
        right_host.setLayout(right_col)
        root_layout.addWidget(right_host, 1)
        self.setCentralWidget(root_host)

    def add_nav_page(
        self,
        key: str,
        nav_label: str,
        page_title: str,
        page_subtitle: str,
        widget: QWidget,
        group_label: Optional[str] = None,
        *,
        icon: QIcon | None = None,
    ) -> None:
        """Thêm một màn hình vào thanh điều hướng bên trái."""
        if group_label and group_label != self._current_group:
            self._current_group = group_label
            lbl_group = QLabel(group_label)
            lbl_group.setObjectName("SidebarGroupLabel")
            self._nav_container.addWidget(lbl_group)

        btn = QPushButton(nav_label)
        if icon is not None:
            btn.setIcon(icon)
            btn.setIconSize(QSize(18, 18))
            btn.setProperty("hasNavIcon", True)
        btn.setProperty("class", "SidebarNavBtn")
        btn.setProperty("active", "false")
        btn.clicked.connect(lambda _checked=False, k=key: self.select_page(k))
        self._nav_container.addWidget(btn)

        self._nav_buttons[key] = btn
        self._pages[key] = widget
        self._page_titles[key] = (page_title, page_subtitle)
        self.stack.addWidget(widget)

        if len(self._pages) == 1:
            self.select_page(key)

    def select_page(self, key: str) -> None:
        """Chuyển màn hình đang hiển thị và cập nhật trạng thái nút Sidebar."""
        widget = self._pages.get(key)
        if widget is None:
            return
        self.stack.setCurrentWidget(widget)
        title, subtitle = self._page_titles.get(key, ("", ""))
        if self.lbl_topbar_icon is not None:
            self.lbl_topbar_icon.setPixmap(self._nav_buttons[key].icon().pixmap(20, 20))
        self.lbl_topbar_title.setText(title)
        self.lbl_topbar_subtitle.setText(subtitle)
        self.lbl_topbar_subtitle.setVisible(bool(subtitle))

        for btn_key, btn in self._nav_buttons.items():
            btn.setProperty("active", "true" if btn_key == key else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def page_keys(self) -> list[str]:
        """Trả về danh sách mã trang đang đăng ký trong cửa sổ."""
        return list(self._pages.keys())
