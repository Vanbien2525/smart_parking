"""Kiểm tra cửa sổ Server từ yêu cầu TCP đến tệp xuất TXT."""

import base64
import json
import socket
from datetime import datetime
from pathlib import Path
from threading import Event
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QFileDialog, QHeaderView, QPushButton

from client.composition import create_main_window
from modules.auth_infra_billing.server.controllers.auth import register_auth_hr_routes
from modules.auth_infra_billing.server.models.auth import hash_password
from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.server.models.session_manager import SessionManager
from modules.core_network.server.network.router import Router
from modules.core_network.server.network.socket_server import SocketServer
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions, encode_frame, make_request, recv_frame, send_frame
from modules.monitoring_notify_stats.client.views.resident_overview import ResidentOverview
from server.log_export import log_text_blocks
from server.window import ServerWindow


def test_monitor_describes_every_registered_request():
    routes = json.loads(Path(__file__).with_name("tcp_contract.json").read_text(encoding="utf-8"))["routes"]
    missing = [action for action in routes if ServerWindow._event_content("activity", {"action": action}) == "—"]
    assert not missing


def test_server_monitor_shows_and_exports_client_activity(tmp_path, qtbot, monkeypatch):
    logs_dir = tmp_path / "logs"
    FileLogger(logs_dir).log_auth("tai_khoan_cu", timestamp="2025-01-01T08:00:00")
    file_logger = FileLogger(logs_dir)
    sessions = SessionManager()
    router = Router(file_logger=file_logger)
    processing = Event()
    release = Event()
    supplement = bytes.fromhex("89504e470d0a1a0a") + bytes(60)
    supplement_base64 = base64.b64encode(supplement).decode("ascii")

    def lookup(_session, payload):
        processing.set()
        assert release.wait(3)
        return {"plate": payload["plate"], "reset_token": "private-token",
                "text_file": "data:text/plain;base64,T0s=", "anh_cavet_bo_sung": payload["anh_cavet_bo_sung"]}

    router.register(
        "test.lookup", lookup,
        require_auth=False,
    )
    server = SocketServer("127.0.0.1", 0, router, sessions, file_logger)
    server.start_in_thread()
    try:
        window = ServerWindow(server, file_logger)
        qtbot.addWidget(window)
        window.show()
        with socket.create_connection(("127.0.0.1", server.bound_port), timeout=3) as client:
            client_endpoint = f"127.0.0.1:{client.getsockname()[1]}"
            document = b"%PDF-1.4\nFile sent in the test\n"
            payload = {
                "plate": "51H-888.99",
                "mat_khau": "private-password",
                "details": {"ma_otp": "private-otp", "image_base64": "private-image"},
                "file_base64": base64.b64encode(document).decode("ascii"),
                "anh_cavet_bo_sung": [supplement_base64],
            }
            request = make_request("test.lookup", payload, request_id="lookup-1")
            send_frame(client, request)
            qtbot.waitUntil(processing.is_set)
            try:
                qtbot.waitUntil(lambda: window._table.rowCount() == 4)
                assert [window._table.item(row, 1).text() for row in range(1, 4)] == ["Kết nối", "Nhận gói", "Xử lý"]
                assert window._table.item(2, 5).text() == f"Tệp PDF, PNG · {len(encode_frame(request))} B"
                alignment = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
                assert window._table.horizontalHeader().defaultAlignment() == alignment
                assert all(window._table.item(2, col).textAlignment() == alignment for col in range(window._table.columnCount()))
                assert window._connections.text() == "1"
                table = window._table
                header = table.horizontalHeader()
                assert not header.sectionsMovable()
                assert all(header.sectionResizeMode(col) != QHeaderView.ResizeMode.Interactive for col in range(header.count()))
                rows = table.verticalHeader()
                assert not rows.sectionsMovable() and rows.sectionResizeMode(0) == QHeaderView.ResizeMode.Fixed
                window._table.selectRow(3)
                assert "51H-888.99" in window._details.request_view.toPlainText()
                assert window._details.response_meta.text() == "Đang chờ phản hồi"
            finally:
                release.set()
            response = recv_frame(client)
            assert response["ok"]
            send_frame(client, make_request("test.missing", request_id="lookup-1"))
            assert recv_frame(client)["error_code"] == "UNKNOWN_ACTION"
            qtbot.waitUntil(lambda: window._table.rowCount() == 8)
            assert window._authenticated.text() == "0 client đã đăng nhập"
            assert window._traffic.text() == "2 / 2"

            details = window._details
            assert details.response_meta.text().startswith("Thành công")
            assert details.request_meta.text() == f"TCP {len(encode_frame(request))} B"
            assert details.response_meta.text().endswith(f"TCP {len(encode_frame(response))} B")
            for row in (2, 3, 4):
                window._table.selectRow(row)
                inbound = details.request_view.toPlainText()
                outbound = details.response_view.toPlainText()
                assert f"PDF · {len(document)} B · file_base64" in inbound
                assert "text/plain · 2 B · text_file" in outbound
                request_doc = json.loads(inbound.split("\n\n", 1)[1])
                response_doc = json.loads(outbound.split("\n\n", 1)[1])
                assert request_doc["request_id"] == response_doc["request_id"] == "lookup-1"
                assert request_doc["payload"]["plate"] == response_doc["data"]["plate"] == "51H-888.99"
                assert response_doc["ok"] and response_doc["data"]["reset_token"] == "[Đã che]"
                assert "private-" not in inbound + outbound and supplement_base64 not in inbound + outbound
            window._table.selectRow(5)
            assert json.loads(details.request_view.toPlainText())["action"] == "test.missing"
            assert json.loads(details.response_view.toPlainText())["error_code"] == "UNKNOWN_ACTION"
            assert details.response_meta.text().startswith("Thất bại")
            window._table.selectRow(1)
            assert json.loads(details.event_view.toPlainText())["event"] == "client_connected"
            window._stage_filter.setCurrentIndex(window._stage_filter.findData("send"))
            assert [row for row in range(window._table.rowCount()) if not window._table.isRowHidden(row)] == [4, 7]

        qtbot.waitUntil(lambda: not sessions.list_sessions())
        qtbot.waitUntil(lambda: window._table.rowCount() == 9)
        assert window._connections.text() == "0"

        output = tmp_path / "nhat_ky.txt"
        monkeypatch.setattr(QFileDialog, "exec", lambda self: QFileDialog.DialogCode.Accepted)
        monkeypatch.setattr(QFileDialog, "selectedFiles", lambda self: [str(output)])
        window.findChild(QPushButton, "exportLogsButton").click()
        raw_log = output.read_text(encoding="utf-8")
        assert "private-" not in raw_log
        assert payload["file_base64"] not in raw_log and "T0s=" not in raw_log and supplement_base64 not in raw_log
        assert raw_log.startswith("NHẬT KÝ SERVER SMART PARKING\n")
        assert f"Socket Server khi xuất · 127.0.0.1:{server.bound_port}" in raw_log
        traffic, _, system = raw_log.partition("SỰ KIỆN HỆ THỐNG VÀ NGHIỆP VỤ")
        _, success, failed = traffic.split("\nYêu cầu · ")
        assert success.startswith(f"test.lookup\nSocket Client · {client_endpoint}\nMã yêu cầu · lookup-1")
        for step in ("Nhận gói", "Xử lý", "Phản hồi"):
            assert f"] {step}\n" in success and f"] {step}\n" in failed
        assert success.index("] Nhận gói") < success.index("] Xử lý") < success.index("] Phản hồi")
        assert f"PDF · {len(document)} B · file_base64" in success
        assert "text/plain · 2 B · text_file" in success
        assert success.count(f"PNG · {len(supplement)} B · anh_cavet_bo_sung") == 2
        assert "Client gửi" in success and "Server trả về" in success and "51H-888.99" in success
        assert "Kết quả · Thành công" in success and "UNKNOWN_ACTION" not in success
        assert f"test.missing\nSocket Client · {client_endpoint}" in failed
        assert "Kết quả · Thất bại" in failed and "UNKNOWN_ACTION" in failed and "51H-888.99" not in failed
        assert "08:00:00 01-01-2025" in system and "tai_khoan_cu" in system
        assert "Client đã kết nối" in system and "Client đã ngắt kết nối" in system

        rows = file_logger.records_for_export()
        assert rows[0]["log_type"] == "auth" and rows[0]["ten_dang_nhap"] == "tai_khoan_cu"
        activity = [row for row in rows if row["log_type"] == "activity"]
        assert [row["event"] for row in activity] == [
            "client_connected", "request_received", "request_processing", "client_request",
            "request_received", "request_processing", "client_request", "client_disconnected",
        ]
        assert activity[1]["payload"]["details"]["ma_otp"] == "[Đã che]"
        assert activity[1]["payload"]["anh_cavet_bo_sung"] == ["[Đã che]"]
        assert activity[3]["response_data"]["anh_cavet_bo_sung"] == ["[Đã che]"]
        assert activity[6]["error_code"] == "UNKNOWN_ACTION"
    finally:
        server.stop()


