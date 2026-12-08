"""Danh sách ca theo ngày dùng chung trong hồ sơ nhân viên và lịch trực."""

from datetime import datetime, time

from PySide6.QtCore import QDate, QDateTime, QLocale, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QTextCharFormat
from PySide6.QtWidgets import QCalendarWidget, QHBoxLayout, QLabel, QPushButton, QTableWidgetItem, QVBoxLayout, QWidget

from modules.gate_ai_ocr.client.views.shift_table import ShiftTable
from modules.monitoring_notify_stats.client.theme.components import set_button_variant


_STATUSES = {
    "da_xep": "Đã xếp",
    "dang_mo": "Đang trực",
    "chua_chot": "Chưa chốt",
    "da_dong": "Đã chốt",
    "vang_mat": "Chưa vào ca",
}


def shift_datetime(value):
    return datetime.fromisoformat(str(value)) if value else None


def _today():
    return QDateTime.currentDateTimeUtc().toOffsetFromUtc(7 * 60 * 60).date()


def _on_day(shift, day):
    starts = shift_datetime(shift["gio_bat_dau"])
    ends = shift_datetime(shift.get("gio_ket_thuc"))
    return starts.date() <= day and (
        starts.date() == day or bool(ends and datetime.combine(day, time.min) < ends)
    )


class _WorkCalendarWidget(QCalendarWidget):
    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        metrics = self.fontMetrics()
        locale = self.locale()
        longest = max(metrics.horizontalAdvance(locale.standaloneDayName(day, QLocale.FormatType.ShortFormat))
                      for day in range(1, 8))
        # Reserve room for both the text and the item delegate's side margins in every column.
        size.setWidth(max(size.width(), 7 * (longest + 12) + 2))
        return size


class StaffScheduleCalendar(QWidget):
    month_changed = Signal()
    day_changed = Signal(QDate)
    shift_selected = Signal(dict)

    def __init__(self, parent=None, *, show_day_header=True):
        super().__init__(parent)
        self._items = []
        self._day_items = []
        self._marked_dates = []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.calendar = _WorkCalendarWidget()
        self.calendar.setLocale(QLocale("vi_VN"))
        self.calendar.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        self.calendar.setHorizontalHeaderFormat(QCalendarWidget.HorizontalHeaderFormat.ShortDayNames)
        self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.calendar.setGridVisible(True)
        self.calendar.setSelectedDate(_today())
        self.calendar.setStyleSheet("""
            QCalendarWidget QWidget#qt_calendar_navigationbar {
                background: #D8E4DF; min-height: 32px;
            }
            QCalendarWidget QToolButton { color: #24392F; }
            QCalendarWidget QSpinBox#qt_calendar_yearedit {
                min-height: 0; padding: 0 4px; border: 1px solid #778FA2; border-radius: 4px;
            }
            QCalendarWidget QAbstractItemView {
                selection-background-color: #1F6F54; selection-color: white;
            }
            QCalendarWidget QAbstractItemView::item { padding: 0; border: none; }
        """)
        self.calendar.currentPageChanged.connect(self._on_month)
        self.calendar.selectionChanged.connect(self._on_day)
        layout.addWidget(self.calendar)

        right = QVBoxLayout()
        self.day_label = QLabel() if show_day_header else None
        self.btn_today = QPushButton("Hôm nay", self)
        set_button_variant(self.btn_today, "default", "sm")
        self.btn_today.clicked.connect(self._show_today)
        if self.day_label is not None:
            day_header = QHBoxLayout()
            day_header.addWidget(self.day_label, 1)
            day_header.addWidget(self.btn_today)
            right.addLayout(day_header)
        self.table = ShiftTable(["Nhân viên", "Giờ làm việc", "Số điện thoại", "Trạng thái"])
        self.table.itemSelectionChanged.connect(self._on_shift)
        right.addWidget(self.table)
        layout.addLayout(right, 1)
        self._render_day()

    def month(self):
        return f"{self.calendar.yearShown():04d}-{self.calendar.monthShown():02d}"

    def _show_today(self):
        self.calendar.setSelectedDate(_today())

    def set_shifts(self, items):
        self._items = items
        for date in self._marked_dates:
            self.calendar.setDateTextFormat(date, QTextCharFormat())
        self._marked_dates.clear()
        first = QDate(self.calendar.yearShown(), self.calendar.monthShown(), 1)
        marker = QTextCharFormat()
        marker.setBackground(QColor("#D7ECE3"))
        for offset in range(first.daysInMonth()):
            date = first.addDays(offset)
            if any(_on_day(shift, date.toPython()) for shift in items):
                self.calendar.setDateTextFormat(date, marker)
                self._marked_dates.append(date)
        self._render_day()

    def _on_month(self, year, month):
        first = QDate(year, month, 1)
        selected = self.calendar.selectedDate()
        if selected.year() != year or selected.month() != month:
            with QSignalBlocker(self.calendar):
                self.calendar.setSelectedDate(first)
        self._on_day()
        self.month_changed.emit()

    def _on_day(self):
        self._render_day()
        self.day_changed.emit(self.calendar.selectedDate())

    def _render_day(self):
        date = self.calendar.selectedDate()
        self._day_items = [item for item in self._items if _on_day(item, date.toPython())]
        title = f"Ngày {date.toString('dd/MM/yyyy')}"
        day_summary = title if self._day_items else f"{title} · Chưa có ca làm việc"
        if self.day_label is not None:
            self.day_label.setText(day_summary)
        else:
            self.table.setAccessibleDescription(day_summary)
        with QSignalBlocker(self.table):
            self.table.clearSelection()
            self.table.setRowCount(len(self._day_items))
            for row, item in enumerate(self._day_items):
                start = shift_datetime(item["gio_bat_dau"])
                end = shift_datetime(item.get("gio_ket_thuc"))
                end_text = end.strftime("%H:%M") if end else "—"
                if end and end.date() != start.date():
                    end_text = end.strftime("%H:%M %d/%m")
                for col, value in enumerate((
                    item.get("ho_ten") or "—", f"{start:%H:%M} – {end_text}",
                    item.get("so_dien_thoai") or "—", _STATUSES.get(item.get("trang_thai_ca"), "—"),
                )):
                    self.table.setItem(row, col, QTableWidgetItem(value))
        self.table.fit_columns()

    def _on_shift(self):
        row = self.table.currentRow()
        if 0 <= row < len(self._day_items) and self.table.selectedItems():
            self.shift_selected.emit(self._day_items[row])
