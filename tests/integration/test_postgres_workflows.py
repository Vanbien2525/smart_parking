"""Real TCP processes using a disposable PostgreSQL database and an isolated storage tree."""

import os
import shutil
import socket
import subprocess
import sys
import time
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path

import psycopg
import pytest
from psycopg import sql

from modules.auth_infra_billing.database.db import build_conninfo
from modules.core_network.shared.protocol import Actions, PushEvents, make_request, recv_frame, send_frame
from server.config import DEFAULT_CONFIG

# On Windows the venv executable can be a redirector. Own the actual child
# process so stopping the server releases its listener before the restart.
PYTHON = sys._base_executable if os.name == "nt" else sys.executable
ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(
    os.getenv("SMART_PARKING_TEST_POSTGRES") != "1",
    reason="Set SMART_PARKING_TEST_POSTGRES=1 to run against a disposable database.",
)


class Peer:
    def __init__(self, stack, port):
        self.sock = stack.enter_context(socket.create_connection(("127.0.0.1", port), timeout=8))
        self.events = []

    def request(self, action, **payload):
        message = make_request(action, payload)
        send_frame(self.sock, message)
        while True:
            frame = recv_frame(self.sock)
            assert frame is not None, action
            if frame["msg_type"] == "PUSH":
                self.events.append(frame)
                continue
            assert frame["request_id"] == message["request_id"]
            return frame

    def call(self, action, **payload):
        response = self.request(action, **payload)
        assert response["ok"], (action, response.get("error"))
        return response["data"]

    def login(self, username):
        return self.call(Actions.AUTH_LOGIN, ten_dang_nhap=username, mat_khau="123456")


@contextmanager
def running_server(directory, env, port):
    with subprocess.Popen([PYTHON, "-m", "server.main"], cwd=directory, env=env) as process:
        try:
            deadline = time.monotonic() + 20
            while True:
                assert process.poll() is None, "Server exited during startup"
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.5) as probe:
                        send_frame(probe, make_request(Actions.PING))
                        reply = recv_frame(probe)
                        if reply and reply["ok"]:
                            break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.1)
            yield
        finally:
            process.terminate()
            process.wait(timeout=10)


def test_six_workflows_over_tcp(tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    db_name = "smart_parking_mvc_" + uuid.uuid4().hex
    for folder in ("modules", "server", "client"):
        shutil.copytree(ROOT / folder, tmp_path / folder, ignore=shutil.ignore_patterns("__pycache__", "tests"))
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = dict(os.environ, PYTHONIOENCODING="utf-8", DB_NAME=db_name, DB_HOST=DEFAULT_CONFIG.db_host,
               DB_PORT=str(DEFAULT_CONFIG.db_port), DB_USER=DEFAULT_CONFIG.db_user,
               DB_PASSWORD=DEFAULT_CONFIG.db_password, SERVER_HOST="127.0.0.1",
               SERVER_PORT=str(port), CLIENT_CONNECT_HOST="127.0.0.1", QT_QPA_PLATFORM="offscreen")
    if os.name == "nt":
        env["__PYVENV_LAUNCHER__"] = sys.executable
    ddl = ROOT / "modules/auth_infra_billing/database"
    with psycopg.connect(build_conninfo(), autocommit=True) as maintenance:
        identifier = sql.Identifier(db_name)
        maintenance.execute(sql.SQL("CREATE DATABASE {}").format(identifier))
        try:
            with psycopg.connect(build_conninfo(), dbname=db_name, autocommit=True) as db:
                for filename in ("schema.sql", "seed_data.sql"):
                    db.execute((ddl / filename).read_text(encoding="utf-8-sig"))
            run_workflows(tmp_path, env, port)
        finally:
            maintenance.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(identifier))


def check_desktop_lookup(port):
    from PySide6.QtWidgets import QApplication
    from modules.auth_infra_billing.client.views.login_dialog import LoginDialog
    from modules.core_network.client.network.socket_client import SocketClient
    from modules.vehicle_slots.client.views.vehicle_lookup_view import VehicleLookupView

    app = QApplication.instance() or QApplication([])
    client = SocketClient(host="127.0.0.1", port=port)
    assert client.connect_to_server()
    try:
        login = LoginDialog(socket_client=client)
        login.txt_username.setText("cudan_a101")
        login.txt_password.setText("123456")
        login.btn_login.click()
        assert login.login_result
        lookup = VehicleLookupView(socket_client=client)
        lookup.txt_kw.setText("51H")
        lookup.btn_refresh.click()
        assert [car["bien_so_xe"] for car in lookup._vehicles] == ["51H-888.99"]
        lookup.txt_kw.setText("NO-MATCH")
        lookup.btn_refresh.click()
        assert lookup._vehicles == []
        client.disconnect()
        lookup.btn_refresh.click()
        assert lookup._vehicles == []
        lookup.close()
        login.close()
        app.processEvents()
    finally:
        client.disconnect()


