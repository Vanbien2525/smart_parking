"""Real TCP processes using a disposable PostgreSQL database and an isolated storage tree."""

import base64
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import time
import uuid
from datetime import datetime, time as clock_time, timedelta
from decimal import Decimal
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

import psycopg
import pytest
from psycopg import sql
from psycopg.types.json import Jsonb

from modules.auth_infra_billing.database.db import build_conninfo
from modules.auth_infra_billing.database.staff_schedule import work_now
from modules.core_network.server.services.file_logger import FileLogger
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


def test_six_workflows_over_tcp(tmp_path, subtests):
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
                schema = (ddl / "schema.sql").read_text(encoding="utf-8-sig")
                # Kiểm tra Server tự bổ sung cột khi nâng cấp cơ sở dữ liệu cũ.
                legacy_schema = (schema.replace("    anh_dai_dien TEXT,\n", "")
                                 .replace("    ly_do_hoat_dong_lai VARCHAR(255),\n", "")
                                 .replace("    chuc_vu VARCHAR(30) NOT NULL,\n    dia_chi VARCHAR(255),\n",
                                          "    chuc_vu VARCHAR(30) NOT NULL,\n")
                                 .replace("    da_xoa BOOLEAN NOT NULL DEFAULT FALSE,\n", "")
                                 .replace("    ho_so_truoc_dang_ky JSONB,\n", "")
                                 .replace("    don_gia_da_ap_dung JSONB,\n", "")
                                 .replace("'ngung_dang_ky', 'hoat_dong_lai'", "'ngung_dang_ky'")
                                 .replace("'cho_duyet', 'da_duyet', 'tu_choi', 'da_huy'",
                                          "'cho_duyet', 'da_duyet', 'tu_choi'", 1))
                db.execute(legacy_schema)
                db.execute((ddl / "seed_data.sql").read_text(encoding="utf-8-sig"))
            run_workflows(tmp_path, env, port, subtests)
        finally:
            maintenance.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(identifier))


def check_desktop_lookup(port, directory):
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QApplication, QFileDialog
    from modules.auth_infra_billing.client.views.login_dialog import LoginDialog
    from modules.core_network.client.network.socket_client import SocketClient
    from modules.vehicle_slots.client.views.vehicle_lookup_view import VehicleLookupView
    from modules.vehicle_slots.client.views.vehicle_view import VehicleRequestDialog

    app = QApplication.instance() or QApplication([])
    client = SocketClient(host="127.0.0.1", port=port)
    try:
        login = LoginDialog(socket_client=client)
        assert not client.is_connected()
        login.txt_username.setText("cudan_a101")
        login.txt_password.setText("sai-mat-khau")
        login.btn_login.click()
        assert not login.login_result and not client.is_connected()
        login.txt_password.setText("123456")
        login.btn_login.click()
        assert login.login_result
        assert login.login_result["user"]["so_cho_oto_mac_dinh"] is not None
        assert login.login_result["user"]["so_cho_oto_mua_them"] is not None
        options = client.call(Actions.VEHICLE_RESIDENT_LIST, {"slot_options": True})
        assert options["ok"]
        dialog = VehicleRequestDialog(options=options["data"])
        assert [dialog.garage.itemText(i) for i in range(dialog.garage.count())] == ["Hầm A", "Hầm B", "Hầm C"]
        assert dialog.garage.currentIndex() == -1
        assert not dialog.slots.isEnabled() and dialog.slots.count() == 0
        dialog.garage.setCurrentIndex(dialog.garage.findData("OTO_A"))
        assert [dialog.slots.itemText(i) for i in range(dialog.slots.count())] == [f"A-{n:02d}" for n in range(1, 11)]
        dialog.slots.setCurrentIndex(0)
        dialog.garage.setCurrentIndex(dialog.garage.findData("OTO_B"))
        assert [dialog.slots.itemText(i) for i in range(dialog.slots.count())] == [f"B-{n:02d}" for n in range(2, 11)]
        assert dialog.slots.currentData() is None
        dialog.garage.setCurrentIndex(dialog.garage.findData("OTO_C"))
        assert dialog.slots.itemText(0) == "C-01"
        assert dialog.slots.itemText(9) == "C-10"
        dialog.cbo_type.setCurrentIndex(dialog.cbo_type.findData("XE_MAY"))
        assert dialog.garage.isHidden()
        assert [dialog.slots.itemText(i) for i in range(dialog.slots.count())] == ["Khu A", "Khu B", "Khu C"]
        dialog.options["XE_MAY"][0]["assignable"] = False
        dialog._fill_slots()
        assert dialog.slots.itemText(0) == "Khu A (đã đầy)"
        assert not dialog.slots.model().item(0).isEnabled()
        assert dialog.slots.currentText() == "Khu B"
        dialog.close()
        car = {"ma_loai_xe": "O_TO", "ma_vi_tri_co_dinh": "B-01", "ma_khu_vuc_phan_cong": "OTO_B"}
        edit_dialog = VehicleRequestDialog(vehicle=car, options=options["data"])
        assert edit_dialog.garage.currentData() == "OTO_B"
        assert edit_dialog.slots.currentData() == "B-01"
        edit_dialog.close()
        from client.composition import create_main_window
        from modules.auth_infra_billing.client.views.bills_payment_view import due_date

        window = create_main_window(login.login_result, client)
        window.load_initial_data()
        overview = window.get_page("resident_overview")
        assert window.stack.currentWidget() is overview
        assert len(overview.vehicles) >= 2 and overview.invoices
        assert due_date({"ky_thu_thang_nam": "12/2026"}) == "05/01/2027"
        overview.query.setText("Toyota")
        assert overview.results.count() >= 1 and "51H" in overview.results.item(0).text()
        overview.cards["3.1_profile"].click()
        profile = window.get_page("3.1_profile")
        assert window.stack.currentWidget() is profile
        picture = QImage(40, 40, QImage.Format.Format_RGB32)
        picture.fill(QColor("#005599"))
        avatar_path = directory / "profile-test.png"
        assert picture.save(str(avatar_path))
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(avatar_path), "")):
            profile.avatar.click()
        selected = profile.pending_avatar
        assert selected
        profile.btn_save_profile.click()
        assert profile.pending_avatar is None and profile._profile["anh_dai_dien"] == selected
        profile.refresh_data()
        assert profile._profile["anh_dai_dien"] == selected
        assert profile.avatar.iconSize().width() == 64
        window.select_page("resident_overview")
        assert not overview.profile_image.pixmap().isNull()
        assert overview.profile["anh_dai_dien"] == profile._profile["anh_dai_dien"]
        window.close()
        lookup = VehicleLookupView(socket_client=client)
        lookup.refresh_data()
        assert {car["bien_so_xe"] for car in lookup._vehicles} == {"51H-888.99", "59A1-123.45"}
        assert all(f"{letter}-{n:02d}" in lookup.scene_3d.targets for letter in "ABC" for n in range(1, 11))
        assert "KHU_C_XE_MAY" in lookup.scene_3d.targets and lookup.map_warning.isHidden()
        complete_map = client.call(Actions.VEHICLE_RESIDENT_LOOKUP, {"keyword": "NO-MATCH"})["data"]
        assert not complete_map["vehicles"]
        assert {"OTO_A", "OTO_B", "OTO_C", "KHU_C_XE_MAY"} <= complete_map["zone_info"].keys()
        client.disconnect()
        lookup.refresh_data()
        lookup.close()
        login.close()
        app.processEvents()
    finally:
        client.disconnect()


