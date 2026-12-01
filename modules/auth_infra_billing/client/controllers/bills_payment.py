import base64
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class PaymentWorkflow06DialogController(ViewController):
    def _start_qr_payment(self) -> None:
        view = self.view
        view.lbl_msg.setVisible(False)
        if self.socket_client is None or not self.socket_client.is_connected():
            view._show_msg("Chưa kết nối tới Server.", True)
            return
        resp = self.socket_client.call(
            Actions.BILLING_CREATE_QR_PAYMENT,
            {"ma_hoa_don": view.invoice.get("ma_hoa_don")},
        )
        if not resp.get("ok"):
            view._show_msg(str(resp.get("error") or "Không tạo được mã QR."), True)
            return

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
            view._show_msg(str(resp.get("error") or "Lỗi xử lý thanh toán QR."), True)
            view.stack.setCurrentIndex(0)
            return

        data = resp.get("data") or {}
        if data.get("success"):
            view.payment_completed = True
            view.accept()
        else:
            view._show_msg(
                "Giao dịch lỗi hoặc mã QR quá hạn — hóa đơn vẫn ở trạng thái chưa thanh toán. "
                "Vui lòng chọn lại hình thức thanh toán.",
                True,
            )
            view.stack.setCurrentIndex(0)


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

    def _open_detail(self) -> None:
        view = self.view
        from modules.auth_infra_billing.client.views.bills_payment_view import InvoiceDetailDialog

        inv = view._selected_invoice()
        if inv is None or self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.BILLING_GET_INVOICE_DETAIL, {"ma_hoa_don": inv["ma_hoa_don"]}
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error")), variant="danger")
            return
        InvoiceDetailDialog(resp.get("data") or {}, parent=view).exec()

    def _open_receipt(self) -> None:
        view = self.view
        from modules.auth_infra_billing.client.views.bills_payment_view import ReceiptDialog

        inv = view._selected_invoice()
        if inv is None or self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.BILLING_GET_RECEIPT, {"ma_hoa_don": inv["ma_hoa_don"]}
        )
        if not resp.get("ok"):
            ToastNotification.show_toast(view.window(), str(resp.get("error")), variant="warning")
            return
        ReceiptDialog((resp.get("data") or {}).get("receipt") or {}, parent=view).exec()
