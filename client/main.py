"""Entrypoint chính khởi chạy ứng dụng Desktop Smart Parking (PySide6)."""

import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from modules.core_network.client.network.socket_client import SocketClient
from modules.auth_infra_billing.client.views.login_dialog import LoginDialog
from client.composition import create_main_window
from modules.monitoring_notify_stats.client.theme.components import apply_theme


def run_app(argv: Optional[list[str]] = None) -> int:
    """Khởi chạy vòng đời LoginDialog -> MainWindow (hỗ trợ đăng xuất / thu hồi phiên)."""
    app = QApplication(argv if argv is not None else sys.argv)
    apply_theme(app)

    socket_client = SocketClient()

    try:
        while True:
            login_dlg = LoginDialog(socket_client=socket_client)
            if login_dlg.exec() != LoginDialog.DialogCode.Accepted or not login_dlg.login_result:
                break

            session_info = dict(login_dlg.login_result)
            phone_mode = login_dlg.phone_mode
            login_dlg.deleteLater()
            window = create_main_window(
                session_info=session_info, socket_client=socket_client, phone_mode=phone_mode,
            )

            reopen_login = {"flag": False}

            def _back_to_login(_reason: str = "") -> None:
                reopen_login["flag"] = True
                window.close()

            window.logout_requested.connect(_back_to_login)
            window.session_revoked.connect(_back_to_login)

            window.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
            window.show()
            initial_load = QTimer(window)
            initial_load.setSingleShot(True)
            initial_load.timeout.connect(window.load_initial_data)
            initial_load.start(0)
            app.exec()

            if not reopen_login["flag"]:
                break
            socket_client.disconnect()
    finally:
        socket_client.disconnect()

    return 0


if __name__ == "__main__":
    raise SystemExit(run_app())
