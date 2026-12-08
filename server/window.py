"""Bảng giám sát socket TCP của Smart Parking."""

import json
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtNetwork import QAbstractSocket, QNetworkInterface
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QFileDialog, QFrame, QHeaderView, QHBoxLayout,
    QLabel, QMainWindow, QMessageBox, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from modules.core_network.server.network.socket_server import SocketServer
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.shared.admin_logs import log_action_label
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions
from server.log_export import log_text_blocks
from server.packet_details import PacketComboBox, PacketDetails
from server.packet_format import endpoint_text, packet_size_text, timestamp_text


_STAGES = {
    "connection": ("Kết nối", "#9AB6FF"),
    "receive": ("Nhận gói", "#67DDF2"),
    "process": ("Xử lý", "#F8C77C"),
    "send": ("Phản hồi", "#6DE5AC"),
    "warning": ("Cảnh báo", "#F8C77C"),
    "error": ("Lỗi", "#FF97A7"),
    "system": ("Hệ thống", "#B5BFD6"),
}
_ACTIVITY_EVENTS = {
    "client_connected": ("connection", "Client đã kết nối"),
    "client_disconnected": ("connection", "Client đã ngắt kết nối"),
    "request_received": ("receive", "Nhận yêu cầu"),
    "request_processing": ("process", "Đang xử lý"),
    "client_request": ("send", "Trả kết quả"),
    "frame_rejected": ("warning", "Khung tin bị từ chối"),
}
_TYPE_NAMES = {"auth": "Xác thực", "audit": "Thao tác nghiệp vụ", "error": "Nhật ký hệ thống",
               "parking_history": "Lịch sử bãi xe"}