def run_workflows(directory, env, port, subtests):
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication, QDialog, QLabel, QToolButton

    _app = QApplication.instance() or QApplication([])
    plate = "30A-999.88"

    def gate_photo(color):
        sample = QImage(24, 16, QImage.Format.Format_RGB32)
        sample.fill(color)
        buffer = QBuffer()
        assert buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        assert sample.save(buffer, "PNG")
        return bytes(buffer.data().toBase64()).decode("ascii")

    image, exit_image = gate_photo(0xFF295270), gate_photo(0xFF725029)
    with running_server(directory, env, port), ExitStack() as clients:
        check_desktop_lookup(port, directory)
        manager, staff, resident, other, admin = [Peer(clients, port) for _ in range(5)]
        for peer, username in zip((manager, resident, other, admin),
                                  ("quanly01", "cudan_b202", "cudan_a101", "admin01")):
            peer.login(username)
        staff_id = manager.call(Actions.HR_LIST_STAFF, keyword="nhanvien01")["items"][0]["ma_nhan_vien"]
        tomorrow = work_now().date() + timedelta(days=1)
        assert manager.call(Actions.SHIFT_SAVE_SCHEDULE, ma_nhan_vien=staff_id,
                            ngay_tu=str(tomorrow), ngay_den=str(tomorrow),
                            gio_bat_dau="22:00", gio_ket_thuc="06:00")["total"] == 1
        denied = staff.request(Actions.AUTH_LOGIN, ten_dang_nhap="nhanvien01", mat_khau="123456")
        assert not denied["ok"] and "ca đã xếp" in denied["error"]
        future_shift, = manager.call(Actions.SHIFT_LIST_SCHEDULE, thang=tomorrow.strftime("%Y-%m"),
                                     ma_nhan_vien=staff_id)["items"]
        assert future_shift["gio_ket_thuc"].startswith(str(tomorrow + timedelta(days=1)))
        assert manager.call(Actions.SHIFT_DELETE_SCHEDULE, ma_nhan_vien=staff_id,
                            ma_lich_ca=future_shift["ma_lich_ca"])["deleted"]
        now = work_now()
        start, end = now - timedelta(minutes=10), now + timedelta(hours=2)
        schedule = dict(ma_nhan_vien=staff_id, ngay_tu=str(start.date()), ngay_den=str(start.date()),
                        gio_bat_dau=start.strftime("%H:%M"), gio_ket_thuc=end.strftime("%H:%M"))
        assert manager.call(Actions.SHIFT_SAVE_SCHEDULE, **schedule)["total"] == 1
        assert not manager.request(Actions.SHIFT_SAVE_SCHEDULE, **schedule)["ok"]
        staff.login("nhanvien01")
        assert staff.request(Actions.SHIFT_SAVE_SCHEDULE, **schedule)["error_code"] == "FORBIDDEN"
        plans = staff.call(Actions.SHIFT_LIST_SCHEDULE, thang=start.strftime("%Y-%m"))["items"]
        plan = next(item for item in plans if item["ma_nhan_vien"] == staff_id)
        assert plan["trang_thai_ca"] == "dang_mo" and plan["so_dien_thoai"]
        assert not manager.request(Actions.SHIFT_DELETE_SCHEDULE, ma_nhan_vien=staff_id,
                                   ma_lich_ca=plan["ma_lich_ca"])["ok"]
        assert admin.request(Actions.VEHICLE_APPROVE_REQUEST)["error_code"] == "ADMIN_READ_ONLY"
        original = other.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="51H")["vehicles"]
        assert original and original[0]["bien_so_xe"] == "51H-888.99"
        assert not resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="51H")["vehicles"]

        draft = manager.call(Actions.NOTIFY_SAVE_DRAFT, tieu_de="Diễn tập", noi_dung="Kiểm tra cảnh báo",
                             loai_thong_bao="khan_cap", muc_do="khan_cap", nhom_nguoi_nhan="tat_ca")
        notice = manager.call(Actions.NOTIFY_PUBLISH, draft_id=draft["draft_id"])
        assert staff.login("nhanvien01")["unread_notifications"] >= 1
        staff.call(Actions.NOTIFY_ACK_EMERGENCY, ma_thong_bao=notice["thong_bao"]["ma_thong_bao"])
        assert any(event["event"] == PushEvents.EMERGENCY_ALERT for event in staff.events)
        quick_notice = check_quick_notice(port, manager, resident, staff, admin)
        FileLogger(directory / "storage" / "logs").log_error(
            "Lỗi kiểm thử Tổng quan hệ thống", nguon="integration", ma_loi="TEST_OVERVIEW",
        )
        live = open_live_windows(clients, port)
        check_admin_system_overview(live["admin"], admin, manager)
        check_admin_personal_menu(live["admin"], admin, clients, port)
        check_admin_accounts(live["admin"], admin, resident, staff, manager)
        check_notice_views(live, manager, staff, resident, other, admin, quick_notice, subtests)
        approval = live["manager"].get_page("1.4_slots")
        live["admin"].select_page("4.10_requests_ro")
        admin_approval = live["admin"].get_page("4.10_requests_ro")
        resident_fleet = live["resident"].get_page("3.2_my_vehicles")
        lookup = live["staff"].get_page("2.5_lookup")
        staff_avatar, staff_address = check_staff_profile(live["staff"], staff, directory)
        manager_avatar, manager_address = check_manager_profile(live["manager"], manager, directory)
        check_staff_details(live["manager"], live["admin"], manager, staff, admin, staff_avatar, staff_address)
        check_shift_schedule_sync(live, manager, staff, admin, resident, staff_id, env["DB_NAME"])
        check_live_profile_sessions(live, resident, staff, manager, admin, subtests)
        check_resident_account_sync(live, manager, staff, admin, other, clients, port)
        live["staff"].select_page("2.5_lookup")
        with psycopg.connect(build_conninfo(), dbname=env["DB_NAME"]) as db:
            db.execute("UPDATE vi_tri_do SET nhom_vi_tri = 'vi_tri_vang_lai' WHERE ma_vi_tri IN ('B-03', 'C-03')")

        request = resident.call(Actions.VEHICLE_SUBMIT_REQUEST, loai_yeu_cau="dang_ky_moi", ma_loai_xe="O_TO",
                                bien_so_xe="51H-777.88", ten_hang_dong_xe="MVC", mau_xe="Đen",
                                cavet_image_base64=image)
        request_id = request["request"]["ma_yeu_cau_xe"]
        wait_for_live_update(lambda: all(
            any(row["ma_yeu_cau_xe"] == request_id for row in page._vehicle_reqs)
            for page in (approval, admin_approval)
        ))
        pending = manager.call(Actions.DASHBOARD_SUMMARY)["pending_requests"]["items"]
        assert all(row["trang_thai_duyet"] == "cho_duyet" for row in pending)
        assert any(row["nhom_yeu_cau"] == "dang_ky_xe" and row["ma_yeu_cau"] == request_id for row in pending)
        manager.call(Actions.VEHICLE_APPROVE_REQUEST, ma_yeu_cau_xe=request["request"]["ma_yeu_cau_xe"],
                     ma_vi_tri_co_dinh="B-03")
        wait_for_live_update(lambda: any(
            row["bien_so_xe"] == "51H-777.88" and row["trang_thai_xe"] == "dang_hoat_dong"
            for row in resident_fleet._vehicles
        ))
        wait_for_live_update(lambda: any(row["ma_yeu_cau_xe"] == request_id and row["trang_thai_duyet"] == "da_duyet"
                                         for row in approval._vehicle_reqs))
        wait_for_live_update(lambda: any(row["ma_yeu_cau_xe"] == request_id and row["trang_thai_duyet"] == "da_duyet"
                                         for row in admin_approval._vehicle_reqs))
        other.call(Actions.PING)
        overview = manager.call(Actions.DASHBOARD_SUMMARY)
        assert not any(row["nhom_yeu_cau"] == "dang_ky_xe" and row["ma_yeu_cau"] == request_id
                       for row in overview["pending_requests"]["items"])
        capacity = overview["parking_capacity"]["operational"]
        assert capacity["capacity"] == 390
        assert sum(capacity[key] for key in ("occupied", "free", "assigned", "stopped")) == 390
        assert {zone["code"] for zone in capacity["zones"]} == {
            "OTO_A", "OTO_B", "OTO_C", "KHU_A", "KHU_B_XE_MAY", "KHU_C_XE_MAY",
        }
        assert not any(frame["event"] == PushEvents.DATA_CHANGED and frame["data"].get("message")
                       for frame in other.events)
        first_car = resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="777.88")["vehicles"][0]
        assert first_car["ma_vi_tri_co_dinh"] == "B-03"
        duplicate = resident.request(Actions.VEHICLE_SUBMIT_REQUEST, ma_loai_xe="O_TO",
                                     bien_so_xe="51H-777.88", ten_hang_dong_xe="MVC", cavet_image_base64=image)
        assert not duplicate["ok"] and "Mua thêm ô đỗ" in duplicate["error"]
        assert "chờ duyệt" not in duplicate["error"]
        previous_quota = resident.call(Actions.VEHICLE_RESIDENT_LIST)["quota"]["so_cho_oto_mua_them"]
        assert not resident.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True, moving=True)["O_TO"]
        choices = resident.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True)
        assert "B-04" in {r["code"] for r in choices["O_TO"]}
        purchase = resident.call(Actions.SLOT_REQUEST_SUBMIT, ma_vi_tri="B-04", ly_do_mua_them="Thêm ô cho căn hộ")
        purchase_id = purchase["request"]["ma_yeu_cau_cho"]
        wait_for_live_update(lambda: any(row.get("ma_yeu_cau_cho") == purchase_id for row in admin_approval._requests))
        index = next(i for i, row in enumerate(admin_approval._requests) if row.get("ma_yeu_cau_cho") == purchase_id)
        admin_approval.tbl_vehicle_reqs.cellClicked.emit(index, 0)
        detail = admin_approval.request_dialog
        assert detail is not None and detail.isVisible() and detail.read_only
        assert "Thêm ô cho căn hộ" in {label.text() for label in detail.findChildren(QLabel)}
        assert not hasattr(detail, "btn_approve") and not hasattr(detail, "btn_reject")
        detail.reject()
        assert admin.request(Actions.SLOT_REQUEST_APPROVE, ma_yeu_cau_cho=purchase_id, ma_vi_tri="B-04")["error_code"] == "ADMIN_READ_ONLY"
        pending = manager.call(Actions.DASHBOARD_SUMMARY)["pending_requests"]["items"]
        assert any(row["nhom_yeu_cau"] == "mua_them_cho" and row["ma_yeu_cau"] == purchase_id
                   and row["trang_thai_duyet"] == "cho_duyet" for row in pending)
        response = staff.request(Actions.GATE_IN_CONFIRM, bien_so="30A-989.02", ma_loai_xe="O_TO",
                                 ma_vi_tri="B-04", gate_image_base64=image)
        assert not response["ok"] and "giữ chỗ" in response["error"]
        wait_for_live_update(lambda: any(row["ma_yeu_cau_cho"] == purchase_id for row in approval._extra_reqs))
        assert resident.call(Actions.VEHICLE_RESIDENT_LIST)["extra_slot_requests"][0]["trang_thai_duyet"] == "cho_duyet"
        assert not other.request(Actions.SLOT_REQUEST_SUBMIT, ma_vi_tri="B-04", ly_do_mua_them="Ô đang giữ")["ok"]
        assert not manager.request(Actions.SLOT_REQUEST_APPROVE, ma_yeu_cau_cho=purchase_id, ma_vi_tri="B-06")["ok"]
        detail = open_approval_request(approval, "ma_yeu_cau_cho", purchase_id)
        assert detail.windowTitle() == "Mua chỗ đỗ"
        assert {"B-04", "Thêm ô cho căn hộ"} <= {label.text() for label in detail.findChildren(QLabel)}
        assert detail.btn_approve.isEnabled() and detail.reason_panel.isHidden()
        with patch("modules.vehicle_slots.client.controllers.vehicle_approval.SlotPickerDialog") as picker:
            picker.return_value.exec.return_value = QDialog.DialogCode.Accepted
            picker.return_value.selected_slot_code.return_value = "B-04"
            detail.btn_approve.click()
        pending = manager.call(Actions.DASHBOARD_SUMMARY)["pending_requests"]["items"]
        assert not any(row["nhom_yeu_cau"] == "mua_them_cho" and row["ma_yeu_cau"] == purchase_id for row in pending)
        wait_for_live_update(lambda: any(slot["ma_vi_tri"] == "B-04" for slot in resident_fleet._unassigned_car_slots))
        assert resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="777.88")["vehicles"][0]["ma_vi_tri_co_dinh"] == "B-03"
        edit_options = resident.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True, moving=True)["O_TO"]
        assert [r["code"] for r in edit_options] == ["B-04"]
        assert not resident.request(Actions.VEHICLE_SUBMIT_REQUEST, loai_yeu_cau="chinh_sua_thong_tin",
                                    ma_phuong_tien=first_car["ma_phuong_tien"], cho_dang_ky="B-05")["ok"]
        choices = resident.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True)
        assert next(r for r in choices["O_TO"] if r["code"] == "B-04")["prepaid"]
        assert "B-04" not in {r["code"] for r in resident.call(
            Actions.VEHICLE_RESIDENT_LIST, slot_options=True, buying=True,
        )["O_TO"]}
        combined = dict(ma_loai_xe="O_TO", bien_so_xe="51H-555.88", ten_hang_dong_xe="Toyota",
                        mau_xe="Đen", ghi_chu="Xe gia đình", cho_dang_ky="B-04",
                        anh_xe_base64=image, cavet_image_base64=image, anh_cavet_bo_sung=[image])
        registered = resident.call(Actions.VEHICLE_SUBMIT_REQUEST, **combined)
        vid = registered["vehicle"]["ma_phuong_tien"]
        registration_id = registered["request"]["ma_yeu_cau_xe"]
        detail = open_approval_request(approval, "ma_yeu_cau_xe", registration_id)
        assert detail.windowTitle() == "Đăng ký xe"
        assert {"51H-555.88", "Toyota", "Đen", "Xe gia đình", "B-04"} <= {
            label.text() for label in detail.findChildren(QLabel)
        }
        assert {"Ảnh xe", "Ảnh cà-vẹt 1", "Ảnh cà-vẹt 2"} == {
            button.text() for button in detail.findChildren(QToolButton) if not button.icon().isNull()
        }
        detail.reject()
        assert "B-04" not in {r["code"] for r in other.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True)["O_TO"]}
        assert not other.request(Actions.VEHICLE_SUBMIT_REQUEST, **dict(combined, bien_so_xe="51H-555.89"))["ok"]
        manager.call(Actions.VEHICLE_APPROVE_REQUEST, ma_yeu_cau_xe=registered["request"]["ma_yeu_cau_xe"])
        fleet = resident.call(Actions.VEHICLE_RESIDENT_LIST)
        car = next(v for v in fleet["vehicles"] if v["ma_phuong_tien"] == vid)
        assert fleet["quota"]["so_cho_oto_mua_them"] == previous_quota + 1
        assert car["ma_vi_tri_co_dinh"] == "B-04"
        media = car["ho_so_xe"]
        assert media["ghi_chu"] == "Xe gia đình"
        gate_check = staff.call(Actions.GATE_IN_CHECK, bien_so=car["bien_so_xe"])
        assert gate_check["anh_xe_base64"] == image
        assert gate_check["chu_xe"]["ho_ten"]
        assert gate_check["chu_xe"]["ma_can_ho"]
        assert "duong_dan_cavet" not in gate_check
        for path in [media["anh_xe"], car["duong_dan_cavet"], *media["anh_cavet_bo_sung"]]:
            assert resident.call(Actions.VEHICLE_GET_CAVET, ma_phuong_tien=vid, duong_dan_cavet=path)["image_base64"] == image
            assert not other.request(Actions.VEHICLE_GET_CAVET, ma_phuong_tien=vid, duong_dan_cavet=path)["ok"]
        assert not resident.request(Actions.VEHICLE_SUBMIT_REQUEST, loai_yeu_cau="chinh_sua_thong_tin",
                                    ma_phuong_tien=first_car["ma_phuong_tien"], cho_dang_ky="B-04")["ok"]
        purchase = resident.call(Actions.SLOT_REQUEST_SUBMIT, ma_vi_tri="B-05", ly_do_mua_them="Ô dự phòng")
        manager.call(Actions.SLOT_REQUEST_APPROVE, ma_yeu_cau_cho=purchase["request"]["ma_yeu_cau_cho"], ma_vi_tri="B-05")
        change = resident.call(Actions.VEHICLE_SUBMIT_REQUEST, loai_yeu_cau="chinh_sua_thong_tin",
                               ma_phuong_tien=vid, cho_dang_ky="B-05", ghi_chu="Đổi chỗ", mau_xe="Trắng")
        edit_id = change["request"]["ma_yeu_cau_xe"]
        detail = open_approval_request(approval, "ma_yeu_cau_xe", edit_id)
        original_and_edited = {"Thông tin gốc", "Sau chỉnh sửa", "51H-555.88", "Đen", "Trắng", "B-04", "B-05",
                               "Xe gia đình", "Đổi chỗ"}
        assert original_and_edited <= {label.text() for label in detail.findChildren(QLabel)}
        detail.btn_reject.click()
        assert not detail.reason_panel.isHidden() and not detail.reject_reason.text()
        detail.btn_approve.click()
        detail = open_approval_request(approval, "ma_yeu_cau_xe", edit_id)
        assert original_and_edited <= {label.text() for label in detail.findChildren(QLabel)}
        assert not hasattr(detail, "btn_approve")
        detail.reject()
        free = {r["code"] for r in other.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True)["O_TO"]}
        assert not {"B-04", "B-05"} & free
        owned = resident.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True, moving=True)["O_TO"]
        assert [r["code"] for r in owned] == ["B-04"]
        moved = resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="555.88")["vehicles"][0]
        assert moved["ma_vi_tri_co_dinh"] == "B-05"
        check_vehicle_lifecycle(resident, other, manager, moved, image, approval)
        relative_images = [f"storage/uploads/cavet/review-{name}.png" for name in ("xe", "cavet", "cavet-bo-sung")]
        for filename in relative_images:
            (directory / filename).write_bytes(base64.b64decode(image))
        with psycopg.connect(build_conninfo(), dbname=env["DB_NAME"]) as db:
            db.execute("UPDATE phuong_tien SET ho_so_xe=%s, duong_dan_cavet=%s WHERE bien_so_xe = '51H-888.99'",
                       (Jsonb({"anh_xe": relative_images[0], "anh_cavet_bo_sung": [relative_images[2]]}), relative_images[1]))
            db.execute("""
                INSERT INTO khu_vuc (ma_khu_vuc, ten_khu_vuc, ma_loai_xe, tong_so_cho, trang_thai_khu_vuc)
                VALUES ('HAM_B1', 'Hầm B1 cũ', 'O_TO', 12, 'ngung_su_dung'),
                       ('KHU_C', 'Khu C ô tô cũ', 'O_TO', 8, 'ngung_su_dung')
            """)
            db.execute("""
                INSERT INTO vi_tri_do (ma_vi_tri, ma_khu_vuc, ten_vi_tri, nhom_vi_tri, trang_thai_vi_tri)
                VALUES ('B1-01', 'HAM_B1', 'Ô B1-01', 'vi_tri_thuong', 'ngung_su_dung')
            """)
            db.execute("UPDATE vi_tri_do SET trang_thai_vi_tri = 'ngung_su_dung' WHERE ma_vi_tri = 'C-10'")
        monitor = check_monitor_allocation(live["manager"], resident, resident_fleet, manager, staff, admin, image, "B-04")
        staff.call(Actions.GATE_IN_CHECK, bien_so=plate)
        staff.call(Actions.GATE_IN_CONFIRM, bien_so=plate, ma_loai_xe="O_TO", gate_image_base64=image)
        guest_slots = manager.call(Actions.INFRA_LIST_SLOTS, include_vehicle=True, keyword="30a99988")["items"]
        guest_slot, = guest_slots
        assert guest_slot["vehicle"]["bien_so_xe"] == plate
        assert guest_slot["vehicle"]["loai_khach"] == "vang_lai" and guest_slot["vehicle"]["thoi_gian_vao"]
        assert "so_dien_thoai" not in guest_slot["vehicle"]
        wait_for_live_update(lambda: any(row.get("bien_so_xe") == plate
                                         for row in monitor._overview_data.get("active_parkings", [])))
        wait_for_live_update(lambda: any(
            lookup.tbl_vehicles.item(row, 0).text() == plate for row in range(lookup.tbl_vehicles.rowCount())
        ))
        assert not staff.request(Actions.GATE_IN_CHECK, bien_so=plate)["ok"]

        moto_options = resident.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True)["XE_MAY"]
        assert any(zone["code"] == "KHU_A" for zone in moto_options)
        motorcycle = resident.call(Actions.VEHICLE_SUBMIT_REQUEST, ma_loai_xe="XE_MAY", bien_so_xe="59A1-765.43",
                                   cho_dang_ky="KHU_A", ten_hang_dong_xe="Honda", anh_xe_base64=image,
                                   cavet_image_base64=image)
        manager.call(Actions.VEHICLE_APPROVE_REQUEST, ma_yeu_cau_xe=motorcycle["request"]["ma_yeu_cau_xe"])
        moto = resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="765.43")["vehicles"][0]
        assert moto["ma_khu_vuc_phan_cong"] == "KHU_A" and moto["ma_vi_tri_co_dinh"] is None
        options = resident.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True)["XE_MAY"]
        assert next(zone for zone in options if zone["code"] == "KHU_A")["assignable"]
        with psycopg.connect(build_conninfo(), dbname=env["DB_NAME"]) as db:
            db.execute("UPDATE khu_vuc SET tong_so_cho=2 WHERE ma_khu_vuc='KHU_A'")
        options = resident.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True)["XE_MAY"]
        assert [zone["label"] for zone in options] == ["Khu A", "Khu B", "Khu C"]
        assert not options[0]["assignable"]
        assert not resident.request(Actions.VEHICLE_SUBMIT_REQUEST, ma_loai_xe="XE_MAY", bien_so_xe="59A1-765.44",
                                    cho_dang_ky="KHU_A", ten_hang_dong_xe="Honda", cavet_image_base64=image)["ok"]
        manager.call(Actions.BILLING_GENERATE_MONTHLY)
        resident_window = live["resident"]
        resident_window.select_page("3.5_bills")
        bills = resident_window.get_page("3.5_bills")
        invoice = resident.call(Actions.BILLING_MY_INVOICES)["items"][0]["ma_hoa_don"]
        expired_qr = resident.call(Actions.BILLING_CREATE_QR_PAYMENT, ma_hoa_don=invoice)
        failed_payment = resident.call(Actions.BILLING_COMPLETE_QR_PAYMENT, ma_hoa_don=invoice,
                                       ma_giao_dich=expired_qr["ma_giao_dich"], ket_qua="loi_qua_han")
        assert not failed_payment["success"]
        payment = resident.call(Actions.BILLING_CREATE_QR_PAYMENT, ma_hoa_don=invoice)
        assert not resident.request(Actions.BILLING_GET_RECEIPT, ma_giao_dich=payment["ma_giao_dich"])["ok"]
        paid = resident.call(Actions.BILLING_COMPLETE_QR_PAYMENT, ma_hoa_don=invoice,
                          ma_giao_dich=payment["ma_giao_dich"], ket_qua="thanh_cong")
        assert paid["success"]
        transaction = paid["transaction"]
        paid_at = transaction["thoi_gian_giao_dich"].replace(" ", "T")
        revenue = manager.call(Actions.STATS_REVENUE, start_date=paid_at[:10], end_date=paid_at[:10], group_by="hour")
        paid_hour = next(row for row in revenue["series"] if row["period"] == paid_at[:13] + ":00")
        assert paid_hour["doanh_thu_cu_dan"] == float(transaction["so_tien_thanh_toan"])
        wait_for_live_update(lambda: any(row["ma_hoa_don"] == invoice and row["trang_thai_hoa_don"] == "da_thanh_toan"
                                         for row in bills._invoices))
        check_payment_filters_and_export(live, manager, staff, admin, transaction, directory, port)

        check_live_parking_layout(live, manager, staff, resident, admin, image, exit_image)
        check_statistics_audit(live, manager, staff, resident, admin, env["DB_NAME"], staff_id)
        check_pricing_consistency(live["staff"], manager, staff, resident, admin, plate, invoice)
        check_admin_log_workflows(live["admin"], admin, resident, staff, manager, request_id)
        check_session_lifecycle(live["admin"], admin, port)

        desktop_ready = directory / "desktop_ready"
        sessions_before = admin.call(Actions.ADMIN_LIST_SESSIONS, authenticated_only=False)
        desktop_probe = """
from pathlib import Path
from client import main

class ProbeLoginDialog(main.LoginDialog):
    def showEvent(self, event):
        super().showEvent(event)
        Path("desktop_ready").touch()

main.LoginDialog = ProbeLoginDialog
raise SystemExit(main.run_app([]))
"""
        with subprocess.Popen([PYTHON, "-c", desktop_probe], cwd=directory, env=env) as desktop:
            try:
                deadline = time.monotonic() + 20
                while not desktop_ready.exists():
                    assert desktop.poll() is None, "Desktop client exited during startup"
                    assert time.monotonic() < deadline, "Desktop did not open the login window"
                    time.sleep(0.05)
                sessions_after = admin.call(Actions.ADMIN_LIST_SESSIONS, authenticated_only=False)
                assert {row["session_id"] for row in sessions_after["items"]} == {
                    row["session_id"] for row in sessions_before["items"]
                }
            finally:
                desktop.terminate()

    with running_server(directory, env, port), ExitStack() as clients:
        staff, resident, manager, admin = [Peer(clients, port) for _ in range(4)]
        login_result = staff.login("nhanvien01")
        staff_login = login_result["user"]
        assert staff_login["anh_dai_dien"] == staff_avatar
        assert staff_login["dia_chi"] == staff_address
        from client.composition import create_main_window

        reconnect_window = create_main_window(login_result)
        try:
            profile = reconnect_window.get_page("2.1_profile")
            assert profile.avatar.iconSize().width() == 64
            assert profile.txt_dia_chi.text() == staff_address
        finally:
            reconnect_window.close()
        resident.login("cudan_b202")
        manager_login = manager.login("quanly01")
        assert manager_login["user"]["anh_dai_dien"] == manager_avatar
        assert manager_login["user"]["dia_chi"] == manager_address
        manager_reconnect = create_main_window(manager_login)
        try:
            profile = manager_reconnect.get_page("1.2_profile")
            assert profile.avatar.iconSize().width() == 64
            assert profile.txt_dia_chi.text() == manager_address
        finally:
            manager_reconnect.close()
        admin.login("admin01")
        checkout = staff.call(Actions.GATE_OUT_CHECK, bien_so=plate)
        assert checkout["anh_cong_vao_base64"] and checkout["so_tien_phai_thu"] > 0
        exit_record = staff.call(Actions.GATE_OUT_CONFIRM, bien_so=plate, gate_out_image_base64=exit_image,
                                 so_tien_du_kien=checkout["so_tien_phai_thu"])["exit"]
        assert exit_record["tien_thu"] == checkout["so_tien_phai_thu"]
        assert not staff.request(Actions.GATE_OUT_CONFIRM, bien_so=plate)["ok"]
        check_history_views(staff, manager, admin, exit_record, image, exit_image)
        assert not resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword=plate)["vehicles"]

        exit_time = exit_record["thoi_gian_ra"]
        date_range = {"start_date": exit_time[:10], "end_date": exit_time[:10]}
        turn_filters = {**date_range, "include_hourly": True, "ma_khu_vuc": exit_record["ma_khu_vuc"]}
        turns_before = manager.call(Actions.STATS_VEHICLE_TURNS, **turn_filters)
        assert turns_before["hourly_series"][int(exit_time[11:13])]["luot_ra"] >= 1
        customers_before = manager.call(Actions.STATS_RESIDENT_VS_VISITOR, **turn_filters)
        # Giả lập nhật ký thiếu sự kiện ra sau khi sổ giao dịch đã ghi thành công.
        log_path = directory / "storage" / "logs" / f"parking_history_{exit_record['thoi_gian_ra'][:10]}.jsonl"
        lines = log_path.read_text(encoding="utf-8").splitlines()
        remaining = [line for line in lines if not (json.loads(line).get("ma_luot_gui") == exit_record["ma_luot_gui"]
                     and json.loads(line).get("trang_thai") == "da_ra_bai")]
        assert len(remaining) == len(lines) - 1
        log_path.write_text("\n".join(remaining) + "\n", encoding="utf-8")
        check_history_views(staff, manager, admin, exit_record, image, exit_image)
        assert manager.call(Actions.STATS_VEHICLE_TURNS, **turn_filters) == turns_before
        assert manager.call(Actions.STATS_RESIDENT_VS_VISITOR, **turn_filters) == customers_before
        with psycopg.connect(build_conninfo(), dbname=env["DB_NAME"]) as db:
            ledger = db.execute("""
                SELECT ma_ca_lam_viec, ma_nhan_vien, tien_thu
                FROM giao_dich_ra_theo_ca WHERE ma_luot_gui = %s
            """, (exit_record["ma_luot_gui"],)).fetchall()
        assert len(ledger) == 1
        assert ledger[0][:2] == (exit_record["ma_ca_lam_viec"], exit_record["ma_nhan_vien_ra"])
        assert float(ledger[0][2]) == exit_record["tien_thu"]
        revenue = manager.call(Actions.STATS_REVENUE, **date_range, group_by="hour")
        exit_hour = next(row for row in revenue["series"] if row["period"] == exit_time[:13] + ":00")
        assert exit_hour["doanh_thu_vang_lai"] == exit_record["tien_thu"]
        assert revenue["doanh_thu_vang_lai_chua_ro_gio"] == 0
        daily_revenue = manager.call(Actions.STATS_REVENUE, **date_range, group_by="day")
        assert daily_revenue["tong_doanh_thu"] == revenue["tong_doanh_thu"]
        for vehicle_type, fee in (("O_TO", exit_record["tien_thu"]), ("XE_MAY", 0)):
            filtered = manager.call(Actions.STATS_REVENUE, **date_range, ma_khu_vuc=exit_record["ma_khu_vuc"],
                                    ma_loai_xe=vehicle_type)
            assert filtered["doanh_thu_vang_lai"] == fee
            assert filtered["doanh_thu_cu_dan"] == daily_revenue["doanh_thu_cu_dan"]
        current = staff.call(Actions.SHIFT_GET_REVENUE)
        shift_id = current["current_shift"]["ma_ca_lam_viec"]
        assert current["kpi"]["tong_doanh_thu"] == current["kpi"]["doanh_thu_tien_mat"] == exit_record["tien_thu"]
        assert current["kpi"]["doanh_thu_qr"] == 0
        closed = staff.call(Actions.SHIFT_CLOSE, ma_ca_lam_viec=shift_id, ghi_chu="Đã bàn giao ca")
        assert closed["kpi"]["so_luot_thu_phi"] == 1
        denied = Peer(clients, port).request(Actions.AUTH_LOGIN, ten_dang_nhap="nhanvien01", mat_khau="123456")
        assert not denied["ok"] and "ca đã chốt" in denied["error"].lower()
        history = manager.call(Actions.SHIFT_LIST_SCHEDULE, thang=work_now().strftime("%Y-%m"))["items"]
        assert next(item for item in history if item["ma_ca_lam_viec"] == shift_id)["trang_thai_ca"] == "da_dong"
        detail = manager.call(Actions.SHIFT_GET_REVENUE, ma_ca_lam_viec=shift_id)
        assert not detail["current_shift"]
        assert detail["selected_shift"]["ghi_chu_ban_giao"] == "Đã bàn giao ca"
        assert detail["kpi"] == closed["kpi"] and len(detail["transactions"]) == 1
        car = resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="777.88")["vehicles"][0]
        assert car["ma_vi_tri_co_dinh"] == "B-03"
        assert resident.call(Actions.VEHICLE_GET_CAVET, ma_phuong_tien=car["ma_phuong_tien"])["image_base64"]
        manager.call(Actions.HR_DEACTIVATE_RESIDENT, ma_cu_dan=car["ma_cu_dan"], ly_do_khoa="Diễn tập")
        event = recv_frame(resident.sock)
        assert event["event"] == PushEvents.SESSION_REVOKED
        manager.call(Actions.HR_ACTIVATE_RESIDENT, ma_cu_dan=car["ma_cu_dan"])
        Peer(clients, port).login("cudan_b202")
        check_resident_details(port, manager, staff, admin)
        check_apartment_parking_sync(manager, clients, port, image)


def check_apartment_parking_sync(manager, clients, port, image):
    from client.composition import create_main_window
    from modules.core_network.client.network.socket_client import SocketClient

    for index in (1, 2):
        manager.call(Actions.HR_CREATE_RESIDENT, ten_dang_nhap=f"cudan_sync_0{index}",
                     ho_ten=f"Cư dân đồng bộ {index}", so_cccd=f"09990111100{index}",
                     so_dien_thoai=f"090919191{index}", email=f"audit-apartment-{index}@example.test",
                     ma_can_ho="C9-09", mat_khau_ban_dau="123456")
    owner = Peer(clients, port)
    owner.login("cudan_sync_01")
    client = SocketClient("127.0.0.1", port)
    assert client.connect_to_server()
    clients.callback(client.disconnect)
    login = client.call(Actions.AUTH_LOGIN, {"ten_dang_nhap": "cudan_sync_02", "mat_khau": "123456"})
    assert login["ok"]
    window = create_main_window(login["data"], client)
    clients.callback(window.close)
    window.show()
    window.select_page("3.2_my_vehicles")
    window.load_initial_data()
    vehicles = window.get_page("3.2_my_vehicles")
    assert vehicles.counts[2].lbl_value.text() == "0"
    assert not vehicles._vehicles
    events = []
    window.notification_pushed.connect(lambda event, data: events.append((event, data)))

    slot = owner.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True)["O_TO"][0]["code"]
    new_car = owner.call(Actions.VEHICLE_SUBMIT_REQUEST, ma_loai_xe="O_TO", bien_so_xe="51H-998.76",
                         ten_hang_dong_xe="Xe đồng bộ căn hộ", cho_dang_ky=slot, cavet_image_base64=image)
    manager.call(Actions.VEHICLE_APPROVE_REQUEST, ma_yeu_cau_xe=new_car["request"]["ma_yeu_cau_xe"])
    wait_for_live_update(lambda: vehicles.counts[2].lbl_value.text() == "1")
    assert not vehicles._vehicles and not vehicles._requests
    assert not any(event == PushEvents.DATA_CHANGED and data.get("message") for event, data in events)

    stopped = owner.call(Actions.VEHICLE_SUBMIT_REQUEST, loai_yeu_cau="ngung_dang_ky",
                         ma_phuong_tien=new_car["vehicle"]["ma_phuong_tien"])
    manager.call(Actions.VEHICLE_APPROVE_REQUEST, ma_yeu_cau_xe=stopped["request"]["ma_yeu_cau_xe"])
    wait_for_live_update(lambda: vehicles.counts[2].lbl_value.text() == "0")


def check_admin_system_overview(window, admin, manager):
    view = window.get_page("4.5_dashboard_ro")
    assert window.stack.currentWidget() is view
    data = admin.call(Actions.ADMIN_SYSTEM_OVERVIEW)
    assert data["db_connected"] and data["connected_sessions"] >= 4
    assert data["connected_sessions"] == admin.call(Actions.ADMIN_LIST_SESSIONS, authenticated_only=False)["total"]
    assert any(error["ma_loi"] == "TEST_OVERVIEW" for error in data["recent_errors"])
    assert manager.request(Actions.ADMIN_SYSTEM_OVERVIEW)["error_code"] == "FORBIDDEN"
    assert not hasattr(view, "btn_refresh")
    wait_for_live_update(lambda: view.card_sessions.lbl_value.text() == str(data["connected_sessions"]))
    assert view.card_server.lbl_value.text() == "Hoạt động"
    assert view.card_database.lbl_value.text() == "Đã kết nối"
    assert view.card_sessions.lbl_value.text() == str(data["connected_sessions"])
    assert any(view.tbl_errors.item(row, 2).text() == "TEST_OVERVIEW" for row in range(view.tbl_errors.rowCount()))


