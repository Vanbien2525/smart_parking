"""Bộ kiểm thử tự động toàn bộ Core Network, Protocol, Session, Logs, State, OTP, Handler & UI của Leader Biên."""

import base64
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtCore import QDate, QDateTime, QPointF, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QHeaderView, QLabel, QPushButton, QVBoxLayout, QWidget

from modules.auth_infra_billing.database.staff_schedule import work_now
from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.client.views.admin_views import (
    AdminAccountsView,
    AdminLogsView,
    AdminReadOnlyWrapper,
    AdminSessionsView,
    AdminSystemOverviewView,
)
from client.admin_window import AdminWindow
from modules.core_network.client.views.dashboard_charts import _revenue_curve
from modules.core_network.client.views.dashboard_view import DashboardView
from client.manager_window import ManagerWindow
from server.config import ServerConfig
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.services.otp_service import OTPService
from modules.core_network.server.network.router import Router
from modules.core_network.server.models.session_manager import ClientSession, SessionManager
from modules.core_network.server.network.socket_server import SocketServer
from modules.core_network.server.models.state_store import StateStore
from modules.core_network.server.controllers.admin import register_admin_routes
from modules.core_network.shared.constants import AuthResults, LogLevels, Roles
from modules.core_network.shared.protocol import Actions, PushEvents, make_request, recv_frame, send_frame
from modules.monitoring_notify_stats.client.theme.components import WrappedTableTextDelegate
from modules.core_network.shared.validators import (
    normalize_plate,
    save_base64_image,
    validate_cccd,
    validate_email,
    validate_phone,
    validate_plate,
)


def _wait_for_qt(predicate, timeout_ms: int) -> bool:
    deadline = time.monotonic() + timeout_ms / 1000
    while not predicate() and time.monotonic() < deadline:
        QTest.qWait(10)
    return predicate()


class _FakeDB:
    """Mock DB provider đơn giản phục vụ kiểm thử handler 1.1 và 4.2 không cần PostgreSQL."""

    def fetch_one(self, sql: str, params: tuple = ()) -> Dict[str, Any]:
        q = sql.lower()
        if q == "select 1 as ok":
            return {"ok": 1}
        if "from hoa_don_thang" in q:
            return {
                "tong_phai_thu": 5_000_000,
                "da_thu_cu_dan": 3_600_000,
                "con_no_cu_dan": 1_400_000,
                "so_hoa_don_da_thu": 3,
                "so_hoa_don_chua_thu": 1,
            }
        if "from bao_cao_luot_va_thu_phi" in q:
            return {"doanh_thu_vang_lai": 450_000}
        if "from giao_dich_thanh_toan" in q:
            return {"tong_giao_dich_thanh_cong": 3_600_000}
        if "from cu_dan" in q:
            return {"total": 3}
        if "from quan_ly_phuong_tien_ra_vao" in q:
            return {"so_luong": 7}
        if "from tai_khoan tk" in q:
            uid = params[0] if params else 1
            return {
                "ma_tai_khoan": uid,
                "ten_dang_nhap": "quanly01",
                "vai_tro": Roles.QUAN_LY.value,
                "trang_thai": "hoat_dong",
                "ly_do_khoa": None,
                "ho_ten": "Nguyễn Văn Quản Lý",
                "email": "ql@daotien.vn",
                "so_dien_thoai": "0909123456",
            }
        return {}

    def fetch_all(self, sql: str, _params: tuple = ()) -> List[Dict[str, Any]]:
        q = sql.lower()
        if "from yeu_cau_dang_ky_xe" in q:
            return [
                {
                    "ma_yeu_cau": 10,
                    "tong_cho_duyet": 27,
                    "nhom_yeu_cau": "dang_ky_xe",
                    "loai_yeu_cau": "dang_ky_moi",
                    "thoi_gian_gui": "2026-11-16T08:00:00",
                    "ten_cu_dan": "Trần Cư Dân",
                    "ma_can_ho": "A101",
                    "bien_so_xe": "51H-888.99",
                }
            ]
        if "from yeu_cau_mua_them_cho" in q:
            return []
        if "from khu_vuc" in q and "ngung_su_dung" not in q:
            return [
                {
                    "ma_khu_vuc": "HAM_B1",
                    "ten_khu_vuc": "Hầm B1 Ô tô",
                    "ma_loai_xe": "O_TO",
                    "tong_so_cho": 40,
                    "so_xe_dang_gui": 9,
                    "trang_thai_khu_vuc": "hoat_dong",
                }
            ]
        if "from vi_tri_do" in q and "group by" in q:
            if "group by ma_khu_vuc" in q:
                return [
                    {"ma_khu_vuc": "HAM_B1", "trang_thai_vi_tri": "trong", "so_luong": 28},
                    {"ma_khu_vuc": "HAM_B1", "trang_thai_vi_tri": "da_phan_cho", "so_luong": 2},
                    {"ma_khu_vuc": "HAM_B1", "trang_thai_vi_tri": "dang_co_xe", "so_luong": 9},
                    {"ma_khu_vuc": "HAM_B1", "trang_thai_vi_tri": "ngung_su_dung", "so_luong": 1},
                ]
            return [
                {"trang_thai_vi_tri": "trong", "so_luong": 30},
                {"trang_thai_vi_tri": "dang_co_xe", "so_luong": 9},
                {"trang_thai_vi_tri": "ngung_su_dung", "so_luong": 1},
            ]
        if "from tai_khoan tk" in q:
            return [
                {
                    "ma_tai_khoan": 2,
                    "ten_dang_nhap": "quanly01",
                    "vai_tro": "quan_ly",
                    "trang_thai": "hoat_dong",
                    "ly_do_khoa": None,
                    "ho_ten": "Nguyễn Văn Quản Lý",
                    "email": "ql@daotien.vn",
                }
            ]
        return []


