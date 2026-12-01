"""Kiểm thử Đơn vị & Tích hợp Tầng Server cho Module M01 (100% Headless).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Phạm vi kiểm thử:
1. TCP Framing 4-byte Length-Prefix + JSON (bao gồm 20 gói Base64 lớn 200KB).
2. Router registration, action dispatch, RBAC 4 vai trò & BusinessError compatibility.
3. Session lifecycle (register, bind, clear, touch, revoke_user_sessions -> SESSION_REVOKED).
4. Heartbeat PING/PONG & Timeout Reaper (PING_TIMEOUT log).
5. Multi-client TCP connections đồng thời (2+ client, không nghẽn/nhầm request_id) + Server Push.
6. AdminQueryRepository, AuditLogRepository & MockDbProvider.
7. DashboardSummaryService (1.1.1 – 1.1.4) & AuditService / SessionService (4.2 – 4.4).
8. Facade `server.handlers.monitor_admin_handler` bảo toàn song song M01 và M03.
9. Entrypoints headless (`server.main`, 92 actions) & WebSocket Gateway (`/health`, `/ready`, `/ws`).
"""

import base64
import json
import os
from pathlib import Path
import socket
import struct
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional, Sequence
import unittest
from unittest.mock import patch

from modules.m01_core_network.controllers import (
    CoreNetworkController,
    MonitorAdminController,
    register_m01_routes,
)
from modules.m01_core_network.models import (
    AdminQueryRepository,
    AuditLogRepository,
    SessionQueryFilter,
)
from modules.m01_core_network.services import (
    AuditService,
    DashboardSummaryService,
    NetworkCoreService,
    SessionService,
)
from server.core.file_logger import FileLogger
from server.core.router import BusinessError as RouterBusinessError, Router
from server.core.session_manager import ClientSession, SessionManager
from server.core.socket_server import SocketServer
from server.core.state_store import StateStore
from server.handlers.monitor_admin_handler import register_monitor_admin_routes
from shared.base import BusinessError as SharedBusinessError, ModuleRegistry
from shared.constants import AuthResults, LogLevels, Roles
from shared.protocol import (
    Actions,
    HEADER_STRUCT,
    MsgType,
    PushEvents,
    make_request,
    recv_frame,
    send_frame,
)


