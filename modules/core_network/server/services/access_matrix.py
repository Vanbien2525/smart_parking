"""Tóm tắt quyền Smart Parking từ các tuyến đang đăng ký trên Server."""

from dataclasses import dataclass

from modules.core_network.server.network.router import Router
from modules.core_network.shared.constants import Roles
from modules.core_network.shared.protocol import Actions


@dataclass(frozen=True)
class Feature:
    key: str
    label: str
    scope: str
    view: tuple[str, ...] = ()
    operate: tuple[str, ...] = ()
    approve: tuple[str, ...] = ()
    manage: tuple[str, ...] = ()


_FEATURES = (
    Feature("dashboard", "Tổng quan vận hành", "Chỉ số vận hành của bãi xe.",
            view=(Actions.DASHBOARD_SUMMARY,)),
    Feature("system", "Giám sát hệ thống", "Tình trạng máy chủ, nhật ký hệ thống và phiên kết nối.",
            view=(Actions.ADMIN_SYSTEM_OVERVIEW, Actions.ADMIN_QUERY_LOGS, Actions.ADMIN_LIST_SESSIONS)),
    Feature("accounts", "Tài khoản & quyền truy cập", "Danh sách, chi tiết, lịch sử khóa/mở khóa và ma trận quyền.",
            view=(Actions.ADMIN_LIST_ACCOUNTS, Actions.ADMIN_GET_ACCOUNT,
                  Actions.ADMIN_ACCOUNT_HISTORY, Actions.ADMIN_ACCESS_MATRIX)),
    Feature("hr", "Cư dân & nhân sự", "Xem hồ sơ. Quyền quản lý gồm tạo và đổi trạng thái tài khoản.",
            view=(Actions.HR_SEARCH_RESIDENTS, Actions.HR_LIST_STAFF),
            manage=(Actions.HR_CREATE_RESIDENT, Actions.HR_DEACTIVATE_RESIDENT, Actions.HR_ACTIVATE_RESIDENT,
                    Actions.HR_CREATE_STAFF, Actions.HR_DEACTIVATE_STAFF, Actions.HR_ACTIVATE_STAFF)),
    Feature("resident_vehicles", "Phương tiện & chỗ đỗ cá nhân", "Gửi, hủy yêu cầu và tra cứu xe, chỗ đỗ của mình hoặc căn hộ.",
            view=(Actions.VEHICLE_RESIDENT_LIST, Actions.VEHICLE_RESIDENT_LOOKUP, Actions.SLOT_REQUEST_RESIDENT_DATA),
            operate=(Actions.VEHICLE_SUBMIT_REQUEST, Actions.VEHICLE_CANCEL_REQUEST,
                     Actions.SLOT_REQUEST_SUBMIT, Actions.SLOT_REQUEST_CANCEL)),
    Feature("requests", "Xử lý yêu cầu cư dân", "Quản lý duyệt hoặc từ chối yêu cầu phương tiện và mua chỗ đỗ.",
            view=(Actions.VEHICLE_MANAGER_LIST_REQUESTS, Actions.SLOT_REQUEST_MANAGER_LIST),
            approve=(Actions.VEHICLE_APPROVE_REQUEST, Actions.VEHICLE_REJECT_REQUEST,
                     Actions.SLOT_REQUEST_APPROVE, Actions.SLOT_REQUEST_REJECT)),
    Feature("gate", "Kiểm soát xe vào/ra",
            "Quản lý xếp ca và theo dõi lượt xe. Nhân viên trực cổng xác nhận xe vào/ra và thu phí vãng lai.",
            view=(Actions.GATE_IN_CHECK, Actions.GATE_OUT_CHECK, Actions.GATE_LOOKUP_VEHICLE),
            operate=(Actions.GATE_IN_CONFIRM, Actions.GATE_OUT_CONFIRM),
            manage=(Actions.SHIFT_SAVE_SCHEDULE, Actions.SHIFT_DELETE_SCHEDULE)),
    Feature("parking", "Sơ đồ & lịch sử bãi xe", "Xem sơ đồ, thông tin ô đỗ và lịch sử vào/ra của bãi.",
            view=(Actions.MONITOR_OVERVIEW_MAP, Actions.HISTORY_ENTRIES, Actions.HISTORY_EXITS)),
    Feature("infrastructure", "Khu vực & vị trí đỗ", "Quản lý khu vực, ô đỗ và thu hồi chỗ đã cấp.",
            view=(Actions.INFRA_LIST_ZONES, Actions.INFRA_LIST_SLOTS),
            manage=(Actions.INFRA_CREATE_ZONE, Actions.INFRA_UPDATE_ZONE, Actions.INFRA_DEACTIVATE_ZONE,
                    Actions.INFRA_ACTIVATE_ZONE, Actions.INFRA_CREATE_SLOT, Actions.INFRA_UPDATE_SLOT,
                    Actions.INFRA_DEACTIVATE_SLOT, Actions.INFRA_ACTIVATE_SLOT, Actions.ALLOCATION_REVOKE)),
    Feature("schedule", "Lịch làm việc", "Xem lịch theo phạm vi được phép. Quản lý tạo, sửa và xóa ca.",
            view=(Actions.SHIFT_LIST_SCHEDULE,), manage=(Actions.SHIFT_SAVE_SCHEDULE, Actions.SHIFT_DELETE_SCHEDULE)),
    Feature("shift", "Chốt ca & doanh thu ca", "Xem doanh thu và kết thúc ca hợp lệ.",
            view=(Actions.SHIFT_GET_REVENUE,), operate=(Actions.SHIFT_CLOSE,)),
    Feature("invoices", "Hóa đơn & biên lai", "Cư dân xem hóa đơn của căn hộ. Quản lý có thể phát hành hóa đơn.",
            view=(Actions.BILLING_MY_INVOICES, Actions.BILLING_LIST_RECEIVABLES, Actions.BILLING_GET_RECEIPT),
            manage=(Actions.BILLING_GENERATE_MONTHLY,)),
    Feature("payments", "Thanh toán & xác nhận thu",
            "Cư dân thanh toán hóa đơn của căn hộ qua QR. Nhân viên xác nhận thu tiền mặt. Quản lý và Admin xem giao dịch.",
            view=(Actions.BILLING_LIST_COLLECTED, Actions.BILLING_GET_TRANSACTION_DETAIL),
            operate=(Actions.BILLING_CREATE_QR_PAYMENT, Actions.BILLING_COMPLETE_QR_PAYMENT, Actions.BILLING_CONFIRM_CASH_PAYMENT)),
    Feature("revenue", "Thống kê & doanh thu", "Thống kê lượt xe và doanh thu theo kỳ.",
            view=(Actions.STATS_VEHICLE_TURNS, Actions.STATS_RESIDENT_VS_VISITOR, Actions.STATS_REVENUE)),
    Feature("pricing", "Bảng giá gửi xe", "Xem giá. Quản lý có thể tạo, sửa và ngừng áp dụng bảng giá.",
            view=(Actions.PRICING_LIST,), manage=(Actions.PRICING_CREATE, Actions.PRICING_UPDATE, Actions.PRICING_DEACTIVATE)),
    Feature("notifications", "Thông báo", "Xem thông báo theo phạm vi được phép. Quản lý có thể gửi thông báo.",
            view=(Actions.NOTIFY_MY_INBOX, Actions.NOTIFY_LIST_SENT),
            operate=(Actions.NOTIFY_MARK_READ, Actions.NOTIFY_ACK_EMERGENCY), manage=(Actions.NOTIFY_PUBLISH,)),
    Feature("profile", "Hồ sơ cá nhân", "Xem hoặc cập nhật thông tin của chính tài khoản đang đăng nhập.",
            view=(Actions.AUTH_GET_PROFILE,), operate=(Actions.AUTH_UPDATE_PROFILE,)),
    Feature("password", "Đổi mật khẩu cá nhân", "Đổi mật khẩu của chính tài khoản đang đăng nhập.",
            operate=(Actions.AUTH_CHANGE_PASSWORD,)),
)


def build_access_matrix(router: Router) -> dict:
    rows = []
    for feature in _FEATURES:
        levels = (("manage", feature.manage), ("approve", feature.approve),
                  ("operate", feature.operate), ("view", feature.view))
        rights = {
            role.value: next((level for level, actions in levels
                              if any(router.allows_role(action, role.value) for action in actions)), "none")
            for role in Roles
        }
        rows.append({"key": feature.key, "label": feature.label, "scope": feature.scope, "rights": rights})
    return {"items": rows}
