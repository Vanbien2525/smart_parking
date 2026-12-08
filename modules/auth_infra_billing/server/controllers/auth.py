from datetime import datetime
from typing import Any, Callable, Dict, Optional
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.services.otp_service import OTPService
from modules.core_network.server.network.router import Router
from modules.core_network.server.models.session_manager import ClientSession, SessionManager
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions
from modules.auth_infra_billing.server.models.auth import AuthHRModel


class AuthHRController:
    def __init__(self, model: AuthHRModel) -> None:
        self.model = model

    def login(self, session: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
        ten_dang_nhap = str(payload.get("ten_dang_nhap") or "").strip()
        mat_khau = str(payload.get("mat_khau") or "")
        return self.model.login(session, ten_dang_nhap, mat_khau)

    def request_otp(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        email = str(payload.get("email") or "").strip().lower()
        return self.model.request_otp(email)

    def resend_otp(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_yeu_cau_otp = str(payload.get("ma_yeu_cau_otp") or "").strip()
        return self.model.resend_otp(ma_yeu_cau_otp)

    def verify_otp(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_yeu_cau_otp = str(payload.get("ma_yeu_cau_otp") or "").strip()
        ma_otp = str(payload.get("ma_otp") or "").strip()
        return self.model.verify_otp(ma_yeu_cau_otp, ma_otp)

    def reset_password(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        reset_token = str(payload.get("reset_token") or "").strip()
        mat_khau_moi = str(payload.get("mat_khau_moi") or "")
        xac_nhan = str(payload.get("xac_nhan") or payload.get("xac_nhan_mat_khau") or "")
        return self.model.reset_password(reset_token, mat_khau_moi, xac_nhan)

    def create_resident(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ho_ten = str(payload.get("ho_ten") or "").strip()
        so_cccd = str(payload.get("so_cccd") or "").strip()
        dia_chi = str(payload.get("dia_chi") or "").strip()
        raw_can_ho = str(payload.get("ma_can_ho") or "").strip()
        return self.model.create_resident(session, payload, ho_ten, so_cccd, dia_chi, raw_can_ho)

    def search_residents(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        keyword = str(payload.get("keyword") or payload.get("ho_ten") or "").strip()
        ma_can_ho = str(payload.get("ma_can_ho") or "").strip()
        ma_cu_dan = payload.get("ma_cu_dan")
        trang_thai = str(payload.get("trang_thai") or "").strip()
        return self.model.search_residents(keyword, ma_can_ho, ma_cu_dan, trang_thai)

    def get_resident(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_cu_dan = payload.get("ma_cu_dan")
        ma_tai_khoan = payload.get("ma_tai_khoan")
        return self.model.get_resident(ma_cu_dan, ma_tai_khoan)

    def create_staff(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_nhan_vien_code = str(payload.get("ma_nhan_vien_code") or "").strip().upper()
        ho_ten = str(payload.get("ho_ten") or "").strip()
        so_cccd = str(payload.get("so_cccd") or "").strip()
        so_dien_thoai = str(payload.get("so_dien_thoai") or "").strip()
        return self.model.create_staff(session, payload, ma_nhan_vien_code, ho_ten, so_cccd, so_dien_thoai)

    def list_staff(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        keyword = str(payload.get("keyword") or payload.get("ho_ten") or "").strip()
        ma_nhan_vien_code = str(payload.get("ma_nhan_vien_code") or "").strip()
        chuc_vu = str(payload.get("chuc_vu") or "").strip()
        trang_thai = str(payload.get("trang_thai") or "").strip()
        exclude_account = session.ma_tai_khoan if session.vai_tro == Roles.QUAN_LY.value else None
        return self.model.list_staff(keyword, ma_nhan_vien_code, chuc_vu, trang_thai, exclude_account=exclude_account)

    def get_staff(self, _session: ClientSession, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self.model.get_staff(payload.get("ma_nhan_vien"))

    def update_staff(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_nhan_vien = payload.get("ma_nhan_vien")
        return self.model.update_staff(session, payload, ma_nhan_vien)

    def logout(self, session: ClientSession, _payload: Dict[str, Any]) -> Dict[str, Any]:
        return self.model.logout(session)

    def change_password(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.change_password(
            session,
            raw_mat_khau_hien_tai=payload.get("mat_khau_hien_tai"),
            raw_mat_khau_moi=payload.get("mat_khau_moi"),
            raw_xac_nhan_mat_khau=payload.get("xac_nhan_mat_khau"),
        )

    def get_profile(
        self, session: ClientSession, _payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.get_profile(session)

    def update_profile(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.update_profile(
            session,
            raw_ho_ten=payload.get("ho_ten"),
            raw_so_cccd=payload.get("so_cccd"),
            raw_so_dien_thoai=payload.get("so_dien_thoai"),
            raw_email=payload.get("email"),
            raw_dia_chi=payload.get("dia_chi"),
            avatar=payload.get("anh_dai_dien"),
        )

    def deactivate_resident(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.deactivate_resident(session, payload)

    def activate_resident(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.activate_resident(session, payload)

    def deactivate_staff(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.deactivate_staff(session, payload)

    def activate_staff(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.activate_staff(session, payload)


def register_auth_hr_routes(
    router: Router,
    session_manager: SessionManager,
    file_logger: FileLogger,
    otp_service: Optional[OTPService] = None,
    db_provider: Any = None,
    *,
    staff_shift_starter: Optional[Callable[[Any, int, datetime], Optional[Dict[str, Any]]]] = None,
) -> AuthHRModel:
    """Đăng ký các route Xác thực, OTP và Quản lý Nhân sự lên Router."""
    model = AuthHRModel(
        session_manager=session_manager,
        file_logger=file_logger,
        otp_service=otp_service,
        db_provider=db_provider,
        staff_shift_starter=staff_shift_starter,
    )
    controller = AuthHRController(model)
    router.register(
        Actions.AUTH_LOGIN,
        controller.login,
        allowed_roles=None,
        is_mutation=False,
        require_auth=False,
    )
    router.register(
        Actions.AUTH_LOGOUT,
        controller.logout,
        allowed_roles=None,
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.AUTH_CHANGE_PASSWORD,
        controller.change_password,
        allowed_roles=None,
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.AUTH_REQUEST_OTP,
        controller.request_otp,
        allowed_roles=None,
        is_mutation=False,
        require_auth=False,
    )
    router.register(
        Actions.AUTH_RESEND_OTP,
        controller.resend_otp,
        allowed_roles=None,
        is_mutation=False,
        require_auth=False,
    )
    router.register(
        Actions.AUTH_VERIFY_OTP,
        controller.verify_otp,
        allowed_roles=None,
        is_mutation=False,
        require_auth=False,
    )
    router.register(
        Actions.AUTH_RESET_PASSWORD,
        controller.reset_password,
        allowed_roles=None,
        is_mutation=False,
        require_auth=False,
    )
    router.register(
        Actions.AUTH_GET_PROFILE,
        controller.get_profile,
        allowed_roles=None,
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.AUTH_UPDATE_PROFILE,
        controller.update_profile,
        allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.CU_DAN.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.HR_CREATE_RESIDENT,
        controller.create_resident,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.HR_SEARCH_RESIDENTS,
        controller.search_residents,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.HR_GET_RESIDENT,
        controller.get_resident,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.HR_DEACTIVATE_RESIDENT,
        controller.deactivate_resident,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.HR_ACTIVATE_RESIDENT,
        controller.activate_resident,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.HR_CREATE_STAFF,
        controller.create_staff,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.HR_LIST_STAFF,
        controller.list_staff,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.HR_GET_STAFF,
        controller.get_staff,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.HR_UPDATE_STAFF,
        controller.update_staff,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.HR_DEACTIVATE_STAFF,
        controller.deactivate_staff,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.HR_ACTIVATE_STAFF,
        controller.activate_staff,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    return model
