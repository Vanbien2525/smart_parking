"""Giao diện Mục 1.1 Dashboard tổng quan Quản lý chung cư (PySide6)."""

from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QDate, QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QGridLayout,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTabBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.client.controllers.dashboard import DashboardController
from modules.core_network.client.views.dashboard_charts import DashboardPlot, REVENUE_PERIOD_NAMES, amount_text
from modules.core_network.shared.constants import RequestStatus
from modules.monitoring_notify_stats.client.theme.components import (
    ReadOnlyBanner,
    SectionCard,
    StatCard,
    StatusBadge,
    WrappedTableTextDelegate,
    set_button_variant,
    style_table,
)
from modules.monitoring_notify_stats.client.theme.tokens import Colors, Fonts
from modules.monitoring_notify_stats.client.theme.resident_media import (
    alert_icon, approval_icon, calendar_icon, gate_icon, parking_icon, payment_icon, people_icon, price_tag_icon, shift_icon,
    statistics_icon, vehicle_icon,
)
from modules.monitoring_notify_stats.client.theme.role_shell import ArrivalBackdrop, apply_resident_emerald_stylesheet, emerald_card


_OVERVIEW_THEME = Path(__file__).with_name("dashboard.qss")
_PENDING_REQUEST_LABELS = {
    "dang_ky_moi": "Đăng ký xe mới",
    "chinh_sua_thong_tin": "Sửa thông tin xe",
    "ngung_dang_ky": "Ngừng đăng ký xe",
    "hoat_dong_lai": "Đăng ký lại xe",
    "mua_them_cho": "Mua thêm chỗ",
}


def _format_vnd(amount: Any) -> str:
    try:
        return f"{int(round(float(amount or 0))):,} đ".replace(",", ".")
    except (TypeError, ValueError):
        return "0 đ"


def _revenue_date_range(data: Dict[str, Any]) -> str:
    start, end = (QDate.fromString(data[key], "yyyy-MM-dd").toString("dd/MM/yyyy")
                  for key in ("start_date", "end_date"))
    return start if start == end else f"{start} – {end}"


