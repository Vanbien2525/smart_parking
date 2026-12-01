from modules.auth_infra_billing.client.views.bills_payment_view import InvoiceDetailDialog
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class FinanceController(ViewController):
    def refresh_summary(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.BILLING_SUMMARY, {"ky_thu_thang_nam": view.txt_period.text().strip()}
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
                "ky_thu_thang_nam": view.txt_period.text().strip(),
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
        resp = self.socket_client.call(
            Actions.BILLING_LIST_COLLECTED,
            {
                "ky_thu_thang_nam": view.txt_period.text().strip(),
                "hinh_thuc_thanh_toan": view.cbo_method.currentData(),
                "tu_ngay": view.txt_from_date.text().strip() or None,
                "den_ngay": view.txt_to_date.text().strip() or None,
            },
        )
        if resp.get("ok") and resp.get("data"):
            view.set_collected(resp["data"].get("items") or [])

    def _generate_invoices(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.BILLING_GENERATE_MONTHLY,
            {"ky_thu_thang_nam": view.txt_period.text().strip()},
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error")), variant="danger")
            return
        d = resp.get("data") or {}
        ToastNotification.show_toast(
            view.window(),
            f"Đã đồng bộ hóa đơn kỳ {d.get('ky_thu_thang_nam')}: tạo mới {d.get('created', 0)}, cập nhật {d.get('updated', 0)}.",
            variant="success",
        )
        view.refresh_data()

    def _confirm_cash_payment(self) -> None:
        view = self.view
        row = view.tbl_receivables.currentRow()
        if row < 0 or row >= len(view._receivables):
            return
        inv = view._receivables[row]
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.BILLING_CONFIRM_CASH_PAYMENT,
            {"ma_hoa_don": inv["ma_hoa_don"]},
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error")), variant="danger")
            return
        ToastNotification.show_toast(
            view.window(),
            f"Đã thu tiền mặt hóa đơn #{inv['ma_hoa_don']} — Biên lai: {(resp.get('data') or {}).get('ma_bien_lai')}",
            variant="success",
        )
        view.refresh_data()

    def _open_invoice_detail(self) -> None:
        view = self.view
        row = view.tbl_receivables.currentRow()
        if row < 0 or row >= len(view._receivables):
            return
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.BILLING_GET_INVOICE_DETAIL,
            {"ma_hoa_don": view._receivables[row]["ma_hoa_don"]},
        )
        if resp.get("ok") and resp.get("data"):
            InvoiceDetailDialog(resp["data"], parent=view).exec()

    def _open_tx_detail(self) -> None:
        view = self.view
        from modules.auth_infra_billing.client.views.finance_view import TransactionDetailDialog

        row = view.tbl_collected.currentRow()
        if row < 0 or row >= len(view._collected):
            return
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.BILLING_GET_TRANSACTION_DETAIL,
            {"ma_giao_dich": view._collected[row]["ma_giao_dich"]},
        )
        if resp.get("ok") and resp.get("data"):
            TransactionDetailDialog(resp["data"], parent=view).exec()
