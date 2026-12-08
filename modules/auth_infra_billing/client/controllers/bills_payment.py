import base64
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


def show_invoice_receipt(socket_client, parent, invoice_id=None, *, transaction_id=None) -> None:
    from modules.auth_infra_billing.client.views.bills_payment_view import ReceiptDialog

    if socket_client is None or not socket_client.is_connected():
        ToastNotification.show_toast(parent, "Chưa kết nối tới máy chủ.", variant="danger", from_top=True)
        return
    payload = {"ma_hoa_don": invoice_id} if transaction_id is None else {"ma_giao_dich": transaction_id}
    response = socket_client.call(Actions.BILLING_GET_RECEIPT, payload)
    receipt = (response.get("data") or {}).get("receipt")
    if not response.get("ok") or not receipt:
        ToastNotification.show_toast(parent, str(response.get("error") or "Không tải được biên lai."),
                                     variant="warning", from_top=True)
        return
    dialog = ReceiptDialog(receipt, parent=parent)
    dialog.exec()
    dialog.deleteLater()


def refresh_invoice_payment_data(socket_client, detail) -> None:
    if detail is None or not detail.isVisible() or socket_client is None or not socket_client.is_connected():
        return
    response = socket_client.call(Actions.BILLING_GET_INVOICE_DETAIL, {"ma_hoa_don": detail.invoice["ma_hoa_don"]})
    if response.get("ok") and response.get("data"):
        detail.apply_payment_data(response["data"])


class PaymentWorkflow06DialogController(ViewController):
    def _start_qr_payment(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            self._show_payment_error("Chưa kết nối tới Server.")
            return
        resp = self.socket_client.call(
            Actions.BILLING_CREATE_QR_PAYMENT,
            {"ma_hoa_don": view.invoice.get("ma_hoa_don")},
        )
        if not resp.get("ok"):
            self._show_payment_error(str(resp.get("error") or "Không tạo được mã QR."))
            return

        ToastNotification.dismiss_top(view)
        data = resp.get("data") or {}
        view._ma_giao_dich = data.get("ma_giao_dich")
        view._remaining_seconds = int(data.get("expires_in_seconds") or 300)
        view.lbl_qr_code_text.setText(str(data.get("ma_qr") or ""))

        b64 = str(data.get("qr_image_base64") or "")
        if b64:
            pix = QPixmap()
            if pix.loadFromData(base64.b64decode(b64), "PNG"):
                view.lbl_qr_image.setPixmap(
                    pix.scaled(210, 210, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                )

        view._update_countdown_label()
        view._timer.start()
        view.stack.setCurrentIndex(1)

    def _complete_qr(self, ket_qua: str) -> None:
        view = self.view
        view._timer.stop()
        if self.socket_client is None or not self.socket_client.is_connected():
            self._show_payment_error("Chưa kết nối tới Server.")
            return
        resp = self.socket_client.call(
            Actions.BILLING_COMPLETE_QR_PAYMENT,
            {
                "ma_hoa_don": view.invoice.get("ma_hoa_don"),
                "ma_giao_dich": view._ma_giao_dich,
                "ket_qua": ket_qua,
            },
        )
        if not resp.get("ok"):
            self._show_payment_error(str(resp.get("error") or "Lỗi xử lý thanh toán QR."))
            view.stack.setCurrentIndex(0)
            return

        data = resp.get("data") or {}
        if data.get("success"):
            view.payment_completed = True
            view.accept()
        else:
            self._show_payment_error(
                "Giao dịch lỗi hoặc mã QR quá hạn — hóa đơn vẫn ở trạng thái chưa thanh toán. "
                "Vui lòng chọn lại hình thức thanh toán.",
            )
            view.stack.setCurrentIndex(0)

    def _show_payment_error(self, message: str) -> None:
        ToastNotification.show_toast(self.view, message, variant="danger", from_top=True)


class BillsPaymentController(ViewController):
    def refresh_data(self) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.BILLING_MY_INVOICES,
            {"trang_thai_hoa_don": view.cbo_status.currentData()},
        )
        if resp.get("ok") and resp.get("data"):
            view.set_invoices(resp["data"].get("items") or [])

    def search_invoices(self) -> None:
        view = self.view
        kw = view.txt_search.text().strip()
        if not kw:
            self.refresh_data()
            return
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.BILLING_SEARCH_MY_INVOICES,
            {"keyword": kw, "trang_thai_hoa_don": view.cbo_status.currentData()},
        )
        if resp.get("ok") and resp.get("data"):
            view.set_invoices(resp["data"].get("items") or [])

    def _open_detail(self, inv=None) -> None:
        view = self.view
        from modules.auth_infra_billing.client.views.bills_payment_view import InvoiceDetailDialog

        inv = inv or view._selected_invoice()
        if view.invoice_detail is not None or inv is None or self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.BILLING_GET_INVOICE_DETAIL, {"ma_hoa_don": inv["ma_hoa_don"]}
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(
                view, str(resp.get("error") or "Không tải được chi tiết hóa đơn."),
                variant="danger", from_top=True,
            )
            return
        detail = resp.get("data") or {}
        dialog = InvoiceDetailDialog(detail, parent=view)
        view.invoice_detail = dialog
        try:
            accepted = dialog.exec() == dialog.DialogCode.Accepted
            invoice = dialog.invoice or inv
        finally:
            view.invoice_detail = None
            dialog.deleteLater()
        if accepted:
            if invoice.get("trang_thai_hoa_don") == "da_thanh_toan":
                self._open_receipt(invoice)
            else:
                view._open_payment(invoice)

    def refresh_invoice_detail(self) -> None:
        refresh_invoice_payment_data(self.socket_client, self.view.invoice_detail)

    def _open_receipt(self, inv=None) -> None:
        view = self.view
        inv = inv or view._selected_invoice()
        if inv is not None:
            show_invoice_receipt(self.socket_client, view, inv["ma_hoa_don"])
