"""Bộ kiểm thử tự động toàn phần cho Thành viên 3 (Minh — feat/ui-notify-stats)."""

import base64
import json
import os
import struct
import sys
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import ANY, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtCore import QDate, QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QImage, QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QHeaderView, QLabel, QStyle, QStyleOptionComboBox, QWidget

from client.admin_window import AdminWindow
from client.composition import create_main_window
from client.manager_window import ManagerWindow
from modules.auth_infra_billing.client.views.infra_pricing_view import InfraPricingView
from modules.core_network.client.network.socket_client import SocketClient
from modules.monitoring_notify_stats.client.views.stats_history_view import (
    HistoryDetailDialog,
    ManagerHistoryView,
    ManagerMonitorView,
    ManagerNotifyView,
    ManagerStatsView,
    SlotDetailDialog,
)
from modules.monitoring_notify_stats.client.views.resident_notify_view import ResidentNotifyView
from modules.monitoring_notify_stats.client.views.staff_monitor_notify_view import StaffMonitorView
from modules.monitoring_notify_stats.client.theme.parking_3d_widget import Parking3DSceneWidget
from modules.monitoring_notify_stats.client.theme.components import StatCard
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.network.router import Router
from modules.core_network.server.models.session_manager import ClientSession, SessionManager
from modules.core_network.server.models.state_store import StateStore
from modules.monitoring_notify_stats.server.controllers.monitor import register_monitor_routes
from modules.monitoring_notify_stats.server.controllers.notify import register_notify_routes
from modules.core_network.shared.constants import (
    NotifyAckStatus,
    NotifyLevels,
    NotifyRecipientGroups,
    NotifySendStatus,
    NotifyTypes,
    Roles,
    SlotStatus,
)
from modules.core_network.shared.protocol import Actions, HEADER_STRUCT, MsgType, PushEvents


class _CapturingSocket:
    """Socket giả lập lưu trọn vẹn các frame length-prefix đã gửi qua TCP."""

    def __init__(self) -> None:
        self.raw_frames: List[bytes] = []

    def sendall(self, data: bytes) -> None:
        self.raw_frames.append(data)

    def shutdown(self, _how: int) -> None:
        pass

    def close(self) -> None:
        pass

    def decoded_messages(self) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for raw in self.raw_frames:
            (length,) = HEADER_STRUCT.unpack(raw[: HEADER_STRUCT.size])
            payload = raw[HEADER_STRUCT.size : HEADER_STRUCT.size + length]
            out.append(json.loads(payload.decode("utf-8")))
        return out


