"""Entrypoint khởi chạy Smart Parking TCP Socket Server và cửa sổ theo dõi."""

import argparse
import errno
import signal
import sys
import threading
from dataclasses import dataclass
from typing import Optional

from modules.core_network.server.controllers.admin import register_admin_routes
from modules.monitoring_notify_stats.server.controllers.monitor import register_monitor_routes
from modules.auth_infra_billing.server.controllers.auth import register_auth_hr_routes
from modules.auth_infra_billing.server.controllers.infra import register_infra_pricing_routes
from modules.auth_infra_billing.server.controllers.billing import register_billing_routes
from modules.monitoring_notify_stats.server.controllers.notify import register_notify_routes
from modules.vehicle_slots.server.controllers.vehicle import register_vehicle_routes
from modules.gate_ai_ocr.server.controllers.gate import register_gate_routes
from server.config import ServerConfig, ensure_storage_dirs
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.services.otp_service import OTPService
from modules.core_network.server.network.router import Router
from modules.core_network.server.models.session_manager import SessionManager
from modules.core_network.server.network.socket_server import SocketServer
from modules.core_network.server.models.state_store import StateStore
from modules.core_network.shared.constants import LogLevels


@dataclass
class ServerContext:
    """Ngữ cảnh dùng chung chứa toàn bộ core service của Server."""

    config: ServerConfig
    file_logger: FileLogger
    state_store: StateStore
    session_manager: SessionManager
    otp_service: OTPService
    router: Router


def build_server_context(config: Optional[ServerConfig] = None) -> ServerContext:
    """Khởi tạo các service lõi của Server và đăng ký các handler sẵn có."""
    cfg = ensure_storage_dirs(config)
    file_logger = FileLogger(cfg.logs_dir)
    state_store = StateStore(cfg.state_dir / "active_vang_lai.json")
    session_manager = SessionManager()
    otp_service = OTPService(config=cfg)
    router = Router(file_logger=file_logger)

    ctx = ServerContext(
        config=cfg,
        file_logger=file_logger,
        state_store=state_store,
        session_manager=session_manager,
        otp_service=otp_service,
        router=router,
    )
    register_routes(ctx)
    return ctx


def register_routes(ctx: ServerContext) -> None:
    register_admin_routes(
        ctx.router,
        session_manager=ctx.session_manager,
        file_logger=ctx.file_logger,
        state_store=ctx.state_store,
    )
    register_monitor_routes(
        ctx.router,
        session_manager=ctx.session_manager,
        file_logger=ctx.file_logger,
        state_store=ctx.state_store,
    )
    register_infra_pricing_routes(
        ctx.router,
        file_logger=ctx.file_logger,
        state_store=ctx.state_store,
    )
    register_billing_routes(
        ctx.router,
        file_logger=ctx.file_logger,
    )
    register_notify_routes(
        ctx.router,
        session_manager=ctx.session_manager,
        file_logger=ctx.file_logger,
    )
    register_vehicle_routes(
        ctx.router,
        file_logger=ctx.file_logger,
        cavet_dir=ctx.config.cavet_dir,
        state_store=ctx.state_store,
    )
    gate = register_gate_routes(
        ctx.router,
        file_logger=ctx.file_logger,
        state_store=ctx.state_store,
        session_manager=ctx.session_manager,
        gates_in_dir=ctx.config.gates_in_dir,
        gates_out_dir=ctx.config.gates_out_dir,
        shift_state_file=ctx.config.state_dir / "shift_sessions.json",
        vehicle_photos_dir=ctx.config.cavet_dir,
    )
    register_auth_hr_routes(
        ctx.router,
        session_manager=ctx.session_manager,
        file_logger=ctx.file_logger,
        otp_service=ctx.otp_service,
        staff_shift_starter=gate.start_staff_shift,
    )


def create_socket_server(
    config: Optional[ServerConfig] = None,
    port_override: Optional[int] = None,
) -> tuple[SocketServer, ServerContext]:
    """Tạo thực thể SocketServer sẵn sàng lắng nghe."""
    ctx = build_server_context(config)
    port = ctx.config.server_port if port_override is None else port_override
    server = SocketServer(
        host=ctx.config.server_host,
        port=port,
        router=ctx.router,
        session_manager=ctx.session_manager,
        file_logger=ctx.file_logger,
    )
    return server, ctx


