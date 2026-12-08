from datetime import datetime
from math import ceil
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFontMetricsF, QPainter, QPalette
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QHeaderView, QLabel, QPushButton, QScroller, QStyle, QStyleOptionViewItem,
    QStyledItemDelegate, QTableWidget, QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget,
)

from modules.core_network.shared.protocol import Actions
from modules.monitoring_notify_stats.client.theme.components import ToastNotification, set_button_variant, style_table
from modules.monitoring_notify_stats.client.theme.resident_media import notification_icon
from modules.monitoring_notify_stats.client.theme.role_shell import (
    ArrivalBackdrop, apply_resident_emerald_stylesheet, compact_resident_card, emerald_card,
)

NOTICE_TYPES = {"khan_cap": "Khẩn cấp", "bao_tri_ky_thuat": "Bảo trì kỹ thuật",
                "ket_qua_duyet_ho_so": "Kết quả duyệt hồ sơ"}
LEVELS = {"binh_thuong": "Bình thường", "quan_trong": "Quan trọng", "khan_cap": "Khẩn cấp"}
_NOTICES_QSS = Path(__file__).resolve().parents[1] / "theme" / "resident-notices.qss"
_READ_ROW_COLOR = "#F5F4F0"
_UNREAD_ROW_COLOR = "#D8E4DF"
_LEVEL_COLUMN = 1
LEVEL_COLORS = {
    "binh_thuong": ("#EDF2EE", "#385346"),
    "quan_trong": ("#D9B061", "#342915"),
    "khan_cap": ("#F4D8D4", "#842F2B"),
}


def _format_sent_at(value):
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(str(value)).strftime("%H:%M:%S %d-%m-%Y")
    except ValueError:
        return str(value)


class _NoticeItemDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        tint = index.data(Qt.ItemDataRole.BackgroundRole)
        if tint is None:
            super().paint(painter, option, index)
            return

        item = QStyleOptionViewItem(option)
        self.initStyleOption(item, index)
        text = item.text
        item.text = ""
        item.backgroundBrush = QBrush()
        table = self.parent()
        table.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, item, painter, table)

        pill = QRectF(item.rect).adjusted(10, 5, -10, -5)
        if pill.isEmpty():
            return
        metrics = QFontMetricsF(item.font, painter.device())
        label_width = ceil(metrics.horizontalAdvance(text)) + 20
        width = label_width
        alignment = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        if index.column() == _LEVEL_COLUMN:
            width = ceil(max(metrics.horizontalAdvance(level) for level in LEVELS.values())) + 20
            alignment = Qt.AlignmentFlag.AlignCenter
        pill.setWidth(min(pill.width(), width))
        height = min(pill.height(), item.fontMetrics.height() + 10)
        pill.setTop(pill.center().y() - height / 2)
        pill.setHeight(height)
        label = text if pill.width() >= label_width else metrics.elidedText(
            text, item.textElideMode, max(0, pill.width() - 20)
        )
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(tint)
        painter.drawRoundedRect(pill, 8, 8)
        painter.setFont(item.font)
        painter.setPen(item.palette.color(QPalette.ColorRole.Text))
        painter.drawText(pill.adjusted(10, 0, -10, 0), alignment, label)
        painter.restore()


