from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QImage, QPalette
from PySide6.QtWidgets import QApplication, QFileDialog, QLabel, QPushButton, QScrollArea, QToolButton

from client.composition import create_main_window
from modules.core_network.shared.protocol import Actions
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.monitoring_notify_stats.client.views.resident_notify_view import ResidentNotifyView


def test_resident_phone_layout_fits_all_pages_and_keeps_mobile_navigation(qtbot):
    window = create_main_window({"vai_tro": "cu_dan", "user": {
        "ho_ten": "Nguyễn Văn Biên", "ma_can_ho": "A1-01", "email": "bien@example.test",
    }}, phone_mode=True)
    qtbot.addWidget(window)
    fixed_size = window.size()
    assert fixed_size.height() % 13 == 0
    old_width = fixed_size.height() * 6 // 13
    available_width = window.screen().availableGeometry().width() - 24
    assert fixed_size.width() == min(round(old_width * 1.10), max(1, available_width))
    assert window.minimumSize() == window.maximumSize() == fixed_size
    for delta in (-48, 48):
        window.resize(fixed_size + QSize(delta, delta))
        assert window.size() == fixed_size
    window.show()
    overview = window.get_page("resident_overview")
    assert window.lbl_topbar_title.text() == "Xin chào, Nguyễn Văn Biên"
    assert window.btn_logout.parent() is window.topbar
    assert not window.btn_logout.icon().isNull()
    assert window.sidebar.y() > window.topbar.y()
    cards = list(overview.cards.values())
    assert len({card.x() for card in cards}) == 1
    assert all(top.geometry().bottom() < bottom.y() for top, bottom in zip(cards, cards[1:]))
    for key, button in window._nav_buttons.items():
        assert isinstance(button, QToolButton)
        assert button.font().family() == "Times New Roman"
        assert not button.icon().isNull()
        qtbot.mouseClick(button, Qt.MouseButton.LeftButton)
        QApplication.processEvents()
        page = window.get_page(key)
        assert window.stack.currentWidget() is page
        assert page.width() == fixed_size.width()
        for scroll in page.findChildren(QScrollArea, "ResidentPageScroll"):
            assert scroll.widget().width() <= scroll.viewport().width(), key
    with qtbot.waitSignal(window.logout_requested, timeout=1000):
        qtbot.mouseClick(window.btn_logout, Qt.MouseButton.LeftButton)


def test_overview_orders_notices_by_date_and_navigates():
    app = QApplication.instance() or QApplication([])
    window = create_main_window({"vai_tro": "cu_dan", "ho_ten": "Minh An"})
    overview = window.get_page("resident_overview")
    inbox = window.get_page("3.6_notify")
    items = [{"ma_thong_bao": i, "tieu_de": f"Thư {i}", "thoi_gian_gui": f"2026-12-0{i}",
              "loai_thong_bao": "khan_cap" if i == 1 else "bao_tri_ky_thuat"} for i in range(1, 6)]
    inbox.apply_inbox_data({"items": items, "unread_count": 5})
    assert [title.text() for title, meta in overview.mail] == ["Thư 5", "Thư 4", "Thư 3"]
    assert "05/12/2026" in overview.mail[0][1].text()
    overview.cards["3.6_notify"].click()
    assert window.stack.currentWidget() is inbox
    assert window.btn_logout.parent() is window.sidebar
    window.close()


def test_overview_previews_two_registered_vehicles_even_if_they_share_a_type(qtbot):
    window = create_main_window({"vai_tro": "cu_dan", "ho_ten": "Minh An"})
    qtbot.addWidget(window)
    window.show()
    overview = window.get_page("resident_overview")
    overview_button = window._nav_buttons["resident_overview"]
    assert not overview_button.icon().isNull()
    assert overview_button.iconSize() == window._nav_buttons["3.2_my_vehicles"].iconSize()
    assert overview.empty_vehicles.isVisible()
    assert all(tile.isHidden() for tile, *_ in overview.vehicle_previews)

    overview.vehicles = [
        {"ma_phuong_tien": i, "ma_loai_xe": "O_TO", "ten_hang_dong_xe": name,
         "bien_so_xe": f"51H-123.0{i}", "trang_thai_xe": "dang_hoat_dong"}
        for i, name in enumerate(("Toyota", "Mazda", "Hyundai"), 1)
    ]
    overview._render_vehicle_previews()
    assert overview.empty_vehicles.isHidden()
    assert [name.text() for tile, _, name, *_ in overview.vehicle_previews if tile.isVisible()] == [
        "Ô tô · Toyota · 51H-123.01", "Ô tô · Mazda · 51H-123.02",
    ]
    first, second = (row[0] for row in overview.vehicle_previews)
    qtbot.waitUntil(lambda: second.y() > first.y())

    overview.vehicles = overview.vehicles[:1]
    overview._render_vehicle_previews()
    assert [tile.isVisible() for tile, *_ in overview.vehicle_previews] == [True, False]
    overview.cards["3.2_my_vehicles"].click()
    assert window.stack.currentWidget() is window.get_page("3.2_my_vehicles")


def test_overview_greets_resident_in_topbar_and_pays_the_displayed_invoice(qtbot, monkeypatch):
    window = create_main_window({"vai_tro": "cu_dan", "ho_ten": "Minh An"})
    qtbot.addWidget(window)
    window.show()
    overview = window.get_page("resident_overview")
    assert window.lbl_topbar_title.text() == "Xin chào, Minh An"
    assert not any(label.text().startswith("Tài khoản:") for label in window.sidebar.findChildren(QLabel))
    controls = [overview.query, overview.results]
    for area in (window.sidebar, window.topbar, overview):
        controls.extend(area.findChildren(QLabel))
        controls.extend(area.findChildren(QPushButton))
    assert {control.font().family() for control in controls} == {"Times New Roman"}
    assert overview.findChildren(QLabel, "OverviewAvatar") == [overview.profile_image]
    overview.profile["ho_ten"] = "Minh Anh"
    overview._render()
    assert window.lbl_topbar_title.text() == "Xin chào, Minh Anh"
    assert not overview.invoice_action.isVisible()

    outstanding = {"ma_hoa_don": 8, "ky_thu_thang_nam": "12/2026",
                   "tong_tien_phai_thu": 1320000, "trang_thai_hoa_don": "chua_thanh_toan"}
    paid = {"ma_hoa_don": 7, "ky_thu_thang_nam": "11/2026",
            "tong_tien_phai_thu": 1200000, "trang_thai_hoa_don": "da_thanh_toan"}
    overview.invoices = [outstanding, paid]
    overview._render_bills()
    assert overview.invoice_action.text() == "Thanh toán ngay"
    assert overview.invoice_action.isVisible() and overview.total.text() == "1.320.000 đ"
    assert "11/2026" in overview.bill_history.text()
    selected = []
    bills = window.get_page("3.5_bills")
    monkeypatch.setattr(bills, "_open_payment", selected.append)
    qtbot.mouseClick(overview.invoice_action, Qt.MouseButton.LeftButton)
    assert window.stack.currentWidget() is bills
    assert selected == [outstanding]
    window.select_page("resident_overview")
    assert window.lbl_topbar_title.text() == "Xin chào, Minh Anh"

    overview.invoices = [paid]
    overview._render_bills()
    assert overview.invoice_action.text() == "Xem chi tiết"
    details = []
    monkeypatch.setattr(bills.controller, "_open_detail", details.append)
    qtbot.mouseClick(overview.invoice_action, Qt.MouseButton.LeftButton)
    assert window.stack.currentWidget() is bills
    assert details == [paid] and selected == [outstanding]