def test_text_export_keeps_legacy_sessions_and_marks_missing_steps():
    first = {"session_id": "a", "ip_address": "::1", "port": 57750}
    second = {"session_id": "b", "ip_address": "192.168.2.10", "port": 57751}

    def record(peer, event, time, **fields):
        return {**peer, "log_type": "activity", "event": event, "request_id": "reused", "action": "history.entries",
                "timestamp": f"2026-12-09T{time}", **fields}

    records = [
        record(first, "request_received", "13:10:01", payload={"plate": "FIRST"}),
        record(second, "request_received", "13:10:02", payload={"plate": "SECOND"}),
        record(second, "request_processing", "13:10:03"),
        record(second, "client_request", "13:10:04", ok=True, response_data={"count": 2}, periodic_refresh=True),
        record(first, "client_request", "13:10:05", ok=True, response_data={"count": 1}),
        record(first, "request_received", "13:10:06", payload={"plate": "WAITING"}),
        record(first, "request_processing", "13:10:07"),
    ]
    text = "".join(log_text_blocks(records, "0.0.0.0:5555", datetime(2026, 12, 9, 13, 11)))
    _, first_request, second_request, waiting = text.split("\nYêu cầu · ")
    assert "Socket Client · [::1]:57750" in first_request
    assert "[13:10:01 09-12-2026] Nhận gói" in first_request and "[13:10:05 09-12-2026] Phản hồi" in first_request
    assert "[—] Xử lý" in first_request and "FIRST" in first_request and '"count": 1' in first_request
    assert "Socket Client · 192.168.2.10:57751" in second_request
    assert "[13:10:03 09-12-2026] Xử lý" in second_request and "SECOND" in second_request and '"count": 2' in second_request
    assert "WAITING" in waiting and "[—] Phản hồi\n  Chưa ghi nhận phản hồi" in waiting


