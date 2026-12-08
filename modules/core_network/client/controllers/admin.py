import re
from datetime import date
from typing import Any, Dict, List

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal, Slot

from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class AdminSystemOverviewController(ViewController):
    def refresh_data(self, *, periodic: bool = False) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.apply_system_data({}, server_status="Mất kết nối", message="Chưa kết nối tới máy chủ.")
            return

        payload = {"periodic_refresh": True} if periodic else {}
        response = self.socket_client.call(Actions.ADMIN_SYSTEM_OVERVIEW, payload, timeout=6.0)
        if response.get("ok"):
            view.apply_system_data(response.get("data") or {})
            return

        error = response.get("error_code")
        status = "Hoạt động"
        if error in ("NOT_CONNECTED", "DISCONNECTED", "SEND_FAILED"):
            status = "Mất kết nối"
        elif error == "TIMEOUT":
            status = "Không phản hồi"
        view.apply_system_data({}, server_status=status,
                               message=str(response.get("error") or "Không tải được trạng thái hệ thống."))


class AdminAccountsController(ViewController):
    def __init__(self, view, socket_client) -> None:
        super().__init__(view, socket_client)
        self._account_detail = None

    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.set_accounts([], "Chưa kết nối tới máy chủ.")
            return
        payload = {
            "keyword": view.txt_search.text().strip(),
            "vai_tro": view.cbo_role.currentData(),
            "trang_thai": view.cbo_status.currentData(),
        }
        resp = self.socket_client.call(Actions.ADMIN_LIST_ACCOUNTS, payload)
        if not resp.get("ok"):
            view.set_accounts([], str(resp.get("error") or "Không tải được danh sách tài khoản."))
            return
        data = resp.get("data") or {}
        if data.get("db_connected") is False:
            view.set_accounts([], "Chưa kết nối tới cơ sở dữ liệu.")
            return
        view.set_accounts(data.get("items") or [])
        if self._account_detail is not None and self._account_detail.isVisible():
            detail, history = self._fetch_account_detail(self._account_detail.account_id)
            if detail:
                self._account_detail.apply_detail(detail, history)

    def refresh_access_matrix(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.set_access_matrix([], "Chưa kết nối tới máy chủ.")
            return
        response = self.socket_client.call(Actions.ADMIN_ACCESS_MATRIX, {})
        if not response.get("ok"):
            view.set_access_matrix([], str(response.get("error") or "Không tải được ma trận quyền truy cập."))
            return
        view.set_access_matrix((response.get("data") or {}).get("items") or [])

    def open_selected_detail(self, row: int) -> None:
        view = self.view
        from modules.core_network.client.views.admin_views import AccountDetailDialog

        if self._account_detail is not None or not 0 <= row < len(view._accounts):
            return
        if self.socket_client is None or not self.socket_client.is_connected():
            self.refresh_data()
            return
        detail_data, history = self._fetch_account_detail(view._accounts[row].get("ma_tai_khoan"))
        if not detail_data:
            return
        view.show_account_status("")
        self._account_detail = AccountDetailDialog(detail_data, history, parent=view)
        self._account_detail.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._account_detail.finished.connect(self._clear_account_detail)
        self._account_detail.open()

    def _fetch_account_detail(self, account_id):
        payload = {"ma_tai_khoan": account_id}
        response = self.socket_client.call(Actions.ADMIN_GET_ACCOUNT, payload)
        detail = (response.get("data") or {}) if response.get("ok") else {}
        if not detail.get("account"):
            self.view.show_account_status(str(response.get("error") or "Không tải được chi tiết tài khoản."))
            return None, None
        response = self.socket_client.call(Actions.ADMIN_ACCOUNT_HISTORY, payload)
        history = ((response.get("data") or {}).get("items") or []) if response.get("ok") else None
        return detail, history

    def _clear_account_detail(self) -> None:
        self._account_detail = None


class AdminSessionsController(ViewController):
    def __init__(self, view, socket_client) -> None:
        super().__init__(view, socket_client)
        self._session_detail = None

    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            view.set_sessions([], "Chưa kết nối tới máy chủ.")
            return
        resp = self.socket_client.call(
            Actions.ADMIN_LIST_SESSIONS,
            {
                "ten_dang_nhap": view.txt_user.text().strip(),
                "vai_tro": view.cbo_role.currentData(),
            },
        )
        if resp.get("ok"):
            sessions = (resp.get("data") or {}).get("items") or []
            view.set_sessions(sessions)
            self._refresh_session_detail(sessions)
        else:
            view.set_sessions([], str(resp.get("error") or "Không tải được danh sách phiên kết nối."))

    def _refresh_session_detail(self, sessions) -> None:
        detail = self._session_detail
        if detail is None or not detail.isVisible() or detail.ended:
            return
        session = next((item for item in sessions if item.get("session_id") == detail.session_id), None)
        if session is None:
            response = self.socket_client.call(Actions.ADMIN_GET_SESSION, {"session_id": detail.session_id})
            session = (response.get("data") or {}).get("session") if response.get("ok") else None
            if response.get("error_code") == "SESSION_NOT_FOUND" or (session is not None and session.get("ma_tai_khoan") is None):
                detail.show_ended()
                return
        if session:
            detail.apply_session(session)

    def open_selected_session(self, row: int) -> None:
        view = self.view
        from modules.core_network.client.views.admin_views import SessionDetailDialog

        if self._session_detail is not None or not 0 <= row < len(view._sessions):
            return
        if self.socket_client is None or not self.socket_client.is_connected():
            self.refresh_data()
            return
        selected = view._sessions[row]
        session_id = selected.get("session_id")
        resp = self.socket_client.call(Actions.ADMIN_GET_SESSION, {"session_id": session_id})
        sess = (resp.get("data") or {}).get("session") if resp.get("ok") else None
        ended = resp.get("error_code") == "SESSION_NOT_FOUND"
        if sess is not None and selected.get("ma_tai_khoan") is not None and sess.get("ma_tai_khoan") is None:
            ended = True
        if ended:
            remaining = [item for item in view._sessions if item.get("session_id") != session_id]
            view.set_sessions(remaining, "Phiên kết nối đã kết thúc.")
            return
        if not sess:
            view.show_session_status(str(resp.get("error") or "Không tải được chi tiết phiên kết nối."))
            return
        self._session_detail = SessionDetailDialog(sess, parent=view)
        self._session_detail.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._session_detail.finished.connect(self._clear_session_detail)
        self._session_detail.open()

    def _clear_session_detail(self) -> None:
        self._session_detail = None


def _parse_log_filter_date(text: str, label: str) -> date | None:
    text = text.strip()
    if not text:
        return None
    if re.fullmatch(r"[0-9]{2}-[0-9]{2}-[0-9]{2}", text):
        day, month, year = map(int, text.split("-"))
        try:
            return date(2000 + year, month, day)
        except ValueError:
            pass
    raise ValueError(f"{label} cần là ngày hợp lệ theo định dạng DD-MM-YY.")


class _LogQuerySignals(QObject):
    finished = Signal(int, dict)


class _LogQuery(QRunnable):
    def __init__(self, socket_client, request_number: int, payload: dict) -> None:
        super().__init__()
        self.socket_client = socket_client
        self.request_number = request_number
        self.payload = payload
        self.signals = _LogQuerySignals()

    def run(self) -> None:
        try:
            response = self.socket_client.call(Actions.ADMIN_QUERY_LOGS, self.payload)
        except Exception:
            response = {"ok": False, "error": "Không tải được nhật ký hệ thống."}
        self.signals.finished.emit(self.request_number, response)


class AdminLogsController(ViewController):
    def __init__(self, view, socket_client) -> None:
        super().__init__(view, socket_client)
        self._request_number = 0
        self._request_running = False
        self._pending_query: tuple[int, dict] | None = None

    def refresh_data(self) -> None:
        view = self.view
        self._request_number += 1
        self._pending_query = None
        if self.socket_client is None or not self.socket_client.is_connected():
            view.set_logs([], "Chưa kết nối tới máy chủ.")
            return
        try:
            start_date = _parse_log_filter_date(view.txt_start_date.text(), "Từ ngày")
            end_date = _parse_log_filter_date(view.txt_end_date.text(), "Đến ngày")
        except ValueError as exc:
            view.set_logs([], str(exc))
            return
        if start_date and end_date and start_date > end_date:
            view.set_logs([], "Từ ngày phải nhỏ hơn hoặc bằng Đến ngày.")
            return

        payload = {
            "log_type": "all",
            "start_date": start_date.isoformat() if start_date else None,
            "end_date": end_date.isoformat() if end_date else None,
            "display_keyword": view.txt_keyword.text().strip() or None,
            "outcome": view.cbo_result.currentData(),
            "limit": 200,
        }
        if not view.tbl_logs.rowCount():
            view.set_logs([], "Đang tải nhật ký…")
        if self._request_running:
            self._pending_query = (self._request_number, payload)
            return
        self._start_query(self._request_number, payload)

    def _start_query(self, request_number: int, payload: dict) -> None:
        self._request_running = True
        task = _LogQuery(self.socket_client, request_number, payload)
        task.signals.finished.connect(self._query_finished, Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(task)

    @Slot(int, dict)
    def _query_finished(self, request_number: int, response: dict) -> None:
        self._request_running = False
        if self._pending_query is not None:
            pending = self._pending_query
            self._pending_query = None
            self._start_query(*pending)
            return
        if request_number != self._request_number:
            return
        if not response.get("ok"):
            self.view.set_logs([], str(response.get("error") or "Không tải được nhật ký hệ thống."))
            return
        self.view.set_logs((response.get("data") or {}).get("items") or [])
