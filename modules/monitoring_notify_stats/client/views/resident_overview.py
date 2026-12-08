from datetime import datetime
from pathlib import Path
import unicodedata

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QScrollArea, QScroller,
                               QSizePolicy, QVBoxLayout, QWidget)

from modules.auth_infra_billing.client.views.bills_payment_view import BILL_STATUS, _fmt_vnd, due_date, invoice_name
from modules.core_network.shared.protocol import Actions
from modules.monitoring_notify_stats.client.theme.components import set_button_variant
from modules.monitoring_notify_stats.client.theme.resident_media import (
    invoice_icon, notification_icon, photo, profile_icon, vehicle_icon,
)
from modules.monitoring_notify_stats.client.theme.role_shell import apply_resident_emerald_stylesheet
from modules.monitoring_notify_stats.client.views.resident_notify_view import LEVEL_COLORS, LEVELS, NOTICE_TYPES
from modules.vehicle_slots.client.controllers.slot_picker import SlotPickerController
from modules.vehicle_slots.client.views.vehicle_view import REQUEST_STATUS, TYPES, VEHICLE_STATUS, _REQ_TYPE_LABELS, location


PROFILE = "3.1_profile"
VEHICLES = "3.2_my_vehicles"
LOOKUP = "3.4_track_vehicle"
BILLS = "3.5_bills"
NOTICES = "3.6_notify"
_OVERVIEW_QSS = Path(__file__).resolve().parents[1] / "theme" / "resident-overview.qss"
_PREVIEW_SIZE = (68, 54)
_PROFILE_IMAGE_SIZE = 120


def date_text(value):
    try:
        return datetime.fromisoformat(str(value)).strftime("%d/%m/%Y")
    except ValueError:
        return str(value or "—")


def plain(value):
    return "".join(c for c in unicodedata.normalize("NFD", str(value).casefold().replace("đ", "d"))
                   if not unicodedata.combining(c))


def searchable(value):
    if isinstance(value, dict):
        return " ".join(k.replace("_", " ") + " " + searchable(v) for k, v in value.items()
                        if k not in {"anh_dai_dien", "ho_so_xe", "duong_dan_cavet", "chi_tiet_dang_ky"})
    if isinstance(value, list):
        return " ".join(map(searchable, value))
    return str(value or "")


def label(text="", bold=False):
    widget = QLabel(str(text))
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(True)
    if bold:
        widget.setProperty("overviewEmphasis", True)
    return widget


def _status_label():
    status = label()
    status.setProperty("overviewStatus", True)
    status.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    status.setWordWrap(False)
    status.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return status


class OverviewCard(QPushButton):
    def __init__(self, title, icon):
        super().__init__()
        self.setObjectName("OverviewCard")
        self.setAccessibleName(title)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        heading = QHBoxLayout()
        heading.setSpacing(10)
        glyph = QLabel()
        glyph.setPixmap(icon.pixmap(22, 22))
        caption = label(title)
        caption.setObjectName("OverviewCardTitle")
        for widget in (glyph, caption):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        heading.addWidget(glyph)
        heading.addWidget(caption, 1)
        layout.addLayout(heading)
        host = QWidget()
        host.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.body = QVBoxLayout(host)
        self.body.setContentsMargins(0, 6, 0, 0)
        self.body.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.body.setSpacing(8)
        layout.addWidget(host, 1)


