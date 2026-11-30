"""Kiểm thử Đơn vị Client Controllers cho Module M03 (Headless).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ kiểm thử:
- MainWindowController: Lắng nghe Push Events (EMERGENCY_ALERT, NORMAL_NOTIFICATION), kiểm tra ping, đếm unread.
- NotificationClientController: Soạn nháp, phát thông báo, retry, xem inbox, ACK khẩn cấp, đánh dấu đã đọc.
- MonitorClientController: Lấy bản đồ 2D/3D, xe đang đỗ, ô trống, ô đầy.
- StatisticsClientController: Thống kê lượt xe, so sánh cư dân/vãng lai, doanh thu, lịch sử xe vào/ra.
Chế độ: 100% Headless, sử dụng MockSocketClient.
"""

from typing import Any, Dict, List, Optional
import unittest

from modules.m03_ui_notify_statistics.client.controllers import (
    MainWindowController,
    MonitorClientController,
    NotificationClientController,
    StatisticsClientController,
)
from shared.protocol import Actions, PushEvents


class MockSocketClient:
    """Mock SocketClient giả lập gửi/nhận request mạng và bắt sự kiện Push."""

    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []
        self._connected = True
        self.push_listeners: List[Any] = []
        self.mock_responses: Dict[str, Dict[str, Any]] = {
            Actions.PING: {"ok": True, "data": {"pong": True, "server_time": "2026-11-30T10:00:00"}},
            Actions.NOTIFY_SAVE_DRAFT: {"ok": True, "data": {"draft_id": "DRAFT-1234", "total_drafts": 1}},
            Actions.NOTIFY_PUBLISH: {"ok": True, "data": {"thong_bao": {"ma_thong_bao": 10}, "so_gui_thanh_cong": 5}},
            Actions.NOTIFY_RETRY_FAILED: {"ok": True, "data": {"ma_thong_bao": 10, "retried_count": 2}},
            Actions.NOTIFY_LIST_SENT: {"ok": True, "data": {"total": 1, "items": [{"ma_thong_bao": 10}]}},
            Actions.NOTIFY_MY_INBOX: {"ok": True, "data": {"total": 2, "unread_count": 1, "emergency_unread_count": 1, "items": []}},
            Actions.NOTIFY_GET_DETAIL: {"ok": True, "data": {"notification": {"ma_thong_bao": 10, "tieu_de": "Test"}}},
            Actions.NOTIFY_MARK_READ: {"ok": True, "data": {"recipient": {"da_doc": True}}},
            Actions.NOTIFY_ACK_EMERGENCY: {"ok": True, "data": {"recipient": {"trang_thai_tiep_nhan": "da_tiep_nhan"}}},
            Actions.MONITOR_OVERVIEW_MAP: {"ok": True, "data": {"zones": [], "slots": [], "summary": {"tong_suc_chua": 100}}},
            Actions.MONITOR_ACTIVE_PARKINGS: {"ok": True, "data": {"total": 10, "items": []}},
            Actions.MONITOR_AVAILABLE_SLOTS: {"ok": True, "data": {"total": 25, "items": []}},
            Actions.MONITOR_OCCUPIED_SLOTS: {"ok": True, "data": {"total": 75, "items": []}},
            Actions.STATS_VEHICLE_TURNS: {"ok": True, "data": {"tong_luot": 150, "series": []}},
            Actions.STATS_RESIDENT_VS_VISITOR: {"ok": True, "data": {"tong_cu_dan": 100, "tong_vang_lai": 50, "series": []}},
            Actions.STATS_REVENUE: {"ok": True, "data": {"tong_doanh_thu": 15000000.0, "series": []}},
            Actions.HISTORY_ENTRIES: {"ok": True, "data": {"total": 50, "items": []}},
            Actions.HISTORY_EXITS: {"ok": True, "data": {"total": 45, "items": []}},
            Actions.HISTORY_SESSION_DETAIL: {"ok": True, "data": {"session": {"ma_luot_gui": "VL-01"}}},
            Actions.AUTH_LOGOUT: {"ok": True, "data": {"logged_out": True}},
        }

    def is_connected(self) -> bool:
        return self._connected

    def add_push_listener(self, listener: Any) -> None:
        self.push_listeners.append(listener)

    def trigger_push(self, event: str, data: Dict[str, Any]) -> None:
        for listener in self.push_listeners:
            listener(event, data)

    def call(
        self, action: str, payload: Optional[Dict[str, Any]] = None, timeout: float = 10.0
    ) -> Dict[str, Any]:
        self.calls.append({"action": action, "payload": payload or {}})
        return self.mock_responses.get(
            action,
            {"ok": True, "data": {"default": True}},
        )