def test_overview_aligns_profile_details_and_fits_badges_to_text(qtbot):
    profile = {"ho_ten": "Nguyễn Minh An", "ma_can_ho": "A101", "trang_thai": "hoat_dong",
               "so_dien_thoai": "0900000000", "email": "minhan@example.test"}
    window = create_main_window({"vai_tro": "cu_dan", "user": profile})
    qtbot.addWidget(window)
    window.resize(1180, 730)
    window.show()
    overview = window.get_page("resident_overview")
    overview.vehicles = [
        {"ma_phuong_tien": i, "ma_loai_xe": "O_TO", "bien_so_xe": f"51H-123.0{i}",
         "dang_trong_bai": i == 1, "trang_thai_xe": "dang_hoat_dong"}
        for i in (1, 2)
    ]
    overview._render_vehicle_previews()
    overview.set_notices([
        {"ma_thong_bao": 1, "tieu_de": "Lịch bảo trì", "muc_do": "binh_thuong", "da_doc": False},
        {"ma_thong_bao": 2, "tieu_de": "Thông báo mới", "muc_do": "quan_trong", "da_doc": True},
    ])
    QApplication.processEvents()

    assert overview.profile_image.width() == overview.profile_image.height() >= 120
    details = (overview.profile_name, *overview.profile_fields.values())
    assert all(item.isVisible() for item in details)
    assert len({item.x() for item in details}) == 1
    assert overview.profile_image.geometry().right() < overview.profile_name.x()
    assert all(item.height() >= item.fontMetrics().height() for item in details)
    assert all(top.geometry().bottom() < bottom.y() for top, bottom in zip(details, details[1:]))
    details_center = (details[0].y() + details[-1].geometry().bottom()) / 2
    assert abs(overview.profile_image.geometry().center().y() - details_center) <= 1

    badges = [row[-1] for row in overview.vehicle_previews]
    badges.extend(badge for _, _, badge in overview._notice_rows if badge.isVisible())
    assert {badge.text() for badge in badges} == {"Đang đỗ", "Ngoài bãi", "Quan trọng", "Chưa đọc"}
    assert len({badge.width() for badge in badges}) > 1
    assert all(badge.size() == badge.sizeHint() for badge in badges)
    assert all(not badge.wordWrap() for badge in badges)
    assert all(badge.fontMetrics().horizontalAdvance(badge.text()) <= badge.contentsRect().width()
               for badge in badges)
    assert all(badge.alignment() == Qt.AlignmentFlag.AlignCenter for badge in badges)
    assert {badge.text(): badge.palette().color(QPalette.ColorRole.WindowText).name() for badge in badges} == {
        "Đang đỗ": "#1f6f54", "Ngoài bãi": "#465e52",
        "Quan trọng": "#805619", "Chưa đọc": "#1f6f54",
    }
    heights = [card.height() for card in overview.cards.values()]
    window.resize(window.width(), window.height() + 130)
    QApplication.processEvents()
    assert [card.height() for card in overview.cards.values()] == heights

    vehicles = overview.cards["3.2_my_vehicles"]
    assert vehicles.focusPolicy() == Qt.FocusPolicy.TabFocus
    qtbot.mouseClick(vehicles, Qt.MouseButton.LeftButton)
    assert window.stack.currentWidget() is window.get_page("3.2_my_vehicles")
    window.select_page("resident_overview")
    assert not vehicles.hasFocus()


def test_resident_profile_uses_icon_and_keeps_inbox_in_navigation(qtbot):
    window = create_main_window({"vai_tro": "cu_dan", "user": {
        "vai_tro": "cu_dan", "ho_ten": "Nguyễn Minh An",
        "ten_dang_nhap": "cudan_demo", "ma_can_ho": "A101",
    }})
    qtbot.addWidget(window)
    window.show()

    profile_button = window._nav_buttons["3.1_profile"]
    profile_button.click()
    profile = window.get_page("3.1_profile")
    assert profile.isVisible()
    assert not profile_button.icon().isNull() and not profile.avatar.icon().isNull()
    assert profile.avatar.width() == profile.avatar.height() == 70
    assert profile._profile_name.text() == "Nguyễn Minh An"
    assert profile.lbl_unit.text() == "A101"
    QApplication.processEvents()
    assert profile.profile_card.title_label.text() == ""
    assert profile.profile_card.geometry().top() == profile.pw_card.geometry().top()
    assert profile.profile_card.height() == profile.pw_card.height()
    assert not hasattr(profile, "role_badge") and not hasattr(profile, "btn_refresh")
    assert all(control.isHidden() for control in (
        window.role_badge, window.lbl_socket_dot, window.lbl_socket_status, window.btn_bell,
    ))

    window.toggle_sidebar()
    QApplication.processEvents()
    collapse_center = window.btn_collapse.mapTo(window.sidebar, window.btn_collapse.rect().center())
    assert collapse_center.x() == window.sidebar.rect().center().x()
    logout = window.btn_logout
    assert logout.text() == "" and not logout.icon().isNull()
    assert logout.iconSize() == profile_button.iconSize()
    assert logout.toolTip() == logout.accessibleName() == "Đăng xuất"
    window.toggle_sidebar()
    assert logout.text() == "Đăng xuất"
    window.toggle_sidebar()
    assert profile_button.text() == "" and not profile_button.icon().isNull()
    vehicles_button = window._nav_buttons["3.2_my_vehicles"]
    assert vehicles_button.text() == "" and not vehicles_button.icon().isNull()
    assert vehicles_button.iconSize() == profile_button.iconSize()
    vehicles_button.click()
    assert window.stack.currentWidget() is window.get_page("3.2_my_vehicles")
    location_button = window._nav_buttons["3.4_track_vehicle"]
    assert location_button.text() == "" and not location_button.icon().isNull()
    assert location_button.iconSize() == profile_button.iconSize()
    location_button.click()
    assert window.stack.currentWidget() is window.get_page("3.4_track_vehicle")
    notices_button = window._nav_buttons["3.6_notify"]
    assert notices_button.text() == "" and not notices_button.icon().isNull()
    assert notices_button.iconSize() == profile_button.iconSize()
    notices_button.click()
    assert window.stack.currentWidget() is window.get_page("3.6_notify")