_AUTH_RESULTS = {"thanh_cong": "Thành công", "that_bai": "Thất bại", "bi_khoa": "Bị khóa"}
_LIFECYCLE = {"SERVER_STARTED": "Server đang lắng nghe", "SERVER_STOPPED": "Server đã dừng"}
_MONITOR_QSS = Path(__file__).with_name("monitor.qss")
_VISIBLE_EVENT_LIMIT = 1500
_INITIAL_PAGE_DETAIL_LIMIT = 12
_PACKET_COLUMN = 5
_RESULT_COLUMN = 6
_COLUMN_ALIGNMENT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
_RECORD_ROLE = Qt.ItemDataRole.UserRole
_STAGE_ROLE = Qt.ItemDataRole.UserRole + 1
_EXCHANGE_ROLE = Qt.ItemDataRole.UserRole + 2
_GROUP_ROLE = Qt.ItemDataRole.UserRole + 3
_REQUEST_CONTENT = {
    Actions.PING: "Kiểm tra kết nối",
    Actions.AUTH_GET_PROFILE: "Tải thông tin cá nhân",
    Actions.AUTH_REQUEST_OTP: "Yêu cầu mã OTP",
    Actions.AUTH_RESEND_OTP: "Yêu cầu gửi lại mã OTP",
    Actions.AUTH_VERIFY_OTP: "Xác minh mã OTP",
    Actions.VEHICLE_RESIDENT_LIST: "Tải danh sách phương tiện",
    Actions.VEHICLE_RESIDENT_LOOKUP: "Tra cứu vị trí xe",
    Actions.VEHICLE_GET_CAVET: "Tải ảnh hồ sơ xe",
    Actions.VEHICLE_MANAGER_LIST_REQUESTS: "Xem yêu cầu cư dân",
    Actions.VEHICLE_GET_ASSIGNABLE: "Xem vị trí có thể cấp cho xe",
    Actions.SLOT_REQUEST_RESIDENT_DATA: "Tải dữ liệu đăng ký mua chỗ đỗ",
    Actions.SLOT_REQUEST_MANAGER_LIST: "Xem yêu cầu mua chỗ đỗ",
    Actions.NOTIFY_MY_INBOX: "Tải hộp thư thông báo",
    Actions.NOTIFY_LIST_SENT: "Xem thông báo đã gửi",
    Actions.NOTIFY_GET_DETAIL: "Xem chi tiết thông báo",
    Actions.BILLING_MY_INVOICES: "Tải hóa đơn cư dân",
    Actions.BILLING_SEARCH_MY_INVOICES: "Tìm hóa đơn cư dân",
    Actions.BILLING_GET_INVOICE_DETAIL: "Xem chi tiết hóa đơn",
    Actions.BILLING_GET_RECEIPT: "Xem biên lai",
    Actions.BILLING_LIST_RECEIVABLES: "Xem khoản phải thu",
    Actions.BILLING_LIST_COLLECTED: "Xem giao dịch đã thu",
    Actions.BILLING_SUMMARY: "Tải tổng hợp thanh toán",
    Actions.BILLING_GET_TRANSACTION_DETAIL: "Xem chi tiết giao dịch thanh toán",
    Actions.GATE_IN_CHECK: "Kiểm tra xe tại cổng vào",
    Actions.GATE_OUT_CHECK: "Kiểm tra xe tại cổng ra",
    Actions.GATE_LOOKUP_VEHICLE: "Tra cứu phương tiện",
    Actions.HISTORY_ENTRIES: "Xem lịch sử xe vào",
    Actions.HISTORY_EXITS: "Xem lịch sử xe ra",
    Actions.HISTORY_SESSION_DETAIL: "Xem chi tiết lượt gửi xe",
    Actions.MONITOR_OVERVIEW_MAP: "Tải sơ đồ bãi xe",
    Actions.MONITOR_ACTIVE_PARKINGS: "Xem xe đang gửi trong bãi",
    Actions.MONITOR_AVAILABLE_SLOTS: "Xem chỗ đỗ còn trống",
    Actions.MONITOR_OCCUPIED_SLOTS: "Xem chỗ đỗ đang có xe",
    Actions.SHIFT_LIST_SCHEDULE: "Xem lịch làm việc",
    Actions.SHIFT_GET_REVENUE: "Xem doanh thu ca trực",
    Actions.HR_SEARCH_RESIDENTS: "Tra cứu danh sách cư dân",
    Actions.HR_GET_RESIDENT: "Xem hồ sơ cư dân",
    Actions.HR_LIST_STAFF: "Tra cứu danh sách nhân viên",
    Actions.HR_GET_STAFF: "Xem hồ sơ nhân viên",
    Actions.INFRA_LIST_ZONES: "Xem danh sách khu vực đỗ xe",
    Actions.INFRA_LIST_SLOTS: "Xem danh sách vị trí đỗ",
    Actions.PRICING_LIST: "Xem bảng giá gửi xe",
    Actions.ADMIN_LIST_ACCOUNTS: "Xem danh sách tài khoản",
    Actions.ADMIN_GET_ACCOUNT: "Xem chi tiết tài khoản",
    Actions.ADMIN_ACCOUNT_HISTORY: "Xem lịch sử khóa và mở khóa tài khoản",
    Actions.ADMIN_ACCESS_MATRIX: "Xem ma trận quyền truy cập",
    Actions.ADMIN_QUERY_LOGS: "Tra cứu nhật ký hệ thống",
    Actions.ADMIN_SYSTEM_OVERVIEW: "Cập nhật Tổng quan hệ thống",
    Actions.ADMIN_LIST_SESSIONS: "Xem phiên kết nối",
    Actions.ADMIN_GET_SESSION: "Xem chi tiết phiên kết nối",
    Actions.DASHBOARD_SUMMARY: "Cập nhật Tổng quan",
    Actions.STATS_REVENUE: "Tải số liệu doanh thu",
    Actions.STATS_VEHICLE_TURNS: "Tải số liệu lượt vào/ra",
    Actions.STATS_RESIDENT_VS_VISITOR: "Tải số liệu lượt gửi cư dân và vãng lai",
}


