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
        return self._call_change(action, payload, success_msg) is not None

    def _call_change(self, action: str, payload: Dict[str, Any], success_msg: str, *, parent=None) -> Dict[str, Any] | None:
        view = self.view
        if view.read_only:
            return None
        host = parent or view.window()
        if self.socket_client is None or not self.socket_client.is_connected():
            if parent is not None:
                ToastNotification.show_toast(host, "Chưa kết nối tới máy chủ.", variant="danger", from_top=True)
            return None
        resp = self.socket_client.call(action, payload)
        if not resp.get("ok"):
            ToastNotification.show_toast(
                host,
                str(resp.get("error") or "Thao tác thất bại."),
                variant="danger",
                from_top=parent is not None,
            )
            return None
        ToastNotification.show_toast(host, success_msg, variant="success", from_top=parent is not None)
        return resp.get("data") or {}

    def _get_detail(self, action: str, payload: Dict[str, Any], key: str) -> Dict[str, Any]:
        if self.socket_client is None or not self.socket_client.is_connected():
            return {}
        response = self.socket_client.call(action, payload)
        if response.get("ok"):
            return (response.get("data") or {}).get(key) or {}
        return {}

    def refresh_resident_detail(self) -> None:
        detail = self.view.resident_detail
        if detail is None:
            return
        fresh = self._get_detail(Actions.HR_GET_RESIDENT, {"ma_cu_dan": detail.resident.get("ma_cu_dan")}, "resident")
        if fresh and self.view.resident_detail is detail:
            detail.set_resident(fresh)

    def refresh_staff_detail(self) -> None:
        detail = self.view.staff_detail
        if detail is None:
            return
        fresh = self._get_detail(Actions.HR_GET_STAFF, {"ma_nhan_vien": detail.staff.get("ma_nhan_vien")}, "staff")
        if fresh and self.view.staff_detail is detail:
            detail.set_staff(fresh)

    def _view_selected_resident(self, row: int | None = None) -> None:
        view = self.view
        from modules.auth_infra_billing.client.views.hr_view import ResidentDetailDialog

        res = view._selected_resident(row)
        if res is None or view.resident_detail is not None:
            return
        res = {**res, **self._get_detail(Actions.HR_GET_RESIDENT, {"ma_cu_dan": res.get("ma_cu_dan")}, "resident")}
        detail = ResidentDetailDialog(res, parent=view, read_only=view.read_only)
        view.resident_detail = detail
        if not view.read_only:
            detail.btn_deactivate.clicked.connect(lambda: self._change_account_status(detail, activate=False, staff=False))
            detail.btn_activate.clicked.connect(lambda: self._change_account_status(detail, activate=True, staff=False))
        detail.finished.connect(lambda: setattr(view, "resident_detail", None))
        detail.finished.connect(detail.deleteLater)
        detail.open()

    def _view_selected_staff(self, row: int) -> None:
        view = self.view
        from modules.auth_infra_billing.client.views.hr_view import StaffDetailDialog

        staff = view._selected_staff(row)
        if staff is None or view.staff_detail is not None:
            return
        staff = {**staff, **self._get_detail(Actions.HR_GET_STAFF, {"ma_nhan_vien": staff.get("ma_nhan_vien")}, "staff")}
        detail = StaffDetailDialog(staff, parent=view, read_only=view.read_only)
        view.staff_detail = detail
        detail.btn_schedule.clicked.connect(lambda: view._open_staff_schedule(detail))
        if not view.read_only:
            detail.btn_deactivate.clicked.connect(lambda: self._change_account_status(detail, activate=False, staff=True))
            detail.btn_activate.clicked.connect(lambda: self._change_account_status(detail, activate=True, staff=True))
        detail.finished.connect(lambda: setattr(view, "staff_detail", None))
        detail.finished.connect(detail.deleteLater)
        detail.open()

    def _change_account_status(self, detail, *, activate: bool, staff: bool) -> None:
        if self.view.read_only:
            return
        button = detail.btn_activate if activate else detail.btn_deactivate
        if not button.isEnabled():
            return
        subject = "nhân viên" if staff else "cư dân"
        payload = {"ma_tai_khoan": detail.account["ma_tai_khoan"]}
        if activate:
            action = Actions.HR_ACTIVATE_STAFF if staff else Actions.HR_ACTIVATE_RESIDENT
            message = f"Đã kích hoạt lại tài khoản {subject}."
        else:
            action = Actions.HR_DEACTIVATE_STAFF if staff else Actions.HR_DEACTIVATE_RESIDENT
            message = f"Đã ngừng hoạt động tài khoản {subject}."
            payload["ly_do_khoa"] = detail.reason.text().strip()
        account = self._call_change(action, payload, message, parent=detail)
        if account is not None:
            detail.set_account_status(account)
            refresh = self.refresh_staff if staff else self.refresh_residents
            refresh()
