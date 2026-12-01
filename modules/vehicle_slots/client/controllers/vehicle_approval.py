from typing import Any, Dict
from PySide6.QtWidgets import QDialog, QInputDialog, QMessageBox
from modules.vehicle_slots.client.views.slot_picker_dialog import SlotPickerDialog
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.constants import RequestStatus, VehicleRequestTypes
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class VehicleApprovalController(ViewController):
    def refresh_vehicle_requests(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.VEHICLE_MANAGER_LIST_REQUESTS,
            {
                "trang_thai_duyet": view.cbo_v_status.currentData(),
                "loai_yeu_cau": view.cbo_v_type.currentData(),
                "ma_loai_xe": view.cbo_v_vehicle_type.currentData(),
                "keyword": view.txt_v_kw.text().strip(),
            },
        )
        if resp.get("ok") and isinstance(resp.get("data"), dict):
            view.set_vehicle_requests(resp["data"].get("items") or [])

    def refresh_extra_slots(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.SLOT_REQUEST_MANAGER_LIST,
            {
                "trang_thai_duyet": view.cbo_es_status.currentData(),
                "keyword": view.txt_es_kw.text().strip(),
            },
        )
        if resp.get("ok") and isinstance(resp.get("data"), dict):
            data = resp["data"]
            view.set_extra_slots_data(
                requests=data.get("requests") or [],
                allocations=data.get("allocations") or [],
            )

    def _approve_vehicle_req(self) -> None:
        view = self.view
        from modules.vehicle_slots.client.views.vehicle_approval_view import _REQ_TYPE_LABELS

        req = view._selected_vehicle_req
        if not req or self.socket_client is None:
            return

        payload: Dict[str, Any] = {"ma_yeu_cau_xe": req["ma_yeu_cau_xe"]}
        if req.get("loai_yeu_cau") == VehicleRequestTypes.DANG_KY_MOI.value:
            dlg = SlotPickerDialog(
                title="Duyệt Đăng ký Phương tiện & Phân bổ Chỗ đỗ (1.4.2)",
                ma_loai_xe=str(req.get("ma_loai_xe") or "O_TO"),
                ma_can_ho=str(req.get("ma_can_ho") or ""),
                summary_info=req,
                socket_client=self.socket_client,
                ma_phuong_tien=req.get("ma_phuong_tien"),
                show_cavet_panel=True,
                parent=view,
            )
            if dlg.exec() != QDialog.DialogCode.Accepted:
                return
            if dlg.selected_slot_code():
                payload["ma_vi_tri_co_dinh"] = dlg.selected_slot_code()
            if dlg.selected_zone_code():
                payload["ma_khu_vuc_phan_cong"] = dlg.selected_zone_code()
        else:
            confirm = QMessageBox.question(
                view,
                "Xác nhận duyệt yêu cầu",
                f"Phê duyệt yêu cầu {_REQ_TYPE_LABELS.get(str(req.get('loai_yeu_cau')), '')} "
                f"cho xe {req.get('bien_so_xe')}?",
            )
            if confirm != QMessageBox.StandardButton.Yes:
                return

        resp = self.socket_client.call(Actions.VEHICLE_APPROVE_REQUEST, payload)
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error") or "Duyệt thất bại."), variant="danger")
            return
        ToastNotification.show_toast(view.window(), "Đã duyệt yêu cầu phương tiện thành công.", variant="success")
        view.refresh_data()

    def _reject_vehicle_req(self) -> None:
        view = self.view
        req = view._selected_vehicle_req
        if not req or self.socket_client is None:
            return
        reason, ok = QInputDialog.getText(
            view,
            "Từ chối yêu cầu (1.4.3)",
            f"Nhập lý do từ chối yêu cầu cho xe {req.get('bien_so_xe')}:",
        )
        if not ok:
            return
        if not reason.strip():
            ToastNotification.show_toast(view.window(), "Vui lòng nhập lý do từ chối.", variant="warning")
            return
        resp = self.socket_client.call(
            Actions.VEHICLE_REJECT_REQUEST,
            {"ma_yeu_cau_xe": req["ma_yeu_cau_xe"], "ly_do_phan_hoi": reason.strip()},
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error") or "Từ chối thất bại."), variant="danger")
            return
        ToastNotification.show_toast(view.window(), "Đã từ chối yêu cầu phương tiện.", variant="info")
        self.refresh_vehicle_requests()

    def _approve_extra_slot_req(self) -> None:
        view = self.view
        if self.socket_client is None:
            return
        row = view.tbl_extra_reqs.currentRow()
        if row < 0 or row >= len(view._extra_reqs):
            return
        req = view._extra_reqs[row]
        if req.get("trang_thai_duyet") != RequestStatus.CHO_DUYET.value:
            ToastNotification.show_toast(view.window(), "Yêu cầu này đã được xử lý trước đó.", variant="warning")
            return

        dlg = SlotPickerDialog(
            title="Duyệt Mua thêm Chỗ đỗ Ô tô (1.4.16)",
            ma_loai_xe="O_TO",
            ma_can_ho=str(req.get("ma_can_ho") or ""),
            summary_info=req,
            socket_client=self.socket_client,
            show_cavet_panel=False,
            parent=view,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        slot_code = dlg.selected_slot_code()
        if not slot_code:
            return

        resp = self.socket_client.call(
            Actions.SLOT_REQUEST_APPROVE,
            {"ma_yeu_cau_cho": req["ma_yeu_cau_cho"], "ma_vi_tri": slot_code},
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error") or "Duyệt thất bại."), variant="danger")
            return
        ToastNotification.show_toast(view.window(), f"Đã cấp ô {slot_code} cho căn hộ {req.get('ma_can_ho')}.", variant="success")
        self.refresh_extra_slots()

    def _reject_extra_slot_req(self) -> None:
        view = self.view
        if self.socket_client is None:
            return
        row = view.tbl_extra_reqs.currentRow()
        if row < 0 or row >= len(view._extra_reqs):
            return
        req = view._extra_reqs[row]
        if req.get("trang_thai_duyet") != RequestStatus.CHO_DUYET.value:
            ToastNotification.show_toast(view.window(), "Yêu cầu này đã được xử lý trước đó.", variant="warning")
            return
        reason, ok = QInputDialog.getText(
            view,
            "Từ chối mua thêm chỗ (1.4.17)",
            f"Nhập lý do từ chối yêu cầu của căn hộ {req.get('ma_can_ho')}:",
        )
        if not ok:
            return
        if not reason.strip():
            ToastNotification.show_toast(view.window(), "Vui lòng nhập lý do từ chối.", variant="warning")
            return
        resp = self.socket_client.call(
            Actions.SLOT_REQUEST_REJECT,
            {"ma_yeu_cau_cho": req["ma_yeu_cau_cho"], "ly_do_tu_choi": reason.strip()},
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error") or "Từ chối thất bại."), variant="danger")
            return
        ToastNotification.show_toast(view.window(), "Đã từ chối yêu cầu mua thêm chỗ.", variant="info")
        self.refresh_extra_slots()

    def _revoke_allocation(self) -> None:
        view = self.view
        if self.socket_client is None:
            return
        row = view.tbl_allocations.currentRow()
        if row < 0 or row >= len(view._allocations):
            return
        alloc = view._allocations[row]
        reason, ok = QInputDialog.getText(
            view,
            "Thu hồi chỗ đỗ (1.4.19)",
            f"Nhập lý do thu hồi ô {alloc.get('ma_vi_tri')} của căn hộ {alloc.get('ma_can_ho')}:",
        )
        if not ok:
            return
        if not reason.strip():
            ToastNotification.show_toast(view.window(), "Vui lòng nhập lý do thu hồi.", variant="warning")
            return
        resp = self.socket_client.call(
            Actions.ALLOCATION_REVOKE,
            {"ma_phan_bo": alloc["ma_phan_bo"], "ly_do_thu_hoi": reason.strip()},
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error") or "Thu hồi thất bại."), variant="danger")
            return
        ToastNotification.show_toast(view.window(), f"Đã thu hồi ô {alloc.get('ma_vi_tri')}.", variant="success")
        self.refresh_extra_slots()
