"""Kiểm thử Đơn vị & Tích hợp Tầng Server cho Module M03 (Headless).

Phụ trách: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ kiểm thử:
1. NotificationRepository, MonitorRepository, StatisticsRepository.
2. NotificationService (Draft, Publish, Retry, Inbox, ACK, Audit).
3. MonitorService (Active parkings, Available slots, 2D/3D Overview map, Capacity).
4. StatisticsService (Vehicle turns, Resident vs Visitor, Revenue, History pairing).
5. NotifyController & MonitorStatsController (Router dispatch, RBAC 4 vai trò, Admin Read-Only).
Chế độ: 100% Headless, sử dụng Mock DB, Mock SessionManager, Mock FileLogger.
"""

from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence
import unittest

from modules.m03_ui_notify_statistics.controllers import (
    MonitorStatsController,
    NotifyController,
    register_m03_routes,
)
from modules.m03_ui_notify_statistics.models import (
    MonitorRepository,
    NotificationRepository,
    StatisticsRepository,
)
from modules.m03_ui_notify_statistics.services import (
    MonitorService,
    NotificationService,
    StatisticsService,
)
from server.core.router import BusinessError, Router
from server.core.session_manager import ClientSession
from shared.constants import (
    NotifyAckStatus,
    NotifyLevels,
    NotifyRecipientGroups,
    NotifySendStatus,
    NotifyTypes,
    Roles,
    SlotStatus,
)
from shared.protocol import Actions, PushEvents


# ==============================================================================
# MOCKS CHO MÔI TRƯỜNG KIỂM THỬ HEADLESS
# ==============================================================================