def _initialize_database(ctx: ServerContext) -> None:
    """Mở pool PostgreSQL và đồng bộ hóa đơn tháng hiện tại."""
    try:
        from modules.auth_infra_billing.database import db
        from modules.auth_infra_billing.server.models.billing import BillingModel

        db.init_pool(ctx.config)
        if not db.is_pool_ready():
            raise RuntimeError("PostgreSQL chưa sẵn sàng.")
        db.run_sql_file(ctx.config.base_dir / "modules/auth_infra_billing/database/resident_fields.sql")
        db.run_sql_file(ctx.config.base_dir / "modules/auth_infra_billing/database/staff_profile.sql")
        db.run_sql_file(ctx.config.base_dir / "modules/auth_infra_billing/database/staff_schedule.sql")
        db.run_sql_file(ctx.config.base_dir / "modules/auth_infra_billing/database/zone_status_reason.sql")
        db.run_sql_file(ctx.config.base_dir / "modules/auth_infra_billing/database/slot_status_reason.sql")
        db.run_sql_file(ctx.config.base_dir / "modules/auth_infra_billing/database/invoice_rates.sql")
        db.run_sql_file(ctx.config.base_dir / "modules/gate_ai_ocr/server/shift_exit_ledger.sql")
        billing = BillingModel(file_logger=ctx.file_logger)
        res = billing.generate_monthly_invoices()
        print(
            f"[SmartParking Server] Đã đồng bộ hóa đơn kỳ {res['ky_thu_thang_nam']} "
            f"(tạo mới: {res['created']}, cập nhật: {res['updated']})"
        )
    except Exception as exc:
        ctx.file_logger.log_error(
            noi_dung=f"Chưa kết nối được PostgreSQL khi khởi động: {exc}",
            muc_do=LogLevels.WARN,
            nguon="server.main",
            ma_loi="DB_INIT_WARN",
        )
        print(f"[SmartParking Server] Cảnh báo CSDL: {exc}")


def _run_server_window(
    server: SocketServer, file_logger: FileLogger, stop_event: threading.Event
) -> int:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from server.window import ServerWindow

    app = QApplication([sys.argv[0]])
    window = ServerWindow(server, file_logger)
    window.show()

    timer = QTimer(window)

    def check_stop() -> None:
        if stop_event.is_set():
            app.quit()

    timer.timeout.connect(check_stop)
    timer.start(250)
    return app.exec()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Smart Parking TCP Socket Server")
    parser.add_argument("--headless", action="store_true", help="Chạy Server trong terminal.")
    args = parser.parse_args(argv)
    try:
        server, ctx = create_socket_server()
    except OSError as exc:
        if exc.errno in (errno.EADDRINUSE, 10048):
            print(
                f"[SmartParking Server] Cổng {ServerConfig().server_port} đang được sử dụng. "
                "Dừng Server đang chạy hoặc chọn cổng khác.",
                file=sys.stderr,
            )
            return 3
        print(f"[SmartParking Server] Không khởi động được máy chủ: {exc}", file=sys.stderr)
        return 1

    if not args.headless:
        ctx.file_logger.enable_live_monitor()

    stop_event = threading.Event()

    def _handle_sig(_signum: int, _frame: object) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_sig)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_sig)

    try:
        _initialize_database(ctx)
        server.start_in_thread()
        endpoint = f"{server.host}:{server.bound_port}"
        print(f"[SmartParking Server] Đang lắng nghe tại {endpoint}")
        if not args.headless:
            return _run_server_window(server, ctx.file_logger, stop_event)
        while not stop_event.wait(timeout=0.25):
            pass
    finally:
        print("\n[SmartParking Server] Đang dừng máy chủ an toàn...")
        server.stop()
        try:
            from modules.auth_infra_billing.database import db

            db.close_pool()
        except Exception:
            pass
        print("[SmartParking Server] Đã dừng hoàn toàn.")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    raise SystemExit(main())