class ResidentNotifyView(QWidget):
    unread_count_changed = Signal(int)
    inbox_changed = Signal(list)

    def __init__(self, socket_client=None, parent=None, *, phone_mode=False, staff_mode=False):
        super().__init__(parent)
        self.setObjectName("StaffNotices" if staff_mode else "ResidentNotices")
        self.phone_mode = phone_mode
        self.staff_mode = staff_mode
        self._backdrop = ArrivalBackdrop() if staff_mode else None
        apply_resident_emerald_stylesheet(self, _NOTICES_QSS, phone_mode=phone_mode)
        self.client = socket_client
        self._items = []
        self.visible_items = []
        root = QVBoxLayout(self)
        margins = (12, 12, 12, 12) if phone_mode else (24, 22, 24, 22)
        if staff_mode:
            margins = (20, 16, 20, 16)
        root.setContentsMargins(*margins)
        root.setSpacing(10 if phone_mode else 14)
        content = root
        if staff_mode:
            inbox = emerald_card("Hộp thư", notification_icon())
            root.addWidget(inbox, 1)
            content = inbox.body_layout
        filters = QHBoxLayout()
        filters.setSpacing(8)
        self.status = QLabel()
        self.status.setObjectName("ResidentNoticeCount")
        if phone_mode or staff_mode:
            self.status.setText("0 thư")
        if phone_mode:
            content.addWidget(self.status)
        else:
            filters.addWidget(self.status, 1)
        self.cbo_type = QComboBox()
        self.cbo_type.addItem("Tất cả thư", "")
        for code, label in NOTICE_TYPES.items():
            self.cbo_type.addItem(label, code)
        self.cbo_status = QComboBox()
        for label, value in (("Tất cả trạng thái", None), ("Chưa đọc", False), ("Đã đọc", True)):
            self.cbo_status.addItem(label, value)
        for combo in (self.cbo_type, self.cbo_status):
            combo.currentIndexChanged.connect(self._filter)
            if phone_mode:
                combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                combo.setMinimumContentsLength(8)
            filters.addWidget(combo, 1 if phone_mode else 0)
        content.addLayout(filters)
        self.tbl_inbox = QTableWidget(0, 3)
        self.tbl_inbox.setHorizontalHeaderLabels(["Tiêu đề", "Mức độ", "Thời gian gửi"])
        style_table(self.tbl_inbox)
        self.tbl_inbox.setItemDelegate(_NoticeItemDelegate(self.tbl_inbox))
        if phone_mode:
            self.tbl_inbox.setColumnHidden(2, True)
            header = self.tbl_inbox.horizontalHeader()
            header.setStretchLastSection(False)
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(_LEVEL_COLUMN, QHeaderView.ResizeMode.Fixed)
            self.tbl_inbox.setColumnWidth(_LEVEL_COLUMN, 104)
            QScroller.grabGesture(self.tbl_inbox.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        elif staff_mode:
            header = self.tbl_inbox.horizontalHeader()
            header.setStretchLastSection(False)
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(_LEVEL_COLUMN, QHeaderView.ResizeMode.Fixed)
            header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
            self.tbl_inbox.setColumnWidth(_LEVEL_COLUMN, 144)
        else:
            self.tbl_inbox.setColumnWidth(0, 400)
            self.tbl_inbox.setColumnWidth(_LEVEL_COLUMN, 130)
        self.tbl_inbox.setAlternatingRowColors(False)
        self.tbl_inbox.cellClicked.connect(lambda row, col: self.open_notice(self.visible_items[row]))
        content.addWidget(self.tbl_inbox, 1)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self._backdrop is not None:
            self._backdrop.paint(self)

    def refresh_data(self):
        if self.client and self.client.is_connected():
            resp = self.client.call(Actions.NOTIFY_MY_INBOX, {"auto_ack": False})
            if resp.get("ok"):
                self.apply_inbox_data(resp["data"])
            else:
                self.status.setText(str(resp.get("error")))

    def apply_inbox_data(self, data):
        self._items = list(data.get("items") or [])
        self.unread_count_changed.emit(int(data.get("unread_count") or 0))
        self.inbox_changed.emit(self._items)
        self._filter()

    def _filter(self):
        kind, read = self.cbo_type.currentData(), self.cbo_status.currentData()
        self.visible_items = [r for r in self._items if (not kind or r.get("loai_thong_bao") == kind)
                              and (read is None or bool(r.get("da_doc")) == read)]
        self.tbl_inbox.setRowCount(len(self.visible_items))
        self.status.setText(f"{len(self.visible_items)} thư")
        for row, notice in enumerate(self.visible_items):
            is_read = bool(notice.get("da_doc"))
            level = notice.get("muc_do")
            for col, value in enumerate((notice.get("tieu_de"), LEVELS.get(level),
                                         _format_sent_at(notice.get("thoi_gian_gui")))):
                item = QTableWidgetItem(str(value or "—"))
                if col == 0:
                    item.setBackground(QColor(_READ_ROW_COLOR if is_read else _UNREAD_ROW_COLOR))
                    read_label = "Đã đọc" if is_read else "Chưa đọc"
                    item.setToolTip(f"{item.text()} · {read_label}")
                    item.setData(Qt.ItemDataRole.AccessibleDescriptionRole, read_label)
                    if not is_read:
                        font = self.tbl_inbox.font()
                        font.setBold(True)
                        item.setFont(font)
                        item.setForeground(QColor("#1F6F54"))
                elif col == _LEVEL_COLUMN and level in LEVEL_COLORS:
                    bg, text = LEVEL_COLORS[level]
                    item.setBackground(QColor(bg))
                    item.setForeground(QColor(text))
                self.tbl_inbox.setItem(row, col, item)

    def open_notice(self, notice):
        dialog = QDialog(self)
        dialog.setObjectName("StaffNoticeDetail" if self.staff_mode else "ResidentNoticeDetail")
        title = str(notice.get("tieu_de") or "Thông báo")
        dialog.setWindowTitle("Thông báo")
        bell = notification_icon()
        dialog.setWindowIcon(bell)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        card = emerald_card(title, bell)
        card.title_label.setTextFormat(Qt.TextFormat.PlainText)
        card.title_label.setWordWrap(True)
        if self.phone_mode:
            compact_resident_card(card)
        layout.addWidget(card, 1)
        content = card.body_layout
        notice_type = NOTICE_TYPES.get(notice.get("loai_thong_bao"), "")
        level = notice.get("muc_do")
        if notice_type == LEVELS.get(level):
            notice_type = ""
        sent_at = _format_sent_at(notice.get("thoi_gian_gui"))
        metadata = QHBoxLayout()
        summary = QLabel(f"{notice_type} · {sent_at}" if notice_type else sent_at)
        summary.setObjectName("ResidentNoticeMeta")
        summary.setWordWrap(True)
        metadata.addWidget(summary, 1)
        if level in LEVEL_COLORS:
            badge = QLabel(LEVELS[level])
            bg, text = LEVEL_COLORS[level]
            badge.setStyleSheet(
                f"background-color: {bg}; color: {text}; padding: 4px 8px; "
                "border-radius: 6px; font-weight: 600;"
            )
            metadata.addWidget(badge)
        content.addLayout(metadata)
        body = QTextBrowser()
        body.setObjectName("ResidentNoticeBody")
        body.setPlainText(str(notice.get("noi_dung") or ""))
        content.addWidget(body, 1)
        mark_error = None
        if not notice.get("da_doc") and self.client and self.client.is_connected():
            resp = self.client.call(Actions.NOTIFY_MARK_READ, {"ma_thong_bao": notice["ma_thong_bao"]})
            if resp.get("ok"):
                self.refresh_data()
            else:
                mark_error = str(resp.get("error") or "Chưa lưu được trạng thái đã đọc.")
        close = QPushButton("Đóng")
        set_button_variant(close, "primary", "sm")
        close.clicked.connect(dialog.accept)
        layout.addWidget(close, alignment=Qt.AlignmentFlag.AlignRight)
        if self.staff_mode:
            dialog.resize(620, 410)
        else:
            dialog.resize(min(392, self.width()) if self.phone_mode else 560, 350)
        if mark_error:
            ToastNotification.show_toast(dialog, mark_error, variant="danger", from_top=True)
        dialog.exec()
        self.tbl_inbox.clearSelection()