class MockDbProvider:
    """Mock Database Provider giả lập PostgreSQL với ACID transaction & parameterized queries."""

    def __init__(self) -> None:
        self.accounts: List[Dict[str, Any]] = [
            {"ma_tai_khoan": 1, "ten_dang_nhap": "admin", "vai_tro": "admin", "trang_thai": "hoat_dong"},
            {"ma_tai_khoan": 2, "ten_dang_nhap": "quanly", "vai_tro": "quan_ly", "trang_thai": "hoat_dong"},
            {"ma_tai_khoan": 3, "ten_dang_nhap": "nhanvien", "vai_tro": "nhan_vien", "trang_thai": "hoat_dong"},
            {"ma_tai_khoan": 4, "ten_dang_nhap": "cudan", "vai_tro": "cu_dan", "trang_thai": "hoat_dong"},
            {"ma_tai_khoan": 5, "ten_dang_nhap": "cudan2", "vai_tro": "cu_dan", "trang_thai": "hoat_dong"},
        ]
        self.staff: List[Dict[str, Any]] = [
            {"ma_nhan_vien": 101, "ma_tai_khoan": 2, "ho_ten": "Trần Văn Minh Quản Lý"},
            {"ma_nhan_vien": 102, "ma_tai_khoan": 3, "ho_ten": "Nguyễn Văn Nhân Viên"},
        ]
        self.residents: List[Dict[str, Any]] = [
            {"ma_cu_dan": 201, "ma_tai_khoan": 4, "ho_ten": "Lê Cư Dân", "ma_can_ho": "A-1201"},
            {"ma_cu_dan": 202, "ma_tai_khoan": 5, "ho_ten": "Phạm Cư Dân 2", "ma_can_ho": "B-0504"},
        ]
        self.notifications: List[Dict[str, Any]] = []
        self.recipients: List[Dict[str, Any]] = []
        self.zones: List[Dict[str, Any]] = [
            {"ma_khu_vuc": "KVA", "ten_khu_vuc": "Khu A - Ô tô", "ma_loai_xe": "O_TO", "tong_so_cho": 50, "so_xe_dang_gui": 2, "trang_thai_khu_vuc": "hoat_dong", "ly_do_ngung": None},
            {"ma_khu_vuc": "KVB", "ten_khu_vuc": "Khu B - Xe máy", "ma_loai_xe": "XE_MAY", "tong_so_cho": 100, "so_xe_dang_gui": 5, "trang_thai_khu_vuc": "hoat_dong", "ly_do_ngung": None},
        ]
        self.slots: List[Dict[str, Any]] = [
            {"ma_vi_tri": "A-01", "ma_khu_vuc": "KVA", "ten_khu_vuc": "Khu A - Ô tô", "ma_loai_xe": "O_TO", "ten_vi_tri": "A-01", "nhom_vi_tri": "VIP", "trang_thai_vi_tri": "trong", "ly_do_ngung": None, "thoi_gian_cap_nhat": "2026-11-30 10:00:00"},
            {"ma_vi_tri": "A-02", "ma_khu_vuc": "KVA", "ten_khu_vuc": "Khu A - Ô tô", "ma_loai_xe": "O_TO", "ten_vi_tri": "A-02", "nhom_vi_tri": "TieuChuan", "trang_thai_vi_tri": "dang_co_xe", "ly_do_ngung": None, "thoi_gian_cap_nhat": "2026-11-30 10:00:00"},
            {"ma_vi_tri": "B-01", "ma_khu_vuc": "KVB", "ten_khu_vuc": "Khu B - Xe máy", "ma_loai_xe": "XE_MAY", "ten_vi_tri": "B-01", "nhom_vi_tri": "TieuChuan", "trang_thai_vi_tri": "da_phan_cho", "ly_do_ngung": None, "thoi_gian_cap_nhat": "2026-11-30 10:00:00"},
        ]
        self.active_resident_vehicles: List[Dict[str, Any]] = [
            {
                "ma_quan_ly_xe": 1,
                "ma_phuong_tien": 10,
                "ma_khu_vuc": "KVA",
                "ma_vi_tri": "A-02",
                "thoi_gian_vao": "2026-11-30 08:30:00",
                "bien_so_xe": "30A-99999",
                "ma_loai_xe": "O_TO",
                "ten_hang_dong_xe": "Mazda 3",
                "mau_xe": "Đỏ",
                "ten_chu_xe": "Lê Cư Dân",
                "ma_can_ho": "A-1201",
            }
        ]
        self.revenue_transactions: List[Dict[str, Any]] = [
            {"ngay_gd": "2026-11-28", "tong_tien": 1500000.0},
            {"ngay_gd": "2026-11-29", "tong_tien": 2000000.0},
        ]
        self.report_rows: List[Dict[str, Any]] = [
            {"ngay_ghi_nhan": "2026-11-28", "tong_luot": 25, "vl_oto": 5, "vl_xemay": 10, "cd_tong": 10, "tien_vang_lai": 120000.0},
            {"ngay_ghi_nhan": "2026-11-29", "tong_luot": 40, "vl_oto": 8, "vl_xemay": 15, "cd_tong": 17, "tien_vang_lai": 210000.0},
        ]
        self._next_notice_id = 1
        self._next_rec_id = 1

    @contextmanager
    def transaction(self):
        yield self

    def fetch_one(self, sql: str, params: Optional[Sequence[Any]] = None) -> Optional[Dict[str, Any]]:
        sql_clean = " ".join(sql.strip().split())
        params = params or ()

        if "SELECT ma_nhan_vien FROM nhan_vien WHERE ma_tai_khoan = %s" in sql_clean:
            acc_id = int(params[0])
            for nv in self.staff:
                if nv["ma_tai_khoan"] == acc_id:
                    return {"ma_nhan_vien": nv["ma_nhan_vien"]}
            return None

        if "SELECT ho_ten FROM nhan_vien WHERE ma_nhan_vien = %s" in sql_clean:
            nv_id = int(params[0])
            for nv in self.staff:
                if nv["ma_nhan_vien"] == nv_id:
                    return {"ho_ten": nv["ho_ten"]}
            return None

        if "SELECT ma_thong_bao, ma_nguoi_gui" in sql_clean and "FROM thong_bao WHERE ma_thong_bao = %s" in sql_clean:
            nid = int(params[0])
            for tb in self.notifications:
                if tb["ma_thong_bao"] == nid:
                    return dict(tb)
            return None

        if "SELECT nn.ma_tiep_nhan" in sql_clean and "WHERE nn.ma_thong_bao = %s AND nn.ma_tai_khoan_nhan = %s" in sql_clean:
            nid = int(params[0])
            uid = int(params[1])
            for rec in self.recipients:
                if rec["ma_thong_bao"] == nid and rec["ma_tai_khoan_nhan"] == uid:
                    tb = next((t for t in self.notifications if t["ma_thong_bao"] == nid), {})
                    return {**rec, **tb, "ten_nguoi_gui": "Ban Quản Lý"}
            return None

        if "SELECT COUNT(*) AS so_luong FROM quan_ly_phuong_tien_ra_vao" in sql_clean:
            return {"so_luong": len(self.active_resident_vehicles)}

        return None

    def fetch_all(self, sql: str, params: Optional[Sequence[Any]] = None) -> List[Dict[str, Any]]:
        sql_clean = " ".join(sql.strip().split())
        params = list(params or ())

        if "FROM tai_khoan" in sql_clean:
            if "WHERE ma_tai_khoan = %s" in sql_clean:
                target_id = int(params[0])
                return [dict(a) for a in self.accounts if a["ma_tai_khoan"] == target_id]
            if "WHERE vai_tro = %s" in sql_clean:
                role = str(params[0])
                return [dict(a) for a in self.accounts if a["vai_tro"] == role]
            return [dict(a) for a in self.accounts]

        if "FROM thong_bao tb" in sql_clean:
            items = []
            for tb in self.notifications:
                items.append({**tb, "ten_nguoi_gui": "Trần Văn Minh Quản Lý"})
            return items

        if "FROM nguoi_nhan_thong_bao" in sql_clean and "ma_thong_bao = %s" in sql_clean:
            nid = int(params[0])
            return [dict(r) for r in self.recipients if r["ma_thong_bao"] == nid]

        if "FROM nguoi_nhan_thong_bao nn" in sql_clean and "WHERE nn.ma_tai_khoan_nhan = %s" in sql_clean:
            uid = int(params[0])
            items = []
            for rec in self.recipients:
                if rec["ma_tai_khoan_nhan"] == uid:
                    tb = next((t for t in self.notifications if t["ma_thong_bao"] == rec["ma_thong_bao"]), {})
                    items.append({**rec, **tb, "ten_nguoi_gui": "Ban Quản Lý"})
            return items

        if "FROM nguoi_nhan_thong_bao nn" in sql_clean and "JOIN tai_khoan tk" in sql_clean:
            items = []
            for rec in self.recipients:
                tk = next((a for a in self.accounts if a["ma_tai_khoan"] == rec["ma_tai_khoan_nhan"]), {})
                items.append({**rec, "ten_dang_nhap": tk.get("ten_dang_nhap"), "vai_tro": tk.get("vai_tro"), "ho_ten_nhan": tk.get("ten_dang_nhap")})
            return items

        if "FROM khu_vuc" in sql_clean:
            return [dict(z) for z in self.zones]

        if "FROM vi_tri_do v" in sql_clean:
            return [dict(s) for s in self.slots]

        if "FROM phan_bo_cho_do pb" in sql_clean:
            return []

        if "FROM vi_tri_do" in sql_clean and "GROUP BY trang_thai_vi_tri" in sql_clean:
            counts: Dict[str, int] = {}
            for s in self.slots:
                st = s["trang_thai_vi_tri"]
                counts[st] = counts.get(st, 0) + 1
            return [{"trang_thai_vi_tri": k, "so_luong": v} for k, v in counts.items()]

        if "FROM quan_ly_phuong_tien_ra_vao ql" in sql_clean:
            return [dict(x) for x in self.active_resident_vehicles]

        if "FROM bao_cao_luot_va_thu_phi" in sql_clean:
            return [dict(r) for r in self.report_rows]

        if "FROM giao_dich_thanh_toan" in sql_clean:
            return [dict(t) for t in self.revenue_transactions]

        return []

    def execute(self, sql: str, params: Optional[Sequence[Any]] = None) -> int:
        sql_clean = " ".join(sql.strip().split())
        params = list(params or ())

        if "UPDATE nguoi_nhan_thong_bao SET trang_thai_tiep_nhan =" in sql_clean:
            uid = int(params[1])
            count = 0
            for r in self.recipients:
                if r["ma_tai_khoan_nhan"] == uid and r["trang_thai_tiep_nhan"] == NotifyAckStatus.CHUA_TIEP_NHAN.value:
                    r["trang_thai_tiep_nhan"] = NotifyAckStatus.DA_TIEP_NHAN.value
                    count += 1
            return count

        if "UPDATE nguoi_nhan_thong_bao SET da_doc = TRUE" in sql_clean:
            uid = int(params[1])
            count = 0
            for r in self.recipients:
                if r["ma_tai_khoan_nhan"] == uid and not r["da_doc"]:
                    r["da_doc"] = True
                    r["trang_thai_tiep_nhan"] = NotifyAckStatus.DA_TIEP_NHAN.value
                    count += 1
            return count

        return 0

    def execute_returning(self, sql: str, params: Optional[Sequence[Any]] = None) -> Optional[Dict[str, Any]]:
        sql_clean = " ".join(sql.strip().split())
        params = list(params or ())

        if "INSERT INTO thong_bao" in sql_clean:
            row = {
                "ma_thong_bao": self._next_notice_id,
                "ma_nguoi_gui": int(params[0]),
                "tieu_de": str(params[1]),
                "noi_dung": str(params[2]),
                "loai_thong_bao": str(params[3]),
                "muc_do": str(params[4]),
                "nhom_nguoi_nhan": str(params[5]),
                "thoi_gian_gui": datetime.now().isoformat(timespec="seconds"),
            }
            self._next_notice_id += 1
            self.notifications.append(row)
            return dict(row)

        if "INSERT INTO nguoi_nhan_thong_bao" in sql_clean:
            row = {
                "ma_tiep_nhan": self._next_rec_id,
                "ma_thong_bao": int(params[0]),
                "ma_tai_khoan_nhan": int(params[1]),
                "trang_thai_gui": str(params[2]),
                "so_lan_gui_lai": 0,
                "trang_thai_tiep_nhan": str(params[3]),
                "da_doc": False,
                "thoi_gian_tiep_nhan": None,
            }
            self._next_rec_id += 1
            self.recipients.append(row)
            return dict(row)

        if "UPDATE nguoi_nhan_thong_bao SET so_lan_gui_lai = so_lan_gui_lai + 1" in sql_clean:
            new_status = str(params[0])
            rec_id = int(params[1])
            for r in self.recipients:
                if r["ma_tiep_nhan"] == rec_id:
                    r["so_lan_gui_lai"] += 1
                    r["trang_thai_gui"] = new_status
                    return dict(r)
            return None

        if "UPDATE nguoi_nhan_thong_bao SET da_doc = TRUE" in sql_clean:
            nid = int(params[1])
            uid = int(params[2])
            for r in self.recipients:
                if r["ma_thong_bao"] == nid and r["ma_tai_khoan_nhan"] == uid:
                    r["da_doc"] = True
                    r["trang_thai_tiep_nhan"] = NotifyAckStatus.DA_TIEP_NHAN.value
                    return dict(r)
            return None

        if "UPDATE nguoi_nhan_thong_bao SET trang_thai_tiep_nhan =" in sql_clean and "RETURNING" in sql_clean:
            nid = int(params[1])
            uid = int(params[2])
            for r in self.recipients:
                if r["ma_thong_bao"] == nid and r["ma_tai_khoan_nhan"] == uid:
                    r["trang_thai_tiep_nhan"] = NotifyAckStatus.DA_TIEP_NHAN.value
                    return dict(r)
            return None

        return None


