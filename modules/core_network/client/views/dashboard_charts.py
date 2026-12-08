"""Biểu đồ Tổng quan vẽ trực tiếp bằng QPainter (tọa độ theo pixel logic của Qt)."""

from decimal import Decimal
from functools import partial
from math import ceil, floor, log10
from typing import NamedTuple

from PySide6.QtCore import QDate, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget


PARKING_STATES = (
    ("occupied", "Đang gửi", "#91B7F0"),
    ("free", "Trống", "#6DD5AE"),
    ("assigned", "Đã phân chỗ", "#F3BF66"),
    ("stopped", "Ngừng dùng", "#E99098"),
)
_EMERALD_BARS = ("#1F6F54", "#89B7A4")
_GOLD_BARS = ("#9A681F", "#D9B061")
REVENUE_PERIOD_NAMES = {"hour": ("Hôm nay", "Hôm qua"), "day": ("Tháng này", "Tháng trước"),
                        "month": ("Năm nay", "Năm trước")}
_TRACK = "#E7EEE7"
_TEXT = "#19392E"
_MUTED = "#49665A"
_GRID = "#E4ECE5"
_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
_CENTER = Qt.AlignmentFlag.AlignCenter


def amount_text(value):
    whole, fraction = f"{value:,.2f}".split(".")
    fraction = fraction.rstrip("0")
    return whole.replace(",", ".") + (f",{fraction}" if fraction else "") + " đ"


def _font(painter, size, bold=False):
    font = QFont(painter.font())
    font.setPixelSize(size)
    font.setBold(bold)
    return font


def _label(painter, rect, text, *, size=12, color=_TEXT, align=_LEFT, bold=False):
    painter.setFont(_font(painter, size, bold))
    painter.setPen(QColor(color))
    if rect.width() > 0:
        label = QFontMetricsF(painter.font()).elidedText(text, Qt.TextElideMode.ElideRight, rect.width())
        painter.drawText(rect, int(align), label)


def _filled(painter, rect, color, radius=4):
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color if isinstance(color, QLinearGradient) else QColor(color))
    painter.drawRoundedRect(rect, radius, radius)


def _line_pen(color, width, style=Qt.PenStyle.SolidLine):
    return QPen(QColor(color), width, style, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)


def _nice_step(peak, integer):
    raw = peak / 4
    unit = 10 ** floor(log10(raw)) if raw > 0 else 1
    step = next(factor * unit for factor in (1, 2, 2.5, 5, 10) if factor * unit >= raw)
    return max(1, ceil(step)) if integer else step


def _revenue_curve(points: list[QPointF]) -> QPainterPath:
    path = QPainterPath(points[0])
    if len(points) == 1:
        return path

    # Cùng khoảng cách theo trục thời gian. Dùng trung bình điều hòa của hai
    # độ dốc cùng chiều và làm phẳng ở cực trị để đường cong không vượt mẫu.
    rises = [end.y() - start.y() for start, end in zip(points, points[1:])]
    tangents = [rises[0]]
    for left, right in zip(rises, rises[1:]):
        tangents.append(2 * left * right / (left + right) if left * right > 0 else 0.0)
    tangents.append(rises[-1])
    for index, (start, end) in enumerate(zip(points, points[1:])):
        offset = (end.x() - start.x()) / 3
        path.cubicTo(QPointF(start.x() + offset, start.y() + tangents[index] / 3),
                     QPointF(end.x() - offset, end.y() - tangents[index + 1] / 3), end)
    return path


class RevenuePoint(NamedTuple):
    tick: str
    time: str
    resident: float
    visitor: float


class BarPeriod(NamedTuple):
    tick: str
    time: str
    values: tuple[int | Decimal, int | Decimal]


