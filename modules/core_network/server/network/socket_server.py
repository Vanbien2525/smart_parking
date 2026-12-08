"""Lõi ThreadingTCPServer xử lý đồng thời nhiều Client qua 1 kết nối TCP/Client."""

import logging
import socket
import socketserver
import threading
import time
from typing import Any, Optional, Tuple

from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.services.packet_summary import describe_packet
from modules.core_network.server.services.realtime import publish_change, publish_session_change
from modules.core_network.server.network.router import Router
from modules.core_network.server.models.session_manager import ClientSession, SessionManager
from modules.core_network.shared.constants import LogLevels, Roles
from modules.core_network.shared.protocol import Actions, MsgType, enable_tcp_keepalive, encode_frame, make_response, recv_frame_with_size


_LOGGER = logging.getLogger(__name__)
_INITIAL_PAGES = {
    Roles.CU_DAN.value: ("Tổng quan", {
        Actions.AUTH_GET_PROFILE, Actions.VEHICLE_RESIDENT_LIST,
        Actions.BILLING_MY_INVOICES, Actions.NOTIFY_MY_INBOX, Actions.VEHICLE_GET_CAVET,
    }),
    Roles.NHAN_VIEN.value: ("Kiểm soát xe vào", {Actions.PING}),
    Roles.QUAN_LY.value: ("Tổng quan", {
        Actions.DASHBOARD_SUMMARY, Actions.STATS_REVENUE,
        Actions.STATS_VEHICLE_TURNS, Actions.SHIFT_LIST_SCHEDULE,
    }),
    Roles.ADMIN.value: ("Tổng quan hệ thống", {Actions.ADMIN_SYSTEM_OVERVIEW}),
}