def check_admin_personal_menu(window, admin, clients, port):
    from PySide6.QtWidgets import QLabel, QPushButton

    window.select_page("4.1_profile")
    profile = window.get_page("4.1_profile")
    assert window.lbl_topbar_title.text() == "Thông tin cá nhân"
    assert profile.lbl_username.text() == "admin01" and profile.txt_email.isReadOnly()
    stored = admin.call(Actions.AUTH_GET_PROFILE)["profile"]
    assert profile.txt_account_id.text() == str(stored["ma_tai_khoan"])
    assert profile.lbl_unit.text() == "Admin" and profile.badge_status.text() == "Hoạt động"
    assert isinstance(profile.avatar, QLabel)
    assert not hasattr(profile, "admin_banner") and not hasattr(profile, "btn_refresh")
    assert [button.text() for button in profile.findChildren(QPushButton)] == ["Cập nhật mật khẩu"]
    assert window.sidebar.layout().itemAt(window.sidebar.layout().count() - 1).widget() is window.btn_logout
    assert admin.request(Actions.AUTH_UPDATE_PROFILE, ho_ten="Kiểm tra quyền")["error_code"] == "ADMIN_READ_ONLY"
    new_password = "AdminChiXemKiemThu123"
    profile.txt_old_pw.setText("sai-mat-khau")
    profile.txt_new_pw.setText(new_password)
    profile.txt_confirm_pw.setText(new_password)
    profile.btn_change_pw.click()
    assert profile.lbl_pw_msg.isVisible() and "không chính xác" in profile.lbl_pw_msg.text()
    for field, text in ((profile.txt_old_pw, "123456"), (profile.txt_new_pw, new_password),
                        (profile.txt_confirm_pw, new_password)):
        field.setText(text)
    profile.txt_confirm_pw.returnPressed.emit()
    assert not profile.txt_new_pw.text() and profile.lbl_pw_msg.text() == "Đổi mật khẩu thành công."
    try:
        probe = Peer(clients, port)
        assert probe.call(Actions.AUTH_LOGIN, ten_dang_nhap="admin01", mat_khau=new_password)["vai_tro"] == "admin"
    finally:
        admin.call(Actions.AUTH_CHANGE_PASSWORD, mat_khau_hien_tai=new_password, mat_khau_moi="123456",
                   xac_nhan_mat_khau="123456")


def check_admin_accounts(window, admin, resident, staff, manager):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLabel, QPushButton

    window.select_page("4.2_accounts")
    view = window.get_page("4.2_accounts")
    table = view.tbl_accounts
    assert view.read_only and table.editTriggers() == table.EditTrigger.NoEditTriggers
    accounts = admin.call(Actions.ADMIN_LIST_ACCOUNTS)["items"]
    assert {row["vai_tro"] for row in accounts} == {"cu_dan", "nhan_vien", "quan_ly", "admin"}
    assert {table.item(row, 0).text() for row in range(table.rowCount())} == {account["ten_dang_nhap"] for account in accounts}
    assert {table.item(row, 2).text() for row in range(table.rowCount())} == {"Cư dân", "Nhân viên", "Quản lý", "Admin"}

    resident_id = next(account["ma_tai_khoan"] for account in accounts if account["vai_tro"] == "cu_dan")
    for peer in (resident, staff, manager):
        assert peer.request(Actions.ADMIN_LIST_ACCOUNTS)["error_code"] == "FORBIDDEN"
        assert peer.request(Actions.ADMIN_ACCESS_MATRIX)["error_code"] == "FORBIDDEN"
        for action in (Actions.ADMIN_GET_ACCOUNT, Actions.ADMIN_ACCOUNT_HISTORY):
            assert peer.request(action, ma_tai_khoan=resident_id)["error_code"] == "FORBIDDEN"

    for action in (Actions.HR_DEACTIVATE_RESIDENT, Actions.HR_ACTIVATE_RESIDENT):
        assert admin.request(action, ma_tai_khoan=resident_id, ly_do_khoa="Kiểm tra phân quyền")["error_code"] == "ADMIN_READ_ONLY"
    assert admin.request(Actions.AUTH_UPDATE_PROFILE, ho_ten="Kiểm tra phân quyền")["error_code"] == "ADMIN_READ_ONLY"
    assert resident.call(Actions.BILLING_MY_INVOICES)["items"] is not None
    assert staff.call(Actions.SHIFT_LIST_SCHEDULE, thang=work_now().strftime("%Y-%m"))["items"] is not None
    assert manager.call(Actions.HR_SEARCH_RESIDENTS)["total"] > 0
    for action in (Actions.GATE_IN_CONFIRM, Actions.GATE_OUT_CONFIRM):
        assert manager.request(action, bien_so="30A-986.21")["error_code"] == "FORBIDDEN"
        assert resident.request(action, bien_so="30A-986.21")["error_code"] == "FORBIDDEN"
        assert admin.request(action, bien_so="30A-986.21")["error_code"] == "ADMIN_READ_ONLY"
    assert "zones" in manager.call(Actions.MONITOR_OVERVIEW_MAP)
    assert "items" in manager.call(Actions.HISTORY_ENTRIES)

    for action in (Actions.BILLING_CREATE_QR_PAYMENT, Actions.BILLING_COMPLETE_QR_PAYMENT, Actions.BILLING_CONFIRM_CASH_PAYMENT):
        assert manager.request(action)["error_code"] == "FORBIDDEN"
        assert admin.request(action)["error_code"] == "ADMIN_READ_ONLY"
    assert staff.request(Actions.BILLING_CREATE_QR_PAYMENT)["error_code"] == "FORBIDDEN"
    assert resident.request(Actions.BILLING_CONFIRM_CASH_PAYMENT)["error_code"] == "FORBIDDEN"
    assert "items" in manager.call(Actions.BILLING_LIST_COLLECTED)

    for role, permission in (
        ("cu_dan", "hóa đơn"), ("nhan_vien", "Kiểm soát xe"), ("quan_ly", "Duyệt yêu cầu"), ("admin", "Chỉ xem"),
    ):
        index = next(index for index, record in enumerate(view._accounts) if record["vai_tro"] == role)
        selected = view._accounts[index]
        item = table.item(index, 0)
        table.scrollToItem(item)
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualItemRect(item).center())
        detail = view.controller._account_detail
        assert detail is not None and detail.isVisible() and detail.read_only
        fields = {label.accessibleName(): label.text() for label in detail.findChildren(QLabel)}
        assert fields["Tài khoản"] == selected["ten_dang_nhap"]
        assert fields["Vai trò"] == table.item(index, 2).text()
        assert fields["Trạng thái"] == table.item(index, 3).text()
        assert permission in fields["Quyền theo vai trò"]
        assert [button.text() for button in detail.findChildren(QPushButton)] == ["Đóng"]
        detail.accept()

    view.cbo_role.setCurrentIndex(view.cbo_role.findData("nhan_vien"))
    assert table.rowCount() and all(table.item(row, 2).text() == "Nhân viên" for row in range(table.rowCount()))
    view.cbo_role.setCurrentIndex(0)
    view.txt_search.setText("admin01")
    view.txt_search.returnPressed.emit()
    assert table.rowCount() == 1 and table.item(0, 0).text() == "admin01" and table.item(0, 2).text() == "Admin"
    view.txt_search.clear()
    view.btn_query.click()
    assert table.rowCount() == len(accounts)

    rights = {row["key"]: row["rights"] for row in admin.call(Actions.ADMIN_ACCESS_MATRIX)["items"]}
    roles = ("cu_dan", "nhan_vien", "quan_ly", "admin")
    for key, levels in {
        "accounts": ("none", "none", "none", "view"),
        "requests": ("none", "none", "approve", "view"),
        "gate": ("none", "operate", "manage", "none"),
        "payments": ("operate", "operate", "view", "view"),
        "pricing": ("view", "view", "manage", "view"),
        "notifications": ("operate", "operate", "manage", "view"),
        "profile": ("operate", "operate", "operate", "view"),
        "password": ("operate", "operate", "operate", "operate"),
    }.items():
        assert rights[key] == dict(zip(roles, levels))
    assert all(row["admin"] in ("none", "view") for key, row in rights.items() if key != "password")

    view.tabs.setCurrentIndex(1)
    matrix = view.tbl_permissions
    assert matrix.isVisible() and matrix.rowCount() == len(rights)
    assert matrix.editTriggers() == matrix.EditTrigger.NoEditTriggers
    assert not view.tabs.currentWidget().findChildren(QPushButton)
    view.tabs.setCurrentIndex(0)


def check_admin_log_workflows(window, admin, resident, staff, manager, request_id):
    from PySide6.QtWidgets import QApplication

    assert not admin.request(Actions.AUTH_CHANGE_PASSWORD, mat_khau_hien_tai="sai-mat-khau",
                             mat_khau_moi="MatKhauKiemThuABC123", xac_nhan_mat_khau="MatKhauKiemThuABC123")["ok"]
    for peer in (resident, staff, manager):
        assert peer.request(Actions.ADMIN_QUERY_LOGS, log_type="all")["error_code"] == "FORBIDDEN"

    checks = (
        ("cu_dan", "GUI_YEU_CAU_DANG_KY_XE", "thanh_cong"),
        ("cu_dan", "THANH_TOAN_QR", "thanh_cong"),
        ("cu_dan", "THANH_TOAN_QR", "that_bai"),
        ("nhan_vien", "GATE_IN_ENTRY", "thanh_cong"),
        ("nhan_vien", "GATE_OUT_EXIT", "thanh_cong"),
        ("nhan_vien", Actions.NOTIFY_ACK_EMERGENCY, "thanh_cong"),
        ("nhan_vien", Actions.SHIFT_SAVE_SCHEDULE, "that_bai"),
        ("quan_ly", "DUYET_YEU_CAU_PHUONG_TIEN", "thanh_cong"),
        ("quan_ly", Actions.SHIFT_SAVE_SCHEDULE, "thanh_cong"),
        ("quan_ly", Actions.SHIFT_DELETE_SCHEDULE, "thanh_cong"),
        ("admin", "DOI_MAT_KHAU", "thanh_cong"),
        ("admin", Actions.AUTH_CHANGE_PASSWORD, "that_bai"),
    )
    for role, operation, outcome in checks:
        records = admin.call(Actions.ADMIN_QUERY_LOGS, log_type="audit", vai_tro=role,
                             loai_thao_tac=operation, outcome=outcome)["items"]
        assert records, (role, operation, outcome)
        assert all(row["vai_tro"] == role and row["ma_tai_khoan"] and row["ten_dang_nhap"]
                   and row["ip_address"] == "127.0.0.1" and row["request_id"] for row in records)

    records = admin.call(Actions.ADMIN_QUERY_LOGS, log_type="all", display_keyword="51H-777.88")["items"]
    registered, = [row for row in records if row.get("ma_doi_tuong") == request_id
                   and row.get("loai_thao_tac") == "GUI_YEU_CAU_DANG_KY_XE"]
    assert sum(row.get("request_id") == registered["request_id"] for row in records) == 1
    assert registered["ho_ten"]
    for role in ("cu_dan", "nhan_vien", "quan_ly", "admin"):
        auth = admin.call(Actions.ADMIN_QUERY_LOGS, log_type="auth", vai_tro=role, outcome="thanh_cong")["items"]
        assert any(row["loai_thao_tac"] == "DANG_NHAP" and row["ip_address"] == "127.0.0.1" for row in auth)

    window.select_page("4.4_logs")
    page = window.get_page("4.4_logs")
    for index in range(24):
        page.cbo_result.setCurrentIndex(index % 3)
        page.txt_keyword.setText("quan ly" if index % 2 else "nhan vien")
        page.txt_keyword.returnPressed.emit()
        QApplication.processEvents()
    page.cbo_result.setCurrentIndex(1)
    page.txt_keyword.setText("51H-777.88")
    page.btn_query.click()
    wait_for_live_update(lambda: not page.controller._request_running)
    assert page.tbl_logs.rowCount()
    assert all(page.tbl_logs.item(row, 7).text() == "Thành công" and "51H-777.88" in page.tbl_logs.item(row, 6).text()
               for row in range(page.tbl_logs.rowCount()))


def check_session_lifecycle(window, admin, port):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLabel

    window.select_page("4.3_sessions")
    view = window.get_page("4.3_sessions")
    accounts = (
        ("cudan_a101", "cu_dan", "Cư dân"),
        ("nhanvien01", "nhan_vien", "Nhân viên"),
        ("quanly01", "quan_ly", "Quản lý"),
        ("admin01", "admin", "Admin"),
    )

    def listed_ids():
        return {row["session_id"] for row in view._sessions}

    def session_data(session_id):
        return admin.call(Actions.ADMIN_GET_SESSION, session_id=session_id)["session"]

    def formatted_time(value):
        return datetime.fromisoformat(value).strftime("%H:%M:%S %d-%m-%y")

    with ExitStack() as temporary:
        samples = []
        for username, role, label in accounts:
            graceful, reset = [Peer(temporary, port) for _ in range(2)]
            unauthenticated_id = graceful.call(Actions.PING)["session_id"]
            assert all(row["session_id"] != unauthenticated_id for row in admin.call(Actions.ADMIN_LIST_SESSIONS)["items"])
            for peer, logout in ((graceful, True), (reset, False)):
                authenticated = peer.login(username)
                session_id = authenticated["session_id"]
                assert authenticated["vai_tro"] == role
                if logout:
                    assert session_id == unauthenticated_id
                samples.append((peer, logout, session_id, username, role, label, session_data(session_id)))

        connected_ids = {sample[2] for sample in samples}
        wait_for_live_update(lambda: connected_ids <= listed_ids())
        QTest.qWait(1100)

        for peer, logout, session_id, username, role, label, initial in samples:
            idle = session_data(session_id)
            assert idle["duration_seconds"] > initial["duration_seconds"]
            assert idle["last_heartbeat"] == initial["last_heartbeat"]
            assert idle["idle_seconds"] > initial["idle_seconds"]
            peer.call(Actions.PING)
            active = session_data(session_id)
            assert active["ten_dang_nhap"] == username and active["vai_tro"] == role
            assert active["ip_address"] == "127.0.0.1"
            assert active["connected_at"] == initial["connected_at"]
            assert active["last_heartbeat"] > idle["last_heartbeat"]
            assert active["duration_seconds"] >= idle["duration_seconds"] and active["idle_seconds"] <= 1

            index = next(index for index, row in enumerate(view._sessions) if row["session_id"] == session_id)
            table = view.tbl_sessions
            assert [table.item(index, column).text() for column in range(4)] == [
                username, label, "127.0.0.1", formatted_time(active["connected_at"]),
            ]
            item = table.item(index, 0)
            table.scrollToItem(item)
            QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualItemRect(item).center())
            detail = view.controller._session_detail
            assert detail is not None and detail.isVisible() and detail.read_only
            labels = {field.text() for field in detail.findChildren(QLabel)}
            assert {username, label, "127.0.0.1", formatted_time(active["connected_at"]),
                    formatted_time(active["last_heartbeat"])} <= labels
            after_detail = session_data(session_id)
            assert any(str(timedelta(seconds=seconds)).zfill(8) in labels for seconds in range(
                active["duration_seconds"], after_detail["duration_seconds"] + 1,
            ))

            if logout:
                assert peer.call(Actions.AUTH_LOGOUT)["logged_out"]
                assert recv_frame(peer.sock) is None
            else:
                linger = struct.pack("HH" if os.name == "nt" else "ii", 1, 0)
                peer.sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, linger)
                peer.sock.close()

            wait_for_live_update(lambda: session_id not in listed_ids())
            wait_for_live_update(lambda: detail.ended)
            assert detail.isVisible() and any(field.isVisible() and field.text() == "Phiên kết nối đã kết thúc."
                                              for field in detail.findChildren(QLabel))
            detail.accept()
            ended = admin.request(Actions.ADMIN_GET_SESSION, session_id=session_id)
            assert not ended["ok"] and ended["error_code"] == "SESSION_NOT_FOUND", (role, logout, ended)


def check_quick_notice(port, manager, resident, staff, admin):
    from modules.core_network.client.network.socket_client import SocketClient
    from modules.monitoring_notify_stats.client.views.stats_history_view import ManagerNotifyView

    client = SocketClient(host="127.0.0.1", port=port)
    with ExitStack() as cleanup:
        assert client.connect_to_server()
        cleanup.callback(client.disconnect)
        assert client.call(Actions.AUTH_LOGIN, {"ten_dang_nhap": "quanly01", "mat_khau": "123456"})["ok"]
        before = manager.call(Actions.NOTIFY_LIST_SENT)["total"]
        view = ManagerNotifyView(socket_client=client)
        cleanup.callback(view.close)
        view.emergency_buttons[0].click()
        assert len(view._sent_items) == before + 1
        quick = view._sent_items[0]
        assert quick["loai_thong_bao"] == quick["muc_do"] == "khan_cap"
        assert {row["vai_tro"] for row in quick["recipients"]} == {"cu_dan", "nhan_vien"}
        nid = quick["ma_thong_bao"]
        for target in (staff, resident):
            inbox = target.call(Actions.NOTIFY_MY_INBOX, auto_ack=False)["items"]
            row, = [item for item in inbox if item["ma_thong_bao"] == nid]
            assert row["noi_dung"] == quick["noi_dung"] and row["trang_thai_tiep_nhan"] == "chua_tiep_nhan"
            assert not row["da_doc"]
        assert not any(row["ma_thong_bao"] == nid for row in resident.call(
            Actions.NOTIFY_MY_INBOX, loai_thong_bao="bao_tri_ky_thuat",
        )["items"])
        assert admin.call(Actions.NOTIFY_LIST_SENT, ma_thong_bao=nid) == manager.call(Actions.NOTIFY_LIST_SENT, ma_thong_bao=nid)
        assert manager.call(Actions.NOTIFY_LIST_SENT, ma_thong_bao=nid)["items"][0]["so_da_tiep_nhan"] == 0
        staff.call(Actions.NOTIFY_ACK_EMERGENCY, ma_thong_bao=nid)
        resident.call(Actions.NOTIFY_ACK_EMERGENCY, ma_thong_bao=nid)
        for target in (staff, resident):
            assert any(event["event"] == PushEvents.EMERGENCY_ALERT and event["data"]["ma_thong_bao"] == nid
                       for event in target.events)
        assert admin.call(Actions.NOTIFY_LIST_SENT, ma_thong_bao=nid) == manager.call(Actions.NOTIFY_LIST_SENT, ma_thong_bao=nid)
        assert not any(event["event"] == PushEvents.EMERGENCY_ALERT and event["data"]["ma_thong_bao"] == nid
                       for event in admin.events)
        return quick


