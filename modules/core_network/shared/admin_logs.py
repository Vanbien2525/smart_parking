"""Presentation and search rules for the Admin system log."""

from datetime import datetime
from typing import Any, Dict
from unicodedata import combining, normalize

from modules.core_network.shared.constants import AccountStatus, AuthResults, TransactionStatus
from modules.core_network.shared.protocol import Actions


_LOG_ROLE_LABELS = {"cu_dan": "Cư dân", "nhan_vien": "Nhân viên", "quan_ly": "Quản lý", "admin": "Admin"}

LOG_RESULT_LABELS = {"thanh_cong": "Thành công", "that_bai": "Thất bại"}
_LOG_LEVEL_LABELS = {"INFO": "Thông tin", "WARN": "Cảnh báo", "ERROR": "Lỗi"}

_ACCOUNT_LOCK_ACTIONS = {"KHOA_TK", "KHOA_TK_CU_DAN", "KHOA_TK_NHAN_VIEN"}
_ACCOUNT_UNLOCK_ACTIONS = {"MO_KHOA_TK", "KICH_HOAT_TK_CU_DAN", "KICH_HOAT_TK_NHAN_VIEN"}


def account_state(snapshot: Any) -> str | None:
    state = snapshot.get("trang_thai") if isinstance(snapshot, dict) else snapshot
    return state if isinstance(state, str) else None


def account_lock_event(record: Dict[str, Any]) -> str | None:
    if record.get("ket_qua") in (AuthResults.THAT_BAI, AuthResults.BI_KHOA):
        return None
    before = account_state(record.get("gia_tri_cu"))
    after = account_state(record.get("gia_tri_moi"))
    statuses = (AccountStatus.HOAT_DONG, AccountStatus.TAM_KHOA)
    if before in statuses and after in statuses:
        if before == after:
            return None
        return "Khóa tài khoản" if after == AccountStatus.TAM_KHOA else "Mở khóa tài khoản"

    action = record.get("loai_thao_tac")
    if action in _ACCOUNT_LOCK_ACTIONS:
        return "Khóa tài khoản"
    if action in _ACCOUNT_UNLOCK_ACTIONS:
        return "Mở khóa tài khoản"
    return None