def run_workflows(directory, env, port):
    plate = "30A-999.88"
    image = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a7V8AAAAASUVORK5CYII="
    with running_server(directory, env, port), ExitStack() as clients:
        check_desktop_lookup(port)
        manager, staff, resident, other, admin = [Peer(clients, port) for _ in range(5)]
        for peer, username in zip((manager, staff, resident, other, admin),
                                  ("quanly01", "nhanvien01", "cudan_b202", "cudan_a101", "admin01")):
            peer.login(username)
        assert admin.request(Actions.VEHICLE_APPROVE_REQUEST)["error_code"] == "ADMIN_READ_ONLY"
        original = other.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="51H")["vehicles"]
        assert original and original[0]["bien_so_xe"] == "51H-888.99"
        assert not resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="51H")["vehicles"]

        draft = manager.call(Actions.NOTIFY_SAVE_DRAFT, tieu_de="Diễn tập", noi_dung="Kiểm tra cảnh báo",
                             loai_thong_bao="khan_cap", muc_do="khan_cap", nhom_nguoi_nhan="tat_ca")
        notice = manager.call(Actions.NOTIFY_PUBLISH, draft_id=draft["draft_id"])
        staff.call(Actions.NOTIFY_ACK_EMERGENCY, ma_thong_bao=notice["thong_bao"]["ma_thong_bao"])
        assert any(event["event"] == PushEvents.EMERGENCY_ALERT for event in staff.events)

        request = resident.call(Actions.VEHICLE_SUBMIT_REQUEST, loai_yeu_cau="dang_ky_moi", ma_loai_xe="O_TO",
                                bien_so_xe="51H-777.88", ten_hang_dong_xe="MVC", mau_xe="Đen",
                                cavet_image_base64=image)
        manager.call(Actions.VEHICLE_APPROVE_REQUEST, ma_yeu_cau_xe=request["request"]["ma_yeu_cau_xe"],
                     ma_vi_tri_co_dinh="B1-03")
        assert resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="777.88")["vehicles"]
        staff.call(Actions.GATE_IN_CHECK, bien_so=plate)
        staff.call(Actions.GATE_IN_CONFIRM, bien_so=plate, ma_loai_xe="O_TO", gate_image_base64=image)
        assert not staff.request(Actions.GATE_IN_CHECK, bien_so=plate)["ok"]

        manager.call(Actions.BILLING_GENERATE_MONTHLY)
        invoice = other.call(Actions.BILLING_MY_INVOICES)["items"][0]["ma_hoa_don"]
        payment = other.call(Actions.BILLING_CREATE_QR_PAYMENT, ma_hoa_don=invoice)
        paid = other.call(Actions.BILLING_COMPLETE_QR_PAYMENT, ma_hoa_don=invoice,
                          ma_giao_dich=payment["ma_giao_dich"], ket_qua="thanh_cong")
        assert paid["success"]

        with subprocess.Popen([PYTHON, "-m", "client.main"], cwd=directory, env=env) as desktop:
            try:
                deadline = time.monotonic() + 20
                while True:
                    assert desktop.poll() is None, "Desktop client exited during startup"
                    sessions = admin.call(Actions.ADMIN_LIST_SESSIONS)
                    if len(sessions["items"]) >= 6:
                        break
                    assert time.monotonic() < deadline, "Desktop did not open a TCP connection"
                    time.sleep(0.15)
            finally:
                desktop.terminate()

    with running_server(directory, env, port), ExitStack() as clients:
        staff, resident, manager = [Peer(clients, port) for _ in range(3)]
        staff.login("nhanvien01")
        resident.login("cudan_b202")
        manager.login("quanly01")
        checkout = staff.call(Actions.GATE_OUT_CHECK, bien_so=plate)
        assert checkout["anh_cong_vao_base64"] and checkout["so_tien_phai_thu"] > 0
        staff.call(Actions.GATE_OUT_CONFIRM, bien_so=plate, gate_out_image_base64=image)
        staff.call(Actions.SHIFT_GET_REVENUE)
        car = resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="777.88")["vehicles"][0]
        assert car["ma_vi_tri_co_dinh"] == "B1-03"
        assert resident.call(Actions.VEHICLE_GET_CAVET, ma_phuong_tien=car["ma_phuong_tien"])["image_base64"]
        manager.call(Actions.HR_DEACTIVATE_RESIDENT, ma_cu_dan=car["ma_cu_dan"], ly_do_khoa="Diễn tập")
        event = recv_frame(resident.sock)
        assert event["event"] == PushEvents.SESSION_REVOKED
        manager.call(Actions.HR_ACTIVATE_RESIDENT, ma_cu_dan=car["ma_cu_dan"])
        Peer(clients, port).login("cudan_b202")