def check_notice_views(windows, manager, staff, resident, other, admin, quick, subtests):
    from PySide6.QtWidgets import QLabel, QPushButton

    views = []
    for key, page in (("manager", "1.10_notify"), ("admin", "4.9_notify_ro")):
        windows[key].select_page(page)
        view = windows[key].get_page(page)
        views.append(view)
        row = next(i for i, notice in enumerate(view._sent_items) if notice["tieu_de"] == "Diễn tập")
        assert view.tbl_sent.item(row, 1).text() == "Khẩn cấp"
        assert view.tbl_sent.item(row, 2).text() == "Tất cả tài khoản"
    sender, observer = views
    assert observer.read_only and not observer.emergency_buttons and not hasattr(observer, "btn_compose")
    assert not observer.findChildren(QPushButton)
    assert "Thông báo đã gửi" not in {label.text() for label in observer.findChildren(QLabel)}
    assert observer.tbl_sent.editTriggers() == observer.tbl_sent.EditTrigger.NoEditTriggers
    assert not observer.tbl_sent.horizontalHeader().sectionsMovable()
    assert admin.request(Actions.NOTIFY_ACK_EMERGENCY, ma_thong_bao=quick["ma_thong_bao"])["error_code"] == "ADMIN_READ_ONLY"

    def open_detail(view, notice_id):
        row = next(i for i, item in enumerate(view._sent_items) if item["ma_thong_bao"] == notice_id)
        view.tbl_sent.cellClicked.emit(row, 0)
        assert view.notice_detail is not None
        return view.notice_detail

    def recipients(detail):
        return {detail.tbl_recipients.item(i, 0).text(): detail.tbl_recipients.item(i, 4).text()
                for i in range(detail.tbl_recipients.rowCount())}

    nid = quick["ma_thong_bao"]
    details = [open_detail(view, nid) for view in views]
    for detail in details:
        assert detail.read_only and detail.content.isReadOnly()
        assert [button.text() for button in detail.findChildren(QPushButton)] == ["Đóng"]
        assert detail.content.toPlainText() == quick["noi_dung"]
        assert detail.tbl_recipients.rowCount() == len(quick["recipients"])
        detail.cbo_receipt_filter.setCurrentIndex(detail.cbo_receipt_filter.findData("chua_tiep_nhan"))
        assert "cudan_a101" in recipients(detail) and "nhanvien01" not in recipients(detail)
    assert recipients(details[0]) == recipients(details[1])
    other.call(Actions.NOTIFY_ACK_EMERGENCY, ma_thong_bao=nid)
    wait_for_live_update(lambda: all("cudan_a101" not in recipients(detail) for detail in details))
    assert recipients(details[0]) == recipients(details[1])
    for detail in details:
        assert detail.cbo_receipt_filter.currentData() == "chua_tiep_nhan"
        detail.cbo_receipt_filter.setCurrentIndex(detail.cbo_receipt_filter.findData("da_tiep_nhan"))
        assert "cudan_a101" in recipients(detail) and "nhanvien01" in recipients(detail)
    staff.call(Actions.NOTIFY_MARK_READ, ma_thong_bao=nid)
    wait_for_live_update(lambda: all(recipients(detail).get("nhanvien01", "").endswith("Đã đọc") for detail in details))
    assert recipients(details[0]) == recipients(details[1])
    for detail in details:
        detail.accept()

    sender.btn_compose.click()
    composer = sender.notice_compose
    composer.txt_title.setText("Kiểm tra thông báo tự soạn")
    composer.txt_content.setPlainText("Nội dung kiểm thử gửi tới nhân viên.")
    composer.cbo_group.setCurrentIndex(composer.cbo_group.findData("nhan_vien"))
    composer.btn_send.click()
    assert sender.notice_compose is None
    manual, = manager.call(Actions.NOTIFY_LIST_SENT, keyword="Kiểm tra thông báo tự soạn")["items"]
    manual_id = manual["ma_thong_bao"]
    assert manual["noi_dung"] == "Nội dung kiểm thử gửi tới nhân viên."
    assert {recipient["vai_tro"] for recipient in manual["recipients"]} == {"nhan_vien"}
    personal = staff.call(Actions.NOTIFY_GET_DETAIL, ma_thong_bao=manual_id)["notification"]
    assert (personal["tieu_de"], personal["noi_dung"]) == (manual["tieu_de"], manual["noi_dung"])
    assert not resident.request(Actions.NOTIFY_GET_DETAIL, ma_thong_bao=manual_id)["ok"]
    assert admin.request(Actions.NOTIFY_PUBLISH, tieu_de="Kiểm tra quyền", noi_dung="Chỉ xem")["error_code"] == "ADMIN_READ_ONLY"
    assert admin.call(Actions.NOTIFY_LIST_SENT, ma_thong_bao=manual_id)["items"] == [manual]
    wait_for_live_update(lambda: any(item["ma_thong_bao"] == manual_id for item in observer._sent_items))
    details = [open_detail(view, manual_id) for view in views]
    for detail in details:
        detail.cbo_receipt_filter.setCurrentIndex(detail.cbo_receipt_filter.findData("chua_tiep_nhan"))
        assert "nhanvien01" in recipients(detail)
    staff.call(Actions.NOTIFY_MARK_READ, ma_thong_bao=manual_id)
    wait_for_live_update(lambda: all("nhanvien01" not in recipients(detail) for detail in details))
    for detail in details:
        detail.cbo_receipt_filter.setCurrentIndex(detail.cbo_receipt_filter.findData("da_tiep_nhan"))
        assert recipients(detail)["nhanvien01"].endswith("Đã đọc")
        detail.accept()

    resident_id = next(row["ma_tai_khoan_nhan"] for row in quick["recipients"] if row["ten_dang_nhap"] == "cudan_b202")
    sender.btn_compose.click()
    composer = sender.notice_compose
    composer.txt_title.setText("Kiểm tra thông báo cá nhân")
    composer.txt_content.setPlainText("Nội dung kiểm thử gửi tới một cư dân.")
    composer.cbo_group.setCurrentIndex(composer.cbo_group.findData("ca_nhan"))
    composer.txt_target_id.setText(str(resident_id))
    composer.btn_send.click()
    personal, = manager.call(Actions.NOTIFY_LIST_SENT, keyword="Kiểm tra thông báo cá nhân")["items"]
    personal_id = personal["ma_thong_bao"]
    assert [row["ma_tai_khoan_nhan"] for row in personal["recipients"]] == [resident_id]
    assert resident.call(Actions.NOTIFY_GET_DETAIL, ma_thong_bao=personal_id)["notification"]["noi_dung"] == personal["noi_dung"]
    assert not staff.request(Actions.NOTIFY_GET_DETAIL, ma_thong_bao=personal_id)["ok"]
    assert not other.request(Actions.NOTIFY_GET_DETAIL, ma_thong_bao=personal_id)["ok"]
    resident.call(Actions.NOTIFY_MARK_READ, ma_thong_bao=personal_id)
    updated, = admin.call(Actions.NOTIFY_LIST_SENT, ma_thong_bao=personal_id)["items"]
    assert updated["so_da_tiep_nhan"] == updated["so_da_doc"] == 1
    assert manager.call(Actions.NOTIFY_LIST_SENT, ma_thong_bao=personal_id)["items"] == [updated]

    inboxes = []
    previous_pages = {}
    for role, page in (("resident", "3.6_notify"), ("staff", "2.7_notify")):
        window = windows[role]
        previous_pages[role] = window._current_key
        window.select_page(page)
        inboxes.append(window.get_page(page))

    pushed = manager.call(Actions.NOTIFY_PUBLISH, tieu_de="Kiểm tra cập nhật TCP", noi_dung="Kiểm tra hộp thư đang mở.",
                          loai_thong_bao="bao_tri_ky_thuat", muc_do="binh_thuong", nhom_nguoi_nhan="tat_ca")
    notice_id = pushed["thong_bao"]["ma_thong_bao"]
    wait_for_live_update(lambda: all(any(item["ma_thong_bao"] == notice_id for item in inbox._items) for inbox in inboxes))
    wait_for_live_update(lambda: all(any(item["ma_thong_bao"] == notice_id for item in view._sent_items) for view in views))

    for peer, inbox, role in zip((resident, staff), inboxes, ("cu_dan", "nhan_vien")):
        def notice_read():
            return any(item["ma_thong_bao"] == notice_id and item["da_doc"] for item in inbox._items)

        assert not notice_read()
        assert peer.call(Actions.NOTIFY_MARK_READ, ma_thong_bao=notice_id)["recipient"]["da_doc"]
        with subtests.test("Hộp thư cập nhật khi phiên khác đọc thông báo", role=role):
            wait_for_live_update(notice_read)

    wait_for_live_update(lambda: all(any(item["ma_thong_bao"] == notice_id and item["so_da_doc"] == 2
                                         for item in view._sent_items) for view in views))

    for role, page in previous_pages.items():
        windows[role].select_page(page)


def check_payment_filters_and_export(windows, manager, staff, admin, transaction, directory, port):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QFileDialog, QLabel, QPushButton

    invoice_id = transaction["ma_hoa_don"]
    paid_day = datetime.fromisoformat(transaction["thoi_gian_giao_dich"]).date()
    today = {"tu_ngay": str(paid_day), "den_ngay": str(paid_day)}
    yesterday = str(paid_day - timedelta(days=1))
    assert not any(row["ma_hoa_don"] == invoice_id for row in manager.call(
        Actions.BILLING_LIST_RECEIVABLES, tu_ngay=yesterday, den_ngay=yesterday,
    )["items"])
    assert not manager.request(Actions.BILLING_LIST_RECEIVABLES, tu_ngay=str(paid_day), den_ngay=yesterday)["ok"]
    due = manager.call(Actions.BILLING_LIST_RECEIVABLES, **today)["items"]
    paid = next(row for row in due if row["ma_hoa_don"] == invoice_id)
    assert paid["trang_thai_hoa_don"] == "da_thanh_toan"
    assert any(row["trang_thai_hoa_don"] == "chua_thanh_toan" for row in due)
    totals = manager.call(Actions.BILLING_SUMMARY, **today)
    assert totals["tong_hoa_don"] == len(due)
    receipts = manager.call(Actions.BILLING_LIST_COLLECTED, **today, xuat_hoa_don=True)["items"]
    assert {row["ma_hoa_don"] for row in receipts} == {row["ma_hoa_don"] for row in due
                                                     if row["trang_thai_hoa_don"] == "da_thanh_toan"}
    receipt = next(row for row in receipts if row["ma_hoa_don"] == invoice_id)
    assert receipt["so_tien_thanh_toan"] == transaction["so_tien_thanh_toan"]
    assert receipt["ma_bien_lai"] == transaction["ma_bien_lai"]
    check_invoice_roles(invoice_id, transaction["ma_bien_lai"], expected_method="chuyen_khoan_qr",
                        peers=(manager, staff, admin), resident_socket=windows["resident"].controller.socket_client)

    window = windows["manager"]
    window.select_page("1.7_billing")
    view = window.get_page("1.7_billing")
    assert not window._nav_buttons["1.7_billing"].icon().isNull()
    assert view.tbl_receivables.font().family() == "Times New Roman"
    assert not hasattr(view, "btn_refresh") and view.btn_export.text() == "Xuất hóa đơn"
    view.cbo_recv_status.setCurrentIndex(1)
    view.btn_today.click()
    assert view.invoice_filters() == today and view.cbo_recv_status.currentIndex() == 0
    assert view.dt_receivable_from.displayFormat() == view.dt_receivable_to.displayFormat() == "dd-MM-yyyy"
    assert {row["ma_hoa_don"] for row in view._receivables} == {row["ma_hoa_don"] for row in due}
    assert not hasattr(view, "tabs") and not view.tbl_receivables.parentWidget().findChildren(QPushButton)
    for mode in ("today", "date-range"):
        if mode == "date-range":
            view.dt_receivable_from.setDate(view.dt_receivable_from.date().addDays(-1))
            assert view.invoice_filters() == {"tu_ngay": yesterday, "den_ngay": str(paid_day)}
            assert not view.btn_today.isChecked()
        output = directory / f"paid-invoices-{mode}.pdf"
        with patch.object(QFileDialog, "getSaveFileName", return_value=(str(output), "PDF (*.pdf)")):
            view.btn_export.click()
        assert output.read_bytes().startswith(b"%PDF-")

    pending = next(row for row in due if row["trang_thai_hoa_don"] == "chua_thanh_toan" and row["ma_can_ho"] == "A1-01")
    pending_id = pending["ma_hoa_don"]
    search, = view.txt_recv_kw.actions()
    assert not search.icon().isNull()
    view.txt_recv_kw.setText("KHONG-TON-TAI")
    view.txt_recv_kw.returnPressed.emit()
    assert not view._receivables
    view.txt_recv_kw.setText(pending["ma_can_ho"])
    search.trigger()
    assert view._receivables and all(row["ma_can_ho"] == pending["ma_can_ho"] for row in view._receivables)

    def open_invoice():
        table = view.tbl_receivables
        index = next(i for i, row in enumerate(view._receivables) if row["ma_hoa_don"] == pending_id)
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton,
                         pos=table.visualItemRect(table.item(index, 0)).center())
        dialog = view.invoice_detail
        assert dialog is not None and dialog.isVisible() and f"#{pending_id}" in dialog.windowTitle()
        assert not dialog.windowIcon().isNull() and dialog.status.font().family() == "Times New Roman"
        assert [button.text() for button in dialog.findChildren(QPushButton)] == ["Đóng"]
        return dialog

    detail = open_invoice()
    assert any("Chưa thanh toán" in label.text() for label in detail.findChildren(QLabel))
    check_cash_collection(windows["staff"], windows["admin"], manager, staff, admin, detail, pending, port)


def check_invoice_roles(invoice_id, code, *, expected_method, peers, resident_socket):
    details = [peer.call(Actions.BILLING_GET_INVOICE_DETAIL, ma_hoa_don=invoice_id) for peer in peers]
    details.append(resident_socket.call(Actions.BILLING_GET_INVOICE_DETAIL, {"ma_hoa_don": invoice_id})["data"])
    receipts = [peer.call(Actions.BILLING_GET_RECEIPT, ma_hoa_don=invoice_id)["receipt"] for peer in peers]
    receipts.append(resident_socket.call(Actions.BILLING_GET_RECEIPT, {"ma_hoa_don": invoice_id})["data"]["receipt"])
    detail, receipt = details[0], receipts[0]
    assert detail["invoice"]["trang_thai_hoa_don"] == "da_thanh_toan"
    breakdown = detail["breakdown"]
    assert len(breakdown) == 3 and all(row["don_gia"] is not None for row in breakdown)
    assert sum(Decimal(str(row["thanh_tien"])) for row in breakdown) == Decimal(str(receipt["tong_tien_phai_thu"]))
    assert Decimal(str(detail["totals"]["tong_da_thu"])) == Decimal(str(receipt["so_tien_thanh_toan"]))
    assert Decimal(str(detail["totals"]["con_phai_thu"])) == 0
    assert receipt["breakdown"] == breakdown and receipt["ma_bien_lai"] == code
    assert receipt["hinh_thuc_thanh_toan"] == expected_method and receipt["thoi_gian_giao_dich"]
    if expected_method == "tien_mat":
        assert receipt["ten_nhan_vien_thu"] and receipt["ma_nhan_vien_code"]
    for current in details:
        assert current["invoice"]["trang_thai_hoa_don"] == "da_thanh_toan"
        assert current["breakdown"] == breakdown and current["totals"] == detail["totals"]
        assert current["transactions"] == detail["transactions"]
    assert all(current == receipt for current in receipts)


def check_cash_collection(staff_window, admin_window, manager, staff, admin, manager_detail, invoice, port):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLabel, QMessageBox
    from client.composition import create_main_window
    from modules.auth_infra_billing.client.views.bills_payment_view import ReceiptDialog
    from modules.core_network.client.network.socket_client import SocketClient

    invoice_id = invoice["ma_hoa_don"]
    client = SocketClient(host="127.0.0.1", port=port)
    with ExitStack() as cleanup:
        assert client.connect_to_server()
        cleanup.callback(client.disconnect)
        login = client.call(Actions.AUTH_LOGIN, {"ten_dang_nhap": "cudan_a101", "mat_khau": "123456"})
        assert login["ok"]
        resident_window = create_main_window(login["data"], client)
        cleanup.callback(resident_window.close)
        resident_window.show()
        resident_window.select_page("3.5_bills")
        resident_window.load_initial_data()
        resident_bills = resident_window.get_page("3.5_bills")
        assert next(row for row in resident_bills._invoices if row["ma_hoa_don"] == invoice_id)["trang_thai_hoa_don"] == "chua_thanh_toan"

        staff_window.select_page("2.8_resident_cash")
        cash = staff_window.get_page("2.8_resident_cash")
        cash.txt_search.setText(invoice["ma_can_ho"])
        cash.txt_search.actions()[0].trigger()
        assert invoice_id in {row["ma_hoa_don"] for row in cash.invoices}
        cash.txt_search.setText(f"000{invoice_id}")
        cash.txt_search.returnPressed.emit()
        assert [row["ma_hoa_don"] for row in cash.invoices] == [invoice_id]
        point = cash.table.visualItemRect(cash.table.item(0, 0)).center()
        QTest.mouseClick(cash.table.viewport(), Qt.MouseButton.LeftButton, pos=point)
        detail = cash.invoice_detail
        assert detail is not None and detail.action.text() == "Xác nhận thu tiền mặt"
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
            detail.action.click()
        assert cash.invoices[0]["trang_thai_hoa_don"] == "chua_thanh_toan"

        displayed = []

        def capture_receipt(dialog):
            displayed.append((dialog.windowTitle(), {label.text() for label in dialog.findChildren(QLabel)}))

        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes), \
                patch.object(ReceiptDialog, "exec", capture_receipt):
            detail.action.click()
        assert cash.invoices[0]["trang_thai_hoa_don"] == "da_thanh_toan"
        assert not staff.request(Actions.BILLING_CONFIRM_CASH_PAYMENT, ma_hoa_don=invoice_id)["ok"]
        receipt = staff.call(Actions.BILLING_GET_RECEIPT, ma_hoa_don=invoice_id)["receipt"]
        code = receipt["ma_bien_lai"]
        assert len(displayed) == 1 and code in displayed[0][0] and "Tiền mặt" in displayed[0][1]
        wait_for_live_update(lambda: any(row["ma_hoa_don"] == invoice_id and row["trang_thai_hoa_don"] == "da_thanh_toan"
                                         for row in resident_bills._invoices))
        wait_for_live_update(lambda: manager_detail.action is not None and manager_detail.action.isVisible())
        assert manager_detail.action.text() == "Xem biên lai" and "Đã thanh toán" in manager_detail.status.text()
        assert any(code in manager_detail.tbl_transactions.item(row, 4).text()
                   for row in range(manager_detail.tbl_transactions.rowCount()))
        paid_invoice = next(row for row in resident_bills._invoices if row["ma_hoa_don"] == invoice_id)
        with patch.object(ReceiptDialog, "exec", capture_receipt):
            manager_detail.action.click()
            resident_bills.controller._open_receipt(paid_invoice)
            admin_window.select_page("4.7_finance_ro")
            admin_tabs = admin_window.get_page("4.7_finance_ro").child_widget
            admin_tabs.setCurrentIndex(1)
            readonly_finance = admin_tabs.currentWidget()
            readonly_finance.tabs.setCurrentIndex(1)
            admin_row = next(i for i, row in enumerate(readonly_finance._collected) if row["ma_bien_lai"] == code)
            readonly_finance.tbl_collected.selectRow(admin_row)
            assert readonly_finance.read_only and not hasattr(readonly_finance, "btn_export")
            assert readonly_finance.tbl_collected.item(admin_row, 4).text() == "Tiền mặt"
            assert readonly_finance.tbl_collected.item(admin_row, 6).text() != "—"
            readonly_finance.tbl_collected.cellClicked.emit(admin_row, 0)
        assert len(displayed) == 4 and all(entry == displayed[0] for entry in displayed)
        check_invoice_roles(invoice_id, code, expected_method="tien_mat", peers=(manager, staff, admin), resident_socket=client)
        manager_detail.reject()
        staff_window.select_page("2.5_lookup")


def check_resident_details(port, manager, staff, admin):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton
    from client.composition import create_main_window
    from modules.core_network.client.network.socket_client import SocketClient

    resident, = manager.call(Actions.HR_SEARCH_RESIDENTS, keyword="cudan_a101")["items"]
    assert "anh_dai_dien" not in resident
    profile = manager.call(Actions.HR_GET_RESIDENT, ma_cu_dan=resident["ma_cu_dan"])["resident"]
    assert profile["anh_dai_dien"]
    assert admin.call(Actions.HR_GET_RESIDENT, ma_tai_khoan=resident["ma_tai_khoan"])["resident"]["anh_dai_dien"] == profile["anh_dai_dien"]
    vehicle, = staff.call(Actions.GATE_LOOKUP_VEHICLE, search_plate="51H-888.99", include_images=False)["items"]
    client = SocketClient(host="127.0.0.1", port=port)
    assert client.connect_to_server()
    try:
        login = client.call(Actions.AUTH_LOGIN, {"ten_dang_nhap": "quanly01", "mat_khau": "123456"})
        assert login["ok"]
        window = create_main_window(login["data"], client)
        try:
            window.select_page("1.3_staff_resident")
            window.load_initial_data()
            window.show()
            QApplication.processEvents()
            view = window.get_page("1.3_staff_resident")
            assert [button.text() for button in view.tabs.widget(0).findChildren(QPushButton)] == ["Tạo cư dân"]
            view.txt_res_search.setText("cudan_a101")
            view.txt_res_search.returnPressed.emit()
            table = view.tbl_residents
            assert table.rowCount() == 1 and table.cellWidget(0, 6).text() == "Đang hoạt động"
            QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualItemRect(table.item(0, 0)).center())
            detail = view.resident_detail
            assert detail.isVisible() and not detail.avatar.pixmap().isNull()
            assert detail.resident["anh_dai_dien"] == profile["anh_dai_dien"]
            active_style = detail.status.styleSheet()
            assert not detail.btn_deactivate.isEnabled() and not detail.btn_activate.isEnabled()
            detail.reason.setText("   ")
            assert not detail.btn_deactivate.isEnabled()
            detail.reason.setText("  Kiểm thử khóa tài khoản  ")
            detail.btn_deactivate.click()
            assert detail.status.text() == table.cellWidget(0, 6).text() == "Tạm khóa"
            assert detail.status.styleSheet() != active_style and detail.lock_reason.text() == "Kiểm thử khóa tài khoản"
            assert detail.btn_activate.isEnabled() and not detail.btn_deactivate.isEnabled()
            current, = staff.call(Actions.GATE_LOOKUP_VEHICLE, search_plate="51H-888.99", include_images=False)["items"]
            vehicle_fields = ("loai_khach", "ho_ten_chu_xe", "ma_can_ho", "ma_vi_tri", "dang_trong_bai")
            assert all(current[key] == vehicle[key] for key in vehicle_fields)
            detail.btn_activate.click()
            assert detail.status.text() == table.cellWidget(0, 6).text() == "Đang hoạt động"
            assert not detail.btn_activate.isEnabled() and not detail.reason.text()
            assert not detail.avatar.pixmap().isNull()
            detail.accept()
            assert view.resident_detail is None
        finally:
            window.close()
    finally:
        client.disconnect()