def test_text_export_masks_truncated_base64_in_saved_attachment_lists():
    attachment = bytes.fromhex("89504e470d0a1a0a") + bytes(950)
    old_preview = base64.b64encode(attachment).decode("ascii")[:1000] + "…"
    record = {"log_type": "activity", "event": "request_received", "request_id": "old-attachment",
              "action": Actions.VEHICLE_SUBMIT_REQUEST, "payload": {"anh_cavet_bo_sung": [old_preview]},
              "request_packet": {"files": [{"field": "anh_cavet_bo_sung", "format": "PNG", "bytes": len(attachment)}]}}
    text = "".join(log_text_blocks([record], "127.0.0.1:5555", datetime(2026, 12, 9, 13, 11)))
    assert old_preview not in text
    assert "[Đã che]" in text and f"PNG · {len(attachment)} B · anh_cavet_bo_sung" in text


def test_monitor_hides_periodic_inbox_requests_but_keeps_manual_requests(tmp_path, qtbot):
    file_logger = FileLogger(tmp_path / "logs")
    router = Router(file_logger=file_logger)
    router.register(Actions.NOTIFY_MY_INBOX, lambda _session, _payload: {"items": [], "unread_count": 3}, require_auth=False)
    server = SocketServer("127.0.0.1", 0, router, SessionManager(), file_logger)
    client = SocketClient("127.0.0.1", server.bound_port)
    server.start_in_thread()
    try:
        window = ServerWindow(server, file_logger)
        qtbot.addWidget(window)
        window.show()
        assert client.connect_to_server()
        unread_counts = []
        overview = ResidentOverview(SimpleNamespace(
            phone_mode=False, session_info={}, ho_ten="Cư dân", set_page_title=lambda *_: None,
            set_unread_count=unread_counts.append,
        ), client)
        qtbot.addWidget(overview)
        overview.show()
        assert overview.timer.interval() == 30000

        overview.timer.timeout.emit()
        assert unread_counts == [3]
        qtbot.waitUntil(lambda: window._traffic.text() == "1 / 1")
        assert window._table.rowCount() == 2

        assert client.call(Actions.NOTIFY_MY_INBOX, {"auto_ack": False})["ok"]
        qtbot.waitUntil(lambda: window._traffic.text() == "2 / 2")
        assert [window._table.item(row, 1).text() for row in range(2, 5)] == ["Nhận gói", "Xử lý", "Phản hồi"]
        assert [window._table.item(row, 3).text() for row in range(2, 5)] == [Actions.NOTIFY_MY_INBOX] * 3
        logs = file_logger.records_for_export()
        assert [row["event"] for row in logs if row.get("periodic_refresh") is True] == [
            "request_received", "request_processing", "client_request",
        ]
    finally:
        client.disconnect()
        server.stop()