class _ClientRequestHandler(socketserver.BaseRequestHandler):
    """Worker thread phục vụ vòng đời một kết nối TCP Client."""

    server: "ParkingTCPServer"  # type: ignore[assignment]

    def _record_activity(self, session: ClientSession, event: str, **fields: Any) -> None:
        logger = self.server.file_logger
        if logger is None:
            return
        details = {
            "session_id": session.session_id,
            "ip_address": session.ip_address,
            "port": session.port,
            "ma_tai_khoan": session.ma_tai_khoan,
            "ten_dang_nhap": session.ten_dang_nhap,
            "vai_tro": session.vai_tro,
            **fields,
        }
        try:
            logger.log_activity(event, **details)
        except OSError:
            _LOGGER.exception("Không ghi được nhật ký hoạt động TCP")

    def handle(self) -> None:
        session_mgr = self.server.session_manager
        router = self.server.router
        logger = self.server.file_logger
        enable_tcp_keepalive(self.request)
        session = session_mgr.register_connection(self.request, self.client_address)
        logged_out = False
        request_number = 0
        self._record_activity(session, "client_connected")

        try:
            while not self.server.is_stopping:
                try:
                    received = recv_frame_with_size(self.request)
                except ValueError as exc:
                    if logger is not None:
                        logger.log_error(
                            noi_dung=f"Khung tin TCP không hợp lệ từ {session.ip_address}:{session.port}",
                            muc_do=LogLevels.WARN,
                            nguon="socket_server",
                            ma_loi="MALFORMED_FRAME",
                            chi_tiet=str(exc),
                        )
                    session.send_message(
                        make_response("", ok=False, error=f"Dữ liệu khung tin không hợp lệ: {exc}", error_code="MALFORMED_FRAME")
                    )
                    break
                except OSError:
                    break

                if received is None:
                    break
                frame, request_bytes = received

                session_mgr.touch(session.session_id)

                if not isinstance(frame, dict) or frame.get("msg_type", MsgType.REQUEST) != MsgType.REQUEST:
                    self._record_activity(session, "frame_rejected", error_code="UNEXPECTED_FRAME",
                                          request_packet=describe_packet(None, request_bytes))
                    continue

                request_id = str(frame.get("request_id") or "")
                action = str(frame.get("action") or "")
                payload = frame.get("payload")
                request_number += 1
                metadata = {"request_id": request_id[:120], "action": action[:120],
                            "exchange_id": f"{session.session_id}:{request_number}"}
                if (isinstance(payload, dict) and payload.get("periodic_refresh") is True
                        and (action == Actions.ADMIN_SYSTEM_OVERVIEW
                             or (action == Actions.NOTIFY_MY_INBOX and payload.get("auto_ack") is False))):
                    metadata["periodic_refresh"] = True
                elif session.ma_tai_khoan is not None and session.vai_tro in _INITIAL_PAGES:
                    page, actions = _INITIAL_PAGES[session.vai_tro]
                    group = frame.get("initial_page_group")
                    if (action in actions and isinstance(group, str) and len(group) == 32
                            and all(char in "0123456789abcdef" for char in group)):
                        metadata.update(initial_page_group=group, initial_page=page)
                auth_action = action in (Actions.AUTH_LOGIN, Actions.AUTH_LOGOUT)
                preview = payload if isinstance(payload, dict) and not auth_action and router.has_action(action) else None
                request_packet = describe_packet(preview, request_bytes)
                self._record_activity(session, "request_received", **metadata, request_packet=request_packet, payload=preview)
                self._record_activity(session, "request_processing", **metadata)

                authenticated_user = {"ten_dang_nhap": session.ten_dang_nhap, "vai_tro": session.vai_tro,
                                      "ma_tai_khoan": session.ma_tai_khoan}
                started = time.monotonic()
                response = router.dispatch(session, action, payload, request_id)
                elapsed_ms = round((time.monotonic() - started) * 1000, 2)
                logged_out = action == Actions.AUTH_LOGOUT and response["ok"]

                sent = False
                response_packet = None
                try:
                    encoded = encode_frame(response)
                    response_packet = describe_packet(response["data"], len(encoded))
                    sent = session.send_encoded_frame(encoded)
                finally:
                    self._record_activity(
                        session,
                        "client_request",
                        **metadata,
                        **(authenticated_user if logged_out else {}),
                        request_packet=request_packet,
                        response_packet=response_packet,
                        payload=preview,
                        ok=response["ok"],
                        error_code=response.get("error_code"),
                        response_data=None if auth_action else response["data"],
                        response_sent=sent,
                        duration_ms=elapsed_ms,
                    )
                if response["ok"]:
                    try:
                        if action == Actions.AUTH_LOGIN:
                            publish_session_change(session_mgr, exclude_session_id=session.session_id)
                            publish_change(session_mgr, session, action, response["data"] or {})
                        elif router.is_mutation(action):
                            publish_change(session_mgr, session, action, response["data"] or {})
                    except Exception:
                        _LOGGER.exception("Không gửi được cập nhật sau thao tác %s", action)
                if not sent or logged_out:
                    break
        except Exception as exc:
            if logger is not None:
                logger.log_error(
                    noi_dung=f"Ngoại lệ luồng Client {session.ip_address}:{session.port}: {exc}",
                    muc_do=LogLevels.ERROR,
                    nguon="socket_server",
                    ma_loi="CLIENT_WORKER_CRASH",
                    chi_tiet=repr(exc),
                )
        finally:
            session_mgr.unregister_connection(session.session_id)
            session.close_socket()
            self._record_activity(session, "client_disconnected", logged_out=logged_out,
                                  server_stopping=self.server.is_stopping,
                                  **(authenticated_user if logged_out else {}))
            if (logged_out or session.ma_tai_khoan is not None) and not self.server.is_stopping:
                publish_session_change(session_mgr)


