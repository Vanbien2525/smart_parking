from typing import Any, Dict
from modules.core_network.server.network.router import BusinessError
from modules.core_network.shared.validators import normalize_plate, validate_plate
from modules.core_network.server.models.session_manager import ClientSession
from pathlib import Path
from typing import Optional
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.network.router import Router
from modules.core_network.server.models.session_manager import SessionManager
from modules.core_network.server.models.state_store import StateStore
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions
from modules.gate_ai_ocr.server.models.gate import GateModel
from modules.auth_infra_billing.database import staff_schedule


class GateController:
    def __init__(self, model: GateModel) -> None:
        self.model = model

    def gate_in_check(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        self.model.ensure_staff_role(session)

        raw_plate = str(payload.get("bien_so") or payload.get("bien_so_xe") or "").strip()
        if not raw_plate:
            raise BusinessError("Vui lòng nhập hoặc nhận diện biển số xe trước khi kiểm tra.")

        normalized_plate = normalize_plate(raw_plate)
        ok_plate, valid_or_err = validate_plate(normalized_plate)
        if not ok_plate:
            raise BusinessError(valid_or_err)
        normalized_plate = valid_or_err
        return self.model.gate_in_check(session, payload, normalized_plate)

    def gate_in_confirm(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        self.model.ensure_staff_role(session)

        raw_plate = str(payload.get("bien_so") or payload.get("bien_so_xe") or "").strip()
        if not raw_plate:
            raise BusinessError("Thiếu biển số xe để xác nhận mở cổng vào.")

        ok_plate, valid_or_err = validate_plate(raw_plate)
        if not ok_plate:
            raise BusinessError(valid_or_err)
        normalized_plate = valid_or_err
        return self.model.gate_in_confirm(session, payload, normalized_plate)

    def gate_out_check(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        self.model.ensure_staff_role(session)

        raw_plate = str(payload.get("bien_so") or payload.get("bien_so_xe") or "").strip()
        if not raw_plate:
            raise BusinessError("Vui lòng nhập hoặc nhận diện biển số xe tại cổng ra.")

        ok_plate, valid_or_err = validate_plate(raw_plate)
        if not ok_plate:
            raise BusinessError(valid_or_err)
        normalized_plate = valid_or_err
        return self.model.gate_out_check(session, payload, normalized_plate)

    def gate_out_confirm(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        self.model.ensure_staff_role(session)

        raw_plate = str(payload.get("bien_so") or payload.get("bien_so_xe") or "").strip()
        if not raw_plate:
            raise BusinessError("Thiếu biển số xe để xác nhận mở cổng ra.")

        ok_plate, valid_or_err = validate_plate(raw_plate)
        if not ok_plate:
            raise BusinessError(valid_or_err)
        normalized_plate = valid_or_err
        return self.model.gate_out_confirm(session, payload, normalized_plate)

    def shift_get_revenue(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.shift_get_revenue(
            session,
            raw_ma_ca_lam_viec=payload.get("ma_ca_lam_viec"),
        )

    def shift_close(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.shift_close(
            session,
            raw_ma_ca_lam_viec=payload.get("ma_ca_lam_viec"),
            raw_ghi_chu=payload.get("ghi_chu"),
        )

    def gate_lookup_vehicle(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.gate_lookup_vehicle(session, payload)

    def shift_list_schedule(self, session: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
        staff_id = payload.get("ma_nhan_vien") if session.vai_tro in (Roles.QUAN_LY.value, Roles.ADMIN.value) else None
        return self.model.shift_calendar(str(payload.get("thang") or ""), int(staff_id) if staff_id else None)

    def shift_save_schedule(self, session: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
        count = staff_schedule.save_shifts(
            self.model._db(), int(payload.get("ma_nhan_vien") or 0),
            payload.get("ngay_tu"), payload.get("ngay_den"),
            payload.get("gio_bat_dau"), payload.get("gio_ket_thuc"),
            int(payload["ma_lich_ca"]) if payload.get("ma_lich_ca") else None,
        )
        return {"total": count}

    def shift_delete_schedule(self, session: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
        staff_schedule.delete_shift(self.model._db(), int(payload.get("ma_nhan_vien") or 0),
                                    int(payload.get("ma_lich_ca") or 0))
        return {"deleted": True}


def register_gate_routes(
    router: Router,
    file_logger: FileLogger,
    state_store: StateStore,
    session_manager: Optional[SessionManager] = None,
    db_provider: Any = None,
    gates_in_dir: Optional[Path] = None,
    gates_out_dir: Optional[Path] = None,
    shift_state_file: Optional[Path] = None,
    vehicle_photos_dir: Optional[Path] = None,
) -> GateModel:
    """Đăng ký 7 action kiểm soát cổng vào/ra, doanh thu ca & tra cứu của Ny lên Router."""
    model = GateModel(
        file_logger=file_logger,
        state_store=state_store,
        session_manager=session_manager,
        db_provider=db_provider,
        gates_in_dir=gates_in_dir,
        gates_out_dir=gates_out_dir,
        shift_state_file=shift_state_file,
        vehicle_photos_dir=vehicle_photos_dir,
    )
    controller = GateController(model)
    staff_roles = (Roles.NHAN_VIEN.value, Roles.QUAN_LY.value)
    gate_operators = (Roles.NHAN_VIEN.value,)

    router.register(Actions.GATE_IN_CHECK, controller.gate_in_check, allowed_roles=staff_roles, is_mutation=False)
    router.register(Actions.GATE_IN_CONFIRM, controller.gate_in_confirm, allowed_roles=gate_operators, is_mutation=True)
    router.register(Actions.GATE_OUT_CHECK, controller.gate_out_check, allowed_roles=staff_roles, is_mutation=False)
    router.register(Actions.GATE_OUT_CONFIRM, controller.gate_out_confirm, allowed_roles=gate_operators, is_mutation=True)
    router.register(Actions.GATE_LOOKUP_VEHICLE, controller.gate_lookup_vehicle, allowed_roles=staff_roles, is_mutation=False)
    router.register(Actions.SHIFT_GET_REVENUE, controller.shift_get_revenue, allowed_roles=staff_roles, is_mutation=False)
    router.register(Actions.SHIFT_CLOSE, controller.shift_close, allowed_roles=staff_roles, is_mutation=True)
    router.register(Actions.SHIFT_LIST_SCHEDULE, controller.shift_list_schedule,
                    allowed_roles=(*staff_roles, Roles.ADMIN.value), is_mutation=False)
    router.register(Actions.SHIFT_SAVE_SCHEDULE, controller.shift_save_schedule, allowed_roles=(Roles.QUAN_LY.value,), is_mutation=True)
    router.register(Actions.SHIFT_DELETE_SCHEDULE, controller.shift_delete_schedule, allowed_roles=(Roles.QUAN_LY.value,), is_mutation=True)

    return model