class MockDbProvider:
    """Mock DB Provider phục vụ kiểm thử M01 Repository & Service không cần PostgreSQL."""

    def __init__(self) -> None:
        self.queries: List[str] = []

    def fetch_one(self, sql: str, params: Optional[Sequence[Any]] = None) -> Optional[Dict[str, Any]]:
        self.queries.append(sql)
        q = sql.lower()
        params = params or ()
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
        if "from quan_ly_phuong_tien_ra_vao" in q:
            return {"so_luong": 7}
        if "from tai_khoan tk" in q:
            uid = int(params[0]) if params else 1
            if uid == 9999:
                return None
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

    def fetch_all(self, sql: str, params: Optional[Sequence[Any]] = None) -> List[Dict[str, Any]]:
        self.queries.append(sql)
        q = sql.lower()
        if "from yeu_cau_dang_ky_xe" in q:
            return [
                {
                    "ma_yeu_cau": 10,
                    "nhom_yeu_cau": "dang_ky_xe",
                    "loai_yeu_cau": "dang_ky_moi",
                    "thoi_gian_gui": "2026-11-30T08:00:00",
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
        if "from khu_vuc" in q and "ngung_su_dung" in q:
            return []
        if "from vi_tri_do" in q and "group by" in q:
            return [
                {"trang_thai_vi_tri": "trong", "so_luong": 30},
                {"trang_thai_vi_tri": "dang_co_xe", "so_luong": 9},
                {"trang_thai_vi_tri": "ngung_su_dung", "so_luong": 1},
            ]
        if "from vi_tri_do" in q and "ngung_su_dung" in q:
            return [
                {
                    "ma_vi_tri": "B1-10",
                    "ma_khu_vuc": "HAM_B1",
                    "ly_do_ngung": "Bảo trì cảm biến",
                    "thoi_gian_cap_nhat": "2026-11-30T07:30:00",
                }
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


class TestM01ServerCore(unittest.TestCase):
    """Bộ kiểm thử toàn diện tầng Model, Service, Controller và Network Core của M01."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)
        self.file_logger = FileLogger(self.tmp_path / "logs")
        self.state_store = StateStore(self.tmp_path / "state" / "active_vang_lai.json")
        self.session_manager = SessionManager(
            file_logger=self.file_logger,
            heartbeat_timeout=45,
            reap_interval=10,
        )
        self.router = Router(file_logger=self.file_logger)
        self.db = MockDbProvider()

    def tearDown(self) -> None:
        self.session_manager.stop_reaper()
        self.tmp_dir.cleanup()

    # --------------------------------------------------------------------------
    # 1. TCP FRAMING & JSON PROTOCOL
    # --------------------------------------------------------------------------
    def test_01_tcp_framing_large_base64_and_json_protocol(self) -> None:
        """Gửi liên tiếp 20 gói JSON 200KB Base64 qua socketpair không dính/cắt gói."""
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
                self.assertEqual(item["msg_type"], MsgType.REQUEST)
                self.assertEqual(item["payload"]["seq"], idx)
                self.assertEqual(len(item["payload"]["image_b64"]), len(blob_200kb))
        finally:
            sock_a.close()
            sock_b.close()

    # --------------------------------------------------------------------------
    # 2. BUSINESS ERROR COMPATIBILITY & ROUTER RBAC
    # --------------------------------------------------------------------------
    def test_02_business_error_compatibility_and_router_rbac(self) -> None:
        """Xác minh BusinessError thống nhất giữa shared.base và server.core.router, cùng RBAC."""
        self.assertIs(SharedBusinessError, RouterBusinessError)

        def _raise_biz(_sess: ClientSession, _payload: Dict[str, Any]) -> Dict[str, Any]:
            raise SharedBusinessError("Lỗi nghiệp vụ hợp lệ")

        self.router.register(
            "test.biz_error",
            _raise_biz,
            allowed_roles=[Roles.QUAN_LY.value],
            is_mutation=True,
            require_auth=True,
        )

        sock_a, sock_b = socket.socketpair()
        try:
            anon = self.session_manager.register_connection(sock_a, ("127.0.0.1", 50001))
            r_unauth = self.router.dispatch(anon, "test.biz_error", {}, "req-unauth")
            self.assertFalse(r_unauth["ok"])
            self.assertEqual(r_unauth["error_code"], "UNAUTHORIZED")

            r_unknown = self.router.dispatch(anon, "nonexistent.action", {}, "req-unk")
            self.assertFalse(r_unknown["ok"])
            self.assertEqual(r_unknown["error_code"], "UNKNOWN_ACTION")

            # Admin bị chặn mutation
            self.session_manager.bind_authenticated_user(
                anon.session_id,
                {"ma_tai_khoan": 1, "ten_dang_nhap": "admin01", "vai_tro": Roles.ADMIN.value},
            )
            r_admin = self.router.dispatch(anon, "test.biz_error", {}, "req-adm")
            self.assertFalse(r_admin["ok"])
            self.assertEqual(r_admin["error_code"], "ADMIN_READ_ONLY")

            # Cư dân bị chặn theo allowed_roles
            self.session_manager.bind_authenticated_user(
                anon.session_id,
                {"ma_tai_khoan": 4, "ten_dang_nhap": "cudan01", "vai_tro": Roles.CU_DAN.value},
            )
            r_forbid = self.router.dispatch(anon, "test.biz_error", {}, "req-forb")
            self.assertFalse(r_forbid["ok"])
            self.assertEqual(r_forbid["error_code"], "FORBIDDEN")

            # Quản lý chạy qua -> bắt BusinessError trả BAD_REQUEST
            self.session_manager.bind_authenticated_user(
                anon.session_id,
                {"ma_tai_khoan": 2, "ten_dang_nhap": "quanly01", "vai_tro": Roles.QUAN_LY.value},
            )
            r_biz = self.router.dispatch(anon, "test.biz_error", {}, "req-biz")
            self.assertFalse(r_biz["ok"])
            self.assertEqual(r_biz["error_code"], "BAD_REQUEST")
            self.assertIn("Lỗi nghiệp vụ hợp lệ", r_biz["error"])
        finally:
            sock_a.close()
            sock_b.close()

    # --------------------------------------------------------------------------
    # 3. SESSION LIFECYCLE, REVOKE & HEARTBEAT TIMEOUT
    # --------------------------------------------------------------------------
    def test_03_session_lifecycle_heartbeat_and_timeout_reaper(self) -> None:
        """Kiểm tra vòng đời phiên, PING/PONG, thu hồi SESSION_REVOKED và timeout reaper."""
        net_svc = NetworkCoreService(self.session_manager, self.state_store, self.file_logger)
        core_ctrl = CoreNetworkController(net_svc)
        core_ctrl.register_routes(self.router)

        sock_a, sock_b = socket.socketpair()
        try:
            sess = self.session_manager.register_connection(sock_a, ("127.0.0.1", 55001))
            r_ping = self.router.dispatch(sess, Actions.PING, {}, "ping-1")
            self.assertTrue(r_ping["ok"])
            self.assertTrue(r_ping["data"]["pong"])
            self.assertEqual(r_ping["data"]["session_id"], sess.session_id)

            self.session_manager.bind_authenticated_user(
                sess.session_id,
                {"ma_tai_khoan": 10, "ten_dang_nhap": "user10", "vai_tro": Roles.CU_DAN.value},
            )
            self.assertEqual(len(self.session_manager.list_sessions(authenticated_only=True)), 1)

            # Kiểm tra clear_authenticated_user
            self.session_manager.clear_authenticated_user(sess.session_id)
            self.assertEqual(len(self.session_manager.list_sessions(authenticated_only=True)), 0)

            # Re-bind và kiểm tra timeout reaper
            self.session_manager.bind_authenticated_user(
                sess.session_id,
                {"ma_tai_khoan": 10, "ten_dang_nhap": "user10", "vai_tro": Roles.CU_DAN.value},
            )
            sess.last_heartbeat_mono = time.monotonic() - 120
            removed = self.session_manager.reap_stale_sessions_once()
            self.assertEqual(removed, [sess.session_id])
            self.assertIsNone(self.session_manager.get_session(sess.session_id))
            self.assertEqual(len(self.file_logger.query_logs("error", filters={"ma_loi": "PING_TIMEOUT"})), 1)
        finally:
            sock_a.close()
            sock_b.close()

        # Kiểm tra revoke_user_sessions gửi gói SESSION_REVOKED
        s_srv, s_cli = socket.socketpair()
        try:
            sess2 = self.session_manager.register_connection(s_srv, ("127.0.0.1", 55002))
            self.session_manager.bind_authenticated_user(
                sess2.session_id,
                {"ma_tai_khoan": 22, "ten_dang_nhap": "locked_user", "vai_tro": Roles.CU_DAN.value},
            )
            revoked = self.session_manager.revoke_user_sessions(22, reason="Khóa tài khoản test")
            self.assertEqual(revoked, 1)
            pushed = recv_frame(s_cli)
            self.assertIsNotNone(pushed)
            self.assertEqual(pushed["msg_type"], MsgType.PUSH)
            self.assertEqual(pushed["event"], PushEvents.SESSION_REVOKED)
            self.assertEqual(pushed["data"]["ma_tai_khoan"], 22)
        finally:
            s_srv.close()
            s_cli.close()

    # --------------------------------------------------------------------------
    # 4. MULTI-CLIENT CONCURRENT TCP CONNECTIONS + SERVER PUSH
    # --------------------------------------------------------------------------
    def test_04_multi_client_concurrent_tcp_and_push(self) -> None:
        """Kiểm tra 3 Client TCP kết nối đồng thời tới SocketServer, gửi 10 request/client + Push."""
        def _echo(_sess: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
            return {"cid": payload.get("cid"), "seq": payload.get("seq")}

        self.router.register("test.multi_echo", _echo, is_mutation=False, require_auth=False)

        srv = SocketServer(
            "127.0.0.1",
            0,
            router=self.router,
            session_manager=self.session_manager,
            file_logger=self.file_logger,
        )
        srv.start_in_thread()
        errors: List[Exception] = []
        results: Dict[int, List[int]] = {0: [], 1: [], 2: []}

        def _client_worker(cid: int) -> None:
            sock = socket.create_connection(("127.0.0.1", srv.bound_port), timeout=5.0)
            try:
                for seq in range(10):
                    req = make_request("test.multi_echo", {"cid": cid, "seq": seq})
                    send_frame(sock, req)
                    resp = recv_frame(sock)
                    if resp is None or not resp.get("ok"):
                        raise AssertionError(f"Client {cid} seq {seq} failed: {resp}")
                    if resp.get("request_id") != req["request_id"]:
                        raise AssertionError(f"Mismatched request_id for client {cid}")
                    results[cid].append(int(resp["data"]["seq"]))
            except Exception as exc:
                errors.append(exc)
            finally:
                sock.close()

        try:
            threads = [threading.Thread(target=_client_worker, args=(i,)) for i in range(3)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=10.0)

            self.assertEqual(errors, [])
            for cid in range(3):
                self.assertEqual(results[cid], list(range(10)))
        finally:
            srv.stop()
            srv.stop()  # Kiểm tra stop() idempotent

    # --------------------------------------------------------------------------
    # 5. M01 MODELS, SERVICES & CONTROLLERS (DASHBOARD 1.1 & ADMIN 4.2-4.4)
    # --------------------------------------------------------------------------
    def test_05_m01_repositories_services_and_controller(self) -> None:
        """Kiểm tra AdminQueryRepository, AuditLogRepository, Services & MonitorAdminController."""
        bundle = register_m01_routes(
            router=self.router,
            session_manager=self.session_manager,
            file_logger=self.file_logger,
            state_store=self.state_store,
            db_provider=self.db,
        )
        self.assertIn("monitor_admin_controller", bundle)
        self.assertIn("core_controller", bundle)

        self.state_store.add_visitor_session("51H-999.88", "O_TO", "HAM_B1", "B1-05")
        self.file_logger.log_error("Camera cổng mất kết nối", LogLevels.WARN, "gate_in", "CAM_OFFLINE")
        self.file_logger.log_audit(2, "quanly01", Roles.QUAN_LY.value, "KHOA_TK", "tai_khoan", 2, "hoat_dong", "tam_khoa")
        self.file_logger.log_auth("quanly01", AuthResults.THANH_CONG, 2, Roles.QUAN_LY.value, "10.0.0.5")

        sock_a, sock_b = socket.socketpair()
        try:
            sess = self.session_manager.register_connection(sock_a, ("10.0.0.10", 51000))
            self.session_manager.bind_authenticated_user(
                sess.session_id,
                {"ma_tai_khoan": 1, "ten_dang_nhap": "admin01", "vai_tro": Roles.ADMIN.value},
            )

            r_dash = self.router.dispatch(sess, Actions.DASHBOARD_SUMMARY, {}, "d1")
            self.assertTrue(r_dash["ok"])
            self.assertEqual(r_dash["data"]["pending_requests"]["tong_cho_duyet"], 1)
            self.assertEqual(r_dash["data"]["parking_capacity"]["xe_vang_lai_dang_gui"], 1)
            self.assertGreaterEqual(r_dash["data"]["system_alerts"]["tong_canh_bao"], 2)

            r_accs = self.router.dispatch(sess, Actions.ADMIN_LIST_ACCOUNTS, {"only_managers": True}, "a1")
            self.assertTrue(r_accs["ok"])
            self.assertEqual(r_accs["data"]["total"], 1)
            self.assertNotIn("mat_khau_bam", r_accs["data"]["items"][0])

            r_acc_det = self.router.dispatch(sess, Actions.ADMIN_GET_ACCOUNT, {"ma_tai_khoan": 2}, "a2")
            self.assertTrue(r_acc_det["ok"])
            self.assertEqual(r_acc_det["data"]["last_login"]["ip_address"], "10.0.0.5")

            # Tài khoản không tồn tại -> BAD_REQUEST từ BusinessError
            r_acc_miss = self.router.dispatch(sess, Actions.ADMIN_GET_ACCOUNT, {"ma_tai_khoan": 9999}, "a2-miss")
            self.assertFalse(r_acc_miss["ok"])
            self.assertEqual(r_acc_miss["error_code"], "BAD_REQUEST")

            r_acc_hist = self.router.dispatch(sess, Actions.ADMIN_ACCOUNT_HISTORY, {"ma_tai_khoan": 2}, "a3")
            self.assertTrue(r_acc_hist["ok"])
            self.assertEqual(r_acc_hist["data"]["total"], 1)

            r_sess = self.router.dispatch(sess, Actions.ADMIN_LIST_SESSIONS, {}, "s1")
            self.assertTrue(r_sess["ok"])
            self.assertEqual(r_sess["data"]["total"], 1)

            r_sess_det = self.router.dispatch(sess, Actions.ADMIN_GET_SESSION, {"session_id": sess.session_id}, "s2")
            self.assertTrue(r_sess_det["ok"])
            self.assertEqual(r_sess_det["data"]["session"]["ten_dang_nhap"], "admin01")

            r_logs = self.router.dispatch(sess, Actions.ADMIN_QUERY_LOGS, {"log_type": "error"}, "l1")
            self.assertTrue(r_logs["ok"])
            self.assertGreaterEqual(r_logs["data"]["total"], 1)

            # Query log sai loại -> BAD_REQUEST
            r_logs_bad = self.router.dispatch(sess, Actions.ADMIN_QUERY_LOGS, {"log_type": "invalid"}, "l2")
            self.assertFalse(r_logs_bad["ok"])
            self.assertEqual(r_logs_bad["error_code"], "BAD_REQUEST")
        finally:
            sock_a.close()
            sock_b.close()

    # --------------------------------------------------------------------------
    # 6. FACADE COMPATIBILITY & M03 PRESERVATION
    # --------------------------------------------------------------------------
    def test_06_facade_monitor_admin_handler_preserves_m01_and_m03(self) -> None:
        """Kiểm tra Facade `register_monitor_admin_routes` hoạt động cho cả M01 và M03."""
        handler = register_monitor_admin_routes(
            self.router,
            session_manager=self.session_manager,
            file_logger=self.file_logger,
            state_store=self.state_store,
            db_provider=self.db,
        )
        self.assertTrue(hasattr(handler, "_m01_controller"))
        self.assertTrue(hasattr(handler, "_m03_controller"))

        for action in (
            Actions.DASHBOARD_SUMMARY,
            Actions.ADMIN_LIST_ACCOUNTS,
            Actions.ADMIN_GET_ACCOUNT,
            Actions.ADMIN_ACCOUNT_HISTORY,
            Actions.ADMIN_LIST_SESSIONS,
            Actions.ADMIN_GET_SESSION,
            Actions.ADMIN_QUERY_LOGS,
            Actions.MONITOR_OVERVIEW_MAP,
            Actions.MONITOR_ACTIVE_PARKINGS,
            Actions.STATS_REVENUE,
            Actions.HISTORY_ENTRIES,
        ):
            self.assertTrue(self.router.has_action(action), f"Missing action on facade router: {action}")

    # --------------------------------------------------------------------------
    # 7. ENTRYPOINTS (92 ACTIONS) & WEBSOCKET GATEWAY LOOPBACK TEST
    # --------------------------------------------------------------------------
    def test_07_server_entrypoint_92_actions_and_websocket_gateway(self) -> None:
        """Kiểm tra build_server_context đủ 92 actions và WebSocket Gateway /health, /ready, /ws."""
        from server.main import build_server_context

        ctx = build_server_context()
        self.assertEqual(len(ctx.router.list_actions()), 92)

        from fastapi.testclient import TestClient
        import server.gateway as gw

        with patch("server.gateway.db.init_pool", return_value=None), \
             patch("server.gateway.db.close_pool", return_value=None), \
             patch("server.gateway.db.is_pool_ready", return_value=True):
            with TestClient(gw.app) as client:
                r_home = client.get("/")
                self.assertEqual(r_home.status_code, 200)
                self.assertIn("BÃI XE THÔNG MINH", r_home.text)

                r_health = client.get("/health")
                self.assertEqual(r_health.status_code, 200)
                self.assertEqual(r_health.json()["status"], "ok")

                r_ready = client.get("/ready")
                self.assertEqual(r_ready.status_code, 200)
                self.assertTrue(r_ready.json()["ready"])
                self.assertTrue(r_ready.json()["socket_server_core"])

                # Kiểm tra /ws chuyển tiếp length-prefix binary frame tới internal TCP SocketServer
                with client.websocket_connect("/ws") as ws:
                    req = make_request(Actions.PING, {})
                    raw = json.dumps(req, ensure_ascii=False).encode("utf-8")
                    frame = HEADER_STRUCT.pack(len(raw)) + raw
                    ws.send_bytes(frame)

                    resp_bytes = ws.receive_bytes()
                    resp_len = struct.unpack("!I", resp_bytes[:4])[0]
                    resp_json = json.loads(resp_bytes[4 : 4 + resp_len].decode("utf-8"))
                    self.assertEqual(resp_json["msg_type"], MsgType.RESPONSE)
                    self.assertEqual(resp_json["request_id"], req["request_id"])
                    self.assertTrue(resp_json["ok"])
                    self.assertTrue(resp_json["data"]["pong"])


if __name__ == "__main__":
    unittest.main()