class MockSessionManager:
    """Mock SessionManager giả lập theo dõi phiên và phát sự kiện push."""

    def __init__(self) -> None:
        self.pushed_events: List[Dict[str, Any]] = []

    def list_sessions(self, authenticated_only: bool = False) -> List[Dict[str, Any]]:
        return [
            {"session_id": "sess-admin", "ma_tai_khoan": 1, "vai_tro": "admin"},
            {"session_id": "sess-quanly", "ma_tai_khoan": 2, "vai_tro": "quan_ly"},
            {"session_id": "sess-nhanvien", "ma_tai_khoan": 3, "vai_tro": "nhan_vien"},
            {"session_id": "sess-cudan", "ma_tai_khoan": 4, "vai_tro": "cu_dan"},
        ]

    def push_to_users(
        self, user_ids: Sequence[int], event: str, data: Dict[str, Any]
    ) -> Dict[str, List[int]]:
        candidate_set = set(user_ids)
        online_users = {1, 2, 3, 4}
        success = [uid for uid in candidate_set if uid in online_users]
        failed = [uid for uid in candidate_set if uid not in online_users]
        self.pushed_events.append({"event": event, "data": data, "target_ids": list(user_ids)})
        return {"gui_thanh_cong": success, "gui_that_bai": failed}


