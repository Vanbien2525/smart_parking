"""Màn hình 2.3 Kiểm soát Cổng Ra, Đối chiếu ảnh Vào/Ra & Thu phí Vãng lai (Thành viên 5: Ny)."""

import base64
from datetime import datetime
import os
from typing import Any, Dict, Optional

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from modules.gate_ai_ocr.client.ai.camera_worker import CameraWorker, bgr_to_qimage
from modules.gate_ai_ocr.client.ai.plate_recognizer import PlateRecognitionWorker, PlateRecognizer
from modules.gate_ai_ocr.client.controllers.gate_out import GateOutController
from modules.gate_ai_ocr.client.views.gate_preview import PLATE_PREVIEW_SIZE, show_camera_frame, show_plate_crop
from modules.gate_ai_ocr.client.views.gate_theme import GatePage, set_gate_result_style
from modules.core_network.client.network.socket_client import SocketClient
from modules.monitoring_notify_stats.client.theme.components import (
    StatusBadge,
    ToastNotification,
    set_button_variant,
)
from modules.monitoring_notify_stats.client.theme.resident_media import camera_icon, vehicle_icon
from modules.monitoring_notify_stats.client.theme.role_shell import emerald_card
from modules.core_network.shared.constants import VehicleTypes
from modules.core_network.shared.validators import normalize_plate


