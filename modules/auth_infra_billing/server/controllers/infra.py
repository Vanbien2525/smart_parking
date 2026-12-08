from typing import Any, Dict
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.network.router import Router
from modules.core_network.server.models.session_manager import ClientSession
from modules.core_network.server.models.state_store import StateStore
from modules.core_network.shared.constants import Roles, SlotGroups
from modules.core_network.shared.protocol import Actions
from modules.auth_infra_billing.server.models.infra import InfraPricingModel


class InfraPricingController:
    def __init__(self, model: InfraPricingModel) -> None:
        self.model = model

    def create_zone(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        ten_khu_vuc = str(payload.get("ten_khu_vuc") or "").strip()
        ma_loai_xe = str(payload.get("ma_loai_xe") or "").strip().upper()
        return self.model.create_zone(session, payload, ma_khu_vuc, ten_khu_vuc, ma_loai_xe)

    def list_zones(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        keyword = str(payload.get("keyword") or "").strip()
        ma_loai_xe = str(payload.get("ma_loai_xe") or "").strip().upper()
        trang_thai = str(payload.get("trang_thai_khu_vuc") or payload.get("trang_thai") or "").strip()
        return self.model.list_zones(keyword, ma_loai_xe, trang_thai)

    def update_zone(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        return self.model.update_zone(session, payload, ma_khu_vuc)

    def deactivate_zone(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        ly_do_ngung = payload.get("ly_do_ngung") or payload.get("ly_do")
        return self.model.deactivate_zone(session, ma_khu_vuc, ly_do_ngung)

    def activate_zone(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        reason = payload.get("ly_do_hoat_dong_lai") or payload.get("ly_do")
        return self.model.activate_zone(session, ma_khu_vuc, reason)

    def create_slot(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_vi_tri = str(payload.get("ma_vi_tri") or "").strip().upper()
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        ten_vi_tri = str(payload.get("ten_vi_tri") or ma_vi_tri).strip()
        nhom_vi_tri = str(payload.get("nhom_vi_tri") or SlotGroups.VI_TRI_THUONG.value).strip()
        return self.model.create_slot(session, ma_vi_tri, ma_khu_vuc, ten_vi_tri, nhom_vi_tri)

    def list_slots(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        keyword = str(payload.get("ma_vi_tri") or payload.get("keyword") or "").strip()
        nhom_vi_tri = str(payload.get("nhom_vi_tri") or "").strip()
        trang_thai = str(payload.get("trang_thai_vi_tri") or payload.get("trang_thai") or "").strip()
        include_vehicle = _session.vai_tro == Roles.QUAN_LY.value and payload.get("include_vehicle") is True
        return self.model.list_slots(ma_khu_vuc, keyword, nhom_vi_tri, trang_thai, include_vehicle=include_vehicle)

    def update_slot(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_vi_tri = str(payload.get("ma_vi_tri") or "").strip().upper()
        return self.model.update_slot(session, payload, ma_vi_tri)

    def deactivate_slot(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_vi_tri = str(payload.get("ma_vi_tri") or "").strip().upper()
        ly_do_ngung = payload.get("ly_do_ngung") or payload.get("ly_do")
        return self.model.deactivate_slot(session, ma_vi_tri, ly_do_ngung)

    def activate_slot(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_vi_tri = str(payload.get("ma_vi_tri") or "").strip().upper()
        reason = payload.get("ly_do_hoat_dong_lai") or payload.get("ly_do")
        return self.model.activate_slot(session, ma_vi_tri, reason)

    def create_pricing(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_loai_xe = str(payload.get("ma_loai_xe") or "").strip().upper()
        nhom_ap_dung = str(payload.get("nhom_ap_dung") or "").strip()
        don_vi_tinh = str(payload.get("don_vi_tinh") or "").strip()
        return self.model.create_pricing(session, payload, ma_loai_xe, nhom_ap_dung, don_vi_tinh)

    def update_pricing(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_bang_gia = payload.get("ma_bang_gia")
        return self.model.update_pricing(session, payload, ma_bang_gia)

    def deactivate_pricing(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_bang_gia = payload.get("ma_bang_gia")
        return self.model.deactivate_pricing(session, ma_bang_gia)

    def list_pricing(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        nhom_ap_dung = str(payload.get("nhom_ap_dung") or "").strip()
        ma_loai_xe = str(payload.get("ma_loai_xe") or "").strip().upper()
        trang_thai_gia = str(payload.get("trang_thai_gia") or "").strip()
        tu_ngay = str(payload.get("tu_ngay") or "").strip()
        return self.model.list_pricing(payload, nhom_ap_dung, ma_loai_xe, trang_thai_gia, tu_ngay)


def register_infra_pricing_routes(
    router: Router,
    file_logger: FileLogger,
    db_provider: Any = None,
    *,
    state_store: StateStore | None = None,
) -> InfraPricingModel:
    """Đăng ký các route Khu vực, Vị trí đỗ & Bảng giá lên Router."""
    model = InfraPricingModel(file_logger=file_logger, db_provider=db_provider, state_store=state_store)

    controller = InfraPricingController(model)
    router.register(
        Actions.INFRA_CREATE_ZONE,
        controller.create_zone,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.INFRA_LIST_ZONES,
        controller.list_zones,
        allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.INFRA_UPDATE_ZONE,
        controller.update_zone,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.INFRA_DEACTIVATE_ZONE,
        controller.deactivate_zone,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.INFRA_ACTIVATE_ZONE,
        controller.activate_zone,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.INFRA_CREATE_SLOT,
        controller.create_slot,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.INFRA_LIST_SLOTS,
        controller.list_slots,
        allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.INFRA_UPDATE_SLOT,
        controller.update_slot,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.INFRA_DEACTIVATE_SLOT,
        controller.deactivate_slot,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.INFRA_ACTIVATE_SLOT,
        controller.activate_slot,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.PRICING_CREATE,
        controller.create_pricing,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.PRICING_UPDATE,
        controller.update_pricing,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.PRICING_DEACTIVATE,
        controller.deactivate_pricing,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.PRICING_LIST,
        controller.list_pricing,
        allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.CU_DAN.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    return model
