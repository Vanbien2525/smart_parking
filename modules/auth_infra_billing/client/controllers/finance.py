from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from modules.auth_infra_billing.client.controllers.bills_payment import refresh_invoice_payment_data, show_invoice_receipt
from modules.auth_infra_billing.client.views.bills_payment_view import InvoiceDetailDialog
from modules.auth_infra_billing.client.views.invoice_export import write_paid_invoices
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class FinanceController(ViewController):
    def refresh_summary(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.BILLING_SUMMARY, view.invoice_filters()
        )
        if resp.get("ok") and resp.get("data"):
            view.apply_summary(resp["data"])

    def refresh_receivables(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.BILLING_LIST_RECEIVABLES,
            {
                **view.invoice_filters(),
                "trang_thai_hoa_don": view.cbo_recv_status.currentData(),
                "keyword": view.txt_recv_kw.text().strip(),
            },
        )
        if resp.get("ok") and resp.get("data"):
            view.set_receivables(resp["data"].get("items") or [])

    def refresh_collected(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        filters = view.invoice_filters()
        filters["hinh_thuc_thanh_toan"] = view.cbo_method.currentData()
        resp = self.socket_client.call(Actions.BILLING_LIST_COLLECTED, filters)
        if resp.get("ok") and resp.get("data"):
            view.set_collected(resp["data"].get("items") or [])

    def export_invoices(self) -> None:
        view = self.view
        if view.read_only:
            return
        if self.socket_client is None or not self.socket_client.is_connected():
            ToastNotification.show_toast(view.window(), "Chưa kết nối tới máy chủ.", variant="danger")
            return
        filters = view.invoice_filters()
        resp = self.socket_client.call(
            Actions.BILLING_LIST_COLLECTED,
            {**filters, "xuat_hoa_don": True, "keyword": view.txt_recv_kw.text().strip()},
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error") or "Không tải được hóa đơn."), variant="danger")
            return
        rows = (resp.get("data") or {}).get("items") or []
        if not rows:
            ToastNotification.show_toast(view.window(), "Không có hóa đơn đã thanh toán trong phạm vi lọc.", variant="info")
            return
        suffix = f"{filters['tu_ngay']}_{filters['den_ngay']}"
        selection, _ = QFileDialog.getSaveFileName(view, "Xuất hóa đơn", f"hoa-don-da-thanh-toan-{suffix}.pdf", "PDF (*.pdf)")
        if not selection:
            return
        destination = Path(selection)
        if destination.suffix.lower() != ".pdf":
            destination = destination.with_name(destination.name + ".pdf")
        try:
            count = write_paid_invoices(destination, rows, filters)
        except OSError as exc:
            ToastNotification.show_toast(view.window(), f"Không lưu được hóa đơn. {exc}", variant="danger")
            return
        ToastNotification.show_toast(
            view.window(), f"Đã xuất {count} hóa đơn đã thanh toán.", variant="success",
        )

    def _open_invoice_detail(self, row: int) -> None:
        view = self.view
        if view.invoice_detail is not None or not 0 <= row < len(view._receivables):
            return
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        invoice_id = view._receivables[row]["ma_hoa_don"]
        resp = self.socket_client.call(Actions.BILLING_GET_INVOICE_DETAIL, {"ma_hoa_don": invoice_id})
        if not resp.get("ok") or not resp.get("data"):
            ToastNotification.show_toast(view.window(), str(resp.get("error") or "Không tải được chi tiết hóa đơn."),
                                         variant="danger")
            return
        data = resp["data"]
        detail = InvoiceDetailDialog(data, parent=view, pending_action=None,
                                     on_action=lambda: show_invoice_receipt(self.socket_client, detail, invoice_id))
        view.invoice_detail = detail
        detail.finished.connect(lambda: setattr(view, "invoice_detail", None))
        detail.finished.connect(detail.deleteLater)
        detail.open()

    def refresh_invoice_detail(self) -> None:
        refresh_invoice_payment_data(self.socket_client, self.view.invoice_detail)

    def _open_tx_detail(self, row: int) -> None:
        view = self.view
        if row < 0 or row >= len(view._collected):
            return
        show_invoice_receipt(self.socket_client, view, transaction_id=view._collected[row]["ma_giao_dich"])