@pytest.mark.parametrize(("role", "first_page", "page_title", "first_action", "other_page", "other_action", "other_content"), [
    (Roles.NHAN_VIEN.value, "2.2_gate_in", "Kiểm soát xe vào", Actions.PING,
     "2.7_notify", Actions.NOTIFY_MY_INBOX, "Tải hộp thư thông báo"),
    (Roles.QUAN_LY.value, "1.1_dashboard", "Tổng quan", Actions.DASHBOARD_SUMMARY,
     "1.4_slots", Actions.VEHICLE_MANAGER_LIST_REQUESTS, "Xem yêu cầu cư dân"),
    (Roles.ADMIN.value, "4.5_dashboard_ro", "Tổng quan hệ thống", Actions.ADMIN_SYSTEM_OVERVIEW,
     "4.3_sessions", Actions.ADMIN_LIST_SESSIONS, "Xem phiên kết nối"),
])
def test_staff_manager_admin_first_page_then_user_navigation(
    tmp_path, qtbot, role, first_page, page_title, first_action, other_page, other_action, other_content,
):
    logger = FileLogger(tmp_path / "logs")
    sessions = SessionManager()
    router = Router(logger)
    account = {"ma_tai_khoan": 1, "ten_dang_nhap": "demo", "ho_ten": "Người dùng thử nghiệm", "vai_tro": role}

    def login(session, _payload):
        sessions.bind_authenticated_user(session.session_id, account)
        return {"vai_tro": role, "user": account}

    router.register(Actions.AUTH_LOGIN, login, require_auth=False)
    for action in {first_action, other_action, Actions.STATS_REVENUE, Actions.STATS_VEHICLE_TURNS, Actions.SHIFT_LIST_SCHEDULE} - {Actions.PING}:
        router.register(action, lambda *_: {"items": []})

    server = SocketServer("127.0.0.1", 0, router, sessions, logger)
    client = SocketClient("127.0.0.1", server.bound_port)
    server.start_in_thread()
    try:
        monitor = ServerWindow(server, logger)
        qtbot.addWidget(monitor)
        assert client.connect_to_server()
        response = client.call(Actions.AUTH_LOGIN)
        assert response["ok"]
        window = create_main_window(response["data"], client)
        qtbot.addWidget(window)
        window.show()
        assert window._current_key == first_page

        qtbot.waitUntil(lambda: monitor._traffic.text() == "1 / 1")
        before_initial = monitor._table.rowCount()
        window.load_initial_data()
        qtbot.wait(350)

        table = monitor._table
        assert table.rowCount() == before_initial + 3
        startup_rows = range(before_initial, table.rowCount())
        assert [table.item(row, 1).text() for row in startup_rows] == ["Nhận gói", "Xử lý", "Phản hồi"]
        assert [table.item(row, 3).text() for row in startup_rows] == [first_action] * 3
        assert [table.item(row, 4).text() for row in startup_rows] == [f"Tải trang {page_title}"] * 3
        detail = json.loads(table.item(table.rowCount() - 1, 0).data(Qt.ItemDataRole.UserRole))
        assert all(event["action"] != other_action for event in detail["events"])
        timestamp = datetime.fromisoformat(detail["timestamp"])
        assert table.item(table.rowCount() - 1, 0).text() == timestamp.strftime("%H:%M:%S %d-%m-%Y")

        if role == Roles.ADMIN.value:
            window.get_page(first_page)._refresh_timer.timeout.emit()
            qtbot.waitUntil(lambda: monitor._traffic.text() == "3 / 3")
            assert table.rowCount() == before_initial + 3

        before_navigation = table.rowCount()
        window.select_page(other_page)
        qtbot.waitUntil(lambda: table.rowCount() >= before_navigation + 3)
        navigation_rows = [row for row in range(before_navigation, table.rowCount()) if table.item(row, 3).text() == other_action]
        assert [table.item(row, 1).text() for row in navigation_rows] == ["Nhận gói", "Xử lý", "Phản hồi"]
        assert [table.item(row, 4).text() for row in navigation_rows] == [other_content] * 3
    finally:
        client.disconnect()
        server.stop()


