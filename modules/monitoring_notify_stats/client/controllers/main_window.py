from typing import Any, Dict
from PySide6.QtWidgets import QMessageBox
from modules.monitoring_notify_stats.client.theme.components import (
    EmergencyDialog,
    ToastNotification,
)
from modules.monitoring_notify_stats.client.theme.tokens import Colors
from modules.core_network.shared.protocol import Actions, PushEvents
from modules.core_network.client.controllers.view_controller import ViewController


class MainWindowController(ViewController):
    def _bind_socket_signals(self) -> None:
        if self.socket_client is None:
            return
        self.socket_client.connection_state_changed.connect(self._on_connection_changed)
        self.socket_client.latency_updated.connect(self._on_latency_updated)
        self.socket_client.push_received.connect(self._on_push_received)

    def _sync_connection_indicator(self) -> None:
        view = self.view
        if self.socket_client is not None and self.socket_client.is_connected():
            latency = self.socket_client.last_latency_ms()
            ping_txt = f"Online · {latency}ms" if latency is not None else "Online"
            view.lbl_socket_dot.setStyleSheet(f"color: {Colors.SUCCESS}; font-size: 13px;")
            view.lbl_socket_status.setText(ping_txt)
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

    def _on_latency_updated(self, latency_ms: int) -> None:
        view = self.view
        if self.socket_client is not None and self.socket_client.is_connected():
            view.lbl_socket_dot.setStyleSheet(f"color: {Colors.SUCCESS}; font-size: 13px;")
            view.lbl_socket_status.setText(f"Online · {latency_ms}ms")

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
            ToastNotification.show_toast(view, f"{title}: {content}", variant="info", duration_ms=4500)
            view._refresh_notify_views()

        elif event == PushEvents.PARKING_STATE_CHANGED:
            view.parking_state_pushed.emit(data)
            for key in ("1.1_dashboard", "1.6_monitor", "2.6_monitor", "3.4_track_vehicle", "4.5_dashboard_ro", "4.8_parking_ro"):
                page = view._pages.get(key)
                if page is not None and hasattr(page, "refresh_data"):
                    try:
                        page.refresh_data()
                    except Exception:
                        pass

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