def check_resident_account_sync(windows, manager, staff, admin, resident, clients, port):
    from PySide6.QtCore import QBuffer, QIODevice, Qt
    from PySide6.QtGui import QImage
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QLabel, QTableWidget

    manager_window, admin_window = windows["manager"], windows["admin"]
    manager_window.select_page("1.1_dashboard")
    resident_card = manager_window.get_page("1.1_dashboard").card_residents
    resident_count = manager.call(Actions.HR_SEARCH_RESIDENTS)["total"]
    assert resident_card.lbl_value.text() == str(resident_count)
    payload = dict(ten_dang_nhap="cudan_kiemthu", ho_ten="Cư dân kiểm thử", so_cccd="099900000001",
                   email="audit-resident@example.test", so_dien_thoai="0909001122", ma_can_ho="A1-01",
                   toa_nha="Z", so_tang=21, mat_khau_ban_dau="123456")
    assert staff.request(Actions.HR_CREATE_RESIDENT, **payload)["error_code"] == "FORBIDDEN"
    assert admin.request(Actions.HR_CREATE_RESIDENT, **payload)["error_code"] == "ADMIN_READ_ONLY"
    created = manager.call(Actions.HR_CREATE_RESIDENT, **payload)
    wait_for_live_update(lambda: resident_card.lbl_value.text() == str(resident_count + 1))
    account = created["resident"]
    assert not created["auto_created_apartment"]
    assert not manager.request(Actions.HR_CREATE_RESIDENT, **payload)["ok"]
    shared = ("ma_cu_dan", "ma_tai_khoan", "ho_ten", "ma_can_ho", "toa_nha", "so_tang", "so_dien_thoai", "email", "trang_thai")
    occupant = Peer(clients, port)
    own = occupant.login(payload["ten_dang_nhap"])["user"]
    for operator in (manager, admin):
        detail = operator.call(Actions.HR_GET_RESIDENT, ma_cu_dan=account["ma_cu_dan"])["resident"]
        assert all(str(detail[k]) == str(account[k]) for k in shared)
        assert all(str(detail[k]) == str(own[k]) for k in shared if k not in ("toa_nha", "so_tang"))
    assert not occupant.call(Actions.VEHICLE_RESIDENT_LOOKUP)["vehicles"]
    assert occupant.request(Actions.HR_GET_RESIDENT, ma_cu_dan=account["ma_cu_dan"])["error_code"] == "FORBIDDEN"
    assert staff.request(Actions.HR_GET_RESIDENT, ma_cu_dan=account["ma_cu_dan"])["error_code"] == "FORBIDDEN"
    assert not occupant.request(Actions.AUTH_UPDATE_PROFILE, dia_chi="x" * 256)["ok"]

    duplicate_session = Peer(clients, port)
    duplicate_session.login(payload["ten_dang_nhap"])
    assert admin.request(Actions.HR_DEACTIVATE_RESIDENT, ma_cu_dan=account["ma_cu_dan"], ly_do_khoa="Thử")["error_code"] == "ADMIN_READ_ONLY"
    assert not manager.request(Actions.HR_DEACTIVATE_RESIDENT, ma_cu_dan=account["ma_cu_dan"], ly_do_khoa="  ")["ok"]
    locked = manager.call(Actions.HR_DEACTIVATE_RESIDENT, ma_cu_dan=account["ma_cu_dan"], ly_do_khoa="Kiểm tra quyền")
    assert locked["revoked_sessions"] == 2
    for peer in (occupant, duplicate_session):
        assert recv_frame(peer.sock)["event"] == PushEvents.SESSION_REVOKED
    denied = Peer(clients, port).request(Actions.AUTH_LOGIN, ten_dang_nhap=payload["ten_dang_nhap"], mat_khau="123456")
    assert not denied["ok"] and "tạm khóa" in denied["error"]
    saved = admin.call(Actions.HR_GET_RESIDENT, ma_cu_dan=account["ma_cu_dan"])["resident"]
    assert saved["trang_thai"] == "tam_khoa" and saved["ly_do_khoa"] == "Kiểm tra quyền"
    assert manager.call(Actions.DASHBOARD_SUMMARY)["resident_count"] == resident_count + 1
    admin_account, = admin.call(Actions.ADMIN_LIST_ACCOUNTS, keyword=payload["ten_dang_nhap"])["items"]
    assert admin_account["trang_thai"] == saved["trang_thai"] and admin_account["ly_do_khoa"] == saved["ly_do_khoa"]
    assert "mat_khau_bam" not in admin_account
    account_id = admin_account["ma_tai_khoan"]
    locked_detail = admin.call(Actions.ADMIN_GET_ACCOUNT, ma_tai_khoan=account_id)
    assert locked_detail["last_login"]["ket_qua"] == "thanh_cong"
    assert locked_detail["last_login"]["loai_thao_tac"] == "DANG_NHAP"
    manager.call(Actions.HR_ACTIVATE_RESIDENT, ma_cu_dan=account["ma_cu_dan"])
    manager.call(Actions.HR_ACTIVATE_RESIDENT, ma_cu_dan=account["ma_cu_dan"])
    reactivated = Peer(clients, port)
    assert reactivated.login(payload["ten_dang_nhap"])["user"]["ma_cu_dan"] == account["ma_cu_dan"]
    verified_login = admin.call(Actions.ADMIN_GET_ACCOUNT, ma_tai_khoan=account_id)["last_login"]
    assert verified_login["request_id"] != locked_detail["last_login"]["request_id"]
    assert reactivated.call(Actions.AUTH_LOGOUT)["logged_out"]
    failed = Peer(clients, port).request(Actions.AUTH_LOGIN, ten_dang_nhap=payload["ten_dang_nhap"], mat_khau="sai-mat-khau")
    assert not failed["ok"]
    current = admin.call(Actions.ADMIN_GET_ACCOUNT, ma_tai_khoan=account_id)
    assert current["last_login"] == verified_login
    assert current["account"]["trang_thai"] == "hoat_dong" and current["account"]["ly_do_khoa"] is None
    history = admin.call(Actions.ADMIN_ACCOUNT_HISTORY, ma_tai_khoan=account_id)["items"]
    assert [event["loai_thao_tac"] for event in history] == ["KICH_HOAT_TK_CU_DAN", "KHOA_TK_CU_DAN"]
    assert [(row["gia_tri_cu"]["trang_thai"], row["gia_tri_moi"]["trang_thai"]) for row in history] == [
        ("tam_khoa", "hoat_dong"), ("hoat_dong", "tam_khoa"),
    ]
    assert history[1]["gia_tri_moi"]["ly_do_khoa"] == "Kiểm tra quyền"

    admin_window.select_page("4.2_accounts")
    accounts = admin_window.get_page("4.2_accounts")
    accounts.txt_search.setText(payload["ten_dang_nhap"])
    accounts.btn_query.click()
    item = accounts.tbl_accounts.item(0, 0)
    assert accounts.tbl_accounts.rowCount() == 1 and item.text() == payload["ten_dang_nhap"]
    QTest.mouseClick(accounts.tbl_accounts.viewport(), Qt.MouseButton.LeftButton,
                     pos=accounts.tbl_accounts.visualItemRect(item).center())
    details = accounts.controller._account_detail
    assert details is not None and details.read_only
    login_label, = [label for label in details.findChildren(QLabel) if label.accessibleName() == "Đăng nhập gần nhất"]
    login_at = datetime.fromisoformat(verified_login["timestamp"]).strftime("%H:%M:%S %d-%m-%y")
    assert login_label.text() == f"{login_at} · {verified_login['ip_address']}"
    history_table, = details.findChildren(QTableWidget)
    assert history_table.editTriggers() == history_table.EditTrigger.NoEditTriggers
    assert [history_table.item(index, 2).text() for index in range(history_table.rowCount())] == [
        "Mở khóa tài khoản", "Khóa tài khoản",
    ]
    assert history_table.item(1, 5).text() == "Kiểm tra quyền"
    manager.call(Actions.HR_DEACTIVATE_RESIDENT, ma_cu_dan=account["ma_cu_dan"], ly_do_khoa="Kiểm tra cập nhật trực tiếp")
    wait_for_live_update(lambda: details.fields["Trạng thái"].text() == "Tạm khóa" and history_table.rowCount() == 3)
    assert details.fields["Lý do khóa"].text() == history_table.item(0, 5).text() == "Kiểm tra cập nhật trực tiếp"
    manager.call(Actions.HR_ACTIVATE_RESIDENT, ma_cu_dan=account["ma_cu_dan"])
    wait_for_live_update(lambda: details.fields["Trạng thái"].text() == "Đang hoạt động" and history_table.rowCount() == 4)
    assert details.fields["Lý do khóa"].isHidden()
    details.accept()
    accounts.txt_search.clear()
    accounts.btn_query.click()

    manager_window.select_page("1.3_staff_resident")
    admin_window.select_page("4.6_infra_ro")
    hr_views = [manager_window.get_page("1.3_staff_resident"), admin_window.get_page("4.6_infra_ro").child_widget]
    for view in hr_views:
        row = next(i for i, item in enumerate(view._residents) if item["ten_dang_nhap"] == "cudan_a101")
        view.tbl_residents.cellClicked.emit(row, 0)
        if view.read_only:
            assert view.resident_detail.read_only and not hasattr(view.resident_detail, "btn_deactivate")
            assert not hasattr(view, "btn_res_create") and not view.tbl_residents.horizontalHeader().sectionsMovable()
    windows["staff"].select_page("2.5_lookup")
    staff_view = windows["staff"].get_page("2.5_lookup")
    staff_view.txt_search.setText("51H-888.99")
    staff_view.txt_search.returnPressed.emit()
    original = resident.call(Actions.AUTH_GET_PROFILE)["profile"]
    picture = QImage(24, 24, QImage.Format.Format_RGB32)
    picture.fill(0xFF123456)
    buffer = QBuffer()
    assert buffer.open(QIODevice.OpenModeFlag.WriteOnly) and picture.save(buffer, "JPEG")
    avatar = bytes(buffer.data().toBase64()).decode("ascii")
    phone = "0908181818"
    try:
        updated = resident.call(Actions.AUTH_UPDATE_PROFILE, anh_dai_dien=avatar, so_dien_thoai=phone)["profile"]
        assert updated["anh_dai_dien"] == avatar and updated["so_dien_thoai"] == phone
        wait_for_live_update(lambda: staff_view.lbl_d_phone.text() == phone)
        wait_for_live_update(lambda: all(view.resident_detail.resident.get("anh_dai_dien") == avatar
                                        and view.resident_detail.fields["so_dien_thoai"].text() == phone for view in hr_views))
        assert all(not view.resident_detail.avatar.pixmap().isNull() for view in hr_views)
        assert not staff.request(Actions.HR_GET_RESIDENT, ma_cu_dan=original["ma_cu_dan"])["ok"]
    finally:
        for view in hr_views:
            view.resident_detail.accept()
        resident.call(Actions.AUTH_UPDATE_PROFILE, anh_dai_dien=original["anh_dai_dien"], so_dien_thoai=original["so_dien_thoai"])
        staff_view.txt_search.clear()
        staff_view.txt_search.returnPressed.emit()
        admin_window.select_page("4.10_requests_ro")
        manager_window.select_page("1.4_slots")


def check_staff_profile(window, staff, directory):
    from PySide6.QtGui import QColor, QImage
    from PySide6.QtWidgets import QFileDialog

    window.select_page("2.1_profile")
    profile = window.get_page("2.1_profile")
    path = directory / "staff-avatar-test.png"
    picture = QImage(40, 40, QImage.Format.Format_RGB32)
    profile.txt_dia_chi.setText("Địa chỉ nhân viên thử nghiệm")
    first = None
    for color in ("#005599", "#226644"):
        picture.fill(QColor(color))
        assert picture.save(str(path))
        with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
            profile.avatar.click()
        selected = profile.pending_avatar
        assert selected and selected != first
        profile.btn_save_profile.click()
        assert profile.pending_avatar is None and profile._profile["anh_dai_dien"] == selected
        assert profile.avatar.iconSize().width() == 64
        first = selected

    address = "Địa chỉ đã cập nhật"
    assert not staff.request(Actions.AUTH_UPDATE_PROFILE, anh_dai_dien="not-an-image")["ok"]
    saved = staff.call(Actions.AUTH_UPDATE_PROFILE, dia_chi=address)["profile"]
    assert saved["anh_dai_dien"] == selected and saved["dia_chi"] == address
    return selected, address


def check_manager_profile(window, manager, directory):
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QFileDialog

    window.select_page("1.2_profile")
    profile = window.get_page("1.2_profile")
    assert window.lbl_topbar_title.text() == "Thông tin cá nhân"
    assert profile._staff_position.text() == "Quản lý chung cư" and profile.lbl_unit.text() == "QL001"
    path = directory / "manager-avatar-test.png"
    image = QImage(40, 40, QImage.Format.Format_RGB32)
    image.fill(0xFF24634F)
    assert image.save(str(path))
    with patch.object(QFileDialog, "getOpenFileName", return_value=(str(path), "")):
        profile.avatar.click()
    avatar = profile.pending_avatar
    address = "Địa chỉ quản lý kiểm thử"
    assert avatar
    profile.txt_dia_chi.setText(address)
    profile.btn_save_profile.click()
    assert profile.pending_avatar is None and profile.avatar.iconSize().width() == 64
    stored = manager.call(Actions.AUTH_GET_PROFILE)["profile"]
    assert stored["anh_dai_dien"] == avatar and stored["dia_chi"] == address
    assert not manager.request(Actions.AUTH_UPDATE_PROFILE, anh_dai_dien="not-an-image")["ok"]
    assert not manager.request(Actions.AUTH_UPDATE_PROFILE, dia_chi="x" * 256)["ok"]
    assert manager.call(Actions.AUTH_GET_PROFILE)["profile"] == stored

    fields = (profile.txt_old_pw, profile.txt_new_pw, profile.txt_confirm_pw)
    for current, new in (("123456", "QuanLyKiemThu123"), ("QuanLyKiemThu123", "123456")):
        for field, value in zip(fields, (current, new, new)):
            field.setText(value)
        profile.btn_change_pw.click()
        assert all(not field.text() for field in fields)
    return avatar, address


def check_staff_details(window, admin_window, manager, staff, admin, avatar, address):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QPushButton
    from modules.auth_infra_billing.client.views.staff_schedule_dialog import StaffScheduleDialog

    assert not manager.call(Actions.HR_LIST_STAFF, keyword="quanly01")["items"]
    assert admin.call(Actions.HR_LIST_STAFF, keyword="quanly01")["items"]
    payload = dict(ma_nhan_vien_code="NV-KIEMTHU", ten_dang_nhap="nhanvien_kiemthu", mat_khau_ban_dau="123456",
                   ho_ten="Nhân viên kiểm thử", chuc_vu="nhan_vien_bai_xe", so_cccd="099900007771",
                   so_dien_thoai="0909007711", email="staff-audit@example.test")
    assert admin.request(Actions.HR_CREATE_STAFF, **payload)["error_code"] == "ADMIN_READ_ONLY"
    new_staff = manager.call(Actions.HR_CREATE_STAFF, **payload)["staff"]
    manager.call(Actions.HR_CREATE_STAFF, **{**payload, "ma_nhan_vien_code": "QL-KIEMTHU", "ten_dang_nhap": "quanly_kiemthu",
                 "chuc_vu": "quan_ly_chung_cu", "so_cccd": "099900007772", "email": "manager-audit@example.test"})
    assert [row["ten_dang_nhap"] for row in manager.call(Actions.HR_LIST_STAFF, chuc_vu="quan_ly_chung_cu")["items"]] == ["quanly_kiemthu"]

    window.select_page("1.3_staff_resident")
    view = window.get_page("1.3_staff_resident")
    view.tabs.setCurrentIndex(1)
    assert [button.text() for button in view.tabs.widget(1).findChildren(QPushButton)] == ["Thêm nhân viên"]
    table = view.tbl_staff

    def open_staff(username):
        view.txt_staff_search.setText(username)
        view.txt_staff_search.returnPressed.emit()
        QApplication.processEvents()
        assert table.rowCount() == 1
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualItemRect(table.item(0, 0)).center())
        detail = view.staff_detail
        assert detail is not None and detail.isVisible()
        return detail

    detail = open_staff("nhanvien01")
    assert {button.text() for button in detail.findChildren(QPushButton)} == {
        "Đóng", "Xếp ca", "Ngừng hoạt động", "Kích hoạt lại",
    }
    assert detail.staff["anh_dai_dien"] == avatar and not detail.avatar.pixmap().isNull()
    assert detail.fields["dia_chi"].text() == address
    new_address = "Địa chỉ nhân viên tự cập nhật"
    try:
        staff.call(Actions.AUTH_UPDATE_PROFILE, dia_chi=new_address)
        wait_for_live_update(lambda: detail.fields["dia_chi"].text() == new_address)
    finally:
        staff.call(Actions.AUTH_UPDATE_PROFILE, dia_chi=address)
    wait_for_live_update(lambda: detail.fields["dia_chi"].text() == address)
    assert detail.btn_schedule.isEnabled()
    staff_id = detail.staff["ma_nhan_vien"]
    assert admin.call(Actions.HR_GET_STAFF, ma_nhan_vien=staff_id)["staff"]["anh_dai_dien"] == avatar
    assert staff.request(Actions.HR_GET_STAFF, ma_nhan_vien=staff_id)["error_code"] == "FORBIDDEN"
    scheduled_ids = []

    def inspect_schedule(dialog):
        scheduled_ids.append(dialog.staff_id)
        return QDialog.DialogCode.Rejected

    with patch.object(StaffScheduleDialog, "exec", inspect_schedule):
        detail.btn_schedule.click()
    assert scheduled_ids == [staff_id]
    detail.accept()

    admin_window.select_page("4.6_infra_ro")
    admin_hr = admin_window.get_page("4.6_infra_ro").child_widget
    admin_hr.tabs.setCurrentIndex(1)
    assert admin_hr.read_only and not hasattr(admin_hr, "btn_staff_create")
    admin_hr.txt_staff_search.setText("nhanvien01")
    admin_hr.txt_staff_search.returnPressed.emit()
    admin_table = admin_hr.tbl_staff
    assert admin_table.rowCount() == 1 and not admin_table.horizontalHeader().sectionsMovable()
    QTest.mouseClick(admin_table.viewport(), Qt.MouseButton.LeftButton, pos=admin_table.visualItemRect(admin_table.item(0, 0)).center())
    admin_detail = admin_hr.staff_detail
    assert admin_detail is not None and admin_detail.isVisible() and admin_detail.read_only
    assert admin_detail.fields["dia_chi"].text() == address and not admin_detail.avatar.pixmap().isNull()
    assert {button.text() for button in admin_detail.findChildren(QPushButton)} == {"Đóng", "Lịch làm việc"}

    def inspect_read_only_schedule(dialog):
        assert dialog.staff_id == staff_id and dialog.read_only
        assert not hasattr(dialog, "save_button") and not hasattr(dialog, "delete_button")
        return QDialog.DialogCode.Rejected

    with patch.object(StaffScheduleDialog, "exec", inspect_read_only_schedule):
        admin_detail.btn_schedule.click()
    admin_detail.accept()
    admin_hr.txt_staff_search.clear()
    admin_hr.txt_staff_search.returnPressed.emit()
    admin_hr.tabs.setCurrentIndex(0)
    admin_window.select_page("4.10_requests_ro")

    detail = open_staff("nhanvien_kiemthu")
    assert detail.avatar.text() == "Chưa có ảnh đại diện"
    assert table.cellWidget(0, 6).text() == detail.status.text() == "Đang hoạt động"
    active_style = detail.status.styleSheet()

    assert not detail.btn_deactivate.isEnabled() and not detail.btn_activate.isEnabled()
    detail.reason.setText("  Kiểm thử khóa nhân viên  ")
    detail.btn_deactivate.click()
    assert detail.status.text() == table.cellWidget(0, 6).text() == "Tạm khóa"
    assert detail.status.styleSheet() != active_style and detail.lock_reason.text() == "Kiểm thử khóa nhân viên"
    assert detail.btn_activate.isEnabled()
    detail.btn_activate.click()
    assert detail.status.text() == table.cellWidget(0, 6).text() == "Đang hoạt động"
    assert not detail.btn_activate.isEnabled()
    retrieved = manager.call(Actions.HR_GET_STAFF, ma_nhan_vien=new_staff["ma_nhan_vien"])["staff"]
    assert retrieved["ho_ten"] == detail.name.text() and retrieved["ly_do_khoa"] is None
    detail.accept()
    assert view.staff_detail is None
    window.select_page("1.4_slots")


def check_shift_schedule_sync(windows, manager, staff, admin, resident, staff_id, db_name):
    from psycopg.rows import dict_row
    from PySide6.QtCore import QDate, QTime
    from modules.auth_infra_billing.client.views.staff_schedule_dialog import StaffScheduleDialog
    from modules.auth_infra_billing.database.staff_schedule import start_shift

    first_next_month = (work_now().date().replace(day=1) + timedelta(days=62)).replace(day=1)
    starts_on = first_next_month - timedelta(days=1)
    previous_month, next_month = starts_on.strftime("%Y-%m"), first_next_month.strftime("%Y-%m")
    person = manager.call(Actions.HR_GET_STAFF, ma_nhan_vien=staff_id)["staff"]
    staff_window = windows["staff"]
    staff_window.select_page("2.4_shift_revenue")
    staff_view = staff_window.get_page("2.4_shift_revenue")
    manager_client = windows["manager"].controller.socket_client
    admin_client = windows["admin"].controller.socket_client
    editor = StaffScheduleDialog(person, manager_client)
    admin_view = StaffScheduleDialog(person, admin_client, read_only=True)

    def qt_date(day):
        return QDate(day.year, day.month, day.day)

    try:
        editor.show()
        admin_view.show()
        assert not hasattr(admin_view, "save_button") and not hasattr(admin_view, "delete_button")
        editor.schedule.calendar.setSelectedDate(qt_date(starts_on))
        admin_view.schedule.calendar.setSelectedDate(qt_date(first_next_month))
        staff_view.schedule.calendar.setSelectedDate(qt_date(first_next_month))
        editor.start_time.setTime(QTime(18, 0))
        editor.end_time.setTime(QTime(6, 0))
        editor.save_button.click()

        query = {"thang": next_month, "ma_nhan_vien": staff_id}
        assert resident.request(Actions.SHIFT_LIST_SCHEDULE, **query)["error_code"] == "FORBIDDEN"
        assert admin.request(Actions.SHIFT_SAVE_SCHEDULE, ma_nhan_vien=staff_id)["error_code"] == "ADMIN_READ_ONLY"
        night, = manager.call(Actions.SHIFT_LIST_SCHEDULE, **query)["items"]
        assert manager.call(Actions.SHIFT_LIST_SCHEDULE, thang=previous_month, ma_nhan_vien=staff_id)["items"][-1] == night
        assert staff.call(Actions.SHIFT_LIST_SCHEDULE, **query)["items"] == admin.call(Actions.SHIFT_LIST_SCHEDULE, **query)["items"] == [night]
        assert night["so_dien_thoai"] == person["so_dien_thoai"] and night["ho_ten"] == person["ho_ten"]
        wait_for_live_update(lambda: admin_view.schedule.table.rowCount() == 1 and staff_view.schedule.table.rowCount() == 1)
        for schedule in (admin_view.schedule, staff_view.schedule):
            assert schedule.table.item(0, 1).text() == f"18:00 – 06:00 {first_next_month:%d/%m}"
            assert schedule.table.item(0, 3).text() == "Đã xếp"

        class TestClockDB:
            def execute_returning(self, statement, params):
                return conn.execute(statement, params).fetchone()

        with psycopg.connect(build_conninfo(), dbname=db_name, row_factory=dict_row) as conn:
            entry, exit_ = datetime.combine(starts_on, clock_time(18)), datetime.combine(first_next_month, clock_time(6))
            db = TestClockDB()
            assert start_shift(db, staff_id, entry - timedelta(seconds=1)) is None
            assert start_shift(db, staff_id, entry)["ma_lich_ca"] == night["ma_lich_ca"]
            assert start_shift(db, staff_id, exit_ - timedelta(seconds=1))["ma_lich_ca"] == night["ma_lich_ca"]
            assert start_shift(db, staff_id, exit_) is None
            conn.rollback()
        manager.call(Actions.SHIFT_DELETE_SCHEDULE, ma_nhan_vien=staff_id, ma_lich_ca=night["ma_lich_ca"])
        wait_for_live_update(lambda: admin_view.schedule.table.rowCount() == staff_view.schedule.table.rowCount() == 0)
    finally:
        editor.close()
        admin_view.close()
        staff_window.select_page("2.5_lookup")


