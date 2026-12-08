"""Màn hình 2.2 Kiểm soát Cổng Vào Ticketless bằng Live Webcam & AI Nhận diện biển số (Thành viên 5: Ny)."""

import base64
import os
from typing import Any, Dict, List, Optional

import numpy as np
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from modules.gate_ai_ocr.client.ai.camera_worker import CameraWorker
from modules.gate_ai_ocr.client.ai.plate_recognizer import PlateRecognitionWorker, PlateRecognizer
from modules.gate_ai_ocr.client.views.gate_preview import PLATE_PREVIEW_SIZE, show_camera_frame, show_plate_crop
from modules.gate_ai_ocr.client.views.gate_theme import GatePage, set_gate_result_style
from modules.gate_ai_ocr.client.controllers.gate_in import GateInController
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


class GateInView(GatePage):
    """Màn hình 2.2.1–2.2.3.2 (Workflow 03): Kiểm soát Cổng Vào Ticketless."""

    gate_entry_completed = Signal(dict)
    _CAPTURE_TEXT = "Nhận diện biển số"
    _CAMERA_HINT = "Bấm «Bật Camera» để xem hình ảnh."

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        recognizer: Optional[PlateRecognizer] = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = GateInController(self, socket_client)
        self._recognizer = recognizer or PlateRecognizer()
        self._camera = CameraWorker(camera_index=0, parent=self)
        self._ocr_worker: Optional[PlateRecognitionWorker] = None

        self._captured_bgr: Optional[np.ndarray] = None
        self._check_data: Optional[Dict[str, Any]] = None
        self._available_car_slots: List[Dict[str, Any]] = []
        self._available_moto_zones: List[Dict[str, Any]] = []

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

        # Kết quả nhận diện biển số
        ocr_box = QFrame()
        ocr_box.setObjectName("GateRecognition")
        ocr_lay = QHBoxLayout(ocr_box)
        ocr_lay.setContentsMargins(12, 10, 12, 10)
        ocr_lay.setSpacing(12)

        self.lbl_plate_crop = QLabel("Ảnh biển số")
        self.lbl_plate_crop.setObjectName("GatePhoto")
        self.lbl_plate_crop.setAccessibleName("Ảnh biển số")
        self.lbl_plate_crop.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_plate_crop.setFixedSize(PLATE_PREVIEW_SIZE)
        ocr_lay.addWidget(self.lbl_plate_crop)

        self.lbl_plate = QLabel("—")
        self.lbl_plate.setObjectName("GatePlate")
        self.lbl_plate.setAccessibleName("Biển số nhận diện")
        self.lbl_plate.setTextFormat(Qt.TextFormat.PlainText)
        self.lbl_plate.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ocr_lay.addWidget(self.lbl_plate, 1)

        self.badge_confidence = StatusBadge("", "success")
        self.badge_confidence.hide()
        ocr_lay.addWidget(self.badge_confidence)

        left_card.body_layout.addWidget(ocr_box)
        body.addWidget(left_card, 55)

        # ---------------- CỘT PHẢI: PHÂN LOẠI & MỞ CỔNG (2.2.2 - 2.2.3.2) ----------------
        right_card = emerald_card("Phân loại & thông tin xe", vehicle_icon())

        self.banner_frame = QFrame()
        self.banner_frame.setObjectName("GateResult")
        banner_lay = QVBoxLayout(self.banner_frame)
        banner_lay.setContentsMargins(14, 10, 14, 10)
        banner_lay.setSpacing(3)
        self.lbl_branch_title = QLabel("CHỜ NHẬN DIỆN BIỂN SỐ")
        self.lbl_branch_title.setObjectName("GateResultTitle")
        self.lbl_branch_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_branch_title.setWordWrap(True)
        self.lbl_branch_desc = QLabel()
        self.lbl_branch_desc.setObjectName("GateResultDescription")
        self.lbl_branch_desc.setWordWrap(True)
        self.lbl_branch_desc.hide()
        banner_lay.addWidget(self.lbl_branch_title)
        banner_lay.addWidget(self.lbl_branch_desc)
        right_card.body_layout.addWidget(self.banner_frame)

        # Stacked detail panel: 0=Waiting, 1=Resident (2.2.3.1), 2=Visitor (2.2.3.2)
        self.detail_stack = QStackedWidget()

        # Page 0: Waiting
        self.detail_stack.addWidget(QWidget())

        # Page 1: Resident (2.2.3.1)
        res_page = QWidget()
        res_layout = QVBoxLayout(res_page)
        res_layout.setContentsMargins(0, 0, 0, 0)
        res_layout.setSpacing(10)
        self.lbl_res_photo = QLabel("Chưa có ảnh xe đã đăng ký")
        self.lbl_res_photo.setObjectName("GatePhoto")
        self.lbl_res_photo.setAccessibleName("Ảnh xe đã đăng ký")
        self.lbl_res_photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_res_photo.setFixedSize(260, 160)
        res_layout.addWidget(self.lbl_res_photo, alignment=Qt.AlignmentFlag.AlignHCenter)

        owner_title = QLabel("Thông tin cư dân")
        owner_title.setProperty("class", "GateSectionTitle")
        res_layout.addWidget(owner_title)
        owner_form = QFormLayout()
        owner_form.setSpacing(7)
        self._res_owner_fields: Dict[str, QLabel] = {}
        for key, label in (
            ("ho_ten", "Chủ xe:"),
            ("ma_can_ho", "Căn hộ:"),
            ("so_dien_thoai", "Số điện thoại:"),
        ):
            value = QLabel("—")
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setWordWrap(True)
            self._res_owner_fields[key] = value
            owner_form.addRow(label, value)
        res_layout.addLayout(owner_form)

        vehicle_title = QLabel("Thông tin xe")
        vehicle_title.setProperty("class", "GateSectionTitle")
        res_layout.addWidget(vehicle_title)
        vehicle_form = QFormLayout()
        vehicle_form.setSpacing(7)
        self._res_vehicle_fields: Dict[str, QLabel] = {}
        for key, label in (
            ("bien_so_xe", "Biển số:"),
            ("ma_loai_xe", "Loại xe:"),
            ("ten_hang_dong_xe", "Hãng xe:"),
            ("mau_xe", "Màu xe:"),
            ("ten_vi_tri_co_dinh", "Vị trí cố định:"),
            ("ten_khu_vuc", "Khu vực:"),
        ):
            value = QLabel("—")
            value.setTextFormat(Qt.TextFormat.PlainText)
            value.setWordWrap(True)
            self._res_vehicle_fields[key] = value
            vehicle_form.addRow(label, value)
        res_layout.addLayout(vehicle_form)
        res_layout.addStretch(1)
        self.detail_stack.addWidget(res_page)

        # Page 2: Visitor Ticketless (2.2.3.2)
        vis_page = QWidget()
        vis_form = QFormLayout(vis_page)
        vis_form.setSpacing(10)
        self.cbo_vis_type = QComboBox()
        self.cbo_vis_type.addItem("Ô tô (O_TO)", VehicleTypes.O_TO.value)
        self.cbo_vis_type.addItem("Xe máy (XE_MAY)", VehicleTypes.XE_MAY.value)
        self.cbo_vis_assign = QComboBox()
        self.lbl_vis_ticketless = QLabel("Định danh trực tiếp bằng biển số")
        self.lbl_vis_ticketless.setWordWrap(True)
        vis_form.addRow("Loại phương tiện:", self.cbo_vis_type)
        vis_form.addRow("Gán ô đỗ / khu vực:", self.cbo_vis_assign)
        vis_form.addRow("Hình thức:", self.lbl_vis_ticketless)
        self.detail_stack.addWidget(vis_page)

        right_card.body_layout.addWidget(self.detail_stack, 1)

        # Trạng thái Barie & Nút mở cổng
        barie_box = QFrame()
        barie_box.setObjectName("GateBarrier")
        barie_lay = QHBoxLayout(barie_box)
        barie_lay.setContentsMargins(12, 10, 12, 10)
        lbl_b_title = QLabel("Trạng thái barie cổng vào")
        lbl_b_title.setProperty("class", "GateSectionTitle")
        self.badge_barrier = StatusBadge("ĐANG ĐÓNG", "neutral")
        barie_lay.addWidget(lbl_b_title)
        barie_lay.addStretch(1)
        barie_lay.addWidget(self.badge_barrier)
        right_card.body_layout.addWidget(barie_box)

        self.btn_open_gate = QPushButton("MỞ CỔNG CHO VÀO")
        self.btn_open_gate.setObjectName("GateOpen")
        self.btn_open_gate.setEnabled(False)
        set_button_variant(self.btn_open_gate, "warning", "lg")
        right_card.body_layout.addWidget(self.btn_open_gate)

        body.addWidget(right_card, 45)
        root.addLayout(body, 1)

        # Phím tắt Space (chụp) và Enter (mở cổng)
        self._shortcut_space = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self._shortcut_space.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self._shortcut_enter = QShortcut(QKeySequence(Qt.Key.Key_Return), self)
        self._shortcut_enter.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)

    def _bind_signals(self) -> None:
        self._camera.frame_ready.connect(self._on_camera_frame)
        self._camera.camera_error.connect(self._on_camera_error)
        self._camera.camera_started.connect(self._on_camera_started)
        self._camera.camera_stopped.connect(self._on_camera_stopped)

        self.btn_toggle_cam.clicked.connect(self._toggle_camera)
        self.btn_capture_ocr.clicked.connect(self.capture_and_recognize)
        self.btn_open_gate.clicked.connect(self.controller.confirm_gate_in)
        self.cbo_vis_type.currentIndexChanged.connect(self._populate_visitor_targets)

        self._shortcut_space.activated.connect(self.capture_and_recognize)
        self._shortcut_enter.activated.connect(self._on_enter_shortcut)

    # --------------------------------------------------------------------------
    # QUẢN LÝ VÒNG ĐỜI CAMERA (TRÁNH XUNG ĐỘT CAMERA GIỮA CỔNG VÀO / CỔNG RA)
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
    # CHỤP FRAME & CHẠY AI OCR BẤT ĐỒNG BỘ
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
                    self, "Không đọc được biển số. Hãy thử nhận diện lại.", variant="warning",
                )
                return

            crop_qimg = result.get("plate_crop_qimage")
            if isinstance(crop_qimg, QImage):
                show_plate_crop(self.lbl_plate_crop, crop_qimg)

            conf_pct = round(float(result.get("confidence") or 0.0) * 100)
            elapsed_ms = int(result.get("elapsed_ms") or 0)
            self.badge_confidence.setText(f"{conf_pct}% · {elapsed_ms} ms")
            self.badge_confidence.show()
            self.lbl_plate.setText(plate)
            if self.controller.lookup_plate(plate, detected_type=str(result.get("loai_xe") or "")):
                ToastNotification.show_toast(
                    self, f"Nhận diện thành công biển số {plate}.", variant="success", from_top=True,
                )
        finally:
            self.btn_capture_ocr.setText(self._CAPTURE_TEXT)
            self.btn_capture_ocr.setEnabled(True)

    # --------------------------------------------------------------------------
    # ĐỐI CHIẾU SERVER & XÁC NHẬN MỞ CỔNG VÀO
    # --------------------------------------------------------------------------
    def _show_branch(self, state: str, title: str, description: str = "") -> None:
        self.lbl_branch_title.setText(title)
        left = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        self.lbl_branch_title.setAlignment(left if state == "blocked" else Qt.AlignmentFlag.AlignCenter)
        self.lbl_branch_desc.setText(description)
        self.lbl_branch_desc.setVisible(bool(description))
        set_gate_result_style(self.banner_frame, self.lbl_branch_title, state)

    def _apply_error_state(self, error_msg: str) -> None:
        self._check_data = None
        self.btn_open_gate.setEnabled(False)
        self.detail_stack.setCurrentIndex(0)
        self._show_branch("blocked", "CẢNH BÁO KHÔNG CHO VÀO BÃI", error_msg)
        ToastNotification.show_toast(self, error_msg, variant="danger", duration_ms=4500)

    def apply_check_result(self, data: Dict[str, Any]) -> None:
        """Hiển thị kết quả phân nhánh Cư dân (2.2.3.1) hoặc Vãng lai (2.2.3.2)."""
        self._check_data = dict(data)
        branch = str(data.get("phan_nhanh") or data.get("loai_khach") or "vang_lai")
        self.badge_barrier.setText("ĐANG ĐÓNG")
        self.badge_barrier.set_variant("neutral")

        if branch == "cu_dan":
            blocked = data.get("ly_do_chan_vao") or ""
            if blocked:
                self._show_branch("blocked", "CẢNH BÁO KHÔNG CHO VÀO BÃI", blocked)
            else:
                self._show_branch("registered", "XE ĐÃ ĐĂNG KÝ CỦA CƯ DÂN")
            self._show_resident_vehicle(data)

            self.detail_stack.setCurrentIndex(1)
            self.btn_open_gate.setEnabled(not blocked)
        else:
            self._show_branch("visitor", "Khách vãng lai")

            self._available_car_slots = list(data.get("available_car_slots") or [])
            self._available_moto_zones = list(data.get("available_moto_zones") or [])

            vtype = str(data.get("ma_loai_xe") or VehicleTypes.O_TO.value)
            self.cbo_vis_type.blockSignals(True)
            idx = self.cbo_vis_type.findData(vtype)
            self.cbo_vis_type.setCurrentIndex(idx if idx >= 0 else 0)
            self.cbo_vis_type.blockSignals(False)
            self._populate_visitor_targets()

            self.detail_stack.setCurrentIndex(2)
            self.btn_open_gate.setEnabled(self.cbo_vis_assign.count() > 0)

    def _show_resident_vehicle(self, data: Dict[str, Any]) -> None:
        values = dict(data)
        values["ma_loai_xe"] = {VehicleTypes.O_TO.value: "Ô tô", VehicleTypes.XE_MAY.value: "Xe máy"}.get(
            data.get("ma_loai_xe")
        )
        values["ten_vi_tri_co_dinh"] = data.get("ten_vi_tri_co_dinh") or data.get("ma_vi_tri_co_dinh")
        values["ten_khu_vuc"] = data.get("ten_khu_vuc") or data.get("ma_khu_vuc")
        for key, label in self._res_vehicle_fields.items():
            label.setText(str(values.get(key) or "—"))

        owner = dict(data.get("chu_xe") or {})
        if owner.get("ma_can_ho") and owner.get("toa_nha"):
            owner["ma_can_ho"] = f"{owner['ma_can_ho']} (Tòa {owner['toa_nha']})"
        for key, label in self._res_owner_fields.items():
            label.setText(str(owner.get(key) or "—"))

        self.lbl_res_photo.setText("Chưa có ảnh xe đã đăng ký")
        encoded = data.get("anh_xe_base64")
        if encoded:
            try:
                raw = base64.b64decode(encoded, validate=True)
            except (TypeError, ValueError):
                return
            pixmap = QPixmap()
            if pixmap.loadFromData(raw):
                self.lbl_res_photo.setPixmap(pixmap.scaled(
                    self.lbl_res_photo.contentsRect().size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                ))

    def _populate_visitor_targets(self) -> None:
        vtype = str(self.cbo_vis_type.currentData() or VehicleTypes.O_TO.value)
        self.cbo_vis_assign.clear()
        if vtype == VehicleTypes.O_TO.value:
            for slot in self._available_car_slots:
                code = str(slot.get("ma_vi_tri") or "")
                label = f"{code} — {slot.get('ten_khu_vuc', slot.get('ma_khu_vuc', ''))}"
                self.cbo_vis_assign.addItem(label, {"ma_vi_tri": code, "ma_khu_vuc": slot.get("ma_khu_vuc")})
        else:
            for zone in self._available_moto_zones:
                code = str(zone.get("ma_khu_vuc") or "")
                free = int(zone.get("so_cho_trong") or 0)
                label = f"{zone.get('ten_khu_vuc', code)} (Còn {free} chỗ)"
                self.cbo_vis_assign.addItem(label, {"ma_vi_tri": None, "ma_khu_vuc": code})

        if self._check_data and self._check_data.get("phan_nhanh") == "vang_lai":
            self.btn_open_gate.setEnabled(self.cbo_vis_assign.count() > 0)

    def _on_enter_shortcut(self) -> None:
        if self.btn_open_gate.isEnabled():
            self.confirm_gate_in()

    def confirm_gate_in(self) -> None:
        return self.controller.confirm_gate_in()

    def _reset_after_entry(self) -> None:
        self._clear_recognition()
        self.btn_capture_ocr.setEnabled(True)

    def _clear_recognition(self) -> None:
        self._check_data = None
        self._captured_bgr = None
        self.lbl_plate.setText("—")
        self.lbl_plate_crop.setFixedSize(PLATE_PREVIEW_SIZE)
        self.lbl_plate_crop.setText("Ảnh biển số")
        self.badge_confidence.clear()
        self.badge_confidence.hide()
        self.badge_barrier.setText("ĐANG ĐÓNG")
        self.badge_barrier.set_variant("neutral")
        self.detail_stack.setCurrentIndex(0)
        self._show_branch("waiting", "CHỜ NHẬN DIỆN BIỂN SỐ")
        self.btn_open_gate.setEnabled(False)