def test_profile_keeps_avatar_preview_when_server_does_not_confirm_save(qtbot, monkeypatch, tmp_path):
    class OlderServer:
        def is_connected(self):
            return True

        def call(self, action, payload):
            assert action == Actions.AUTH_UPDATE_PROFILE
            assert payload.get("anh_dai_dien")
            return {"ok": True, "data": {"profile": {"vai_tro": "cu_dan"}}}

    path = tmp_path / "avatar.png"
    image = QImage(32, 32, QImage.Format.Format_RGB32)
    image.fill(0x005599)
    assert image.save(str(path))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(path), ""))
    window = create_main_window({"vai_tro": "cu_dan"})
    qtbot.addWidget(window)
    window.show()
    window.select_page("3.1_profile")
    profile = window.get_page("3.1_profile")
    profile.controller.socket_client = OlderServer()
    profile.avatar.click()
    preview = profile.avatar.icon().cacheKey()
    selected = profile.pending_avatar

    profile.btn_save_profile.click()
    assert profile.pending_avatar == selected
    assert profile.avatar.icon().cacheKey() == preview
    assert "anh_dai_dien" not in profile._profile
    toast = profile.findChild(ToastNotification, "TopToast")
    assert "khởi động lại Server" in toast.findChild(QLabel).text()
    assert toast.y() < 0
    qtbot.waitUntil(lambda: toast.y() == 18)
    assert "border-radius: 12px" in toast.styleSheet()

    def toast_is_centered():
        return abs(toast.mapTo(window, toast.rect().center()).x() - window.rect().center().x()) <= 1

    assert toast_is_centered()
    window.resize(window.width() + 120, window.height())
    qtbot.waitUntil(toast_is_centered)
    window.toggle_sidebar()
    qtbot.waitUntil(toast_is_centered)


def test_profile_toast_fits_short_message_and_wraps_long_message(qtbot):
    window = create_main_window({"vai_tro": "cu_dan"})
    qtbot.addWidget(window)
    window.show()
    window.select_page("3.1_profile")
    profile = window.get_page("3.1_profile")

    short_message = "Đã lưu thông tin hồ sơ cá nhân."
    profile.controller._show_save_result(short_message, "success")
    toast = profile.findChild(ToastNotification, "TopToast")
    label = toast.findChild(QLabel)
    assert label.text() == short_message
    assert not label.wordWrap()
    assert label.contentsRect().width() >= label.fontMetrics().horizontalAdvance(short_message)
    assert label.height() < 2 * label.fontMetrics().lineSpacing()
    toast.close()

    long_message = "Vui lòng kiểm tra lại thông tin trước khi lưu. " * 8
    profile.controller._show_save_result(long_message, "danger")
    toast = next(toast for toast in profile.findChildren(ToastNotification, "TopToast") if toast.isVisible())
    label = toast.findChild(QLabel)
    assert label.wordWrap()
    assert label.height() >= 2 * label.fontMetrics().lineSpacing()
    assert label.width() < label.fontMetrics().horizontalAdvance(long_message)


def assert_top_toast(host, message, qtbot, *, wrap=False):
    toasts = host.findChildren(ToastNotification, "TopToast", Qt.FindChildOption.FindDirectChildrenOnly)
    toast = next(toast for toast in toasts if toast.isVisible())
    label = toast.findChild(QLabel)
    assert label.text() == message
    if wrap is not None:
        assert label.wordWrap() == wrap
    assert "border-radius: 12px" in toast.styleSheet()
    assert toast.y() < 0
    qtbot.waitUntil(lambda: toast.y() == 18)
    window = host.window()
    assert abs(toast.mapTo(window, toast.rect().center()).x() - window.rect().center().x()) <= 1


def test_resident_password_change_uses_top_toast(qtbot):
    class PasswordServer:
        def __init__(self):
            self.ok = False

        def is_connected(self):
            return True

        def call(self, action, payload):
            assert action == Actions.AUTH_CHANGE_PASSWORD
            return {"ok": self.ok, "error": "Mật khẩu hiện tại không đúng."}

    window = create_main_window({"vai_tro": "cu_dan"})
    qtbot.addWidget(window)
    window.show()
    window.select_page("3.1_profile")
    profile = window.get_page("3.1_profile")
    server = PasswordServer()
    profile.controller.socket_client = server
    profile.txt_old_pw.setText("example-password")
    profile.btn_change_pw.click()
    assert_top_toast(profile, "Mật khẩu hiện tại không đúng.", qtbot)
    assert profile.txt_old_pw.text()
    server.ok = True
    profile.btn_change_pw.click()
    assert_top_toast(profile, "Đổi mật khẩu thành công.", qtbot)
    assert not profile.txt_old_pw.text()
    assert profile.lbl_pw_msg.isHidden()


def test_resident_registration_uses_top_toast(qtbot, monkeypatch):
    from modules.vehicle_slots.client.views.vehicle_view import VehicleRequestDialog

    class VehicleServer:
        def is_connected(self):
            return True

        def call(self, action, payload, **kwargs):
            if action == Actions.VEHICLE_RESIDENT_LIST:
                options = {
                    "car_zones": [{"code": "OTO_A", "label": "Hầm A"}],
                    "O_TO": [{"code": "A-01", "label": "Hầm A", "zone_code": "OTO_A"}],
                }
                return {"ok": True, "data": options if payload.get("slot_options") else {}}
            assert action == Actions.VEHICLE_SUBMIT_REQUEST
            assert payload["cho_dang_ky"] == "A-01"
            return {"ok": True}

    def complete_dialog(dialog):
        dialog.show()
        dialog._submit()
        assert_top_toast(dialog, "Vui lòng kiểm tra biển số và hãng xe.", qtbot, wrap=None)
        dialog.txt_plate.setText("51H-123.45")
        dialog.txt_brand.setText("Xe thử nghiệm")
        dialog.vehicle_image = "image"
        dialog.images = ["document"]
        dialog._submit()
        assert_top_toast(dialog, "Vui lòng chọn hầm ô tô.", qtbot)
        dialog.garage.setCurrentIndex(0)
        dialog.slots.setCurrentIndex(0)
        dialog._submit()
        return dialog.result()

    monkeypatch.setattr(VehicleRequestDialog, "exec", complete_dialog)
    window = create_main_window({"vai_tro": "cu_dan"})
    qtbot.addWidget(window)
    window.show()
    window.select_page("3.2_my_vehicles")
    vehicles = window.get_page("3.2_my_vehicles")
    vehicles.controller.socket_client = VehicleServer()
    vehicles.btn_register.click()
    assert_top_toast(vehicles, "Đã gửi yêu cầu đăng ký xe.", qtbot)
    assert vehicles.tabs.currentIndex() == 1


