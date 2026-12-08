from typing import Any, Dict
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.services.access_matrix import build_access_matrix
from modules.core_network.server.network.router import Router
from modules.core_network.server.models.session_manager import ClientSession, SessionManager
from modules.core_network.server.models.state_store import StateStore
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions
from modules.core_network.server.models.admin import AdminDashboardModel


class AdminDashboardController:
    def __init__(self, model: AdminDashboardModel) -> None:
        self.model = model

    def admin_get_account(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_tai_khoan = payload.get("ma_tai_khoan")
        return self.model.admin_get_account(ma_tai_khoan)

    def admin_account_history(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_tai_khoan = payload.get("ma_tai_khoan")
        start_date = payload.get("start_date")
        end_date = payload.get("end_date")
        limit = int(payload.get("limit") or 100)
        return self.model.admin_account_history(ma_tai_khoan, start_date, end_date, limit)

    def admin_list_sessions(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        vai_tro = payload.get("vai_tro")
        ten_dang_nhap = payload.get("ten_dang_nhap")
        authenticated_only = bool(payload.get("authenticated_only", True))
        return self.model.admin_list_sessions(vai_tro, ten_dang_nhap, authenticated_only)

    def admin_get_session(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        session_id = str(payload.get("session_id") or "").strip()
        return self.model.admin_get_session(session_id)

    def admin_query_logs(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        log_type = str(payload.get("log_type") or "audit").strip()
        return self.model.admin_query_logs(payload, log_type)

    def dashboard_summary(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.dashboard_summary(raw_ky_thu_thang_nam=payload.get("ky_thu_thang_nam"))

    def system_overview(self, _session: ClientSession, _payload: Dict[str, Any]) -> Dict[str, Any]:
        return self.model.system_overview()

    def admin_list_accounts(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.admin_list_accounts(
            raw_vai_tro=payload.get("vai_tro"),
            raw_only_managers=payload.get("only_managers"),
            raw_trang_thai=payload.get("trang_thai"),
            raw_keyword=payload.get("keyword"),
            raw_ten_dang_nhap=payload.get("ten_dang_nhap"),
        )


def register_admin_routes(
    router: Router,
    session_manager: SessionManager,
    file_logger: FileLogger,
    state_store: StateStore,
    db_provider: Any = None,
) -> AdminDashboardModel:
    """Đăng ký các route thuộc quyền phụ trách của Leader Biên lên Router."""
    model = AdminDashboardModel(
        session_manager=session_manager,
        file_logger=file_logger,
        state_store=state_store,
        db_provider=db_provider,
    )
    controller = AdminDashboardController(model)
    router.register(
        Actions.DASHBOARD_SUMMARY,
        controller.dashboard_summary,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.ADMIN_SYSTEM_OVERVIEW,
        controller.system_overview,
        allowed_roles=[Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.ADMIN_LIST_ACCOUNTS,
        controller.admin_list_accounts,
        allowed_roles=[Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.ADMIN_GET_ACCOUNT,
        controller.admin_get_account,
        allowed_roles=[Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.ADMIN_ACCOUNT_HISTORY,
        controller.admin_account_history,
        allowed_roles=[Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.ADMIN_ACCESS_MATRIX,
        lambda _session, _payload: build_access_matrix(router),
        allowed_roles=[Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.ADMIN_LIST_SESSIONS,
        controller.admin_list_sessions,
        allowed_roles=[Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.ADMIN_GET_SESSION,
        controller.admin_get_session,
        allowed_roles=[Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.ADMIN_QUERY_LOGS,
        controller.admin_query_logs,
        allowed_roles=[Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    return model
