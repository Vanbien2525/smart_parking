from typing import Any, Dict
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.network.router import Router
from modules.core_network.server.models.session_manager import ClientSession
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions
from modules.auth_infra_billing.server.models.billing import BillingModel


class BillingController:
    def generate_monthly_invoices(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Handler `billing.generate_monthly_invoices` cho Quản lý."""
        return self.model.generate_monthly_invoices(
            ky_thu=payload.get("ky_thu_thang_nam"),
            session=session,
        )

    def __init__(self, model: BillingModel) -> None:
        self.model = model

    def get_invoice_detail(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_hoa_don = payload.get("ma_hoa_don")
        return self.model.get_invoice_detail(session, ma_hoa_don)

    def get_receipt(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_hoa_don = payload.get("ma_hoa_don")
        ma_giao_dich = payload.get("ma_giao_dich")
        return self.model.get_receipt(session, ma_hoa_don, ma_giao_dich)

    def create_qr_payment(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_hoa_don = payload.get("ma_hoa_don")
        return self.model.create_qr_payment(session, payload, ma_hoa_don)

    def complete_qr_payment(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_hoa_don = payload.get("ma_hoa_don")
        return self.model.complete_qr_payment(session, payload, ma_hoa_don)

    def confirm_cash_payment(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_hoa_don = payload.get("ma_hoa_don")
        return self.model.confirm_cash_payment(session, ma_hoa_don)

    def list_receivables(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ky_thu = str(payload.get("ky_thu_thang_nam") or "").strip()
        trang_thai = str(payload.get("trang_thai_hoa_don") or "").strip()
        keyword = str(payload.get("keyword") or payload.get("ma_can_ho") or "").strip()
        return self.model.list_receivables(ky_thu, trang_thai, keyword,
                                           tu_ngay=str(payload.get("tu_ngay") or "").strip(),
                                           den_ngay=str(payload.get("den_ngay") or "").strip())

    def list_collected(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        tu_ngay = str(payload.get("tu_ngay") or "").strip()
        den_ngay = str(payload.get("den_ngay") or "").strip()
        hinh_thuc = str(payload.get("hinh_thuc_thanh_toan") or "").strip()
        ma_nv = payload.get("ma_nhan_vien_thu")
        return self.model.list_collected(payload, tu_ngay, den_ngay, hinh_thuc, ma_nv)

    def billing_summary(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ky_thu = str(payload.get("ky_thu_thang_nam") or "").strip()
        return self.model.billing_summary(ky_thu, tu_ngay=str(payload.get("tu_ngay") or "").strip(),
                                          den_ngay=str(payload.get("den_ngay") or "").strip())

    def get_transaction_detail(
        self, _session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        ma_giao_dich = payload.get("ma_giao_dich")
        return self.model.get_transaction_detail(ma_giao_dich)

    def my_invoices(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.my_invoices(
            session,
            raw_trang_thai_hoa_don=payload.get("trang_thai_hoa_don"),
        )

    def search_my_invoices(
        self, session: ClientSession, payload: Dict[str, Any]
    ) -> Dict[str, Any]:
        return self.model.search_my_invoices(
            session,
            raw_ma_hoa_don=payload.get("ma_hoa_don"),
            raw_ky_thu_thang_nam=payload.get("ky_thu_thang_nam"),
            raw_keyword=payload.get("keyword"),
            raw_trang_thai_hoa_don=payload.get("trang_thai_hoa_don"),
        )


def register_billing_routes(
    router: Router,
    file_logger: FileLogger,
    db_provider: Any = None,
) -> BillingModel:
    """Đăng ký các route Hóa đơn, Thanh toán Workflow 06 & Theo dõi thu phí."""
    model = BillingModel(file_logger=file_logger, db_provider=db_provider)
    controller = BillingController(model)
    router.register(
        Actions.BILLING_GENERATE_MONTHLY,
        controller.generate_monthly_invoices,
        allowed_roles=[Roles.QUAN_LY.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.BILLING_MY_INVOICES,
        controller.my_invoices,
        allowed_roles=[Roles.CU_DAN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.BILLING_SEARCH_MY_INVOICES,
        controller.search_my_invoices,
        allowed_roles=[Roles.CU_DAN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.BILLING_GET_INVOICE_DETAIL,
        controller.get_invoice_detail,
        allowed_roles=[Roles.CU_DAN.value, Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.BILLING_GET_RECEIPT,
        controller.get_receipt,
        allowed_roles=[Roles.CU_DAN.value, Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.BILLING_CREATE_QR_PAYMENT,
        controller.create_qr_payment,
        allowed_roles=[Roles.CU_DAN.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.BILLING_COMPLETE_QR_PAYMENT,
        controller.complete_qr_payment,
        allowed_roles=[Roles.CU_DAN.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.BILLING_CONFIRM_CASH_PAYMENT,
        controller.confirm_cash_payment,
        allowed_roles=[Roles.NHAN_VIEN.value],
        is_mutation=True,
        require_auth=True,
    )
    router.register(
        Actions.BILLING_LIST_RECEIVABLES,
        controller.list_receivables,
        allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.BILLING_LIST_COLLECTED,
        controller.list_collected,
        allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.BILLING_SUMMARY,
        controller.billing_summary,
        allowed_roles=[Roles.QUAN_LY.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    router.register(
        Actions.BILLING_GET_TRANSACTION_DETAIL,
        controller.get_transaction_detail,
        allowed_roles=[Roles.QUAN_LY.value, Roles.NHAN_VIEN.value, Roles.ADMIN.value],
        is_mutation=False,
        require_auth=True,
    )
    return model
