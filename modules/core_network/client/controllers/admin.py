from typing import Any, Dict, List
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class AdminAccountsController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        payload = {
            "keyword": view.txt_search.text().strip(),
            "vai_tro": view.cbo_role.currentData(),
            "trang_thai": view.cbo_status.currentData(),
            "only_managers": view.chk_only_managers.isChecked(),
        }
        resp = self.socket_client.call(Actions.ADMIN_LIST_ACCOUNTS, payload)
        if resp.get("ok"):
            items = (resp.get("data") or {}).get("items") or []
            view.set_accounts(items)

    def open_selected_detail(self) -> None:
        view = self.view
        from modules.core_network.client.views.admin_views import AccountDetailDialog

        row = view.tbl_accounts.currentRow()
        if row < 0 or row >= len(view._accounts):
            return
        account = view._accounts[row]
        ma_tk = account.get("ma_tai_khoan")
        detail_data: Dict[str, Any] = {"account": account, "last_login": {}}
        history_items: List[Dict[str, Any]] = []

        if self.socket_client is not None and self.socket_client.is_connected() and ma_tk is not None:
            r_det = self.socket_client.call(Actions.ADMIN_GET_ACCOUNT, {"ma_tai_khoan": ma_tk})
            if r_det.get("ok") and r_det.get("data"):
                detail_data = r_det["data"]
            r_hist = self.socket_client.call(Actions.ADMIN_ACCOUNT_HISTORY, {"ma_tai_khoan": ma_tk})
            if r_hist.get("ok") and r_hist.get("data"):
                history_items = r_hist["data"].get("items") or []

        dlg = AccountDetailDialog(detail_data, history_items, parent=view)
        dlg.exec()


class AdminSessionsController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.ADMIN_LIST_SESSIONS,
            {
                "ten_dang_nhap": view.txt_user.text().strip(),
                "vai_tro": view.cbo_role.currentData(),
            },
        )
        if resp.get("ok"):
            view.set_sessions((resp.get("data") or {}).get("items") or [])

    def open_selected_session(self) -> None:
        view = self.view
        from modules.core_network.client.views.admin_views import SessionDetailDialog

        row = view.tbl_sessions.currentRow()
        if row < 0 or row >= len(view._sessions):
            return
        sess = view._sessions[row]
        if self.socket_client is not None and self.socket_client.is_connected():
            resp = self.socket_client.call(
                Actions.ADMIN_GET_SESSION,
                {"session_id": sess.get("session_id")},
            )
            if resp.get("ok") and resp.get("data"):
                sess = resp["data"].get("session") or sess
        dlg = SessionDetailDialog(sess, parent=view)
        dlg.exec()


class AdminLogsController(ViewController):
    def refresh_log_type(self, log_type: str) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.ADMIN_QUERY_LOGS,
            {
                "log_type": log_type,
                "start_date": view.txt_start_date.text().strip() or None,
                "end_date": view.txt_end_date.text().strip() or None,
                "keyword": view.txt_keyword.text().strip() or None,
                "limit": 200,
            },
        )
        if resp.get("ok"):
            items = (resp.get("data") or {}).get("items") or []
            view.set_logs(log_type, items)