def check_live_profile_sessions(windows, resident, staff, manager, admin, subtests):
    from PySide6.QtWidgets import QLabel

    admin_window = windows["admin"]
    previous_admin_page = admin_window._current_key
    for index, (role, peer, page_key) in enumerate((
        ("resident", resident, "3.1_profile"), ("staff", staff, "2.1_profile"), ("manager", manager, "1.2_profile"),
    )):
        window = windows[role]
        old_page = window._current_key
        original = peer.call(Actions.AUTH_GET_PROFILE)["profile"]
        username = original["ten_dang_nhap"]
        new_phone = f"090989890{index}"
        new_name = original["ho_ten"] + " kiểm thử"
        draft_address = "Địa chỉ đang nhập"
        window.select_page(page_key)
        view = window.get_page(page_key)
        assert view.txt_phone.text() == original["so_dien_thoai"]
        view.txt_dia_chi.setText(draft_address)

        detail = None
        if role == "staff":
            admin_window.select_page("4.2_accounts")
            accounts = admin_window.get_page("4.2_accounts")
            accounts.txt_search.setText(username)
            accounts.btn_query.click()
            row = next(index for index, account in enumerate(accounts._accounts) if account["ten_dang_nhap"] == username)
            accounts.controller.open_selected_detail(row)
            detail = accounts.controller._account_detail
            assert detail is not None and detail.read_only

        try:
            peer.call(Actions.AUTH_UPDATE_PROFILE, ho_ten=new_name, so_dien_thoai=new_phone)
            with subtests.test("Tên hồ sơ nhất quán trên các phiên đang mở", role=role):
                sessions = admin.call(Actions.ADMIN_LIST_SESSIONS, ten_dang_nhap=username)["items"]
                assert len(sessions) >= 2 and {item["ho_ten"] for item in sessions} == {new_name}
            if detail is not None:
                with subtests.test("Chi tiết tài khoản đang mở của Admin tự cập nhật"):
                    phone_label, = (label for label in detail.findChildren(QLabel) if label.accessibleName() == "Số điện thoại")
                    wait_for_live_update(lambda: phone_label.text() == new_phone)
            with subtests.test("Hồ sơ phiên thứ hai cập nhật và giữ nội dung đang nhập", role=role):
                wait_for_live_update(lambda: view.txt_phone.text() == new_phone and view.txt_ho_ten.text() == new_name)
                assert view.txt_dia_chi.text() == draft_address
                view.btn_save_profile.click()
                updated = peer.call(Actions.AUTH_GET_PROFILE)["profile"]
                assert updated["dia_chi"] == draft_address and updated["so_dien_thoai"] == new_phone
        finally:
            if detail is not None:
                detail.accept()
                accounts.txt_search.clear()
                accounts.btn_query.click()
                admin_window.select_page(previous_admin_page)
            peer.call(Actions.AUTH_UPDATE_PROFILE, ho_ten=original["ho_ten"],
                      so_dien_thoai=original["so_dien_thoai"], dia_chi=original.get("dia_chi") or "")
            window.select_page(old_page)


def check_vehicle_lifecycle(resident, other, manager, car, image, approval):
    from PySide6.QtWidgets import QLabel

    vehicle_id = car["ma_phuong_tien"]

    def submit(kind, **fields):
        return resident.call(Actions.VEHICLE_SUBMIT_REQUEST, ma_phuong_tien=vehicle_id, loai_yeu_cau=kind,
                             **fields)["request"]["ma_yeu_cau_xe"]

    def approve(request_id):
        manager.call(Actions.VEHICLE_APPROVE_REQUEST, ma_yeu_cau_xe=request_id)

    def cancel(request_id):
        result = resident.call(Actions.VEHICLE_CANCEL_REQUEST, ma_yeu_cau_xe=request_id)
        assert result["request"]["trang_thai_duyet"] == "da_huy"

    def current():
        return next(row for row in resident.call(Actions.VEHICLE_RESIDENT_LIST)["vehicles"]
                    if row["ma_phuong_tien"] == vehicle_id)

    original_photo = current()["ho_so_xe"]["anh_xe"]
    assert not resident.request(Actions.VEHICLE_DELETE, ma_phuong_tien=vehicle_id)["ok"]
    edit = submit("chinh_sua_thong_tin", mau_xe="Đỏ")
    assert not other.request(Actions.VEHICLE_CANCEL_REQUEST, ma_yeu_cau_xe=edit)["ok"]
    cancel(edit)
    assert current()["mau_xe"] == car["mau_xe"]
    assert not manager.request(Actions.VEHICLE_APPROVE_REQUEST, ma_yeu_cau_xe=edit)["ok"]

    new = resident.call(Actions.VEHICLE_SUBMIT_REQUEST, ma_loai_xe="O_TO", bien_so_xe="51H-888.90",
                        ten_hang_dong_xe="Xe kiểm thử", cho_dang_ky="C-02", cavet_image_base64=image)
    cancel(new["request"]["ma_yeu_cau_xe"])
    assert not resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="888.90")["vehicles"]
    assert "C-02" in {row["code"] for row in other.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True)["O_TO"]}

    purchase = resident.call(Actions.SLOT_REQUEST_SUBMIT, ma_vi_tri="C-03", ly_do_mua_them="Kiểm tra hủy")["request"]
    assert resident.call(Actions.SLOT_REQUEST_CANCEL, ma_yeu_cau_cho=purchase["ma_yeu_cau_cho"])["request"]["trang_thai_duyet"] == "da_huy"
    assert "C-03" in {row["code"] for row in other.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True)["O_TO"]}

    cancel(submit("ngung_dang_ky"))
    assert current()["trang_thai_xe"] == "dang_hoat_dong"
    stop = submit("ngung_dang_ky", ly_do="Đi công tác dài ngày")
    detail = open_approval_request(approval, "ma_yeu_cau_xe", stop)
    assert detail.windowTitle() == "Ngừng hoạt động"
    assert {"51H-555.88", "Đi công tác dài ngày", "B-05"} <= {
        label.text() for label in detail.findChildren(QLabel)
    }
    detail.btn_reject.click()
    detail.reject_reason.setText("   ")
    detail.btn_reject.click()
    assert approval.request_dialog is detail and not detail.reject_error.isHidden()
    detail.reject_reason.setText("  Cần bổ sung ngày ngừng  ")
    detail.btn_reject.click()
    stopped = next(row for row in approval._vehicle_reqs if row["ma_yeu_cau_xe"] == stop)
    assert stopped["trang_thai_duyet"] == "tu_choi" and stopped["ly_do_phan_hoi"] == "Cần bổ sung ngày ngừng"
    approve(submit("ngung_dang_ky"))
    assert current()["trang_thai_xe"] == "ngung_hoat_dong"
    reactivation = submit("hoat_dong_lai", cho_dang_ky="B-05")
    detail = open_approval_request(approval, "ma_yeu_cau_xe", reactivation)
    assert detail.windowTitle() == "Hoạt động trở lại"
    assert {"51H-555.88", "B-05", "Toyota"} <= {label.text() for label in detail.findChildren(QLabel)}
    detail.reject()
    assert not resident.request(Actions.VEHICLE_DELETE, ma_phuong_tien=vehicle_id)["ok"]
    cancel(reactivation)
    assert current()["trang_thai_xe"] == "ngung_hoat_dong"
    approve(submit("hoat_dong_lai", cho_dang_ky="B-05"))
    vehicle = current()
    assert vehicle["trang_thai_xe"] == "dang_hoat_dong" and vehicle["ma_vi_tri_co_dinh"] == "B-05"
    assert vehicle["ho_so_xe"]["anh_xe"] == original_photo
    approve(submit("ngung_dang_ky"))
    resident.call(Actions.VEHICLE_DELETE, ma_phuong_tien=vehicle_id)
    fleet = resident.call(Actions.VEHICLE_RESIDENT_LIST)
    assert not any(row["ma_phuong_tien"] == vehicle_id for row in fleet["vehicles"])
    assert any(row["ma_phuong_tien"] == vehicle_id for row in fleet["requests"])
    assert not resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="555.88")["vehicles"]
    reopened = resident.call(Actions.VEHICLE_SUBMIT_REQUEST, ma_loai_xe="O_TO", bien_so_xe=car["bien_so_xe"],
                             ten_hang_dong_xe="Xe đăng ký lại", cho_dang_ky="B-05", cavet_image_base64=image)
    cancel(reopened["request"]["ma_yeu_cau_xe"])
    assert not resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword="555.88")["vehicles"]
    assert resident.call(Actions.VEHICLE_GET_CAVET, ma_phuong_tien=vehicle_id,
                         duong_dan_cavet=original_photo)["image_base64"] == image


def check_live_parking_layout(windows, manager, staff, resident, admin, image, exit_image):
    from PySide6.QtWidgets import QLabel, QPushButton

    manager_window, staff_window = windows["manager"], windows["staff"]
    resident_window, admin_window = windows["resident"], windows["admin"]
    manager_window.select_page("1.6_monitor")
    monitor = manager_window.get_page("1.6_monitor")
    monitor.tabs.setCurrentIndex(0)
    staff_window.select_page("2.6_monitor")
    staff_monitor = staff_window.get_page("2.6_monitor")
    resident_window.select_page("3.4_track_vehicle")
    resident_map = resident_window.get_page("3.4_track_vehicle")
    admin_window.select_page("4.8_parking_ro")
    admin_page = admin_window.get_page("4.8_parking_ro")
    admin_tabs = admin_page.child_widget
    admin_monitor = admin_tabs.currentWidget()
    assert admin_monitor.read_only and admin_tabs.currentIndex() == 0
    assert all(admin_tabs.widget(index).read_only for index in range(admin_tabs.count()))
    assert admin_tabs.widget(1).btn_zone_add.isHidden() and admin_tabs.widget(2).btn_slot_add.isHidden()
    assert all(not hasattr(admin_monitor, control) for control in ("btn_mode_2d", "btn_mode_3d", "btn_refresh", "cbo_list_mode"))
    assert "Giám sát bãi xe" not in {label.text() for label in admin_page.findChildren(QLabel)}
    assert [admin_monitor.tbl_detail.horizontalHeaderItem(index).text() for index in range(3)] == [
        "Vị trí", "Biển số", "Trạng thái",
    ]
    assert admin_monitor.tbl_detail.editTriggers() == admin_monitor.tbl_detail.EditTrigger.NoEditTriggers
    assert {key: card.lbl_value.text() for key, (card, _) in admin_monitor._capacity_cards.items()} == {
        key: card.lbl_value.text() for key, (card, _) in monitor._capacity_cards.items()
    }
    scenes = [view.scene_3d for view in (monitor, staff_monitor, resident_map, admin_monitor)]
    car_zone, moto_zone, slot = "OTO_TEST", "MOTO_TEST", "TEST-01"
    car_title, moto_title = "Hầm kiểm thử", "Khu xe máy kiểm thử"

    def hall_visible(title):
        return all(any(section[2] == title for section in scene.sections) for scene in scenes)

    def slot_state(code, state):
        return all(any(bay[2:] == (code, state) for bay in scene.bays) for scene in scenes)

    def motor_counts(capacity, occupied):
        return all(any(area["ma_khu_vuc"] == moto_zone and area["tong_so_cho"] == capacity
                       and area["so_xe_dang_gui"] == occupied for _, _, area in scene.motor_areas)
                   for scene in scenes)

    def configured_car_capacity():
        zones = manager.call(Actions.INFRA_LIST_ZONES, keyword=car_title)["items"]
        return next(zone["tong_so_cho"] for zone in zones if zone["ma_khu_vuc"] == car_zone)

    manager.call(Actions.INFRA_CREATE_ZONE, ma_khu_vuc=car_zone, ten_khu_vuc=car_title,
                 ma_loai_xe="O_TO", tong_so_cho=9)
    wait_for_live_update(lambda: hall_visible(car_title))
    assert configured_car_capacity() == 0
    manager.call(Actions.INFRA_CREATE_ZONE, ma_khu_vuc=moto_zone, ten_khu_vuc=moto_title,
                 ma_loai_xe="XE_MAY", tong_so_cho=4)
    wait_for_live_update(lambda: motor_counts(4, 0))
    for view in (monitor, staff_monitor, admin_monitor):
        for code in (car_zone, moto_zone):
            index = view.cbo_zone.findData(code)
            assert index >= 0
            view.cbo_zone.setCurrentIndex(index)
            assert len(view.scene_3d.sections) == (code == car_zone)
            assert len(view.scene_3d.motor_areas) == (code == moto_zone)
        view.cbo_zone.setCurrentIndex(0)

    manager.call(Actions.INFRA_CREATE_SLOT, ma_vi_tri=slot, ma_khu_vuc=car_zone, ten_vi_tri="Ô kiểm thử")
    wait_for_live_update(lambda: slot_state(slot, "trong"))
    car_title = "Hầm đã đổi tên"
    manager.call(Actions.INFRA_UPDATE_ZONE, ma_khu_vuc=car_zone, ten_khu_vuc=car_title, tong_so_cho=0)
    manager.call(Actions.INFRA_UPDATE_SLOT, ma_vi_tri=slot, ten_vi_tri="Ô đã đổi tên")
    wait_for_live_update(lambda: hall_visible(car_title))
    assert configured_car_capacity() == 1

    admin_tabs.setCurrentIndex(2)
    admin_infra = admin_tabs.currentWidget()
    wait_for_live_update(lambda: any(row["ma_vi_tri"] == slot and row["ten_vi_tri"] == "Ô đã đổi tên"
                                     for row in admin_infra._slots))
    table = admin_infra.tbl_slots
    header = table.horizontalHeader()
    assert not header.sectionsMovable()
    assert all(header.sectionResizeMode(column) != header.ResizeMode.Interactive for column in range(table.columnCount()))
    assert table.wordWrap()
    slot_row = next(index for index, row in enumerate(admin_infra._slots) if row["ma_vi_tri"] == slot)
    assert table.item(slot_row, 2).text() == "Ô đã đổi tên"
    assert table.cellWidget(slot_row, 5).findChild(QLabel).text() == "Trống"
    assert any(row["ma_khu_vuc"] == car_zone and row["tong_so_cho"] == 1 for row in admin_infra._zones)
    assert admin.request(Actions.INFRA_DEACTIVATE_SLOT, ma_vi_tri=slot, ly_do_ngung="Kiểm thử")["error_code"] == "ADMIN_READ_ONLY"
    admin_tabs.setCurrentIndex(0)

    stopped, active = dict(ly_do_ngung="Bảo trì"), dict(ly_do_hoat_dong_lai="Đã bảo trì xong")
    manager.call(Actions.INFRA_DEACTIVATE_SLOT, ma_vi_tri=slot, **stopped)
    wait_for_live_update(lambda: slot_state(slot, "ngung_su_dung"))
    manager.call(Actions.INFRA_ACTIVATE_SLOT, ma_vi_tri=slot, **active)
    wait_for_live_update(lambda: slot_state(slot, "trong"))
    manager.call(Actions.INFRA_DEACTIVATE_ZONE, ma_khu_vuc=car_zone, **stopped)
    wait_for_live_update(lambda: hall_visible(car_title + " · Ngừng dùng") and slot_state(slot, "ngung_su_dung"))
    blocked_slots = admin.call(Actions.INFRA_LIST_SLOTS, ma_khu_vuc=car_zone, trang_thai_vi_tri="ngung_su_dung")["items"]
    assert [row["ma_vi_tri"] for row in blocked_slots] == [slot]
    assert blocked_slots[0]["ly_do_khu_vuc_ngung"] == "Bảo trì"
    gate_options = staff.call(Actions.GATE_IN_CHECK, bien_so="30A-986.12")
    assert all(row["ma_vi_tri"] != slot for row in gate_options["available_car_slots"])
    manager.call(Actions.INFRA_ACTIVATE_ZONE, ma_khu_vuc=car_zone, **active)
    wait_for_live_update(lambda: hall_visible(car_title) and slot_state(slot, "trong"))
    gate_options = staff.call(Actions.GATE_IN_CHECK, bien_so="30A-986.12")
    assert any(row["ma_vi_tri"] == slot for row in gate_options["available_car_slots"])
    assert any(row["ma_khu_vuc"] == moto_zone for row in gate_options["available_moto_zones"])
    assert any(row["code"] == moto_zone for row in resident.call(Actions.VEHICLE_RESIDENT_LIST, slot_options=True)["XE_MAY"])

    # Xe cư dân vẫn giữ ô đã cấp sau khi thao tác vào ô đang ngừng bị chặn.
    resident_slot = "B-03"
    resident_plate = "51H-777.88"
    manager.call(Actions.INFRA_DEACTIVATE_SLOT, ma_vi_tri=resident_slot, **stopped)
    gate_check = staff.call(Actions.GATE_IN_CHECK, bien_so=resident_plate)
    assert "ngừng sử dụng" in gate_check["ly_do_chan_vao"]
    denied = staff.request(Actions.GATE_IN_CONFIRM, bien_so=resident_plate, gate_image_base64=image)
    assert not denied["ok"] and "ngừng sử dụng" in denied["error"]
    wait_for_live_update(lambda: slot_state(resident_slot, "ngung_su_dung"))
    manager.call(Actions.INFRA_ACTIVATE_SLOT, ma_vi_tri=resident_slot, **active)
    wait_for_live_update(lambda: slot_state(resident_slot, "da_phan_cho"))
    entry = staff.call(Actions.GATE_IN_CONFIRM, bien_so=resident_plate, gate_image_base64=image)["entry"]
    wait_for_live_update(lambda: slot_state(resident_slot, "dang_co_xe"))
    assert all(resident_slot in scene.registered_bays for scene in scenes)
    history = monitor.history_view
    monitor.tabs.setCurrentWidget(history)
    history.txt_plate.setText(resident_plate)
    history.txt_plate.returnPressed.emit()
    assert [row["bien_so_xe"] for row in history._items] == [resident_plate]
    history.cbo_guest.setCurrentIndex(history.cbo_guest.findData("vang_lai"))
    assert not history._items
    history.cbo_guest.setCurrentIndex(history.cbo_guest.findData("cu_dan"))
    assert [row["bien_so_xe"] for row in history._items] == [resident_plate]
    end_date = history.dt_end.date()
    history.dt_end.setDate(end_date.addDays(-1))
    assert not history._items
    history.btn_today.click()
    assert history.dt_start.date().toString("yyyy-MM-dd") == entry["thoi_gian_vao"][:10]
    assert history.dt_end.date() == history.dt_start.date()
    assert [row["bien_so_xe"] for row in history._items] == [resident_plate]
    history.cbo_mode.setCurrentIndex(history.cbo_mode.findData("exits"))
    assert not history._items
    staff_window.select_page("2.5_lookup")
    staff_lookup = staff_window.get_page("2.5_lookup")
    staff_lookup.txt_search.setText(resident_plate)
    staff_lookup.txt_search.returnPressed.emit()
    admin_tabs.setCurrentIndex(3)
    admin_history = admin_tabs.currentWidget()
    admin_history.txt_plate.setText(resident_plate)
    admin_history.cbo_mode.setCurrentIndex(admin_history.cbo_mode.findData("exits"))
    assert not admin_history._items
    vehicle = resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword=resident_plate)["vehicles"][0]
    resident_map.select_vehicle(vehicle["ma_phuong_tien"])
    stay_id = entry["ma_luot_gui"]
    assert resident_map.tbl_history.item(0, 0).text() == stay_id
    assert staff_lookup.tbl_history.item(0, 0).text() == stay_id
    assert not staff_lookup.lbl_img_in.pixmap().isNull()
    check_history_views(staff, manager, admin, entry, image)

    closed = staff.call(Actions.GATE_OUT_CONFIRM, bien_so=resident_plate, gate_out_image_base64=exit_image)["exit"]
    assert closed["ma_luot_gui"] == stay_id
    history.btn_today.click()
    assert history.cbo_mode.currentData() == "exits"
    wait_for_live_update(lambda: any(row["bien_so_xe"] == resident_plate for row in history._items))
    wait_for_live_update(lambda: any(row["ma_luot_gui"] == stay_id for row in admin_history._items))
    wait_for_live_update(lambda: staff_lookup._current_history[0].get("thoi_gian_ra") == closed["thoi_gian_ra"])
    wait_for_live_update(lambda: resident_map.tbl_history.item(0, 4).text() == "Đã ra bãi")
    assert not staff_lookup.lbl_img_out.pixmap().isNull()
    check_history_views(staff, manager, admin, closed, image, exit_image)
    assert resident.request(Actions.HISTORY_SESSION_DETAIL, ma_luot_gui=stay_id)["error_code"] == "FORBIDDEN"
    resident_turn, = resident.call(Actions.VEHICLE_RESIDENT_LOOKUP, keyword=resident_plate)["vehicles"][0]["recent_history"]
    assert all(resident_turn[key] == closed[key] for key in ("ma_luot_gui", "ma_khu_vuc", "ma_vi_tri", "thoi_gian_vao", "thoi_gian_ra", "tien_thu"))
    parking_event = [event["data"] for event in resident.events if event.get("event") == PushEvents.PARKING_STATE_CHANGED][-1]
    assert "bien_so_xe" not in parking_event and "tien_thu" not in parking_event
    staff_window.select_page("2.6_monitor")
    admin_tabs.setCurrentIndex(0)
    monitor.tabs.setCurrentIndex(0)
    wait_for_live_update(lambda: slot_state(resident_slot, "da_phan_cho"))

    staff.call(Actions.GATE_IN_CONFIRM, bien_so="30A-986.12", ma_loai_xe="O_TO", ma_vi_tri=slot, gate_image_base64=image)
    wait_for_live_update(lambda: slot_state(slot, "dang_co_xe"))
    admin_monitor.scene_3d.slot_clicked.emit(slot)
    slot_detail = admin_monitor._slot_dialog
    assert slot_detail is not None and slot_detail.isVisible() and slot_detail.read_only
    assert {slot, car_title, "30A-986.12", "Vãng lai"} <= {label.text() for label in slot_detail.findChildren(QLabel)}
    assert [button.text() for button in slot_detail.findChildren(QPushButton)] == ["Đóng"]
    slot_detail.accept()
    assert not manager.request(Actions.INFRA_DEACTIVATE_ZONE, ma_khu_vuc=car_zone, **stopped)["ok"]
    staff.call(Actions.GATE_IN_CONFIRM, bien_so="59A1-986.13", ma_loai_xe="XE_MAY", ma_khu_vuc=moto_zone, gate_image_base64=image)
    wait_for_live_update(lambda: motor_counts(4, 1))
    row = next(index for index, item in enumerate(admin_monitor._table_rows) if item.get("ma_khu_vuc") == moto_zone)
    admin_monitor.tbl_detail.cellClicked.emit(row, 1)
    motorcycles = admin_monitor._motorcycle_dialog
    assert motorcycles is not None and motorcycles.table.item(0, 0).text() == "59A1-986.13"
    motorcycles.accept()
    assert not manager.request(Actions.INFRA_UPDATE_ZONE, ma_khu_vuc=moto_zone, tong_so_cho=0)["ok"]
    public_map = resident.call(Actions.VEHICLE_RESIDENT_LOOKUP)
    assert not {"bien_so_xe", "ma_can_ho", "ten_chu_xe"} & public_map["zone_maps"][car_zone][0].keys()
    assert all(code not in public_map["zone_info"] for code in ("HAM_B1", "KHU_C"))

    manager_window.select_page("1.8_stats")
    stats = manager_window.get_page("1.8_stats")
    zones = {stats.cbo_zone.itemData(i): stats.cbo_zone.itemText(i) for i in range(stats.cbo_zone.count())}
    assert zones == {"": "Tất cả khu vực", "OTO_A": "Hầm A", "OTO_B": "Hầm B", "OTO_C": "Hầm C",
                     "KHU_A": "Khu A", "KHU_B_XE_MAY": "Khu B", "KHU_C_XE_MAY": "Khu C",
                     car_zone: car_title, moto_zone: moto_title}
    stats.cbo_zone.setCurrentIndex(stats.cbo_zone.findData(moto_zone))
    stats.btn_today.click()
    today = work_now().date().isoformat()
    assert stats.dt_start.date().toString("yyyy-MM-dd") == stats.dt_end.date().toString("yyyy-MM-dd") == today
    assert stats.card_turns.lbl_value.text() == "1 / 0"
    assert stats.tbl_revenue.item(1, 0).text().endswith("00:00–01:00")
    assert stats.tbl_revenue.item(0, 3).text() == stats.card_rev_total.lbl_value.text()
    assert stats.card_vehicle_mix.lbl_value.text() == "0 / 1"
    assert stats.tbl_compare.item(0, 5).text() == "1"
    stats.cbo_zone.setCurrentIndex(stats.cbo_zone.findData(car_zone))
    assert stats.card_vehicle_mix.lbl_value.text() == "1 / 0"
    assert stats.tbl_compare.item(0, 4).text() == "1" and stats.tbl_compare.item(0, 5).text() == "0"
    stats.cbo_vehicle_type.setCurrentIndex(stats.cbo_vehicle_type.findData("XE_MAY"))
    assert stats.card_turns.lbl_value.text() == "0 / 0" and stats.card_vehicle_mix.lbl_value.text() == "0 / 0"
    stats.cbo_vehicle_type.setCurrentIndex(0)
    stats.dt_end.setDate(stats.dt_end.date().addDays(-1))
    assert not stats.btn_today.isChecked() and stats.card_turns.lbl_value.text() == "0 / 0"
    stats.btn_today.click()
    manager.call(Actions.INFRA_UPDATE_ZONE, ma_khu_vuc=car_zone, ten_khu_vuc="Hầm đổi tên trên thống kê")
    wait_for_live_update(lambda: stats.cbo_zone.currentText() == "Hầm đổi tên trên thống kê")
    assert stats.cbo_zone.currentData() == car_zone and stats.card_turns.lbl_value.text() == "1 / 0"