class ParkingTCPServer(socketserver.ThreadingTCPServer):
    """ThreadingTCPServer gắn sẵn SessionManager, Router và FileLogger."""

    allow_reuse_address = not hasattr(socket, "SO_EXCLUSIVEADDRUSE")
    daemon_threads = True

    def __init__(
        self,
        server_address: Tuple[str, int],
        router: Router,
        session_manager: SessionManager,
        file_logger: Optional[FileLogger] = None,
    ) -> None:
        self.router = router
        self.session_manager = session_manager
        self.file_logger = file_logger
        self.is_stopping = False
        super().__init__(server_address, _ClientRequestHandler)

    def server_bind(self) -> None:
        # Winsock SO_REUSEADDR can let two servers listen on the same port.
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class SocketServer:
    """Bộ điều phối vòng đời TCP Server (khởi động, chạy nền, dừng an toàn)."""

    def __init__(
        self,
        host: str,
        port: int,
        router: Router,
        session_manager: SessionManager,
        file_logger: Optional[FileLogger] = None,
    ) -> None:
        self.host = host
        self.port = port
        self.router = router
        self.session_manager = session_manager
        self.file_logger = file_logger
        self._tcp_server = ParkingTCPServer(
            (host, port),
            router=router,
            session_manager=session_manager,
            file_logger=file_logger,
        )
        self.bound_host, self.bound_port = self._tcp_server.server_address[:2]
        self._thread: Optional[threading.Thread] = None
        self._serve_thread_id: Optional[int] = None
        self._stop_lock = threading.Lock()
        self._stopped = False

    @property
    def is_stopped(self) -> bool:
        return self._stopped

    def _record_lifecycle(self, code: str, message: str) -> None:
        if self.file_logger is None:
            return
        try:
            self.file_logger.log_error(
                noi_dung=f"{message} tại {self.host}:{self.bound_port}",
                muc_do=LogLevels.INFO,
                nguon="socket_server",
                ma_loi=code,
                chi_tiet={"host": self.host, "port": self.bound_port},
            )
        except OSError:
            _LOGGER.exception("Không ghi được nhật ký trạng thái Server")

    def serve_forever(self, poll_interval: float = 0.2) -> None:
        """Chạy TCP Server đồng bộ và dọn phiên khi vòng lắng nghe kết thúc."""
        self._serve_thread_id = threading.get_ident()
        try:
            self._record_lifecycle("SERVER_STARTED", "Server đã khởi động")
            self._tcp_server.serve_forever(poll_interval=poll_interval)
        finally:
            self._serve_thread_id = None
            self.session_manager.close_all_connections()

    def start_in_thread(self) -> threading.Thread:
        """Khởi động TCP Server trên luồng nền (phục vụ kiểm thử hoặc tích hợp)."""
        if self._thread is not None and self._thread.is_alive():
            return self._thread
        self._thread = threading.Thread(
            target=self.serve_forever,
            kwargs={"poll_interval": 0.2},
            name="ParkingTCPServerThread",
            daemon=True,
        )
        self._thread.start()
        return self._thread

    def stop(self) -> None:
        """Dừng TCP Server an toàn (tránh deadlock nếu gọi trên chính luồng serve)."""
        with self._stop_lock:
            if self._stopped:
                return
            self._stopped = True

        self._tcp_server.is_stopping = True
        self.session_manager.close_all_connections()

        current_tid = threading.get_ident()
        if self._serve_thread_id is not None and self._serve_thread_id != current_tid:
            try:
                self._tcp_server.shutdown()
            except Exception:
                pass
        elif self._serve_thread_id == current_tid:
            # Tránh deadlock nếu stop() bị gọi chen ngang trên chính luồng đang chạy serve_forever
            setattr(self._tcp_server, "_BaseServer__shutdown_request", True)

        try:
            self._tcp_server.server_close()
        except OSError:
            pass

        if (
            self._thread is not None
            and self._thread is not threading.current_thread()
            and self._thread.is_alive()
        ):
            self._thread.join(timeout=2.0)
        self._record_lifecycle("SERVER_STOPPED", "Server đã tắt")
