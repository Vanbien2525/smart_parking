from typing import Any, Dict
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class HRController(ViewController):
    def refresh_residents(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.HR_SEARCH_RESIDENTS,
            {
                "keyword": view.txt_res_search.text().strip(),
                "trang_thai": view.cbo_res_status.currentData(),
            },
        )
        if resp.get("ok") and resp.get("data"):
            data = resp["data"]
            view._apartments = data.get("apartments") or []
            view.set_residents(data.get("items") or [])

    def refresh_staff(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.HR_LIST_STAFF,
            {
                "keyword": view.txt_staff_search.text().strip(),
                "chuc_vu": view.cbo_staff_pos.currentData(),
            },
        )
        if resp.get("ok") and resp.get("data"):
            view.set_staff_list(resp["data"].get("items") or [])

    def _call_and_notify(self, action: str, payload: Dict[str, Any], success_msg: str) -> bool:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return False
        resp = self.socket_client.call(action, payload)
        if not resp.get("ok"):
            ToastNotification.show_toast(
                view.window(),
                str(resp.get("error") or "Thao tác thất bại."),
                variant="danger",
            )
            return False
        ToastNotification.show_toast(view.window(), success_msg, variant="success")
        return True

    def _view_selected_resident(self) -> None:
        view = self.view
        from modules.auth_infra_billing.client.views.hr_view import ResidentDetailDialog

        res = view._selected_resident()
        if res is None:
            return
        if self.socket_client is not None and self.socket_client.is_connected():
            resp = self.socket_client.call(
                Actions.HR_GET_RESIDENT, {"ma_cu_dan": res.get("ma_cu_dan")}
            )
            if resp.get("ok") and resp.get("data"):
                res = resp["data"].get("resident") or res
        ResidentDetailDialog(res, parent=view).exec()
