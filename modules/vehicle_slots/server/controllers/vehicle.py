from pathlib import Path
from typing import Any, Dict, Optional
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.network.router import Router
from modules.core_network.server.models.session_manager import ClientSession
from modules.core_network.server.models.state_store import StateStore
from modules.core_network.shared.constants import Roles, VehicleRequestTypes, VehicleTypes
from modules.core_network.shared.protocol import Actions
from modules.vehicle_slots.server.models.vehicle import VehicleModel


class VehicleController:
    def __init__(self, model: VehicleModel) -> None:
        self.model = model

    def submit_request(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        loai_yeu_cau = str(
            payload.get("loai_yeu_cau") or VehicleRequestTypes.DANG_KY_MOI.value
        ).strip()
        return self.model.submit_request(session, payload, loai_yeu_cau)

    def manager_list_requests(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        trang_thai = str(payload.get("trang_thai_duyet") or "").strip()
        loai_yeu_cau = str(payload.get("loai_yeu_cau") or "").strip()
        ma_loai_xe = str(payload.get("ma_loai_xe") or "").strip().upper()
        keyword = str(payload.get("keyword") or payload.get("search_query") or "").strip()
        return self.model.manager_list_requests(trang_thai, loai_yeu_cau, ma_loai_xe, keyword)

    def cancel_vehicle_request(self, session: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self.model.cancel_request(session, payload.get("ma_yeu_cau_xe"))

    def cancel_slot_request(self, session: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self.model.cancel_request(session, payload.get("ma_yeu_cau_cho"), extra_slot=True)

    def delete_vehicle(self, session: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self.model.delete_inactive_vehicle(session, payload.get("ma_phuong_tien"))

    def get_assignable(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_loai_xe = str(payload.get("ma_loai_xe") or VehicleTypes.O_TO.value).strip().upper()
        ma_can_ho = str(payload.get("ma_can_ho") or "").strip()
        return self.model.get_assignable(ma_loai_xe, ma_can_ho)

    def resident_submit_extra_slot(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        nhu_cau_vi_tri = str(
            payload.get("nhu_cau_vi_tri") or payload.get("vi_tri_mong_muon") or "Hầm B1 Ô tô"
        ).strip()
        ly_do_mua_them = str(
            payload.get("ly_do_mua_them") or payload.get("ly_do_yeu_cau") or ""
        ).strip()
        slot = str(payload.get("ma_vi_tri") or "").strip().upper()
        return self.model.resident_submit_extra_slot(session, nhu_cau_vi_tri, ly_do_mua_them, slot=slot)

    def manager_list_extra_slots(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        trang_thai = str(payload.get("trang_thai_duyet") or "").strip()
        keyword = str(payload.get("keyword") or "").strip()
        include_revoked = bool(payload.get("include_revoked", False))
        return self.model.manager_list_extra_slots(trang_thai, keyword, include_revoked)

    def resident_lookup(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        keyword = str(payload.get("keyword") or "").strip().lower()
        return self.model.resident_lookup(session, keyword)

    def resident_list(
        self, session: ClientSession, _payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        if _payload.get("slot_options"):
            return self.model.resident_slot_options(
                session, bool(_payload.get("moving")), bool(_payload.get("buying"))
            )
        return self.model.resident_list(session)

    def get_cavet(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.get_cavet(
            session,
            raw_ma_phuong_tien=payload.get("ma_phuong_tien"),
            raw_duong_dan_cavet=payload.get("duong_dan_cavet"),
        )

    def approve_request(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.approve_request(session, payload)

    def reject_request(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.reject_request(
            session,
            raw_ma_yeu_cau_xe=payload.get("ma_yeu_cau_xe"),
            raw_ma_yeu_cau_dang_ky=payload.get("ma_yeu_cau_dang_ky"),
            raw_ly_do_phan_hoi=payload.get("ly_do_phan_hoi"),
            raw_ly_do_tu_choi=payload.get("ly_do_tu_choi"),
        )

    def resident_extra_slots_data(
        self, session: ClientSession, _payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.resident_extra_slots_data(session)

    def approve_extra_slot(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.approve_extra_slot(
            session,
            raw_ma_yeu_cau_cho=payload.get("ma_yeu_cau_cho"),
            raw_ma_vi_tri=payload.get("ma_vi_tri"),
            raw_ma_vi_tri_duoc_duyet=payload.get("ma_vi_tri_duoc_duyet"),
        )

    def reject_extra_slot(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.reject_extra_slot(
            session,
            raw_ma_yeu_cau_cho=payload.get("ma_yeu_cau_cho"),
            raw_ly_do_tu_choi=payload.get("ly_do_tu_choi"),
            raw_ly_do_phan_hoi=payload.get("ly_do_phan_hoi"),
        )

    def revoke_allocation(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.revoke_allocation(
            session,
            raw_ma_phan_bo=payload.get("ma_phan_bo"),
            raw_ly_do_thu_hoi=payload.get("ly_do_thu_hoi"),
            raw_ly_do=payload.get("ly_do"),
        )


def register_vehicle_routes(
    router: Router,
    file_logger: FileLogger,
    db_provider: Any = None,
    cavet_dir: Optional[Path] = None,
    *,
    state_store: StateStore | None = None,
) -> VehicleModel:
    """Đăng ký các route quản lý phương tiện và phân bổ chỗ đỗ của Long."""
    model = VehicleModel(
        file_logger=file_logger,
        db_provider=db_provider,
        cavet_dir=cavet_dir,
        state_store=state_store,
    )
    controller = VehicleController(model)
    for action, handler in (
        (Actions.VEHICLE_CANCEL_REQUEST, controller.cancel_vehicle_request),
        (Actions.VEHICLE_DELETE, controller.delete_vehicle),
        (Actions.SLOT_REQUEST_CANCEL, controller.cancel_slot_request),
    ):
        router.register(action, handler, allowed_roles=[Roles.CU_DAN.value], is_mutation=True)
    router.register(
        Actions.VEHICLE_RESIDENT_LIST,
        controller.resident_list,
        allowed_roles=[Roles.CU_DAN.value],
        is_mutation=False,
    )
    router.register(
        Actions.VEHICLE_SUBMIT_REQUEST,
        controller.submit_request,
        allowed_roles=[Roles.CU_DAN.value],
        is_mutation=True,
    )
    router.register(
        Actions.VEHICLE_GET_CAVET,
        controller.get_cavet,
        allowed_roles=[Roles.CU_DAN.value, Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
    )
    router.register(
        Actions.VEHICLE_MANAGER_LIST_REQUESTS,
        controller.manager_list_requests,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
    )
    router.register(
        Actions.VEHICLE_GET_ASSIGNABLE,
        controller.get_assignable,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
    )
    router.register(
        Actions.VEHICLE_APPROVE_REQUEST,
        controller.approve_request,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
    )
    router.register(
        Actions.VEHICLE_REJECT_REQUEST,
        controller.reject_request,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
    )
    router.register(
        Actions.SLOT_REQUEST_RESIDENT_DATA,
        controller.resident_extra_slots_data,
        allowed_roles=[Roles.CU_DAN.value],
        is_mutation=False,
    )
    router.register(
        Actions.SLOT_REQUEST_SUBMIT,
        controller.resident_submit_extra_slot,
        allowed_roles=[Roles.CU_DAN.value],
        is_mutation=True,
    )
    router.register(
        Actions.SLOT_REQUEST_MANAGER_LIST,
        controller.manager_list_extra_slots,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
    )
    router.register(
        Actions.SLOT_REQUEST_APPROVE,
        controller.approve_extra_slot,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
    )
    router.register(
        Actions.SLOT_REQUEST_REJECT,
        controller.reject_extra_slot,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
    )
    router.register(
        Actions.ALLOCATION_REVOKE,
        controller.revoke_allocation,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
    )
    router.register(
        Actions.VEHICLE_RESIDENT_LOOKUP,
        controller.resident_lookup,
        allowed_roles=[Roles.CU_DAN.value],
        is_mutation=False,
    )
    return model