class TestLeaderCore(unittest.TestCase):
    """Kiểm thử tích hợp lõi mạng, session, log, state, OTP, RBAC, handler & UI."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)
        self.file_logger = FileLogger(self.tmp_path / "logs")
        self.state_store = StateStore(self.tmp_path / "state" / "active_vang_lai.json")
        self.session_manager = SessionManager()
        self.router = Router(file_logger=self.file_logger)

    def tearDown(self) -> None:
        self.session_manager.close_all_connections()
        self.tmp_dir.cleanup()

    def test_01_framing_20_large_base64_packets(self) -> None:
        """Gửi liên tiếp 20 gói JSON chứa 200KB Base64 qua socketpair không dính/cắt gói."""
        sock_a, sock_b = socket.socketpair()
        try:
            blob_200kb = base64.b64encode(os.urandom(150_000)).decode("ascii")
            received: List[Dict[str, Any]] = []

            def _reader() -> None:
                for _ in range(20):
                    frame = recv_frame(sock_b)
                    if frame is not None:
                        received.append(frame)

            t = threading.Thread(target=_reader, daemon=True)
            t.start()

            for i in range(20):
                req = make_request("test.upload", {"seq": i, "image_b64": blob_200kb})
                send_frame(sock_a, req)

            t.join(timeout=10.0)
            self.assertEqual(len(received), 20)
            for idx, item in enumerate(received):
                self.assertEqual(item["payload"]["seq"], idx)
                self.assertEqual(len(item["payload"]["image_b64"]), len(blob_200kb))
        finally:
            sock_a.close()
            sock_b.close()

    def test_02_validators_and_base64_save(self) -> None:
        """Kiểm tra chuẩn hóa biển số VN, validate thông tin và lưu ảnh Base64."""
        self.assertEqual(normalize_plate("51h88899"), "51H-888.99")
        self.assertEqual(normalize_plate("59a112345"), "59A1-123.45")
        self.assertTrue(validate_plate("51H-888.99", "O_TO")[0])
        self.assertTrue(validate_plate("59A1-123.45", "XE_MAY")[0])
        self.assertFalse(validate_plate("ABC", "O_TO")[0])
        self.assertTrue(validate_email("bien.leader@daotien.vn"))
        self.assertTrue(validate_phone("0909123456"))
        self.assertTrue(validate_cccd("079200012345"))

        b64 = base64.b64encode(b"\xff\xd8\xff\xe0FAKE_JPEG_DATA").decode("ascii")
        saved = save_base64_image(b64, self.tmp_path / "uploads", prefix="cavet_51H")
        self.assertTrue(Path(saved).is_file())

    def test_03_concurrent_request_response_and_server_push(self) -> None:
        """Client gửi 10 request liên tiếp trong khi Server bắn xen kẽ 3 gói PUSH."""
        _app = QApplication.instance() or QApplication([])

        def _echo(_sess: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
            return {"seq": payload.get("seq")}

        self.router.register("test.echo", _echo, is_mutation=False, require_auth=False)

        srv = SocketServer(
            "127.0.0.1",
            0,
            router=self.router,
            session_manager=self.session_manager,
            file_logger=self.file_logger,
        )
        srv.start_in_thread()
        client = SocketClient("127.0.0.1", srv.bound_port)
        pushes: List[tuple[str, Dict[str, Any]]] = []
        client.push_received.connect(lambda ev, d: pushes.append((ev, d)))

        try:
            self.assertTrue(client.connect_to_server())

            # Gắn phiên vừa kết nối với một user để push_to_users định tuyến tới
            time.sleep(0.05)
            sessions = self.session_manager.list_sessions()
            self.assertEqual(len(sessions), 1)
            server_socket = self.session_manager.get_session(sessions[0]["session_id"]).sock
            for endpoint in (client._sock, server_socket):
                self.assertEqual(endpoint.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE), 1)
                for option, expected in (("TCP_KEEPIDLE", 60), ("TCP_KEEPINTVL", 10), ("TCP_KEEPCNT", 3)):
                    if hasattr(socket, option):
                        self.assertEqual(endpoint.getsockopt(socket.IPPROTO_TCP, getattr(socket, option)), expected)
            self.session_manager.bind_authenticated_user(
                sessions[0]["session_id"],
                {"ma_tai_khoan": 42, "ten_dang_nhap": "cudan42", "vai_tro": Roles.CU_DAN.value},
            )

            for i in range(10):
                if i in (2, 5, 8):
                    res_push = self.session_manager.push_to_users(
                        [42],
                        PushEvents.EMERGENCY_ALERT,
                        {"alert_no": i, "title": "Cảnh báo thử nghiệm"},
                    )
                    self.assertEqual(res_push["gui_thanh_cong"], [42])
                resp = client.call("test.echo", {"seq": i}, timeout=5.0)
                self.assertTrue(resp["ok"])
                self.assertEqual(resp["data"]["seq"], i)

            # Đẩy event loop xử lý signal queued từ reader thread
            for _ in range(10):
                _app.processEvents()
                if len(pushes) >= 3:
                    break
                time.sleep(0.02)

            self.assertEqual(len(pushes), 3)
            self.assertEqual([p[1]["alert_no"] for p in pushes], [2, 5, 8])
        finally:
            client.disconnect()
            srv.stop()

    def test_04_session_manager_admin_rbac_and_revoke(self) -> None:
        """Kiểm tra phân quyền Admin và thu hồi phiên đang kết nối."""
        self.router.register(
            "test.mutate",
            lambda _s, _p: {"updated": True},
            allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
            is_mutation=True,
            require_auth=True,
        )
        sock_a, sock_b = socket.socketpair()
        try:
            sess = self.session_manager.register_connection(sock_a, ("127.0.0.1", 55000))
            self.session_manager.bind_authenticated_user(
                sess.session_id,
                {"ma_tai_khoan": 1, "ten_dang_nhap": "admin01", "vai_tro": Roles.ADMIN.value},
            )

            resp = self.router.dispatch(sess, "test.mutate", {}, "req-admin-write")
            self.assertFalse(resp["ok"])
            self.assertEqual(resp["error_code"], "ADMIN_READ_ONLY")

            err_logs = self.file_logger.query_logs("error", filters={"ma_loi": "ADMIN_READ_ONLY"})
            self.assertEqual(len(err_logs), 1)
            self.assertEqual(err_logs[0]["ip_address"], "127.0.0.1")
            self.assertEqual(err_logs[0]["vai_tro"], Roles.ADMIN.value)
            self.assertEqual(err_logs[0]["action"], "test.mutate")
            self.assertNotIn("ip_address", self.file_logger.log_error("Lỗi nền"))

            self.router.register(
                "test.audit", lambda session, _: self.file_logger.log_audit(
                    session.ma_tai_khoan, session.ten_dang_nhap, session.vai_tro, "TEST", "test",
                ), allowed_roles=[Roles.QUAN_LY.value], is_mutation=True,
            )
            self.session_manager.bind_authenticated_user(sess.session_id, {
                "ma_tai_khoan": 1, "ten_dang_nhap": "quanly01", "vai_tro": Roles.QUAN_LY.value,
                "ho_ten": "Nguyễn Văn Quản Lý",
            })
            response = self.router.dispatch(sess, "test.audit", {}, "req-audit-context")
            self.assertTrue(response["ok"])
            self.assertEqual(response["data"]["ip_address"], "127.0.0.1")
            self.assertEqual(response["data"]["ho_ten"], "Nguyễn Văn Quản Lý")

            self.assertEqual(self.session_manager.revoke_user_sessions(1), 1)
            self.assertIsNone(self.session_manager.get_session(sess.session_id))
            self.assertEqual(recv_frame(sock_b)["event"], PushEvents.SESSION_REVOKED)
            self.assertIsNone(recv_frame(sock_b))
        finally:
            sock_a.close()
            sock_b.close()

    def test_05_state_store_persistence_and_file_logger(self) -> None:
        """Ghi 5 lượt xe vãng lai vào StateStore, nạp lại từ JSON và kiểm tra 4 loại FileLogger."""
        plates = ["51H-100.01", "51H-100.02", "51H-100.03", "59A1-200.04", "59A1-200.05"]
        for idx, p in enumerate(plates):
            self.state_store.add_visitor_session(
                bien_so_xe=p,
                ma_loai_xe="O_TO" if idx < 3 else "XE_MAY",
                ma_khu_vuc="KHU_C",
                ma_vi_tri=f"C-0{idx + 1}" if idx < 3 else None,
            )
        self.assertEqual(self.state_store.count_open_visitors(), 5)

        reloaded = StateStore(self.tmp_path / "state" / "active_vang_lai.json")
        self.assertEqual(reloaded.count_open_visitors(), 5)
        self.assertIsNotNone(reloaded.get_open_visitor_by_plate("51h10002"))
        popped = reloaded.pop_visitor_session("51H-100.02")
        self.assertIsNotNone(popped)
        self.assertEqual(reloaded.count_open_visitors(), 4)

        self.file_logger.log_auth("admin01", AuthResults.THANH_CONG, 1, Roles.ADMIN.value, "127.0.0.1")
        self.file_logger.log_audit(2, "quanly01", Roles.QUAN_LY.value, "KHOA_TK", "tai_khoan", 8, "hoat_dong", "tam_khoa")
        self.file_logger.log_error("Lỗi test", LogLevels.ERROR, "unit_test", "E_TEST")
        self.file_logger.log_parking_history("LG-1", "vang_lai", "51H-100.01", "O_TO", "KHU_C", "C-01")

        self.assertEqual(len(self.file_logger.query_logs("auth")), 1)
        self.assertEqual(len(self.file_logger.query_logs("audit", filters={"ma_doi_tuong": 8})), 1)
        self.assertEqual(len(self.file_logger.query_logs("error", filters={"muc_do": "ERROR"})), 1)
        self.assertEqual(len(self.file_logger.query_logs("parking_history", filters={"bien_so_xe": "51H-100.01"})), 1)

    def test_06_otp_service_4_steps_and_cooldown(self) -> None:
        """Kiểm tra đủ 4 bước OTP (request, resend cooldown, verify, consume reset_token)."""
        sent_emails: List[tuple[str, str]] = []
        cfg = ServerConfig(otp_expire_seconds=300, otp_resend_cooldown_seconds=60)
        otp_svc = OTPService(config=cfg, email_sender=lambda to, _s, body: sent_emails.append((to, body)))

        req = otp_svc.request_otp("resident@daotien.vn", ma_tai_khoan=15)
        req_id = str(req["ma_yeu_cau_otp"])
        self.assertEqual(len(sent_emails), 1)

        with self.assertRaises(ValueError):
            otp_svc.resend_otp(req_id)

        # Cho phép qua cooldown để kiểm tra resend vô hiệu mã cũ
        otp_svc._records[req_id].resend_available_at = time.monotonic() - 1
        old_code = otp_svc._records[req_id].otp_code
        otp_svc.resend_otp(req_id)
        new_code = otp_svc._records[req_id].otp_code
        self.assertEqual(len(sent_emails), 2)

        if old_code != new_code:
            with self.assertRaises(ValueError):
                otp_svc.verify_otp(req_id, old_code)

        verified = otp_svc.verify_otp(req_id, new_code)
        reset_token = str(verified["reset_token"])
        self.assertEqual(otp_svc.consume_reset_token(reset_token), 15)
        with self.assertRaises(ValueError):
            otp_svc.consume_reset_token(reset_token)

    def test_07_monitor_admin_handler_1_1_and_4_2_to_4_4(self) -> None:
        """Kiểm tra handler 1.1 Dashboard và 4.2, 4.3, 4.4 Admin với FakeDB."""
        database = _FakeDB()
        register_admin_routes(
            self.router,
            session_manager=self.session_manager,
            file_logger=self.file_logger,
            state_store=self.state_store,
            db_provider=database,
        )
        self.state_store.add_visitor_session("51H-999.88", "O_TO", "HAM_B1", "B1-05")
        now = work_now()
        for stay, kind, at in (("T-1", "cu_dan", now), ("T-1", "cu_dan", now),
                               ("T-2", "vang_lai", now), ("T-3", "vang_lai", now - timedelta(days=1))):
            self.file_logger.log_parking_history(
                stay, kind, "51H-999.88", "O_TO", thoi_gian_vao=at.isoformat(), timestamp=now.isoformat(),
            )
        log_at = now.replace(hour=9, minute=0, second=0, microsecond=0)
        self.file_logger.log_error("Camera cổng vào mất kết nối", LogLevels.WARN, "gate_in", "CAM_OFFLINE",
                                   timestamp=log_at.isoformat())
        self.file_logger.log_error("Không ghi được lịch sử cổng", LogLevels.ERROR, "gate_out", "GATE_LOG",
                                   timestamp=(log_at + timedelta(seconds=3)).isoformat())
        self.file_logger.log_audit(2, "quanly01", Roles.QUAN_LY.value, "KHOA_TK", "tai_khoan", 2, "hoat_dong", "tam_khoa",
                                   timestamp=(log_at + timedelta(seconds=2)).isoformat())
        self.file_logger.log_auth("quanly01", AuthResults.THANH_CONG, 2, Roles.QUAN_LY.value, "10.0.0.5",
                                  timestamp=(log_at + timedelta(seconds=1)).isoformat())

        sock_a, sock_b = socket.socketpair()
        try:
            sess = self.session_manager.register_connection(sock_a, ("10.0.0.10", 51000))
            self.session_manager.bind_authenticated_user(
                sess.session_id,
                {"ma_tai_khoan": 1, "ten_dang_nhap": "admin01", "vai_tro": Roles.ADMIN.value},
            )

            r_dash = self.router.dispatch(sess, Actions.DASHBOARD_SUMMARY, {}, "d1")
            self.assertTrue(r_dash["ok"])
            self.assertEqual(r_dash["data"]["pending_requests"]["tong_cho_duyet"], 27)
            self.assertEqual(len(r_dash["data"]["pending_requests"]["items"]), 1)
            self.assertEqual(r_dash["data"]["resident_count"], 3)
            self.assertEqual(r_dash["data"]["parking_capacity"]["xe_vang_lai_dang_gui"], 1)
            capacity = r_dash["data"]["parking_capacity"]["operational"]
            self.assertEqual(
                [capacity[key] for key in ("capacity", "free", "occupied", "assigned", "stopped")],
                [40, 28, 9, 2, 1],
            )
            self.assertGreaterEqual(r_dash["data"]["system_alerts"]["tong_canh_bao"], 1)
            self.assertEqual(r_dash["data"]["parking_entries_today"], {"cu_dan": 1, "vang_lai": 1})
            self.assertEqual(r_dash["data"]["visitor_prices"]["O_TO"]["muc_phi"], 25000)

            r_accs = self.router.dispatch(sess, Actions.ADMIN_LIST_ACCOUNTS, {"only_managers": True}, "a1")
            self.assertTrue(r_accs["ok"])
            self.assertEqual(r_accs["data"]["total"], 1)

            r_acc_det = self.router.dispatch(sess, Actions.ADMIN_GET_ACCOUNT, {"ma_tai_khoan": 2}, "a2")
            self.assertTrue(r_acc_det["ok"])
            self.assertEqual(r_acc_det["data"]["last_login"]["ip_address"], "10.0.0.5")

            r_acc_hist = self.router.dispatch(sess, Actions.ADMIN_ACCOUNT_HISTORY, {"ma_tai_khoan": 2}, "a3")
            self.assertTrue(r_acc_hist["ok"])
            self.assertEqual(r_acc_hist["data"]["total"], 1)

            r_sess = self.router.dispatch(sess, Actions.ADMIN_LIST_SESSIONS, {}, "s1")
            self.assertTrue(r_sess["ok"])
            self.assertEqual(r_sess["data"]["total"], 1)

            sess.connected_at_mono = 5000
            sess.last_heartbeat_mono = 5070
            with patch("modules.core_network.server.models.session_manager.time.monotonic", return_value=5100):
                details = self.router.dispatch(sess, Actions.ADMIN_GET_SESSION, {"session_id": sess.session_id}, "s2")
            self.assertTrue(details["ok"])
            self.assertEqual(details["data"]["session"]["duration_seconds"], 100)
            self.assertEqual(details["data"]["session"]["idle_seconds"], 30)

            r_logs = self.router.dispatch(sess, Actions.ADMIN_QUERY_LOGS, {"log_type": "error"}, "l1")
            self.assertTrue(r_logs["ok"])
            self.assertEqual(r_logs["data"]["total"], 2)

            r_combined = self.router.dispatch(sess, Actions.ADMIN_QUERY_LOGS, {"log_type": "all", "limit": 3}, "l2")
            self.assertTrue(r_combined["ok"])
            self.assertEqual(r_combined["data"]["total"], 3)
            self.assertEqual([row["log_type"] for row in r_combined["data"]["items"]], ["error", "audit", "auth"])
            self.assertEqual(r_combined["data"]["items"][0]["ma_loi"], "GATE_LOG")
            self.assertEqual(r_combined["data"]["items"][1]["ho_ten"], "Nguyễn Văn Quản Lý")
            self.assertNotIn("ip_address", r_combined["data"]["items"][1])

            r_filtered = self.router.dispatch(sess, Actions.ADMIN_QUERY_LOGS, {
                "log_type": "all", "keyword": "quanly01", "start_date": now.date().isoformat(),
                "end_date": now.date().isoformat(),
            }, "l3")
            self.assertTrue(r_filtered["ok"])
            self.assertEqual([row["log_type"] for row in r_filtered["data"]["items"]], ["audit", "auth"])
            r_previous = self.router.dispatch(sess, Actions.ADMIN_QUERY_LOGS, {
                "log_type": "all", "end_date": (now.date() - timedelta(days=1)).isoformat(),
            }, "l4")
            self.assertTrue(r_previous["ok"])
            self.assertEqual(r_previous["data"]["items"], [])

            for keyword, kind in (
                ((log_at + timedelta(seconds=1)).strftime("%H:%M:%S %d-%m-%y"), "auth"),
                ("canh bao", "error"), ("10.0.0.5", "auth"), ("quanly01 quan ly", "audit"),
                ("Nguyen Van Quan Ly -> May chu", "auth"), ("dang nhap", "auth"),
                ("khong ghi duoc lich su cong", "error"), ("thanh cong", "audit"),
            ):
                with self.subTest(keyword=keyword):
                    found = self.router.dispatch(sess, Actions.ADMIN_QUERY_LOGS, {
                        "log_type": "all", "display_keyword": keyword, "limit": 1,
                    }, "display-search")
                    self.assertTrue(found["ok"])
                    self.assertEqual([row["log_type"] for row in found["data"]["items"]], [kind])

            for outcome, kinds in (("thanh_cong", ["audit", "auth"]), ("that_bai", ["error", "error"])):
                filtered = self.router.dispatch(sess, Actions.ADMIN_QUERY_LOGS, {
                    "log_type": "all", "outcome": outcome,
                }, "outcome-search")
                self.assertTrue(filtered["ok"])
                self.assertEqual([row["log_type"] for row in filtered["data"]["items"]], kinds)

            combined_filters = self.router.dispatch(sess, Actions.ADMIN_QUERY_LOGS, {
                "log_type": "auth", "display_keyword": "10.0.0.5", "outcome": "that_bai",
                "start_date": now.date().isoformat(), "end_date": now.date().isoformat(),
            }, "combined-filters")
            self.assertTrue(combined_filters["ok"])
            self.assertEqual(combined_filters["data"]["items"], [])

            system = self.router.dispatch(sess, Actions.ADMIN_SYSTEM_OVERVIEW, {}, "system")
            self.assertTrue(system["ok"])
            self.assertTrue(system["data"]["db_connected"])
            self.assertEqual(system["data"]["connected_sessions"], 1)
            self.assertEqual([row["ma_loi"] for row in system["data"]["recent_errors"]], ["GATE_LOG"])
            with patch.object(database, "fetch_one", side_effect=OSError("Database unavailable")):
                system = self.router.dispatch(sess, Actions.ADMIN_SYSTEM_OVERVIEW, {}, "db-offline")
            self.assertTrue(system["ok"])
            self.assertFalse(system["data"]["db_connected"])
            self.assertEqual(system["data"]["connected_sessions"], 1)
            self.assertEqual(system["data"]["recent_errors"][0]["ma_loi"], "GATE_LOG")

            self.file_logger.log_auth("quanly01", AuthResults.THANH_CONG, 2, Roles.QUAN_LY.value, "10.0.0.6",
                                      ly_do="Đăng xuất", loai_thao_tac="",
                                      timestamp=(log_at + timedelta(seconds=4)).isoformat())
            self.file_logger.log_auth("quanly01", AuthResults.THAT_BAI, 2, Roles.QUAN_LY.value, "10.0.0.7",
                                      ly_do="Sai mật khẩu", timestamp=(log_at + timedelta(seconds=5)).isoformat())
            latest = self.router.dispatch(sess, Actions.ADMIN_GET_ACCOUNT, {"ma_tai_khoan": 2}, "login")
            self.assertEqual(latest["data"]["last_login"]["ip_address"], "10.0.0.5")

            self.file_logger.log_audit(2, "quanly01", Roles.QUAN_LY.value, "MO_KHOA_TK", "tai_khoan", 2,
                                       "tam_khoa", "hoat_dong", timestamp=(log_at + timedelta(seconds=6)).isoformat())
            self.file_logger.log_audit(2, "quanly01", Roles.QUAN_LY.value, "DOI_MAT_KHAU", "tai_khoan", 2,
                                       timestamp=(log_at + timedelta(seconds=7)).isoformat())
            self.file_logger.log_audit(2, "quanly01", Roles.QUAN_LY.value, "KICH_HOAT_TK_NHAN_VIEN", "tai_khoan", 2,
                                       "hoat_dong", "hoat_dong", timestamp=(log_at + timedelta(seconds=8)).isoformat())
            self.file_logger.log_audit(2, "quanly01", Roles.QUAN_LY.value, "KHOA_TK_NHAN_VIEN", "tai_khoan", 2,
                                       timestamp=(log_at + timedelta(seconds=9)).isoformat(), ket_qua=AuthResults.THAT_BAI)
            history = self.router.dispatch(sess, Actions.ADMIN_ACCOUNT_HISTORY, {"ma_tai_khoan": 2, "limit": 1}, "hist")
            self.assertEqual([row["loai_thao_tac"] for row in history["data"]["items"]], ["MO_KHOA_TK"])
            self.assertEqual(history["data"]["items"][0]["ho_ten"], "Nguyễn Văn Quản Lý")
        finally:
            sock_a.close()
            sock_b.close()

    def test_08_ui_dashboard_and_admin_read_only_views(self) -> None:
        """Kiểm tra render offscreen DashboardView (1.1) và cụm Admin Read-Only (4.2-4.8)."""
        _app = QApplication.instance() or QApplication([])

        dash = DashboardView()
        dash.apply_dashboard_data(
            {
                "generated_at": "2026-11-16T09:00:00",
                "ky_thu_thang_nam": "11/2026",
                "pending_requests": {"tong_cho_duyet": 2, "so_yeu_cau_xe": 1, "so_yeu_cau_mua_cho": 1, "items": []},
                "parking_capacity": {"tong_xe_dang_gui": 5, "cho_con_trong": 35, "xe_cu_dan_dang_gui": 4, "xe_vang_lai_dang_gui": 1, "khu_vuc": []},
                "revenue_summary": {"tong_doanh_thu_hien_thi": 2_000_000, "da_thu_cu_dan": 1_800_000, "con_no_cu_dan": 200_000, "doanh_thu_vang_lai_hom_nay": 200_000},
                "system_alerts": {"tong_canh_bao": 0, "items": []},
            }
        )
        self.assertEqual(dash.card_pending.lbl_value.text(), "2")

        accounts = [
            {"ten_dang_nhap": "cudan_a101", "ho_ten": "Tên cư dân", "vai_tro": "cu_dan", "ma_can_ho": "A101",
             "trang_thai": "tam_khoa"},
            {"ten_dang_nhap": "nhanvien01", "vai_tro": "nhan_vien", "chuc_vu": "nhan_vien_bai_xe",
             "trang_thai": "hoat_dong"},
            {"ten_dang_nhap": "quanly01", "vai_tro": "quan_ly", "trang_thai": "hoat_dong"},
            {"ten_dang_nhap": "admin01", "vai_tro": "admin", "trang_thai": "hoat_dong"},
        ]
        account_socket = Mock(**{"is_connected.return_value": True,
                                 "call.return_value": {"ok": True, "data": {"items": accounts}}})
        acc_view = AdminAccountsView(account_socket)
        acc_view.refresh_data()
        account_socket.call.assert_called_once_with(Actions.ADMIN_LIST_ACCOUNTS, {
            "keyword": "", "vai_tro": "", "trang_thai": "",
        })
        account_table = acc_view.tbl_accounts
        self.assertTrue(acc_view.read_only)
        self.assertEqual(account_table.editTriggers(), account_table.EditTrigger.NoEditTriggers)
        self.assertEqual(account_table.rowCount(), 4)
        self.assertEqual([account_table.horizontalHeaderItem(col).text() for col in range(account_table.columnCount())],
                         ["Tài khoản", "Họ tên", "Vai trò", "Trạng thái"])
        self.assertEqual([account_table.item(row, 2).text() for row in range(4)], ["Cư dân", "Nhân viên", "Quản lý", "Admin"])
        self.assertEqual(account_table.item(0, 3).text(), "Tạm khóa")
        self.assertEqual(account_table.item(1, 3).text(), "Đang hoạt động")
        self.assertNotEqual(account_table.item(0, 3).foreground().color(), account_table.item(1, 3).foreground().color())
        account_socket.call.reset_mock()
        acc_view.txt_search.setText("cudan")
        acc_view.cbo_status.setCurrentIndex(acc_view.cbo_status.findData("tam_khoa"))
        account_socket.call.assert_called_once_with(Actions.ADMIN_LIST_ACCOUNTS, {
            "keyword": "cudan", "vai_tro": "", "trang_thai": "tam_khoa",
        })
        self.assertFalse(acc_view.btn_query.icon().isNull())
        self.assertEqual([acc_view.tabs.tabText(index) for index in range(acc_view.tabs.count())],
                         ["Tài khoản", "Quyền truy cập"])
        account_socket.call.reset_mock()
        account_socket.call.return_value = {"ok": True, "data": {"items": [{
            "key": "requests", "label": "Xử lý yêu cầu cư dân", "scope": "Duyệt yêu cầu phương tiện và mua chỗ đỗ.",
            "rights": {"cu_dan": "none", "nhan_vien": "none", "quan_ly": "approve", "admin": "view"},
        }]}}
        acc_view.tabs.setCurrentIndex(1)
        account_socket.call.assert_called_once_with(Actions.ADMIN_ACCESS_MATRIX, {})
        matrix = acc_view.tbl_permissions
        self.assertEqual(matrix.rowCount(), 1)
        self.assertEqual(matrix.item(0, 0).text(), "Xử lý yêu cầu cư dân")
        self.assertEqual([matrix.item(0, index).data(Qt.ItemDataRole.AccessibleTextRole) for index in range(1, 5)],
                         ["—", "—", "Phê duyệt", "Chỉ xem"])
        self.assertEqual(matrix.editTriggers(), matrix.EditTrigger.NoEditTriggers)
        self.assertFalse(matrix.horizontalHeader().sectionsMovable())

        session_ip = "2001:db8:85a3:abcd:1234:5678:9abc:def0"
        session_socket = Mock(**{"is_connected.return_value": True, "call.return_value": {"ok": True, "data": {"items": [
            {"session_id": "s1", "ip_address": session_ip, "port": 5000, "ten_dang_nhap": "quanly01",
             "vai_tro": "quan_ly", "connected_at": "2026-12-08T09:10:11"},
        ]}}})
        sess_view = AdminSessionsView(session_socket)
        sess_view.txt_user.setText("quanly")
        sess_view.cbo_role.setCurrentIndex(sess_view.cbo_role.findData("quan_ly"))
        session_socket.call.assert_called_once_with(Actions.ADMIN_LIST_SESSIONS, {
            "ten_dang_nhap": "quanly", "vai_tro": "quan_ly",
        })
        session_table = sess_view.tbl_sessions
        self.assertEqual(session_table.rowCount(), 1)
        self.assertTrue(sess_view.read_only)
        self.assertEqual([session_table.horizontalHeaderItem(col).text() for col in range(session_table.columnCount())],
                         ["Tài khoản", "Vai trò", "IP", "Thời gian kết nối"])
        self.assertEqual([session_table.item(0, col).text() for col in range(session_table.columnCount())],
                         ["quanly01", "Quản lý", session_ip, "09:10:11 08-12-26"])
        self.assertEqual(session_table.editTriggers(), session_table.EditTrigger.NoEditTriggers)
        self.assertFalse(sess_view.btn_query.icon().isNull())
        self.assertEqual(session_table.horizontalHeader().sectionResizeMode(2), QHeaderView.ResizeMode.Fixed)

        sess_view.resize(760, 430)
        sess_view.show()
        QApplication.processEvents()
        selected = session_table.visualItemRect(session_table.item(0, 0)).center()
        session_socket.call.reset_mock()
        session_socket.call.return_value = {"ok": True, "data": {"session": {
            **sess_view._sessions[0], "last_heartbeat": "2026-12-08T09:10:41", "duration_seconds": 90061,
        }}}
        QTest.mouseClick(session_table.viewport(), Qt.MouseButton.LeftButton, pos=selected)
        detail, = sess_view.findChildren(QDialog)
        try:
            self.assertTrue(detail.isVisible() and detail.read_only)
            self.assertFalse(detail.windowIcon().isNull())
            self.assertEqual({label.text() for label in detail.findChildren(QLabel) if label.text()}, {
                "Thông tin kết nối", "Tài khoản", "Vai trò", "IP", "Giờ kết nối", "Thời lượng phiên", "Hoạt động gần nhất",
                "quanly01", "Quản lý", session_ip, "09:10:11 08-12-26", "1 ngày 01:01:01", "09:10:41 08-12-26",
            })
            self.assertEqual([button.text() for button in detail.findChildren(QPushButton)], ["Đóng"])
            session_table.itemActivated.emit(session_table.item(0, 0))
            session_socket.call.assert_called_once_with(Actions.ADMIN_GET_SESSION, {"session_id": "s1"})
        finally:
            detail.accept()

        session_socket.call.return_value = {"ok": True, "data": {"session": {
            **sess_view._sessions[0], "last_heartbeat": "2026-12-08T09:10:41", "idle_seconds": 15,
        }}}
        QTest.keyClick(session_table, Qt.Key.Key_Return)
        opened = sess_view.controller._session_detail
        self.assertIn("00:00:45", {label.text() for label in opened.findChildren(QLabel)})
        opened.accept()

        session_socket.call.return_value = {"ok": False, "error_code": "SESSION_NOT_FOUND",
                                            "error": "Phiên kết nối đã kết thúc."}
        QTest.mouseClick(session_table.viewport(), Qt.MouseButton.LeftButton, pos=selected)
        self.assertIsNone(sess_view.controller._session_detail)
        self.assertEqual(session_table.rowCount(), 0)
        self.assertEqual(sess_view.lbl_status.text(), "Phiên kết nối đã kết thúc.")

        session_socket.is_connected.return_value = False
        sess_view.refresh_data()
        self.assertEqual(session_table.rowCount(), 0)
        self.assertEqual(sess_view.lbl_status.text(), "Chưa kết nối tới máy chủ.")
        sess_view.close()

        log_socket = Mock()
        log_socket.is_connected.return_value = True
        log_socket.call.return_value = {"ok": True, "data": {"items": []}}
        logs_view = AdminLogsView(log_socket)
        logs_view.set_logs([{"log_type": "audit", "loai_thao_tac": "GATE_IN_ENTRY", "ma_doi_tuong": 1}])
        table = logs_view.tbl_logs
        self.assertEqual(table.rowCount(), 1)
        self.assertEqual(table.item(0, 5).text(), "Ghi nhận xe vào bãi")
        self.assertEqual(table.item(0, 6).text(), "Mã 1")
        self.assertEqual([table.horizontalHeaderItem(i).text() for i in range(table.columnCount())],
                         ["Thời gian", "Mức độ", "IP", "Tài khoản", "Gửi → nhận", "Thao tác", "Nội dung", "Kết quả"])
        header = table.horizontalHeader()
        self.assertFalse(header.sectionsMovable())
        self.assertTrue(all(header.sectionResizeMode(i) != QHeaderView.ResizeMode.Interactive
                            for i in range(table.columnCount())))
        self.assertTrue(logs_view.read_only)
        self.assertEqual(logs_view.btn_query.text(), "")
        self.assertFalse(logs_view.btn_query.icon().isNull())
        results_picker = logs_view.cbo_result
        self.assertEqual(logs_view.findChildren(type(results_picker)), [results_picker])
        self.assertEqual([results_picker.itemText(i) for i in range(results_picker.count())],
                         ["Tất cả", "Thành công", "Thất bại"])
        logs_view.txt_start_date.setText("01-12-26")
        logs_view.txt_end_date.setText("08-12-26")
        logs_view.txt_keyword.setText("quanly")
        log_socket.call.return_value = {"ok": True, "data": {"items": [
            {"log_type": "audit"}, {"log_type": "auth"}, {"log_type": "error", "muc_do": "ERROR"},
        ]}}
        logs_view.btn_query.click()
        self.assertTrue(_wait_for_qt(lambda: table.rowCount() == 3, 3000))
        log_socket.call.assert_called_once_with(Actions.ADMIN_QUERY_LOGS, {
            "log_type": "all", "start_date": "2026-12-01", "end_date": "2026-12-08",
            "display_keyword": "quanly", "outcome": None, "limit": 200,
        })
        self.assertEqual([table.item(row, 1).text() for row in range(3)], ["Thông tin", "Thông tin", "Lỗi"])

        log_socket.call.reset_mock()
        log_socket.call.return_value = {"ok": True, "data": {"items": [{"log_type": "error", "muc_do": "ERROR"}]}}
        results_picker.setCurrentIndex(2)
        self.assertTrue(_wait_for_qt(lambda: table.rowCount() == 1, 3000))
        log_socket.call.assert_called_once_with(Actions.ADMIN_QUERY_LOGS, {
            "log_type": "all", "start_date": "2026-12-01", "end_date": "2026-12-08",
            "display_keyword": "quanly", "outcome": "that_bai", "limit": 200,
        })
        self.assertEqual(table.item(0, 7).text(), "Thất bại")

        for date_text in ("31-11-26", "2026-12-01", "09-12-26"):
            logs_view.txt_start_date.setText(date_text)
            log_socket.call.reset_mock()
            logs_view.txt_start_date.returnPressed.emit()
            log_socket.call.assert_not_called()
            self.assertEqual(table.rowCount(), 0)
            self.assertIn("Từ ngày", logs_view.lbl_status.text())

        logs_view.txt_start_date.clear()
        log_socket.call.return_value = {"ok": False, "error": "Máy chủ chưa phản hồi."}
        logs_view.btn_query.click()
        self.assertTrue(_wait_for_qt(lambda: logs_view.lbl_status.text() == "Máy chủ chưa phản hồi.", 3000))
        self.assertEqual(table.rowCount(), 0)
        self.assertEqual(logs_view.lbl_status.text(), "Máy chủ chưa phản hồi.")

        child = QWidget()
        lay = QVBoxLayout(child)
        btn_edit = QPushButton("Sửa bảng giá")
        btn_view = QPushButton("Xem chi tiết")
        lay.addWidget(btn_edit)
        lay.addWidget(btn_view)
        _wrapper = AdminReadOnlyWrapper("4.6.4 Bảng giá (Chỉ xem)", child_widget=child)
        self.assertFalse(btn_edit.isEnabled())
        self.assertTrue(btn_view.isEnabled())

    def test_dashboard_revenue_periods_and_chart_data(self) -> None:
        calls = []

        class RevenueSocket:
            def is_connected(self):
                return True

            def call(self, action, params):
                calls.append((action, params))
                if action == Actions.SHIFT_LIST_SCHEDULE:
                    now = work_now()
                    return {"ok": True, "data": {"items": [{
                        "ma_lich_ca": 12, "ho_ten": "Ca thử nghiệm", "gio_bat_dau": (now - timedelta(hours=1)).isoformat(),
                        "gio_ket_thuc": (now + timedelta(hours=1)).isoformat(), "trang_thai_ca": "dang_mo",
                    }, {
                        "ma_lich_ca": 13, "ho_ten": "Ca đã chốt", "gio_bat_dau": (now - timedelta(hours=1)).isoformat(),
                        "gio_ket_thuc": (now + timedelta(hours=1)).isoformat(), "trang_thai_ca": "da_dong",
                    }]}}
                day = params["end_date"]
                if action == Actions.STATS_VEHICLE_TURNS:
                    return {"ok": True, "data": {
                        "tong_luot_vao": 5, "tong_luot_ra": 3, "series": [{"ngay": day, "luot_vao": 5, "luot_ra": 3}],
                    }}
                group = params["group_by"]
                period = {"hour": f"{day}T14:00", "day": day, "month": day[:7]}[group]
                visitors = {"hour": 25000.5, "day": 35000, "month": 50000}[group] if len(calls) % 2 else 10000
                return {"ok": True, "data": {
                    "tong_doanh_thu": 50000 + visitors, "doanh_thu_cu_dan": 50000, "doanh_thu_vang_lai": visitors,
                    "series": [{"period": period, "doanh_thu_cu_dan": 50000, "doanh_thu_vang_lai": visitors}],
                }}

        dashboard = DashboardView(socket_client=RevenueSocket())
        try:
            self.assertEqual(dashboard.metric_grid.count(), 8)
            self.assertIs(dashboard.metric_grid.itemAtPosition(0, 2).widget(), dashboard.card_revenue)
            self.assertIs(dashboard.metric_grid.itemAtPosition(0, 3).widget(), dashboard.card_residents)
            self.assertIs(dashboard.metric_grid.itemAtPosition(1, 3).widget(), dashboard.card_prices)
            dashboard.resize(1120, 780)
            dashboard.show()
            QApplication.processEvents()
            self.assertEqual(dashboard.pending_section.y(), dashboard.revenue_card.y())
            self.assertGreater(dashboard.pending_section.x(), dashboard.revenue_card.geometry().right())
            self.assertGreater(dashboard.traffic_card.y(), dashboard.pending_section.geometry().bottom())
            self.assertFalse(hasattr(dashboard, "tbl_alerts"))
            self.assertFalse(hasattr(dashboard, "occupancy_plot"))
            self.assertFalse(hasattr(dashboard, "vacancy_plot"))
            dashboard.apply_dashboard_data({
                "pending_requests": {"tong_cho_duyet": 1, "items": [{
                    "nhom_yeu_cau": "dang_ky_xe", "loai_yeu_cau": "dang_ky_moi",
                    "ten_cu_dan": "Nguyễn Minh An", "ma_can_ho": "A1-01", "bien_so_xe": "51H-123.45",
                    "thoi_gian_gui": "2026-12-04T14:05:09",
                }]},
                "parking_capacity": {"xe_cu_dan_dang_gui": 4, "xe_vang_lai_dang_gui": 1, "operational": {
                    "capacity": 130, "occupied": 5, "free": 125, "assigned": 0, "stopped": 0,
                    "zones": [
                        {"name": "Hầm A", "vehicle_type": "O_TO", "capacity": 10, "occupied": 2, "free": 8,
                         "assigned": 0, "stopped": 0},
                        {"name": "Khu A", "vehicle_type": "XE_MAY", "capacity": 120, "occupied": 3, "free": 117,
                         "assigned": 0, "stopped": 0},
                    ],
                }},
                "parking_entries_today": {"cu_dan": 9, "vang_lai": 2},
                "resident_count": 4,
                "system_alerts": {"tong_canh_bao": 8},
                "visitor_prices": {"O_TO": {"muc_phi": "25000.50", "don_vi_tinh": "gio"},
                                   "XE_MAY": {"muc_phi": "5000", "don_vi_tinh": "luot"}},
            })
            self.assertEqual(dashboard.card_capacity.lbl_value.text().splitlines(), ["Ô tô  2 / 8", "Xe máy  3 / 117"])
            self.assertEqual(dashboard.card_mix.lbl_value.text(), "4 / 1")
            self.assertEqual(dashboard.card_entries.lbl_value.text(), "9 / 2")
            self.assertEqual(dashboard.card_residents.lbl_title.text(), "Cư dân")
            self.assertEqual(dashboard.card_residents.lbl_value.text(), "4")
            self.assertEqual(dashboard.pending_section.title_label.text(), "Yêu cầu chờ duyệt")
            table = dashboard.tbl_pending
            self.assertEqual([table.horizontalHeaderItem(i).text() for i in range(table.columnCount())],
                             ["Căn hộ", "Cư dân", "Loại yêu cầu", "Thời gian"])
            self.assertEqual([table.item(0, i).text() for i in range(table.columnCount())],
                             ["A1-01", "Nguyễn Minh An", "Đăng ký xe mới", "14:05:09 04/12/2026"])
            self.assertEqual(dashboard.card_pending.lbl_value.text(), "1")
            self.assertIn("25.000,5 đ/giờ", dashboard.card_prices.lbl_value.text())
            fixed_time = QDateTime.fromString("2026-03-31T07:25:00Z", Qt.DateFormat.ISODate)
            with patch("modules.core_network.client.controllers.dashboard.QDateTime") as clock:
                clock.currentDateTimeUtc.return_value = fixed_time
                periods = (
                    ("hour", "2026-03-31", "2026-03-30", "2026-03-30", "Hôm qua", "75.000,5 đ", "25.000,5 đ"),
                    ("day", "2026-03-01", "2026-02-01", "2026-02-28", "Tháng trước", "85.000 đ", "35.000 đ"),
                    ("month", "2026-01-01", "2025-01-01", "2025-03-31", "Năm trước", "100.000 đ", "50.000 đ"),
                )
                for index, (group, start, old_start, old_end, name, total, visitor) in enumerate(periods):
                    dashboard.revenue_period.setCurrentIndex(index)
                    self.assertEqual(calls[-2:], [
                        (Actions.STATS_REVENUE, {"start_date": start, "end_date": "2026-03-31", "group_by": group}),
                        (Actions.STATS_REVENUE, {"start_date": old_start, "end_date": old_end, "group_by": group}),
                    ])
                    self.assertEqual(dashboard.revenue_total.text(), total)
                    self.assertIn(name, dashboard.revenue_change.text())
                    self.assertIn("60.000 đ", dashboard.revenue_change.text())
                    dashboard.revenue_plot.resize(620, 342)
                    self.assertFalse(dashboard.revenue_plot.grab().isNull())
                    hover = dashboard.revenue_plot._hover_regions
                    self.assertIn("Cư dân: 50.000 đ", hover[{"hour": 14, "day": 30, "month": 2}[group]][1])
                    self.assertIn(f"Vãng lai: {visitor}", hover[{"hour": 14, "day": 30, "month": 2}[group]][1])
                    if group == "hour":
                        self.assertIn("14:00–14:59 · 31/03/2026", hover[14][1])
                        self.assertIn("Hôm qua · 14:00–14:59 · 30/03/2026", hover[14][1])
                        self.assertNotIn("Hôm nay", hover[15][1])
                    elif group == "day":
                        self.assertNotIn("Tháng trước", hover[30][1])
                    else:
                        self.assertIn("Năm trước · 01/03 – 31/03/2025", hover[2][1])
            self.assertEqual(dashboard.card_revenue.lbl_value.text(), "85.000 đ")
            _, last_year = dashboard.controller._revenue_ranges("year", QDate(2028, 2, 29))
            self.assertEqual(last_year["end_date"], "2027-02-28")
            dashboard.controller.refresh_traffic()
            self.assertIn("Vào: 5 · Ra: 3", dashboard.traffic_card.subtitle_label.text())
            dashboard.traffic_plot.resize(420, 214)
            self.assertFalse(dashboard.traffic_plot.grab().isNull())
            self.assertIn("Xe vào: 5 · Xe ra: 3", dashboard.traffic_plot._hover_regions[-1][1])
            dashboard.controller.refresh_shift()
            self.assertEqual(dashboard.card_shift.lbl_value.text(), "Ca thử nghiệm")
            self.assertIn("Đang trực", dashboard.card_shift.lbl_sub.text())
        finally:
            dashboard.close()

    def test_revenue_curve_matches_points_without_overshoot(self) -> None:
        points = [QPointF(index * 28, value) for index, value in enumerate((70, 62, 0, 80, 80, 0, 78))]
        path = _revenue_curve(points)
        self.assertEqual(path.elementCount(), 3 * (len(points) - 1) + 1)
        for index, point in enumerate(points):
            element = path.elementAt(index * 3)
            self.assertEqual(QPointF(element.x, element.y), point)

        flattened = path.toSubpathPolygons()[0]
        self.assertGreater(len(flattened), len(points))
        for point in flattened:
            segment = min(int(point.x() / 28), len(points) - 2)
            low, high = sorted((points[segment].y(), points[segment + 1].y()))
            self.assertLessEqual(low, point.y())
            self.assertLessEqual(point.y(), high)

    def test_09_socket_server_graceful_stop_no_deadlock(self) -> None:
        """Kiểm tra dừng SocketServer an toàn, nhanh chóng và idempotent (fix Ctrl+C)."""
        with tempfile.TemporaryDirectory() as tmp:
            logger = FileLogger(Path(tmp) / "logs")
            sess_mgr = SessionManager()
            srv = SocketServer(
                host="127.0.0.1",
                port=0,
                router=Router(file_logger=logger),
                session_manager=sess_mgr,
                file_logger=logger,
            )
            thread = srv.start_in_thread()
            client = SocketClient(host="127.0.0.1", port=srv.bound_port)
            self.assertTrue(client.connect_to_server(timeout=2.0))
            t0 = time.monotonic()
            srv.stop()
            srv.stop()  # gọi lại lần 2 phải idempotent
            elapsed = time.monotonic() - t0
            client.disconnect()
            self.assertLess(elapsed, 2.0)
            self.assertFalse(thread.is_alive())

    def test_10_separate_manager_and_admin_windows(self) -> None:
        """Kiểm tra cửa sổ Quản lý và Admin tách biệt hoàn toàn để tiện phát triển."""
        _app = QApplication.instance() or QApplication([])

        manager_win = ManagerWindow()
        admin_win = AdminWindow()

        manager_keys = manager_win.page_keys()
        admin_keys = admin_win.page_keys()

        self.assertIn("1.1_dashboard", manager_keys)
        self.assertEqual(manager_keys[1:6], ["1.4_slots", "1.6_monitor", "1.3_staff_resident", "1.7_billing", "1.5_pricing"])
        self.assertFalse(any(k.startswith("4.") for k in manager_keys))
        self.assertFalse(manager_win.dashboard_view.read_only)

        self.assertEqual(admin_keys, [
            "4.5_dashboard_ro", "4.4_logs", "4.3_sessions", "4.2_accounts", "4.8_parking_ro",
            "4.10_requests_ro", "4.6_infra_ro", "4.7_finance_ro", "4.9_notify_ro", "4.1_profile",
        ])
        self.assertIs(admin_win._sidebar_layout.itemAt(admin_win._sidebar_layout.count() - 1).widget(),
                      admin_win.btn_logout)
        self.assertFalse(any(k.startswith("1.") for k in admin_keys))
        self.assertIsInstance(admin_win.dashboard_readonly_view, AdminSystemOverviewView)
        self.assertTrue(admin_win.dashboard_readonly_view.read_only)

        manager_win.select_page("1.7_billing")
        self.assertEqual(manager_win.lbl_topbar_title.text(), "Theo dõi thanh toán")
        manager_win.select_page("1.3_staff_resident")
        self.assertEqual(manager_win.lbl_topbar_title.text(), "Cư dân & Nhân sự")
        self.assertFalse(manager_win._nav_buttons["1.3_staff_resident"].icon().isNull())
        manager_win.vehicle_approval_view.cbo_v_type.setCurrentIndex(
            manager_win.vehicle_approval_view.cbo_v_type.findData("mua_them_cho")
        )
        manager_win.dashboard_view.approval_requested.emit()
        self.assertIs(manager_win.stack.currentWidget(), manager_win.vehicle_approval_view)
        self.assertEqual(manager_win.vehicle_approval_view.cbo_v_status.currentData(), "cho_duyet")
        self.assertEqual(manager_win.vehicle_approval_view.cbo_v_type.currentData(), "all")
        admin_win.select_page("4.4_logs")
        self.assertEqual(admin_win.lbl_topbar_title.text(), "Nhật ký hệ thống")

    def test_admin_log_rows_are_read_only_and_show_binary_results(self) -> None:
        _app = QApplication.instance() or QApplication([])
        view = AdminLogsView()
        view.resize(960, 620)
        view.show()
        table = view.tbl_logs
        error_summary = "Không ghi được nhật ký cổng ra trong quá trình cập nhật lượt gửi đã thanh toán. " * 3
        samples = (
            ("audit",
             {"ma_tai_khoan": 2, "ten_dang_nhap": "quanly01", "vai_tro": "quan_ly",
              "loai_thao_tac": "CAP_NHAT_KHU_VUC", "doi_tuong": "khu_vuc", "ma_doi_tuong": "OTO_C",
              "gia_tri_moi": {"ten_khu_vuc": "Hầm mới"}}),
            ("auth",
             {"ma_tai_khoan": 3, "ten_dang_nhap": "nhanvien01", "vai_tro": "nhan_vien",
              "ip_address": "127.0.0.1", "ket_qua": "bi_khoa", "ly_do": "Tài khoản bị khóa."}),
            ("error", {"muc_do": "ERROR", "nguon": "gate", "ma_loi": "GATE_LOG", "noi_dung": error_summary}),
        )
        view.set_logs([{"log_type": kind, "timestamp": "2026-12-08T08:30:00", **record}
                       for kind, record in samples])
        QApplication.processEvents()
        self.assertEqual(table.item(0, 0).text(), "08:30:00 08-12-26")
        self.assertEqual(table.item(0, 6).text(), "Hầm mới · Mã OTO_C")
        self.assertEqual(table.item(2, 6).text(), error_summary)
        self.assertEqual(table.item(1, 3).text(), "nhanvien01\nNhân viên")
        self.assertEqual([table.item(row, 7).text() for row in range(3)], ["Thành công", "Thất bại", "Thất bại"])
        self.assertGreater(table.rowHeight(2), table.rowHeight(1))
        first_cell = table.visualItemRect(table.item(0, 0)).center()
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=first_cell)
        QTest.mouseDClick(table.viewport(), Qt.MouseButton.LeftButton, pos=first_cell)
        QTest.keyClick(table, Qt.Key.Key_Return)
        self.assertEqual(view.findChildren(QDialog), [])

        view.set_logs([
            {"log_type": "audit", "loai_thao_tac": "GUI_YEU_CAU_DANG_KY_XE", "ip_address": "10.0.0.2",
             "ho_ten": "Nguyễn Văn Biên", "vai_tro": "cu_dan", "ten_dang_nhap": "cudan_a101"},
            {"log_type": "audit", "loai_thao_tac": "DUYET_YEU_CAU_PHUONG_TIEN", "ho_ten": "Nguyễn Văn Quản Lý",
             "vai_tro": "quan_ly", "gia_tri_moi": {"trang_thai_duyet": "da_duyet"}},
            {"log_type": "auth", "ly_do": "Đăng xuất", "ten_dang_nhap": "admin01", "vai_tro": "admin",
             "ket_qua": "thanh_cong"},
            {"log_type": "audit", "loai_thao_tac": "PHAT_THONG_BAO", "ho_ten": "Nguyễn Văn Quản Lý",
             "gia_tri_moi": {"nhom_nguoi_nhan": "tat_ca", "vai_tro_nguoi_nhan": ["cu_dan", "nhan_vien"],
                            "gui_thanh_cong": 5, "gui_that_bai": 1}},
        ])
        self.assertEqual(table.item(0, 2).text(), "10.0.0.2")
        self.assertEqual(table.item(0, 4).text(), "Nguyễn Văn Biên → Quản lý")
        self.assertEqual(table.item(1, 4).text(), "Nguyễn Văn Quản Lý → Cư dân")
        self.assertEqual(table.item(1, 7).text(), "Thành công")
        self.assertEqual(table.item(2, 2).text(), "—")
        self.assertEqual(table.item(2, 5).text(), "Đăng xuất")
        self.assertEqual(table.item(3, 4).text(), "Nguyễn Văn Quản Lý → Cư dân, Nhân viên")
        self.assertEqual(table.item(3, 6).text(), "5 thành công, 1 thất bại")
        self.assertEqual(table.item(3, 7).text(), "Thất bại")
        view.close()

    def test_admin_log_requests_keep_the_ui_responsive_and_show_the_latest_result(self) -> None:
        _app = QApplication.instance() or QApplication([])
        first_started = threading.Event()
        release_first = threading.Event()
        socket_client = Mock(**{"is_connected.return_value": True})

        def query(_action, payload):
            keyword = payload["display_keyword"]
            if keyword == "truy vấn cũ":
                first_started.set()
                release_first.wait(2)
            return {"ok": True, "data": {"items": [{"log_type": "audit", "noi_dung": keyword}]}}

        socket_client.call.side_effect = query
        view = AdminLogsView(socket_client)
        heartbeat = Mock()
        QTimer.singleShot(0, heartbeat)
        with patch.object(view, "set_logs", wraps=view.set_logs) as show_logs:
            try:
                view.txt_keyword.setText("truy vấn cũ")
                view.btn_query.click()
                self.assertTrue(_wait_for_qt(first_started.is_set, 1000))
                self.assertTrue(_wait_for_qt(lambda: heartbeat.called, 1000))
                self.assertTrue(view.controller._request_running)
                self.assertFalse(release_first.is_set())
                for index in range(30):
                    view.cbo_result.setCurrentIndex(index % 3)
                    view.txt_keyword.setText(f"truy vấn {index}")
                    view.txt_keyword.returnPressed.emit()
                self.assertEqual(socket_client.call.call_count, 1)
            finally:
                release_first.set()

            self.assertTrue(_wait_for_qt(lambda: view.tbl_logs.rowCount() == 1, 3000))
            self.assertEqual(view.tbl_logs.item(0, 6).text(), "truy vấn 29")
            self.assertEqual(socket_client.call.call_count, 2)
            self.assertEqual(socket_client.call.call_args.args[1]["outcome"], "that_bai")
            shown_contents = [record.get("noi_dung") for call in show_logs.call_args_list for record in call.args[0]]
            self.assertEqual(shown_contents, ["truy vấn 29"])
        view.close()

    def test_admin_log_refresh_measures_rows_after_replacing_the_list(self) -> None:
        _app = QApplication.instance() or QApplication([])
        view = AdminLogsView()
        view.resize(1000, 620)
        view.show()
        table = view.tbl_logs
        records = [{"log_type": "auth", "ten_dang_nhap": f"cudan{row}", "ket_qua": "thanh_cong"}
                   for row in range(200)]
        view.set_logs(records)
        QApplication.processEvents()

        description = "Không thể ghi nhận lịch sử xe vào bãi do mất kết nối trong quá trình cập nhật. " * 3
        replacement = [{"log_type": "error", "muc_do": "ERROR", "noi_dung": description}, *records[1:]]
        with patch.object(WrappedTableTextDelegate, "_document", wraps=WrappedTableTextDelegate._document) as layout:
            view.set_logs(replacement)
            layout.assert_not_called()

        QApplication.processEvents()
        self.assertEqual(table.rowCount(), 200)
        self.assertEqual(table.item(0, 6).text(), description)
        self.assertGreater(table.rowHeight(0), table.rowHeight(1))
        view.close()

    def test_admin_system_overview_clears_stale_data_when_server_disconnects(self) -> None:
        _app = QApplication.instance() or QApplication([])
        client = Mock()
        client.is_connected.return_value = True
        client.call.return_value = {"ok": True, "data": {
            "db_connected": False, "connected_sessions": 3,
            "recent_errors": [{"timestamp": "2026-12-08T08:30:00", "nguon": "gate", "ma_loi": "ERR_GATE",
                               "noi_dung": "Không ghi được nhật ký cổng."}],
        }}
        view = AdminSystemOverviewView(client)
        view.show()
        self.assertFalse(hasattr(view, "btn_refresh"))
        self.assertTrue(view._refresh_timer.isActive())
        view._refresh_timer.timeout.emit()
        self.assertEqual(view.card_server.lbl_value.text(), "Hoạt động")
        self.assertEqual(view.card_database.lbl_value.text(), "Mất kết nối")
        self.assertEqual(view.card_sessions.lbl_value.text(), "3")
        self.assertEqual(view.tbl_errors.item(0, 0).text(), "08:30:00 08-12-2026")
        self.assertEqual(view.tbl_errors.item(0, 3).text(), "Không ghi được nhật ký cổng.")
        client.call.assert_called_once_with(Actions.ADMIN_SYSTEM_OVERVIEW, {"periodic_refresh": True}, timeout=6.0)

        client.is_connected.return_value = False
        view._refresh_timer.timeout.emit()
        self.assertEqual(view.card_server.lbl_value.text(), "Mất kết nối")
        self.assertEqual(view.card_database.lbl_value.text(), "—")
        self.assertEqual(view.card_sessions.lbl_value.text(), "—")
        self.assertEqual(view.tbl_errors.rowCount(), 0)
        view.close()
        self.assertFalse(view._refresh_timer.isActive())


if __name__ == "__main__":
    unittest.main(verbosity=2)