class _MinhFakeDB:
    """In-memory DB mô phỏng đầy đủ bảng cho Notify, Monitor, Stats & History."""

    def __init__(self) -> None:
        self.tai_khoan: List[Dict[str, Any]] = [
            {"ma_tai_khoan": 1, "ten_dang_nhap": "admin01", "vai_tro": "admin", "trang_thai": "hoat_dong"},
            {"ma_tai_khoan": 2, "ten_dang_nhap": "quanly01", "vai_tro": "quan_ly", "trang_thai": "hoat_dong"},
            {"ma_tai_khoan": 3, "ten_dang_nhap": "nhanvien01", "vai_tro": "nhan_vien", "trang_thai": "hoat_dong"},
            {"ma_tai_khoan": 4, "ten_dang_nhap": "cudan_a101", "vai_tro": "cu_dan", "trang_thai": "hoat_dong"},
        ]
        self.nhan_vien: List[Dict[str, Any]] = [
            {"ma_nhan_vien": 1, "ma_tai_khoan": 2, "ho_ten": "Nguyễn Quản Lý"},
            {"ma_nhan_vien": 2, "ma_tai_khoan": 3, "ho_ten": "Trần Bảo Vệ"},
        ]
        self.cu_dan: List[Dict[str, Any]] = [
            {"ma_cu_dan": 1, "ma_tai_khoan": 4, "ma_can_ho": "A1-01", "ho_ten": "Lê Minh Cư Dân"},
        ]
        self.khu_vuc: List[Dict[str, Any]] = [
            {"ma_khu_vuc": "HAM_B1", "ten_khu_vuc": "Hầm B1 Ô tô", "ma_loai_xe": "O_TO", "tong_so_cho": 4, "so_xe_dang_gui": 1, "trang_thai_khu_vuc": "hoat_dong", "ly_do_ngung": None},
            {"ma_khu_vuc": "KHU_C", "ten_khu_vuc": "Khu C Vãng lai", "ma_loai_xe": "O_TO", "tong_so_cho": 2, "so_xe_dang_gui": 1, "trang_thai_khu_vuc": "hoat_dong", "ly_do_ngung": None},
        ]
        self.vi_tri_do: List[Dict[str, Any]] = [
            {"ma_vi_tri": "B1-01", "ma_khu_vuc": "HAM_B1", "ten_vi_tri": "Ô B1-01", "nhom_vi_tri": "vi_tri_dau_bai", "trang_thai_vi_tri": "dang_co_xe", "ly_do_ngung": None, "thoi_gian_cap_nhat": "2026-11-16T08:00:00"},
            {"ma_vi_tri": "B1-02", "ma_khu_vuc": "HAM_B1", "ten_vi_tri": "Ô B1-02", "nhom_vi_tri": "vi_tri_thuong", "trang_thai_vi_tri": "da_phan_cho", "ly_do_ngung": None, "thoi_gian_cap_nhat": "2026-11-16T08:00:00"},
            {"ma_vi_tri": "B1-03", "ma_khu_vuc": "HAM_B1", "ten_vi_tri": "Ô B1-03", "nhom_vi_tri": "vi_tri_thuong", "trang_thai_vi_tri": "trong", "ly_do_ngung": None, "thoi_gian_cap_nhat": "2026-11-16T08:00:00"},
            {"ma_vi_tri": "B1-04", "ma_khu_vuc": "HAM_B1", "ten_vi_tri": "Ô B1-04", "nhom_vi_tri": "vi_tri_thuong", "trang_thai_vi_tri": "ngung_su_dung", "ly_do_ngung": "Bảo trì đèn", "thoi_gian_cap_nhat": "2026-11-16T08:00:00"},
            {"ma_vi_tri": "C-01", "ma_khu_vuc": "KHU_C", "ten_vi_tri": "Ô C-01", "nhom_vi_tri": "vi_tri_vang_lai", "trang_thai_vi_tri": "dang_co_xe", "ly_do_ngung": None, "thoi_gian_cap_nhat": "2026-11-16T08:00:00"},
            {"ma_vi_tri": "C-02", "ma_khu_vuc": "KHU_C", "ten_vi_tri": "Ô C-02", "nhom_vi_tri": "vi_tri_vang_lai", "trang_thai_vi_tri": "trong", "ly_do_ngung": None, "thoi_gian_cap_nhat": "2026-11-16T08:00:00"},
        ]
        self.phan_bo_cho_do: List[Dict[str, Any]] = [
            {"ma_phan_bo": 1, "ma_can_ho": "A1-01", "ma_vi_tri": "B1-01", "loai_cho_cap": "cho_mac_dinh_xe_1", "trang_thai_su_dung": "dang_hieu_luc"},
            {"ma_phan_bo": 2, "ma_can_ho": "A1-01", "ma_vi_tri": "B1-02", "loai_cho_cap": "cho_mua_them", "trang_thai_su_dung": "dang_hieu_luc"},
        ]
        self.phuong_tien: List[Dict[str, Any]] = [
            {"ma_phuong_tien": 1, "ma_cu_dan": 1, "ma_loai_xe": "O_TO", "bien_so_xe": "51H-888.99", "ten_hang_dong_xe": "Toyota Camry", "mau_xe": "Đen"},
        ]
        self.quan_ly_phuong_tien_ra_vao: List[Dict[str, Any]] = [
            {"ma_quan_ly_xe": 1, "ma_phuong_tien": 1, "ma_vi_tri_co_dinh": "B1-01", "ma_khu_vuc_phan_cong": "HAM_B1", "thoi_gian_vao": "2026-11-16T08:15:00", "dang_trong_bai": True},
        ]
        self.bao_cao_luot_va_thu_phi: List[Dict[str, Any]] = [
            {"ma_bao_cao": 1, "ma_nhan_vien": 2, "ma_khu_vuc": "HAM_B1", "ngay_ghi_nhan": "2026-11-16", "ca_lam_viec": "ca_sang", "so_luot_oto_vang_lai": 2, "so_luot_xemay_vang_lai": 3, "so_luot_xe_cu_dan": 5, "tong_tien_thu_vang_lai": 65000.0},
        ]
        self.giao_dich_thanh_toan: List[Dict[str, Any]] = [
            {"ma_giao_dich": 1, "ma_hoa_don": 1, "so_tien_thanh_toan": 1200000.0, "trang_thai_giao_dich": "thanh_toan_thanh_cong", "thoi_gian_giao_dich": "2026-11-16T09:00:00"},
        ]
        self.giao_dich_ra_theo_ca: List[Dict[str, Any]] = []
        self.thong_bao: List[Dict[str, Any]] = []
        self.nguoi_nhan_thong_bao: List[Dict[str, Any]] = []

    @contextmanager
    def transaction(self):
        yield self

    def fetch_one(self, sql: str, params: Tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
        q = " ".join(sql.split())
        if "SELECT ma_nhan_vien FROM nhan_vien WHERE ma_tai_khoan = %s" in q:
            return next((dict(n) for n in self.nhan_vien if n["ma_tai_khoan"] == params[0]), None)
        if "SELECT ho_ten FROM nhan_vien WHERE ma_nhan_vien = %s" in q:
            return next((dict(n) for n in self.nhan_vien if n["ma_nhan_vien"] == params[0]), None)
        if "FROM thong_bao WHERE ma_thong_bao = %s" in q:
            return next((dict(t) for t in self.thong_bao if t["ma_thong_bao"] == params[0]), None)
        if "FROM nguoi_nhan_thong_bao nn JOIN thong_bao tb" in q and "WHERE nn.ma_thong_bao = %s AND nn.ma_tai_khoan_nhan = %s" in q:
            nid, uid = params[0], params[1]
            nn = next((r for r in self.nguoi_nhan_thong_bao if r["ma_thong_bao"] == nid and r["ma_tai_khoan_nhan"] == uid), None)
            if not nn:
                return None
            tb = next((t for t in self.thong_bao if t["ma_thong_bao"] == nid), {})
            nv = next((n for n in self.nhan_vien if n["ma_nhan_vien"] == tb.get("ma_nguoi_gui")), {})
            return {**nn, **tb, "ten_nguoi_gui": nv.get("ho_ten", "Ban Quản Lý")}
        if "SELECT COUNT(*) AS so_luong FROM quan_ly_phuong_tien_ra_vao" in q:
            return {"so_luong": sum(1 for x in self.quan_ly_phuong_tien_ra_vao if x["dang_trong_bai"])}
        return None

    def fetch_all(self, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
        q = " ".join(sql.split())
        if "FROM tai_khoan WHERE trang_thai = %s" in q:
            return [dict(t) for t in self.tai_khoan if t["trang_thai"] == params[0]]
        if "FROM tai_khoan WHERE vai_tro = %s AND trang_thai = %s" in q:
            return [dict(t) for t in self.tai_khoan if t["vai_tro"] == params[0] and t["trang_thai"] == params[1]]
        if "FROM tai_khoan WHERE ma_tai_khoan = %s AND trang_thai = %s" in q:
            return [dict(t) for t in self.tai_khoan if t["ma_tai_khoan"] == params[0] and t["trang_thai"] == params[1]]
        if "FROM nguoi_nhan_thong_bao WHERE ma_thong_bao = %s" in q:
            return [dict(r) for r in self.nguoi_nhan_thong_bao if r["ma_thong_bao"] == params[0]]
        if "FROM thong_bao tb" in q:
            out = []
            for tb in self.thong_bao:
                nv = next((n for n in self.nhan_vien if n["ma_nhan_vien"] == tb.get("ma_nguoi_gui")), {})
                out.append({**tb, "ten_nguoi_gui": nv.get("ho_ten", "Ban Quản Lý")})
            return list(reversed(out))
        if "FROM nguoi_nhan_thong_bao nn JOIN tai_khoan tk" in q:
            out = []
            for r in self.nguoi_nhan_thong_bao:
                tk = next((t for t in self.tai_khoan if t["ma_tai_khoan"] == r["ma_tai_khoan_nhan"]), {})
                cd = next((c for c in self.cu_dan if c["ma_tai_khoan"] == r["ma_tai_khoan_nhan"]), None)
                nv = next((n for n in self.nhan_vien if n["ma_tai_khoan"] == r["ma_tai_khoan_nhan"]), None)
                out.append(
                    {
                        **r,
                        "ten_dang_nhap": tk.get("ten_dang_nhap", ""),
                        "vai_tro": tk.get("vai_tro", ""),
                        "ho_ten_nhan": (cd or nv or tk).get("ho_ten") or tk.get("ten_dang_nhap", ""),
                    }
                )
            return out
        if "FROM nguoi_nhan_thong_bao nn JOIN thong_bao tb" in q and "WHERE nn.ma_tai_khoan_nhan = %s" in q:
            uid = params[0]
            out = []
            for r in self.nguoi_nhan_thong_bao:
                if r["ma_tai_khoan_nhan"] != uid:
                    continue
                tb = next((t for t in self.thong_bao if t["ma_thong_bao"] == r["ma_thong_bao"]), {})
                nv = next((n for n in self.nhan_vien if n["ma_nhan_vien"] == tb.get("ma_nguoi_gui")), {})
                out.append({**r, **tb, "ten_nguoi_gui": nv.get("ho_ten", "Ban Quản Lý")})
            out.sort(
                key=lambda x: (
                    0 if x.get("loai_thong_bao") == "khan_cap" or x.get("muc_do") == "khan_cap" else 1,
                    0 if not x.get("da_doc") else 1,
                )
            )
            return out
        if "FROM quan_ly_phuong_tien_ra_vao ql" in q:
            out = []
            for ql in self.quan_ly_phuong_tien_ra_vao:
                if not ql["dang_trong_bai"]:
                    continue
                pt = next((p for p in self.phuong_tien if p["ma_phuong_tien"] == ql["ma_phuong_tien"]), {})
                cd = next((c for c in self.cu_dan if c["ma_cu_dan"] == pt.get("ma_cu_dan")), {})
                out.append(
                    {
                        "ma_quan_ly_xe": ql["ma_quan_ly_xe"],
                        "ma_phuong_tien": ql["ma_phuong_tien"],
                        "ma_khu_vuc": ql["ma_khu_vuc_phan_cong"],
                        "ma_vi_tri": ql["ma_vi_tri_co_dinh"],
                        "thoi_gian_vao": ql["thoi_gian_vao"],
                        "bien_so_xe": pt.get("bien_so_xe"),
                        "ma_loai_xe": pt.get("ma_loai_xe"),
                        "ten_hang_dong_xe": pt.get("ten_hang_dong_xe"),
                        "mau_xe": pt.get("mau_xe"),
                        "ten_chu_xe": cd.get("ho_ten"),
                        "ma_can_ho": cd.get("ma_can_ho"),
                    }
                )
            return out
        if "FROM vi_tri_do v JOIN khu_vuc kv" in q:
            out = []
            for v in self.vi_tri_do:
                kv = next((k for k in self.khu_vuc if k["ma_khu_vuc"] == v["ma_khu_vuc"]), {})
                if "v.trang_thai_vi_tri IN" in q and v["trang_thai_vi_tri"] not in params:
                    continue
                if "v.ma_khu_vuc = %s" in q and v["ma_khu_vuc"] != params[-1]:
                    continue
                out.append({**v, "ten_khu_vuc": kv.get("ten_khu_vuc", ""), "ma_loai_xe": kv.get("ma_loai_xe", "O_TO")})
            return out
        if "FROM phan_bo_cho_do pb" in q:
            out = []
            for pb in self.phan_bo_cho_do:
                ql = next((x for x in self.quan_ly_phuong_tien_ra_vao if x["ma_vi_tri_co_dinh"] == pb["ma_vi_tri"]), None)
                pt = next((p for p in self.phuong_tien if ql and p["ma_phuong_tien"] == ql["ma_phuong_tien"]), {})
                cd = next((c for c in self.cu_dan if c["ma_can_ho"] == pb["ma_can_ho"]), {})
                out.append({**pb, "bien_so_xe": pt.get("bien_so_xe", ""), "ten_chu_xe": cd.get("ho_ten", "")})
            return out
        if "FROM khu_vuc" in q:
            return [dict(k) for k in self.khu_vuc]
        if "SELECT trang_thai_vi_tri, COUNT(*) AS so_luong FROM vi_tri_do" in q:
            counts: Dict[str, int] = {}
            for v in self.vi_tri_do:
                counts[v["trang_thai_vi_tri"]] = counts.get(v["trang_thai_vi_tri"], 0) + 1
            return [{"trang_thai_vi_tri": k, "so_luong": val} for k, val in counts.items()]
        if "FROM bao_cao_luot_va_thu_phi" in q:
            rows = self.bao_cao_luot_va_thu_phi
            if "SUM(tong_tien_thu_vang_lai)" in q:
                return [{**r, "tien_vang_lai": r["tong_tien_thu_vang_lai"]} for r in rows]
            if "SUM(so_luot_oto_vang_lai)" in q:
                return [
                    {
                        "ngay_ghi_nhan": r["ngay_ghi_nhan"],
                        "vl_oto": r["so_luot_oto_vang_lai"],
                        "vl_xemay": r["so_luot_xemay_vang_lai"],
                        "cd_tong": r["so_luot_xe_cu_dan"],
                    }
                    for r in rows
                ]
            return [
                {
                    **r,
                    "tong_luot": r["so_luot_oto_vang_lai"] + r["so_luot_xemay_vang_lai"] + r["so_luot_xe_cu_dan"],
                }
                for r in rows
            ]
        if "FROM giao_dich_thanh_toan" in q:
            period_length = 19 if "DATE_TRUNC('hour', thoi_gian_giao_dich)" in q else 10
            return [
                {"ngay_gd": g["thoi_gian_giao_dich"][:period_length], "tong_tien": g["so_tien_thanh_toan"]}
                for g in self.giao_dich_thanh_toan
                if g["trang_thai_giao_dich"] == "thanh_toan_thanh_cong"
            ]
        if "FROM giao_dich_ra_theo_ca" in q:
            return list(self.giao_dich_ra_theo_ca)
        return []

    def execute(self, sql: str, params: Tuple[Any, ...] = ()) -> int:
        q = " ".join(sql.split())
        if "UPDATE nguoi_nhan_thong_bao SET trang_thai_tiep_nhan = %s" in q:
            new_st, uid, old_st = params[0], params[1], params[2]
            cnt = 0
            for r in self.nguoi_nhan_thong_bao:
                if "da_doc = FALSE" in q and r["da_doc"]:
                    continue
                if "loai_thong_bao = %s" in q and not any(tb["ma_thong_bao"] == r["ma_thong_bao"]
                                                          and tb["loai_thong_bao"] == params[3] for tb in self.thong_bao):
                    continue
                if r["ma_tai_khoan_nhan"] == uid and r["trang_thai_tiep_nhan"] == old_st:
                    r["trang_thai_tiep_nhan"] = new_st
                    r["thoi_gian_tiep_nhan"] = r["thoi_gian_tiep_nhan"] or datetime.now().isoformat(timespec="seconds")
                    cnt += 1
            return cnt
        if "UPDATE nguoi_nhan_thong_bao SET da_doc = TRUE" in q:
            new_st, uid = params[0], params[1]
            cnt = 0
            for r in self.nguoi_nhan_thong_bao:
                if r["ma_tai_khoan_nhan"] == uid and not r["da_doc"]:
                    r["da_doc"] = True
                    r["trang_thai_tiep_nhan"] = new_st
                    r["thoi_gian_tiep_nhan"] = r["thoi_gian_tiep_nhan"] or datetime.now().isoformat(timespec="seconds")
                    cnt += 1
            return cnt
        return 0

    def execute_returning(self, sql: str, params: Tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
        q = " ".join(sql.split())
        if "INSERT INTO thong_bao" in q:
            nid = len(self.thong_bao) + 1
            row = {
                "ma_thong_bao": nid,
                "ma_nguoi_gui": params[0],
                "tieu_de": params[1],
                "noi_dung": params[2],
                "loai_thong_bao": params[3],
                "muc_do": params[4],
                "nhom_nguoi_nhan": params[5],
                "thoi_gian_gui": datetime.now().isoformat(timespec="seconds"),
            }
            self.thong_bao.append(row)
            return dict(row)
        if "INSERT INTO nguoi_nhan_thong_bao" in q:
            rid = len(self.nguoi_nhan_thong_bao) + 1
            row = {
                "ma_tiep_nhan": rid,
                "ma_thong_bao": params[0],
                "ma_tai_khoan_nhan": params[1],
                "trang_thai_gui": params[2],
                "so_lan_gui_lai": 0,
                "trang_thai_tiep_nhan": params[3],
                "da_doc": False,
                "thoi_gian_tiep_nhan": None,
            }
            self.nguoi_nhan_thong_bao.append(row)
            return dict(row)
        if "UPDATE nguoi_nhan_thong_bao SET so_lan_gui_lai = so_lan_gui_lai + 1" in q:
            new_status, rec_id = params[0], params[1]
            for r in self.nguoi_nhan_thong_bao:
                if r["ma_tiep_nhan"] == rec_id:
                    r["so_lan_gui_lai"] += 1
                    r["trang_thai_gui"] = new_status
                    return dict(r)
            return None
        if "UPDATE nguoi_nhan_thong_bao SET da_doc = TRUE" in q:
            new_st, nid, uid = params[0], params[1], params[2]
            for r in self.nguoi_nhan_thong_bao:
                if r["ma_thong_bao"] == nid and r["ma_tai_khoan_nhan"] == uid:
                    r["da_doc"] = True
                    r["trang_thai_tiep_nhan"] = new_st
                    r["thoi_gian_tiep_nhan"] = r["thoi_gian_tiep_nhan"] or datetime.now().isoformat(timespec="seconds")
                    return dict(r)
            return None
        if "UPDATE nguoi_nhan_thong_bao SET trang_thai_tiep_nhan = %s" in q:
            new_st, nid, uid = params[0], params[1], params[2]
            for r in self.nguoi_nhan_thong_bao:
                if r["ma_thong_bao"] == nid and r["ma_tai_khoan_nhan"] == uid:
                    r["trang_thai_tiep_nhan"] = new_st
                    r["thoi_gian_tiep_nhan"] = r["thoi_gian_tiep_nhan"] or datetime.now().isoformat(timespec="seconds")
                    return dict(r)
            return None
        return None


class TestMinhNotifyStats3D(unittest.TestCase):
    """Kiểm thử toàn bộ phần của Minh: Workflow 01, Sa bàn 3D, Giám sát, Thống kê & Lịch sử."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp_dir.name)
        self.file_logger = FileLogger(self.tmp_path / "logs")
        self.state_store = StateStore(self.tmp_path / "state" / "active_vang_lai.json")
        self.session_manager = SessionManager()
        self.router = Router(file_logger=self.file_logger)
        self.db = _MinhFakeDB()

        register_notify_routes(self.router, self.session_manager, self.file_logger, db_provider=self.db)
        register_monitor_routes(
            self.router,
            self.session_manager,
            self.file_logger,
            self.state_store,
            db_provider=self.db,
        )

    def tearDown(self) -> None:
        self.session_manager.close_all_connections()
        self.tmp_dir.cleanup()

    def _make_session(self, ma_tai_khoan: int, username: str, vai_tro: str, ma_nv: Optional[int] = None) -> ClientSession:
        return ClientSession(
            session_id=f"s-{username}",
            sock=_CapturingSocket(),  # type: ignore[arg-type]
            ip_address="127.0.0.1",
            port=50000 + ma_tai_khoan,
            ma_tai_khoan=ma_tai_khoan,
            ten_dang_nhap=username,
            vai_tro=vai_tro,
            ho_ten=username,
            ma_nhan_vien=ma_nv,
        )

    def test_01_workflow_01_draft_publish_push_retry_ack_and_read(self) -> None:
        """Test trọn vẹn Workflow 01 (1.10.1–1.10.3, 2.7.1–2.7.3, 3.6.1–3.6.3)."""
        staff_sock = _CapturingSocket()
        staff_live = self.session_manager.register_connection(staff_sock, ("127.0.0.1", 51003))  # type: ignore[arg-type]
        self.session_manager.bind_authenticated_user(
            staff_live.session_id,
            {"ma_tai_khoan": 3, "ten_dang_nhap": "nhanvien01", "vai_tro": Roles.NHAN_VIEN.value, "ho_ten": "Trần Bảo Vệ", "ma_nhan_vien": 2},
        )

        mgr = self._make_session(2, "quanly01", Roles.QUAN_LY.value, ma_nv=1)
        res_user = self._make_session(4, "cudan_a101", Roles.CU_DAN.value)
        adm = self._make_session(1, "admin01", Roles.ADMIN.value)

        # 1.10.1 Lưu nháp
        draft_res = self.router.dispatch(
            mgr,
            Actions.NOTIFY_SAVE_DRAFT,
            {
                "tieu_de": "KHẨN CẤP: Cháy hầm B1",
                "noi_dung": "Đề nghị di chuyển khỏi tầng hầm ngay lập tức.",
                "loai_thong_bao": NotifyTypes.KHAN_CAP.value,
                "muc_do": NotifyLevels.KHAN_CAP.value,
                "nhom_nguoi_nhan": NotifyRecipientGroups.TAT_CA.value,
            },
            "1",
        )
        self.assertTrue(draft_res["ok"])
        draft_id = draft_res["data"]["draft_id"]
        self.assertTrue(draft_id.startswith("DRAFT-"))

        # 1.10.2 Phát thông báo từ nháp & giả lập lỗi gửi tới tài khoản 4 (cudan_a101)
        push = self.session_manager.push_to_users

        def push_after_save(accounts, event, data):
            stored = {row["ma_tai_khoan_nhan"] for row in self.db.nguoi_nhan_thong_bao
                      if row["ma_thong_bao"] == data["ma_thong_bao"]}
            self.assertTrue(set(accounts) <= stored)
            return push(accounts, event, data)

        with patch.object(self.session_manager, "push_to_users", side_effect=push_after_save):
            pub_res = self.router.dispatch(mgr, Actions.NOTIFY_PUBLISH, {"draft_id": draft_id, "simulate_failed_account_ids": [4]}, "2")
        self.assertTrue(pub_res["ok"])
        pub_data = pub_res["data"]
        nid = pub_data["thong_bao"]["ma_thong_bao"]
        self.assertEqual(pub_data["push_event"], PushEvents.EMERGENCY_ALERT)
        self.assertEqual(pub_data["so_gui_that_bai"], 1)
        self.assertGreaterEqual(pub_data["so_gui_thanh_cong"], 1)

        # Nhân viên đang online phải nhận ngay frame PUSH EMERGENCY_ALERT
        pushed = staff_sock.decoded_messages()
        self.assertEqual(len(pushed), 1)
        self.assertEqual(pushed[0]["msg_type"], MsgType.PUSH)
        self.assertEqual(pushed[0]["event"], PushEvents.EMERGENCY_ALERT)
        self.assertEqual(pushed[0]["data"]["ma_thong_bao"], nid)

        # Cư dân 4 có trang_thai_gui = gui_that_bai
        rec_c4 = next(r for r in self.db.nguoi_nhan_thong_bao if r["ma_tai_khoan_nhan"] == 4)
        self.assertEqual(rec_c4["trang_thai_gui"], NotifySendStatus.GUI_THAT_BAI.value)
        self.assertEqual(rec_c4["so_lan_gui_lai"], 0)

        # 1.10.2 Retry -> tăng so_lan_gui_lai = 1 và chuyển gui_thanh_cong
        retry_res = self.router.dispatch(mgr, Actions.NOTIFY_RETRY_FAILED, {"ma_thong_bao": nid}, "3")
        self.assertTrue(retry_res["ok"])
        self.assertEqual(retry_res["data"]["retried_count"], 1)
        self.assertEqual(rec_c4["so_lan_gui_lai"], 1)
        self.assertEqual(rec_c4["trang_thai_gui"], NotifySendStatus.GUI_THANH_CONG.value)

        # Nhân viên xác nhận ACK khẩn cấp
        ack_res = self.router.dispatch(staff_live, Actions.NOTIFY_ACK_EMERGENCY, {"ma_thong_bao": nid}, "4")
        self.assertTrue(ack_res["ok"])
        self.assertEqual(ack_res["data"]["recipient"]["trang_thai_tiep_nhan"], NotifyAckStatus.DA_TIEP_NHAN.value)
        self.assertIsNotNone(ack_res["data"]["recipient"]["thoi_gian_tiep_nhan"])

        # Cư dân mở hộp thư (3.6.1) -> tự động cập nhật da_tiep_nhan, sau đó xem chi tiết (3.6.2) và mark_read (3.6.3)
        filtered = self.router.dispatch(res_user, Actions.NOTIFY_MY_INBOX, {"loai_thong_bao": "bao_tri_ky_thuat"}, "5a")
        self.assertEqual(filtered["data"]["items"], [])
        self.assertEqual(rec_c4["trang_thai_tiep_nhan"], NotifyAckStatus.CHUA_TIEP_NHAN.value)
        inbox_res = self.router.dispatch(res_user, Actions.NOTIFY_MY_INBOX, {}, "5")
        self.assertTrue(inbox_res["ok"])
        self.assertEqual(inbox_res["data"]["unread_count"], 1)
        self.assertEqual(rec_c4["trang_thai_tiep_nhan"], NotifyAckStatus.DA_TIEP_NHAN.value)

        det_res = self.router.dispatch(res_user, Actions.NOTIFY_GET_DETAIL, {"ma_thong_bao": nid}, "6")
        self.assertTrue(det_res["ok"])
        self.assertEqual(det_res["data"]["notification"]["tieu_de"], "KHẨN CẤP: Cháy hầm B1")

        read_res = self.router.dispatch(res_user, Actions.NOTIFY_MARK_READ, {"ma_thong_bao": nid}, "7")
        self.assertTrue(read_res["ok"])
        self.assertTrue(rec_c4["da_doc"])

        # 1.10.3 Quản lý xem thống kê đã gửi
        sent_res = self.router.dispatch(mgr, Actions.NOTIFY_LIST_SENT, {}, "8")
        self.assertTrue(sent_res["ok"])
        self.assertEqual(sent_res["data"]["total"], 1)
        self.assertGreaterEqual(sent_res["data"]["items"][0]["so_da_doc"], 1)

        # Admin chỉ xem: bị chặn các route ghi
        adm_pub = self.router.dispatch(adm, Actions.NOTIFY_PUBLISH, {"tieu_de": "x", "noi_dung": "y"}, "9")
        self.assertFalse(adm_pub["ok"])
        self.assertEqual(adm_pub["error_code"], "ADMIN_READ_ONLY")

    def test_manager_alert_buttons_send_immediately_and_open_sent_details(self) -> None:
        _app = QApplication.instance() or QApplication([])
        view = ManagerNotifyView()
        view.resize(960, 620)
        view.show()
        sent = []

        def call(action, payload):
            if action == Actions.NOTIFY_PUBLISH:
                self.assertTrue(all(not button.isEnabled() for button in view.emergency_buttons))
                sent.append({**payload, "ma_thong_bao": len(sent) + 1,
                             "recipients": [{"ten_dang_nhap": "cudan_a101", "ho_ten_nhan": "Cư dân mẫu",
                                             "vai_tro": "cu_dan", "trang_thai_gui": "gui_thanh_cong",
                                             "trang_thai_tiep_nhan": NotifyAckStatus.DA_TIEP_NHAN.value},
                                            {"ten_dang_nhap": "nhanvien01", "vai_tro": "nhan_vien", "trang_thai_gui": "gui_thanh_cong",
                                             "trang_thai_tiep_nhan": NotifyAckStatus.CHUA_TIEP_NHAN.value}]})
                return {"ok": True, "data": {"tong_nguoi_nhan": 2, "so_gui_thanh_cong": 2}}
            self.assertEqual(action, Actions.NOTIFY_LIST_SENT)
            return {"ok": True, "data": {"items": list(reversed(sent))}}

        view.controller.socket_client = SimpleNamespace(is_connected=lambda: True, call=call)
        with patch("modules.monitoring_notify_stats.client.controllers.stats_history.ToastNotification.show_toast"):
            for index, button in enumerate(view.emergency_buttons, 1):
                button.click()
                self.assertEqual(len(sent), index)
        self.assertEqual(len({item["tieu_de"] for item in sent}), 5)
        self.assertTrue(all(item["loai_thong_bao"] == item["muc_do"] == "khan_cap" and item["chi_cu_dan_va_nhan_vien"]
                            and item["noi_dung"] for item in sent))
        self.assertTrue(all(button.isEnabled() for button in view.emergency_buttons))
        self.assertIsNone(view.notice_detail)

        table = view.tbl_sent
        row = 2
        QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.visualItemRect(table.item(row, 0)).center())
        detail = view.notice_detail
        self.assertIsNotNone(detail)
        self.assertEqual(detail.content.toPlainText(), sent[2]["noi_dung"])
        self.assertEqual(detail.tbl_recipients.rowCount(), 2)
        detail.cbo_receipt_filter.setCurrentIndex(detail.cbo_receipt_filter.findData(NotifyAckStatus.DA_TIEP_NHAN.value))
        self.assertEqual(detail.tbl_recipients.rowCount(), 1)
        self.assertEqual(detail.tbl_recipients.item(0, 0).text(), "cudan_a101")
        detail.cbo_receipt_filter.setCurrentIndex(detail.cbo_receipt_filter.findData(NotifyAckStatus.CHUA_TIEP_NHAN.value))
        self.assertEqual(detail.tbl_recipients.rowCount(), 1)
        self.assertEqual(detail.tbl_recipients.item(0, 0).text(), "nhanvien01")
        sent[2]["recipients"][1]["trang_thai_tiep_nhan"] = NotifyAckStatus.DA_TIEP_NHAN.value
        view.apply_sent_items(list(reversed(sent)))
        self.assertEqual(detail.cbo_receipt_filter.currentText(), "Chưa nhận")
        self.assertEqual(detail.tbl_recipients.rowCount(), 0)
        detail.accept()
        self.assertIsNone(view.notice_detail)
        view.close()

    def test_manager_can_compose_and_explicitly_send_a_notice(self) -> None:
        _app = QApplication.instance() or QApplication([])
        view = ManagerNotifyView()
        view.show()
        requests = []

        def call(action, payload):
            if action == Actions.NOTIFY_PUBLISH:
                requests.append(payload)
                if len(requests) == 1:
                    return {"ok": False, "error": "Không tìm thấy tài khoản."}
                return {"ok": True, "data": {"tong_nguoi_nhan": 1, "so_gui_thanh_cong": 1}}
            self.assertEqual(action, Actions.NOTIFY_LIST_SENT)
            return {"ok": True, "data": {"items": [{**requests[-1], "ma_thong_bao": 1}]}}

        view.controller.socket_client = SimpleNamespace(is_connected=lambda: True, call=call)
        view.btn_compose.click()
        dialog = view.notice_compose
        self.assertEqual(dialog.btn_send.text(), "Gửi thông báo")
        self.assertFalse(dialog.btn_send.isEnabled())
        self.assertTrue(dialog.txt_target_id.isHidden())
        dialog.txt_title.setText("Kiểm tra gửi thủ công")
        dialog.txt_content.setPlainText("Nội dung tự soạn")
        dialog.cbo_group.setCurrentIndex(dialog.cbo_group.findData(NotifyRecipientGroups.CA_NHAN.value))
        self.assertFalse(dialog.txt_target_id.isHidden())
        self.assertFalse(dialog.btn_send.isEnabled())
        dialog.txt_target_id.setText("4")
        self.assertEqual(requests, [])
        with patch("modules.monitoring_notify_stats.client.controllers.stats_history.ToastNotification.show_toast"):
            dialog.btn_send.click()
            self.assertIs(view.notice_compose, dialog)
            self.assertEqual(dialog.txt_content.toPlainText(), "Nội dung tự soạn")
            dialog.btn_send.click()
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[-1]["tieu_de"], "Kiểm tra gửi thủ công")
        self.assertEqual(requests[-1]["ma_tai_khoan_ca_nhan"], "4")
        self.assertEqual(requests[-1]["muc_do"], NotifyLevels.BINH_THUONG.value)
        self.assertIsNone(view.notice_compose)
        self.assertEqual(view.tbl_sent.item(0, 0).text(), "Kiểm tra gửi thủ công")
        view.close()

    def test_02_monitor_active_available_occupied_and_overview_map(self) -> None:
        """Test nhóm 1.6 & 2.6 giám sát bãi xe kết hợp DB + StateStore vãng lai."""
        self.state_store.add_visitor_session(
            bien_so_xe="51F-999.01",
            ma_loai_xe="O_TO",
            ma_khu_vuc="KHU_C",
            ma_vi_tri="C-01",
            ma_luot_gui="VL-TEST-01",
        )
        staff = self._make_session(3, "nhanvien01", Roles.NHAN_VIEN.value, ma_nv=2)

        act = self.router.dispatch(staff, Actions.MONITOR_ACTIVE_PARKINGS, {}, "1")
        self.assertTrue(act["ok"])
        self.assertEqual(act["data"]["total"], 2)
        self.assertEqual(act["data"]["resident_count"], 1)
        self.assertEqual(act["data"]["visitor_count"], 1)

        avail = self.router.dispatch(staff, Actions.MONITOR_AVAILABLE_SLOTS, {}, "2")
        self.assertTrue(avail["ok"])
        self.assertEqual(avail["data"]["total"], 2)  # B1-03 và C-02

        occ = self.router.dispatch(staff, Actions.MONITOR_OCCUPIED_SLOTS, {}, "3")
        self.assertTrue(occ["ok"])
        self.assertEqual(occ["data"]["total"], 2)  # B1-01 và C-01

        ov = self.router.dispatch(staff, Actions.MONITOR_OVERVIEW_MAP, {}, "4")
        self.assertTrue(ov["ok"])
        self.assertEqual(len(ov["data"]["slots"]), 6)
        b1_01 = next(s for s in ov["data"]["slots"] if s["ma_vi_tri"] == "B1-01")
        c_01 = next(s for s in ov["data"]["slots"] if s["ma_vi_tri"] == "C-01")
        self.assertEqual(b1_01["bien_so_xe"], "51H-888.99")
        self.assertEqual(c_01["bien_so_xe"], "51F-999.01")
        self.assertTrue(b1_01["da_dang_ky"])
        self.assertEqual(b1_01["ma_phan_bo"], 1)
        self.assertEqual(b1_01["can_ho_duoc_cap"], "A1-01")
        self.assertTrue(b1_01["dang_trong_bai"])
        self.assertFalse(c_01["da_dang_ky"])
        self.assertIsNone(c_01["ma_phan_bo"])

    def test_03_stats_and_history_with_images(self) -> None:
        """Test 1.8 thống kê lượt xe, cư dân vs vãng lai, doanh thu & 1.9 lịch sử vào/ra."""
        dummy_img_b64 = base64.b64encode(b"FAKE_JPEG_DATA").decode("ascii")
        self.file_logger.log_parking_history(
            ma_luot_gui="VL-20261116-01",
            loai_khach="vang_lai",
            bien_so_xe="51F-123.45",
            ma_loai_xe="O_TO",
            ma_khu_vuc="KHU_C",
            ma_vi_tri="C-01",
            thoi_gian_vao="2026-11-16T08:00:00",
            anh_vao=dummy_img_b64,
            ma_nhan_vien_vao=2,
            trang_thai="dang_gui",
            timestamp="2026-11-16T08:00:00",
        )
        self.file_logger.log_parking_history(
            ma_luot_gui="VL-20261116-01",
            loai_khach="vang_lai",
            bien_so_xe="51F-123.45",
            ma_loai_xe="O_TO",
            ma_khu_vuc="KHU_C",
            ma_vi_tri="C-01",
            thoi_gian_vao="2026-11-16T08:00:00",
            thoi_gian_ra="2026-11-16T10:30:00",
            anh_ra=dummy_img_b64,
            tien_thu=75000.0,
            ma_nhan_vien_ra=2,
            trang_thai="da_ra_bai",
            timestamp="2026-11-16T10:30:00",
        )

        mgr = self._make_session(2, "quanly01", Roles.QUAN_LY.value, ma_nv=1)

        t_res = self.router.dispatch(mgr, Actions.STATS_VEHICLE_TURNS, {}, "1")
        self.assertTrue(t_res["ok"])
        self.assertEqual(t_res["data"]["tong_luot_vao"], 2)
        self.assertGreaterEqual(t_res["data"]["tong_luot_ra"], 1)

        cmp_res = self.router.dispatch(mgr, Actions.STATS_RESIDENT_VS_VISITOR, {}, "2")
        self.assertTrue(cmp_res["ok"])
        self.assertEqual(cmp_res["data"]["tong_cu_dan"], 1)
        self.assertEqual(cmp_res["data"]["tong_vang_lai"], 1)

        rev_res = self.router.dispatch(mgr, Actions.STATS_REVENUE, {"group_by": "month"}, "3")
        self.assertTrue(rev_res["ok"])
        self.assertEqual(rev_res["data"]["doanh_thu_cu_dan"], 1200000.0)
        self.assertEqual(rev_res["data"]["doanh_thu_vang_lai"], 140000.0)
        self.assertEqual(rev_res["data"]["tong_doanh_thu"], 1340000.0)

        ent_res = self.router.dispatch(mgr, Actions.HISTORY_ENTRIES, {"bien_so_xe": "51F"}, "4")
        self.assertTrue(ent_res["ok"])
        self.assertEqual(ent_res["data"]["total"], 1)
        entry, = ent_res["data"]["items"]
        self.assertEqual(entry["thoi_gian_ra"], "2026-11-16T10:30:00")
        self.assertEqual(entry["tien_thu"], 75000)

        ex_res = self.router.dispatch(mgr, Actions.HISTORY_EXITS, {}, "5")
        self.assertTrue(ex_res["ok"])
        self.assertEqual(ex_res["data"]["total"], 1)
        self.assertEqual(ex_res["data"]["items"][0]["tien_thu"], 75000.0)

        det_res = self.router.dispatch(mgr, Actions.HISTORY_SESSION_DETAIL, {"ma_luot_gui": "VL-20261116-01"}, "6")
        self.assertTrue(det_res["ok"])
        sess = det_res["data"]["session"]
        self.assertEqual(sess["anh_vao"], dummy_img_b64)
        self.assertEqual(sess["anh_ra"], dummy_img_b64)
        self.assertEqual(sess["ten_nhan_vien_vao"], "Trần Bảo Vệ")

        details = dict(ma_luot_gui="XM-DEM", loai_khach="vang_lai", bien_so_xe="59A1-111.22",
                       ma_loai_xe="XE_MAY", ma_khu_vuc="KHU_A", thoi_gian_vao="2026-11-16T23:50:00",
                       extra={"ten_khu_vuc": "Khu A"})
        self.file_logger.log_parking_history(**details, timestamp="2026-11-16T23:50:00")
        arrival_day = dict(bien_so_xe=details["bien_so_xe"], start_date="2026-11-16", end_date="2026-11-16")
        arrival, = self.router.dispatch(mgr, Actions.HISTORY_ENTRIES, arrival_day, "7")["data"]["items"]
        self.assertEqual((arrival["thoi_gian_ra"], arrival["tien_thu"]), ("", None))
        self.file_logger.log_parking_history(**details, thoi_gian_ra="2026-11-17T00:00:00", tien_thu=5000,
                                             trang_thai="da_ra_bai", timestamp="2026-11-17T00:00:00")
        arrival, = self.router.dispatch(mgr, Actions.HISTORY_ENTRIES, arrival_day, "8")["data"]["items"]
        exit_day = {**arrival_day, "start_date": "2026-11-17", "end_date": "2026-11-17"}
        self.assertFalse(self.router.dispatch(mgr, Actions.HISTORY_ENTRIES, exit_day, "9")["data"]["items"])
        self.assertFalse(self.router.dispatch(mgr, Actions.HISTORY_EXITS, arrival_day, "midnight")["data"]["items"])
        exit_row, = self.router.dispatch(mgr, Actions.HISTORY_EXITS, exit_day, "10")["data"]["items"]
        for row in (arrival, exit_row):
            self.assertEqual((row["ten_khu_vuc"], row["thoi_gian_ra"], row["tien_thu"]),
                             ("Khu A", "2026-11-17T00:00:00", 5000))

        self.db.bao_cao_luot_va_thu_phi.clear()
        boundary = dict(ma_khu_vuc="KHU_A", start_date="2026-11-16", end_date="2026-11-16")
        for hour in ("00:00:00", "23:59:59"):
            moment = f"2026-11-16T{hour}"
            self.file_logger.log_parking_history(**{**details, "ma_luot_gui": f"DAY-{hour}", "thoi_gian_vao": moment},
                                                 thoi_gian_ra=moment, tien_thu=2000,
                                                 trang_thai="da_ra_bai", timestamp=moment)
        turns = self.router.dispatch(mgr, Actions.STATS_VEHICLE_TURNS, {**boundary, "include_hourly": True}, "day-turns")["data"]
        self.assertEqual((turns["tong_luot_vao"], turns["tong_luot_ra"]), (3, 2))
        self.assertEqual(len(turns["hourly_series"]), 24)
        self.assertEqual(turns["hourly_series"][0], {"gio": 0, "luot_vao": 1, "luot_ra": 1})
        self.assertEqual(turns["hourly_series"][23], {"gio": 23, "luot_vao": 2, "luot_ra": 1})
        fees = self.router.dispatch(mgr, Actions.STATS_REVENUE, boundary, "day-fees")["data"]
        self.assertEqual(fees["doanh_thu_vang_lai"], 4000)

        car_day = {**boundary, "ma_khu_vuc": "KHU_C", "include_hourly": True}
        cars = self.router.dispatch(mgr, Actions.STATS_RESIDENT_VS_VISITOR, car_day, "customer-hours")["data"]
        self.assertEqual(cars["tong_vang_lai"], 1)
        self.assertEqual(cars["hourly_series"][8]["vang_lai_oto"], 1)
        self.assertEqual(cars["hourly_series"][10]["vang_lai_tong"], 0)

        self.db.bao_cao_luot_va_thu_phi.append({"ngay_ghi_nhan": "2026-11-17", "ma_khu_vuc": "KHU_A",
                                               "so_luot_oto_vang_lai": 0, "so_luot_xemay_vang_lai": 1,
                                               "so_luot_xe_cu_dan": 0, "tong_tien_thu_vang_lai": 5000})
        after_midnight = {**boundary, "start_date": "2026-11-17", "end_date": "2026-11-17", "include_hourly": True}
        customers = self.router.dispatch(mgr, Actions.STATS_RESIDENT_VS_VISITOR, after_midnight, "after-midnight")["data"]
        self.assertEqual(customers["tong_vang_lai"], 0)
        self.assertEqual(customers["hourly_series"][0]["vang_lai_tong"], 0)

    def test_hourly_revenue_reconciles_gate_payments_and_daily_reports(self) -> None:
        day = "2026-11-16"
        timestamp = f"{day}T10:31:00"
        self.db.giao_dich_ra_theo_ca.extend([
            {"ma_luot_gui": "VL-1", "thoi_gian_ra": timestamp, "tien_thu": 25000, "ma_khu_vuc": "HAM_B1"},
            {"ma_luot_gui": "VL-2", "thoi_gian_ra": f"{day}T11:02:00", "tien_thu": 30000.5, "ma_khu_vuc": "HAM_B1"},
        ])
        for stay, amount in (("VL-1", 25000), ("VL-3", 5000)):
            self.file_logger.log_parking_history(
                ma_luot_gui=stay, loai_khach="vang_lai", bien_so_xe="51F-123.45", ma_loai_xe="O_TO", ma_khu_vuc="HAM_B1",
                thoi_gian_ra=timestamp, tien_thu=amount, trang_thai="da_ra_bai", timestamp=timestamp,
            )
        manager = self._make_session(2, "quanly01", Roles.QUAN_LY.value)
        date_range = {"start_date": day, "end_date": day}
        result = self.router.dispatch(manager, Actions.STATS_REVENUE, {**date_range, "group_by": "hour"}, "1")
        self.assertTrue(result["ok"])
        data = result["data"]
        self.assertEqual(data["group_by"], "hour")
        self.assertEqual(data["doanh_thu_vang_lai_chua_ro_gio"], 4999.5)
        series = {row["period"]: row for row in data["series"]}
        self.assertEqual(series[f"{day}T09:00"]["doanh_thu_cu_dan"], 1200000)
        self.assertEqual(series[f"{day}T10:00"]["doanh_thu_vang_lai"], 30000)
        self.assertEqual(series[f"{day}T11:00"]["doanh_thu_vang_lai"], 30000.5)
        daily = self.router.dispatch(manager, Actions.STATS_REVENUE, {**date_range, "group_by": "day"}, "2")
        self.assertTrue(daily["ok"])
        self.assertEqual(data["tong_doanh_thu"], daily["data"]["tong_doanh_thu"])
        self.assertEqual(data["doanh_thu_vang_lai"], 65000)

    def test_04_parking_3d_scene_widget_12_slots_and_offscreen_render(self) -> None:
        """Kiểm tra khởi tạo, phép chiếu 3D, render offscreen và reset góc nhìn với 12 ô đỗ."""
        _app = QApplication.instance() or QApplication([])
        widget = Parking3DSceneWidget(columns=4)
        widget.resize(900, 560)

        statuses = [
            SlotStatus.TRONG.value,
            SlotStatus.DA_PHAN_CHO.value,
            SlotStatus.DANG_CO_XE.value,
            SlotStatus.NGUNG_SU_DUNG.value,
        ]
        slots = []
        for i in range(12):
            st = statuses[i % 4]
            slots.append(
                {
                    "ma_vi_tri": f"B1-{i+1:02d}",
                    "ma_khu_vuc": "HAM_B1",
                    "trang_thai_vi_tri": st,
                    "ma_loai_xe": "XE_MAY" if i % 2 else "O_TO",
                    "bien_so_xe": f"51H-100.{i+10}" if st == SlotStatus.DANG_CO_XE.value else "",
                }
            )
        widget.set_slots(slots)

        sx, sy, depth = widget.project_point(1.0, 2.0, 0.5)
        self.assertTrue(all(isinstance(val, float) for val in (sx, sy, depth)))

        img = QImage(900, 560, QImage.Format.Format_ARGB32)
        widget.render(img)
        self.assertEqual(len(widget._hit_polygons), 12)

        # Kiểm tra click vào một ô đã chiếu
        clicked: List[Dict[str, Any]] = []
        widget.slot_clicked.connect(clicked.append)
        first_poly, _ = widget._hit_polygons[-1]
        center = first_poly.boundingRect().center()
        press = QMouseEvent(
            QMouseEvent.Type.MouseButtonPress,
            center,
            center,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
        )
        release = QMouseEvent(
            QMouseEvent.Type.MouseButtonRelease,
            center,
            center,
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        widget.mousePressEvent(press)
        widget.mouseReleaseEvent(release)
        self.assertEqual(len(clicked), 1)

        widget._yaw_deg = 120.0
        widget._zoom = 1.8
        widget.reset_view()
        self.assertEqual(widget._yaw_deg, Parking3DSceneWidget.DEFAULT_YAW_DEG)
        self.assertEqual(widget._zoom, Parking3DSceneWidget.DEFAULT_ZOOM)
        widget.close()

    def test_manager_monitor_filters_slots_motorcycle_areas_and_search(self) -> None:
        view = ManagerMonitorView()
        zones = [
            {"ma_khu_vuc": code, "ten_khu_vuc": name, "ma_loai_xe": vehicle_type,
             "tong_so_cho": capacity, "so_xe_dang_gui": occupied, "trang_thai_khu_vuc": state}
            for code, name, vehicle_type, capacity, occupied, state in (
                ("OTO_A", "Hầm A", "O_TO", 4, 1, "hoat_dong"),
                ("OTO_B", "Hầm B", "O_TO", 1, 0, "hoat_dong"),
                ("HAM_B1", "Hầm cũ", "O_TO", 1, 0, "ngung_su_dung"),
                ("KHU_A", "Khu A", "XE_MAY", 120, 1, "hoat_dong"),
                ("KHU_B", "Khu B", "XE_MAY", 120, 0, "hoat_dong"),
            )
        ]
        slots = [
            {"ma_vi_tri": code, "ma_khu_vuc": zone, "ma_loai_xe": "O_TO", "trang_thai_vi_tri": state}
            for code, zone, state in (
                ("A-01", "OTO_A", "trong"), ("A-02", "OTO_A", "dang_co_xe"),
                ("A-03", "OTO_A", "da_phan_cho"), ("A-04", "OTO_A", "ngung_su_dung"),
                ("B-01", "OTO_B", "trong"), ("CU-01", "HAM_B1", "trong"),
            )
        ]
        slots[1].update(ma_phan_bo=15, bien_so_xe="51H-123.45")
        active = [{"ma_luot_gui": "VL-01", "ma_khu_vuc": "KHU_A", "ma_loai_xe": "XE_MAY",
                   "bien_so_xe": "59A1-555.55", "thoi_gian_vao": "2026-12-06T08:30:00"}]
        overview = {"zones": zones, "slots": slots, "active_parkings": active}
        view.apply_overview_data(overview)
        self.assertEqual([card.lbl_value.text() for card, _ in view._capacity_cards.values()],
                         ["245", "2", "241", "1", "1"])
        options = [view.cbo_zone.itemText(index) for index in range(view.cbo_zone.count())]
        self.assertEqual(options[:5], ["Tất cả khu vực", "Ngừng hoạt động", "Đã đăng ký xe", "Đang có xe",
                                      "Đang trống"])
        self.assertIn("Khu B", options[5:])
        self.assertNotIn("Hầm cũ", options)
        self.assertFalse(hasattr(view, "cbo_list_mode"))
        self.assertFalse(view.txt_plate.actions()[0].icon().isNull())
        self.assertEqual(view.tbl_detail.horizontalHeaderItem(0).text(), "Vị trí")
        status_badges = {
            view.tbl_detail.item(i, 0).text(): view.tbl_detail.cellWidget(i, 2).findChild(QLabel)
            for i in range(view.tbl_detail.rowCount())
        }
        self.assertEqual(len({status_badges[code].styleSheet() for code in ("A-01", "A-02", "A-03", "A-04")}), 4)
        initial_bay = view.scene_3d.targets["A-02"][0] - view.scene_3d.sections[0][0]

        cases = (
            ("Ngừng hoạt động", {"A-04"}, {"A-04"}),
            ("Đã đăng ký xe", {"A-02", "A-03"}, {"A-02", "A-03"}),
            ("Đang có xe", {"A-02", "KHU_A"}, {"A-02", "Khu A"}),
            ("Đang trống", {"A-01", "B-01", "KHU_A", "KHU_B"}, {"A-01", "B-01", "Khu A", "Khu B"}),
        )
        for name, targets, rows in cases:
            view.cbo_zone.setCurrentIndex(view.cbo_zone.findText(name))
            self.assertEqual(set(view.scene_3d.targets), targets)
            self.assertEqual({view.tbl_detail.item(i, 0).text() for i in range(view.tbl_detail.rowCount())}, rows)
            if name == "Đã đăng ký xe":
                self.assertAlmostEqual(view.scene_3d.targets["A-02"][0] - view.scene_3d.sections[0][0], initial_bay)

        view.cbo_zone.setCurrentIndex(view.cbo_zone.findText("Đang có xe"))
        view.txt_plate.setText("59a1-555")
        view.apply_overview_data(overview)
        self.assertEqual(view.cbo_zone.currentText(), "Đang có xe")
        self.assertEqual(view.tbl_detail.rowCount(), 1)
        self.assertEqual(view.tbl_detail.item(0, 0).text(), "Khu A")
        self.assertEqual(view.tbl_detail.item(0, 1).text(), "Xem xe")
        view.tbl_detail.selectRow(0)
        self.assertFalse(hasattr(view, "detail_panel"))
        self.assertFalse(hasattr(view, "btn_revoke_slot"))
        view.cbo_zone.setCurrentIndex(view.cbo_zone.findData("OTO_B"))
        view.apply_overview_data({**overview, "zones": [
            {**zone, "trang_thai_khu_vuc": "ngung_su_dung"} if zone["ma_khu_vuc"] == "OTO_B" else zone
            for zone in zones
        ]})
        self.assertEqual([card.lbl_value.text() for card, _ in view._capacity_cards.values()],
                         ["1", "0", "0", "0", "1"])
        view.close()

    def test_manager_monitor_groups_120_motorcycles_and_opens_searchable_list(self) -> None:
        view = ManagerMonitorView()
        zones = [{"ma_khu_vuc": code, "ten_khu_vuc": name, "ma_loai_xe": "XE_MAY", "tong_so_cho": 120}
                 for code, name in (("KHU_A", "Khu A"), ("KHU_B_XE_MAY", "Khu B"), ("KHU_C_XE_MAY", "Khu C"))]
        vehicles = [{"ma_khu_vuc": "KHU_A", "ma_loai_xe": "XE_MAY", "loai_khach": "vang_lai",
                     "bien_so_xe": f"59A1-{index // 100:03d}.{index % 100:02d}"}
                    for index in range(1, 121)]
        snapshot = {"zones": zones, "slots": [], "active_parkings": vehicles}
        view.apply_overview_data(snapshot)
        self.assertEqual([view.tbl_detail.item(index, 0).text() for index in range(view.tbl_detail.rowCount())],
                         ["Khu A", "Khu B", "Khu C"])
        badge = view.tbl_detail.cellWidget(0, 2).findChild(QLabel)
        self.assertEqual(badge.text(), "120 / 120 xe")
        self.assertEqual(badge.toolTip(), "0 chỗ trống")

        view.cbo_zone.setCurrentIndex(view.cbo_zone.findText("Đang trống"))
        self.assertEqual([view.tbl_detail.item(index, 0).text() for index in range(view.tbl_detail.rowCount())],
                         ["Khu B", "Khu C"])
        view.cbo_zone.setCurrentIndex(view.cbo_zone.findText("Tất cả khu vực"))
        plate = vehicles[-1]["bien_so_xe"]
        view.txt_plate.setText(plate.lower())
        self.assertEqual(view.tbl_detail.rowCount(), 1)
        self.assertEqual(view.tbl_detail.item(0, 0).text(), "Khu A")
        view.tbl_detail.cellClicked.emit(0, 1)
        dialog = view._motorcycle_dialog
        self.assertIsNotNone(dialog)
        self.assertEqual(dialog.search.text(), plate.lower())
        self.assertEqual(dialog.table.rowCount(), 1)
        self.assertEqual(dialog.table.item(0, 0).text(), plate)
        dialog.search.clear()
        self.assertEqual(dialog.table.rowCount(), 120)
        self.assertEqual(dialog.table.item(119, 0).text(), plate)
        view.apply_overview_data({**snapshot, "active_parkings": vehicles[:-1]})
        self.assertIn("119 / 120", dialog.summary.text())
        self.assertEqual(dialog.table.rowCount(), 119)
        dialog.accept()
        self.assertIsNone(view._motorcycle_dialog)
        self.assertEqual(view.tbl_detail.rowCount(), 0)
        view.close()
        view.deleteLater()
        QApplication.sendPostedEvents(view, QEvent.Type.DeferredDelete)

    def test_history_click_shows_recorded_parking_location(self) -> None:
        history = ManagerHistoryView()
        history.apply_history_items([{
            "ma_luot_gui": "CD-101", "bien_so_xe": "51H-123.45", "ma_khu_vuc": "OTO_A", "ten_khu_vuc": "Hầm A",
            "ma_vi_tri": "A-01", "ma_loai_xe": "O_TO", "loai_khach": "cu_dan", "ma_can_ho": "A1-01",
            "ho_ten_chu_xe": "Cư dân mẫu", "thoi_gian_vao": "2026-12-06T08:30:00",
        }, {
            "ma_luot_gui": "LG-20261206100358-AB1234", "bien_so_xe": "51F-123.45", "ma_loai_xe": "XE_MAY",
            "ma_khu_vuc": "KHU_A", "ten_khu_vuc": "Khu A", "ma_vi_tri": "XM-01",
            "loai_khach": "vang_lai", "thoi_gian_vao": "2026-12-06T10:03:58", "thoi_gian_ra": "2026-12-06T12:35:07",
            "tien_thu": 75000, "trang_thai": "da_ra_bai",
        }, {
            "ma_luot_gui": "CD-102", "loai_khach": "cu_dan", "trang_thai": "da_ra_bai",
            "thoi_gian_ra": "2026-12-06T12:36:07",
        }])
        history.resize(1100, 680)
        history.show()
        QApplication.processEvents()
        self.assertTrue(history.lbl_sub.isHidden())
        self.assertFalse(hasattr(history, "btn_detail"))
        self.assertFalse(hasattr(history, "btn_refresh"))
        self.assertTrue(any(label.text() == "Kết quả tra cứu" for label in history.findChildren(QLabel)))
        mode = history.cbo_mode
        option = QStyleOptionComboBox()
        mode.initStyleOption(option)
        field = mode.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
                                            QStyle.SubControl.SC_ComboBoxEditField, mode)
        label_width = max(mode.fontMetrics().horizontalAdvance(mode.itemText(i)) for i in range(mode.count()))
        self.assertGreaterEqual(field.width(), label_width)
        self.assertLessEqual(mode.width() - label_width, 52)
        for date_edit in (history.dt_start, history.dt_end):
            self.assertEqual(date_edit.displayFormat(), "dd-MM-yyyy")
            editor = date_edit.lineEdit()
            self.assertGreaterEqual(editor.contentsRect().width(), editor.fontMetrics().horizontalAdvance(date_edit.text()) + 4)
        dialogs = []

        def capture(dialog):
            dialogs.append({label.text() for label in dialog.findChildren(QLabel)})

        table = history.tbl_history
        self.assertEqual([table.horizontalHeaderItem(i).text() for i in range(table.columnCount())],
                         ["Mã lượt", "Biển số", "Loại khách", "Loại xe", "Vị trí", "Giờ vào", "Giờ ra", "Thanh toán", "Trạng thái"])
        self.assertEqual([table.item(0, i).text() for i in range(3, 8)],
                         ["Ô tô", "A-01", "08:30:00 06-12-2026", "—", "—"])
        self.assertEqual([table.item(1, i).text() for i in range(3, 8)],
                         ["Xe máy", "Khu A", "10:03:58 06-12-2026", "12:35:07 06-12-2026", "75.000 đ"])
        self.assertEqual(table.item(2, 7).text(), "0 đ")
        header = table.horizontalHeader()
        self.assertFalse(header.sectionsMovable())
        self.assertEqual(table.textElideMode(), Qt.TextElideMode.ElideNone)
        for i in range(table.columnCount()):
            self.assertEqual(header.sectionResizeMode(i), QHeaderView.ResizeMode.Fixed)
            self.assertGreaterEqual(header.sectionSize(i), header.sectionSizeHint(i))
        for i in (0, 5, 6):
            self.assertGreater(header.sectionSize(i), table.fontMetrics().horizontalAdvance(table.item(1, i).text()))
        self.assertGreaterEqual(header.length(), header.viewport().width())
        before = [header.sectionSize(i) for i in range(table.columnCount())]
        history.resize(2160, 900)
        QApplication.processEvents()
        self.assertEqual(header.length(), header.viewport().width())
        self.assertTrue(all(header.sectionSize(i) > width for i, width in enumerate(before)))
        self.assertLess(header.sectionSize(8), header.sectionSize(0))
        badge = table.cellWidget(0, 8).findChild(QLabel)
        self.assertGreaterEqual(badge.width(), badge.sizeHint().width())
        with patch.object(HistoryDetailDialog, "exec", capture):
            point = table.visualItemRect(table.item(0, 0)).center()
            QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=point)
        self.assertEqual(len(dialogs), 1)
        self.assertTrue({"Hầm A", "Ô A-01", "A1-01", "Cư dân mẫu", "08:30:00 06/12/2026"} <= dialogs[0])
        history.close()

    def test_manager_traffic_chart_targets_each_bar_and_reconciles_table(self) -> None:
        _app = QApplication.instance() or QApplication([])
        view = ManagerStatsView()
        view.resize(1060, 760)
        view.show()
        day = "2026-12-07"
        data = {"start_date": day, "end_date": day, "tong_luot_vao": 7, "tong_luot_ra": 5,
                "series": [{"ngay": day, "luot_vao": 7, "luot_ra": 5, "bao_cao_ca": 5}],
                "hourly_series": [{"gio": hour, "luot_vao": 7 if hour == 8 else 0,
                                   "luot_ra": {8: 2, 9: 1}.get(hour, 0)} for hour in range(24)]}
        view.apply_stats_data(data, {}, {})
        QApplication.processEvents()
        chart = view.traffic_plot
        self.assertFalse(chart.grab().isNull())
        for text in ("07-12-2026 · 08:00–09:00\nLượt vào: 7 lượt", "07-12-2026 · 08:00–09:00\nLượt ra: 2 lượt"):
            region, = [region for region, message in chart._hover_regions if message == text]
            pos = region.center()
            event = QMouseEvent(QEvent.Type.MouseMove, pos, QPointF(chart.mapToGlobal(pos.toPoint())),
                                Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            with patch("modules.core_network.client.views.dashboard_charts.QToolTip.showText") as show:
                QApplication.sendEvent(chart, event)
                show.assert_called_once_with(event.globalPosition().toPoint(), text, chart)

        table = view.tbl_turns
        self.assertEqual(table.rowCount(), 26)
        self.assertEqual([table.item(9, i).text() for i in range(table.columnCount())],
                         ["07-12-2026 · 08:00–09:00", "7", "2", "9", "+5", "—"])
        self.assertEqual(table.item(25, 0).text(), "07-12-2026 · Chưa rõ giờ")
        self.assertEqual(table.item(25, 2).text(), "2")
        self.assertEqual([table.item(0, i).text() for i in range(table.columnCount())], ["Tổng kỳ", "7", "5", "12", "+2", "5"])
        self.assertEqual(table.horizontalHeader().sectionResizeMode(0), QHeaderView.ResizeMode.Fixed)

        daily = {k: v for k, v in data.items() if k != "hourly_series"}
        view.apply_stats_data(daily, {}, {})
        chart.grab()
        self.assertIn("07-12-2026 · 00:00–24:00\nLượt ra: 5 lượt", [message for _, message in chart._hover_regions])
        self.assertEqual(table.item(1, 0).text(), "07-12-2026 · 00:00–24:00")
        view.close()

    def test_stats_cards_compare_equal_periods_and_keep_filters(self) -> None:
        _app = QApplication.instance() or QApplication([])
        view = ManagerStatsView()
        view._set_dates(QDate(2026, 12, 2))
        view.dt_end.setDate(QDate(2026, 12, 4))
        view.set_zone_options([{"ma_khu_vuc": "OTO_A", "ten_khu_vuc": "Hầm A", "ma_loai_xe": "O_TO"}])
        view.cbo_zone.setCurrentIndex(1)
        revenue_queries = []

        def call(action, payload):
            if action == Actions.STATS_REVENUE:
                revenue_queries.append(payload)
                total = 120000.75 if payload["start_date"] == "2026-12-02" else 100000.50
                return {"ok": True, "data": {**payload, "tong_doanh_thu": total,
                                              "doanh_thu_cu_dan": 100000, "doanh_thu_vang_lai": total - 100000}}
            if action == Actions.STATS_RESIDENT_VS_VISITOR:
                return {"ok": True, "data": {"tong_cu_dan": 9, "tong_vang_lai": 4, "cu_dan_oto": 5,
                                              "cu_dan_xemay": 3, "vang_lai_oto": 1, "vang_lai_xemay": 3}}
            return {"ok": True, "data": {"tong_luot_vao": 13, "tong_luot_ra": 10}}

        view.controller.socket_client = SimpleNamespace(is_connected=lambda: True, call=call)
        view.controller.refresh_stats()
        self.assertEqual([card.lbl_title.text() for card in view.findChildren(StatCard)], [
            "Lượt xe vào/ra", "Tổng doanh thu", "Lượt gửi cư dân / vãng lai", "Lượt gửi ô tô / xe máy",
            "Chênh lệch doanh thu",
        ])
        self.assertEqual(view.card_turns.lbl_value.text(), "13 / 10")
        self.assertEqual(view.card_ratio.lbl_value.text(), "9 / 4")
        self.assertEqual(view.card_vehicle_mix.lbl_value.text(), "6 / 6")
        self.assertEqual(view.card_vehicle_mix.lbl_sub.text(), "1 lượt chưa rõ loại xe")
        self.assertEqual(view.card_rev_total.lbl_value.text(), "120.000,75 đ")
        self.assertIn("Vãng lai: 20.000,75 đ", view.card_rev_total.lbl_sub.text())
        self.assertEqual(view.card_rev_change.lbl_value.text(), "+20.000,25 đ")
        self.assertEqual(view.card_rev_change.lbl_sub.text(), "+20,0% so với kỳ trước")
        current, prior = revenue_queries
        self.assertEqual(prior, {**current, "start_date": "2026-11-29", "end_date": "2026-12-01"})

        view.cbo_vehicle_type.setCurrentIndex(view.cbo_vehicle_type.findData("O_TO"))
        current, prior = revenue_queries[-2:]
        self.assertEqual(current["ma_loai_xe"], prior["ma_loai_xe"])
        self.assertEqual(prior["ma_loai_xe"], "O_TO")
        with patch("modules.monitoring_notify_stats.client.views.stats_history_view._parking_today", return_value=QDate(2026, 12, 4)):
            view.btn_today.click()
        current, prior = revenue_queries[-2:]
        self.assertEqual((current["start_date"], current["end_date"]), ("2026-12-04", "2026-12-04"))
        self.assertEqual(current["group_by"], "hour")
        self.assertEqual(prior, {**current, "start_date": "2026-12-03", "end_date": "2026-12-03"})

        totals = {"tong_doanh_thu": 1000}
        view._apply_revenue_cards(totals, {"tong_doanh_thu": 2000})
        self.assertEqual(view.card_rev_change.lbl_value.text(), "-1.000 đ")
        self.assertEqual(view.card_rev_change.lbl_sub.text(), "-50,0% so với hôm qua")
        view._apply_revenue_cards(totals, {"tong_doanh_thu": 0})
        self.assertEqual(view.card_rev_change.lbl_value.text(), "+1.000 đ")
        self.assertEqual(view.card_rev_change.lbl_sub.text(), "Hôm qua chưa có doanh thu")
        view._apply_revenue_cards(totals, None)
        self.assertEqual(view.card_rev_change.lbl_value.text(), "—")
        view.close()

    def test_manager_customer_chart_and_table_share_the_same_periods(self) -> None:
        _app = QApplication.instance() or QApplication([])
        view = ManagerStatsView()
        view.resize(1240, 760)
        view.tabs.setCurrentIndex(1)
        view.show()
        day = "2026-12-07"
        counts = {"cu_dan_oto": 2, "cu_dan_xemay": 1, "cu_dan_tong": 3,
                  "vang_lai_oto": 4, "vang_lai_xemay": 2, "vang_lai_tong": 6}
        data = {"start_date": day, "end_date": day, "tong_cu_dan": 4, "tong_vang_lai": 8,
                "series": [{"ngay": day, **counts, "cu_dan_tong": 4, "vang_lai_xemay": 4, "vang_lai_tong": 8}],
                "hourly_series": [{"gio": hour, **(counts if hour == 8 else {})} for hour in range(24)]}
        view.apply_stats_data({}, data, {})
        QApplication.processEvents()
        chart = view.customer_plot
        self.assertFalse(chart.grab().isNull())
        for text in ("07-12-2026 · 08:00–09:00\nCư dân: 3 lượt", "07-12-2026 · 08:00–09:00\nVãng lai: 6 lượt"):
            region, = [region for region, message in chart._hover_regions if message == text]
            pos = region.center()
            event = QMouseEvent(QEvent.Type.MouseMove, pos, QPointF(chart.mapToGlobal(pos.toPoint())),
                                Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            with patch("modules.core_network.client.views.dashboard_charts.QToolTip.showText") as show:
                QApplication.sendEvent(chart, event)
                show.assert_called_once_with(event.globalPosition().toPoint(), text, chart)

        table = view.tbl_compare
        self.assertEqual(table.rowCount(), 26)
        self.assertEqual([table.item(0, col).text() for col in range(7)], ["Tổng kỳ", "2", "1", "4", "4", "4", "8"])
        self.assertEqual([table.item(9, col).text() for col in range(7)],
                         ["07-12-2026 · 08:00–09:00", "2", "1", "3", "4", "2", "6"])
        self.assertEqual([table.item(25, col).text() for col in range(7)],
                         ["07-12-2026 · Chưa rõ giờ", "0", "0", "1", "0", "2", "2"])
        self.assertEqual(table.horizontalHeader().sectionResizeMode(0), QHeaderView.ResizeMode.Fixed)

        view.apply_stats_data({}, {k: v for k, v in data.items() if k != "hourly_series"}, {})
        chart.grab()
        self.assertIn("07-12-2026 · 00:00–24:00\nVãng lai: 8 lượt", [message for _, message in chart._hover_regions])
        self.assertEqual(table.item(1, 0).text(), "07-12-2026 · 00:00–24:00")
        view.close()

    def test_manager_revenue_chart_keeps_exact_amounts_and_unknown_hour(self) -> None:
        _app = QApplication.instance() or QApplication([])
        view = ManagerStatsView()
        view.resize(1240, 760)
        view.tabs.setCurrentIndex(2)
        view.show()
        day = "2026-12-07"
        revenue = {"start_date": day, "end_date": day, "group_by": "hour", "tong_doanh_thu": 140001.25,
                   "doanh_thu_cu_dan": 105000.75, "doanh_thu_vang_lai": 35000.50,
                   "doanh_thu_vang_lai_chua_ro_gio": 10000.25,
                   "series": [{"period": f"{day}T08:00", "doanh_thu_cu_dan": 105000.75,
                               "doanh_thu_vang_lai": 25000.25, "tong_doanh_thu": 130001.00}]}
        view.apply_stats_data({}, {}, revenue)
        QApplication.processEvents()
        chart = view.revenue_plot
        self.assertFalse(chart.grab().isNull())
        for text in ("07-12-2026 · 08:00–09:00\nCư dân: 105.000,75 đ", "07-12-2026 · 08:00–09:00\nVãng lai: 25.000,25 đ"):
            region, = [region for region, message in chart._hover_regions if message == text]
            pos = region.center()
            event = QMouseEvent(QEvent.Type.MouseMove, pos, QPointF(chart.mapToGlobal(pos.toPoint())),
                                Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
            with patch("modules.core_network.client.views.dashboard_charts.QToolTip.showText") as show:
                QApplication.sendEvent(chart, event)
                show.assert_called_once_with(event.globalPosition().toPoint(), text, chart)

        table = view.tbl_revenue
        self.assertEqual(table.rowCount(), 26)
        self.assertEqual([table.item(0, col).text() for col in range(4)],
                         ["Tổng kỳ", "105.000,75 đ", "35.000,5 đ", "140.001,25 đ"])
        self.assertEqual([table.item(9, col).text() for col in range(4)],
                         ["07-12-2026 · 08:00–09:00", "105.000,75 đ", "25.000,25 đ", "130.001 đ"])
        self.assertEqual([table.item(25, col).text() for col in range(4)],
                         ["07-12-2026 · Chưa rõ giờ", "0 đ", "10.000,25 đ", "10.000,25 đ"])
        self.assertEqual(view.card_rev_total.lbl_value.text(), table.item(0, 3).text())
        self.assertEqual(table.horizontalHeader().sectionResizeMode(0), QHeaderView.ResizeMode.Fixed)

        daily = {**revenue, "group_by": "day", "series": [{"period": day, "doanh_thu_cu_dan": 105000.75,
                                                          "doanh_thu_vang_lai": 35000.50}]}
        view.apply_stats_data({}, {}, daily)
        chart.grab()
        self.assertIn("07-12-2026 · 00:00–24:00\nVãng lai: 35.000,5 đ", [message for _, message in chart._hover_regions])
        self.assertEqual(table.rowCount(), 2)
        self.assertEqual(table.item(1, 3).text(), "140.001,25 đ")
        view.close()

    def test_05_ui_offscreen_main_window_and_all_minh_views(self) -> None:
        """Kiểm tra render offscreen MainWindow 4 vai trò và toàn bộ màn hình của Minh."""
        _app = QApplication.instance() or QApplication([])

        expected_counts = {
            Roles.QUAN_LY.value: 9,
            Roles.NHAN_VIEN.value: 8,
            Roles.CU_DAN.value: 6,
            Roles.ADMIN.value: 10,
        }
        for role, count in expected_counts.items():
            win = create_main_window(session_info={"vai_tro": role, "ho_ten": f"User {role}"})
            self.assertEqual(len(win.page_keys()), count)
            for key, button in win._nav_buttons.items():
                win.select_page(key)
                win.lbl_topbar_title.ensurePolished()
                self.assertEqual(win.lbl_topbar_title.font().family(), "Times New Roman")
                self.assertFalse(button.icon().isNull())
                self.assertEqual(win.lbl_topbar_icon.pixmap().toImage(), button.icon().pixmap(20, 20).toImage())
            win.select_page(win.page_keys()[0])
            if role == Roles.QUAN_LY.value:
                self.assertEqual(win._nav_buttons["1.1_dashboard"].text(), "Tổng quan")
                self.assertFalse(win._nav_buttons["1.1_dashboard"].icon().isNull())
                self.assertIsNone(win.lbl_sidebar_user)
                self.assertFalse(win._group_labels)
                self.assertEqual(win.lbl_topbar_title.text(), "Tổng quan")
                for button in win._nav_buttons.values():
                    self.assertNotRegex(button.text(), r"\b1\.\d")
                for control in (win.role_badge, win.lbl_socket_dot, win.lbl_socket_status, win.btn_bell,
                                win.lbl_topbar_subtitle):
                    self.assertTrue(control.isHidden())
                dashboard = win.get_page("1.1_dashboard")
                self.assertEqual(dashboard.card_pending.lbl_title.text(), "Yêu cầu chờ duyệt")
                self.assertFalse(hasattr(dashboard, "btn_refresh"))
                self.assertEqual(dashboard.pending_section.actions_layout.count(), 0)
                monitor = win.get_page("1.6_monitor")
                approvals = win.get_page("1.4_slots")
                self.assertEqual(win.page_keys()[:7], [
                    "1.1_dashboard", "1.4_slots", "1.6_monitor", "1.3_staff_resident", "1.7_billing", "1.5_pricing", "1.8_stats",
                ])
                win._nav_buttons["1.8_stats"].click()
                stats = win.get_page("1.8_stats")
                self.assertIs(win.stack.currentWidget(), stats)
                self.assertEqual(win.lbl_topbar_title.text(), "Thống kê & doanh thu")
                self.assertTrue(win.lbl_topbar_subtitle.isHidden())
                stats_labels = {label.text() for label in stats.findChildren(QLabel)}
                self.assertNotIn("Thống kê Lượt xe & Doanh thu Bãi xe", stats_labels)
                self.assertNotIn("Bộ lọc kỳ thống kê", stats_labels)
                self.assertFalse(hasattr(stats, "btn_refresh"))
                self.assertFalse(hasattr(stats, "cbo_group"))
                self.assertEqual(stats.btn_today.text(), "Hôm nay")
                self.assertIs(stats.btn_today.parentWidget(), stats.dt_start.parentWidget())
                self.assertEqual(stats.dt_start.displayFormat(), "dd-MM-yyyy")
                self.assertEqual([stats.tabs.tabText(i) for i in range(stats.tabs.count())],
                                 ["Lượt vào/ra", "Cư dân và vãng lai", "Doanh thu"])
                stats.btn_today.click()
                self.assertEqual(stats.lbl_error.text(), "Chưa kết nối tới máy chủ.")
                self.assertEqual(stats.dt_start.date(), stats.dt_end.date())
                win.select_page("1.5_pricing")
                self.assertEqual(win.lbl_topbar_title.text(), "Bảng giá gửi xe")
                pricing = win.get_page("1.5_pricing")
                pricing_labels = {label.text() for label in pricing.findChildren(QLabel)}
                self.assertNotIn("Cấu hình Bảng giá dịch vụ gửi xe", pricing_labels)
                self.assertFalse(any(text.startswith("Thay đổi bảng giá") for text in pricing_labels))
                win.select_page("1.7_billing")
                self.assertEqual(win._nav_buttons["1.7_billing"].text(), "Theo dõi thanh toán")
                self.assertEqual(win.lbl_topbar_title.text(), "Theo dõi thanh toán")
                finance = win.get_page("1.7_billing")
                self.assertFalse(hasattr(finance, "tabs"))
                self.assertFalse(hasattr(finance, "tbl_collected"))
                labels = {label.text() for label in finance.findChildren(QLabel)}
                self.assertTrue({"Từ", "Đến", "Tổng phải thu", "Tổng đã thu", "Tổng chưa thanh toán"} <= labels)
                self.assertFalse(hasattr(finance, "btn_period"))
                self.assertFalse(hasattr(finance, "txt_period"))
                finance.set_receivables([
                    {"ma_hoa_don": 123456789 + row, "ma_can_ho": "A120-010203040506", "ky_thu_thang_nam": "12/2026",
                     "tong_tien_phai_thu": 1234567890, "trang_thai_hoa_don": status}
                    for row, status in enumerate(("chua_thanh_toan", "qua_han", "da_thanh_toan"))
                ])
                table = finance.tbl_receivables
                header = table.horizontalHeader()
                self.assertFalse(header.sectionsMovable())
                self.assertEqual(table.textElideMode(), Qt.TextElideMode.ElideNone)
                badges = [table.cellWidget(row, 7).findChild(QLabel) for row in range(table.rowCount())]
                self.assertEqual([badge.text() for badge in badges], ["Chưa thanh toán", "Quá hạn", "Đã thanh toán"])
                self.assertEqual(len({badge.styleSheet() for badge in badges}), 3)
                for i in range(table.columnCount()):
                    self.assertEqual(header.sectionResizeMode(i), QHeaderView.ResizeMode.Fixed)
                    self.assertGreaterEqual(header.sectionSize(i), header.sectionSizeHint(i))
                    self.assertGreaterEqual(header.sectionSize(i), table.sizeHintForColumn(i))
                self.assertFalse({"Theo dõi Thu phí & Công nợ Hóa đơn tháng", "Danh sách Hóa đơn Phải thu theo kỳ",
                                  "Danh sách Khoản đã thu thành công"} & labels)
                self.assertFalse(win._nav_buttons["1.6_monitor"].icon().isNull())
                self.assertTrue(all(not monitor.tabs.tabIcon(i).isNull() for i in range(monitor.tabs.count())))
                win.select_page("1.6_monitor")
                monitor.tabs.setCurrentWidget(monitor.history_view)
                win.show()
                QApplication.processEvents()
                history = monitor.history_view
                for combo in (history.cbo_mode, history.cbo_guest):
                    option = QStyleOptionComboBox()
                    combo.initStyleOption(option)
                    edit_field = combo.style().subControlRect(QStyle.ComplexControl.CC_ComboBox, option,
                                                              QStyle.SubControl.SC_ComboBoxEditField, combo)
                    widest = max(combo.fontMetrics().horizontalAdvance(combo.itemText(i)) for i in range(combo.count()))
                    self.assertGreaterEqual(edit_field.width(), widest)
                for date_edit in (history.dt_start, history.dt_end):
                    editor = date_edit.lineEdit()
                    self.assertGreaterEqual(editor.contentsRect().width(), editor.fontMetrics().horizontalAdvance(date_edit.text()) + 4)
                for hidden_control in ("btn_mode_2d", "btn_mode_3d", "btn_refresh", "zone_card"):
                    self.assertFalse(hasattr(monitor, hidden_control))
                self.assertEqual(win._nav_buttons["1.4_slots"].text(), "Duyệt yêu cầu")
                self.assertFalse(win._nav_buttons["1.4_slots"].icon().isNull())
                self.assertFalse(hasattr(approvals, "tabs"))
                resident_name = "Nguyễn Thị Bảo Anh Hoàng Minh Khánh Linh"
                dashboard.apply_dashboard_data({"pending_requests": {"items": [
                    {"nhom_yeu_cau": "dang_ky_xe", "ma_can_ho": "A1-01", "loai_yeu_cau": "dang_ky_moi", "trang_thai_duyet": "cho_duyet",
                     "ten_cu_dan": resident_name, "thoi_gian_gui": "2026-12-07T17:08:09"},
                    {"nhom_yeu_cau": "mua_them_cho", "ma_can_ho": "A1-02", "loai_yeu_cau": "mua_them_cho", "trang_thai_duyet": "cho_duyet"},
                    {"ma_can_ho": "A1-03", "trang_thai_duyet": "da_duyet"},
                    {"ma_can_ho": "A1-04", "trang_thai_duyet": "tu_choi"},
                    {"ma_can_ho": "A1-05", "trang_thai_duyet": "da_huy"},
                ]}})
                win.show()
                table = dashboard.tbl_pending
                self.assertEqual(table.rowCount(), 2)
                self.assertEqual(table.item(0, 1).text(), resident_name)
                self.assertEqual(table.item(0, 3).text(), "17:08:09 07/12/2026")
                self.assertFalse(table.horizontalHeader().sectionsMovable())
                self.assertTrue(all(table.horizontalHeader().sectionResizeMode(i) in (
                    QHeaderView.ResizeMode.Fixed, QHeaderView.ResizeMode.Stretch) for i in range(table.columnCount())))
                self.assertEqual(table.textElideMode(), Qt.TextElideMode.ElideNone)
                for row in range(table.rowCount()):
                    win.select_page("1.1_dashboard")
                    QApplication.processEvents()
                    self.assertGreaterEqual(table.rowHeight(0), table.sizeHintForRow(0))
                    approvals.cbo_v_type.setCurrentIndex(approvals.cbo_v_type.findData("mua_them_cho"))
                    approvals.cbo_v_vehicle_type.setCurrentIndex(2)
                    approvals.txt_v_kw.setText("lọc cũ")
                    point = table.visualItemRect(table.item(row, 0)).center()
                    QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=point)
                    self.assertIs(win.stack.currentWidget(), approvals)
                    self.assertEqual(win.lbl_topbar_title.text(), "Danh sách yêu cầu")
                    self.assertEqual(approvals.cbo_v_status.currentData(), "cho_duyet")
                    self.assertEqual(approvals.cbo_v_type.currentData(), "all")
                    self.assertEqual(approvals.cbo_v_vehicle_type.currentData(), "ALL")
                    self.assertEqual(approvals.txt_v_kw.text(), "")
                win.select_page("1.1_dashboard")
                dashboard.apply_dashboard_data({"pending_requests": {"items": []}})
                QApplication.processEvents()
                QTest.mouseClick(table.viewport(), Qt.MouseButton.LeftButton, pos=table.viewport().rect().center())
                self.assertIs(win.stack.currentWidget(), approvals)
                self.assertEqual(approvals.cbo_v_type.currentData(), "all")
                win.select_page("1.1_dashboard")
                QApplication.processEvents()
                header = table.horizontalHeader()
                header_point = header.viewport().rect().center()
                header_point.setX(header.sectionViewportPosition(0) + header.sectionSize(0) // 2)
                QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, pos=header_point)
                self.assertIs(win.stack.currentWidget(), approvals)
                self.assertIs(win.btn_logout.parentWidget(), win.sidebar)
                layout = win.sidebar.layout()
                self.assertIs(layout.itemAt(layout.count() - 1).widget(), win.btn_logout)
                win.select_page("1.2_profile")
                profile = win.get_page("1.2_profile")
                self.assertEqual(win.lbl_topbar_title.text(), "Thông tin cá nhân")
                self.assertEqual(win._nav_buttons["1.2_profile"].text(), "Thông tin cá nhân")
                self.assertFalse(win._nav_buttons["1.2_profile"].icon().isNull())
                self.assertFalse(any(hasattr(profile, control) for control in ("btn_logout", "btn_refresh", "role_badge")))
                profile.apply_profile({"vai_tro": "quan_ly", "ten_dang_nhap": "quanly01", "ho_ten": "Quản lý mẫu",
                                       "ma_nhan_vien_code": "QL001", "chuc_vu": "quan_ly_chung_cu", "trang_thai": "hoat_dong"})
                self.assertEqual(profile._profile_name.text(), "Quản lý mẫu")
                self.assertEqual(profile.lbl_unit.text(), "QL001")
                self.assertEqual(profile._staff_position.text(), "Quản lý chung cư")
                self.assertEqual(profile.badge_status.text(), "Hoạt động")
                self.assertEqual(profile.pw_card.title_label.text(), "Đổi mật khẩu")
                win.select_page("1.10_notify")
                notify = win.stack.currentWidget()
                self.assertIsInstance(notify, ManagerNotifyView)
                self.assertEqual(win._nav_buttons["1.10_notify"].text(), "Thông báo")
                self.assertEqual(win.lbl_topbar_title.text(), "Thông báo")
                self.assertTrue(win.lbl_topbar_subtitle.isHidden())
                labels = {label.text() for label in notify.findChildren(QLabel)}
                self.assertTrue({"Cảnh báo khẩn", "Thông báo đã gửi"} <= labels)
                self.assertNotIn("Chưa lưu nháp", labels)
                self.assertFalse(any("Push real-time" in label for label in labels))
                self.assertEqual([button.text() for button in notify.emergency_buttons],
                                 ["Cháy hoặc khói", "Ngập hầm", "Mất điện", "Nghi rò rỉ khí", "Sơ tán khẩn"])
                self.assertFalse(any(hasattr(notify, name) for name in ("btn_refresh", "btn_publish", "btn_save_draft", "btn_retry")))
            if role == Roles.ADMIN.value:
                self.assertEqual([btn.text().replace("&&", "&") for btn in win._nav_buttons.values()], [
                    "Tổng quan hệ thống", "Nhật ký hệ thống", "Phiên kết nối", "Tài khoản & quyền truy cập",
                    "Giám sát bãi xe", "Yêu cầu cư dân", "Cư dân & Nhân sự", "Thanh toán & doanh thu",
                    "Thông báo", "Thông tin cá nhân",
                ])
                self.assertEqual(win.lbl_topbar_title.text(), "Tổng quan hệ thống")
                self.assertIs(win.sidebar.layout().itemAt(win.sidebar.layout().count() - 1).widget(), win.btn_logout)
                profile = win.get_page("4.1_profile")
                self.assertTrue(profile.txt_ho_ten.isReadOnly())
                self.assertFalse(hasattr(profile, "btn_save_profile"))
                self.assertTrue(profile.btn_change_pw.isEnabled())
                win._open_notifications_page()
                readonly_notices = win.get_page("4.9_notify_ro")
                self.assertIs(win.stack.currentWidget(), readonly_notices)
                self.assertTrue(readonly_notices.read_only)
                self.assertFalse(readonly_notices.emergency_buttons)
                self.assertTrue(win.lbl_socket_status.isHidden())
                self.assertTrue(win.btn_bell.isHidden())
            win.toggle_sidebar()
            self.assertEqual(win.sidebar.width(), 72)
            if role == Roles.QUAN_LY.value:
                for key in win.page_keys():
                    button = win._nav_buttons[key]
                    self.assertEqual(button.text(), "")
                    self.assertFalse(button.icon().isNull())
            win.toggle_sidebar()
            self.assertEqual(win.sidebar.width(), 256)
            win.set_unread_count(3)
            self.assertIn("3", win.btn_bell.text())
            win.close()

        # Kiểm tra ManagerWindow & AdminWindow đã ghép màn hình Minh
        mgr_win = ManagerWindow()
        self.assertEqual(mgr_win.page_keys()[5:7], ["1.5_pricing", "1.8_stats"])
        self.assertIsInstance(mgr_win.monitor_view, ManagerMonitorView)
        self.assertIsInstance(mgr_win.stats_view, ManagerStatsView)
        self.assertIsInstance(mgr_win.history_view, ManagerHistoryView)
        self.assertIsInstance(mgr_win.notify_view, ManagerNotifyView)
        self.assertEqual(mgr_win._nav_buttons["1.10_notify"].text(), "Thông báo")
        self.assertEqual(mgr_win._nav_buttons["1.2_profile"].text(), "Thông tin cá nhân")
        mgr_win.close()

        adm_win = AdminWindow()
        self.assertIn("4.9_notify_ro", adm_win.page_keys())
        self.assertTrue(adm_win.ro_notify_view.read_only)
        self.assertTrue(adm_win.ro_stats_view.read_only)
        self.assertTrue(adm_win.ro_monitor_view.read_only)
        self.assertTrue(adm_win.ro_history_view.read_only)
        adm_win.close()

        occupied = {"ma_vi_tri": "B1-01", "ma_phan_bo": 1, "dang_trong_bai": True,
                    "trang_thai_vi_tri": "da_phan_cho"}
        dialog = SlotDetailDialog(occupied)
        self.assertFalse(hasattr(dialog, "btn_revoke"))
        dialog.close()
        slots_view = InfraPricingView(section="slots")
        slots_view.set_slots([{**occupied, "trang_thai_vi_tri": "dang_co_xe", "can_ho_so_huu": "A1-01"}])
        slots_view.tbl_slots.cellClicked.emit(0, 0)
        self.assertFalse(slots_view.slot_detail.btn_revoke.isEnabled())
        self.assertFalse(slots_view.slot_detail.btn_stop.isEnabled())
        slots_view.slot_detail.reject()
        slots_view.close()

        # Kiểm tra từng view con với dữ liệu mẫu
        s_mon = StaffMonitorView()
        slots = [
            {"ma_khu_vuc": f"OTO_{area}", "ma_vi_tri": f"{area}-{number:02d}", "trang_thai_vi_tri": "trong"}
            for area in "ABC" for number in range(1, 11)
        ]
        slots[0]["trang_thai_vi_tri"] = "da_phan_cho"
        slots[10]["trang_thai_vi_tri"] = "ngung_su_dung"
        slots[11]["trang_thai_vi_tri"] = "dang_co_xe"
        slots[11]["da_dang_ky"] = True
        car_zones = [{"ma_khu_vuc": f"OTO_{area}", "ten_khu_vuc": f"Hầm {area}",
                      "ma_loai_xe": "O_TO", "tong_so_cho": 10} for area in "ABC"]
        motorcycle_zones = [
            {"ma_khu_vuc": code, "ten_khu_vuc": f"Khu {area}", "ma_loai_xe": "XE_MAY", "tong_so_cho": 120}
            for area, code in zip("ABC", ("KHU_A", "KHU_B_XE_MAY", "KHU_C_XE_MAY"))
        ]
        overview = {
            "zones": [*car_zones, *motorcycle_zones],
            "slots": slots,
            "active_parkings": [],
        }
        s_mon.apply_overview_data(overview)
        self.assertEqual([s_mon.cbo_zone.itemText(i) for i in range(s_mon.cbo_zone.count())],
                         ["Tất cả khu vực", "Hầm A", "Hầm B", "Hầm C", "Khu A", "Khu B", "Khu C"])
        self.assertEqual(s_mon.zone_bars_layout.count(), 6)
        area_a = s_mon.zone_bars_layout.itemAt(0).widget()
        self.assertIn("Sức chứa: 10 · Trống: 9 · Đang gửi: 0 · Đã đăng ký: 1",
                      [label.text() for label in area_a.findChildren(QLabel)])
        bar = area_a.layout().itemAt(2).widget().layout()
        self.assertEqual([bar.stretch(index) for index in range(bar.count())], [1, 9])
        self.assertEqual(s_mon.card_capacity.lbl_value.text(), "390")
        self.assertEqual(s_mon.card_free.lbl_value.text(), "387")
        self.assertEqual(s_mon.card_in.lbl_value.text(), "1")
        scene = s_mon.scene_3d
        self.assertEqual(scene.registered_bays, {"A-01", "B-02"})
        self.assertEqual(set(scene.targets), {
            *(f"{area}-{n:02d}" for area in "ABC" for n in range(1, 11)),
            "KHU_A", "KHU_B_XE_MAY", "KHU_C_XE_MAY",
        })
        self.assertEqual([section[2] for section in scene.sections], ["Hầm A", "Hầm B", "Hầm C"])
        self.assertEqual(
            [(zone["ten_khu_vuc"], zone["so_xe_dang_gui"], zone["tong_so_cho"]) for _, _, zone in scene.motor_areas],
            [("Khu A", 0, 120), ("Khu B", 0, 120), ("Khu C", 0, 120)],
        )
        s_mon.cbo_zone.setCurrentIndex(s_mon.cbo_zone.findData("OTO_B"))
        self.assertEqual(s_mon.card_capacity.lbl_value.text(), "10")
        self.assertEqual(s_mon.card_free.lbl_value.text(), "8")
        self.assertEqual(set(scene.targets), {f"B-{n:02d}" for n in range(1, 11)})
        self.assertEqual([section[2] for section in scene.sections], ["Hầm B"])
        s_mon.resize(1000, 800)
        s_mon.show()
        QApplication.processEvents()
        self.assertEqual(s_mon.card_capacity.lbl_value.font().family(), "Times New Roman")
        self.assertEqual(s_mon.cbo_zone.font().family(), "Times New Roman")
        self.assertTrue(s_mon.zone_bars_layout.itemAt(1).widget().property("selectedZone"))
        scene.grab()
        point = scene._project(*scene.targets["B-02"][:2])[0].toPoint()
        with patch("modules.monitoring_notify_stats.client.views.staff_monitor_notify_view.SlotDetailDialog") as dialog:
            QTest.mouseClick(scene, Qt.MouseButton.LeftButton, pos=point)
            dialog.assert_called_once_with(ANY, parent=s_mon, page_style=ANY)
            self.assertEqual(dialog.call_args.args[0]["ma_vi_tri"], "B-02")
            dialog.return_value.exec.assert_called_once()
        slots[11] = {**slots[11], "trang_thai_vi_tri": "da_phan_cho"}
        s_mon.apply_overview_data({
            **overview, "active_parkings": [{"ma_khu_vuc": "KHU_B_XE_MAY", "ma_loai_xe": "XE_MAY"}],
        })
        self.assertEqual(s_mon.cbo_zone.currentData(), "OTO_B")
        self.assertEqual(s_mon.card_in.lbl_value.text(), "0")
        self.assertEqual(s_mon.card_free.lbl_value.text(), "8")
        self.assertEqual(next(bay[3] for bay in scene.bays if bay[2] == "B-02"), "da_phan_cho")
        self.assertEqual(scene.registered_bays, {"B-02"})
        area_b = s_mon.zone_bars_layout.itemAt(1).widget()
        bar = area_b.layout().itemAt(2).widget().layout()
        self.assertEqual([bar.stretch(index) for index in range(bar.count())], [1, 8, 1])
        self.assertFalse(scene.motor_areas)
        s_mon.cbo_zone.setCurrentIndex(s_mon.cbo_zone.findData("KHU_B_XE_MAY"))
        self.assertEqual(s_mon.card_capacity.lbl_value.text(), "120")
        self.assertEqual(s_mon.card_in.lbl_value.text(), "1")
        self.assertEqual(scene.motor_areas[0][2]["so_xe_dang_gui"], 1)
        scene.set_inside(True)
        s_mon.cbo_zone.setCurrentIndex(0)
        self.assertFalse(scene.inside)
        self.assertEqual(len(scene.targets), 33)
        s_mon.close()

        r_not = ResidentNotifyView()
        r_not.apply_inbox_data({"unread_count": 1, "items": [{"ma_thong_bao": 1, "tieu_de": "Test", "noi_dung": "ND", "muc_do": "khan_cap", "loai_thong_bao": "khan_cap", "da_doc": False, "trang_thai_tiep_nhan": "da_tiep_nhan", "thoi_gian_gui": "2026-11-16"}]})
        self.assertEqual(r_not.tbl_inbox.rowCount(), 1)
        r_not.close()

        h_dlg = HistoryDetailDialog({"ma_luot_gui": "VL-1", "bien_so_xe": "51F-123.45", "trang_thai": "da_ra_bai"})
        self.assertIn("VL-1", h_dlg.windowTitle())
        h_dlg.close()

    def test_staff_login_opens_one_window_and_loads_pages_on_demand(self) -> None:
        app = QApplication.instance() or QApplication([])
        requests = []
        shown = []
        logouts = []
        read_notices = []
        inbox_requests = []
        profile_updates = []
        staff_profile = {
            "ten_dang_nhap": "nhanvien_demo", "ho_ten": "Nhân viên thử nghiệm", "ma_nhan_vien_code": "NV001",
            "chuc_vu": "nhan_vien_bai_xe", "trang_thai": "hoat_dong", "so_cccd": "000000000001",
            "so_dien_thoai": "0900000123", "email": "nhanvien_demo@example.test",
        }

        class TestSocket(SocketClient):
            def is_connected(self):
                return True

            def call(self, action, payload=None, timeout=10.0):
                requests.append(action)
                if action == Actions.NOTIFY_MY_INBOX:
                    inbox_requests.append(payload)
                    return {"ok": True, "data": {"items": [{
                        "ma_thong_bao": 7, "tieu_de": "Kiểm tra cổng",
                        "loai_thong_bao": "khan_cap", "muc_do": "khan_cap", "da_doc": bool(read_notices),
                    }], "unread_count": int(not read_notices)}}
                if action == Actions.NOTIFY_MARK_READ:
                    read_notices.append(payload["ma_thong_bao"])
                if action == Actions.AUTH_UPDATE_PROFILE:
                    profile_updates.append(payload)
                    return {"ok": True, "data": {"profile": {**staff_profile, **payload}}}
                return {"ok": True, "data": {}}

        class ShowRecorder(QObject):
            def eventFilter(self, widget, event):
                if event.type() == QEvent.Type.Show and isinstance(widget, QWidget) and widget.isWindow():
                    shown.append(widget)
                return False

        recorder = ShowRecorder()
        app.installEventFilter(recorder)
        window = None
        try:
            session = {
                "vai_tro": Roles.NHAN_VIEN.value,
                "unread_notifications": 3,
                "user": staff_profile,
            }
            window = create_main_window(session_info=session, socket_client=TestSocket(), phone_mode=True)
            self.assertEqual(window.page_keys()[3], "2.6_monitor")
            window.logout_requested.connect(lambda: logouts.append(True))
            window.show()
            window.load_initial_data()
            self.assertEqual(shown, [window])
            self.assertEqual(requests, [Actions.PING])
            self.assertEqual(window.page_keys()[0], "2.2_gate_in")
            self.assertFalse(window.phone_mode)
            self.assertEqual(window.sidebar.objectName(), "Sidebar")
            self.assertGreater(window.width(), window.height())
            self.assertIs(window.stack.currentWidget(), window.get_page("2.2_gate_in"))
            self.assertEqual(window.lbl_topbar_title.text(), "Kiểm soát xe vào")
            for button in window._nav_buttons.values():
                self.assertNotRegex(button.text(), r"2\.[1-7]")
            for control in (window.role_badge, window.lbl_socket_dot, window.lbl_socket_status, window.btn_bell):
                self.assertTrue(control.isHidden())
            sidebar_layout = window.sidebar.layout()
            self.assertIs(sidebar_layout.itemAt(sidebar_layout.count() - 1).widget(), window.btn_logout)
            self.assertFalse(window._group_labels)
            self.assertIsNone(window.lbl_sidebar_user)

            window.toggle_sidebar()
            QApplication.processEvents()
            collapse_center = window.btn_collapse.mapTo(window.sidebar, window.btn_collapse.rect().center())
            self.assertEqual(collapse_center.x(), window.sidebar.rect().center().x())
            gate_button = window._nav_buttons["2.2_gate_in"]
            self.assertEqual(gate_button.text(), "")
            self.assertFalse(gate_button.icon().isNull())
            self.assertEqual(gate_button.accessibleName(), "Kiểm soát xe vào")
            exit_button = window._nav_buttons["2.3_gate_out"]
            self.assertEqual(exit_button.text(), "")
            self.assertFalse(exit_button.icon().isNull())
            self.assertEqual(exit_button.accessibleName(), "Kiểm soát xe ra")
            monitor_button = window._nav_buttons["2.6_monitor"]
            self.assertEqual(monitor_button.text(), "")
            self.assertFalse(monitor_button.icon().isNull())
            self.assertEqual(monitor_button.accessibleName(), "Giám sát bãi xe")
            self.assertFalse(window.btn_logout.icon().isNull())
            window.toggle_sidebar()
            self.assertEqual(window.btn_logout.text(), "Đăng xuất")

            profile = window.get_page("2.1_profile")
            self.assertEqual(profile.lbl_username.text(), "nhanvien_demo")
            self.assertFalse(hasattr(profile, "btn_logout"))
            self.assertFalse(hasattr(profile, "btn_refresh"))
            self.assertEqual(profile._profile_name.text(), staff_profile["ho_ten"])
            self.assertEqual(profile.lbl_unit.text(), "NV001")
            self.assertEqual(profile._staff_position.text(), "Nhân viên bãi xe")
            self.assertEqual(profile.badge_status.text(), "Hoạt động")
            self.assertEqual(profile.txt_email.text(), staff_profile["email"])
            self.assertEqual(profile.txt_cccd.text(), staff_profile["so_cccd"])
            window.select_page("2.4_shift_revenue")
            window.select_page("2.1_profile")
            self.assertEqual(window.lbl_topbar_title.text(), "Thông tin cá nhân")
            self.assertFalse(window._nav_buttons["2.1_profile"].icon().isNull())
            QApplication.processEvents()
            self.assertEqual(profile.profile_card.title_label.text(), "")
            self.assertEqual(profile.profile_card.height(), profile.pw_card.height())
            for widget in (profile._profile_name, profile.lbl_username, profile.txt_phone, profile.btn_change_pw):
                self.assertEqual(widget.font().family(), "Times New Roman")
            window.select_page("2.4_shift_revenue")
            window._nav_buttons["2.7_notify"].click()
            self.assertEqual(requests, [
                Actions.PING, Actions.SHIFT_GET_REVENUE, Actions.SHIFT_LIST_SCHEDULE, Actions.NOTIFY_MY_INBOX,
            ])
            self.assertEqual(window.lbl_topbar_title.text(), "Thông báo")
            inbox = window.get_page("2.7_notify")
            self.assertIsInstance(inbox, ResidentNotifyView)
            self.assertFalse(window._nav_buttons["2.7_notify"].icon().isNull())
            self.assertEqual(inbox.tbl_inbox.font().family(), "Times New Roman")
            self.assertEqual(inbox.cbo_status.font().family(), "Times New Roman")
            self.assertEqual(inbox.tbl_inbox.columnCount(), 3)
            self.assertEqual(inbox_requests, [{"auto_ack": False}])
            self.assertEqual(read_notices, [])
            inbox.cbo_status.setCurrentIndex(1)
            self.assertEqual(inbox.tbl_inbox.rowCount(), 1)
            with patch.object(QDialog, "exec", return_value=0):
                inbox.tbl_inbox.cellClicked.emit(0, 0)
            self.assertEqual(read_notices, [7])
            self.assertEqual(inbox.tbl_inbox.rowCount(), 0)
            self.assertEqual(window._unread_count, 0)

            window.select_page("2.1_profile")
            profile.txt_phone.setText("0900000321")
            profile.txt_dia_chi.setText("Địa chỉ thử nghiệm")
            profile.btn_save_profile.click()
            self.assertEqual(profile_updates, [{"so_dien_thoai": "0900000321", "dia_chi": "Địa chỉ thử nghiệm"}])
            self.assertEqual(profile._profile["so_dien_thoai"], "0900000321")
            window.btn_logout.click()
            self.assertEqual(requests.count(Actions.AUTH_LOGOUT), 1)
            self.assertEqual(logouts, [True])
        finally:
            app.removeEventFilter(recorder)
            if window is not None:
                window.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
