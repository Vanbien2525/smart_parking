from typing import Any, Dict
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox
from modules.monitoring_notify_stats.client.theme.components import (
    EmergencyDialog,
    ToastNotification,
)
from modules.monitoring_notify_stats.client.theme.tokens import Colors
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions, PushEvents
from modules.core_network.client.controllers.view_controller import ViewController


_LIVE_PAGES = {
    "vehicles": ("resident_overview", "3.2_my_vehicles", "3.4_track_vehicle", "2.5_lookup", "1.1_dashboard", "1.4_slots",
                 "4.10_requests_ro"),
    "parking": ("resident_overview", "3.2_my_vehicles", "3.4_track_vehicle",
                "1.1_dashboard", "1.6_monitor", "1.8_stats",
                "2.4_shift_revenue", "2.5_lookup", "2.6_monitor",
                "4.6_infra_ro", "4.7_finance_ro", "4.8_parking_ro", "4.10_requests_ro"),
    "billing": ("resident_overview", "3.5_bills", "1.1_dashboard", "1.7_billing", "1.8_stats",
                "2.4_shift_revenue", "2.8_resident_cash", "4.7_finance_ro"),
    "accounts": ("1.3_staff_resident", "2.5_lookup", "4.2_accounts", "4.6_infra_ro", "4.10_requests_ro"),
    "profile": ("resident_overview", "3.1_profile", "2.1_profile", "1.2_profile"),
    "sessions": ("4.2_accounts", "4.3_sessions", "4.5_dashboard_ro"),
    "logs": ("4.4_logs", "4.5_dashboard_ro"),
    "infra": ("1.4_slots", "1.6_monitor", "2.6_monitor", "4.8_parking_ro", "4.10_requests_ro"),
    "pricing": ("1.1_dashboard", "1.5_pricing", "3.2_my_vehicles", "4.7_finance_ro"),
    "sent_notices": ("1.10_notify", "4.9_notify_ro"),
    "residents_created": ("1.1_dashboard",),
    "shifts": ("1.1_dashboard", "2.4_shift_revenue"),
}


class MainWindowController(ViewController):
    def __init__(self, view, socket_client):
        super().__init__(view, socket_client)
        self._pending_pages = set()
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.timeout.connect(self._refresh_changed_pages)

    def _queue_refresh(self, topics):
        for topic in topics:
            self._pending_pages.update(key for key in _LIVE_PAGES.get(topic, ()) if self.view.get_page(key) is not None)
        if self._pending_pages:
            self._refresh_timer.start(0)

    def _refresh_changed_pages(self):
        dirty = self._pending_pages.copy()
        self._pending_pages.clear()
        self.view.invalidate_pages(dirty)

    def _bind_socket_signals(self) -> None:
        if self.socket_client is None:
            return
        self.socket_client.connection_state_changed.connect(self._on_connection_changed)
        self.socket_client.push_received.connect(self._on_push_received)

    def _sync_connection_indicator(self) -> None:
        view = self.view
        if self.socket_client is not None and self.socket_client.is_connected():
            view.lbl_socket_dot.setStyleSheet(f"color: {Colors.SUCCESS}; font-size: 13px;")
            view.lbl_socket_status.setText("Online")
        else:
            view.lbl_socket_dot.setStyleSheet(f"color: {Colors.ERROR}; font-size: 13px;")
            view.lbl_socket_status.setText("Mất kết nối")

    def _on_connection_changed(self, connected: bool, message: str) -> None:
        view = self.view
        if connected:
            view.lbl_socket_dot.setStyleSheet(f"color: {Colors.SUCCESS}; font-size: 13px;")
            view.lbl_socket_status.setText("Online")
        else:
            view.lbl_socket_dot.setStyleSheet(f"color: {Colors.ERROR}; font-size: 13px;")
            view.lbl_socket_status.setText(message or "Mất kết nối")
        if view.vai_tro == Roles.ADMIN.value:
            self._queue_refresh(("sessions",))

    def _on_push_received(self, event: str, data: Dict[str, Any]) -> None:
        view = self.view
        view.notification_pushed.emit(event, data)
        if event == PushEvents.EMERGENCY_ALERT:
            notify_id = int(data.get("ma_thong_bao") or 0)
            title = str(data.get("tieu_de") or "Cảnh báo khẩn cấp")
            content = str(data.get("noi_dung") or "")
            sender = str(data.get("ten_nguoi_gui") or "Ban Quản Lý Chung Cư Đào Tiên")
            sent_at = str(data.get("thoi_gian_gui") or "")

            view.set_unread_count(view._unread_count + 1)
            view.emergency_banner.show_alert(notify_id, title, content)

            # Tự động mở hộp thoại khẩn cấp và gửi ACK khi người dùng xác nhận
            dlg = EmergencyDialog(
                title=title,
                content=content,
                sender_name=sender,
                sent_at=sent_at,
                parent=view,
            )
            if dlg.exec():
                self._ack_emergency_by_id(notify_id)
                view.emergency_banner.setVisible(False)
            view._refresh_notify_views()

        elif event == PushEvents.NORMAL_NOTIFICATION:
            title = str(data.get("tieu_de") or "Thông báo mới")
            content = str(data.get("noi_dung") or "")
            view.set_unread_count(view._unread_count + 1)
            host = view.stack.currentWidget() if view.vai_tro == Roles.NHAN_VIEN.value else view
            ToastNotification.show_toast(host, f"{title}: {content}", variant="info", duration_ms=4500)
            view._refresh_notify_views()

        elif event == PushEvents.PARKING_STATE_CHANGED:
            view.parking_state_pushed.emit(data)
            self._queue_refresh(("parking", "logs"))

        elif event == PushEvents.DATA_CHANGED:
            topics = data.get("topics") or []
            if "inbox" in topics:
                view._refresh_notify_views()
            self._queue_refresh(topics)
            message = data.get("message")
            if message:
                if view.vai_tro in (Roles.CU_DAN.value, Roles.NHAN_VIEN.value):
                    ToastNotification.show_toast(view.stack.currentWidget(), message, from_top=True)
                else:
                    ToastNotification.show_toast(view, message)

        elif event == PushEvents.SESSION_REVOKED:
            if view._handling_revoked:
                return
            view._handling_revoked = True
            reason = str(data.get("reason") or "Phiên đăng nhập đã bị thu hồi từ máy chủ.")
            QMessageBox.warning(view, "Phiên làm việc bị thu hồi", reason)
            view.session_revoked.emit(reason)

    def _ack_emergency_by_id(self, notify_id: int) -> None:
        view = self.view
        if notify_id <= 0 or self.socket_client is None or not self.socket_client.is_connected():
            return
        try:
            self.socket_client.call(Actions.NOTIFY_ACK_EMERGENCY, {"ma_thong_bao": notify_id}, timeout=5.0)
            view._refresh_notify_views()
        except Exception:
            pass

    def _on_logout_clicked(self) -> None:
        view = self.view
        view._stop_all_cameras()
        if self.socket_client is not None and self.socket_client.is_connected():
            try:
                self.socket_client.call(Actions.AUTH_LOGOUT, {}, timeout=4.0)
            except Exception:
                pass
        view.logout_requested.emit()