def test_vehicle_request_photo_tiles_preview_and_replace(qtbot, monkeypatch, tmp_path):
    from modules.vehicle_slots.client.views.vehicle_view import VehicleRequestDialog

    paths = []
    for index, color in enumerate((0x005599, 0x008855, 0x883355)):
        image = QImage(96, 64, QImage.Format.Format_RGB32)
        image.fill(color)
        path = tmp_path / f"photo-{index}.png"
        assert image.save(str(path))
        paths.append(str(path))

    vehicle_picks = iter([paths[0], paths[1], ""])
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (next(vehicle_picks), ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: (paths[1:], ""))
    dialog = VehicleRequestDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog.btn_photo.size() == dialog.btn_docs.size()
    assert dialog.btn_photo.width() == dialog.btn_photo.height()
    assert dialog.btn_photo.mapTo(dialog, dialog.btn_photo.rect().center()).y() == (
        dialog.btn_docs.mapTo(dialog, dialog.btn_docs.rect().center()).y()
    )
    assert dialog.btn_photo.text() and dialog.btn_docs.text()
    assert dialog.btn_photo.icon().isNull() and dialog.btn_docs.icon().isNull()

    dialog.btn_photo.click()
    first_photo = dialog.vehicle_image
    assert first_photo and not dialog.btn_photo.text() and not dialog.btn_photo.icon().isNull()
    dialog.btn_photo.click()
    assert dialog.vehicle_image != first_photo
    dialog.btn_photo.click()
    assert dialog.vehicle_image and not dialog.btn_photo.text()

    dialog.btn_docs.click()
    assert not dialog.btn_docs.text() and not dialog.btn_docs.icon().isNull()
    payload = dialog.get_payload()
    assert payload["cavet_image_base64"] == dialog.images[0]
    assert payload["anh_cavet_bo_sung"] == dialog.images[1:]
    assert len(payload["anh_cavet_bo_sung"]) == 1


def test_resident_purchase_submits_a_slot_request_without_registering_vehicle(qtbot, monkeypatch):
    from modules.vehicle_slots.client.views.vehicle_view import VehicleRequestDialog

    class Server:
        def is_connected(self):
            return True

        def call(self, action, payload, **kwargs):
            if action == Actions.VEHICLE_RESIDENT_LIST:
                if payload.get("slot_options"):
                    assert not payload["moving"]
                    if payload.get("buying"):
                        options = {"O_TO": [{"code": "B-02", "label": "Hầm B"}]}
                    else:
                        options = {"O_TO": [{"code": "A-01", "label": "Hầm A", "prepaid": True}]}
                    return {"ok": True, "data": options}
                return {"ok": True, "data": {"extra_slot_requests": [{
                    "nhu_cau_vi_tri": "B-02", "trang_thai_duyet": "cho_duyet",
                }]}}
            if action == Actions.SLOT_REQUEST_RESIDENT_DATA:
                return {"ok": True, "data": {"pricing": {"cho_oto_mua_them": 1800000}}}
            assert action == Actions.SLOT_REQUEST_SUBMIT
            assert payload == {"ma_vi_tri": "B-02", "ly_do_mua_them": "Ô dự phòng"}
            return {"ok": True}

    def complete_dialog(dialog):
        assert not dialog.buying
        dialog.txt_plate.setText("75C-123.45")
        dialog.garage.setCurrentIndex(dialog.garage.findText("Hầm A"))
        dialog.slots.setCurrentIndex(dialog.slots.findData("A-01"))
        dialog.select_purchase()
        assert dialog.txt_plate.isHidden() and dialog.photo_panel.isHidden()
        assert dialog.garage.findText("Hầm A") == -1
        dialog.garage.setCurrentIndex(dialog.garage.findText("Hầm B"))
        dialog.slots.setCurrentIndex(dialog.slots.findData("B-02"))
        dialog.purchase_reason.setText("Ô dự phòng")
        dialog.mode.setCurrentIndex(0)
        assert dialog.txt_plate.text() == "75C-123.45"
        assert dialog.slots.currentData() == "A-01"
        dialog.select_purchase()
        assert dialog.slots.currentData() == "B-02"
        dialog.save.click()
        return dialog.result()

    monkeypatch.setattr(VehicleRequestDialog, "exec", complete_dialog)
    window = create_main_window({"vai_tro": "cu_dan"})
    qtbot.addWidget(window)
    window.show()
    window.select_page("3.2_my_vehicles")
    vehicles = window.get_page("3.2_my_vehicles")
    vehicles.controller.socket_client = Server()
    vehicles.btn_register.click()
    assert_top_toast(vehicles, "Đã gửi yêu cầu mua thêm ô đỗ.", qtbot)
    assert vehicles.tabs.currentIndex() == 1
    assert vehicles.tbl_requests.item(0, 2).text() == "B-02"
    assert vehicles.tbl_requests.item(0, 4).text() == "Chờ duyệt"