def check_statistics_audit(windows, manager, staff, resident, admin, dbname, staff_id):
    from PySide6.QtCore import QDate
    from modules.core_network.client.views.dashboard_charts import amount_text

    current_day = work_now().date()
    day = current_day.isoformat()
    dates = {"start_date": day, "end_date": day, "include_hourly": True, "group_by": "hour"}
    turns = manager.call(Actions.STATS_VEHICLE_TURNS, **dates)
    customers = manager.call(Actions.STATS_RESIDENT_VS_VISITOR, **dates)
    revenue = manager.call(Actions.STATS_REVENUE, **dates)
    for action, expected in ((Actions.STATS_VEHICLE_TURNS, turns), (Actions.STATS_RESIDENT_VS_VISITOR, customers),
                             (Actions.STATS_REVENUE, revenue)):
        assert admin.call(action, **dates) == expected
        assert staff.request(action, **dates)["error_code"] == "FORBIDDEN"
        assert resident.request(action, **dates)["error_code"] == "FORBIDDEN"
        assert manager.request(action, **{**dates, "start_date": "invalid"})["error_code"] == "BAD_REQUEST"
        assert admin.request(action, **{**dates, "start_date": str(current_day + timedelta(days=1))})["error_code"] == "BAD_REQUEST"

    payments = manager.call(Actions.BILLING_LIST_COLLECTED, tu_ngay=day, den_ngay=day)["items"]
    assert {row["hinh_thuc_thanh_toan"] for row in payments} >= {"tien_mat", "chuyen_khoan_qr"}
    assert Decimal(str(revenue["doanh_thu_cu_dan"])) == sum(Decimal(str(row["so_tien_thanh_toan"])) for row in payments)
    assert customers["tong_cu_dan"] + customers["tong_vang_lai"] == turns["tong_luot_vao"]

    win = windows["manager"]
    win.select_page("1.8_stats")
    stats = win.get_page("1.8_stats")
    stats.cbo_zone.setCurrentIndex(0)
    stats.cbo_vehicle_type.setCurrentIndex(0)
    stats.btn_today.click()
    assert stats.card_turns.lbl_value.text() == f"{turns['tong_luot_vao']} / {turns['tong_luot_ra']}"
    assert stats.card_ratio.lbl_value.text() == f"{customers['tong_cu_dan']} / {customers['tong_vang_lai']}"
    cars = customers["cu_dan_oto"] + customers["vang_lai_oto"]
    motos = customers["cu_dan_xemay"] + customers["vang_lai_xemay"]
    assert stats.card_vehicle_mix.lbl_value.text() == f"{cars} / {motos}"
    total = Decimal(str(revenue["tong_doanh_thu"]))
    assert stats.card_rev_total.lbl_value.text() == amount_text(total) == stats.tbl_revenue.item(0, 3).text()
    yesterday = str(current_day - timedelta(days=1))
    prior = manager.call(Actions.STATS_REVENUE, start_date=yesterday, end_date=yesterday, group_by="hour")
    delta = total - Decimal(str(prior["tong_doanh_thu"]))
    assert stats.card_rev_change.lbl_value.text() == ("+" if delta > 0 else "") + amount_text(delta)
    assert stats.tbl_turns.item(0, 3).text() == f"{turns['tong_luot']:,}".replace(",", ".")
    assert stats.tbl_compare.item(0, 3).text() == f"{customers['tong_cu_dan']:,}".replace(",", ".")
    assert stats.tbl_compare.item(0, 6).text() == f"{customers['tong_vang_lai']:,}".replace(",", ".")

    admin_win = windows["admin"]
    admin_win.select_page("4.7_finance_ro")
    admin_tabs = admin_win.get_page("4.7_finance_ro").child_widget
    admin_tabs.setCurrentIndex(0)
    readonly = admin_tabs.currentWidget()
    assert readonly.read_only and hasattr(readonly, "revenue_plot") and not hasattr(readonly, "cbo_group")
    readonly.dt_start.setDate(QDate.fromString(day, "yyyy-MM-dd"))
    readonly.dt_end.setDate(readonly.dt_start.date())
    assert readonly.card_rev_total.lbl_value.text() == amount_text(total)
    assert readonly.tbl_revenue.item(0, 3).text() == amount_text(total)

    archive = current_day - timedelta(days=45)
    day_end = datetime.combine(archive, clock_time(15, 30))
    with psycopg.connect(build_conninfo(), dbname=dbname) as db:
        for zone, car, motorcycle, fee in (("OTO_C", 1, 0, 23000), ("KHU_A", 0, 1, 18000)):
            db.execute("""
                INSERT INTO bao_cao_luot_va_thu_phi (ma_nhan_vien, ma_khu_vuc, ngay_ghi_nhan, ca_lam_viec,
                                                    so_luot_oto_vang_lai, so_luot_xemay_vang_lai, tong_tien_thu_vang_lai)
                VALUES (%s, %s, %s, 'ca_sang', %s, %s, %s)
            """, (staff_id, zone, archive, car, motorcycle, fee))
        for stay, plate, zone, kind, shift, fee, entry in (
            ("AUDIT-CA-CHIEU", "30A-700.01", "OTO_C", "O_TO", "ca_chieu", Decimal("47000.25"), day_end - timedelta(days=1)),
            ("AUDIT-CA-SANG", "59A1-700.02", "KHU_A", "XE_MAY", "ca_sang", Decimal("18000"), day_end - timedelta(hours=9)),
        ):
            db.execute("""
                INSERT INTO giao_dich_ra_theo_ca (ma_luot_gui, ma_ca_lam_viec, ma_nhan_vien, thoi_gian_ra, tien_thu, chi_tiet)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (stay, stay, staff_id, day_end, fee, Jsonb({"loai_khach": "vang_lai", "bien_so_xe": plate,
                    "ma_khu_vuc": zone, "ma_loai_xe": kind, "ca_lam_viec": shift, "thoi_gian_vao": entry.isoformat()})))

    archived = {"start_date": str(archive), "end_date": str(archive), "include_hourly": True}
    for peer in (manager, admin):
        hourly = peer.call(Actions.STATS_REVENUE, **archived, group_by="hour")
        daily = peer.call(Actions.STATS_REVENUE, **archived, group_by="day")
        assert hourly["doanh_thu_vang_lai"] == daily["doanh_thu_vang_lai"] == 88000.25
        assert hourly["doanh_thu_vang_lai_chua_ro_gio"] == 23000
        scoped = peer.call(Actions.STATS_REVENUE, **archived, ma_khu_vuc="OTO_C", ma_loai_xe="O_TO")
        assert scoped["doanh_thu_vang_lai"] == 70000.25
        turns = peer.call(Actions.STATS_VEHICLE_TURNS, **archived)
        assert turns["tong_luot_vao"] == 1 and turns["tong_luot_ra"] == 3
        customers = peer.call(Actions.STATS_RESIDENT_VS_VISITOR, **archived)
        assert customers["tong_vang_lai"] == customers["vang_lai_xemay"] == 1


def check_history_views(staff, manager, admin, gate, image, exit_image=None):
    closed = exit_image is not None
    plate, stay_id = gate["bien_so_xe"], gate["ma_luot_gui"]
    search = plate.replace(".", "").replace("-", "")
    vehicle, = staff.call(Actions.GATE_LOOKUP_VEHICLE, search_plate=search, include_images=False)["items"]
    staff_turn, = [turn for turn in vehicle["history"] if turn["ma_luot_gui"] == stay_id]
    common_fields = ("ma_luot_gui", "loai_khach", "ma_khu_vuc", "ma_vi_tri", "thoi_gian_vao")
    assert all((staff_turn[key] or "") == (gate.get(key) or "") for key in common_fields)
    assert staff_turn["tien_thu"] == gate.get("tien_thu")
    assert staff_turn["thoi_gian_ra"] == (gate.get("thoi_gian_ra") or "")
    for operator in (manager, admin):
        entries = operator.call(Actions.HISTORY_ENTRIES, bien_so_xe=search, include_images=False)["items"]
        entry, = [turn for turn in entries if turn["ma_luot_gui"] == stay_id]
        assert all((entry[key] or "") == (gate.get(key) or "") for key in common_fields)
        assert entry["tien_thu"] == gate.get("tien_thu")
        assert entry["thoi_gian_ra"] == (gate.get("thoi_gian_ra") or "")
        exits = operator.call(Actions.HISTORY_EXITS, bien_so_xe=plate, include_images=False)["items"]
        matching_exits = [turn for turn in exits if turn["ma_luot_gui"] == stay_id]
        assert len(matching_exits) == int(closed)
        if closed:
            assert matching_exits[0]["thoi_gian_ra"] == gate["thoi_gian_ra"]
            assert matching_exits[0]["tien_thu"] == gate["tien_thu"]
    for operator in (staff, manager, admin):
        details = operator.call(Actions.HISTORY_SESSION_DETAIL, ma_luot_gui=stay_id)["session"]
        assert base64.b64decode(details["anh_vao"]) == base64.b64decode(image)
        if closed:
            assert base64.b64decode(details["anh_ra"]) == base64.b64decode(exit_image)
        else:
            assert not details["anh_ra"]


def check_monitor_allocation(window, resident, resident_fleet, manager, staff, admin, image, slot_code):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QProgressBar, QPushButton, QSplitter
    from modules.auth_infra_billing.client.views.infra_pricing_view import SlotFormDialog
    from modules.vehicle_slots.client.views.resident_garage_scene import ResidentGarageScene
    from modules.vehicle_slots.client.views.vehicle_view import VehiclePhotoPanel

    window.select_page("1.5_pricing")
    pricing = window.get_page("1.5_pricing")
    assert pricing.tbl_pricing.rowCount() > 0
    assert not hasattr(pricing, "tbl_zones") and not hasattr(pricing, "tbl_slots")
    check_pricing_details(pricing)

    window.select_page("1.6_monitor")
    monitor = window.get_page("1.6_monitor")
    assert "1.9_history" not in window.page_keys()
    assert [monitor.tabs.tabText(index) for index in range(monitor.tabs.count())] == [
        "Sơ đồ bãi xe", "Quản lý khu vực", "Quản lý vị trí đỗ", "Lịch sử vào/ra",
    ]
    monitor.tabs.setCurrentIndex(1)
    zones_panel = monitor.tabs.currentWidget()
    zone_count = zones_panel.tbl_zones.rowCount()
    assert zone_count == 6 and not hasattr(zones_panel, "btn_zone_refresh")
    assert {row["ma_khu_vuc"] for row in zones_panel._zones} == {
        "OTO_A", "OTO_B", "OTO_C", "KHU_A", "KHU_B_XE_MAY", "KHU_C_XE_MAY",
    }
    assert {"HAM_B1", "KHU_C"} <= {row["ma_khu_vuc"] for row in manager.call(Actions.INFRA_LIST_ZONES)["items"]}
    search = next(action for action in zones_panel.txt_zone_kw.actions() if action.text() == "Tìm khu vực")
    assert not search.icon().isNull()
    zones_panel.txt_zone_kw.setText("OTO_A")
    search.trigger()
    assert zones_panel.tbl_zones.rowCount() == 1
    assert zones_panel.tbl_zones.item(0, 0).text() == "OTO_A"
    zones_panel.txt_zone_kw.setText("HAM_B1")
    search.trigger()
    assert zones_panel.tbl_zones.rowCount() == 0
    zones_panel.txt_zone_kw.clear()
    zones_panel.txt_zone_kw.returnPressed.emit()
    assert zones_panel.tbl_zones.rowCount() == zone_count
    check_zone_detail_actions(zones_panel, manager, staff, admin, image)
    monitor.tabs.setCurrentIndex(2)
    slots_panel = monitor.tabs.currentWidget()
    zone_filter = slots_panel.cbo_slot_zone
    assert [zone_filter.itemText(i) for i in range(zone_filter.count())] == [
        "Tất cả khu vực", "Hầm A", "Hầm B", "Hầm C", "Khu A", "Khu B", "Khu C",
    ]
    zone_filter.setCurrentIndex(zone_filter.findData("KHU_A"))
    assert slots_panel.tbl_slots.rowCount() == 0
    zone_filter.setCurrentIndex(zone_filter.findData("OTO_B"))
    assert slots_panel.tbl_slots.rowCount() == 10
    zone_filter.setCurrentIndex(0)
    add_form = SlotFormDialog(zones=slots_panel._zones, parent=slots_panel)
    assert [add_form.cbo_zone.itemText(i) for i in range(add_form.cbo_zone.count())] == ["Hầm A", "Hầm B", "Hầm C"]
    assert add_form.cbo_zone.currentIndex() == -1
    add_form.cbo_zone.setCurrentIndex(add_form.cbo_zone.findData("OTO_B"))
    assert add_form.get_payload()["ma_khu_vuc"] == "OTO_B" and "nhom_vi_tri" not in add_form.get_payload()
    add_form.deleteLater()
    assert not manager.request(Actions.INFRA_CREATE_SLOT, ma_vi_tri="XM-01", ma_khu_vuc="KHU_A")["ok"]
    assert all(row["ma_khu_vuc"] not in {"HAM_B1", "KHU_C"} for row in slots_panel._slots)
    table = slots_panel.tbl_slots
    header = table.horizontalHeader()
    assert not header.sectionsMovable()
    assert table.horizontalHeaderItem(3).text() == "Biển số"
    assert all(header.sectionResizeMode(i) != header.ResizeMode.Interactive for i in range(table.columnCount()))
    car_row = next(i for i, row in enumerate(slots_panel._slots) if row["ma_vi_tri"] == "B-01")
    assert table.item(car_row, 3).text() == "51H-888.99"
    slots_panel.txt_slot_kw.setText("888")
    QTest.keyClick(slots_panel.txt_slot_kw, Qt.Key.Key_Return)
    assert table.rowCount() == 1 and table.item(0, 0).text() == "B-01"
    car_row = 0
    item = table.item(car_row, 0)
    table.scrollToItem(item)
    QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualItemRect(item).center())
    car_detail = slots_panel.slot_detail
    assert car_detail is not None
    assert car_detail.fields["bien_so_xe"].text() == "51H-888.99"
    assert car_detail.fields["ten_hang_dong_xe"].text() == "Toyota Camry 2.5Q"
    assert car_detail.fields["mau_xe"].text() == "Đen"
    assert car_detail.fields["loai_khach"].text() == "Cư dân"
    assert car_detail.fields["ma_can_ho"].text() == "A1-01"
    assert car_detail.fields["ten_chu_xe"].text() != "—" and car_detail.fields["so_dien_thoai"].text() != "—"
    photos = car_detail.findChild(VehiclePhotoPanel)
    assert photos is not None and not photos.btn_photo.icon().isNull() and not photos.btn_docs.icon().isNull()
    assert "(2)" in photos.docs_caption.text()
    car_detail.reject()
    slots_panel.txt_slot_kw.clear()
    slots_panel.txt_slot_kw.returnPressed.emit()
    slot_row = next(row for row in slots_panel._slots if row["ma_vi_tri"] == slot_code)
    apartment = slot_row["can_ho_so_huu"]
    assert apartment
    assert slots_panel.cbo_slot_zone.findData(slot_row["ma_khu_vuc"]) >= 0
    monitor.tabs.setCurrentIndex(0)
    scene = monitor.scene_3d
    assert isinstance(scene, ResidentGarageScene)
    assert not hasattr(monitor, "cbo_list_mode")
    assert not hasattr(monitor, "btn_revoke_slot")
    assert monitor.txt_plate.actions() and not monitor.txt_plate.actions()[0].icon().isNull()
    assert monitor.txt_plate.maximumWidth() == 330
    assert not monitor.tabs.currentWidget().findChildren(QSplitter)
    zone_names = [monitor.cbo_zone.itemText(i) for i in range(5, monitor.cbo_zone.count())]
    assert zone_names == ["Hầm A", "Hầm B", "Hầm C", "Khu A", "Khu B", "Khu C"]
    assert "KHU_A" in scene.targets and slot_code in scene.registered_bays
    summary = monitor._overview_data["summary"]
    totals = summary["operational"]
    assert summary["tong_suc_chua"] == 410 and totals["capacity"] == 390
    assert totals["stopped"] == 1
    assert totals["capacity"] == sum(totals[key] for key in ("occupied", "free", "assigned", "stopped"))
    card_specs = [("capacity", "Sức chứa"), ("occupied", "Đang gửi"), ("free", "Chỗ trống"),
                  ("assigned", "Đã cấp, chưa có xe"), ("stopped", "Ngừng dùng")]
    assert monitor.capacity_cards_layout.count() == len(card_specs)
    for index, (key, title) in enumerate(card_specs):
        card = monitor.capacity_cards_layout.itemAt(index).widget()
        bar = card.findChild(QProgressBar)
        assert card.lbl_title.text() == title and card.lbl_value.text() == str(totals[key])
        assert bar.maximum() == 390 and bar.value() == (389 if key == "capacity" else totals[key])
    slot = next(row for row in monitor._overview_data["slots"] if row["ma_vi_tri"] == slot_code)
    allocation_id = slot["ma_phan_bo"]
    assert allocation_id and slot["can_ho_duoc_cap"] == apartment and not slot["dang_trong_bai"]
    old_quota = resident.call(Actions.VEHICLE_RESIDENT_LIST)["quota"]["so_cho_oto_mua_them"]

    monitor.cbo_zone.setCurrentIndex(monitor.cbo_zone.findText("Đã đăng ký xe"))
    assert slot_code in scene.targets and scene.registered_bays == set(scene.targets)
    monitor.txt_plate.setText(slot_code)
    assert monitor.tbl_detail.rowCount() == 1 and monitor.tbl_detail.item(0, 0).text() == slot_code
    monitor.txt_plate.clear()
    monitor.cbo_zone.setCurrentIndex(monitor.cbo_zone.findData(slot["ma_khu_vuc"]))
    assert set(scene.targets) == {row["ma_vi_tri"] for row in monitor._overview_data["slots"]
                                  if row["ma_khu_vuc"] == slot["ma_khu_vuc"]}
    hall = next(zone for zone in totals["zones"] if zone["code"] == slot["ma_khu_vuc"])
    assert monitor._capacity_cards["capacity"][0].lbl_value.text() == str(hall["capacity"])
    assert monitor._capacity_cards["free"][1].maximum() == hall["capacity"]
    QApplication.processEvents()
    scene.grab()
    point = scene._project(*scene.targets[slot_code][:2])[0].toPoint()
    QTest.mouseClick(scene, Qt.MouseButton.LeftButton, pos=point)
    assert monitor.tbl_detail.item(monitor.tbl_detail.currentRow(), 0).text() == slot_code
    monitor.txt_plate.setText("Không khớp")
    QTest.mouseClick(scene, Qt.MouseButton.LeftButton, pos=point)
    assert not monitor.txt_plate.text()

    monitor.tabs.setCurrentIndex(2)
    assert {button.text() for button in slots_panel.findChildren(QPushButton) if button.isVisible()} == {"Thêm vị trí"}
    slots_panel.txt_slot_kw.setText(slot_code)
    search = next(action for action in slots_panel.txt_slot_kw.actions() if action.text() == "Tìm vị trí")
    assert not search.icon().isNull()
    search.trigger()
    assert slots_panel.tbl_slots.rowCount() == 1
    table = slots_panel.tbl_slots
    QApplication.processEvents()
    QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualItemRect(table.item(0, 0)).center())
    details = slots_panel.slot_detail
    assert details is not None and details.fields["ma_vi_tri"].text() == slot_code
    assert details.fields["can_ho_so_huu"].text() == apartment
    assert {button.text() for button in details.findChildren(QPushButton)} == {
        "Đóng", "Sửa vị trí", "Ngừng hoạt động", "Kích hoạt lại", "Thu hồi",
    }

    def edit_slot(dialog):
        dialog.txt_name.setText("Vị trí kiểm thử")
        return QDialog.DialogCode.Accepted

    with patch.object(SlotFormDialog, "exec", edit_slot):
        details.btn_edit.click()
    assert table.item(0, 2).text() == details.card.subtitle_label.text() == "Vị trí kiểm thử"
    details.reason.setText("   ")
    assert not details.btn_stop.isEnabled() and not details.btn_revoke.isEnabled()
    assert not manager.request(Actions.INFRA_DEACTIVATE_SLOT, ma_vi_tri=slot_code, ly_do_ngung=" ")["ok"]
    details.reason.setText("  Sơn lại vạch đỗ  ")
    details.btn_stop.click()
    assert details.fields["ly_do_ngung"].text() == "Sơn lại vạch đỗ"
    assert not details.reason.text() and not details.btn_stop.isEnabled() and not details.btn_start.isEnabled()
    assert not manager.request(Actions.INFRA_ACTIVATE_SLOT, ma_vi_tri=slot_code)["ok"]
    details.reason.setText("  Hoàn tất sơn vạch  ")
    details.btn_start.click()
    assert details.status.text() == "Đã phân chỗ" and not details.btn_start.isEnabled()
    assert details.fields["ly_do_hoat_dong_lai"].text() == "Hoàn tất sơn vạch"
    assert not details.reason.text() and not details.btn_revoke.isEnabled()
    assert not manager.request(Actions.ALLOCATION_REVOKE, ma_phan_bo=allocation_id)["ok"]
    details.reason.setText("  Cư dân trả ô đỗ  ")
    details.btn_revoke.click()
    updated_slot_row = next(row for row in slots_panel._slots if row["ma_vi_tri"] == slot_code)
    assert updated_slot_row["can_ho_so_huu"] is None and updated_slot_row["trang_thai_vi_tri"] == "trong"
    assert details.status.text() == "Trống" and not details.btn_revoke.isEnabled()
    details.reject()

    monitor.tabs.setCurrentIndex(0)
    updated = next(row for row in monitor._overview_data["slots"] if row["ma_vi_tri"] == slot_code)
    assert updated["ma_phan_bo"] is None and updated["trang_thai_vi_tri"] == "trong"
    assert slot_code not in scene.registered_bays
    assert monitor.tbl_detail.item(monitor.tbl_detail.currentRow(), 0).text() == slot_code
    assert monitor._capacity_cards["free"][1].value() == hall["free"] + 1
    assert monitor._capacity_cards["assigned"][1].value() == hall["assigned"] - 1
    history = manager.call(Actions.SLOT_REQUEST_MANAGER_LIST, include_revoked=True)["allocations"]
    revoked = next(row for row in history if row["ma_phan_bo"] == allocation_id)
    assert revoked["trang_thai_su_dung"] == "da_thu_hoi" and revoked["ly_do_thu_hoi"] == "Cư dân trả ô đỗ"
    assert resident.call(Actions.VEHICLE_RESIDENT_LIST)["quota"]["so_cho_oto_mua_them"] == old_quota - 1
    wait_for_live_update(lambda: not any(row["ma_vi_tri"] == slot_code for row in resident_fleet._unassigned_car_slots))
    monitor.cbo_zone.setCurrentIndex(0)
    return monitor


def check_pricing_consistency(staff_window, manager, staff, resident, admin, guest_plate, paid_invoice_id):
    today = work_now().date()
    old_month = (today.replace(day=1) - timedelta(days=1)).strftime("%m/%Y")
    new_month = (today.replace(day=1) + timedelta(days=32)).strftime("%m/%Y")
    default_group = "cho_oto_mac_dinh"
    old_rate = resident.call(Actions.SLOT_REQUEST_RESIDENT_DATA)["pricing"][default_group]
    manager.call(Actions.BILLING_GENERATE_MONTHLY, ky_thu_thang_nam=old_month)
    upcoming = next(row for row in resident.call(Actions.BILLING_MY_INVOICES)["items"] if row["ky_thu_thang_nam"] == old_month)
    original = manager.call(Actions.BILLING_GET_INVOICE_DETAIL, ma_hoa_don=upcoming["ma_hoa_don"])
    settled = manager.call(Actions.BILLING_GET_RECEIPT, ma_hoa_don=paid_invoice_id)

    monthly = dict(ma_loai_xe="O_TO", nhom_ap_dung=default_group, don_vi_tinh="thang")
    wrong_unit = dict(monthly, don_vi_tinh="gio")
    assert not manager.request(Actions.PRICING_CREATE, **wrong_unit, muc_phi=1000)["ok"]
    price = manager.call(Actions.PRICING_CREATE, **monthly, muc_phi=0)["pricing"]
    price_id = price["ma_bang_gia"]
    assert resident.call(Actions.SLOT_REQUEST_RESIDENT_DATA)["pricing"][default_group] == 0
    manager.call(Actions.BILLING_GENERATE_MONTHLY, ky_thu_thang_nam=old_month)
    assert manager.call(Actions.BILLING_GET_INVOICE_DETAIL, ma_hoa_don=upcoming["ma_hoa_don"]) == original

    manager.call(Actions.PRICING_UPDATE, ma_bang_gia=price_id, muc_phi=1123456.75)
    manager.call(Actions.BILLING_GENERATE_MONTHLY, ky_thu_thang_nam=new_month)
    fresh = next(row for row in resident.call(Actions.BILLING_MY_INVOICES)["items"] if row["ky_thu_thang_nam"] == new_month)
    detail = resident.call(Actions.BILLING_GET_INVOICE_DETAIL, ma_hoa_don=fresh["ma_hoa_don"])
    assert Decimal(str(detail["breakdown"][0]["don_gia"])) == Decimal("1123456.75")
    for peer in (staff, manager, admin):
        assert peer.call(Actions.BILLING_GET_INVOICE_DETAIL, ma_hoa_don=fresh["ma_hoa_don"]) == detail
    for peer in (staff, resident, manager, admin):
        rows = peer.call(Actions.PRICING_LIST, nhom_ap_dung=default_group)["items"]
        shown = next(row for row in rows if row["ma_bang_gia"] == price_id)
        assert Decimal(str(shown["muc_phi"])) == Decimal("1123456.75")
        assert shown["trang_thai_hieu_luc"] == "dang_ap_dung"

    qr = resident.call(Actions.BILLING_CREATE_QR_PAYMENT, ma_hoa_don=fresh["ma_hoa_don"])
    qr_amount = qr["ma_qr"].split("|TIEN=", 1)[1].split("|", 1)[0]
    assert Decimal(qr_amount) == Decimal(str(qr["so_tien_thanh_toan"]))
    transaction = admin.call(Actions.BILLING_GET_TRANSACTION_DETAIL, ma_giao_dich=qr["ma_giao_dich"])
    assert Decimal(str(transaction["applied_rates"][default_group])) == Decimal("1123456.75")

    stopped = manager.call(Actions.PRICING_DEACTIVATE, ma_bang_gia=price_id)["pricing"]
    assert manager.call(Actions.PRICING_DEACTIVATE, ma_bang_gia=price_id)["pricing"] == stopped
    assert resident.call(Actions.SLOT_REQUEST_RESIDENT_DATA)["pricing"][default_group] == old_rate
    assert manager.call(Actions.BILLING_GET_RECEIPT, ma_hoa_don=paid_invoice_id) == settled
    manager.call(Actions.BILLING_GENERATE_MONTHLY, ky_thu_thang_nam=new_month)
    after_stop = resident.call(Actions.BILLING_GET_INVOICE_DETAIL, ma_hoa_don=fresh["ma_hoa_don"])
    assert after_stop["invoice"] == detail["invoice"] and after_stop["breakdown"] == detail["breakdown"]
    assert admin.call(Actions.BILLING_GET_TRANSACTION_DETAIL, ma_giao_dich=qr["ma_giao_dich"]) == transaction

    original_quote = staff.call(Actions.GATE_OUT_CHECK, bien_so=guest_plate)
    visitor = dict(ma_loai_xe="O_TO", nhom_ap_dung="khach_vang_lai", don_vi_tinh="gio")
    daily = dict(visitor, don_vi_tinh="thang")
    daily_rate = manager.call(Actions.PRICING_CREATE, **daily, muc_phi=42000)["pricing"]
    daily_quote = staff.call(Actions.GATE_OUT_CHECK, bien_so=guest_plate)
    assert daily_quote["don_gia"] == 42000 and "24 giờ/ngày" in daily_quote["cong_thuc_text"]
    manager.call(Actions.PRICING_DEACTIVATE, ma_bang_gia=daily_rate["ma_bang_gia"])
    scheduled = manager.call(Actions.PRICING_CREATE, **visitor, muc_phi=50000,
                             thoi_gian_bat_dau=(today + timedelta(days=1)).isoformat())["pricing"]
    rates = manager.call(Actions.PRICING_LIST, nhom_ap_dung="khach_vang_lai")["items"]
    scheduled_row = next(row for row in rates if row["ma_bang_gia"] == scheduled["ma_bang_gia"])
    assert scheduled_row["trang_thai_hieu_luc"] == "cho_ap_dung"
    assert staff.call(Actions.GATE_OUT_CHECK, bien_so=guest_plate)["don_gia"] == original_quote["don_gia"]
    staff_window.select_page("2.3_gate_out")
    gate = staff_window.get_page("2.3_gate_out")
    gate.apply_out_check_data(original_quote)
    rate = manager.call(Actions.PRICING_CREATE, **visitor, muc_phi=31000.75)["pricing"]
    for peer in (manager, admin):
        visitor_price = peer.call(Actions.DASHBOARD_SUMMARY)["visitor_prices"]["O_TO"]
        assert visitor_price["ma_bang_gia"] == rate["ma_bang_gia"]
        assert Decimal(str(visitor_price["muc_phi"])) == Decimal("31000.75")
    quote = staff.call(Actions.GATE_OUT_CHECK, bien_so=guest_plate)
    assert Decimal(str(quote["don_gia"])) == Decimal("31000.75")
    assert Decimal(str(quote["so_tien_phai_thu"])) != Decimal(str(original_quote["so_tien_phai_thu"]))
    assert "31,000.75" in quote["cong_thuc_text"]
    assert Decimal(quote["qr_payload"].split("|")[-2]) == Decimal(str(quote["so_tien_phai_thu"]))
    stale = staff.request(Actions.GATE_OUT_CONFIRM, bien_so=guest_plate,
                          so_tien_du_kien=original_quote["so_tien_phai_thu"])
    assert not stale["ok"] and stale["error_code"] == "GATE_FEE_CHANGED"
    gate.btn_confirm_exit.click()
    assert gate._out_data["so_tien_phai_thu"] == quote["so_tien_phai_thu"]
    assert gate.btn_confirm_exit.isEnabled() and gate.badge_barrier.text() == "ĐANG ĐÓNG"
    assert gate.lbl_fee_amount.text() == f"{quote['so_tien_phai_thu']:,.2f} VNĐ"
    manager.call(Actions.PRICING_DEACTIVATE, ma_bang_gia=rate["ma_bang_gia"])
    manager.call(Actions.PRICING_DEACTIVATE, ma_bang_gia=scheduled["ma_bang_gia"])
    restored = staff.call(Actions.GATE_OUT_CHECK, bien_so=guest_plate)
    assert restored["don_gia"] == original_quote["don_gia"]


def check_pricing_details(view):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QHeaderView, QLabel, QPushButton
    from modules.auth_infra_billing.client.views.infra_pricing_view import PricingFormDialog

    assert [button.text() for button in view.findChildren(QPushButton)] == ["Tạo bảng giá"]
    assert not view.btn_price_add.icon().isNull()
    assert view.tbl_pricing.font().family() == "Times New Roman"
    original = {price["ma_bang_gia"] for price in view._pricings}

    def create(dialog):
        dialog.spn_fee.ensurePolished()
        assert not dialog.windowIcon().isNull() and dialog.spn_fee.font().family() == "Times New Roman"
        dialog.cbo_type.setCurrentIndex(dialog.cbo_type.findData("O_TO"))
        dialog.cbo_group.setCurrentIndex(dialog.cbo_group.findData("khach_vang_lai"))
        dialog.cbo_unit.setCurrentIndex(dialog.cbo_unit.findData("gio"))
        dialog.spn_fee.setValue(0)
        return QDialog.DialogCode.Accepted

    with patch.object(PricingFormDialog, "exec", create):
        view.btn_price_add.click()
    created, = (price for price in view._pricings if price["ma_bang_gia"] not in original)
    price_id = created["ma_bang_gia"]
    table = view.tbl_pricing
    row = next(i for i, price in enumerate(view._pricings) if price["ma_bang_gia"] == price_id)
    assert [table.item(row, col).text() for col in (1, 2, 3, 4)] == ["Ô tô", "Khách vãng lai", "Giờ", "0 đ"]
    header = table.horizontalHeader()
    assert not header.sectionsMovable() and table.textElideMode() == Qt.TextElideMode.ElideNone
    for column in range(table.columnCount()):
        assert header.sectionResizeMode(column) == QHeaderView.ResizeMode.Fixed
        assert table.columnWidth(column) >= table.sizeHintForColumn(column)
    table.scrollToItem(table.item(row, 0))
    QApplication.processEvents()
    QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualItemRect(table.item(row, 0)).center())
    detail = view.pricing_detail
    assert detail.isVisible() and detail.pricing["ma_bang_gia"] == price_id
    assert not detail.windowIcon().isNull() and detail.status.font().family() == "Times New Roman"
    assert detail.status.text() == "Đang áp dụng"
    active_style = detail.status.styleSheet()
    assert {button.text() for button in detail.findChildren(QPushButton)} == {"Đóng", "Sửa bảng giá", "Ngừng áp dụng"}

    def edit(dialog):
        assert dialog.spn_fee.value() == 0
        dialog.spn_fee.setValue(45000.25)
        return QDialog.DialogCode.Accepted

    with patch.object(PricingFormDialog, "exec", edit):
        detail.btn_edit.click()
    assert detail.fields["muc_phi"].text() == table.item(row, 4).text() == "45.000,25 đ"
    detail.btn_stop.click()
    stopped_row = next(i for i, price in enumerate(view._pricings) if price["ma_bang_gia"] == price_id)
    badge = table.cellWidget(stopped_row, 6).findChild(QLabel)
    assert detail.status.text() == badge.text() == "Ngừng áp dụng"
    assert detail.status.styleSheet() != active_style and not detail.btn_stop.isEnabled()
    assert detail.fields["thoi_gian_ket_thuc"].text() != "—"
    detail.reject()

    view.cbo_price_status.setCurrentIndex(view.cbo_price_status.findData("dang_ap_dung"))
    assert all(price["ma_bang_gia"] != price_id for price in view._pricings)
    view.cbo_price_status.setCurrentIndex(view.cbo_price_status.findData("ngung_ap_dung"))
    assert any(price["ma_bang_gia"] == price_id for price in view._pricings)
    view.cbo_price_status.setCurrentIndex(0)


def check_zone_detail_actions(panel, manager, staff, admin, image):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QPushButton
    from modules.auth_infra_billing.client.views.infra_pricing_view import ZoneFormDialog

    table = panel.tbl_zones
    assert {button.text() for button in panel.findChildren(QPushButton) if not button.isHidden()} == {"Thêm khu vực"}
    assert {table.item(index, 2).text() for index in range(table.rowCount())} == {"Ô tô", "Xe máy"}

    def open_zone():
        QApplication.processEvents()
        row = next(index for index, zone in enumerate(panel._zones) if zone["ma_khu_vuc"] == "OTO_C")
        item = table.item(row, 1)
        table.scrollToItem(item)
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualItemRect(item).center())
        dialog = panel.zone_detail
        assert dialog is not None and dialog.zone["ma_khu_vuc"] == "OTO_C"
        assert table.cellWidget(row, 5).text() == dialog.status.text()
        return dialog

    dialog = open_zone()
    original = dialog.zone["ten_khu_vuc"]
    active_style = dialog.status.styleSheet()
    assert dialog.status.text() == "Đang hoạt động" and dialog.fields["ma_loai_xe"].text() == "Ô tô"
    assert dialog.btn_edit.text() == "Sửa khu vực"
    assert dialog.btn_stop.text() == "Ngừng hoạt động" and not dialog.btn_stop.isEnabled()
    assert dialog.btn_start.text() == "Hoạt động lại" and not dialog.btn_start.isEnabled()

    def edit_name(form):
        form.txt_name.setText("Hầm C thử nghiệm")
        return QDialog.DialogCode.Accepted

    with patch.object(ZoneFormDialog, "exec", edit_name):
        dialog.btn_edit.click()
    dialog = open_zone()
    assert dialog.card.title_label.text() == "Hầm C thử nghiệm"
    dialog.reason.setText("   ")
    assert not dialog.btn_stop.isEnabled()
    assert not manager.request(Actions.INFRA_DEACTIVATE_ZONE, ma_khu_vuc="OTO_C", ly_do_ngung="   ")["ok"]
    assert not manager.request(Actions.INFRA_DEACTIVATE_ZONE, ma_khu_vuc="OTO_C", ly_do_ngung="x" * 256)["ok"]
    dialog.reason.setText("  Bảo trì khu vực  ")
    assert dialog.btn_stop.isEnabled()
    dialog.btn_stop.click()
    dialog = open_zone()
    assert dialog.status.text() == "Ngừng sử dụng" and dialog.status.styleSheet() != active_style
    assert dialog.fields["ly_do_ngung"].text() == "Bảo trì khu vực"
    assert not dialog.btn_stop.isEnabled() and not dialog.btn_start.isEnabled()
    row = next(i for i, zone in enumerate(panel._zones) if zone["ma_khu_vuc"] == "OTO_C")
    assert table.item(row, 6).text() == "Bảo trì khu vực"
    stopped_map = manager.call(Actions.MONITOR_OVERVIEW_MAP, include_capacity=True)
    stopped_zone = next(zone for zone in stopped_map["zones"] if zone["ma_khu_vuc"] == "OTO_C")
    assert stopped_zone["trang_thai_khu_vuc"] == "ngung_su_dung" and stopped_zone["ly_do_ngung"] == "Bảo trì khu vực"
    assert not any(zone["code"] == "OTO_C" for zone in stopped_map["summary"]["operational"]["zones"])
    assert not staff.request(Actions.GATE_IN_CONFIRM, bien_so="30A-989.01", ma_loai_xe="O_TO",
                             ma_vi_tri="C-01", gate_image_base64=image)["ok"]

    dialog.reason.setText("   ")
    assert not dialog.btn_start.isEnabled()
    assert not manager.request(Actions.INFRA_ACTIVATE_ZONE, ma_khu_vuc="OTO_C")["ok"]
    dialog.reason.setText("  Đã hoàn tất bảo trì  ")
    assert dialog.btn_start.isEnabled()

    dialog.btn_start.click()
    dialog = open_zone()
    assert dialog.status.text() == "Đang hoạt động" and dialog.zone["ly_do_ngung"] is None
    assert dialog.fields["ly_do_hoat_dong_lai"].text() == "Đã hoàn tất bảo trì"
    assert table.item(row, 6).text() == "Đã hoàn tất bảo trì"
    active_map = manager.call(Actions.MONITOR_OVERVIEW_MAP, include_capacity=True)
    active_zone = next(zone for zone in active_map["zones"] if zone["ma_khu_vuc"] == "OTO_C")
    assert active_zone["trang_thai_khu_vuc"] == "hoat_dong" and active_zone["ly_do_hoat_dong_lai"] == "Đã hoàn tất bảo trì"
    assert any(zone["code"] == "OTO_C" for zone in active_map["summary"]["operational"]["zones"])
    logs = admin.call(Actions.ADMIN_QUERY_LOGS, log_type="audit", doi_tuong="khu_vuc", keyword="OTO_C")["items"]
    reasons = {item["loai_thao_tac"]: item["gia_tri_moi"] for item in logs if item["ma_doi_tuong"] == "OTO_C"}
    assert reasons["NGUNG_KHU_VUC"]["ly_do_ngung"] == "Bảo trì khu vực"
    assert reasons["KICH_HOAT_KHU_VUC"]["ly_do_hoat_dong_lai"] == "Đã hoàn tất bảo trì"
    dialog.reject()
    manager.call(Actions.INFRA_UPDATE_ZONE, ma_khu_vuc="OTO_C", ten_khu_vuc=original)
    panel.refresh_zones()


def open_approval_request(approval, key, request_id):
    wait_for_live_update(lambda: any(item.get(key) == request_id for item in approval._requests))
    row = next(index for index, item in enumerate(approval._requests) if item.get(key) == request_id)
    approval.tbl_vehicle_reqs.cellClicked.emit(row, 0)
    return approval.request_dialog


def wait_for_live_update(predicate):
    from PySide6.QtTest import QTest

    deadline = time.monotonic() + 5
    while not predicate():
        assert time.monotonic() < deadline, "Trang đang mở không nhận được cập nhật TCP"
        QTest.qWait(20)


def open_live_windows(stack, port):
    from client.composition import create_main_window
    from modules.core_network.client.network.socket_client import SocketClient

    windows = {}
    for key, username, page in (
        ("resident", "cudan_b202", "3.2_my_vehicles"),
        ("manager", "quanly01", "1.4_slots"),
        ("staff", "nhanvien01", "2.5_lookup"),
        ("admin", "admin01", "4.5_dashboard_ro"),
    ):
        client = SocketClient(host="127.0.0.1", port=port)
        stack.callback(client.disconnect)
        assert client.connect_to_server()
        login = client.call(Actions.AUTH_LOGIN, {"ten_dang_nhap": username, "mat_khau": "123456"})
        assert login["ok"], login.get("error")
        window = create_main_window(login["data"], client)
        window.show()
        window.select_page(page)
        window.load_initial_data()
        stack.callback(window.close)
        windows[key] = window
    return windows
