"""Kiểm thử Đơn vị Client Controllers của Module M01 (100% Headless).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Đối tượng kiểm thử:
- DashboardClientController (fetch_dashboard_summary, ping_server, format_vnd)
- AdminClientController (list_accounts, get_account_detail, get_account_history, list_sessions, get_session_detail, query_logs)
"""

from typing import Any, Dict, List, Optional
import unittest

from modules.m01_core_network.client.controllers import (
    AdminClientController,
    DashboardClientController,
)
from shared.protocol import Actions


class MockSocketClient:
    """Mock SocketClient giả lập giao tiếp TCP/WSS không cần Qt hoặc Server thật."""

    def __init__(self, connected: bool = True) -> None:
        self._connected = connected
        self.calls: List[Dict[str, Any]] = []

    def is_connected(self) -> bool:
        return self._connected

    def call(
        self, action: str, payload: Optional[Dict[str, Any]] = None, timeout: float = 10.0
    ) -> Dict[str, Any]:
        self.calls.append({"action": action, "payload": payload or {}})
        responses: Dict[str, Dict[str, Any]] = {
            Actions.PING: {"ok": True, "data": {"pong": True}},
            Actions.DASHBOARD_SUMMARY: {
                "ok": True,
                "data": {"ky_thu_thang_nam": "12/2026", "pending_requests": {"tong_cho_duyet": 3}},
            },
            Actions.ADMIN_LIST_ACCOUNTS: {
                "ok": True,
                "data": {"total": 1, "items": [{"ma_tai_khoan": 2, "ten_dang_nhap": "quanly01"}]},
            },
            Actions.ADMIN_GET_ACCOUNT: {
                "ok": True,
                "data": {"account": {"ma_tai_khoan": 2}, "last_login": {}},
            },
            Actions.ADMIN_ACCOUNT_HISTORY: {
                "ok": True,
                "data": {"total": 1, "items": [{"loai_thao_tac": "KHOA_TK"}]},
            },
            Actions.ADMIN_LIST_SESSIONS: {
                "ok": True,
                "data": {"total": 1, "items": [{"session_id": "s1"}]},
            },
            Actions.ADMIN_GET_SESSION: {
                "ok": True,
                "data": {"session": {"session_id": "s1"}},
            },
            Actions.ADMIN_QUERY_LOGS: {
                "ok": True,
                "data": {"log_type": "audit", "total": 1, "items": [{"loai_thao_tac": "LOGIN"}]},
            },
        }
        return responses.get(action, {"ok": False, "error": "Unknown mock action"})


class TestM01ClientControllers(unittest.TestCase):
    """Kiểm thử hoạt động các Client Controller của M01."""

    def setUp(self) -> None:
        self.mock_socket = MockSocketClient(connected=True)
        self.dash_ctrl = DashboardClientController(self.mock_socket)
        self.admin_ctrl = AdminClientController(self.mock_socket)

    def test_dashboard_client_controller(self) -> None:
        self.assertTrue(self.dash_ctrl.is_connected())
        self.assertEqual(DashboardClientController.format_vnd(1500000), "1.500.000 đ")
        self.assertEqual(DashboardClientController.format_vnd("bad"), "0 đ")

        res_ping = self.dash_ctrl.ping_server()
        self.assertTrue(res_ping["ok"])
        self.assertTrue(res_ping["data"]["pong"])

        res_dash = self.dash_ctrl.fetch_dashboard_summary(ky_thu_thang_nam="12/2026")
        self.assertTrue(res_dash["ok"])
        self.assertEqual(res_dash["data"]["pending_requests"]["tong_cho_duyet"], 3)
        self.assertEqual(self.mock_socket.calls[-1]["action"], Actions.DASHBOARD_SUMMARY)

    def test_admin_client_controller_read_only_queries(self) -> None:
        r_acc = self.admin_ctrl.list_accounts(keyword="quanly", only_managers=True)
        self.assertTrue(r_acc["ok"])
        self.assertEqual(self.mock_socket.calls[-1]["payload"]["only_managers"], True)

        r_det = self.admin_ctrl.get_account_detail(2)
        self.assertTrue(r_det["ok"])

        r_hist = self.admin_ctrl.get_account_history(ma_tai_khoan=2, limit=50)
        self.assertTrue(r_hist["ok"])

        r_sess = self.admin_ctrl.list_sessions(ten_dang_nhap="admin", authenticated_only=True)
        self.assertTrue(r_sess["ok"])

        r_sdet = self.admin_ctrl.get_session_detail("s1")
        self.assertTrue(r_sdet["ok"])

        r_logs = self.admin_ctrl.query_logs(log_type="audit", keyword="LOGIN", limit=100)
        self.assertTrue(r_logs["ok"])
        self.assertEqual(self.mock_socket.calls[-1]["action"], Actions.ADMIN_QUERY_LOGS)

    def test_disconnected_socket_graceful_error(self) -> None:
        offline_ctrl = AdminClientController(None)
        self.assertFalse(offline_ctrl.is_connected())
        resp = offline_ctrl.list_accounts()
        self.assertFalse(resp["ok"])
        self.assertEqual(resp["error_code"], "NO_SOCKET")


if __name__ == "__main__":
    unittest.main()