class DashboardView(QWidget):
    """Màn hình 1.1 Dashboard tổng quan Quản lý (1.1.1 – 1.1.4)."""

    approval_requested = Signal()

    def __init__(
        self,
        socket_client: Optional[SocketClient] = None,
        read_only: bool = False,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.controller = DashboardController(self, socket_client)
        self.read_only = read_only
        self._backdrop = None
        if not read_only:
            self.setObjectName("OverviewSurface")
            self._backdrop = ArrivalBackdrop()
            apply_resident_emerald_stylesheet(self, _OVERVIEW_THEME)
        self._build_ui()
        if not read_only:
            self._shift_timer = QTimer(self)
            self._shift_timer.setInterval(60_000)
            self._shift_timer.timeout.connect(self.controller.refresh_shift)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._backdrop is not None:
            self._backdrop.paint(self)

    def showEvent(self, event):
        super().showEvent(event)
        if not self.read_only:
            self._shift_timer.start()

    def hideEvent(self, event):
        if not self.read_only:
            self._shift_timer.stop()
        super().hideEvent(event)

    def _build_ui(self) -> None:
        if self.read_only:
            root = QVBoxLayout(self)
        else:
            layout = QVBoxLayout(self)
            layout.setContentsMargins(0, 0, 0, 0)
            scroll = QScrollArea()
            scroll.setObjectName("OverviewScroll")
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            content = QWidget()
            content.setObjectName("OverviewContent")
            scroll.setWidget(content)
            scroll.viewport().setAutoFillBackground(False)
            content.setAutoFillBackground(False)
            layout.addWidget(scroll)
            root = QVBoxLayout(content)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(16)

        if self.read_only:
            root.addWidget(ReadOnlyBanner(self))

            header = QHBoxLayout()
            title_box = QVBoxLayout()
            title_box.setSpacing(2)
            lbl_title = QLabel("Tổng quan vận hành bãi giữ xe")
            lbl_title.setStyleSheet(
                f"font-family: {Fonts.HEADING_FAMILY}; font-size: 21px; font-weight: 700; color: {Colors.TEXT_PRIMARY};"
            )
            self.lbl_subtitle = QLabel("Cập nhật dữ liệu theo thời gian thực từ Socket Server")
            self.lbl_subtitle.setStyleSheet(f"font-size: 12.5px; color: {Colors.TEXT_MUTED};")
            title_box.addWidget(lbl_title)
            title_box.addWidget(self.lbl_subtitle)
            header.addLayout(title_box, 1)

            self.btn_refresh = QPushButton("Làm mới dữ liệu")
            set_button_variant(self.btn_refresh, "primary", "md")
            self.btn_refresh.clicked.connect(self.controller.refresh_data)
            header.addWidget(self.btn_refresh)
            root.addLayout(header)

        self.card_pending = StatCard(
            label="Yêu cầu chờ duyệt",
            value="0",
            subtext="0 đăng ký xe · 0 mua thêm chỗ",
            accent_color=Colors.WARNING,
        )
        self.card_capacity = StatCard(
            label="Xe đang gửi / Chỗ trống",
            value="0 / 0",
            subtext="0 cư dân · 0 vãng lai",
            accent_color=Colors.ROYAL_BLUE,
        )
        self.card_revenue = StatCard(
            label="Doanh thu & phí cư dân" if self.read_only else "Doanh thu tháng này",
            value="0 đ" if self.read_only else "—",
            subtext="Còn nợ tháng: 0 đ · Vãng lai hôm nay: 0 đ" if self.read_only else "",
            accent_color=Colors.SUCCESS,
        )
        metrics = [
            (self.card_pending, approval_icon, "gold"),
            (self.card_capacity, parking_icon, "mint"),
            (self.card_revenue, payment_icon, "gold"),
        ]
        if self.read_only:
            self.card_alerts = StatCard("Cảnh báo hệ thống", "0", "Chưa ghi nhận cảnh báo bất thường", Colors.ERROR)
            metrics.append((self.card_alerts, alert_icon, "warning"))
        else:
            self.card_residents = StatCard("Cư dân", "—")
            self.card_mix = StatCard("Xe cư dân / vãng lai", "—")
            self.card_entries = StatCard("Lượt gửi cư dân / vãng lai", "—", "Hôm nay")
            self.card_shift = StatCard("Ca trực hiện tại", "—")
            self.card_prices = StatCard("Giá gửi xe đang áp dụng", "—", "Khách vãng lai")
            metrics.extend((
                (self.card_residents, people_icon, "mint"),
                (self.card_mix, vehicle_icon, "mint"),
                (self.card_entries, calendar_icon, "mint"),
                (self.card_shift, shift_icon, "mint"),
                (self.card_prices, price_tag_icon, "gold"),
            ))
        self.metric_grid = QGridLayout()
        self.metric_grid.setSpacing(14)
        for column in range(4):
            self.metric_grid.setColumnStretch(column, 1)
        for index, (card, icon, tint) in enumerate(metrics):
            card.lbl_sub.setWordWrap(True)
            if not self.read_only:
                self._style_metric(card, icon(), tint, compact=card in (self.card_capacity, self.card_shift, self.card_prices))
            self.metric_grid.addWidget(card, index // 4, index % 4)
        root.addLayout(self.metric_grid)

        if self.read_only:
            self.zone_card = SectionCard(title="Sức chứa theo khu vực")
            self.pending_section = SectionCard(title="Yêu cầu chờ duyệt gần nhất")
            pending_headers = ["Nhóm", "Loại yêu cầu", "Cư dân", "Căn hộ", "Biển số / Nhu cầu"]
        else:
            self.pending_section = emerald_card("Yêu cầu chờ duyệt", approval_icon())
            pending_headers = ["Căn hộ", "Cư dân", "Loại yêu cầu", "Thời gian"]
        self.tbl_pending = QTableWidget(0, len(pending_headers))
        self.tbl_pending.setHorizontalHeaderLabels(pending_headers)
        style_table(self.tbl_pending)
        if not self.read_only:
            self.tbl_pending.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
            self.tbl_pending.viewport().installEventFilter(self)
            self.tbl_pending.itemClicked.connect(lambda _: self.approval_requested.emit())
            self.tbl_pending.itemActivated.connect(lambda _: self.approval_requested.emit())
        self.pending_section.body_layout.addWidget(self.tbl_pending)

        if self.read_only:
            self.alerts_section = SectionCard(title="Cảnh báo hệ thống & bãi xe")
            self.tbl_alerts = QTableWidget(0, 4)
            self.tbl_alerts.setHorizontalHeaderLabels(["Thời gian", "Mức độ", "Nguồn", "Nội dung"])
            style_table(self.tbl_alerts)
            self.alerts_section.body_layout.addWidget(self.tbl_alerts)

            self.zone_bars_layout = QHBoxLayout()
            self.zone_bars_layout.setSpacing(14)
            self.zone_card.body_layout.addLayout(self.zone_bars_layout)
            root.addWidget(self.zone_card)

            splitter = QSplitter(Qt.Orientation.Horizontal)
            splitter.setHandleWidth(12)
            splitter.addWidget(self.pending_section)
            splitter.addWidget(self.alerts_section)
            splitter.setSizes([500, 500])
            root.addWidget(splitter, 1)
        else:
            header = self.tbl_pending.horizontalHeader()
            header.setSectionsClickable(True)
            header.setCursor(Qt.CursorShape.PointingHandCursor)
            header.sectionClicked.connect(lambda _: self.approval_requested.emit())
            header.setSectionsMovable(False)
            header.setStretchLastSection(False)
            header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
            header.setMinimumSectionSize(76)
            header.resizeSection(0, 76)
            header.resizeSection(3, 112)
            header.setTextElideMode(Qt.TextElideMode.ElideNone)
            self.tbl_pending.setTextElideMode(Qt.TextElideMode.ElideNone)
            self.tbl_pending.setWordWrap(True)
            self.tbl_pending.setItemDelegate(WrappedTableTextDelegate(self.tbl_pending))
            self.tbl_pending.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            self.tbl_pending.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            rows = self.tbl_pending.verticalHeader()
            rows.setMinimumSectionSize(rows.defaultSectionSize())
            rows.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            self._build_charts(root)

    @staticmethod
    def _style_metric(card, icon, accent, *, compact=False):
        card.setObjectName("OverviewMetric")
        card.setProperty("accent", accent)
        card.setStyleSheet("")
        card.setMinimumHeight(110)
        card.layout().setContentsMargins(16, 11, 16, 11)
        card.layout().setSpacing(4)
        card.lbl_title.setWordWrap(True)
        card.lbl_value.setWordWrap(True)
        if compact:
            card.lbl_value.setProperty("compact", True)
        for label, name in (
            (card.lbl_title, "OverviewMetricTitle"),
            (card.lbl_value, "OverviewMetricValue"),
            (card.lbl_sub, "OverviewMetricDetail"),
        ):
            label.setStyleSheet("")
            card.layout().removeWidget(label)
            label.setObjectName(name)
        glyph = QLabel()
        glyph.setObjectName("OverviewMetricIcon")
        glyph.setFixedSize(30, 30)
        glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
        glyph.setPixmap(icon.pixmap(QSize(18, 18)))
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.addWidget(card.lbl_title, 1)
        title_row.addWidget(glyph, alignment=Qt.AlignmentFlag.AlignTop)
        card.layout().addLayout(title_row)
        card.layout().addWidget(card.lbl_value)
        card.layout().addWidget(card.lbl_sub)
        card.layout().addStretch(1)

    def _build_charts(self, root: QVBoxLayout) -> None:
        row = QHBoxLayout()
        row.setSpacing(14)
        self.revenue_card = emerald_card("Doanh thu", statistics_icon())
        self.revenue_period = QTabBar()
        self.revenue_period.setObjectName("OverviewPeriod")
        self.revenue_period.setExpanding(False)
        self.revenue_period.setDrawBase(False)
        self.revenue_period.setUsesScrollButtons(False)
        for label, period in (("Hôm nay", "day"), ("Tháng này", "month"), ("Năm nay", "year")):
            self.revenue_period.setTabData(self.revenue_period.addTab(label), period)
        self.revenue_period.setCurrentIndex(1)
        self.revenue_period.setAccessibleName("Kỳ doanh thu")
        self.revenue_period.currentChanged.connect(self.controller.refresh_revenue)
        self.revenue_card.add_header_widget(self.revenue_period)

        totals = QHBoxLayout()
        totals.setSpacing(10)
        self.revenue_total = self._revenue_fact(totals, "Tổng thu", "OverviewRevenueTotal", 2)
        self.revenue_resident = self._revenue_fact(totals, "Cư dân", "OverviewRevenuePart", 1)
        self.revenue_visitor = self._revenue_fact(totals, "Vãng lai", "OverviewRevenuePart", 1)
        self.revenue_visitor.setProperty("visitor", True)
        self.revenue_change = QLabel()
        self.revenue_change.setObjectName("OverviewMovement")
        self.revenue_change.setWordWrap(True)
        self.revenue_change.hide()
        self.revenue_card.body_layout.addLayout(totals)
        self.revenue_card.body_layout.addWidget(self.revenue_change)
        self.revenue_card.subtitle_label.setWordWrap(True)
        self.revenue_plot = DashboardPlot(254)
        self.revenue_card.body_layout.addWidget(self.revenue_plot)
        self.revenue_timing_note = QLabel()
        self.revenue_timing_note.setProperty("class", "CardSubtitle")
        self.revenue_timing_note.setWordWrap(True)
        self.revenue_timing_note.hide()
        self.revenue_card.body_layout.addWidget(self.revenue_timing_note)
        row.addWidget(self.revenue_card, 6)
        row.addWidget(self.pending_section, 5)
        root.addLayout(row)

        activity = QHBoxLayout()
        activity.setSpacing(14)
        self.traffic_card = emerald_card("Lượt xe vào/ra", gate_icon(), subtitle="7 ngày gần nhất")
        self.traffic_plot = DashboardPlot(214)
        self.traffic_card.body_layout.addWidget(self.traffic_plot)
        activity.addWidget(self.traffic_card, 1)

        self.zone_plot = DashboardPlot(214)
        self.zone_card = emerald_card("Mức lấp đầy từng khu", parking_icon())
        self.zone_card.body_layout.addWidget(self.zone_plot)
        activity.addWidget(self.zone_card, 1)
        root.addLayout(activity)

    @staticmethod
    def _revenue_fact(parent, caption, name, stretch):
        column = QVBoxLayout()
        column.setSpacing(2)
        title = QLabel(caption)
        title.setObjectName("OverviewRevenueCaption")
        value = QLabel("—")
        value.setObjectName(name)
        value.setWordWrap(True)
        column.addWidget(title)
        column.addWidget(value)
        parent.addLayout(column, stretch)
        return value

    def selected_revenue_period(self) -> str:
        return self.revenue_period.tabData(self.revenue_period.currentIndex())

    def refresh_data(self) -> None:
        return self.controller.refresh_data()

    def apply_dashboard_data(self, data: Dict[str, Any]) -> None:
        """Đổ dữ liệu tổng hợp từ Server vào 4 KPI Card, thanh khu vực và 2 bảng."""
        if self.read_only:
            generated_at = data.get("generated_at") or ""
            ky_thu = data.get("ky_thu_thang_nam") or ""
            self.lbl_subtitle.setText(f"Kỳ thu {ky_thu} · Cập nhật lúc {generated_at}")

        # 1.1.1 Yêu cầu chờ duyệt
        pending = data.get("pending_requests") or {}
        self.card_pending.set_value(
            str(pending.get("tong_cho_duyet", 0)),
            f"{pending.get('so_yeu_cau_xe', 0)} đăng ký xe · {pending.get('so_yeu_cau_mua_cho', 0)} mua thêm chỗ",
        )
        self._populate_pending_table(pending.get("items") or [])

        # 1.1.2 Xe đang gửi & chỗ trống
        cap = data.get("parking_capacity") or {}
        operational = cap.get("operational")
        if self.read_only:
            occupied = cap.get("tong_xe_dang_gui", 0) if operational is None else operational["occupied"]
            free = cap.get("cho_con_trong", 0) if operational is None else operational["free"]
            self.card_capacity.set_value(
                f"{occupied} / {free}",
                f"{cap.get('xe_cu_dan_dang_gui', 0)} cư dân · {cap.get('xe_vang_lai_dang_gui', 0)} vãng lai",
            )
            zones = cap.get("khu_vuc") or []
            if operational is not None:
                zones = [{"ten_khu_vuc": zone["name"], "tong_so_cho": zone["capacity"], "so_xe_dang_gui": zone["occupied"]}
                         for zone in operational["zones"]]
            self._populate_zone_bars(zones)
        else:
            self._apply_parking_metrics(cap, operational, data.get("parking_entries_today"))
            self.zone_plot.show_zones((operational or {}).get("zones") or [])
            self._apply_prices(data.get("visitor_prices") or {})

        # 1.1.3 Doanh thu & phí cư dân
        if self.read_only:
            rev = data.get("revenue_summary") or {}
            self.card_revenue.set_value(
                _format_vnd(rev.get("tong_doanh_thu_hien_thi", 0)),
                f"Đã thu cư dân: {_format_vnd(rev.get('da_thu_cu_dan', 0))} · "
                f"Còn nợ: {_format_vnd(rev.get('con_no_cu_dan', 0))} · "
                f"Vãng lai: {_format_vnd(rev.get('doanh_thu_vang_lai_hom_nay', 0))}",
            )

            alerts = data.get("system_alerts") or {}
            total_alerts = int(alerts.get("tong_canh_bao", 0))
            levels = alerts.get("theo_muc_do") or {}
            self.card_alerts.set_value(
                str(total_alerts),
                f"{levels.get('ERROR', 0)} lỗi · {levels.get('WARN', 0)} cảnh báo" if levels else
                ("Cần kiểm tra xử lý" if total_alerts else "Chưa ghi nhận cảnh báo"),
            )
            self._populate_alerts_table(alerts.get("items") or [])
        else:
            count = data.get("resident_count")
            self.card_residents.set_value(str(count) if count is not None else "—")

    def _apply_parking_metrics(self, capacity, operational, entries) -> None:
        if operational is None:
            self.card_capacity.set_value("—", "Chưa có dữ liệu theo loại xe")
        else:
            zones = operational.get("zones") or []
            values = []
            for kind, label in (("O_TO", "Ô tô"), ("XE_MAY", "Xe máy")):
                occupied = sum(zone["occupied"] for zone in zones if zone["vehicle_type"] == kind)
                free = sum(zone["free"] for zone in zones if zone["vehicle_type"] == kind)
                values.append(f"{label}  {occupied} / {free}")
            self.card_capacity.set_value("\n".join(values), "")
        if capacity:
            resident = capacity.get("xe_cu_dan_dang_gui", 0)
            visitor = capacity.get("xe_vang_lai_dang_gui", 0)
            self.card_mix.set_value(f"{resident} / {visitor}", f"{resident + visitor} xe trong bãi")
        else:
            self.card_mix.set_value("—", "Chưa có dữ liệu")
        self.card_entries.set_value(f"{entries['cu_dan']} / {entries['vang_lai']}" if entries else "—",
                                    "Hôm nay" if entries else "Chưa có dữ liệu")

    def _apply_prices(self, prices) -> None:
        units = {"gio": "giờ", "luot": "lượt", "thang": "ngày"}
        values = []
        for kind, label in (("O_TO", "Ô tô"), ("XE_MAY", "Xe máy")):
            price = prices.get(kind)
            if price:
                amount = format(Decimal(str(price["muc_phi"])), ",.2f").rstrip("0").rstrip(".")
                amount = amount.translate(str.maketrans(".,", ",."))
                unit = units.get(price["don_vi_tinh"], price["don_vi_tinh"])
                values.append(f"{label}  {amount} đ/{unit}")
        self.card_prices.set_value("\n".join(values) or "—", "Khách vãng lai" if values else "Chưa có dữ liệu")

    def apply_shift_overview(self, current, next_shift) -> None:
        if current is None:
            self.card_shift.set_value("—", "Chưa tải được lịch ca")
            self.card_shift.setToolTip("")
            return
        detail = []
        for shift in current:
            start, end = shift["start"], shift["end"]
            end_text = end.strftime("%H:%M %d/%m" if end.date() != start.date() else "%H:%M")
            status = "Đang trực" if shift["working"] else "Chưa vào ca"
            detail.append(f"{start:%H:%M}–{end_text} · {status}")
        next_text = (f"Ca sau: {next_shift['name']} · {next_shift['start']:%H:%M %d/%m}" if next_shift else "")
        if len(current) == 1:
            value = current[0]["name"]
            summary = detail[0]
        elif current:
            value = f"{len(current)} nhân viên"
            summary = f"{sum(shift['working'] for shift in current)} đang trực · {len(current)} được xếp ca"
        else:
            value = "Không có ca"
            summary = ""
        self.card_shift.set_value(value, "\n".join(line for line in (summary, next_text) if line))
        self.card_shift.setToolTip("\n".join(
            [f"{shift['name']} · {text}" for shift, text in zip(current, detail)] + ([next_text] if next_text else [])
        ))

    def apply_month_revenue(self, data: Optional[Dict[str, Any]]) -> None:
        if data is None:
            self.card_revenue.set_value("—", "Chưa tải được doanh thu")
        else:
            self.card_revenue.set_value(
                amount_text(data["tong_doanh_thu"]),
                f"Cư dân: {amount_text(data['doanh_thu_cu_dan'])}\nVãng lai: {amount_text(data['doanh_thu_vang_lai'])}",
            )

    def apply_revenue_data(self, data: Optional[Dict[str, Any]], previous: Optional[Dict[str, Any]] = None) -> None:
        if data is None:
            self.revenue_card.subtitle_label.hide()
            self.revenue_change.hide()
            self.revenue_timing_note.hide()
            for label in (self.revenue_total, self.revenue_resident, self.revenue_visitor):
                label.setText("—")
            self.revenue_plot.empty("Chưa tải được doanh thu")
            return
        total = data["tong_doanh_thu"]
        self.revenue_total.setText(amount_text(total))
        self.revenue_resident.setText(amount_text(data["doanh_thu_cu_dan"]))
        self.revenue_visitor.setText(amount_text(data["doanh_thu_vang_lai"]))
        current_name, previous_name = REVENUE_PERIOD_NAMES[data["group_by"]]
        change = "Chưa tải được kỳ so sánh"
        direction = ""
        if previous:
            old_total = previous["tong_doanh_thu"]
            change = f"{previous_name} · {_revenue_date_range(previous)} · {amount_text(old_total)}"
            if old_total:
                difference = (total - old_total) / old_total
                change += f"  ({difference:+.0%})"
                direction = "up" if difference > 0 else ("down" if difference < 0 else "")
        self.revenue_change.setText(change)
        self.revenue_change.setProperty("direction", direction)
        self.revenue_change.style().unpolish(self.revenue_change)
        self.revenue_change.style().polish(self.revenue_change)
        self.revenue_change.show()
        self.revenue_card.subtitle_label.setText(f"{current_name} · {_revenue_date_range(data)}")
        self.revenue_card.subtitle_label.show()
        untimed = []
        for period_name, report in ((current_name, data), (previous_name, previous or {})):
            amount = report.get("doanh_thu_vang_lai_chua_ro_gio", 0)
            if amount:
                untimed.append(f"{period_name}: {amount_text(amount)}")
        self.revenue_timing_note.setText("Thu vãng lai chưa có giờ giao dịch · " + " · ".join(untimed))
        self.revenue_timing_note.setVisible(bool(untimed))
        self.revenue_plot.show_revenue(data, previous)

    def apply_traffic_data(self, data: Optional[Dict[str, Any]]) -> None:
        if data is None:
            self.traffic_card.subtitle_label.setText("7 ngày gần nhất")
            self.traffic_plot.empty("Chưa tải được lượt xe")
            return
        self.traffic_card.subtitle_label.setText(
            f"7 ngày gần nhất · Vào: {data.get('tong_luot_vao', 0)} · Ra: {data.get('tong_luot_ra', 0)}"
        )
        self.traffic_plot.show_traffic(data)

    def _populate_zone_bars(self, zones: List[Dict[str, Any]]) -> None:
        while self.zone_bars_layout.count():
            item = self.zone_bars_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if not zones:
            lbl_empty = QLabel("Chưa có dữ liệu khu vực từ CSDL.")
            lbl_empty.setStyleSheet(f"color: {Colors.TEXT_MUTED}; font-size: 12.5px;")
            self.zone_bars_layout.addWidget(lbl_empty)
            return

        for zone in zones:
            box = QWidget()
            v = QVBoxLayout(box)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(4)

            total = int(zone.get("tong_so_cho") or 0)
            used = int(zone.get("so_xe_dang_gui") or 0)
            pct = min(100, int((used / total) * 100)) if total else 0

            lbl = QLabel(f"{zone.get('ten_khu_vuc', zone.get('ma_khu_vuc'))}: {used}/{total} chỗ ({pct}%)")
            lbl.setStyleSheet(f"font-size: 12px; font-weight: 600; color: {Colors.TEXT_PRIMARY};")
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(pct)
            bar.setTextVisible(False)
            bar.setFixedHeight(10)
            fill_color = Colors.ERROR if pct >= 90 else (Colors.WARNING if pct >= 70 else Colors.ROYAL_BLUE)
            bar.setStyleSheet(
                f"QProgressBar {{ background: {Colors.BG_ELEVATED}; border-radius: 5px; border: none; }}"
                f"QProgressBar::chunk {{ background: {fill_color}; border-radius: 5px; }}"
            )
            v.addWidget(lbl)
            v.addWidget(bar)
            self.zone_bars_layout.addWidget(box, 1)

    def eventFilter(self, watched, event) -> bool:
        if (event.type() == QEvent.Type.MouseButtonRelease
                and watched is self.tbl_pending.viewport()
                and event.button() == Qt.MouseButton.LeftButton
                and self.tbl_pending.itemAt(event.position().toPoint()) is None):
            self.approval_requested.emit()
        return super().eventFilter(watched, event)

    def _populate_pending_table(self, items: List[Dict[str, Any]]) -> None:
        pending = RequestStatus.CHO_DUYET.value
        items = [item for item in items if item.get("trang_thai_duyet", pending) == pending]
        self.tbl_pending.setRowCount(len(items))
        for row_idx, item in enumerate(items):
            request_group = item.get("nhom_yeu_cau")
            group = "Đăng ký xe" if request_group == "dang_ky_xe" else "Mua thêm chỗ"
            kind = item.get("loai_yeu_cau")
            resident = item.get("ten_cu_dan")
            apartment = item.get("ma_can_ho")
            if self.read_only:
                fields = (group, kind, resident, apartment, item.get("bien_so_xe"))
            else:
                sent_at = str(item.get("thoi_gian_gui") or "—")
                try:
                    sent_at = datetime.fromisoformat(sent_at).strftime("%H:%M:%S %d/%m/%Y")
                except ValueError:
                    pass
                fields = (apartment, resident, _PENDING_REQUEST_LABELS.get(kind, group), sent_at)
            for col_idx, value in enumerate(fields):
                text = str(value or "")
                cell = QTableWidgetItem(text)
                cell.setToolTip(text)
                self.tbl_pending.setItem(row_idx, col_idx, cell)

    def _populate_alerts_table(self, items: List[Dict[str, Any]]) -> None:
        self.tbl_alerts.setRowCount(len(items))
        for row_idx, item in enumerate(items):
            level = str(item.get("muc_do") or "INFO")
            variant = "danger" if level == "ERROR" else ("warning" if level == "WARN" else "info")
            self.tbl_alerts.setItem(row_idx, 0, QTableWidgetItem(str(item.get("timestamp") or "")))
            self.tbl_alerts.setCellWidget(row_idx, 1, StatusBadge(level, variant))
            self.tbl_alerts.setItem(row_idx, 2, QTableWidgetItem(str(item.get("nguon") or "")))
            self.tbl_alerts.setItem(row_idx, 3, QTableWidgetItem(str(item.get("noi_dung") or "")))