class ResidentOverview(QScrollArea):
    def __init__(self, window, client):
        super().__init__()
        phone = window.phone_mode
        self.setObjectName("ResidentOverview")
        self.setFrameShape(QFrame.Shape.NoFrame)
        apply_resident_emerald_stylesheet(self, _OVERVIEW_QSS, phone_mode=phone)
        self.shell = window
        self.client = client
        self.profile = dict(window.session_info.get("user") or window.session_info)
        self.vehicles, self.requests, self.invoices, self.notices = [], [], [], []
        self._extra_index = []
        self._bills_loaded = False
        self._displayed_invoice = None
        self._image_cache = {}
        self.setWidgetResizable(True)
        host = QWidget()
        self.setWidget(host)
        host.setAutoFillBackground(False)
        self.viewport().setAutoFillBackground(False)
        if phone:
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            QScroller.grabGesture(self.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        root = QVBoxLayout(host)
        root.setContentsMargins(*(12, 12, 12, 12) if phone else (24, 22, 24, 22))
        root.setSpacing(10 if phone else 14)

        search_row = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText("Tìm thông tin trong tài khoản…")
        self.query.setClearButtonEnabled(True)
        self.query.textChanged.connect(self._search)
        self.query.returnPressed.connect(self._deep_search)
        search_row.addWidget(self.query, 1)
        search = QPushButton("Tìm kiếm")
        search.setAccessibleName("Tìm kiếm toàn bộ tài khoản")
        set_button_variant(search, "primary")
        search.clicked.connect(self._deep_search)
        search_row.addWidget(search)
        root.addLayout(search_row)
        self.results = QListWidget()
        self.results.setMaximumHeight(160)
        self.results.itemClicked.connect(self._open_result)
        self.results.itemActivated.connect(self._open_result)
        self.results.hide()
        root.addWidget(self.results)
        grid = QGridLayout()
        grid.setSpacing(14)
        root.addLayout(grid)
        root.addStretch(1)
        self.cards = {}
        cards = (
            (PROFILE, "THÔNG TIN CÁ NHÂN", profile_icon),
            (VEHICLES, "PHƯƠNG TIỆN & CHỖ ĐỖ", vehicle_icon),
            (BILLS, "HÓA ĐƠN", invoice_icon),
            (NOTICES, "THÔNG BÁO", notification_icon),
        )
        for i, (key, title, icon) in enumerate(cards):
            card = OverviewCard(title, icon())
            card.clicked.connect(lambda checked=False, page=key: self.shell.select_page(page))
            self.cards[key] = card
            grid.addWidget(card, i if phone else i // 2, 0 if phone else i % 2)
        grid.setColumnStretch(0, 1)
        if not phone:
            grid.setColumnStretch(1, 1)
            grid.setRowMinimumHeight(0, 245)
            grid.setRowMinimumHeight(1, 285)

        self.profile_image = label()
        avatar_size = 68 if phone else _PROFILE_IMAGE_SIZE
        self.profile_image.setFixedSize(avatar_size, avatar_size)
        self.profile_image.setObjectName("OverviewAvatar")
        self.profile_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.profile_name = label("", True)
        self.profile_name.setObjectName("OverviewProfileName")
        personal = QHBoxLayout()
        personal.setSpacing(12 if phone else 18)
        personal.addWidget(self.profile_image, 0, Qt.AlignmentFlag.AlignVCenter)
        contact = QVBoxLayout()
        contact.setSpacing(5)
        contact.setAlignment(Qt.AlignmentFlag.AlignTop)
        contact.addWidget(self.profile_name)
        self.profile_fields = {}
        for key in ("so_dien_thoai", "email", "ma_can_ho", "so_cccd", "trang_thai"):
            field = label()
            field.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
            self.profile_fields[key] = field
            contact.addWidget(field)
        personal.addLayout(contact, 1)
        self.cards[PROFILE].body.addLayout(personal)

        previews = self.cards[VEHICLES].body
        self.vehicle_previews = []
        for _ in range(2):
            tile = QFrame()
            tile.setObjectName("OverviewVehicle")
            row = QHBoxLayout(tile)
            row.setContentsMargins(9, 7, 9, 7)
            row.setSpacing(9)
            image, name, caption = label(), label("", True), label()
            image.setObjectName("OverviewVehicleImage")
            image.setFixedSize(*_PREVIEW_SIZE)
            image.setAlignment(Qt.AlignmentFlag.AlignCenter)
            row.addWidget(image, 0, Qt.AlignmentFlag.AlignVCenter)
            details = QVBoxLayout()
            details.setSpacing(3)
            details.addWidget(name)
            details.addWidget(caption)
            row.addLayout(details, 1)
            status = _status_label()
            status.setObjectName("OverviewVehicleStatus")
            if phone:
                details.addWidget(status, 0, Qt.AlignmentFlag.AlignLeft)
            else:
                row.addWidget(status, 0, Qt.AlignmentFlag.AlignVCenter)
            previews.addWidget(tile)
            self.vehicle_previews.append((tile, image, name, caption, status))
        self.empty_vehicles = label("Chưa có phương tiện")
        self.empty_vehicles.setObjectName("OverviewNote")
        self.cards[VEHICLES].body.addWidget(self.empty_vehicles)
        self.total = label()
        self.total.setObjectName("OverviewTotal")
        self.bill = label()
        bill_body = self.cards[BILLS].body
        bill_body.parentWidget().setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, False)
        bill_body.addWidget(self.total)
        bill_body.addWidget(self.bill)
        self.invoice_action = QPushButton()
        set_button_variant(self.invoice_action, "primary", "sm")
        self.invoice_action.clicked.connect(self._open_displayed_invoice)
        bill_body.addWidget(self.invoice_action)
        self.bill_history = label()
        self.bill_history.setObjectName("OverviewBillHistory")
        bill_body.addWidget(self.bill_history)

        self.mail = []
        self._notice_rows = []
        bell = notification_icon().pixmap(18, 18)
        for _ in range(3):
            entry = QFrame()
            entry.setObjectName("OverviewNotice")
            row = QHBoxLayout(entry)
            row.setContentsMargins(0, 5, 0, 6)
            row.setSpacing(9)
            icon = QLabel()
            icon.setObjectName("OverviewNoticeIcon")
            icon.setFixedSize(31, 31)
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon.setPixmap(bell)
            row.addWidget(icon, 0, Qt.AlignmentFlag.AlignVCenter)
            title, meta = label("", True), label()
            meta.setObjectName("OverviewNote")
            details = QVBoxLayout()
            details.setSpacing(3)
            details.addWidget(title)
            details.addWidget(meta)
            row.addLayout(details, 1)
            badge = _status_label()
            row.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
            self.cards[NOTICES].body.addWidget(entry)
            self.mail.append((title, meta))
            self._notice_rows.append((entry, icon, badge))
        self._render()
        self.timer = QTimer(self)
        self.timer.setInterval(30000)
        self.timer.timeout.connect(self._refresh_notices)
        self.timer.start()

    def _fetch(self, action, payload=None):
        if self.client and self.client.is_connected():
            result = self.client.call(action, payload or {})
            if result.get("ok"):
                return result.get("data") or {}
        return None

    def _refresh_notices(self):
        if self.isVisible():
            data = self._fetch(Actions.NOTIFY_MY_INBOX, {"auto_ack": False, "periodic_refresh": True})
            if data is not None:
                self.set_notices(data.get("items") or [])
                self.shell.set_unread_count(data.get("unread_count") or 0)

    def refresh_data(self):
        profile = self._fetch(Actions.AUTH_GET_PROFILE)
        vehicles = self._fetch(Actions.VEHICLE_RESIDENT_LIST)
        bills = self._fetch(Actions.BILLING_MY_INVOICES)
        inbox = self._fetch(Actions.NOTIFY_MY_INBOX, {"auto_ack": False})
        if profile is not None:
            self.profile = profile.get("profile") or self.profile
        if vehicles is not None:
            self.vehicles = vehicles.get("vehicles") or []
            self.requests = vehicles.get("requests") or []
        if bills is not None:
            self._bills_loaded = True
            self.invoices = bills.get("items") or []
        if inbox is not None:
            self.set_notices(inbox.get("items") or [])
            self.shell.set_unread_count(inbox.get("unread_count") or 0)
        self._extra_index = []
        self._render()
        self._search()

    def set_notices(self, items):
        self.notices = sorted(items, key=lambda n: (str(n.get("thoi_gian_gui") or ""),
                              n.get("ma_thong_bao") or 0), reverse=True)
        for i, (title, meta) in enumerate(self.mail):
            entry, icon, badge = self._notice_rows[i]
            n = self.notices[i] if i < len(self.notices) else {}
            title.setText(n.get("tieu_de") or ("Chưa có thông báo" if i == 0 else ""))
            meta.setText(f"{date_text(n.get('thoi_gian_gui'))} · {NOTICE_TYPES.get(n.get('loai_thong_bao'), '')}" if n else "")
            entry.setVisible(bool(n) or i == 0)
            icon.setVisible(bool(n))
            meta.setVisible(bool(n))
            level = n.get("muc_do")
            if level in ("quan_trong", "khan_cap"):
                chip = LEVELS[level]
                foreground = "#805619" if level == "quan_trong" else LEVEL_COLORS[level][1]
            else:
                chip = "Chưa đọc" if n and not n.get("da_doc") else ""
                foreground = "#1F6F54"
            badge.setText(chip)
            badge.setStyleSheet(f"color: {foreground};")
            badge.setVisible(bool(chip))
        self._search()

    def _render(self):
        p = self.profile
        name = p.get("ho_ten") or self.shell.ho_ten
        self.shell.set_page_title("resident_overview", f"Xin chào, {name}")
        if name != self.shell.ho_ten:
            self.shell.ho_ten = name
            self.shell.setWindowTitle(f"Smart Parking Chung cư Đào Tiên — {name}")
        size = self.profile_image.width()
        pix = photo(p.get("anh_dai_dien"), size, size, size / 2)
        if pix.isNull():
            self.profile_image.setText(name[:1].upper())
        else:
            self.profile_image.setPixmap(pix)
        self.profile_name.setText(name)
        account_status = {"hoat_dong": "Hoạt động", "tam_khoa": "Tạm khóa"}.get(p.get("trang_thai"), "—")
        fields = {
            "so_dien_thoai": p.get("so_dien_thoai") or "",
            "email": p.get("email") or "",
            "ma_can_ho": f"Căn hộ: {p.get('ma_can_ho') or '—'}",
            "so_cccd": f"CCCD: {p.get('so_cccd') or '—'}",
            "trang_thai": f"Trạng thái: {account_status}",
        }
        for key, field in self.profile_fields.items():
            field.setText(str(fields[key]))
            field.setVisible(bool(fields[key]))
        self._render_vehicle_previews()
        self._render_bills()
        self.set_notices(self.notices)

    def _render_bills(self):
        unpaid = [i for i in self.invoices if i.get("trang_thai_hoa_don") != "da_thanh_toan"]
        invoice = next(iter(unpaid or self.invoices), None)
        self._displayed_invoice = invoice
        self.total.setVisible(invoice is not None)
        self.invoice_action.setVisible(invoice is not None)
        if invoice is not None:
            self.invoice_action.setText("Thanh toán ngay" if unpaid else "Xem chi tiết")
            self.total.setText(_fmt_vnd(invoice.get("tong_tien_phai_thu")))
            status = BILL_STATUS.get(invoice.get("trang_thai_hoa_don"), "—")
            self.bill.setText(f"{invoice_name(invoice)}\nHạn thanh toán: {due_date(invoice)} · {status}")
        else:
            self.bill.setText("Chưa có hóa đơn" if self._bills_loaded else "Chưa tải được hóa đơn")

        previous = next((row for row in self.invoices if row is not invoice), None)
        self.bill_history.setVisible(previous is not None)
        if previous is not None:
            status = BILL_STATUS.get(previous.get("trang_thai_hoa_don"), "—")
            amount = _fmt_vnd(previous.get("tong_tien_phai_thu"))
            self.bill_history.setText(f"Lịch sử hóa đơn\n{invoice_name(previous)} · {amount}\n{status}")

    def _open_displayed_invoice(self):
        invoice = self._displayed_invoice
        if invoice is None:
            return
        self.shell.select_page(BILLS)
        bills = self.shell.get_page(BILLS)
        if invoice.get("trang_thai_hoa_don") == "da_thanh_toan":
            bills.controller._open_detail(invoice)
        else:
            bills._open_payment(invoice)

    def _render_vehicle_previews(self):
        self.empty_vehicles.setVisible(not self.vehicles)
        for index, (tile, image, name, caption, state) in enumerate(self.vehicle_previews):
            if index >= len(self.vehicles):
                tile.hide()
                continue
            vehicle = self.vehicles[index]
            tile.show()
            path = (vehicle.get("ho_so_xe") or {}).get("anh_xe")
            key = (vehicle.get("ma_phuong_tien"), path)
            if path and key not in self._image_cache and self.client and self.client.is_connected():
                response = SlotPickerController(self.client).registration_image(key[0], path)
                data = response.get("data") or {}
                if response.get("ok") and data.get("image_base64"):
                    self._image_cache[key] = photo(data["image_base64"], *_PREVIEW_SIZE, 9)
            pixmap = self._image_cache.get(key)
            if pixmap is None or pixmap.isNull():
                image.setText("Chưa có ảnh")
            else:
                image.setPixmap(pixmap)

            kind = TYPES.get(vehicle.get("ma_loai_xe"), "Phương tiện")
            plate = vehicle.get("bien_so_xe") or "—"
            name.setText(f"{kind} · {vehicle.get('ten_hang_dong_xe') or '—'} · {plate}")
            status = "Đang đỗ" if vehicle.get("dang_trong_bai") else "Ngoài bãi"
            if vehicle.get("trang_thai_xe") != "dang_hoat_dong":
                status = VEHICLE_STATUS.get(vehicle.get("trang_thai_xe"), status)
            caption.setText(f"Chỗ đỗ: {location(vehicle)}")
            state.setText(status)
            state.setProperty("parked", status == "Đang đỗ")
            state.style().unpolish(state)
            state.style().polish(state)

    def _records(self):
        yield PROFILE, "Thông tin cá nhân · " + str(self.profile.get("ho_ten") or ""), dict(
            self.profile, labels="Họ tên · Tên đăng nhập · Số điện thoại · Email · Căn hộ · CCCD · Căn cước công dân · Địa chỉ · Trạng thái · Ảnh đại diện")
        for key, name in ((VEHICLES, "Phương tiện & chỗ đỗ"), (LOOKUP, "Định vị xe"),
                          (BILLS, "Hóa đơn"), (NOTICES, "Thông báo"), (PROFILE, "Đổi mật khẩu")):
            yield key, name, {}
        for v in self.vehicles:
            yield VEHICLES, f"{TYPES.get(v.get('ma_loai_xe'), '')} · {v.get('bien_so_xe')} · {location(v)}", dict(
                v, trang_thai=VEHICLE_STATUS.get(v.get("trang_thai_xe")), vi_tri="Đang đỗ trong bãi" if v.get("dang_trong_bai") else "Ngoài bãi")
        for req in self.requests:
            yield VEHICLES, f"{_REQ_TYPE_LABELS.get(req.get('loai_yeu_cau'), '')} · {req.get('bien_so_xe')} · {REQUEST_STATUS.get(req.get('trang_thai_duyet'), '')}", req
        for i in self.invoices:
            yield BILLS, f"#{i['ma_hoa_don']} · {invoice_name(i)} · {_fmt_vnd(i.get('tong_tien_phai_thu'))} · {due_date(i)} · {BILL_STATUS.get(i.get('trang_thai_hoa_don'), '')}", i
        for n in self.notices:
            yield NOTICES, f"{n.get('tieu_de')} · {date_text(n.get('thoi_gian_gui'))} · {NOTICE_TYPES.get(n.get('loai_thong_bao'), '')}", dict(
                n, muc_do=LEVELS.get(n.get("muc_do")), trang_thai="Đã đọc" if n.get("da_doc") else "Chưa đọc")
        yield from self._extra_index

    def _deep_search(self):
        if self.query.text().strip():
            self._extra_index = []
            lookup = self._fetch(Actions.VEHICLE_RESIDENT_LOOKUP)
            for v in (lookup or {}).get("vehicles", []):
                self._extra_index.append((LOOKUP, f"Định vị · {v['bien_so_xe']} · {location(v)}", v))
            for inv in self.invoices:
                detail = self._fetch(Actions.BILLING_GET_INVOICE_DETAIL, {"ma_hoa_don": inv["ma_hoa_don"]})
                if detail:
                    self._extra_index.append((BILLS, f"Chi tiết #{inv['ma_hoa_don']} · {invoice_name(inv)}", dict(inv, detail=detail)))
        self._search()

    def _search(self):
        terms = plain(self.query.text()).split()
        self.results.clear()
        self.results.setVisible(bool(terms))
        if not terms:
            return
        for key, title, record in self._records():
            haystack = plain(title + " " + searchable(record) + " " + str((record.get("ho_so_xe") or {}).get("ghi_chu") or ""))
            if all(term in haystack for term in terms):
                item = QListWidgetItem(title)
                item.setData(Qt.ItemDataRole.UserRole, (key, record))
                self.results.addItem(item)
        if not self.results.count():
            self.results.addItem("Không tìm thấy thông tin phù hợp")

    def _open_result(self, item):
        result = item.data(Qt.ItemDataRole.UserRole)
        if not result:
            return
        key, record = result
        self.shell.select_page(key)
        page = self.shell.get_page(key)
        if key == NOTICES and record:
            page.open_notice(record)
        elif key == BILLS and record:
            page.controller._open_detail(record)
        elif key == LOOKUP and record:
            page.select_vehicle(record.get("ma_phuong_tien"))
        elif key == VEHICLES and record:
            for combo in page.filters:
                combo.setCurrentIndex(0)
            page.search.setText(record["bien_so_xe"])
            if "ma_yeu_cau_xe" in record:
                page.show_request(record)
            else:
                page.tabs.setCurrentIndex(0)
                page.show_vehicle(record)