class MockFileLogger:
    """Mock FileLogger giả lập ghi audit/error log và truy vấn parking_history."""

    def __init__(self) -> None:
        self.audits: List[Dict[str, Any]] = []
        self.history_logs: List[Dict[str, Any]] = [
            {
                "ma_luot_gui": "VL-001",
                "bien_so_xe": "29A-12345",
                "ma_loai_xe": "O_TO",
                "ma_khu_vuc": "KVA",
                "loai_khach": "vang_lai",
                "thoi_gian_vao": "2026-11-28 07:15:00",
                "thoi_gian_ra": "2026-11-28 11:30:00",
                "tien_thu": 30000.0,
                "trang_thai": "da_ra_bai",
                "anh_vao": "storage/gates_in/img1.jpg",
                "anh_ra": "storage/gates_out/img1_out.jpg",
                "ma_nhan_vien_vao": 101,
                "ma_nhan_vien_ra": 102,
            },
            {
                "ma_luot_gui": "CD-1",
                "bien_so_xe": "30A-99999",
                "ma_loai_xe": "O_TO",
                "ma_khu_vuc": "KVA",
                "loai_khach": "cu_dan",
                "thoi_gian_vao": "2026-11-29 08:30:00",
                "thoi_gian_ra": None,
                "tien_thu": 0.0,
                "trang_thai": "dang_gui",
                "anh_vao": "",
                "anh_ra": "",
                "ma_nhan_vien_vao": 101,
                "ma_nhan_vien_ra": None,
            },
        ]

    def log_audit(self, **kwargs: Any) -> None:
        self.audits.append(kwargs)

    def log_error(self, **kwargs: Any) -> None:
        pass

    def query_logs(self, log_type: str, limit: int = 0, **kwargs: Any) -> List[Dict[str, Any]]:
        if log_type == "parking_history":
            return list(self.history_logs)
        return []