class DashboardPlot(QWidget):
    """Bề mặt biểu đồ gốc Qt với chú giải theo vị trí chuột."""

    def __init__(self, height=242):
        super().__init__()
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(height)
        self.setMouseTracking(True)
        self._hover_regions = []
        self._hover_pos = None
        self.empty("Đang tải dữ liệu…")

    def _set_chart(self, render, description):
        self._render = render
        self._hover_regions.clear()
        self._hover_pos = None
        if self.underMouse():
            QToolTip.hideText()
        self.setAccessibleDescription(description)
        self.update()

    def empty(self, message):
        self._set_chart(
            lambda painter, bounds: _label(
                painter, bounds, message, size=14, color=_MUTED, align=_CENTER,
            ),
            message,
        )

    def paintEvent(self, event):
        self._hover_regions.clear()
        with QPainter(self) as painter:
            painter.setFont(self.font())
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            self._render(painter, QRectF(self.rect()))

    def mouseMoveEvent(self, event):
        for region, message in self._hover_regions:
            if region.contains(event.position()):
                if self._hover_pos != region.center():
                    self._hover_pos = region.center()
                    self.update()
                QToolTip.showText(event.globalPosition().toPoint(), message, self)
                return
        self._clear_hover()

    def leaveEvent(self, event):
        self._clear_hover()
        super().leaveEvent(event)

    def _clear_hover(self):
        if self._hover_pos is not None:
            self._hover_pos = None
            self.update()
            QToolTip.hideText()

    @staticmethod
    def _revenue_points(data):
        group = data["group_by"]
        day = QDate.fromString(data["start_date"], "yyyy-MM-dd")
        last = QDate.fromString(data["end_date"], "yyyy-MM-dd")
        periods = []
        if group == "hour":
            iso_date = day.toString("yyyy-MM-dd")
            display_date = day.toString("dd/MM/yyyy")
            for hour in range(data.get("last_hour", 23) + 1):
                tick = f"{hour:02d}:00"
                periods.append((f"{iso_date}T{tick}", tick, f"{tick}–{hour:02d}:59 · {display_date}"))
        else:
            while day.isValid() and day <= last:
                if group == "month":
                    end = min(day.addMonths(1).addDays(-1), last)
                    time = f"{day.toString('dd/MM')} – {end.toString('dd/MM/yyyy')}"
                    periods.append((day.toString("yyyy-MM"), day.toString("MM/yy"), time))
                    day = day.addMonths(1)
                else:
                    periods.append((day.toString("yyyy-MM-dd"), day.toString("dd/MM"), day.toString("dd/MM/yyyy")))
                    day = day.addDays(1)
        records = {row["period"]: row for row in data.get("series") or []}
        points = []
        for key, tick, time in periods:
            record = records.get(key, {})
            points.append(RevenuePoint(tick, time, float(record.get("doanh_thu_cu_dan") or 0),
                                       float(record.get("doanh_thu_vang_lai") or 0)))
        return points

    def show_revenue(self, data, previous=None):
        points = self._revenue_points(data)
        if not points:
            self.empty("Chưa tải được doanh thu")
            return
        prior = self._revenue_points(previous) if previous else []
        names = REVENUE_PERIOD_NAMES[data["group_by"]]
        labels = [point.tick for point in points]
        labels.extend(point.tick for point in prior[len(points):])
        tooltips = []
        for index in range(len(labels)):
            sections = []
            for name, series in zip(names, (points, prior)):
                if index < len(series):
                    point = series[index]
                    sections.append(f"{name} · {point.time}\nCư dân: {amount_text(point.resident)}"
                                    f"\nVãng lai: {amount_text(point.visitor)}")
            tooltips.append("\n\n".join(sections))
        self._set_chart(partial(self._draw_revenue, labels=labels, points=points, tooltips=tooltips),
                        f"Doanh thu cư dân và vãng lai · {names[0]}")

    def _draw_grid(self, painter, bounds, labels, tooltips, peak, *, money=False, label_size=11):
        if money and peak >= 1_000_000:
            unit, unit_label = 1_000_000, "Triệu đồng"
        elif money and peak >= 1000:
            unit, unit_label = 1000, "Nghìn đồng"
        else:
            unit, unit_label = 1, "Đồng" if money else "Lượt"

        peak_with_padding = peak * 1.08 / unit
        step = _nice_step(peak_with_padding, not money)
        ticks = max(2, ceil(peak_with_padding / step))
        values = [f"{i * step:g}".replace(".", ",") for i in range(ticks + 1)]
        metrics = QFontMetricsF(_font(painter, label_size))
        left = max(42 if money else 36, max(metrics.horizontalAdvance(value) for value in values) + 17)
        plot = bounds.adjusted(left, 57 if money else 53, -16, -30)
        if plot.width() <= 0 or plot.height() <= 0:
            return None
        baseline = "#C5D4C9"
        if money:
            _filled(painter, bounds.adjusted(0, 30, 0, -1), "#F7FAF7", 10)
        _label(painter, QRectF(10 if money else 7, 35 if money else 33, plot.width(), 18),
               unit_label, size=label_size, color=_MUTED)
        for index, value in enumerate(values):
            y = plot.bottom() - index * plot.height() / ticks
            painter.setPen(_line_pen(_GRID if index else baseline, 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            _label(painter, QRectF(0, y - 9, left - 9, 18), value, size=label_size, color=_MUTED, align=_RIGHT)

        spacing = plot.width() / len(labels)
        label_width = max(metrics.horizontalAdvance(label) for label in labels) + 9
        stride = max(1, ceil(label_width / spacing))
        last = len(labels) - 1
        shown = set(range(0, last - stride + 1, stride)) | {last}
        hovered = None
        for index, label in enumerate(labels):
            center = plot.left() + (index + .5) * spacing
            region = QRectF(center - spacing / 2, plot.top(), spacing, plot.height())
            if tooltips is not None and self._hover_pos is not None and region.contains(self._hover_pos):
                hovered = index
                highlight = QColor(65, 104, 85, 16) if money else QColor(87, 152, 119, 24)
                painter.fillRect(region, highlight)
                painter.setPen(_line_pen("#739585" if money else baseline, 1, Qt.PenStyle.DashLine))
                painter.drawLine(QPointF(center, plot.top()), QPointF(center, plot.bottom()))
            if index in shown:
                _label(painter, QRectF(center - label_width / 2, plot.bottom() + 5, label_width, 20),
                       label, size=label_size, color=_MUTED, align=_CENTER)
            if tooltips is not None:
                self._hover_regions.append((region, tooltips[index]))
        return plot, spacing, step * ticks * unit, hovered

    @staticmethod
    def _legend(painter, entries, *, size=12, background="#EFF4EE"):
        x = 9.0
        for label, color in entries:
            width = QFontMetricsF(_font(painter, size)).horizontalAdvance(label) + 36
            _filled(painter, QRectF(x, 2, width, 25), background, 7)
            _filled(painter, QRectF(x + 10, 11, 8, 8), color, 4)
            _label(painter, QRectF(x + 24, 2, width - 27, 25), label, size=size, color=_MUTED)
            x += width + 8

    def _draw_revenue(self, painter, bounds, *, labels, points, tooltips):
        series = (
            ("Cư dân", _EMERALD_BARS[0], Qt.PenStyle.SolidLine, [point.resident for point in points]),
            ("Vãng lai", _GOLD_BARS[0], Qt.PenStyle.DashLine, [point.visitor for point in points]),
        )
        legend_x = 9.0
        for name, color, style, _ in series:
            text_width = QFontMetricsF(_font(painter, 14, True)).horizontalAdvance(name)
            painter.setPen(_line_pen(color, 2.4, style))
            painter.drawLine(QPointF(legend_x, 13), QPointF(legend_x + 23, 13))
            _label(painter, QRectF(legend_x + 30, 1, text_width + 2, 24), name, size=14, bold=True)
            legend_x += text_width + 50

        peak = max(max(point.resident, point.visitor) for point in points)
        grid = self._draw_grid(painter, bounds, labels, tooltips, peak, money=True, label_size=13)
        if grid is None:
            return
        plot, spacing, ceiling, hovered = grid
        curves = []
        for _, color, style, values in series:
            coordinates = [
                QPointF(plot.left() + (index + .5) * spacing, plot.bottom() - value / ceiling * plot.height())
                for index, value in enumerate(values)
            ]
            curve = _revenue_curve(coordinates)
            curves.append((color, style, coordinates, curve))
            if len(coordinates) > 1:
                area = QPainterPath(curve)
                area.lineTo(coordinates[-1].x(), plot.bottom())
                area.lineTo(coordinates[0].x(), plot.bottom())
                area.closeSubpath()
                tint = QColor(color)
                tint.setAlpha(44)
                fill = QLinearGradient(0, plot.top(), 0, plot.bottom())
                fill.setColorAt(0, tint)
                tint.setAlpha(5)
                fill.setColorAt(1, tint)
                painter.fillPath(area, fill)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for color, style, _, curve in curves:
            painter.setPen(_line_pen(color, 2.6, style))
            painter.drawPath(curve)

        for color, _, coordinates, _ in curves:
            painter.setPen(_line_pen("#F7FAF7", 1))
            painter.setBrush(QColor(color))
            radius = min(2.4, spacing * .18)
            for point in coordinates:
                painter.drawEllipse(point, radius, radius)

        if hovered is not None and hovered < len(points):
            for color, _, coordinates, _ in curves:
                point = coordinates[hovered]
                halo = QColor(color)
                halo.setAlpha(40)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(halo)
                painter.drawEllipse(point, 9, 9)
                painter.setPen(_line_pen("#FFFFFF", 2))
                painter.setBrush(QColor(color))
                painter.drawEllipse(point, 4.5, 4.5)

    def show_traffic(self, data):
        day = QDate.fromString(data["start_date"], "yyyy-MM-dd")
        last = QDate.fromString(data["end_date"], "yyyy-MM-dd")
        series = {row["ngay"]: row for row in data.get("series") or []}
        labels, arrivals, departures = [], [], []
        while day.isValid() and day <= last:
            row = series.get(day.toString("yyyy-MM-dd"), {})
            labels.append(day.toString("dd/MM"))
            arrivals.append(int(row.get("luot_vao") or 0))
            departures.append(int(row.get("luot_ra") or 0))
            day = day.addDays(1)
        if not any(arrivals) and not any(departures):
            self.empty("Chưa có lượt xe trong 7 ngày")
            return
        self._set_chart(partial(self._draw_traffic, labels=labels, arrivals=arrivals, departures=departures),
                        f"Xe vào: {sum(arrivals)}. Xe ra: {sum(departures)}.")

    def _draw_traffic(self, painter, bounds, *, labels, arrivals, departures):
        self._legend(painter, [("Xe vào", _EMERALD_BARS[0]), ("Xe ra", _GOLD_BARS[0])],
                     size=14, background="#D8E4DF")
        tooltips = [f"{day} · Xe vào: {entered} · Xe ra: {exited}"
                    for day, entered, exited in zip(labels, arrivals, departures)]
        grid = self._draw_grid(painter, bounds, labels, tooltips, max([*arrivals, *departures]), label_size=13)
        if grid is None:
            return
        plot, spacing, ceiling, hovered = grid
        width = min(24, spacing * .27)
        for index, (entered, exited) in enumerate(zip(arrivals, departures)):
            center = plot.left() + (index + .5) * spacing
            bars = ((center - width - 3, entered, *_EMERALD_BARS),
                    (center + 3, exited, *_GOLD_BARS))
            for x, count, color, soft in bars:
                if count:
                    height = count / ceiling * plot.height()
                    bar = QRectF(x, plot.bottom() - height, width, height)
                    gradient = QLinearGradient(bar.topLeft(), bar.bottomLeft())
                    gradient.setColorAt(0, QColor(color))
                    gradient.setColorAt(1, QColor(soft))
                    _filled(painter, bar, gradient, min(width / 2, 6))
                    if hovered == index:
                        _label(painter, QRectF(x - 7, bar.top() - 18, width + 14, 18),
                               str(count), color=color, size=13, bold=True, align=_CENTER)

    def show_traffic_periods(self, periods: list[BarPeriod]):
        series = (("Lượt vào", *_EMERALD_BARS), ("Lượt ra", *_GOLD_BARS))
        self._show_grouped_bars(periods, series, "Lượt xe vào và lượt xe ra")

    def show_customer_periods(self, periods: list[BarPeriod]):
        series = (("Cư dân", *_EMERALD_BARS), ("Vãng lai", *_GOLD_BARS))
        self._show_grouped_bars(periods, series, "Lượt gửi của cư dân và khách vãng lai")

    def show_revenue_periods(self, periods: list[BarPeriod]):
        series = (("Cư dân", *_EMERALD_BARS), ("Vãng lai", *_GOLD_BARS))
        self._show_grouped_bars(periods, series, "Doanh thu cư dân và vãng lai", money=True)

    def _show_grouped_bars(self, periods, series, description, *, money=False):
        self.setMinimumWidth(64 + 16 * len(periods))
        if not any(any(period.values) for period in periods):
            self.empty("Chưa có doanh thu trong khoảng đã chọn" if money else "Chưa có lượt xe trong khoảng đã chọn")
            return
        self._set_chart(partial(self._draw_grouped_bars, periods=periods, series=series, money=money), description)

    def _draw_grouped_bars(self, painter, bounds, *, periods, series, money):
        self._legend(painter, [(label, color) for label, color, _ in series], size=14, background="#D8E4DF")
        peak = float(max(max(period.values) for period in periods))
        grid = self._draw_grid(painter, bounds, [period.tick for period in periods], None, peak, money=money, label_size=13)
        if grid is None:
            return
        plot, spacing, ceiling, _ = grid
        width = min(30, spacing * 0.32)
        gap = min(3, spacing * 0.08)
        for index, period in enumerate(periods):
            center = plot.left() + (index + .5) * spacing
            for x, value, (label, color, soft) in zip((center - gap - width, center + gap), period.values, series):
                height = max(2, float(value) / ceiling * plot.height())
                bar = QRectF(x, plot.bottom() - height, width, height)
                region = bar.adjusted(-0.5, -1, 0.5, 1) if value else bar.adjusted(-0.5, -3, 0.5, 1)
                hovered = self._hover_pos is not None and region.contains(self._hover_pos)
                fill = color if hovered else soft
                if value and not hovered:
                    fill = QLinearGradient(bar.topLeft(), bar.bottomLeft())
                    fill.setColorAt(0, QColor(color))
                    fill.setColorAt(1, QColor(soft))
                _filled(painter, bar, fill, min(width / 2, 5))
                value_text = amount_text(value) if money else f"{value:,} lượt".replace(",", ".")
                self._hover_regions.append((region, f"{period.time}\n{label}: {value_text}"))
                if hovered and not money:
                    _label(painter, QRectF(x - 17, bar.top() - 18, width + 34, 17), str(value),
                           color=color, size=11, bold=True, align=_CENTER)

    def show_zones(self, zones):
        self.setFixedHeight(max(214, 36 + 29 * len(zones)))
        if not zones:
            self.empty("Chưa có khu vực hoạt động")
            return
        self._set_chart(partial(self._draw_zones, zones=zones), "Tỷ lệ lấp đầy từng khu")

    def _draw_zones(self, painter, bounds, *, zones):
        left = max(75, bounds.width() * .24)
        width = bounds.width() - left - 102
        if width <= 0:
            return
        top = (bounds.height() - len(zones) * 29) / 2
        for index, zone in enumerate(zones):
            cap, used = zone["capacity"], zone["occupied"]
            ratio = used / cap if cap else 0
            y = top + index * 29
            car = zone.get("vehicle_type") == "O_TO"
            color, soft = _EMERALD_BARS if car else _GOLD_BARS
            row = QRectF(0, y + 1, bounds.width(), 27)
            _filled(painter, row, "#F0F3EF" if index % 2 == 0 else "#FCFBF8", 8)
            _label(painter, QRectF(10, y, left - 17, 29), zone["name"], size=14, bold=True)
            _filled(painter, QRectF(left, y + 10, width, 9), _TRACK)
            if ratio:
                amount = QRectF(left, y + 10, width * min(ratio, 1), 9)
                gradient = QLinearGradient(amount.topLeft(), amount.topRight())
                gradient.setColorAt(0, QColor(soft))
                gradient.setColorAt(1, QColor(color))
                _filled(painter, amount, gradient)
            rate = QRectF(bounds.width() - 94, y + 4, 42, 21)
            _filled(painter, rate, "#D8E4DF" if car else "#F3E7CB", 7)
            _label(painter, rate, f"{ratio:.0%}", color=color, size=13, bold=True, align=_CENTER)
            _label(painter, QRectF(bounds.width() - 50, y, 44, 29), f"{used}/{cap}",
                   size=13, color=_MUTED, align=_RIGHT)
            detail = "\n".join(f"{label}: {zone[key]}" for key, label, _ in PARKING_STATES)
            self._hover_regions.append((row, f"{zone['name']} · {cap} chỗ\n{detail}"))
