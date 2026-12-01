"""Tầng Nghiệp vụ (Service) Tổng hợp Dashboard Quản lý 1.1 (M01).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Nghiệp vụ: 1.1.1 (Yêu cầu chờ duyệt), 1.1.2 (Xe đang gửi & chỗ trống),
           1.1.3 (Doanh thu & phí cư dân), 1.1.4 (Cảnh báo hệ thống & bãi xe).
Quy tắc:
- Kế thừa BaseService từ shared.base.
- Phối hợp AdminQueryRepository, AuditLogRepository và StateStore.
- Không import PySide6 / GUI, an toàn tuyệt đối trên Headless Server.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from modules.m01_core_network.models.admin_query_repository import AdminQueryRepository
from modules.m01_core_network.models.audit_log_repository import AuditLogRepository
from shared.base import BaseService
from shared.constants import LogLevels, SlotStatus


class DashboardSummaryService(BaseService):
    """Tổng hợp 4 khối KPI Dashboard cho Quản lý chung cư và Admin Read-Only (4.5)."""

    def __init__(
        self,
        admin_repo: AdminQueryRepository,
        audit_repo: AuditLogRepository,
        state_store: Any = None,
        file_logger: Optional[Any] = None,
    ) -> None:
        super().__init__(file_logger=file_logger)
        self.admin_repo = admin_repo
        self.audit_repo = audit_repo
        self.state_store = state_store

    def get_dashboard_summary(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Tổng hợp trọn bộ 4 nhóm KPI Dashboard (1.1.1 – 1.1.4)."""
        data = payload or {}
        ky_thu = str(data.get("ky_thu_thang_nam") or datetime.now().strftime("%m/%Y"))
        today_str = datetime.now().date().isoformat()

        return {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "db_connected": self.admin_repo.is_db_available(),
            "ky_thu_thang_nam": ky_thu,
            "pending_requests": self.collect_pending_requests(),
            "parking_capacity": self.collect_parking_capacity(),
            "revenue_summary": self.collect_revenue_summary(ky_thu, today_str),
            "system_alerts": self.collect_system_alerts(),
        }

    def collect_pending_requests(self) -> Dict[str, Any]:
        """1.1.1: Yêu cầu đang chờ duyệt (đăng ký/sửa/ngừng xe & mua thêm chỗ)."""
        vehicle_reqs = self.admin_repo.get_pending_vehicle_requests(limit=20)
        slot_reqs = self.admin_repo.get_pending_slot_requests(limit=20)
        combined = sorted(
            [*vehicle_reqs, *slot_reqs],
            key=lambda item: str(item.get("thoi_gian_gui") or ""),
            reverse=True,
        )
        return {
            "so_yeu_cau_xe": len(vehicle_reqs),
            "so_yeu_cau_mua_cho": len(slot_reqs),
            "tong_cho_duyet": len(vehicle_reqs) + len(slot_reqs),
            "items": combined[:20],
        }

    def collect_parking_capacity(self) -> Dict[str, Any]:
        """1.1.2: Xe đang gửi và chỗ còn trống theo khu vực & vị trí đỗ."""
        zones = self.admin_repo.get_zones_capacity()
        slot_stats = self.admin_repo.get_slot_status_counts()
        resident_in_count = self.admin_repo.count_active_resident_vehicles()

        slot_counts = {
            SlotStatus.TRONG.value: 0,
            SlotStatus.DA_PHAN_CHO.value: 0,
            SlotStatus.DANG_CO_XE.value: 0,
            SlotStatus.NGUNG_SU_DUNG.value: 0,
        }
        for row in slot_stats:
            status = str(row.get("trang_thai_vi_tri") or "")
            if status in slot_counts:
                slot_counts[status] = int(row.get("so_luong") or 0)

        visitor_in_count = (
            int(self.state_store.count_open_visitors())
            if self.state_store is not None and hasattr(self.state_store, "count_open_visitors")
            else 0
        )
        tong_suc_chua = sum(int(z.get("tong_so_cho") or 0) for z in zones)
        tong_dang_gui_khu_vuc = sum(int(z.get("so_xe_dang_gui") or 0) for z in zones)
        tong_xe_dang_gui = max(tong_dang_gui_khu_vuc, resident_in_count + visitor_in_count)
        cho_con_trong = (
            max(0, tong_suc_chua - tong_xe_dang_gui)
            if tong_suc_chua > 0
            else slot_counts[SlotStatus.TRONG.value]
        )

        return {
            "tong_suc_chua": tong_suc_chua,
            "tong_xe_dang_gui": tong_xe_dang_gui,
            "xe_cu_dan_dang_gui": resident_in_count,
            "xe_vang_lai_dang_gui": visitor_in_count,
            "cho_con_trong": cho_con_trong,
            "chi_tiet_vi_tri": slot_counts,
            "khu_vuc": zones,
        }

    def collect_revenue_summary(self, ky_thu: str, today_str: str) -> Dict[str, Any]:
        """1.1.3: Doanh thu và phí cư dân (hóa đơn tháng + giao dịch + vãng lai)."""
        invoice_row = self.admin_repo.get_monthly_invoice_summary(ky_thu)
        doanh_thu_vang_lai = self.admin_repo.get_daily_visitor_revenue(today_str)
        tong_giao_dich = self.admin_repo.get_monthly_transaction_total(ky_thu)

        da_thu_cu_dan = float(invoice_row.get("da_thu_cu_dan") or 0)
        return {
            "ky_thu_thang_nam": ky_thu,
            "tong_phai_thu_cu_dan": float(invoice_row.get("tong_phai_thu") or 0),
            "da_thu_cu_dan": da_thu_cu_dan,
            "con_no_cu_dan": float(invoice_row.get("con_no_cu_dan") or 0),
            "so_hoa_don_da_thu": int(invoice_row.get("so_hoa_don_da_thu") or 0),
            "so_hoa_don_chua_thu": int(invoice_row.get("so_hoa_don_chua_thu") or 0),
            "tong_giao_dich_thanh_cong": tong_giao_dich,
            "doanh_thu_vang_lai_hom_nay": doanh_thu_vang_lai,
            "tong_doanh_thu_hien_thi": da_thu_cu_dan + doanh_thu_vang_lai,
        }

    def collect_system_alerts(self) -> Dict[str, Any]:
        """1.1.4: Cảnh báo hệ thống và bãi xe từ error_*.jsonl và khu_vuc/vi_tri_do."""
        alert_items: List[Dict[str, Any]] = self.audit_repo.query_recent_error_alerts(limit=50)

        for z in self.admin_repo.get_stopped_zones():
            alert_items.append(
                {
                    "timestamp": datetime.now().isoformat(timespec="seconds"),
                    "muc_do": LogLevels.WARN.value,
                    "nguon": "khu_vuc",
                    "ma_loi": "ZONE_DISABLED",
                    "noi_dung": (
                        f"Khu vực {z.get('ma_khu_vuc')} đang ngừng sử dụng: "
                        f"{z.get('ly_do_ngung') or 'Không rõ lý do'}"
                    ),
                }
            )

        for s in self.admin_repo.get_stopped_slots(limit=10):
            alert_items.append(
                {
                    "timestamp": str(s.get("thoi_gian_cap_nhat") or ""),
                    "muc_do": LogLevels.WARN.value,
                    "nguon": "vi_tri_do",
                    "ma_loi": "SLOT_DISABLED",
                    "noi_dung": (
                        f"Vị trí {s.get('ma_vi_tri')} ({s.get('ma_khu_vuc')}) ngừng sử dụng: "
                        f"{s.get('ly_do_ngung') or 'Bảo trì'}"
                    ),
                }
            )

        alert_items.sort(key=lambda item: str(item.get("timestamp") or ""), reverse=True)
        return {
            "tong_canh_bao": len(alert_items),
            "items": alert_items[:25],
        }