class MockStateStore:
    """Mock StateStore lưu trữ lượt xe vãng lai trên RAM."""

    def __init__(self) -> None:
        self.visitors = [
            {
                "ma_luot_gui": "VL-999",
                "bien_so_xe": "51G-88888",
                "ma_loai_xe": "O_TO",
                "ma_khu_vuc": "KVA",
                "ma_vi_tri": "A-01",
                "thoi_gian_vao": "2026-11-30 09:00:00",
            }
        ]

    def list_open_visitor_sessions(self) -> List[Dict[str, Any]]:
        return list(self.visitors)

    def count_open_visitors(self) -> int:
        return len(self.visitors)


# ==============================================================================
# TEST SUITE CHÍNH CHO M03
# ==============================================================================

class TestM03ServerModular(unittest.TestCase):
    """Kiểm thử toàn diện tầng Model, Service, Controller của Module M03."""

    def setUp(self) -> None:
        self.db = MockDbProvider()
        self.session_mgr = MockSessionManager()
        self.file_logger = MockFileLogger()
        self.state_store = MockStateStore()

        self.notify_repo = NotificationRepository(db_provider=self.db)
        self.monitor_repo = MonitorRepository(db_provider=self.db)
        self.stats_repo = StatisticsRepository(db_provider=self.db)

        self.notify_service = NotificationService(
            repository=self.notify_repo,
            session_manager=self.session_mgr,
            file_logger=self.file_logger,
        )
        self.monitor_service = MonitorService(
            repository=self.monitor_repo,
            state_store=self.state_store,
            file_logger=self.file_logger,
        )
        self.stats_service = StatisticsService(
            repository=self.stats_repo,
            file_logger=self.file_logger,
            state_store=self.state_store,
        )

        self.notify_controller = NotifyController(service=self.notify_service)
        self.monitor_stats_controller = MonitorStatsController(
            monitor_service=self.monitor_service,
            statistics_service=self.stats_service,
        )

        self.router = Router(file_logger=self.file_logger)
        self.notify_controller.register_routes(self.router)
        self.monitor_stats_controller.register_routes(self.router)

        # Tạo ClientSession mẫu cho 4 vai trò
        self.sess_quanly = ClientSession(
            session_id="s-ql",
            sock=None,  # type: ignore
            ip_address="127.0.0.1",
            port=5001,
            ma_tai_khoan=2,
            ten_dang_nhap="quanly",
            vai_tro=Roles.QUAN_LY.value,
            ma_nhan_vien=101,
            ho_ten="Trần Văn Minh Quản Lý",
        )
        self.sess_cudan = ClientSession(
            session_id="s-cd",
            sock=None,  # type: ignore
            ip_address="127.0.0.1",
            port=5002,
            ma_tai_khoan=4,
            ten_dang_nhap="cudan",
            vai_tro=Roles.CU_DAN.value,
            ho_ten="Lê Cư Dân",
        )
        self.sess_nhanvien = ClientSession(
            session_id="s-nv",
            sock=None,  # type: ignore
            ip_address="127.0.0.1",
            port=5003,
            ma_tai_khoan=3,
            ten_dang_nhap="nhanvien",
            vai_tro=Roles.NHAN_VIEN.value,
            ma_nhan_vien=102,
            ho_ten="Nguyễn Văn Nhân Viên",
        )
        self.sess_admin = ClientSession(
            session_id="s-adm",
            sock=None,  # type: ignore
            ip_address="127.0.0.1",
            port=5004,
            ma_tai_khoan=1,
            ten_dang_nhap="admin",
            vai_tro=Roles.ADMIN.value,
        )

    # --------------------------------------------------------------------------
    # 1. KIỂM THỬ REPOSITORIES (MODELS)
    # --------------------------------------------------------------------------
    def test_notification_repository_crud(self) -> None:
        """Kiểm tra NotificationRepository thực thi đúng parameterized SQL."""
        # 1. resolve_sender_nhan_vien_id
        nv_id = self.notify_repo.resolve_sender_nhan_vien_id(2)
        self.assertEqual(nv_id, 101)

        # 2. fetch_target_accounts
        targets = self.notify_repo.fetch_target_accounts("cu_dan")
        self.assertEqual(len(targets), 2)
        self.assertEqual(targets[0]["vai_tro"], "cu_dan")

        # 3. insert_notification & insert_recipient
        notice = self.notify_repo.insert_notification(
            ma_nguoi_gui=101,
            tieu_de="Thông báo kiểm tra",
            noi_dung="Nội dung test model",
            loai_thong_bao=NotifyTypes.BAO_TRI_KY_THUAT.value,
            muc_do=NotifyLevels.BINH_THUONG.value,
            nhom_nguoi_nhan=NotifyRecipientGroups.CU_DAN.value,
        )
        self.assertIsNotNone(notice.get("ma_thong_bao"))
        nid = notice["ma_thong_bao"]

        rec = self.notify_repo.insert_recipient(
            ma_thong_bao=nid,
            ma_tai_khoan_nhan=4,
            trang_thai_gui=NotifySendStatus.GUI_THANH_CONG.value,
            trang_thai_tiep_nhan=NotifyAckStatus.CHUA_TIEP_NHAN.value,
        )
        self.assertEqual(rec["ma_thong_bao"], nid)

        # 4. list_sent & user inbox
        sent = self.notify_repo.list_sent_notifications()
        self.assertTrue(len(sent) >= 1)

        inbox = self.notify_repo.get_user_inbox(4)
        self.assertTrue(len(inbox) >= 1)

    def test_monitor_and_stats_repositories(self) -> None:
        """Kiểm tra MonitorRepository và StatisticsRepository."""
        zones = self.monitor_repo.get_all_zones()
        self.assertEqual(len(zones), 2)

        available_slots = self.monitor_repo.get_available_slots()
        self.assertTrue(len(available_slots) >= 1)

        turns = self.stats_repo.get_turns_from_reports()
        self.assertEqual(len(turns), 2)

        rev = self.stats_repo.get_monthly_resident_revenue()
        self.assertEqual(len(rev), 2)

        name = self.stats_repo.get_staff_name(101)
        self.assertEqual(name, "Trần Văn Minh Quản Lý")

    # --------------------------------------------------------------------------
    # 2. KIỂM THỬ WORKFLOW 01: NOTIFICATION SERVICE (DRAFT -> PUBLISH -> RETRY -> ACK)
    # --------------------------------------------------------------------------
    def test_workflow01_notification_full_cycle(self) -> None:
        """Kiểm tra Workflow 01: Soạn nháp RAM -> Phát Push -> Đọc hộp thư -> ACK khẩn cấp."""
        # 1. Soạn nháp trên RAM Server
        draft_payload = {
            "tieu_de": "Cảnh báo ngập tầng hầm",
            "noi_dung": "Nước ngập tầng hầm B1, cư dân khẩn trương di chuyển xe.",
            "loai_thong_bao": NotifyTypes.KHAN_CAP.value,
            "muc_do": NotifyLevels.KHAN_CAP.value,
            "nhom_nguoi_nhan": NotifyRecipientGroups.TAT_CA.value,
        }
        draft_res = self.notify_service.save_draft(self.sess_quanly, draft_payload)
        draft_id = draft_res["draft_id"]
        self.assertTrue(draft_id.startswith("DRAFT-"))
        self.assertIsNotNone(self.notify_service.get_draft(draft_id))

        # 2. Phát hành thông báo kèm draft_id
        pub_payload = {"draft_id": draft_id}
        pub_res = self.notify_service.publish(self.sess_quanly, pub_payload)
        self.assertEqual(pub_res["push_event"], PushEvents.EMERGENCY_ALERT)
        self.assertTrue(pub_res["so_gui_thanh_cong"] >= 1)
        self.assertIsNone(self.notify_service.get_draft(draft_id), "Draft phải được xóa sau khi phát")

        nid = pub_res["thong_bao"]["ma_thong_bao"]
        self.assertTrue(len(self.session_mgr.pushed_events) >= 1)
        self.assertEqual(self.session_mgr.pushed_events[-1]["event"], PushEvents.EMERGENCY_ALERT)

        # 3. Cư dân mở hộp thư & kiểm tra thông báo
        inbox_res = self.notify_service.get_my_inbox(self.sess_cudan, {"auto_ack": True})
        self.assertTrue(inbox_res["total"] >= 1)
        self.assertTrue(inbox_res["emergency_unread_count"] >= 1)

        # 4. Xác nhận tiếp nhận khẩn cấp (ACK Workflow 01)
        ack_res = self.notify_service.ack_emergency(self.sess_cudan, {"ma_thong_bao": nid})
        self.assertEqual(ack_res["recipient"]["trang_thai_tiep_nhan"], NotifyAckStatus.DA_TIEP_NHAN.value)

        # 5. Đánh dấu đã đọc
        read_res = self.notify_service.mark_read(self.sess_cudan, {"ma_thong_bao": nid})
        self.assertTrue(read_res["recipient"]["da_doc"])

    def test_workflow01_validation_and_retry(self) -> None:
        """Kiểm tra xử lý lỗi đầu vào và quy trình Retry thông báo thất bại."""
        # 1. Validation lỗi
        with self.assertRaises(BusinessError) as ctx:
            self.notify_service.publish(self.sess_quanly, {"tieu_de": "", "noi_dung": "Test"})
        self.assertIn("tiêu đề", str(ctx.exception))

        # 2. Phát thông báo có tài khoản giả lập thất bại
        pub_res = self.notify_service.publish(
            self.sess_quanly,
            {
                "tieu_de": "Test Retry",
                "noi_dung": "Nội dung gửi thử",
                "loai_thong_bao": NotifyTypes.BAO_TRI_KY_THUAT.value,
                "muc_do": NotifyLevels.BINH_THUONG.value,
                "nhom_nguoi_nhan": NotifyRecipientGroups.CU_DAN.value,
                "simulate_failed_account_ids": [4],
            },
        )
        nid = pub_res["thong_bao"]["ma_thong_bao"]
        self.assertEqual(pub_res["so_gui_that_bai"], 1)

        # 3. Thử gửi lại (Retry)
        retry_res = self.notify_service.retry_failed(self.sess_quanly, {"ma_thong_bao": nid})
        self.assertEqual(retry_res["ma_thong_bao"], nid)
        self.assertEqual(retry_res["retried_count"], 1)
        self.assertEqual(retry_res["so_gui_thanh_cong"], 1)

    # --------------------------------------------------------------------------
    # 3. KIỂM THỬ MONITOR & STATISTICS SERVICE
    # --------------------------------------------------------------------------
    def test_monitor_overview_map_and_capacity(self) -> None:
        """Kiểm tra tổng hợp bản đồ 2D/3D và năng lực bãi đỗ."""
        overview = self.monitor_service.get_overview_map({})
        self.assertIn("zones", overview)
        self.assertIn("slots", overview)
        self.assertIn("summary", overview)
        self.assertEqual(len(overview["zones"]), 2)
        self.assertTrue(len(overview["slots"]) >= 3)
        self.assertTrue(overview["summary"]["tong_suc_chua"] >= 150)

        # Kiểm tra lọc ô trống
        avail = self.monitor_service.get_available_slots({"ma_khu_vuc": "KVA"})
        self.assertTrue(len(avail["items"]) >= 1)

        # Kiểm tra xe đang đỗ
        active = self.monitor_service.get_active_parkings({})
        self.assertTrue(active["total"] >= 2, "Cần có cả xe cư dân và xe vãng lai từ StateStore")

    def test_statistics_and_history_service(self) -> None:
        """Kiểm tra thống kê biểu đồ 1.8 và lịch sử 1.9."""
        turns = self.stats_service.get_vehicle_turns({"start_date": "2026-11-28", "end_date": "2026-11-29"})
        self.assertTrue(turns["tong_luot"] >= 2)

        comp = self.stats_service.get_resident_vs_visitor({"start_date": "2026-11-28", "end_date": "2026-11-29"})
        self.assertTrue(comp["tong_cu_dan"] >= 27)
        self.assertTrue(comp["tong_vang_lai"] >= 38)

        rev = self.stats_service.get_revenue_statistics({"start_date": "2026-11-28", "end_date": "2026-11-29"})
        self.assertTrue(rev["tong_doanh_thu"] >= 3500000.0)

        # Tra cứu lịch sử xe vào/ra
        entries = self.stats_service.get_history_entries({})
        self.assertTrue(entries["total"] >= 1)

        exits = self.stats_service.get_history_exits({})
        self.assertTrue(exits["total"] >= 1)

        # Chi tiết lượt gửi kèm 2 ảnh
        detail = self.stats_service.get_history_session_detail({"ma_luot_gui": "VL-001"})
        self.assertEqual(detail["session"]["ten_nhan_vien_vao"], "Trần Văn Minh Quản Lý")
        self.assertEqual(detail["session"]["ten_nhan_vien_ra"], "Nguyễn Văn Nhân Viên")

    # --------------------------------------------------------------------------
    # 4. KIỂM THỬ ROUTER DISPATCH, RBAC & CHẾ ĐỘ ADMIN READ-ONLY
    # --------------------------------------------------------------------------
    def test_router_dispatch_and_rbac(self) -> None:
        """Kiểm tra điều phối request qua Server Router, phân quyền RBAC và chặn ghi Admin."""
        # 1. Quản lý phát thông báo thành công
        res = self.router.dispatch(
            self.sess_quanly,
            Actions.NOTIFY_PUBLISH,
            {
                "tieu_de": "Thông báo nội bộ",
                "noi_dung": "Kính gửi ban quản lý.",
                "loai_thong_bao": NotifyTypes.BAO_TRI_KY_THUAT.value,
                "muc_do": NotifyLevels.BINH_THUONG.value,
                "nhom_nguoi_nhan": NotifyRecipientGroups.NHAN_VIEN.value,
            },
            request_id="req-1",
        )
        self.assertTrue(res["ok"])
        nid = res["data"]["thong_bao"]["ma_thong_bao"]

        # 2. Cư dân không có quyền phát thông báo -> FORBIDDEN
        res_fail = self.router.dispatch(
            self.sess_cudan,
            Actions.NOTIFY_PUBLISH,
            {"tieu_de": "Hack", "noi_dung": "Fail"},
            request_id="req-2",
        )
        self.assertFalse(res_fail["ok"])
        self.assertEqual(res_fail["error_code"], "FORBIDDEN")

        # 3. Admin bị chặn toàn bộ thao tác ghi (ADMIN_READ_ONLY)
        res_adm_write = self.router.dispatch(
            self.sess_admin,
            Actions.NOTIFY_MARK_READ,
            {"ma_thong_bao": nid},
            request_id="req-3",
        )
        self.assertFalse(res_adm_write["ok"])
        self.assertEqual(res_adm_write["error_code"], "ADMIN_READ_ONLY")

        # 4. Admin được xem danh sách thông báo và giám sát bãi xe
        res_adm_read = self.router.dispatch(
            self.sess_admin,
            Actions.MONITOR_OVERVIEW_MAP,
            {},
            request_id="req-4",
        )
        self.assertTrue(res_adm_read["ok"])
        self.assertIn("zones", res_adm_read["data"])

    def test_factory_register_m03_routes(self) -> None:
        """Kiểm tra hàm khởi tạo trọn gói register_m03_routes."""
        test_router = Router(file_logger=self.file_logger)
        bundle = register_m03_routes(
            router=test_router,
            session_manager=self.session_mgr,
            file_logger=self.file_logger,
            state_store=self.state_store,
            db_provider=self.db,
        )
        self.assertIn("notify_controller", bundle)
        self.assertIn("monitor_stats_controller", bundle)
        self.assertTrue(test_router.has_action(Actions.NOTIFY_PUBLISH))
        self.assertTrue(test_router.has_action(Actions.MONITOR_OVERVIEW_MAP))
        self.assertTrue(test_router.has_action(Actions.STATS_REVENUE))


if __name__ == "__main__":
    unittest.main()