class TestM03ClientControllers(unittest.TestCase):
    """Kiểm thử hoạt động của các Client Controller trong Module M03."""

    def setUp(self) -> None:
        self.mock_socket = MockSocketClient()
        self.main_ctrl = MainWindowController(socket_client=self.mock_socket)
        self.notify_ctrl = NotificationClientController(socket_client=self.mock_socket)
        self.monitor_ctrl = MonitorClientController(socket_client=self.mock_socket)
        self.stats_ctrl = StatisticsClientController(socket_client=self.mock_socket)

    def test_main_window_controller_push_and_ping(self) -> None:
        """Kiểm tra MainWindowController nhận diện sự kiện Push và gửi PING."""
        received_alerts: List[Dict[str, Any]] = []
        self.main_ctrl.add_listener(PushEvents.EMERGENCY_ALERT, lambda d: received_alerts.append(d))

        # Giả lập socket nhận sự kiện EMERGENCY_ALERT từ server
        self.mock_socket.trigger_push(PushEvents.EMERGENCY_ALERT, {"tieu_de": "Cháy tầng hầm", "muc_do": "khan_cap"})
        self.assertEqual(len(received_alerts), 1)
        self.assertEqual(received_alerts[0]["tieu_de"], "Cháy tầng hầm")

        # Kiểm tra ping & đếm unread
        ping_res = self.main_ctrl.check_connection()
        self.assertTrue(ping_res["ok"])
        self.assertTrue(ping_res["data"]["pong"])

        cnt = self.main_ctrl.get_unread_notification_count()
        self.assertEqual(cnt, 1)

    def test_notification_client_controller(self) -> None:
        """Kiểm tra các hành động của NotificationClientController."""
        # 1. Soạn nháp
        res_draft = self.notify_ctrl.save_draft({"tieu_de": "Bảo trì thang máy", "noi_dung": "Chi tiết"})
        self.assertTrue(res_draft["ok"])
        self.assertEqual(res_draft["data"]["draft_id"], "DRAFT-1234")

        # 2. Phát thông báo
        res_pub = self.notify_ctrl.publish_notification({"draft_id": "DRAFT-1234"})
        self.assertTrue(res_pub["ok"])

        # 3. Retry thất bại
        res_retry = self.notify_ctrl.retry_failed(10, include_unacked=True)
        self.assertTrue(res_retry["ok"])

        # 4. Hộp thư & ACK
        inbox = self.notify_ctrl.get_my_inbox(only_unread=True)
        self.assertTrue(inbox["ok"])

        ack = self.notify_ctrl.ack_emergency(10)
        self.assertTrue(ack["ok"])
        self.assertEqual(ack["data"]["recipient"]["trang_thai_tiep_nhan"], "da_tiep_nhan")

        # 5. Đánh dấu đã đọc
        read = self.notify_ctrl.mark_as_read(10)
        self.assertTrue(read["ok"])

    def test_monitor_client_controller(self) -> None:
        """Kiểm tra các truy vấn giám sát ô đỗ của MonitorClientController."""
        overview = self.monitor_ctrl.get_overview_map(ma_khu_vuc="KVA")
        self.assertTrue(overview["ok"])
        self.assertIn("summary", overview["data"])

        active = self.monitor_ctrl.get_active_parkings({"ma_khu_vuc": "KVA"})
        self.assertTrue(active["ok"])

        avail = self.monitor_ctrl.get_available_slots("KVA", include_allocated=True)
        self.assertTrue(avail["ok"])

        occ = self.monitor_ctrl.get_occupied_slots("KVA", bien_so_xe="30A")
        self.assertTrue(occ["ok"])

    def test_statistics_client_controller(self) -> None:
        """Kiểm tra các truy vấn biểu đồ và lịch sử của StatisticsClientController."""
        turns = self.stats_ctrl.get_vehicle_turns("2026-11-01", "2026-11-30", "KVA")
        self.assertTrue(turns["ok"])
        self.assertEqual(turns["data"]["tong_luot"], 150)

        comp = self.stats_ctrl.get_resident_vs_visitor("2026-11-01", "2026-11-30")
        self.assertTrue(comp["ok"])

        rev = self.stats_ctrl.get_revenue_statistics("2026-11-01", "2026-11-30", group_by="month")
        self.assertTrue(rev["ok"])

        entries = self.stats_ctrl.get_history_entries({"limit": 50})
        self.assertTrue(entries["ok"])

        exits = self.stats_ctrl.get_history_exits({"limit": 50})
        self.assertTrue(exits["ok"])

        detail = self.stats_ctrl.get_history_session_detail("VL-01")
        self.assertTrue(detail["ok"])
        self.assertEqual(detail["data"]["session"]["ma_luot_gui"], "VL-01")


if __name__ == "__main__":
    unittest.main()
