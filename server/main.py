"""Entrypoint khởi chạy Smart Parking TCP Socket Server."""

import signal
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
    session_manager = SessionManager(
        file_logger=file_logger,
        heartbeat_timeout=cfg.heartbeat_timeout_seconds,
        reap_interval=cfg.heartbeat_reap_interval_seconds,
    )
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
    register_auth_hr_routes(
        ctx.router,
        session_manager=ctx.session_manager,
        file_logger=ctx.file_logger,
        otp_service=ctx.otp_service,
    )
    register_infra_pricing_routes(
        ctx.router,
        file_logger=ctx.file_logger,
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
    )
    register_gate_routes(
        ctx.router,
        file_logger=ctx.file_logger,
        state_store=ctx.state_store,
        session_manager=ctx.session_manager,
        gates_in_dir=ctx.config.gates_in_dir,
        gates_out_dir=ctx.config.gates_out_dir,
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


def main() -> int:
    server, ctx = create_socket_server()

    # Khởi tạo PostgreSQL Pool & tự động đồng bộ hóa đơn tháng hiện tại nếu DB sẵn sàng
    try:
        from modules.auth_infra_billing.database import db
        from modules.auth_infra_billing.server.models.billing import BillingModel

        db.init_pool(ctx.config)
        if db.is_pool_ready():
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

    print(
        f"[SmartParking Server] Đang lắng nghe tại {ctx.config.server_host}:{server.bound_port} "
        f"(heartbeat timeout={ctx.config.heartbeat_timeout_seconds}s)"
    )
    ctx.file_logger.log_error(
        noi_dung=f"Khởi động TCP Server tại {ctx.config.server_host}:{server.bound_port}",
        muc_do=LogLevels.INFO,
        nguon="server.main",
        ma_loi="SERVER_STARTED",
    )

    stop_event = threading.Event()

    def _handle_sig(_signum: int, _frame: object) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_sig)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_sig)

    server.start_in_thread()
    try:
        while not stop_event.is_set():
            stop_event.wait(timeout=0.25)
    except KeyboardInterrupt:
        stop_event.set()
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
    raise SystemExit(main())