_LOG_ACTION_LABELS = {
    "DANG_NHAP": "Đăng nhập",
    "DANG_XUAT": "Đăng xuất",
    Actions.AUTH_LOGIN: "Đăng nhập",
    Actions.AUTH_LOGOUT: "Đăng xuất",
    Actions.AUTH_CHANGE_PASSWORD: "Đổi mật khẩu",
    Actions.AUTH_RESET_PASSWORD: "Đặt lại mật khẩu bằng OTP",
    Actions.AUTH_UPDATE_PROFILE: "Cập nhật hồ sơ",
    Actions.HR_CREATE_RESIDENT: "Tạo tài khoản cư dân",
    Actions.HR_DEACTIVATE_RESIDENT: "Ngừng hoạt động tài khoản cư dân",
    Actions.HR_ACTIVATE_RESIDENT: "Kích hoạt lại tài khoản cư dân",
    Actions.HR_CREATE_STAFF: "Tạo tài khoản nhân viên",
    Actions.HR_UPDATE_STAFF: "Cập nhật hồ sơ nhân viên",
    Actions.HR_DEACTIVATE_STAFF: "Ngừng hoạt động tài khoản nhân viên",
    Actions.HR_ACTIVATE_STAFF: "Kích hoạt lại tài khoản nhân viên",
    Actions.INFRA_CREATE_ZONE: "Thêm khu vực",
    Actions.INFRA_UPDATE_ZONE: "Sửa khu vực",
    Actions.INFRA_DEACTIVATE_ZONE: "Ngừng hoạt động khu vực",
    Actions.INFRA_ACTIVATE_ZONE: "Kích hoạt lại khu vực",
    Actions.INFRA_CREATE_SLOT: "Thêm vị trí đỗ",
    Actions.INFRA_UPDATE_SLOT: "Sửa vị trí đỗ",
    Actions.INFRA_DEACTIVATE_SLOT: "Ngừng hoạt động vị trí đỗ",
    Actions.INFRA_ACTIVATE_SLOT: "Kích hoạt lại vị trí đỗ",
    Actions.PRICING_CREATE: "Tạo bảng giá",
    Actions.PRICING_UPDATE: "Sửa bảng giá",
    Actions.PRICING_DEACTIVATE: "Ngừng áp dụng bảng giá",
    Actions.BILLING_GENERATE_MONTHLY: "Phát hành hóa đơn tháng",
    Actions.BILLING_CREATE_QR_PAYMENT: "Tạo mã QR thanh toán",
    Actions.BILLING_COMPLETE_QR_PAYMENT: "Thanh toán hóa đơn qua QR",
    Actions.BILLING_CONFIRM_CASH_PAYMENT: "Thu tiền mặt hóa đơn",
    Actions.NOTIFY_SAVE_DRAFT: "Lưu nháp thông báo",
    Actions.NOTIFY_PUBLISH: "Gửi thông báo",
    Actions.NOTIFY_RETRY_FAILED: "Gửi lại thông báo",
    Actions.NOTIFY_MARK_READ: "Đánh dấu đã đọc thông báo",
    Actions.NOTIFY_ACK_EMERGENCY: "Xác nhận tiếp nhận thông báo",
    Actions.VEHICLE_SUBMIT_REQUEST: "Gửi yêu cầu phương tiện",
    Actions.VEHICLE_APPROVE_REQUEST: "Duyệt yêu cầu phương tiện",
    Actions.VEHICLE_REJECT_REQUEST: "Từ chối yêu cầu phương tiện",
    Actions.VEHICLE_CANCEL_REQUEST: "Hủy yêu cầu phương tiện",
    Actions.VEHICLE_DELETE: "Xóa xe đã ngừng hoạt động",
    Actions.SLOT_REQUEST_SUBMIT: "Gửi yêu cầu mua chỗ đỗ",
    Actions.SLOT_REQUEST_APPROVE: "Duyệt yêu cầu mua chỗ đỗ",
    Actions.SLOT_REQUEST_REJECT: "Từ chối yêu cầu mua chỗ đỗ",
    Actions.SLOT_REQUEST_CANCEL: "Hủy yêu cầu mua chỗ đỗ",
    Actions.ALLOCATION_REVOKE: "Thu hồi chỗ đỗ",
    Actions.GATE_IN_CONFIRM: "Ghi nhận xe vào bãi",
    Actions.GATE_OUT_CONFIRM: "Ghi nhận xe ra bãi",
    Actions.SHIFT_CLOSE: "Kết thúc ca trực",
    Actions.SHIFT_SAVE_SCHEDULE: "Xếp ca làm việc",
    Actions.SHIFT_DELETE_SCHEDULE: "Xóa ca đã xếp",
    "GATE_IN_ENTRY": "Ghi nhận xe vào bãi",
    "GATE_OUT_EXIT": "Ghi nhận xe ra bãi",
    "SHIFT_CLOSE": "Kết thúc ca trực",
    "GUI_YEU_CAU_DANG_KY_XE": "Gửi yêu cầu đăng ký xe",
    "GUI_YEU_CAU_SUA_XE": "Gửi yêu cầu sửa thông tin xe",
    "GUI_YEU_CAU_NGUNG_XE": "Gửi yêu cầu ngừng hoạt động xe",
    "GUI_YEU_CAU_HOAT_DONG_LAI": "Gửi yêu cầu kích hoạt lại xe",
    "GUI_YEU_CAU_MUA_THEM_CHO": "Gửi yêu cầu mua chỗ đỗ",
    "HUY_YEU_CAU": "Hủy yêu cầu phương tiện",
    "HUY_YEU_CAU_MUA_CHO": "Hủy yêu cầu mua chỗ đỗ",
    "XOA_XE_DA_NGUNG": "Xóa xe đã ngừng hoạt động",
    "DUYET_YEU_CAU_PHUONG_TIEN": "Duyệt yêu cầu phương tiện",
    "TU_CHOI_YEU_CAU_PHUONG_TIEN": "Từ chối yêu cầu phương tiện",
    "DUYET_MUA_THEM_CHO_DO": "Duyệt yêu cầu mua chỗ đỗ",
    "TU_CHOI_MUA_THEM_CHO_DO": "Từ chối yêu cầu mua chỗ đỗ",
    "THU_HOI_CHO_DO": "Thu hồi chỗ đỗ",
    "THEM_KHU_VUC": "Thêm khu vực",
    "SUA_KHU_VUC": "Sửa khu vực",
    "CAP_NHAT_KHU_VUC": "Cập nhật khu vực",
    "NGUNG_KHU_VUC": "Ngừng hoạt động khu vực",
    "KICH_HOAT_KHU_VUC": "Kích hoạt lại khu vực",
    "THEM_VI_TRI": "Thêm vị trí đỗ",
    "SUA_VI_TRI": "Sửa vị trí đỗ",
    "NGUNG_VI_TRI": "Ngừng hoạt động vị trí đỗ",
    "KICH_HOAT_VI_TRI": "Kích hoạt lại vị trí đỗ",
    "TAO_BANG_GIA": "Tạo bảng giá",
    "SUA_BANG_GIA": "Sửa bảng giá",
    "NGUNG_BANG_GIA": "Ngừng áp dụng bảng giá",
    "PHAT_HANH_HOA_DON_THANG": "Phát hành hóa đơn tháng",
    "THANH_TOAN_QR": "Thanh toán hóa đơn qua QR",
    "THU_TIEN_MAT_HOA_DON": "Thu tiền mặt hóa đơn",
    "PHAT_THONG_BAO": "Gửi thông báo",
    "GUI_LAI_THONG_BAO": "Gửi lại thông báo",
    "CAP_NHAT_HO_SO": "Cập nhật hồ sơ",
    "DOI_MAT_KHAU": "Đổi mật khẩu",
    "DAT_LAI_MAT_KHAU_OTP": "Đặt lại mật khẩu bằng OTP",
    "TAO_CU_DAN": "Tạo tài khoản cư dân",
    "KHOA_TK_CU_DAN": "Ngừng hoạt động tài khoản cư dân",
    "KICH_HOAT_TK_CU_DAN": "Kích hoạt lại tài khoản cư dân",
    "TAO_NHAN_VIEN": "Tạo tài khoản nhân viên",
    "SUA_NHAN_VIEN": "Cập nhật hồ sơ nhân viên",
    "KHOA_TK_NHAN_VIEN": "Ngừng hoạt động tài khoản nhân viên",
    "KICH_HOAT_TK_NHAN_VIEN": "Kích hoạt lại tài khoản nhân viên",
}