def test_vehicle_details_share_photo_tiles_and_edit_preserves_stored_photos(qtbot, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QDialog, QPushButton
    from modules.monitoring_notify_stats.client.theme.resident_media import image_upload
    from modules.vehicle_slots.client.views.vehicle_view import ResidentVehicleView, VehiclePhotoPanel, VehicleRequestDialog

    path = tmp_path / "stored.png"
    image = QImage(64, 48, QImage.Format.Format_RGB32)
    image.fill(0x203060)
    assert image.save(str(path))
    encoded = image_upload(str(path))

    class Server:
        def is_connected(self):
            return True

        def call(self, action, payload, **kwargs):
            if action == Actions.VEHICLE_GET_CAVET:
                return {"ok": True, "data": {"image_base64": encoded}}
            assert action == Actions.VEHICLE_RESIDENT_LIST and payload["moving"]
            return {"ok": True, "data": {"car_zones": [{"code": "OTO_A", "label": "Hầm A"}]}}

    buttons_seen = {}

    def inspect_dialog(dialog):
        if isinstance(dialog, VehicleRequestDialog):
            assert not dialog.btn_photo.icon().isNull() and not dialog.btn_docs.icon().isNull()
            assert "anh_xe_base64" not in dialog.get_payload()
            assert "cavet_image_base64" not in dialog.get_payload()
            buttons_seen["edit"] = True
        else:
            tile = dialog.findChild(VehiclePhotoPanel)
            for button in (tile.btn_photo, tile.btn_docs):
                assert button.width() == button.height() and not button.icon().isNull()
            buttons = {button.text(): button for button in dialog.findChildren(QPushButton)}
            buttons_seen[dialog.windowTitle()] = set(buttons)
            assert "Mua thêm ô đỗ" not in buttons
            if "Cập nhật" in buttons:
                buttons["Cập nhật"].click()
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(QDialog, "exec", inspect_dialog)
    view = ResidentVehicleView(socket_client=Server())
    qtbot.addWidget(view)
    vehicle = {"ma_phuong_tien": 1, "bien_so_xe": "75C-123.45", "ma_loai_xe": "O_TO",
               "ma_vi_tri_co_dinh": "A-01", "ma_khu_vuc_phan_cong": "OTO_A",
               "duong_dan_cavet": "cavet.jpg", "ho_so_xe": {"anh_xe": "car.jpg"}}
    view.set_data({"vehicles": [dict(vehicle, trang_thai_xe="dang_hoat_dong")]})
    view._detail(0, 0)
    assert buttons_seen["edit"]
    active_buttons = buttons_seen["Chi tiết phương tiện · 75C-123.45"]
    assert "Ngừng hoạt động" in active_buttons and "Xóa xe" not in active_buttons
    view.set_data({"vehicles": [dict(vehicle, trang_thai_xe="ngung_hoat_dong")]})
    view._detail(0, 0)
    inactive_buttons = buttons_seen["Chi tiết phương tiện · 75C-123.45"]
    assert {"Hoạt động trở lại", "Xóa xe"} <= inactive_buttons


def test_vehicle_filters_limit_history_and_both_table_headers_are_fixed(qtbot):
    from PySide6.QtWidgets import QHeaderView
    from modules.vehicle_slots.client.views.vehicle_view import ResidentVehicleView

    view = ResidentVehicleView()
    qtbot.addWidget(view)
    view.set_data({
        "vehicles": [
            {"ma_phuong_tien": 1, "bien_so_xe": "75C-123.45", "ma_loai_xe": "O_TO", "trang_thai_xe": "dang_hoat_dong"},
            {"ma_phuong_tien": 2, "bien_so_xe": "59A1-123.45", "ma_loai_xe": "XE_MAY", "trang_thai_xe": "cho_duyet"},
        ],
        "requests": [
            {"ma_yeu_cau_xe": 11, "ma_phuong_tien": 1, "bien_so_xe": "75C-123.45", "ma_loai_xe": "O_TO",
             "trang_thai_xe": "dang_hoat_dong", "trang_thai_duyet": "da_duyet"},
            {"ma_yeu_cau_xe": 12, "ma_phuong_tien": 2, "bien_so_xe": "59A1-123.45", "ma_loai_xe": "XE_MAY",
             "trang_thai_xe": "cho_duyet", "trang_thai_duyet": "cho_duyet"},
        ],
        "extra_slot_requests": [{"ma_yeu_cau_cho": 13, "nhu_cau_vi_tri": "B-02", "trang_thai_duyet": "cho_duyet"}],
        "quota": {"fixed_slots": 1, "extra_slots": 2},
    })
    assert view.tbl_vehicles.columnCount() == 7
    assert view.counts[2].lbl_sub.text() == "1 ô cố định + 2 ô mua thêm"
    for table in (view.tbl_vehicles, view.tbl_requests):
        header = table.horizontalHeader()
        assert not header.sectionsMovable()
        assert all(header.sectionResizeMode(i) == QHeaderView.ResizeMode.Fixed for i in range(header.count()))
        alignment = header.defaultAlignment() & Qt.AlignmentFlag.AlignHorizontal_Mask
        for column in range(table.columnCount()):
            assert table.item(0, column).textAlignment() & Qt.AlignmentFlag.AlignHorizontal_Mask == alignment
    view.show()
    for tab, table in enumerate((view.tbl_vehicles, view.tbl_requests)):
        view.tabs.setCurrentIndex(tab)
        view.resize(1150, 650)
        qtbot.waitUntil(lambda: table.horizontalHeader().length() == table.viewport().width())
        original_widths = [table.columnWidth(column) for column in range(table.columnCount())]
        view.resize(1450, 650)
        qtbot.waitUntil(lambda: table.horizontalHeader().length() == table.viewport().width()
                        and table.columnWidth(0) > original_widths[0])
        assert all(table.columnWidth(column) > width for column, width in enumerate(original_widths))
        wide_width = table.horizontalHeader().length()
        view.resize(740, 650)
        minimum_width = sum(table._minimum_widths)
        qtbot.waitUntil(lambda: table.horizontalHeader().length() < wide_width
                        and table.horizontalHeader().length() == max(minimum_width, table.viewport().width()))
    view.filters[0].setCurrentIndex(view.filters[0].findData("XE_MAY"))
    view.filters[1].setCurrentIndex(view.filters[1].findData("cho_duyet"))
    view.filters[2].setCurrentIndex(view.filters[2].findData("cho_duyet"))
    assert view.tbl_requests.rowCount() == 1
    assert view.tbl_requests.item(0, 0).text() == "59A1-123.45"
    view.tbl_requests.selectRow(0)
    assert view.btn_cancel_request.isEnabled()
    view.search.setText("75C")
    assert view.tbl_requests.rowCount() == 0 and view.tbl_vehicles.rowCount() == 0


def test_resident_payment_uses_top_toast_in_dialog_and_on_page(qtbot, monkeypatch):
    from modules.auth_infra_billing.client.views.bills_payment_view import PaymentWorkflow06Dialog

    class PaymentServer:
        def is_connected(self):
            return True

        def call(self, action, payload):
            if action == Actions.BILLING_CREATE_QR_PAYMENT:
                return {"ok": True, "data": {"ma_giao_dich": 5, "expires_in_seconds": 300}}
            if action == Actions.BILLING_COMPLETE_QR_PAYMENT:
                return {"ok": True, "data": {"success": payload["ket_qua"] == "thanh_cong"}}
            assert action == Actions.BILLING_MY_INVOICES
            return {"ok": True, "data": {"items": []}}

    def complete_dialog(dialog):
        dialog.show()
        dialog.btn_choose_qr.click()
        dialog.btn_qr_fail.click()
        assert_top_toast(
            dialog,
            "Giao dịch lỗi hoặc mã QR quá hạn — hóa đơn vẫn ở trạng thái chưa thanh toán. "
            "Vui lòng chọn lại hình thức thanh toán.",
            qtbot, wrap=True,
        )
        dialog.btn_choose_qr.click()
        assert all(toast.isHidden() for toast in dialog.findChildren(ToastNotification, "TopToast"))
        dialog.btn_qr_success.click()
        return dialog.result()

    monkeypatch.setattr(PaymentWorkflow06Dialog, "exec", complete_dialog)
    window = create_main_window({"vai_tro": "cu_dan"})
    qtbot.addWidget(window)
    window.show()
    window.select_page("3.5_bills")
    bills = window.get_page("3.5_bills")
    bills.controller.socket_client = PaymentServer()
    bills._open_payment({"ma_hoa_don": 1, "trang_thai_hoa_don": "chua_thanh_toan"})
    assert_top_toast(bills, "Thanh toán hóa đơn thành công!", qtbot)


def test_opening_filtered_mail_marks_only_that_recipient_message_read(qtbot):
    from PySide6.QtWidgets import QPushButton

    app = QApplication.instance() or QApplication([])
    records = [{"ma_thong_bao": 1, "tieu_de": "Bảo trì", "loai_thong_bao": "bao_tri_ky_thuat",
                "muc_do": "binh_thuong",
                "thoi_gian_gui": "2026-12-03T09:05:07.120000", "da_doc": False, "noi_dung": "Khu A"},
               {"ma_thong_bao": 2, "tieu_de": "Cảnh báo",
                "loai_thong_bao": "khan_cap", "muc_do": "khan_cap", "da_doc": False},
               {"ma_thong_bao": 3, "tieu_de": "Kết quả duyệt", "loai_thong_bao": "ket_qua_duyet_ho_so",
                "muc_do": "quan_trong", "da_doc": True}]
    marked = []

    class Client:
        def is_connected(self):
            return True

        def call(self, action, payload):
            if action == Actions.NOTIFY_MARK_READ:
                marked.append(payload["ma_thong_bao"])
                records[0]["da_doc"] = True
                return {"ok": True}
            assert action == Actions.NOTIFY_MY_INBOX
            return {"ok": True, "data": {"items": records, "unread_count": sum(not r["da_doc"] for r in records)}}

    inbox = ResidentNotifyView(Client())
    qtbot.addWidget(inbox)
    inbox.resize(900, 425)
    inbox.show()
    inbox.refresh_data()
    app.processEvents()
    assert not inbox.findChildren(QPushButton)
    assert inbox.cbo_type.currentText() == "Tất cả thư"
    assert inbox.status.x() < inbox.cbo_type.x() < inbox.cbo_status.x()
    assert inbox.width() - inbox.cbo_status.geometry().right() < 30
    assert [inbox.tbl_inbox.item(row, 1).background().color().name() for row in range(3)] == [
        "#edf2ee", "#f4d8d4", "#d9b061",
    ]
    table = inbox.tbl_inbox
    table.clearSelection()
    preview = table.viewport().grab()
    scale = preview.devicePixelRatio()
    image = preview.toImage()
    widths, heights = [], []
    for row in range(3):
        item = table.item(row, 1)
        color = item.background().color().name()
        rect = table.visualItemRect(item)
        y = round(rect.center().y() * scale)
        x = round((rect.left() + 19) * scale)
        painted_x = [xx for xx in range(round(rect.left() * scale), round(rect.right() * scale))
                     if image.pixelColor(xx, y).name() == color]
        painted_y = [yy for yy in range(round(rect.top() * scale), round(rect.bottom() * scale))
                     if image.pixelColor(x, yy).name() == color]
        widths.append(max(painted_x) - min(painted_x) + 1)
        heights.append(max(painted_y) - min(painted_y) + 1)
    assert max(widths) - min(widths) <= 1
    assert max(heights) - min(heights) <= 1

    inbox.cbo_type.setCurrentIndex(inbox.cbo_type.findData("bao_tri_ky_thuat"))
    inbox.cbo_status.setCurrentIndex(1)
    assert inbox.tbl_inbox.rowCount() == 1 and marked == []
    assert table.item(0, 0).background().color().name() == "#d8e4df"
    assert table.item(0, 1).background().color().name() == "#edf2ee"
    assert table.item(0, 2).background().style() == Qt.BrushStyle.NoBrush
    assert table.item(0, 0).font().bold()
    assert inbox.tbl_inbox.item(0, 2).text() == "09:05:07 03-12-2026"

    def rendered_cell_color(column, inset):
        rect = table.visualItemRect(table.item(0, column))
        preview = table.viewport().grab()
        scale = preview.devicePixelRatio()
        return preview.toImage().pixelColor(
            round((rect.left() + inset) * scale), round(rect.center().y() * scale)
        ).name()

    table.clearSelection()
    assert rendered_cell_color(0, 14) == "#d8e4df"
    assert rendered_cell_color(1, 14) == "#edf2ee"
    assert rendered_cell_color(0, 3) == rendered_cell_color(1, 3)
    assert rendered_cell_color(0, 3) != rendered_cell_color(0, 14)
    detail_labels = []

    def read_detail():
        dialog = app.activeModalWidget()
        detail_labels.extend(label.text() for label in dialog.findChildren(QLabel))
        dialog.accept()

    QTimer.singleShot(0, read_detail)
    inbox.tbl_inbox.cellClicked.emit(0, 0)
    assert marked == [1] and inbox.tbl_inbox.rowCount() == 0
    assert "Bảo trì kỹ thuật · 09:05:07 03-12-2026" in detail_labels
    assert "Bình thường" in detail_labels
    inbox.cbo_status.setCurrentIndex(2)
    assert table.item(0, 0).background().color().name() == "#f5f4f0"
    assert table.item(0, 1).background().color().name() == "#edf2ee"
    assert not table.item(0, 0).font().bold()
    assert rendered_cell_color(0, 14) == "#f5f4f0"
    inbox.close()


def test_invoice_columns_are_locked_and_outstanding_rows_are_highlighted(qtbot):
    from PySide6.QtWidgets import QHeaderView

    window = create_main_window({"vai_tro": "cu_dan"})
    qtbot.addWidget(window)
    window.resize(1080, 720)
    window.show()
    button = window._nav_buttons["3.5_bills"]
    assert not button.icon().isNull()
    assert button.iconSize() == window._nav_buttons["3.1_profile"].iconSize()
    button.click()
    bills = window.get_page("3.5_bills")
    assert bills.isVisible()

    bills.set_invoices([
        {"ma_hoa_don": 123456789012345678, "ky_thu_thang_nam": "12/2026",
         "tong_tien_phai_thu": 1234567890123, "trang_thai_hoa_don": "chua_thanh_toan"},
        {"ma_hoa_don": 2, "ky_thu_thang_nam": "10/2026", "trang_thai_hoa_don": "qua_han"},
        {"ma_hoa_don": 3, "ky_thu_thang_nam": "09/2026", "trang_thai_hoa_don": "da_thanh_toan"},
    ])
    table = bills.tbl_invoices
    header = table.horizontalHeader()
    assert not header.sectionsMovable()
    assert all(header.sectionResizeMode(col) != QHeaderView.ResizeMode.Interactive
               for col in range(table.columnCount()))
    assert table.textElideMode() == Qt.TextElideMode.ElideNone and table.wordWrap()
    qtbot.waitUntil(lambda: all(table.columnWidth(col) >= table.sizeHintForColumn(col)
                              for col in (0, 1, 3, 4)))
    assert table.item(0, 0).text() == "123456789012345678"
    assert table.item(0, 3).text() == "1.234.567.890.123 đ"
    assert [table.item(row, 4).text() for row in range(3)] == [
        "Chưa thanh toán", "Quá hạn", "Đã thanh toán",
    ]
    assert table.item(0, 2).background().color().name() == "#fbf3e1"
    assert table.item(1, 2).background().color().name() == "#f7e9d4"
    assert table.item(0, 4).background().color().name() == "#d9b061"
    assert table.item(2, 4).background().style() == Qt.BrushStyle.NoBrush
    table.clearSelection()
    status_cell = table.visualItemRect(table.item(0, 4))
    preview = table.viewport().grab()
    scale = preview.devicePixelRatio()
    assert preview.toImage().pixelColor(
        round((status_cell.left() + 3) * scale), round(status_cell.center().y() * scale)
    ).name() in ("#d9b061", "#cea451")


def test_invoice_detail_locks_columns_and_displays_wrapped_text(qtbot):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QHeaderView, QStyleOptionViewItem, QTableWidget

    from modules.auth_infra_billing.client.views.bills_payment_view import InvoiceDetailDialog

    charge = "Phí gửi ô tô tại khu vực đỗ xe của căn hộ. " * 5
    receipt = "BLQR" + "12345678" * 12 + "END"
    note = "Giữ lại biên lai 🧾 để đối soát. " * 4
    dialog = InvoiceDetailDialog({
        "breakdown": [{"khoan_muc": charge, "so_luong": 1, "don_gia": 600000, "thanh_tien": 600000}],
        "transactions": [{
            "ma_bien_lai": receipt,
            "ly_do_loi": note,
            "so_tien_thanh_toan": 600000,
            "thoi_gian_giao_dich": "2026-12-03T19:05:03.123456+07:00",
            "hinh_thuc_thanh_toan": "chuyen_khoan_QR",
            "trang_thai_giao_dich": "thanh_cong",
        }],
    })
    qtbot.addWidget(dialog)
    dialog.resize(640, 530)
    dialog.show()

    breakdown, transactions = dialog.findChildren(QTableWidget)
    for table, wrap_column, source in (
        (breakdown, 0, charge),
        (transactions, 4, f"{receipt}\n{note}"),
    ):
        header = table.horizontalHeader()
        assert not header.sectionsMovable()
        assert all(
            header.sectionResizeMode(column) != QHeaderView.ResizeMode.Interactive
            for column in range(header.count())
        )
        boundary = header.sectionViewportPosition(1) - 1
        widths = [header.sectionSize(column) for column in range(header.count())]
        y = header.height() // 2
        qtbot.mousePress(header.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(boundary, y))
        qtbot.mouseMove(header.viewport(), QPoint(boundary + 30, y))
        qtbot.mouseRelease(header.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(boundary + 30, y))
        assert [header.sectionSize(column) for column in range(header.count())] == widths

        option = QStyleOptionViewItem()
        table.initViewItemOption(option)
        index = table.model().index(0, wrap_column)
        delegate = table.itemDelegateForIndex(index)
        delegate.initStyleOption(option, index)
        assert table.item(0, wrap_column).text() == source
        width = table.columnWidth(wrap_column) - 2 * delegate._HORIZONTAL_PADDING
        document = delegate._document(option.font, source, width)
        assert document.toPlainText() == source
        assert document.size().height() > 2 * option.fontMetrics.lineSpacing()
        assert table.rowHeight(0) >= delegate.sizeHint(option, index).height()

    assert transactions.horizontalScrollBar().maximum() == 0
    assert transactions.viewport().height() > 80
    qtbot.waitUntil(lambda: breakdown.viewport().height() >= breakdown.verticalHeader().length())
    assert transactions.visualItemRect(transactions.item(0, 4)).right() < transactions.viewport().width()
    assert all(transactions.item(0, col).textAlignment() & Qt.AlignmentFlag.AlignTop for col in range(5))
    assert transactions.verticalScrollBar().maximum() > 0
    transactions.verticalScrollBar().setValue(transactions.verticalScrollBar().maximum())
    assert transactions.visualItemRect(transactions.item(0, 4)).bottom() < transactions.viewport().height()


def test_invoice_detail_shows_all_standard_charges_and_vietnamese_transactions(qtbot):
    from datetime import datetime

    from PySide6.QtWidgets import QScrollArea, QTableWidget

    from modules.auth_infra_billing.client.views.bills_payment_view import InvoiceDetailDialog

    dialog = InvoiceDetailDialog({
        "breakdown": [
            {"khoan_muc": name, "so_luong": 1, "don_gia": 600000, "thanh_tien": 600000}
            for name in ("Chỗ ô tô mặc định", "Chỗ ô tô mua thêm", "Xe máy cư dân")
        ],
        "transactions": [
            {"thoi_gian_giao_dich": "2026-12-03T16:45:56.123456Z",
             "hinh_thuc_thanh_toan": "chuyen_khoan_qr", "trang_thai_giao_dich": "thanh_toan_thanh_cong"},
            {"thoi_gian_giao_dich": datetime(2026, 12, 3, 17, 30, 10),
             "hinh_thuc_thanh_toan": "tien_mat", "trang_thai_giao_dich": "cho_xac_nhan"},
            {"thoi_gian_giao_dich": "2026-12-02 20:04:07.250+07:00",
             "hinh_thuc_thanh_toan": "chuyen_khoan_qr", "trang_thai_giao_dich": "giao_dich_loi_qua_han"},
        ],
    })
    qtbot.addWidget(dialog)
    dialog.show()
    breakdown, transactions = dialog.findChildren(QTableWidget)

    assert breakdown.rowCount() == 3
    assert breakdown.visualItemRect(breakdown.item(2, 0)).bottom() < breakdown.viewport().height()
    assert breakdown.verticalScrollBar().maximum() == 0
    assert dialog.findChild(QScrollArea).verticalScrollBar().maximum() == 0
    assert [tuple(transactions.item(row, col).text() for col in (0, 1, 3)) for row in range(3)] == [
        ("23:45:56 03-12-2026", "Chuyển khoản", "Thành công"),
        ("17:30:10 03-12-2026", "Tiền mặt", "Chờ xác nhận"),
        ("20:04:07 02-12-2026", "Chuyển khoản", "Lỗi hoặc quá hạn"),
    ]


def test_invoice_row_pulses_only_for_visible_outstanding_bills(qtbot):
    from modules.auth_infra_billing.client.views.bills_payment_view import BillsPaymentView

    bills = BillsPaymentView()
    qtbot.addWidget(bills)
    bills.resize(1040, 720)
    bills.show()
    filter_width = bills.cbo_status.width()
    search_width = bills.txt_search.width()
    assert filter_width == bills.cbo_status.sizeHint().width()
    bills.resize(1290, 720)
    qtbot.waitUntil(lambda: bills.txt_search.width() > search_width)
    assert bills.cbo_status.width() == filter_width

    bills.set_invoices([
        {"ma_hoa_don": 1, "ky_thu_thang_nam": "12/2026", "trang_thai_hoa_don": "chua_thanh_toan"},
        {"ma_hoa_don": 2, "ky_thu_thang_nam": "10/2026", "trang_thai_hoa_don": "qua_han"},
        {"ma_hoa_don": 3, "ky_thu_thang_nam": "09/2026", "trang_thai_hoa_don": "da_thanh_toan"},
    ])
    table = bills.tbl_invoices
    table.clearSelection()

    def row_colors(row):
        preview = table.viewport().grab()
        scale = preview.devicePixelRatio()
        image = preview.toImage()
        colors = []
        for column in range(table.columnCount()):
            rect = table.visualItemRect(table.item(row, column))
            colors.append(
                image.pixelColor(round((rect.left() + 3) * scale), round(rect.center().y() * scale)).name()
            )
        return colors

    paid_colors = row_colors(2)
    assert bills._row_pulse.isActive()
    assert row_colors(0) == row_colors(1) == ["#eed5a0"] * 4 + ["#cea451"]
    qtbot.waitUntil(lambda: row_colors(0) == ["#fbf3e1"] * 4 + ["#d9b061"])
    assert row_colors(1) == ["#f7e9d4"] * 4 + ["#d9b061"] and row_colors(2) == paid_colors

    bills.hide()
    assert not bills._row_pulse.isActive()
    bills.show()
    assert bills._row_pulse.isActive()
    bills.set_invoices([{"ma_hoa_don": 1, "trang_thai_hoa_don": "da_thanh_toan"}])
    assert not bills._row_pulse.isActive()


def test_invoice_remains_payable_through_fifth_of_following_month():
    from datetime import date
    from modules.auth_infra_billing.billing_period import resident_invoice

    invoice = {"ky_thu_thang_nam": "12/2026", "trang_thai_hoa_don": "chua_thanh_toan"}
    on_due_date = resident_invoice(invoice, today=date(2027, 1, 5))
    assert on_due_date["han_thanh_toan"] == date(2027, 1, 5)
    assert on_due_date["trang_thai_hoa_don"] == "chua_thanh_toan"
    assert resident_invoice(invoice, today=date(2027, 1, 6))["trang_thai_hoa_don"] == "qua_han"
    paid = dict(invoice, trang_thai_hoa_don="da_thanh_toan")
    assert resident_invoice(paid, today=date(2027, 1, 6))["trang_thai_hoa_don"] == "da_thanh_toan"


def test_resident_locate_recenters_3d_after_drag_and_keeps_selected_trip_history(qtbot):
    from PySide6.QtCore import QPoint, QPointF
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QPushButton
    from modules.vehicle_slots.client.views.vehicle_lookup_view import VehicleLookupView

    page = VehicleLookupView()
    qtbot.addWidget(page)
    page.resize(1230, 760)
    page.show()
    zones = {}
    maps = {}
    for letter in "ABC":
        key = "OTO_" + letter
        zones[key] = {"ma_khu_vuc": key, "ma_loai_xe": "O_TO", "ten_khu_vuc": "Hầm " + letter}
        maps[key] = [{"ma_vi_tri": f"{letter}-{n:02d}", "trang_thai_vi_tri": "trong"} for n in range(1, 11)]
    maps["OTO_A"][9]["trang_thai_vi_tri"] = "dang_co_xe"
    zones["KHU_A"] = {"ma_khu_vuc": "KHU_A", "ma_loai_xe": "XE_MAY", "ten_khu_vuc": "Khu A"}
    zones["KHU_C_XE_MAY"] = {"ma_khu_vuc": "KHU_C_XE_MAY", "ma_loai_xe": "XE_MAY", "ten_khu_vuc": "Khu C"}
    trip_times = {"thoi_gian_vao": "2026-12-03T09:15:27", "thoi_gian_ra": "2026-12-03T18:06:43"}
    car = {"ma_phuong_tien": 1, "bien_so_xe": "51H-999.99", "dang_trong_bai": True, "ma_loai_xe": "O_TO",
           "ma_khu_vuc_phan_cong": "OTO_A", "ma_vi_tri_co_dinh": "A-10",
           "recent_history": [{"ma_luot_gui": f"CAR-{i}"} for i in range(12, 0, -1)], **trip_times}
    car["recent_history"][0].update(trip_times)
    motorcycle = {"ma_phuong_tien": 2, "bien_so_xe": "59A1-555.55", "dang_trong_bai": True, "ma_loai_xe": "XE_MAY",
                  "ma_khu_vuc_phan_cong": "KHU_A", "recent_history": [{"ma_luot_gui": "MOTO-1"}]}
    data = {"vehicles": [car, motorcycle], "zone_maps": maps, "zone_info": zones, "map_scope": "all_active_zones"}
    page.set_data(data)
    car_time = page._cards_lay.itemAt(0).widget().findChild(QLabel, "LocationTime")
    assert car_time.text() == "Vào gần nhất: 09:15:27 03-12-2026\nRa gần nhất: 18:06:43 03-12-2026"
    assert car_time.wordWrap()
    moto_time = page._cards_lay.itemAt(1).widget().findChild(QLabel, "LocationTime")
    assert moto_time.text() == "Vào gần nhất: Chưa có lượt vào\nRa gần nhất: Chưa có lượt ra"
    scene = page.scene_3d
    assert len(scene.targets) == 32
    assert not page.findChildren(QComboBox) and not page.findChildren(QLineEdit)
    buttons = {button.text(): button for button in page.findChildren(QPushButton)}
    assert set(buttons) == {"Định vị"}
    assert scene.viewfinder.parent() is scene and not scene.viewfinder.icon().isNull()
    assert not scene.inside and page.map_warning.isHidden()
    for button in (Qt.MouseButton.RightButton, Qt.MouseButton.LeftButton):
        qtbot.mousePress(scene, button, pos=QPoint(45, 70))
        qtbot.mouseMove(scene, QPoint(240, 120))
        qtbot.mouseRelease(scene, button, pos=QPoint(240, 120))
    QApplication.sendEvent(scene, QWheelEvent(
        QPointF(120, 80), QPointF(120, 80), QPoint(), QPoint(0, -120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.ScrollUpdate, False,
    ))
    assert not scene._pan.isNull() and scene._yaw != -12 and scene._zoom < 1
    page._cards_lay.itemAt(0).widget().findChild(QPushButton).click()
    assert scene.focused_code == "A-10" and scene._pulse.isActive()
    scene.grab()
    for code in ("A-01", "A-10", "B-01", "C-10", "KHU_C_XE_MAY"):
        center = scene._project(*scene.targets[code][:2])[0]
        assert scene.rect().contains(center.toPoint())
    assert page.tbl_history.rowCount() == 10 and page.tbl_history.item(9,0).text() == "CAR-3"
    assert page.tbl_history.item(0, 1).text() == "09:15:27 03-12-2026"
    assert page.tbl_history.item(0, 2).text() == "18:06:43 03-12-2026"
    for column in (1, 2):
        assert page.tbl_history.columnWidth(column) >= page.tbl_history.sizeHintForColumn(column)
    assert page.tbl_history.item(1, 2).text() == "-"
    scene._pan = QPointF(100, 45)
    page.set_data(data)
    assert scene._pan == QPointF(100, 45)
    page.select_vehicle(2)
    assert scene.focused_code == "KHU_A" and page.tbl_history.rowCount() == 1
    assert page.tbl_history.item(0,0).text() == "MOTO-1"
    page.set_data(dict(data, vehicles=[dict(motorcycle, dang_trong_bai=False)]))
    assert scene.focused_code is None and not scene._pulse.isActive()
    scene.viewfinder.click()
    assert scene.inside
    initial_eye = scene._eye
    qtbot.keyPress(scene, Qt.Key.Key_W)
    assert scene._eye != initial_eye
    initial_yaw = scene._yaw
    for _ in range(7):
        qtbot.mousePress(scene, Qt.MouseButton.LeftButton, pos=QPoint(80, 90))
        qtbot.mouseMove(scene, QPoint(280, 90))
        qtbot.mouseRelease(scene, Qt.MouseButton.LeftButton, pos=QPoint(280, 90))
    assert abs(scene._yaw - (initial_yaw + 420) % 360) < 1
    scene.locate("KHU_C_XE_MAY", "Khu C")
    assert scene.focused_code == "KHU_C_XE_MAY" and scene._eye[1] == -8.65
    scene.grab()
    pos, depth = scene._project(*scene.targets["KHU_C_XE_MAY"][:2])
    assert depth > 0 and scene.rect().contains(pos.toPoint())
    scene.viewfinder.click()
    scene.grab()
    assert not scene.inside
    for code in ("A-01", "B-01", "C-10", "KHU_C_XE_MAY"):
        center = scene._project(*scene.targets[code][:2])[0]
        assert scene.rect().contains(center.toPoint())
    page.set_data(dict(data, map_scope=None))
    assert not page.map_warning.isHidden()