def test_monitor_records_staff_login_and_server_stop(tmp_path, qtbot):
    file_logger = FileLogger(tmp_path / "logs")
    sessions = SessionManager()
    router = Router(file_logger=file_logger)
    account = {
        "ma_tai_khoan": 42,
        "ma_nhan_vien": 3,
        "ten_dang_nhap": "nhanvien_demo",
        "mat_khau_bam": hash_password("demo-password"),
        "vai_tro": "nhan_vien",
        "trang_thai": "hoat_dong",
    }
    database = SimpleNamespace(
        fetch_one=lambda _sql, _params: account,
        execute_returning=lambda _sql, _params: {"ma_lich_ca": 1},
    )
    register_auth_hr_routes(router, sessions, file_logger, db_provider=database)

    server = SocketServer("0.0.0.0", 0, router, sessions, file_logger)
    server.start_in_thread()
    try:
        with pytest.raises(OSError):
            SocketServer("0.0.0.0", server.bound_port, Router(), SessionManager())

        window = ServerWindow(server, file_logger)
        qtbot.addWidget(window)
        window.show()
        qtbot.waitUntil(lambda: window._table.rowCount() == 1)
        assert window._table.item(0, 3).text() == "Server đang lắng nghe"

        with socket.create_connection(("127.0.0.1", server.bound_port), timeout=3) as client:
            send_frame(client, make_request(Actions.AUTH_LOGIN, {
                "ten_dang_nhap": "nhanvien_demo", "mat_khau": "sai-mat-khau",
            }))
            assert not recv_frame(client)["ok"]
            qtbot.waitUntil(lambda: window._table.rowCount() == 6)
            assert window._authenticated.text() == "0 client đã đăng nhập"

            send_frame(client, make_request(Actions.AUTH_LOGIN, {
                "ten_dang_nhap": "nhanvien_demo", "mat_khau": "demo-password",
            }))
            login = recv_frame(client)
            assert login["ok"]
            qtbot.waitUntil(lambda: window._table.rowCount() == 10)
            assert window._authenticated.text() == "1 client đã đăng nhập"

            send_frame(client, make_request(Actions.AUTH_LOGOUT))
            assert recv_frame(client)["ok"]
            assert recv_frame(client) is None
            qtbot.waitUntil(lambda: window._table.rowCount() == 15)
            assert window._authenticated.text() == "0 client đã đăng nhập"
            assert not sessions.list_sessions()

            values = [
                tuple(window._table.item(row, col).text() for col in (3, 6))
                for row in range(window._table.rowCount())
            ]
            assert ("Đăng nhập", "Thất bại") in values
            assert values.count(("Đăng nhập", "Thành công")) == 1
            assert values.count(("Đăng xuất", "Thành công")) == 1
            activity = file_logger.query_logs("activity")
            assert all(event.get("payload") is None and event.get("response_data") is None for event in activity)
            assert any(event.get("event") == "client_disconnected" and event.get("logged_out") for event in activity)

        with socket.create_connection(("127.0.0.1", server.bound_port), timeout=3) as client:
            send_frame(client, make_request(Actions.PING))
            ping = recv_frame(client)
            assert ping["ok"]
            assert ping["data"]["session_id"] != login["data"]["session_id"]
            window._stop_button.click()
            assert window.isVisible() and "Đã dừng" in window._status.text()
            assert window._table.findItems("Server đã dừng", Qt.MatchFlag.MatchExactly)
            assert not window._stop_button.isEnabled()
            assert recv_frame(client) is None

        with pytest.raises(OSError):
            socket.create_connection(("127.0.0.1", server.bound_port), timeout=1)
        assert [row["ma_loi"] for row in file_logger.query_logs("error")] == [
            "SERVER_STOPPED", "SERVER_STARTED",
        ]
    finally:
        server.stop()


