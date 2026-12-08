"""Hiển thị hai chiều của một lượt trao đổi TCP từ bản ghi đã được lọc."""

import json
import re

from PySide6.QtCore import QRectF, QSignalBlocker, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QPlainTextEdit, QStackedWidget, QStyle,
    QStyleOptionComboBox, QVBoxLayout, QWidget,
)

from server.packet_format import packet_file_lines, packet_size_text, request_preview, response_preview, response_status


class PacketComboBox(QComboBox):
    def __init__(self) -> None:
        super().__init__()
        self.setProperty("packetCombo", True)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        arrow_rect = self.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
                                                  QStyle.SubControl.SC_ComboBoxArrow, self)
        center = QRectF(arrow_rect).center()
        chevron = QPainterPath()
        chevron.moveTo(center.x() - 4, center.y() - 2)
        chevron.lineTo(center.x(), center.y() + 2)
        chevron.lineTo(center.x() + 4, center.y() - 2)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor("#E4EDFF"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawPath(chevron)


class _JsonHighlighter(QSyntaxHighlighter):
    _tokens = re.compile(r'"(?:[^"\\]|\\.)*"(\s*:)?|(?<!\w)(?:-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null)(?!\w)')
    _colors = {"key": "#80CCFF", "string": "#9BE2B7", "literal": "#F8C77C"}

    def highlightBlock(self, text: str) -> None:
        for match in self._tokens.finditer(text):
            token = match.group()
            style = QTextCharFormat()
            kind = "key" if match.group(1) else "string" if token.startswith('"') else "literal"
            style.setForeground(QColor(self._colors[kind]))
            self.setFormat(match.start(), len(token) - len(match.group(1) or ""), style)


class _PacketText(QPlainTextEdit):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("PacketDetails")
        self.setReadOnly(True)
        self.setFont(QFont("Consolas", 10))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._highlighter = _JsonHighlighter(self.document())

    def show_text(self, text: str) -> None:
        if self.toPlainText() != text:
            self.setPlainText(text)


class PacketDetails(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("MonitorPanel")
        self._selection = None
        self._packets = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 12)
        heading = QHBoxLayout()
        caption = QLabel("Chi tiết gói tin")
        caption.setObjectName("PanelTitle")
        heading.addWidget(caption)
        self._summary = QLabel()
        self._summary.setObjectName("MetricNote")
        self._summary.setTextFormat(Qt.TextFormat.PlainText)
        heading.addWidget(self._summary)
        heading.addStretch()
        self.packet_selector = PacketComboBox()
        self.packet_selector.setAccessibleName("Gói tin trong lượt tải trang")
        self.packet_selector.currentIndexChanged.connect(self._show_packet)
        heading.addWidget(self.packet_selector)
        layout.addLayout(heading)

        self._pages = QStackedWidget()
        self.event_view = _PacketText()
        self.event_view.setPlaceholderText("Chọn một dòng để xem chi tiết.")
        self._pages.addWidget(self.event_view)
        exchange = QWidget()
        columns = QHBoxLayout(exchange)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(12)
        self.request_meta, self.request_view = self._add_direction(columns, "Client gửi", "RequestTitle")
        self.response_meta, self.response_view = self._add_direction(columns, "Server trả về", "ResponseTitle")
        self._pages.addWidget(exchange)
        layout.addWidget(self._pages, 1)
        self.packet_selector.hide()

    @staticmethod
    def _add_direction(columns: QHBoxLayout, title: str, title_style: str) -> tuple[QLabel, _PacketText]:
        panel = QVBoxLayout()
        heading = QHBoxLayout()
        caption = QLabel(title)
        caption.setObjectName(title_style)
        heading.addWidget(caption)
        heading.addStretch()
        meta = QLabel()
        meta.setObjectName("MetricNote")
        meta.setTextFormat(Qt.TextFormat.PlainText)
        heading.addWidget(meta)
        panel.addLayout(heading)
        viewer = _PacketText()
        viewer.setAccessibleName(title)
        panel.addWidget(viewer, 1)
        columns.addLayout(panel, 1)
        return meta, viewer

    def show_event(self, text: str) -> None:
        self._selection = None
        self._packets = []
        self.packet_selector.hide()
        self._summary.clear()
        self.event_view.show_text(text)
        self._pages.setCurrentWidget(self.event_view)

    def show_packets(self, selection: str, packets: list[dict], *, group_count: int = 0) -> None:
        selector = self.packet_selector
        if selection != self._selection or len(packets) != len(self._packets):
            index = max(0, selector.currentIndex()) if selection == self._selection else 0
            with QSignalBlocker(selector):
                selector.clear()
                for number, packet in enumerate(packets, 1):
                    selector.addItem(f"{number}. {packet.get('action') or 'Gói tin'}")
                selector.setCurrentIndex(min(index, len(packets) - 1))
        self._selection = selection
        self._packets = packets
        self._summary.setText(f"{len(packets)}/{group_count} gói" if group_count > len(packets) else "")
        selector.setVisible(len(packets) > 1)
        self._pages.setCurrentIndex(1)
        self._show_packet(selector.currentIndex())

    @staticmethod
    def _show_direction(meta: QLabel, viewer: _PacketText, packet: dict, document: dict | None, status: str = "") -> None:
        wire_bytes = packet.get("wire_bytes")
        wire_size = f"TCP {packet_size_text(wire_bytes)}" if wire_bytes is not None else ""
        meta.setText(" · ".join(part for part in (status, wire_size) if part))
        text = packet_file_lines(packet)
        if text:
            text.insert(0, "Tệp đính kèm")
        if document is not None:
            if text:
                text.append("")
            text.append(json.dumps(document, ensure_ascii=False, indent=2))
        viewer.setPlaceholderText(status or "Chưa có dữ liệu gói tin")
        viewer.show_text("\n".join(text))

    def _show_packet(self, index: int) -> None:
        if not 0 <= index < len(self._packets):
            return
        record = self._packets[index]
        self._show_direction(self.request_meta, self.request_view, record.get("request_packet") or {},
                             request_preview(record))

        if record.get("event") != "client_request":
            status = "Gói tin bị từ chối" if record.get("event") == "frame_rejected" else "Đang chờ phản hồi"
            self._show_direction(self.response_meta, self.response_view, {}, None, status)
            return
        self._show_direction(self.response_meta, self.response_view, record.get("response_packet") or {},
                             response_preview(record), response_status(record))
