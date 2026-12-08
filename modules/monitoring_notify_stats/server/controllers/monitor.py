from typing import Any, Dict
from modules.core_network.server.services.file_logger import FileLogger, _to_date
from modules.core_network.server.network.router import BusinessError, Router
from modules.core_network.server.models.session_manager import ClientSession, SessionManager
from modules.core_network.server.models.state_store import StateStore
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions
from modules.monitoring_notify_stats.server.models.monitor import ParkingMonitorModel


def _statistics_dates(payload: Dict[str, Any]) -> tuple[str, str]:
    raw_start = str(payload.get("start_date") or "").strip()
    raw_end = str(payload.get("end_date") or "").strip()
    start, end = _to_date(raw_start), _to_date(raw_end)
    if (raw_start and start is None) or (raw_end and end is None):
        raise BusinessError("Ngày thống kê không hợp lệ.")
    if start and end and start > end:
        raise BusinessError("Ngày bắt đầu phải trước hoặc bằng ngày kết thúc.")
    return start.isoformat() if start else "", end.isoformat() if end else ""


class ParkingMonitorController:
    def __init__(self, model: ParkingMonitorModel) -> None:
        self.model = model

    def stats_vehicle_turns(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        start_date, end_date = _statistics_dates(payload)
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        ma_loai_xe = str(payload.get("ma_loai_xe") or "").strip().upper()
        return self.model.stats_vehicle_turns(start_date, end_date, ma_khu_vuc, ma_loai_xe,
                                              include_hourly=payload.get("include_hourly") is True)

    def stats_resident_vs_visitor(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        start_date, end_date = _statistics_dates(payload)
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip().upper()
        ma_loai_xe = str(payload.get("ma_loai_xe") or "").strip().upper()
        return self.model.stats_resident_vs_visitor(start_date, end_date, ma_khu_vuc, ma_loai_xe,
                                                    include_hourly=payload.get("include_hourly") is True)

    def stats_revenue(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        start_date, end_date = _statistics_dates(payload)
        group_by = str(payload.get("group_by") or "day").strip().lower()
        return self.model.stats_revenue(payload, start_date, end_date, group_by)

    def history_entries(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        start_date = str(payload.get("start_date") or "").strip()
        end_date = str(payload.get("end_date") or "").strip()
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip()
        bien_so_xe = str(payload.get("bien_so_xe") or "").strip()
        return self.model.history_entries(payload, start_date, end_date, ma_khu_vuc, bien_so_xe)

    def history_exits(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        start_date = str(payload.get("start_date") or "").strip()
        end_date = str(payload.get("end_date") or "").strip()
        ma_khu_vuc = str(payload.get("ma_khu_vuc") or "").strip()
        bien_so_xe = str(payload.get("bien_so_xe") or "").strip()
        return self.model.history_exits(payload, start_date, end_date, ma_khu_vuc, bien_so_xe)

    def history_session_detail(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_luot_gui = str(payload.get("ma_luot_gui") or "").strip()
        return self.model.history_session_detail(ma_luot_gui)

    def monitor_active_parkings(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.monitor_active_parkings(
            raw_ma_khu_vuc=payload.get("ma_khu_vuc"),
            raw_bien_so_xe=payload.get("bien_so_xe"),
            raw_loai_khach=payload.get("loai_khach"),
            raw_ma_loai_xe=payload.get("ma_loai_xe"),
        )

    def monitor_available_slots(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.monitor_available_slots(_session, payload)

    def monitor_occupied_slots(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.monitor_occupied_slots(_session, payload)

    def monitor_overview_map(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.monitor_overview_map(_session, payload)


def register_monitor_routes(
    router: Router,
    session_manager: SessionManager,
    file_logger: FileLogger,
    state_store: StateStore,
    db_provider: Any = None,
) -> ParkingMonitorModel:
    """Đăng ký các route thuộc quyền phụ trách của Leader Biên lên Router."""
    model = ParkingMonitorModel(
        session_manager=session_manager,
        file_logger=file_logger,
        state_store=state_store,
        db_provider=db_provider,
    )
    controller = ParkingMonitorController(model)
    router.register(
        Actions.MONITOR_ACTIVE_PARKINGS,
        controller.monitor_active_parkings,
        allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.MONITOR_AVAILABLE_SLOTS,
        controller.monitor_available_slots,
        allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.MONITOR_OCCUPIED_SLOTS,
        controller.monitor_occupied_slots,
        allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.MONITOR_OVERVIEW_MAP,
        controller.monitor_overview_map,
        allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.STATS_VEHICLE_TURNS,
        controller.stats_vehicle_turns,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.STATS_RESIDENT_VS_VISITOR,
        controller.stats_resident_vs_visitor,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.STATS_REVENUE,
        controller.stats_revenue,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.HISTORY_ENTRIES,
        controller.history_entries,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value, Roles.NHAN_VIEN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.HISTORY_EXITS,
        controller.history_exits,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value, Roles.NHAN_VIEN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.HISTORY_SESSION_DETAIL,
        controller.history_session_detail,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value, Roles.NHAN_VIEN.value],
        is_mutation=False,
        require_auth=True,
    )
    return model
