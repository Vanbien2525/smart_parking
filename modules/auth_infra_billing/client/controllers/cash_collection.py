from PySide6.QtWidgets import QMessageBox

from modules.auth_infra_billing.client.controllers.bills_payment import refresh_invoice_payment_data, show_invoice_receipt
from modules.auth_infra_billing.client.views.bills_payment_view import InvoiceDetailDialog, _fmt_vnd
from modules.core_network.client.controllers.view_controller import ViewController
from modules.core_network.shared.constants import InvoiceStatus
from modules.core_network.shared.protocol import Actions
from modules.monitoring_notify_stats.client.theme.components import ToastNotification


class CashCollectionController(ViewController):
    def __init__(self, view, socket_client):
        super().__init__(view, socket_client)
        self.keyword = ""

    def search(self) -> None:
        self.keyword = self.view.txt_search.text().strip()
        self.refresh_data()

    def refresh_data(self) -> None:
        if not self.keyword:
            self.view.set_invoices([])
            return
        invoice_id = (self.keyword.lstrip("0") or "0") if self.keyword.isdecimal() else None
        response = self._call(Actions.BILLING_LIST_RECEIVABLES, {"keyword": invoice_id or self.keyword})
        if response is None:
            self.view.set_invoices([])
            return
        items = response.get("items") or []
        if invoice_id is not None:
            items = [invoice for invoice in items if str(invoice.get("ma_hoa_don")) == invoice_id
                     or invoice.get("ma_can_ho") == self.keyword]
        self.view.set_invoices(items, searched=True)

    def open_invoice(self, row: int) -> None:
        view = self.view
        if view.invoice_detail is not None or not 0 <= row < len(view.invoices):
            return
        invoice_id = view.invoices[row]["ma_hoa_don"]
        data = self._call(Actions.BILLING_GET_INVOICE_DETAIL, {"ma_hoa_don": invoice_id})
        if not data or not data.get("invoice"):
            return

        def invoice_action():
            if detail.invoice.get("trang_thai_hoa_don") == InvoiceStatus.DA_THANH_TOAN.value:
                show_invoice_receipt(self.socket_client, detail, invoice_id)
            else:
                self._confirm_cash(detail, detail.invoice)

        detail = InvoiceDetailDialog(data, parent=view, pending_action="Xác nhận thu tiền mặt", on_action=invoice_action)
        view.invoice_detail = detail
        detail.finished.connect(lambda: setattr(view, "invoice_detail", None))
        detail.finished.connect(detail.deleteLater)
        detail.open()

    def refresh_invoice_detail(self) -> None:
        refresh_invoice_payment_data(self.socket_client, self.view.invoice_detail)

    def _confirm_cash(self, detail, invoice) -> None:
        invoice_id = invoice["ma_hoa_don"]
        total = _fmt_vnd(invoice.get("tong_tien_phai_thu"))
        answer = QMessageBox.question(
            detail, "Xác nhận thu tiền mặt",
            f"Đã nhận {total} tiền mặt cho hóa đơn #{invoice_id} của căn hộ {invoice.get('ma_can_ho')}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        result = self._call(Actions.BILLING_CONFIRM_CASH_PAYMENT, {"ma_hoa_don": invoice_id}, parent=detail)
        if result is None:
            self.view.refresh_data()
            return
        detail.accept()
        self.refresh_data()
        ToastNotification.show_toast(self.view, "Đã xác nhận thu tiền mặt.", variant="success", from_top=True)
        show_invoice_receipt(self.socket_client, self.view, invoice_id)

    def _call(self, action, payload, *, parent=None):
        host = parent if parent is not None else self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            ToastNotification.show_toast(host, "Chưa kết nối tới máy chủ.", variant="danger", from_top=True)
            return None
        response = self.socket_client.call(action, payload)
        if not response.get("ok"):
            ToastNotification.show_toast(host, str(response.get("error") or "Không thể thực hiện thao tác."),
                                         variant="danger", from_top=True)
            return None
        return response.get("data") or {}
