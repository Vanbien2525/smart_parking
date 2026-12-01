"""Kiểm thử Giao diện PySide6 Offscreen cho Module M01 (Dashboard & Admin Read-Only).

Phụ trách nghiệp vụ: Nguyễn Văn Biên (@Vanbien2525)
Hỗ trợ tái cấu trúc: Trần Văn Minh (@VanMinh11033)
Lưu ý: Chỉ chạy khi môi trường có PySide6; tự động SKIP trên Headless Server.
"""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtWidgets import QApplication, QPushButton, QVBoxLayout, QWidget

    _HAS_PYSIDE6 = True
except ImportError:
    _HAS_PYSIDE6 = False


@unittest.skipUnless(_HAS_PYSIDE6, "Yêu cầu PySide6 để kiểm thử giao diện Desktop Client")
class TestM01ClientAdminViews(unittest.TestCase):
    """Kiểm thử DashboardView, AdminAccountsView, AdminSessionsView, AdminLogsView & AdminWindow."""

    def test_dashboard_and_admin_read_only_views_render(self) -> None:
        from modules.m01_core_network.client.views import (
            AdminAccountsView,
            AdminLogsView,
            AdminReadOnlyWrapper,
            AdminSessionsView,
            AdminWindow,
            DashboardView,
        )

        _app = QApplication.instance() or QApplication([])

        dash = DashboardView()
        dash.apply_dashboard_data(
            {
                "generated_at": "2026-12-01T09:00:00",
                "ky_thu_thang_nam": "12/2026",
                "pending_requests": {"tong_cho_duyet": 2, "so_yeu_cau_xe": 1, "so_yeu_cau_mua_cho": 1, "items": []},
                "parking_capacity": {"tong_xe_dang_gui": 5, "cho_con_trong": 35, "xe_cu_dan_dang_gui": 4, "xe_vang_lai_dang_gui": 1, "khu_vuc": []},
                "revenue_summary": {"tong_doanh_thu_hien_thi": 2_000_000, "da_thu_cu_dan": 1_800_000, "con_no_cu_dan": 200_000, "doanh_thu_vang_lai_hom_nay": 200_000},
                "system_alerts": {"tong_canh_bao": 0, "items": []},
            }
        )
        self.assertEqual(dash.card_pending.lbl_value.text(), "2")

        acc_view = AdminAccountsView()
        acc_view.set_accounts([{"ma_tai_khoan": 2, "ten_dang_nhap": "quanly01", "ho_ten": "QL", "vai_tro": "quan_ly", "trang_thai": "hoat_dong"}])
        self.assertEqual(acc_view.tbl_accounts.rowCount(), 1)

        sess_view = AdminSessionsView()
        sess_view.set_sessions([{"session_id": "s1", "endpoint": "127.0.0.1:5000", "ten_dang_nhap": "quanly01", "vai_tro": "quan_ly", "trang_thai_ket_noi": "online"}])
        self.assertEqual(sess_view.tbl_sessions.rowCount(), 1)

        logs_view = AdminLogsView()
        logs_view.set_logs("audit", [{"timestamp": "2026-12-01", "ten_dang_nhap": "ql", "vai_tro": "quan_ly", "loai_thao_tac": "DUYET", "doi_tuong": "xe", "ma_doi_tuong": 1}])
        self.assertEqual(logs_view.tbl_audit.rowCount(), 1)

        child = QWidget()
        lay = QVBoxLayout(child)
        btn_edit = QPushButton("Sửa bảng giá")
        btn_view = QPushButton("Xem chi tiết")
        lay.addWidget(btn_edit)
        lay.addWidget(btn_view)
        _wrapper = AdminReadOnlyWrapper("4.6.4 Bảng giá (Chỉ xem)", child_widget=child)
        self.assertFalse(btn_edit.isEnabled())
        self.assertTrue(btn_view.isEnabled())

        admin_win = AdminWindow()
        self.assertIn("4.2_accounts", admin_win.page_keys())
        self.assertTrue(admin_win.dashboard_readonly_view.child_widget.read_only)


if __name__ == "__main__":
    unittest.main()