def test_monitor_groups_first_page_load_and_shows_next_page_requests(tmp_path, qtbot, monkeypatch):
    logger = FileLogger(tmp_path / "logs")
    sessions = SessionManager()
    router = Router(logger)
    account = {"ma_tai_khoan": 1, "ten_dang_nhap": "cudan_demo", "ho_ten": "Cư dân thử nghiệm",
               "vai_tro": "cu_dan", "ma_can_ho": "A1-01"}

    def login(session, _payload):
        sessions.bind_authenticated_user(session.session_id, account)
        return {"vai_tro": "cu_dan", "user": account, "image_base64": encoded_image}

    router.register(Actions.AUTH_LOGIN, login, require_auth=False)
    initial_actions = (Actions.AUTH_GET_PROFILE, Actions.VEHICLE_RESIDENT_LIST,
                       Actions.BILLING_MY_INVOICES, Actions.NOTIFY_MY_INBOX,
                       Actions.VEHICLE_GET_CAVET, Actions.VEHICLE_GET_CAVET)
    vehicles = [
        {"ma_phuong_tien": index, "bien_so_xe": plate, "ma_loai_xe": "O_TO", "trang_thai_xe": "dang_hoat_dong",
         "ho_so_xe": {"anh_xe": f"storage/uploads/cavet/vehicle-{index}.png"}}
        for index, plate in enumerate(("51H-888.99", "75C-123.45"), 1)
    ]
    router.register(Actions.AUTH_GET_PROFILE, lambda *_: {"profile": account})
    router.register(Actions.VEHICLE_RESIDENT_LIST, lambda *_: {"vehicles": vehicles})
    image = QImage(24, 16, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.darkGreen)
    buffer = QBuffer()
    assert buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    assert image.save(buffer, "PNG")
    encoded_image = bytes(buffer.data().toBase64()).decode("ascii")
    router.register(Actions.VEHICLE_GET_CAVET, lambda *_: {"image_base64": encoded_image})
    for action in (Actions.BILLING_MY_INVOICES, Actions.NOTIFY_MY_INBOX):
        router.register(action, lambda *_: {"items": []})

    server = SocketServer("127.0.0.1", 0, router, sessions, logger)
    client = SocketClient("127.0.0.1", server.bound_port)
    server.start_in_thread()
    try:
        monitor = ServerWindow(server, logger)
        qtbot.addWidget(monitor)
        assert client.connect_to_server()
        response = client.call(Actions.AUTH_LOGIN)
        assert response["ok"]
        qtbot.waitUntil(lambda: monitor._traffic.text() == "1 / 1")
        before_initial = monitor._table.rowCount()
        monitor._table.selectRow(before_initial - 1)
        auth_response = monitor._details.response_view.toPlainText()
        assert f"PNG · {len(base64.b64decode(encoded_image))} B · image_base64" in auth_response
        assert "Dữ liệu xác thực đã che" in auth_response and encoded_image not in auth_response
        window = create_main_window(response["data"], client)
        qtbot.addWidget(window)
        window.show()

        original_call = client.call
        calls = []

        def call_and_wait_for_monitor(action, payload=None, **kwargs):
            result = original_call(action, payload, **kwargs)
            calls.append(action)
            count = len(calls) + 1
            qtbot.waitUntil(lambda: monitor._traffic.text() == f"{count} / {count}")
            return result

        monkeypatch.setattr(client, "call", call_and_wait_for_monitor)
        window.load_initial_data()
        table = monitor._table
        assert calls == list(initial_actions)
        overview = window.get_page("resident_overview")
        assert all(not preview[1].pixmap().isNull() for preview in overview.vehicle_previews[:2])
        assert table.rowCount() == before_initial + 3
        assert table.horizontalHeaderItem(4).text() == "Nội dung"
        assert [table.item(row, 1).text() for row in range(before_initial, table.rowCount())] == [
            "Nhận gói", "Xử lý", "Phản hồi",
        ]
        assert [table.item(row, 3).text() for row in range(before_initial, table.rowCount())] == [Actions.NOTIFY_MY_INBOX] * 3
        assert [table.item(row, 4).text() for row in range(before_initial, table.rowCount())] == ["Tải trang Tổng quan"] * 3
        response_row = table.rowCount() - 1
        assert "6/6 thành công" in table.item(response_row, 6).text()
        table.selectRow(response_row)
        detail = json.loads(table.item(response_row, 0).data(Qt.ItemDataRole.UserRole))
        assert [event["action"] for event in detail["events"]] == list(initial_actions)
        packet_details = monitor._details
        selector = packet_details.packet_selector
        assert selector.count() == len(initial_actions) and not selector.isHidden()
        for index, vehicle in enumerate(vehicles, 4):
            selector.setCurrentIndex(index)
            request = json.loads(packet_details.request_view.toPlainText())
            assert request["action"] == Actions.VEHICLE_GET_CAVET
            assert request["payload"]["ma_phuong_tien"] == vehicle["ma_phuong_tien"]
            assert f"PNG · {len(base64.b64decode(encoded_image))} B · image_base64" in packet_details.response_view.toPlainText()
        table.selectRow(before_initial)
        assert selector.currentIndex() == len(initial_actions) - 1
        assert packet_details.response_meta.text().startswith("Thành công")

        window.select_page("3.6_notify")
        assert calls[-1] == Actions.NOTIFY_MY_INBOX
        assert table.rowCount() == before_initial + 6
        assert [table.item(row, 3).text() for row in range(response_row + 1, table.rowCount())] == [
            Actions.NOTIFY_MY_INBOX,
        ] * 3
        assert [table.item(row, 4).text() for row in range(response_row + 1, table.rowCount())] == [
            "Tải hộp thư thông báo",
        ] * 3

        before_image = table.rowCount()
        assert client.call(Actions.VEHICLE_GET_CAVET, {"ma_phuong_tien": 1, "path": vehicles[0]["ho_so_xe"]["anh_xe"]})["ok"]
        assert table.rowCount() == before_image + 3
        assert [table.item(row, 3).text() for row in range(before_image, table.rowCount())] == [Actions.VEHICLE_GET_CAVET] * 3
        assert [table.item(row, 4).text() for row in range(before_image, table.rowCount())] == ["Tải ảnh hồ sơ xe"] * 3
        logs = logger.records_for_export()
        initial_events = [entry for entry in logs if entry.get("initial_page_group")]
        assert len(initial_events) == len(initial_actions) * 3
        assert len({entry["initial_page_group"] for entry in initial_events}) == 1
    finally:
        client.disconnect()
        server.stop()