class GateOutView(GatePage):
    """Màn hình 2.3.1–2.3.3 (Workflow 04): Kiểm soát Cổng Ra & Thu phí Vãng lai."""

    gate_exit_completed = Signal(dict)
    _CAPTURE_TEXT = "Nhận diện biển số"
    _CAMERA_HINT = "Bấm «Bật Camera» để xem hình ảnh."

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        recognizer: Optional[PlateRecognizer] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = GateOutController(self, socket_client)
        self._recognizer = recognizer or PlateRecognizer()
        self._camera = CameraWorker(camera_index=0, parent=self)
        self._ocr_worker: Optional[PlateRecognitionWorker] = None

        self._captured_bgr: Optional[np.ndarray] = None
        self._out_data: Optional[Dict[str, Any]] = None

        self._build_ui()
        self._bind_signals()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        body = QHBoxLayout()
        body.setSpacing(16)

        left_card = emerald_card("Camera & nhận diện biển số", camera_icon())
        self.btn_toggle_cam = QPushButton("Bật Camera")
        set_button_variant(self.btn_toggle_cam, "teal", "sm")
        left_card.add_header_widget(self.btn_toggle_cam)

        self.lbl_video = QLabel(self._CAMERA_HINT)
        self.lbl_video.setObjectName("StaffCameraViewport")
        self.lbl_video.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_video.setWordWrap(True)
        self.lbl_video.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.lbl_video.setMinimumSize(380, 280)
        left_card.body_layout.addWidget(self.lbl_video, 1)

        self.btn_capture_ocr = QPushButton(self._CAPTURE_TEXT)
        set_button_variant(self.btn_capture_ocr, "primary", "lg")
        left_card.body_layout.addWidget(self.btn_capture_ocr)

        ocr_box = QFrame()
        ocr_box.setObjectName("GateRecognition")
        plate_row = QHBoxLayout(ocr_box)
        plate_row.setContentsMargins(12, 10, 12, 10)
        plate_row.setSpacing(12)
        self.lbl_plate_crop = QLabel("Ảnh biển số")
        self.lbl_plate_crop.setObjectName("GatePhoto")
        self.lbl_plate_crop.setAccessibleName("Ảnh biển số")
        self.lbl_plate_crop.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_plate_crop.setFixedSize(PLATE_PREVIEW_SIZE)
        plate_row.addWidget(self.lbl_plate_crop)
        self.lbl_plate = QLabel("—")
        self.lbl_plate.setObjectName("GatePlate")
        self.lbl_plate.setAccessibleName("Biển số nhận diện")
        self.lbl_plate.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_plate.setAlignment(Qt.AlignmentFlag.AlignCenter)
        plate_row.addWidget(self.lbl_plate, 1)
        self.badge_confidence = StatusBadge("", "success")
        self.badge_confidence.hide()
        plate_row.addWidget(self.badge_confidence)
        left_card.body_layout.addWidget(ocr_box)
        body.addWidget(left_card, 55)

        right_card = emerald_card("Đối chiếu lượt gửi & thu phí", vehicle_icon())
        self.banner_frame = QFrame()
        self.banner_frame.setObjectName("GateResult")
        b_lay = QVBoxLayout(self.banner_frame)
        b_lay.setContentsMargins(14, 10, 14, 10)
        b_lay.setSpacing(3)
        self.lbl_status_title = QLabel()
        self.lbl_status_title.setObjectName("GateResultTitle")
        self.lbl_status_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_status_title.setWordWrap(True)
        self.lbl_status_desc = QLabel()
        self.lbl_status_desc.setObjectName("GateResultDescription")
        self.lbl_status_desc.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_status_desc.setWordWrap(True)
        b_lay.addWidget(self.lbl_status_title)
        b_lay.addWidget(self.lbl_status_desc)
        right_card.body_layout.addWidget(self.banner_frame)

        self.details = QWidget()
        details_layout = QVBoxLayout(self.details)
        details_layout.setContentsMargins(0, 0, 0, 0)
        details_layout.setSpacing(10)
        compare_row = QHBoxLayout()
        compare_row.setSpacing(10)

        in_box = QVBoxLayout()
        lbl_in_cap = QLabel("Ảnh cổng vào")
        lbl_in_cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_in_cap.setProperty("class", "GateSectionTitle")
        self.lbl_img_in = QLabel("Chưa có ảnh vào")
        self.lbl_img_in.setObjectName("GatePhoto")
        self.lbl_img_in.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_img_in.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.lbl_img_in.setFixedHeight(125)
        in_box.addWidget(lbl_in_cap)
        in_box.addWidget(self.lbl_img_in)
        compare_row.addLayout(in_box, 1)

        out_box = QVBoxLayout()
        lbl_out_cap = QLabel("Ảnh cổng ra")
        lbl_out_cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_out_cap.setProperty("class", "GateSectionTitle")
        self.lbl_img_out = QLabel("Chưa có ảnh ra")
        self.lbl_img_out.setObjectName("GatePhoto")
        self.lbl_img_out.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_img_out.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.lbl_img_out.setFixedHeight(125)
        out_box.addWidget(lbl_out_cap)
        out_box.addWidget(self.lbl_img_out)
        compare_row.addLayout(out_box, 1)

        details_layout.addLayout(compare_row)

        self.info_form = QFormLayout()
        self.info_form.setSpacing(8)
        self.lbl_vehicle_type = QLabel("-")
        self.lbl_owner_info = QLabel("-")
        self.lbl_owner_info.setWordWrap(True)
        self.lbl_slot_info = QLabel("-")
        self.lbl_slot_info.setWordWrap(True)
        self.lbl_time_in = QLabel("-")
        self.lbl_duration = QLabel("-")
        self.lbl_duration.setStyleSheet("font-weight: 700;")
        self.info_form.addRow("Loại xe:", self.lbl_vehicle_type)
        self.info_form.addRow("Chủ xe / Căn hộ:", self.lbl_owner_info)
        self.info_form.addRow("Vị trí / Khu vực:", self.lbl_slot_info)
        self.info_form.addRow("Giờ vào bãi:", self.lbl_time_in)
        self.info_form.addRow("Thời gian lưu bãi:", self.lbl_duration)
        details_layout.addLayout(self.info_form)

        # Khung Tổng tiền phải thu
        fee_box = QFrame()
        fee_box.setObjectName("GateFeePanel")
        fee_lay = QVBoxLayout(fee_box)
        fee_lay.setContentsMargins(14, 12, 14, 12)
        fee_lay.setSpacing(4)
        lbl_fee_cap = QLabel("TỔNG TIỀN CẦN THU TẠI CỔNG")
        lbl_fee_cap.setObjectName("GateFeeCaption")
        lbl_fee_cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_fee_amount = QLabel("0 VNĐ")
        self.lbl_fee_amount.setObjectName("GateFeeAmount")
        self.lbl_fee_amount.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_fee_formula = QLabel("Đơn giá áp dụng: -")
        self.lbl_fee_formula.setObjectName("GateFeeFormula")
        self.lbl_fee_formula.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_fee_formula.setWordWrap(True)
        fee_lay.addWidget(lbl_fee_cap)
        fee_lay.addWidget(self.lbl_fee_amount)
        fee_lay.addWidget(self.lbl_fee_formula)
        details_layout.addWidget(fee_box)

        # Chọn phương thức thanh toán cho khách vãng lai
        self.pay_box = QFrame()
        self.pay_box.setObjectName("GatePaymentPanel")
        pay_lay = QHBoxLayout(self.pay_box)
        pay_lay.setContentsMargins(12, 10, 12, 10)
        pay_lay.setSpacing(10)

        self.rad_cash = QRadioButton("Tiền mặt")
        self.rad_cash.setChecked(True)
        self.rad_qr = QRadioButton("Chuyển khoản QR")
        self._pay_group = QButtonGroup(self)
        self._pay_group.addButton(self.rad_cash)
        self._pay_group.addButton(self.rad_qr)

        pay_lay.addWidget(QLabel("Thanh toán:"))
        pay_lay.addWidget(self.rad_cash)
        pay_lay.addWidget(self.rad_qr)
        pay_lay.addStretch(1)
        details_layout.addWidget(self.pay_box)

        self.lbl_payment_qr = QLabel()
        self.lbl_payment_qr.setAccessibleName("Mã QR thanh toán")
        self.lbl_payment_qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_payment_qr.hide()
        details_layout.addWidget(self.lbl_payment_qr, alignment=Qt.AlignmentFlag.AlignHCenter)
        details_layout.addStretch(1)

        self._details_scroll = QScrollArea()
        self._details_scroll.setObjectName("GateDetailsScroll")
        self._details_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._details_scroll.setWidgetResizable(True)
        self._details_scroll.setWidget(self.details)
        self.details.setAutoFillBackground(False)
        self._details_scroll.viewport().setAutoFillBackground(False)
        self._details_scroll.verticalScrollBar().rangeChanged.connect(self._reveal_payment_qr)
        right_card.body_layout.addWidget(self._details_scroll, 1)

        barie_box = QFrame()
        barie_box.setObjectName("GateBarrier")
        barie_row = QHBoxLayout(barie_box)
        barie_row.setContentsMargins(12, 10, 12, 10)
        barie_title = QLabel("Trạng thái barie cổng ra")
        barie_title.setProperty("class", "GateSectionTitle")
        barie_row.addWidget(barie_title)
        barie_row.addStretch(1)
        self.badge_barrier = StatusBadge("ĐANG ĐÓNG", "neutral")
        barie_row.addWidget(self.badge_barrier)
        right_card.body_layout.addWidget(barie_box)

        self.btn_confirm_exit = QPushButton("MỞ CỔNG CHO RA")
        self.btn_confirm_exit.setObjectName("GateOpen")
        self.btn_confirm_exit.setEnabled(False)
        set_button_variant(self.btn_confirm_exit, "warning", "lg")
        right_card.body_layout.addWidget(self.btn_confirm_exit)

        body.addWidget(right_card, 45)
        root.addLayout(body, 1)

        self._shortcut_space = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self._shortcut_space.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._shortcut_enter = QShortcut(QKeySequence(Qt.Key.Key_Return), self)
        self._shortcut_enter.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._clear_recognition()

    def _bind_signals(self) -> None:
        self._camera.frame_ready.connect(self._on_camera_frame)
        self._camera.camera_error.connect(self._on_camera_error)
        self._camera.camera_started.connect(self._on_camera_started)
        self._camera.camera_stopped.connect(self._on_camera_stopped)

        self.btn_toggle_cam.clicked.connect(self._toggle_camera)
        self.btn_capture_ocr.clicked.connect(self.capture_and_recognize)
        self.rad_qr.toggled.connect(self._update_payment_qr)
        self.btn_confirm_exit.clicked.connect(self.controller.confirm_gate_out)

        self._shortcut_space.activated.connect(self.capture_and_recognize)
        self._shortcut_enter.activated.connect(self._on_enter_shortcut)

    # --------------------------------------------------------------------------
    # QUẢN LÝ CAMERA
    # --------------------------------------------------------------------------
    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen" and not self._camera.isRunning():
            self.start_camera()

    def hideEvent(self, event: Any) -> None:
        self.stop_camera()
        super().hideEvent(event)

    def start_camera(self) -> None:
        self._camera.start_camera()

    def stop_camera(self) -> None:
        self._camera.stop_camera()

    def _toggle_camera(self) -> None:
        if self._camera.isRunning():
            self.stop_camera()
        else:
            self.start_camera()

    def _on_camera_started(self, _idx: int) -> None:
        self.btn_toggle_cam.setText("Tắt Camera")
        set_button_variant(self.btn_toggle_cam, "danger", "sm")

    def _on_camera_stopped(self) -> None:
        self.btn_toggle_cam.setText("Bật Camera")
        set_button_variant(self.btn_toggle_cam, "teal", "sm")
        if not self.lbl_video.pixmap().isNull():
            self.lbl_video.setText(self._CAMERA_HINT)

    def _on_camera_error(self, message: str) -> None:
        self.lbl_video.setText(message)
        self._on_camera_stopped()

    def _on_camera_frame(self, qimg: QImage, _frame_bgr: Any) -> None:
        show_camera_frame(self.lbl_video, qimg)

    # --------------------------------------------------------------------------
    # CHỤP & NHẬN DIỆN AI CỔNG RA
    # --------------------------------------------------------------------------
    def capture_and_recognize(self) -> None:
        if not self.btn_capture_ocr.isEnabled():
            return
        if self._ocr_worker is not None and self._ocr_worker.isRunning():
            return
        frame = self._camera.capture_snapshot() if not self.lbl_video.pixmap().isNull() else None
        if frame is None:
            ToastNotification.show_toast(
                self,
                "Chưa có hình ảnh từ camera. Hãy bật camera rồi nhận diện biển số.",
                variant="warning",
                from_top=True,
            )
            return
        self._run_ocr_on_frame(frame)

    def _run_ocr_on_frame(self, frame_bgr: np.ndarray) -> None:
        ToastNotification.dismiss_top(self)
        self.btn_capture_ocr.setEnabled(False)
        self.btn_capture_ocr.setText("Đang nhận diện…")
        self._clear_recognition()
        self._captured_bgr = frame_bgr

        self._ocr_worker = PlateRecognitionWorker(frame_bgr, recognizer=self._recognizer, parent=self)
        self._ocr_worker.recognition_finished.connect(self._on_ocr_finished)
        self._ocr_worker.start()

    def _on_ocr_finished(self, result: Dict[str, Any]) -> None:
        try:
            plate = normalize_plate(str(result.get("bien_so") or ""))
            if not result.get("success") or not plate:
                self._captured_bgr = None
                ToastNotification.show_toast(
                    self, "Không đọc được biển số. Hãy thử nhận diện lại.", variant="danger", from_top=True,
                )
                return

            crop = result.get("plate_crop_qimage")
            if isinstance(crop, QImage):
                show_plate_crop(self.lbl_plate_crop, crop)
            conf_pct = round(float(result.get("confidence") or 0) * 100)
            elapsed_ms = int(result.get("elapsed_ms") or 0)
            self.badge_confidence.setText(f"{conf_pct}% · {elapsed_ms} ms")
            self.badge_confidence.show()
            self.lbl_plate.setText(plate)
            if self.controller.lookup_plate(plate):
                ToastNotification.show_toast(
                    self, f"Nhận diện thành công biển số {plate}.", variant="success", from_top=True,
                )
        finally:
            self.btn_capture_ocr.setText(self._CAPTURE_TEXT)
            self.btn_capture_ocr.setEnabled(True)

    # --------------------------------------------------------------------------
    # ĐỐI CHIẾU & TÍNH PHÍ CỔNG RA
    # --------------------------------------------------------------------------
    def _apply_error_state(self, err_msg: str) -> None:
        self._out_data = None
        self.btn_confirm_exit.setEnabled(False)
        self.details.hide()
        self._update_payment_qr()
        self._set_status("KHÔNG THỂ ĐỐI CHIẾU LƯỢT GỬI", "blocked", err_msg)
        ToastNotification.show_toast(self, err_msg, variant="danger", from_top=True)

    def _set_status(self, title: str, state: str, description: str = "") -> None:
        self.lbl_status_title.setText(title)
        self.lbl_status_desc.setText(description)
        self.lbl_status_desc.setVisible(bool(description))
        set_gate_result_style(self.banner_frame, self.lbl_status_title, state)

    def apply_out_check_data(self, data: Dict[str, Any]) -> None:
        self._out_data = dict(data)
        loai_khach = str(data.get("loai_khach") or "vang_lai")
        so_tien = float(data.get("so_tien_phai_thu") or 0)
        self.badge_barrier.setText("ĐANG ĐÓNG")
        self.badge_barrier.set_variant("neutral")

        img_in = QPixmap()
        if data.get("anh_cong_vao_base64"):
            try:
                img_in.loadFromData(base64.b64decode(data["anh_cong_vao_base64"], validate=True))
            except (TypeError, ValueError):
                pass

        vtype_txt = {VehicleTypes.O_TO.value: "Ô tô", VehicleTypes.XE_MAY.value: "Xe máy"}.get(
            data.get("ma_loai_xe"), "—"
        )
        slot_txt = str(data.get("ten_vi_tri") or data.get("ma_vi_tri") or "")
        zone_txt = str(data.get("ten_khu_vuc") or data.get("ma_khu_vuc") or "")
        self.lbl_slot_info.setText(f"{slot_txt} · {zone_txt}".strip(" ·") or "-")
        time_in = str(data.get("thoi_gian_vao") or "—")
        try:
            time_in = datetime.fromisoformat(time_in).strftime("%H:%M:%S %d-%m-%Y")
        except ValueError:
            pass
        self.lbl_time_in.setText(time_in)
        self.lbl_duration.setText(str(data.get("thoi_luong_text") or "-"))
        self.lbl_vehicle_type.setText(vtype_txt)
        amount_text = f"{so_tien:,.2f}".rstrip("0").rstrip(".")
        self.lbl_fee_amount.setText(f"{amount_text} VNĐ")
        self.info_form.setRowVisible(self.lbl_owner_info, loai_khach == "cu_dan")

        if loai_khach == "cu_dan":
            owner = data.get("chu_xe") or {}
            self.lbl_owner_info.setText(f"{owner.get('ho_ten', '-')} · Căn hộ {owner.get('ma_can_ho', '-')}")
            self._set_status("XE CƯ DÂN", "registered")
            self.lbl_fee_formula.hide()
            self.pay_box.hide()
            self.btn_confirm_exit.setText("MỞ CỔNG CHO RA")
        else:
            self._set_status("KHÁCH VÃNG LAI", "visitor")
            formula = str(data.get("cong_thuc_text") or "")
            self.lbl_fee_formula.setText(formula)
            self.lbl_fee_formula.setVisible(bool(formula))
            self.pay_box.show()
            self.btn_confirm_exit.setText("XÁC NHẬN THU PHÍ VÀ MỞ CỔNG")

        self._update_payment_qr()
        self.details.show()
        self.details.layout().activate()
        for label, image, placeholder in (
            (self.lbl_img_in, img_in, "Chưa có ảnh vào"),
            (self.lbl_img_out, QPixmap.fromImage(bgr_to_qimage(self._captured_bgr)), "Chưa có ảnh ra"),
        ):
            if image.isNull():
                label.setText(placeholder)
            else:
                label.setPixmap(image.scaled(
                    label.contentsRect().size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                ))

        self.btn_confirm_exit.setEnabled(True)

    def _update_payment_qr(self) -> None:
        data = self._out_data or {}
        self.lbl_payment_qr.clear()
        if not self.rad_qr.isChecked() or data.get("loai_khach") != "vang_lai":
            self.lbl_payment_qr.hide()
            return

        pixmap = QPixmap()
        encoded = data.get("qr_image_base64")
        if encoded:
            try:
                pixmap.loadFromData(base64.b64decode(encoded, validate=True))
            except (TypeError, ValueError):
                pass
        if pixmap.isNull():
            self.lbl_payment_qr.setText("Chưa có mã QR cho lượt gửi này.")
        else:
            self.lbl_payment_qr.setPixmap(pixmap.scaled(168, 168, Qt.AspectRatioMode.KeepAspectRatio))
        self.lbl_payment_qr.show()
        self._reveal_payment_qr()

    def _reveal_payment_qr(self) -> None:
        if self.lbl_payment_qr.isVisible():
            self._details_scroll.ensureWidgetVisible(self.lbl_payment_qr, 0, 8)

    def _on_enter_shortcut(self) -> None:
        if self.btn_confirm_exit.isEnabled():
            self.confirm_gate_out()

    def confirm_gate_out(self) -> None:
        return self.controller.confirm_gate_out()

    def _reset_after_exit(self) -> None:
        self._clear_recognition()
        self.btn_capture_ocr.setEnabled(True)

    def _clear_recognition(self) -> None:
        self._out_data = None
        self._captured_bgr = None
        self.lbl_plate.setText("—")
        self.lbl_plate_crop.setFixedSize(PLATE_PREVIEW_SIZE)
        self.lbl_plate_crop.setText("Ảnh biển số")
        self.badge_confidence.hide()
        self.details.hide()
        self._details_scroll.verticalScrollBar().setValue(0)
        self.rad_cash.setChecked(True)
        self._update_payment_qr()
        self.lbl_img_in.setText("Chưa có ảnh vào")
        self.lbl_img_out.setText("Chưa có ảnh ra")
        self.badge_barrier.setText("ĐANG ĐÓNG")
        self.badge_barrier.set_variant("neutral")
        self._set_status("CHỜ NHẬN DIỆN BIỂN SỐ", "waiting")
        self.btn_confirm_exit.setText("MỞ CỔNG CHO RA")
        self.btn_confirm_exit.setEnabled(False)
