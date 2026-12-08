"""Xếp ca cho nhân viên đã chọn trong hồ sơ nhân sự."""

from pathlib import Path

from PySide6.QtCore import QDate, QSignalBlocker, QTime, Qt, Slot
from PySide6.QtGui import QColor, QTextCharFormat
from PySide6.QtWidgets import QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QMessageBox, QPushButton, QTimeEdit, QVBoxLayout

from modules.core_network.shared.protocol import Actions, PushEvents
from modules.gate_ai_ocr.client.views.shift_calendar import StaffScheduleCalendar, shift_datetime
from modules.monitoring_notify_stats.client.theme.components import ToastNotification, set_button_variant
from modules.monitoring_notify_stats.client.theme.resident_media import calendar_icon
from modules.monitoring_notify_stats.client.theme.role_shell import apply_resident_emerald_stylesheet, emerald_card


PERSONNEL_THEME = Path(__file__).with_name("personnel.qss")


class StaffScheduleDialog(QDialog):
    def __init__(self, staff, socket_client, parent=None, *, read_only=False):
        super().__init__(parent)
        self.staff_id = staff["ma_nhan_vien"]
        self.socket_client = socket_client
        self.read_only = read_only
        self.schedule_id = None
        self.setWindowTitle(f"Lịch làm việc · {staff['ho_ten']}")
        self.setObjectName("PersonnelSchedule")
        self.setWindowIcon(calendar_icon())
        apply_resident_emerald_stylesheet(self, PERSONNEL_THEME)
        self.resize(920, 490 if read_only else 545)
        layout = QVBoxLayout(self)
        self.schedule = StaffScheduleCalendar()
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)
        schedule_card = emerald_card("Lịch làm việc", calendar_icon())
        self.schedule.day_label.setWordWrap(True)
        schedule_card.add_header_widget(self.schedule.day_label)
        schedule_card.add_header_widget(self.schedule.btn_today)
        self.schedule.table.setStyleSheet("")
        weekend = QTextCharFormat()
        weekend.setForeground(QColor("#805619"))
        for day in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
            self.schedule.calendar.setWeekdayTextFormat(day, weekend)
        schedule_card.body_layout.addWidget(self.schedule, 1)
        layout.addWidget(schedule_card, 1)
        self.schedule.month_changed.connect(self._refresh)
        if not self.read_only:
            self._build_controls(layout)
        buttons = QDialogButtonBox()
        close = buttons.addButton("Đóng", QDialogButtonBox.ButtonRole.RejectRole)
        set_button_variant(close, "default", "sm")
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        if self.socket_client is not None:
            self.socket_client.push_received.connect(self._on_server_push)
        self._refresh()

    def _build_controls(self, layout):
        self.schedule.day_changed.connect(self._new_shift)
        self.schedule.shift_selected.connect(self._select_shift)

        date = self.schedule.calendar.selectedDate()
        self.first_day = QDateEdit(date)
        self.last_day = QDateEdit(date)
        self.start_time = QTimeEdit(QTime(6, 0))
        self.end_time = QTimeEdit(QTime(18, 0))
        self.end_time.setToolTip("Giờ kết thúc sớm hơn giờ bắt đầu được tính sang ngày hôm sau.")
        for field in (self.first_day, self.last_day):
            field.setDisplayFormat("dd/MM/yyyy")
            field.setCalendarPopup(True)
        for field in (self.start_time, self.end_time):
            field.setDisplayFormat("HH:mm")
        form = QFormLayout()
        form.addRow("Từ ngày", self.first_day)
        form.addRow("Đến ngày (lặp mỗi ngày)", self.last_day)
        form.addRow("Giờ bắt đầu", self.start_time)
        form.addRow("Giờ kết thúc", self.end_time)
        layout.addLayout(form)

        actions = QHBoxLayout()
        self.new_button = QPushButton("Ca mới")
        set_button_variant(self.new_button, "default", "sm")
        self.new_button.clicked.connect(lambda: self._new_shift(self.schedule.calendar.selectedDate()))
        actions.addWidget(self.new_button)
        self.delete_button = QPushButton("Xóa ca")
        set_button_variant(self.delete_button, "danger", "sm")
        self.delete_button.clicked.connect(self._delete)
        actions.addWidget(self.delete_button)
        actions.addStretch(1)
        self.save_button = QPushButton("Tạo ca")
        set_button_variant(self.save_button, "primary")
        self.save_button.clicked.connect(self._save)
        actions.addWidget(self.save_button)
        layout.addLayout(actions)
        self.first_day.dateChanged.connect(self._first_day_changed)
        self._new_shift(date)

    @Slot(str, dict)
    def _on_server_push(self, event, payload):
        if self.isVisible() and event == PushEvents.DATA_CHANGED and "shifts" in (payload.get("topics") or []):
            self._refresh()

    def _call(self, action, **payload):
        if self.socket_client is None or not self.socket_client.is_connected():
            response = {"error": "Chưa kết nối tới máy chủ."}
        else:
            response = self.socket_client.call(action, {"ma_nhan_vien": self.staff_id, **payload})
        if not response.get("ok"):
            ToastNotification.show_toast(
                self, response.get("error") or "Không thể cập nhật lịch làm việc.", variant="danger", from_top=True,
            )
            return None
        return response.get("data") or {}

    def _refresh(self):
        result = self._call(Actions.SHIFT_LIST_SCHEDULE, thang=self.schedule.month())
        if result is None:
            return
        items = result.get("items") or []
        self.schedule.set_shifts(items)
        if self.schedule_id is not None:
            selected = next((shift for shift in items if shift.get("ma_lich_ca") == self.schedule_id), None)
            can_edit = selected is not None and selected["trang_thai_ca"] == "da_xep"
            self.save_button.setEnabled(can_edit)
            self.delete_button.setEnabled(can_edit)

    def _first_day_changed(self, date):
        if self.schedule_id or self.last_day.date() < date:
            self.last_day.setDate(date)

    def _new_shift(self, date):
        self.schedule_id = None
        self.first_day.setDate(date)
        self.last_day.setDate(date)
        self.last_day.setEnabled(True)
        self.save_button.setText("Tạo ca")
        self.save_button.setEnabled(True)
        self.delete_button.setEnabled(False)

    def _select_shift(self, shift):
        self.schedule_id = shift.get("ma_lich_ca")
        if self.schedule_id is not None:
            start = shift_datetime(shift["gio_bat_dau"])
            end = shift_datetime(shift["gio_ket_thuc"])
            date = QDate(start.year, start.month, start.day)
            self.first_day.setDate(date)
            self.last_day.setDate(date)
            self.start_time.setTime(QTime(start.hour, start.minute))
            self.end_time.setTime(QTime(end.hour, end.minute))
        can_edit = self.schedule_id is not None and shift["trang_thai_ca"] == "da_xep"
        self.last_day.setEnabled(False)
        self.save_button.setText("Lưu ca")
        self.save_button.setEnabled(can_edit)
        self.delete_button.setEnabled(can_edit)

    def _save(self):
        result = self._call(
            Actions.SHIFT_SAVE_SCHEDULE,
            ma_lich_ca=self.schedule_id,
            ngay_tu=self.first_day.date().toString("yyyy-MM-dd"),
            ngay_den=self.last_day.date().toString("yyyy-MM-dd"),
            gio_bat_dau=self.start_time.time().toString("HH:mm"),
            gio_ket_thuc=self.end_time.time().toString("HH:mm"),
        )
        if result is not None:
            self._refresh_after_change(self.first_day.date(), f"Đã lưu {result['total']} ca.")

    def _delete(self):
        if QMessageBox.question(self, "Xóa ca", "Xóa ca đang chọn?") != QMessageBox.StandardButton.Yes:
            return
        if self._call(Actions.SHIFT_DELETE_SCHEDULE, ma_lich_ca=self.schedule_id) is not None:
            self._refresh_after_change(self.schedule.calendar.selectedDate(), "Đã xóa ca.")

    def _refresh_after_change(self, date, message):
        with QSignalBlocker(self.schedule.calendar):
            self.schedule.calendar.setSelectedDate(date)
            self.schedule.calendar.setCurrentPage(date.year(), date.month())
        self._new_shift(date)
        self._refresh()
        ToastNotification.show_toast(self, message, variant="success", from_top=True)