class ServerWindow(QMainWindow):
    def __init__(self, server: SocketServer, file_logger: FileLogger) -> None:
        super().__init__()
        self._server = server
        self._file_logger = file_logger
        self._file_logger.enable_live_monitor()
        self._packet_counts = {"receive": 0, "send": 0}
        self._packet_bytes = {"receive": 0, "send": 0}
        self._initial_page_rows: dict[tuple[str, str, str], QTableWidgetItem] = {}

        self.setObjectName("ServerMonitor")
        self.setWindowTitle("Giám sát Server · Smart Parking")
        self.setStyleSheet(_MONITOR_QSS.read_text(encoding="utf-8"))
        self.resize(1360, 800)
        self.setMinimumSize(890, 575)

        content = QWidget()
        content.setObjectName("MonitorSurface")
        self.setCentralWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 14)
        layout.setSpacing(14)
        self._build_header(layout)
        self._build_metrics(layout)
        self._build_stream(layout)

        self.statusBar().showMessage("TCP · JSON UTF-8 · Tệp đính kèm Base64")
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh)
        self._timer.start(200)
        self._refresh()

    def _build_header(self, layout: QVBoxLayout) -> None:
        header = QHBoxLayout()
        identity = QVBoxLayout()
        identity.setSpacing(2)
        brand = QLabel("SMART PARKING")
        brand.setObjectName("MonitorBrand")
        title = QLabel("Giám sát Server")
        title.setObjectName("MonitorTitle")
        identity.addWidget(brand)
        identity.addWidget(title)
        header.addLayout(identity, 1)

        self._status = QLabel()
        self._status.setObjectName("ListenerState")
        header.addWidget(self._status, 0, Qt.AlignmentFlag.AlignVCenter)
        export = QPushButton("Xuất nhật ký TXT")
        export.setObjectName("exportLogsButton")
        export.clicked.connect(self._export_logs)
        header.addWidget(export)
        self._stop_button = QPushButton("Dừng Server")
        self._stop_button.setObjectName("StopServerButton")
        self._stop_button.clicked.connect(self._stop_server)
        header.addWidget(self._stop_button)
        layout.addLayout(header)

    @staticmethod
    def _metric(row: QHBoxLayout, title: str, stretch: int) -> tuple[QLabel, QLabel]:
        card = QFrame()
        card.setObjectName("MonitorMetric")
        column = QVBoxLayout(card)
        column.setContentsMargins(15, 10, 15, 10)
        column.setSpacing(4)
        caption = QLabel(title)
        caption.setObjectName("MetricCaption")
        value = QLabel()
        value.setObjectName("MetricValue")
        value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        note = QLabel()
        note.setObjectName("MetricNote")
        for label in (caption, value, note):
            column.addWidget(label)
        row.addWidget(card, stretch)
        return value, note

    def _build_metrics(self, layout: QVBoxLayout) -> None:
        row = QHBoxLayout()
        row.setSpacing(12)
        address, address_note = self._metric(row, "Socket TCP lắng nghe", 4)
        self._connections, self._authenticated = self._metric(row, "Kết nối đang mở", 2)
        self._traffic, self._traffic_note = self._metric(row, "Gói nhận / Phản hồi đã gửi", 3)
        host, port = self._server.bound_host, self._server.bound_port
        address.setText(endpoint_text(host, port))
        if host == "0.0.0.0":
            addresses = sorted({entry.toString() for entry in QNetworkInterface.allAddresses()
                                if entry.protocol() == QAbstractSocket.NetworkLayerProtocol.IPv4Protocol
                                and not entry.isLoopback()})
            peers = ", ".join(endpoint_text(entry, port) for entry in addresses) or endpoint_text("127.0.0.1", port)
            text = f"Client kết nối qua {peers}"
        else:
            text = "Địa chỉ IP và cổng phục vụ Client"
        address_note.setText(text)
        address_note.setWordWrap(True)
        layout.addLayout(row)

    def _build_stream(self, layout: QVBoxLayout) -> None:
        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        layout.addWidget(split, 1)

        stream = QFrame()
        stream.setObjectName("MonitorPanel")
        body = QVBoxLayout(stream)
        body.setContentsMargins(14, 10, 14, 12)
        toolbar = QHBoxLayout()
        caption = QLabel("Luồng gói tin TCP")
        caption.setObjectName("PanelTitle")
        toolbar.addWidget(caption)
        self._event_count = QLabel()
        self._event_count.setObjectName("MetricNote")
        toolbar.addWidget(self._event_count)
        toolbar.addStretch()
        self._stage_filter = PacketComboBox()
        self._stage_filter.setObjectName("StageFilter")
        self._stage_filter.setAccessibleName("Lọc theo bước xử lý")
        self._stage_filter.addItem("Tất cả sự kiện", "")
        for stage, (label, _) in _STAGES.items():
            self._stage_filter.addItem(label, stage)
        self._stage_filter.currentIndexChanged.connect(self._filter_events)
        toolbar.addWidget(self._stage_filter)
        self._follow = QCheckBox("Cuộn theo gói mới")
        self._follow.setChecked(True)
        self._follow.toggled.connect(lambda checked: self._table.scrollToBottom() if checked else None)
        toolbar.addWidget(self._follow)
        body.addLayout(toolbar)

        self._table = QTableWidget(0, 7)
        self._table.setObjectName("PacketTable")
        self._table.setHorizontalHeaderLabels([
            "Thời gian", "Bước", "Socket Client", "Yêu cầu / Sự kiện", "Nội dung", "Gói tin", "Kết quả / Thời gian",
        ])
        self._table.setAlternatingRowColors(True)
        self._table.setShowGrid(False)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        rows = self._table.verticalHeader()
        rows.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        rows.setSectionsMovable(False)
        rows.setDefaultSectionSize(32)
        rows.hide()
        header = self._table.horizontalHeader()
        header.setDefaultAlignment(_COLUMN_ALIGNMENT)
        header.setSectionsMovable(False)
        header.setMinimumSectionSize(80)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        for col, width in ((0, 172), (1, 112), (2, 155), (_PACKET_COLUMN, 171), (_RESULT_COLUMN, 206)):
            header.resizeSection(col, width)
        for column in (3, 4):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        self._table.itemSelectionChanged.connect(self._show_selection)
        body.addWidget(self._table, 1)
        split.addWidget(stream)

        self._details = PacketDetails()
        split.addWidget(self._details)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setSizes([350, 280])

    def _refresh(self) -> None:
        stopped = self._server.is_stopped
        self._stop_button.setEnabled(not stopped)
        self._status.setText("●  Đã dừng" if stopped else "●  Đang lắng nghe")
        self._status.setStyleSheet("color: #FF97A7;" if stopped else "color: #6DE5AC;")
        sessions = self._server.session_manager.list_sessions()
        self._connections.setText(str(len(sessions)))
        authenticated = sum(session["ma_tai_khoan"] is not None for session in sessions)
        self._authenticated.setText(f"{authenticated} client đã đăng nhập")

        records = self._file_logger.take_pending_records()
        if records:
            rows_added = False
            self._table.setUpdatesEnabled(False)
            try:
                for log_type, line in records:
                    if self._append_row(log_type, json.loads(line)):
                        rows_added = True
                excess = self._table.rowCount() - _VISIBLE_EVENT_LIMIT
                for _ in range(max(0, excess)):
                    key = self._table.item(0, 0).data(_GROUP_ROLE)
                    if key:
                        self._initial_page_rows.pop(tuple(key), None)
                    self._table.removeRow(0)
            finally:
                self._table.setUpdatesEnabled(True)
            if rows_added:
                self._update_count()
                if self._follow.isChecked():
                    self._table.scrollToBottom()
            if self._table.currentRow() >= 0:
                self._show_selection()
        self._traffic.setText(f"{self._packet_counts['receive']:,} / {self._packet_counts['send']:,}")
        received, sent = (packet_size_text(self._packet_bytes[key]) for key in ("receive", "send"))
        self._traffic_note.setText(f"{received} nhận  ·  {sent} gửi")

    @staticmethod
    def _event(log_type: str, record: dict) -> tuple[str, str, str]:
        event = record.get("event")
        code = record.get("ma_loi")
        if code in _LIFECYCLE:
            return "system", _LIFECYCLE[code], ""
        if log_type == "activity":
            stage, label = _ACTIVITY_EVENTS.get(event, ("system", "Hoạt động TCP"))
            action = str(record.get("action") or label)
            result = str(record.get("error_code") or "")
            if stage == "send":
                if not record.get("response_sent", True):
                    result = "Chưa gửi được"
                    stage = "error"
                elif record.get("ok"):
                    result = "Thành công"
                else:
                    result = result or "Thất bại"
            elif stage == "process":
                result = "Đang xử lý"
            return stage, action, result
        if log_type == "auth":
            label = "Đăng xuất" if record.get("loai_thao_tac") == "DANG_XUAT" or record.get("ly_do") == "Đăng xuất" else "Đăng nhập"
            return "system", label, _AUTH_RESULTS.get(record.get("ket_qua"), "")
        if log_type == "error":
            stage = {"WARN": "warning", "ERROR": "error"}.get(record.get("muc_do"), "system")
            return stage, str(record.get("action") or code or "Nhật ký hệ thống"), str(code or "")
        return "system", str(record.get("loai_thao_tac") or _TYPE_NAMES.get(log_type, log_type)), ""

    @staticmethod
    def _event_content(log_type: str, record: dict) -> str:
        if log_type == "auth":
            return str(record.get("ly_do") or "—")
        if record.get("noi_dung"):
            return str(record["noi_dung"])
        action = record.get("action") or record.get("loai_thao_tac")
        label = _REQUEST_CONTENT.get(action) or log_action_label(action)
        return label if label and label != action else "—"

    def _append_row(self, log_type: str, record: dict) -> bool:
        event = record.get("event")
        packet = {}
        if event in ("request_received", "frame_rejected"):
            packet = record.get("request_packet") or {}
            direction = "receive"
        elif event == "client_request":
            packet = record.get("response_packet") or {}
            direction = "send"
        else:
            direction = ""
        size = packet.get("wire_bytes") or 0
        if size and direction and (direction != "send" or record.get("response_sent")):
            self._packet_counts[direction] += 1
            self._packet_bytes[direction] += size
        if log_type == "activity" and record.get("periodic_refresh") is True:
            return False
        if log_type == "activity" and record.get("initial_page_group") and event in (
            "request_received", "request_processing", "client_request",
        ):
            return self._append_initial_page_row(record, size)

        stage, action, result = self._event(log_type, record)
        packet_text = "—"
        if size:
            formats = ", ".join(dict.fromkeys(f["format"] for f in (packet.get("files") or [])))
            payload_type = f"Tệp {formats}" if formats else "Chuỗi JSON"
            packet_text = f"{payload_type} · {packet_size_text(size)}"
        if event == "client_request" and record.get("duration_ms") is not None:
            result = f"{result} · {record['duration_ms']:.1f} ms"

        outcome = "#FF97A7" if event == "client_request" and not record.get("ok") else None
        self._insert_event(log_type, record, stage, action, self._event_content(log_type, record), packet_text, result, outcome)
        return True

    def _append_initial_page_row(self, record: dict, size: int) -> bool:
        stage = _ACTIVITY_EVENTS[record["event"]][0]
        group = record["initial_page_group"]
        key = (record["session_id"], group, stage)
        item = self._initial_page_rows.get(key)
        if item is None:
            action = (Actions.NOTIFY_MY_INBOX if record.get("vai_tro") == Roles.CU_DAN.value else record["action"])
            summary = {
                "initial_page": record["initial_page"], "stage": stage, "action": action,
                "request_id": group, "session_id": record["session_id"],
                "ip_address": record.get("ip_address"), "port": record.get("port"),
                "timestamp": record.get("timestamp"), "request_count": 0, "wire_bytes": 0,
                "succeeded": 0, "duration_ms": 0, "events": [],
            }
        else:
            summary = json.loads(item.data(_RECORD_ROLE))

        summary["request_count"] += 1
        if stage != "send" or record.get("response_sent"):
            summary["wire_bytes"] += size
        if stage == "send":
            summary["succeeded"] += int(bool(record.get("ok") and record.get("response_sent")))
            summary["duration_ms"] = round(summary["duration_ms"] + (record.get("duration_ms") or 0), 2)
        if len(summary["events"]) < _INITIAL_PAGE_DETAIL_LIMIT:
            summary["events"].append(record)
        else:
            summary["omitted_events"] = summary["request_count"] - len(summary["events"])

        count = summary["request_count"]
        packet_text = f"{count} gói"
        if summary["wire_bytes"]:
            packet_text += f" · {packet_size_text(summary['wire_bytes'])}"
        result = "Đang xử lý" if stage == "process" else ""
        outcome = None
        if stage == "send":
            succeeded = summary["succeeded"]
            result = f"{succeeded}/{count} thành công · {summary['duration_ms']:.1f} ms"
            if succeeded < count:
                outcome = "#FF97A7"
        if item is None:
            item = self._insert_event("initial_page", summary, stage, summary["action"],
                                      f"Tải trang {record['initial_page']}", packet_text, result, outcome)
            item.setData(_GROUP_ROLE, list(key))
            self._initial_page_rows[key] = item
            return True

        row = item.row()
        item.setData(_RECORD_ROLE, json.dumps({**summary, "log_type": "initial_page"}, ensure_ascii=False, indent=2))
        packet = self._table.item(row, _PACKET_COLUMN)
        packet.setText(packet_text)
        packet.setToolTip(packet_text)
        result_cell = self._table.item(row, _RESULT_COLUMN)
        result_cell.setText(result or "—")
        result_cell.setToolTip(result or "—")
        result_cell.setForeground(QColor(outcome or _STAGES[stage][1]))
        return False

    def _insert_event(self, log_type: str, record: dict, stage: str, action: str, content: str, packet_text: str,
                      result: str, outcome: str | None) -> QTableWidgetItem:
        timestamp = str(record.get("timestamp") or "")
        time_text = timestamp_text(timestamp)
        endpoint = endpoint_text(str(record.get("ip_address") or ""), record.get("port"))
        label, accent = _STAGES[stage]
        values = (time_text, label, endpoint, action, content, packet_text, result or "—")
        colors = ("#A7B6D0", accent, "#BBC9E2", "#E3ECFC", "#BBC9E2", "#85D5E1", outcome or accent)
        row = self._table.rowCount()
        self._table.insertRow(row)
        for column, value in enumerate(values):
            item = QTableWidgetItem(value)
            item.setTextAlignment(_COLUMN_ALIGNMENT)
            item.setToolTip(value)
            item.setForeground(QColor(colors[column]))
            if column in (0, 2, _PACKET_COLUMN, _RESULT_COLUMN):
                item.setFont(QFont("Consolas", 10))
            if column == 1:
                font = item.font()
                font.setBold(True)
                item.setFont(font)
            if column == 0:
                item.setToolTip(timestamp)
                item.setData(_RECORD_ROLE, json.dumps({**record, "log_type": log_type}, ensure_ascii=False, indent=2))
                item.setData(_STAGE_ROLE, stage)
                item.setData(_EXCHANGE_ROLE, record.get("exchange_id"))
            self._table.setItem(row, column, item)
        selected = self._stage_filter.currentData()
        self._table.setRowHidden(row, bool(selected and selected != stage))
        return self._table.item(row, 0)

    def _filter_events(self) -> None:
        selected = self._stage_filter.currentData()
        for row in range(self._table.rowCount()):
            item = self._table.item(row, 0)
            self._table.setRowHidden(row, bool(selected and item.data(_STAGE_ROLE) != selected))
        self._update_count()
        self._show_selection()
        if self._follow.isChecked():
            self._table.scrollToBottom()

    def _update_count(self) -> None:
        count = sum(not self._table.isRowHidden(row) for row in range(self._table.rowCount()))
        self._event_count.setText(f"{count:,} sự kiện")

    def _stop_server(self) -> None:
        self._server.stop()
        self._refresh()

    def _show_selection(self) -> None:
        row = self._table.currentRow()
        item = self._table.item(row, 0)
        if item is None or not item.isSelected() or self._table.isRowHidden(row):
            self._details.show_event("")
            return
        raw_record = item.data(_RECORD_ROLE)
        record = json.loads(raw_record)
        if group := item.data(_GROUP_ROLE):
            session_id, group_id, _ = group
            packets = {}
            for stage in ("receive", "send"):
                member = self._initial_page_rows.get((session_id, group_id, stage))
                if member is not None:
                    for event in json.loads(member.data(_RECORD_ROLE))["events"]:
                        packets[event.get("exchange_id") or event["request_id"]] = event
            self._details.show_packets(f"{session_id}:{group_id}", list(packets.values()) or record["events"],
                                       group_count=record["request_count"])
        elif exchange := item.data(_EXCHANGE_ROLE):
            model = self._table.model()
            matches = model.match(model.index(0, 0), _EXCHANGE_ROLE, exchange, -1, Qt.MatchFlag.MatchExactly)
            for candidate in reversed(matches):
                linked = json.loads(candidate.data(_RECORD_ROLE))
                if linked.get("request_packet") or linked.get("event") == "client_request":
                    record = linked
                    break
            self._details.show_packets(exchange, [record])
        elif record.get("request_packet"):
            self._details.show_packets(str(id(item)), [record])
        else:
            self._details.show_event(raw_record)

    def _export_logs(self) -> None:
        dialog = QFileDialog(self, "Xuất nhật ký Server")
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setNameFilter("Tệp văn bản (*.txt)")
        dialog.setDefaultSuffix("txt")
        dialog.selectFile(f"nhat_ky_server_{datetime.now():%Y-%m-%d_%H-%M-%S}.txt")
        if not dialog.exec():
            return
        path = dialog.selectedFiles()[0]
        try:
            records = self._file_logger.records_for_export()
            endpoint = endpoint_text(self._server.bound_host, self._server.bound_port)
            output = QSaveFile(path)
            if not output.open(QIODevice.OpenModeFlag.WriteOnly):
                raise OSError(output.errorString())
            for block in log_text_blocks(records, endpoint, datetime.now()):
                data = block.encode("utf-8", errors="backslashreplace")
                if output.write(data) != len(data):
                    error = output.errorString()
                    output.cancelWriting()
                    raise OSError(error)
            if not output.commit():
                raise OSError(output.errorString())
        except OSError as exc:
            QMessageBox.warning(self, "Xuất nhật ký thất bại", str(exc))
            return
        self.statusBar().showMessage(f"Đã xuất {len(records)} bản ghi vào {path}", 10_000)