_LOG_REVIEW_RECIPIENTS = {
    "GUI_YEU_CAU_DANG_KY_XE": "Quản lý",
    "GUI_YEU_CAU_SUA_XE": "Quản lý",
    "GUI_YEU_CAU_NGUNG_XE": "Quản lý",
    "GUI_YEU_CAU_HOAT_DONG_LAI": "Quản lý",
    "GUI_YEU_CAU_MUA_THEM_CHO": "Quản lý",
    "DUYET_YEU_CAU_PHUONG_TIEN": "Cư dân",
    "TU_CHOI_YEU_CAU_PHUONG_TIEN": "Cư dân",
    "DUYET_MUA_THEM_CHO_DO": "Cư dân",
    "TU_CHOI_MUA_THEM_CHO_DO": "Cư dân",
    "THU_HOI_CHO_DO": "Cư dân",
}


def log_action_label(action: str | None) -> str | None:
    return _LOG_ACTION_LABELS.get(action, action)


def normalize_log_search(value: str) -> str:
    text = normalize("NFD", value.casefold().replace("đ", "d").replace("->", "→"))
    return " ".join("".join(char for char in text if not combining(char)).split())


def _log_time(value: Any) -> str:
    text = str(value or "")
    try:
        return datetime.fromisoformat(text).strftime("%H:%M:%S %d-%m-%y")
    except ValueError:
        return text


def log_display_fields(record: Dict[str, Any], log_type: str) -> Dict[str, str]:
    """Dùng cùng cách hiển thị và so khớp từ khóa cho cả Client lẫn Server."""
    username = record.get("ten_dang_nhap")
    sender = record.get("ho_ten") or username
    role = _LOG_ROLE_LABELS.get(record.get("vai_tro"), record.get("vai_tro"))
    account = "\n".join(part for part in (username or sender, role) if part)
    action = record.get("loai_thao_tac") or record.get("action")
    level = record.get("muc_do")
    auth_result = record.get("ket_qua")
    failed = auth_result in ("that_bai", "bi_khoa")
    content = record.get("noi_dung")
    recipient = None

    if log_type == "auth":
        content = record.get("ly_do")
        action = action or ("DANG_XUAT" if str(content or "").strip().casefold() == "đăng xuất" else "DANG_NHAP")
        level = level or ("WARN" if failed else "INFO")
        recipient = "Máy chủ"
    elif log_type == "audit":
        changes = record.get("gia_tri_moi")
        changes = changes if isinstance(changes, dict) else {}
        level = level or "INFO"
        recipient = _LOG_REVIEW_RECIPIENTS.get(action)
        if action and action == record.get("action"):
            recipient = recipient or "Máy chủ"
        if action == "PHAT_THONG_BAO":
            group = changes.get("nhom_nguoi_nhan")
            target_roles = changes.get("vai_tro_nguoi_nhan") or []
            recipient = changes.get("ten_dang_nhap_nguoi_nhan") or ", ".join(
                _LOG_ROLE_LABELS.get(target, target) for target in target_roles
            ) or {**_LOG_ROLE_LABELS, "tat_ca": "Tất cả", "ca_nhan": "Cá nhân"}.get(group)
        if not content:
            content = next((str(changes[key]) for key in (
                "tieu_de", "ly_do_phan_hoi", "ly_do_tu_choi", "ly_do_thu_hoi", "ly_do_ngung", "ly_do_hoat_dong_lai",
                "ly_do_loi", "ly_do", "bien_so_xe", "ten_khu_vuc", "ten_vi_tri",
            ) if changes.get(key)), "")
        if action == "THANH_TOAN_QR" and changes.get("trang_thai_giao_dich") == TransactionStatus.GIAO_DICH_LOI_QUA_HAN:
            failed = True
            level = "WARN"
            content = content or "Giao dịch QR bị lỗi hoặc quá hạn"
        object_id = record.get("ma_doi_tuong")
        if object_id is not None and object_id != "":
            content = f"{content} · Mã {object_id}" if content else f"Mã {object_id}"
        if action in ("PHAT_THONG_BAO", "GUI_LAI_THONG_BAO"):
            sent = changes.get("gui_thanh_cong", changes.get("so_gui_thanh_cong"))
            failed_count = changes.get("gui_that_bai", changes.get("so_gui_that_bai"))
            if isinstance(failed_count, int):
                failed = failed or failed_count > 0
                if isinstance(sent, int):
                    delivery = f"{sent} thành công, {failed_count} thất bại"
                    content = f"{content} · {delivery}" if content else delivery
    else:
        technical = record.get("chi_tiet")
        action = action or (technical.get("action") if isinstance(technical, dict) else None)
        if action:
            recipient = "Máy chủ"
        failed = failed or level != "INFO"
        action = action or record.get("nguon")
        content = content or record.get("ma_loi")

    fields = {
        "timestamp": _log_time(record.get("timestamp")),
        "muc_do": _LOG_LEVEL_LABELS.get(level, level),
        "ip_address": record.get("ip_address"),
        "tai_khoan": account,
        "tuyen_gui": f"{sender} → {recipient}" if sender and recipient else None,
        "thao_tac": log_action_label(action),
        "noi_dung": content,
        "ket_qua": LOG_RESULT_LABELS["that_bai" if failed else "thanh_cong"],
    }
    return {key: str(value) if value is not None and value != "" else "—" for key, value in fields.items()}
