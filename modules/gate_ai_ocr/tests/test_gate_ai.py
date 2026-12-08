"""Bộ kiểm thử tự động toàn phần cho Thành viên 5 (Ny — feat/gate-ai-ocr).

Kiểm thử đầy đủ:
- Chuẩn hóa biển số & Hybrid AI Recognizer (Gemini Vision + YOLO/EasyOCR fallback) + CameraWorker
- Workflow 03 (2.2.1–2.2.3.2): Cổng vào Ticketless Cư dân / Vãng lai & Anti-Passback
- Workflow 04 (2.3.1–2.3.3): Cổng ra đối chiếu ảnh Vào/Ra, tính phí vãng lai & thanh toán Tiền mặt / QR
- Màn hình 2.4: Quản lý ca trực, thống kê doanh thu ca & chốt ca
- Màn hình 2.5 (2.5.1–2.5.3): Tra cứu phương tiện nhân viên & lịch sử ảnh cổng vào/ra
- RBAC (chỉ Nhân viên/Quản lý; chặn Cư dân & Admin mutation) + Offscreen UI & MainWindow
"""

import base64
import json
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timedelta
import os
from pathlib import Path
import sys
import tempfile
import unittest
from typing import Any, Dict, List, Optional, Sequence
from unittest.mock import MagicMock, patch

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from PySide6.QtCore import QBuffer, QDate, QIODevice, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QHeaderView, QLabel, QLineEdit, QSplitter

from modules.gate_ai_ocr.client.ai.camera_worker import CameraWorker, encode_bgr_to_base64
from modules.gate_ai_ocr.client.ai.plate_recognizer import PlateRecognizer, post_process_plate_text
from client.composition import create_main_window
from modules.gate_ai_ocr.client.views.gate_in_view import GateInView
from modules.gate_ai_ocr.client.views.gate_out_view import GateOutView
from modules.gate_ai_ocr.client.views.shift_revenue_view import ShiftRevenueView
from modules.gate_ai_ocr.client.views.staff_lookup_view import StaffLookupView
from modules.auth_infra_billing.client.views.staff_schedule_dialog import StaffScheduleDialog
from modules.monitoring_notify_stats.client.theme.components import ToastNotification
from modules.monitoring_notify_stats.client.theme.tokens import Colors
from modules.core_network.server.services.file_logger import FileLogger
from modules.core_network.server.network.router import Router
from modules.core_network.server.models.session_manager import ClientSession
from modules.core_network.server.models.state_store import StateStore
from modules.gate_ai_ocr.server.models.gate import GateModel
from modules.gate_ai_ocr.server.controllers.gate import register_gate_routes
from modules.core_network.shared.constants import Roles, SlotStatus, VehicleTypes
from modules.core_network.shared.protocol import Actions
from modules.auth_infra_billing.database.staff_schedule import work_now
from server.config import DEFAULT_CONFIG


def _make_sample_png_base64() -> str:
    img = QImage(160, 100, QImage.Format.Format_RGB32)
    img.fill(0xFF0D9488)
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return base64.b64encode(bytes(buf.data())).decode("ascii")


class _NyFakeTx:
    def __init__(self, db: "_NyFakeDB") -> None:
        self.db = db

    def fetch_one(self, sql: str, params: Sequence[Any] = ()) -> Optional[Dict[str, Any]]:
        return self.db.fetch_one(sql, params)

    def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> List[Dict[str, Any]]:
        return self.db.fetch_all(sql, params)

    def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        return self.db.execute(sql, params)


class _NyFakeDB:
    """In-memory DB mô phỏng chính xác schema 18 bảng cho luồng Cổng Vào/Ra & Báo cáo ca."""

    def __init__(self) -> None:
        self.shift_exits = {}
        self.can_ho: List[Dict[str, Any]] = [
            {"ma_can_ho": "A1-01", "toa_nha": "A", "so_tang": 1},
        ]
        self.cu_dan: List[Dict[str, Any]] = [
            {
                "ma_cu_dan": 1,
                "ma_tai_khoan": 4,
                "ma_can_ho": "A1-01",
                "ho_ten": "Lê Minh Cư Dân",
                "so_dien_thoai": "0909200101",
            },
        ]
        self.nhan_vien: List[Dict[str, Any]] = [
            {
                "ma_nhan_vien": 2,
                "ma_tai_khoan": 3,
                "ma_nhan_vien_code": "NV001",
                "ho_ten": "Trần Bảo Vệ",
                "chuc_vu": "nhan_vien_bai_xe",
            },
        ]
        self.khu_vuc: List[Dict[str, Any]] = [
            {
                "ma_khu_vuc": "KHU_A",
                "ten_khu_vuc": "Khu A - Xe máy chung cư",
                "ma_loai_xe": "XE_MAY",
                "tong_so_cho": 120,
                "so_xe_dang_gui": 0,
                "trang_thai_khu_vuc": "hoat_dong",
            },
            {
                "ma_khu_vuc": "HAM_B1",
                "ten_khu_vuc": "Hầm B1 - Ô tô Cư dân",
                "ma_loai_xe": "O_TO",
                "tong_so_cho": 12,
                "so_xe_dang_gui": 0,
                "trang_thai_khu_vuc": "hoat_dong",
            },
            {
                "ma_khu_vuc": "KHU_C",
                "ten_khu_vuc": "Khu C - Ô tô Vãng lai/Đầu bãi",
                "ma_loai_xe": "O_TO",
                "tong_so_cho": 8,
                "so_xe_dang_gui": 0,
                "trang_thai_khu_vuc": "hoat_dong",
            },
        ]
        self.vi_tri_do: List[Dict[str, Any]] = [
            {
                "ma_vi_tri": "B1-01",
                "ma_khu_vuc": "HAM_B1",
                "ten_vi_tri": "Ô B1-01",
                "nhom_vi_tri": "vi_tri_dau_bai",
                "trang_thai_vi_tri": "da_phan_cho",
                "thoi_gian_cap_nhat": datetime.now(),
            },
            {
                "ma_vi_tri": "B1-02",
                "ma_khu_vuc": "HAM_B1",
                "ten_vi_tri": "Ô B1-02",
                "nhom_vi_tri": "vi_tri_thuong",
                "trang_thai_vi_tri": "trong",
                "thoi_gian_cap_nhat": datetime.now(),
            },
            {
                "ma_vi_tri": "C-01",
                "ma_khu_vuc": "KHU_C",
                "ten_vi_tri": "Ô C-01",
                "nhom_vi_tri": "vi_tri_vang_lai",
                "trang_thai_vi_tri": "trong",
                "thoi_gian_cap_nhat": datetime.now(),
            },
        ]
        self.phuong_tien: List[Dict[str, Any]] = [
            {
                "ma_phuong_tien": 1,
                "ma_cu_dan": 1,
                "ma_loai_xe": "O_TO",
                "bien_so_xe": "51H-888.99",
                "ten_hang_dong_xe": "Toyota Camry 2.5Q",
                "mau_xe": "Đen",
                "trang_thai_xe": "dang_hoat_dong",
            },
            {
                "ma_phuong_tien": 2,
                "ma_cu_dan": 1,
                "ma_loai_xe": "XE_MAY",
                "bien_so_xe": "59A1-123.45",
                "ten_hang_dong_xe": "Honda SH 150i",
                "mau_xe": "Trắng",
                "trang_thai_xe": "dang_hoat_dong",
            },
        ]
        self.quan_ly_phuong_tien_ra_vao: List[Dict[str, Any]] = [
            {
                "ma_quan_ly_xe": 1,
                "ma_phuong_tien": 1,
                "ma_vi_tri_co_dinh": "B1-01",
                "ma_khu_vuc_phan_cong": "HAM_B1",
                "thoi_gian_vao": None,
                "thoi_gian_ra": None,
                "dang_trong_bai": False,
            },
            {
                "ma_quan_ly_xe": 2,
                "ma_phuong_tien": 2,
                "ma_vi_tri_co_dinh": None,
                "ma_khu_vuc_phan_cong": "KHU_A",
                "thoi_gian_vao": None,
                "thoi_gian_ra": None,
                "dang_trong_bai": False,
            },
        ]
        self.bang_gia: List[Dict[str, Any]] = [
            {
                "ma_bang_gia": 1,
                "ma_loai_xe": "O_TO",
                "nhom_ap_dung": "khach_vang_lai",
                "don_vi_tinh": "gio",
                "muc_phi": 25000.0,
                "thoi_gian_bat_dau": datetime(2026, 1, 1),
                "trang_thai_gia": "dang_ap_dung",
            },
            {
                "ma_bang_gia": 2,
                "ma_loai_xe": "XE_MAY",
                "nhom_ap_dung": "khach_vang_lai",
                "don_vi_tinh": "luot",
                "muc_phi": 5000.0,
                "thoi_gian_bat_dau": datetime(2026, 1, 1),
                "trang_thai_gia": "dang_ap_dung",
            },
        ]
        self.bao_cao_luot_va_thu_phi: List[Dict[str, Any]] = []
        self._report_seq = 1

    @contextmanager
    def transaction(self):
        yield _NyFakeTx(self)

    def _zone(self, code: Optional[str]) -> Optional[Dict[str, Any]]:
        return next((z for z in self.khu_vuc if z["ma_khu_vuc"] == code), None)

    def _slot(self, code: Optional[str]) -> Optional[Dict[str, Any]]:
        return next((s for s in self.vi_tri_do if s["ma_vi_tri"] == code), None)

    def _ql(self, ma_pt: int) -> Optional[Dict[str, Any]]:
        return next((q for q in self.quan_ly_phuong_tien_ra_vao if q["ma_phuong_tien"] == ma_pt), None)

    def _cd(self, ma_cd: int) -> Optional[Dict[str, Any]]:
        return next((c for c in self.cu_dan if c["ma_cu_dan"] == ma_cd), None)

    def _ch(self, ma_ch: str) -> Optional[Dict[str, Any]]:
        return next((c for c in self.can_ho if c["ma_can_ho"] == ma_ch), None)

    def fetch_one(self, sql: str, params: Sequence[Any] = ()) -> Optional[Dict[str, Any]]:
        rows = self.fetch_all(sql, params)
        return rows[0] if rows else None

    def fetch_all(self, sql: str, params: Sequence[Any] = ()) -> List[Dict[str, Any]]:
        q = " ".join(sql.split())

        if "FROM giao_dich_ra_theo_ca" in q:
            shift_id, staff_id = params
            return [row for row in self.shift_exits.values()
                    if (row["ma_ca_lam_viec"], row["ma_nhan_vien"]) == (shift_id, staff_id)]

        if "FROM nhan_vien WHERE ma_nhan_vien" in q:
            sid = int(params[0])
            return [dict(n) for n in self.nhan_vien if n["ma_nhan_vien"] == sid]

        if "FROM nhan_vien WHERE ma_tai_khoan" in q:
            aid = int(params[0])
            return [dict(n) for n in self.nhan_vien if n["ma_tai_khoan"] == aid]

        if "FROM quan_ly_phuong_tien_ra_vao ql" in q and "ql.dang_trong_bai = TRUE" in q:
            plate = str(params[0])
            out: List[Dict[str, Any]] = []
            for pt in self.phuong_tien:
                if pt["bien_so_xe"] != plate:
                    continue
                ql = self._ql(pt["ma_phuong_tien"])
                if not ql or not ql["dang_trong_bai"]:
                    continue
                cd = self._cd(pt["ma_cu_dan"]) or {}
                vt = self._slot(ql.get("ma_vi_tri_co_dinh")) or {}
                kv_code = ql.get("ma_khu_vuc_phan_cong") or vt.get("ma_khu_vuc")
                kv = self._zone(kv_code) or {}
                out.append(
                    {
                        "bien_so_xe": pt["bien_so_xe"],
                        "ma_phuong_tien": pt["ma_phuong_tien"],
                        "ma_loai_xe": pt["ma_loai_xe"],
                        "ten_hang_dong_xe": pt["ten_hang_dong_xe"],
                        "mau_xe": pt["mau_xe"],
                        "ho_ten": cd.get("ho_ten"),
                        "so_dien_thoai": cd.get("so_dien_thoai"),
                        "ma_can_ho": cd.get("ma_can_ho"),
                        "ma_vi_tri_co_dinh": ql.get("ma_vi_tri_co_dinh"),
                        "ma_khu_vuc_phan_cong": ql.get("ma_khu_vuc_phan_cong"),
                        "thoi_gian_vao": ql.get("thoi_gian_vao"),
                        "ten_vi_tri_co_dinh": vt.get("ten_vi_tri"),
                        "ma_khu_vuc_vi_tri": vt.get("ma_khu_vuc"),
                        "ten_khu_vuc": kv.get("ten_khu_vuc"),
                        "vi_tri": ql.get("ma_vi_tri_co_dinh") or ql.get("ma_khu_vuc_phan_cong"),
                    }
                )
            return out

        if "FROM phuong_tien pt" in q and "WHERE pt.bien_so_xe = %s" in q:
            plate, vstatus = str(params[0]), str(params[1])
            out = []
            for pt in self.phuong_tien:
                if pt["bien_so_xe"] != plate or pt["trang_thai_xe"] != vstatus:
                    continue
                cd = self._cd(pt["ma_cu_dan"]) or {}
                ch = self._ch(str(cd.get("ma_can_ho") or "")) or {}
                ql = self._ql(pt["ma_phuong_tien"]) or {}
                vt = self._slot(ql.get("ma_vi_tri_co_dinh")) or {}
                kv_code = ql.get("ma_khu_vuc_phan_cong") or vt.get("ma_khu_vuc")
                kv = self._zone(kv_code) or {}
                out.append(
                    {
                        **pt,
                        "anh_xe": (pt.get("ho_so_xe") or {}).get("anh_xe"),
                        "ho_ten": cd.get("ho_ten"),
                        "so_dien_thoai": cd.get("so_dien_thoai"),
                        "ma_can_ho": cd.get("ma_can_ho"),
                        "toa_nha": ch.get("toa_nha"),
                        "so_tang": ch.get("so_tang"),
                        "ma_quan_ly_xe": ql.get("ma_quan_ly_xe"),
                        "ma_vi_tri_co_dinh": ql.get("ma_vi_tri_co_dinh"),
                        "ma_khu_vuc_phan_cong": ql.get("ma_khu_vuc_phan_cong"),
                        "ten_vi_tri_co_dinh": vt.get("ten_vi_tri"),
                        "ma_khu_vuc_vi_tri": vt.get("ma_khu_vuc"),
                        "ten_khu_vuc": kv.get("ten_khu_vuc"),
                    }
                )
            return out

        if "FROM phuong_tien pt" in q and "WHERE pt.trang_thai_xe = %s" in q:
            vstatus = str(params[0])
            out = []
            for pt in self.phuong_tien:
                if pt["trang_thai_xe"] != vstatus:
                    continue
                cd = self._cd(pt["ma_cu_dan"]) or {}
                ql = self._ql(pt["ma_phuong_tien"]) or {}
                vt = self._slot(ql.get("ma_vi_tri_co_dinh")) or {}
                kv_code = ql.get("ma_khu_vuc_phan_cong") or vt.get("ma_khu_vuc")
                kv = self._zone(kv_code) or {}
                out.append(
                    {
                        **pt,
                        "ho_ten": cd.get("ho_ten"),
                        "so_dien_thoai": cd.get("so_dien_thoai"),
                        "ma_can_ho": cd.get("ma_can_ho"),
                        "dang_trong_bai": ql.get("dang_trong_bai", False),
                        "thoi_gian_vao": ql.get("thoi_gian_vao"),
                        "thoi_gian_ra": ql.get("thoi_gian_ra"),
                        "ma_vi_tri_co_dinh": ql.get("ma_vi_tri_co_dinh"),
                        "ma_khu_vuc_phan_cong": ql.get("ma_khu_vuc_phan_cong"),
                        "ten_vi_tri_co_dinh": vt.get("ten_vi_tri"),
                        "ma_khu_vuc_vi_tri": vt.get("ma_khu_vuc"),
                        "ten_khu_vuc": kv.get("ten_khu_vuc"),
                    }
                )
            return out

        if "FROM vi_tri_do vt" in q and "WHERE vt.ma_vi_tri = %s" in q:
            vt = self._slot(str(params[0]))
            if not vt:
                return []
            kv = self._zone(vt["ma_khu_vuc"]) or {}
            return [{**vt, **kv, "ma_vi_tri": vt["ma_vi_tri"], "ma_khu_vuc": vt["ma_khu_vuc"]}]

        if "FROM vi_tri_do vt" in q:
            vtype, zstatus, sstatus = str(params[0]), str(params[1]), str(params[2])
            out = []
            for vt in self.vi_tri_do:
                kv = self._zone(vt["ma_khu_vuc"])
                if not kv:
                    continue
                if (
                    kv["ma_loai_xe"] == vtype
                    and kv["trang_thai_khu_vuc"] == zstatus
                    and vt["trang_thai_vi_tri"] == sstatus
                    and (kv["tong_so_cho"] - kv["so_xe_dang_gui"]) > 0
                ):
                    out.append({**vt, "ten_khu_vuc": kv["ten_khu_vuc"], "ma_loai_xe": kv["ma_loai_xe"], "trang_thai_khu_vuc": kv["trang_thai_khu_vuc"], "tong_so_cho": kv["tong_so_cho"], "so_xe_dang_gui": kv["so_xe_dang_gui"]})
            out.sort(key=lambda x: x["ma_vi_tri"])
            return out

        if "FROM khu_vuc" in q and "WHERE ma_khu_vuc = %s" in q:
            kv = self._zone(str(params[0]))
            return [dict(kv)] if kv else []

        if "FROM khu_vuc" in q and "WHERE ma_loai_xe = %s" in q:
            vtype, zstatus = str(params[0]), str(params[1])
            return [
                {**z, "so_cho_trong": max(0, z["tong_so_cho"] - z["so_xe_dang_gui"])}
                for z in self.khu_vuc
                if z["ma_loai_xe"] == vtype and z["trang_thai_khu_vuc"] == zstatus and (z["tong_so_cho"] - z["so_xe_dang_gui"]) > 0
            ]

        if "FROM bang_gia" in q:
            vtype, nhom, st = str(params[0]), str(params[1]), str(params[2])
            return [
                dict(b)
                for b in self.bang_gia
                if b["ma_loai_xe"] == vtype and b["nhom_ap_dung"] == nhom and b["trang_thai_gia"] == st
            ]

        if "SELECT ma_bao_cao FROM bao_cao_luot_va_thu_phi" in q:
            sid, kv, day_val, ca = int(params[0]), str(params[1]), str(params[2]), str(params[3])
            return [
                dict(r)
                for r in self.bao_cao_luot_va_thu_phi
                if r["ma_nhan_vien"] == sid
                and r["ma_khu_vuc"] == kv
                and str(r["ngay_ghi_nhan"]) == day_val
                and r["ca_lam_viec"] == ca
            ]

        if "FROM bao_cao_luot_va_thu_phi" in q:
            sid, day_val, ca = int(params[0]), str(params[1]), str(params[2])
            return [
                dict(r)
                for r in self.bao_cao_luot_va_thu_phi
                if r["ma_nhan_vien"] == sid
                and str(r["ngay_ghi_nhan"]) == day_val
                and r["ca_lam_viec"] == ca
            ]

        return []

    def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        q = " ".join(sql.split())

        if q.startswith("INSERT INTO giao_dich_ra_theo_ca"):
            stay, shift, staff, _, amount, details = params
            if stay in self.shift_exits:
                return 0
            self.shift_exits[stay] = {
                "ma_luot_gui": stay, "ma_ca_lam_viec": shift, "ma_nhan_vien": staff,
                "tien_thu": amount, "chi_tiet": json.loads(details),
            }
            return 1

        if q.startswith("UPDATE quan_ly_phuong_tien_ra_vao SET dang_trong_bai = TRUE"):
            dt, ma_pt = params[0], int(params[1])
            ql = self._ql(ma_pt)
            if ql:
                ql["dang_trong_bai"] = True
                ql["thoi_gian_vao"] = dt
                return 1
            return 0

        if q.startswith("UPDATE quan_ly_phuong_tien_ra_vao SET dang_trong_bai = FALSE"):
            dt, ma_pt = params[0], int(params[1])
            ql = self._ql(ma_pt)
            if ql:
                ql["dang_trong_bai"] = False
                ql["thoi_gian_ra"] = dt
                return 1
            return 0

        if q.startswith("UPDATE vi_tri_do"):
            if len(params) == 4:
                new_st, dt, code, expected_st = params
                vt = self._slot(str(code))
                if vt and vt["trang_thai_vi_tri"] == expected_st:
                    vt["trang_thai_vi_tri"] = new_st
                    vt["thoi_gian_cap_nhat"] = dt
                    return 1
                return 0
            new_st, dt, code = params
            vt = self._slot(str(code))
            if vt:
                vt["trang_thai_vi_tri"] = new_st
                vt["thoi_gian_cap_nhat"] = dt
                return 1
            return 0

        if q.startswith("UPDATE khu_vuc SET so_xe_dang_gui = LEAST"):
            kv = self._zone(str(params[0]))
            if kv and kv["trang_thai_khu_vuc"] == params[1]:
                kv["so_xe_dang_gui"] = min(kv["tong_so_cho"], kv["so_xe_dang_gui"] + 1)
                return 1
            return 0

        if q.startswith("UPDATE khu_vuc SET so_xe_dang_gui = so_xe_dang_gui + 1"):
            kv = self._zone(str(params[0]))
            if kv and kv["so_xe_dang_gui"] < kv["tong_so_cho"] and kv["trang_thai_khu_vuc"] == params[1]:
                kv["so_xe_dang_gui"] += 1
                return 1
            return 0

        if q.startswith("UPDATE khu_vuc SET so_xe_dang_gui = GREATEST"):
            kv = self._zone(str(params[0]))
            if kv:
                kv["so_xe_dang_gui"] = max(0, kv["so_xe_dang_gui"] - 1)
                return 1
            return 0

        if q.startswith("UPDATE bao_cao_luot_va_thu_phi"):
            d_oto, d_xm, d_cd, d_tien, ma_bc = params
            for r in self.bao_cao_luot_va_thu_phi:
                if r["ma_bao_cao"] == int(ma_bc):
                    r["so_luot_oto_vang_lai"] += int(d_oto)
                    r["so_luot_xemay_vang_lai"] += int(d_xm)
                    r["so_luot_xe_cu_dan"] += int(d_cd)
                    r["tong_tien_thu_vang_lai"] += float(d_tien)
                    return 1
            return 0

        if q.startswith("INSERT INTO bao_cao_luot_va_thu_phi"):
            sid, kv, day_val, ca, d_oto, d_xm, d_cd, d_tien = params
            self.bao_cao_luot_va_thu_phi.append(
                {
                    "ma_bao_cao": self._report_seq,
                    "ma_nhan_vien": int(sid),
                    "ma_khu_vuc": str(kv),
                    "ngay_ghi_nhan": str(day_val),
                    "ca_lam_viec": str(ca),
                    "so_luot_oto_vang_lai": int(d_oto),
                    "so_luot_xemay_vang_lai": int(d_xm),
                    "so_luot_xe_cu_dan": int(d_cd),
                    "tong_tien_thu_vang_lai": float(d_tien),
                }
            )
            self._report_seq += 1
            return 1

        return 0


class GateAITestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.logger = FileLogger(self.tmp_dir / "logs")
        self.state_store = StateStore(self.tmp_dir / "active_vang_lai.json")
        self.db = _NyFakeDB()
        self.router = Router(file_logger=self.logger)
        self.handler = register_gate_routes(
            self.router,
            file_logger=self.logger,
            state_store=self.state_store,
            db_provider=self.db,
            gates_in_dir=self.tmp_dir / "gates_in",
            gates_out_dir=self.tmp_dir / "gates_out",
            shift_state_file=self.tmp_dir / "shift_sessions.json",
            vehicle_photos_dir=self.tmp_dir / "uploads",
        )
        self.staff_session = self._make_session(3, "nhanvien01", Roles.NHAN_VIEN.value, ma_nhan_vien=2)
        self.staff_session.ma_lich_ca = 70
        now = work_now()
        schedule = patch("modules.gate_ai_ocr.server.models.gate.staff_schedule.get_shift", return_value={
            "ma_lich_ca": 70, "gio_bat_dau": now - timedelta(minutes=5),
            "gio_ket_thuc": now + timedelta(hours=2), "bat_dau_thuc_te": now,
        })
        schedule.start()
        self.addCleanup(schedule.stop)
        self.resident_session = self._make_session(4, "cudan_a101", Roles.CU_DAN.value, ma_cu_dan=1)
        self.admin_session = self._make_session(1, "admin01", Roles.ADMIN.value)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    @staticmethod
    def _make_session(
        ma_tk: int,
        username: str,
        role: str,
        ma_nhan_vien: Optional[int] = None,
        ma_cu_dan: Optional[int] = None,
    ) -> ClientSession:
        return ClientSession(
            session_id=f"sess-{username}",
            sock=MagicMock(),
            ip_address="127.0.0.1",
            port=5000,
            ma_tai_khoan=ma_tk,
            ten_dang_nhap=username,
            vai_tro=role,
            ho_ten=username,
            ma_nhan_vien=ma_nhan_vien,
            ma_cu_dan=ma_cu_dan,
        )

    def _dispatch(self, session: ClientSession, action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self.router.dispatch(session, action, payload, request_id="req-test")

    def test_01_ocr_post_process_and_hybrid_recognizer(self) -> None:
        self.assertEqual(post_process_plate_text("51H88899"), ("51H-888.99", VehicleTypes.O_TO.value))
        self.assertEqual(post_process_plate_text("59A112345"), ("59A1-123.45", VehicleTypes.XE_MAY.value))
        self.assertEqual(post_process_plate_text("5I812345"), ("51B-123.45", VehicleTypes.O_TO.value))
        self.assertEqual(post_process_plate_text("3O099988"), ("30D-999.88", VehicleTypes.O_TO.value))

        frame = np.zeros((180, 320, 3), dtype=np.uint8)
        cam = CameraWorker()
        cam.set_mock_frame(frame)
        snap = cam.capture_snapshot()
        self.assertIsNotNone(snap)
        self.assertGreater(len(encode_bgr_to_base64(snap)), 20)

        # Kiểm tra Hybrid fallback: Gemini trả None -> tự động chuyển sang YOLO+EasyOCR
        rec = PlateRecognizer(api_key="")
        rec.recognize_with_yolo_easyocr = lambda _f: {  # type: ignore[method-assign]
            "success": True,
            "bien_so": "51H-888.99",
            "loai_xe": VehicleTypes.O_TO.value,
            "confidence": 0.92,
            "engine_used": "YOLO + EasyOCR (Offline)",
            "crop_bgr": frame[20:100, 40:200],
            "raw_text": "51H88899",
        }
        out = rec.recognize_frame(frame)
        self.assertTrue(out["success"])
        self.assertEqual(out["bien_so"], "51H-888.99")
        self.assertFalse(out["plate_crop_qimage"].isNull())

    def test_02_workflow03_04_resident_entry_antipassback_and_exit(self) -> None:
        sample_b64 = _make_sample_png_base64()

        # 1. Check xe cư dân cổng vào (2.2.1 - 2.2.2)
        upload_dir = self.tmp_dir / "uploads"
        upload_dir.mkdir()
        photo = upload_dir / "xe_demo.png"
        photo.write_bytes(base64.b64decode(sample_b64))
        vehicle = self.db.phuong_tien[0]
        vehicle["ho_so_xe"] = {"anh_xe": "uploads/xe_demo.png", "anh_cavet_bo_sung": ["cavet.png"]}
        vehicle["duong_dan_cavet"] = "cavet.png"
        gate_config = replace(DEFAULT_CONFIG, base_dir=self.tmp_dir)
        with patch("modules.gate_ai_ocr.server.models.gate.DEFAULT_CONFIG", gate_config):
            chk = self._dispatch(self.staff_session, Actions.GATE_IN_CHECK, {"bien_so": "51H88899"})
        self.assertTrue(chk["ok"], chk.get("error"))
        self.assertEqual(chk["data"]["phan_nhanh"], "cu_dan")
        self.assertEqual(chk["data"]["ma_vi_tri_co_dinh"], "B1-01")
        self.assertEqual(chk["data"]["anh_xe_base64"], sample_b64)
        self.assertEqual(chk["data"]["ten_hang_dong_xe"], vehicle["ten_hang_dong_xe"])
        self.assertEqual(set(chk["data"]["chu_xe"]), {"ho_ten", "ma_can_ho", "toa_nha", "so_dien_thoai"})
        self.assertEqual(chk["data"]["chu_xe"]["ma_can_ho"], self.db.cu_dan[0]["ma_can_ho"])
        for private_field in ("duong_dan_cavet", "ho_so_xe", "ghi_chu"):
            self.assertNotIn(private_field, chk["data"])

        # 2. Xác nhận vào bãi (2.2.3.1)
        ent = self._dispatch(
            self.staff_session,
            Actions.GATE_IN_CONFIRM,
            {"bien_so": "51H-888.99", "loai_khach": "cu_dan", "gate_image_base64": sample_b64},
        )
        self.assertTrue(ent["ok"], ent.get("error"))
        self.assertTrue(self.db.quan_ly_phuong_tien_ra_vao[0]["dang_trong_bai"])
        self.assertEqual(self.db._slot("B1-01")["trang_thai_vi_tri"], SlotStatus.DANG_CO_XE.value)
        self.assertEqual(self.db._zone("HAM_B1")["so_xe_dang_gui"], 1)

        # 3. Anti-Passback: cho cùng biển số vào lần nữa phải bị chặn
        dup = self._dispatch(self.staff_session, Actions.GATE_IN_CHECK, {"bien_so": "51H-888.99"})
        self.assertFalse(dup["ok"])
        self.assertIn("Anti-Passback", dup["error"])

        # 4. Check cổng ra (2.3.1 - 2.3.2): phí = 0 VNĐ và có ảnh lúc vào
        out_chk = self._dispatch(self.staff_session, Actions.GATE_OUT_CHECK, {"bien_so": "51H-888.99"})
        self.assertTrue(out_chk["ok"], out_chk.get("error"))
        self.assertEqual(out_chk["data"]["loai_khach"], "cu_dan")
        self.assertEqual(out_chk["data"]["so_tien_phai_thu"], 0.0)
        self.assertTrue(bool(out_chk["data"]["anh_cong_vao_base64"]))

        # 5. Xác nhận xe cư dân ra bãi (2.3.3)
        out_cfm = self._dispatch(
            self.staff_session,
            Actions.GATE_OUT_CONFIRM,
            {"bien_so": "51H-888.99", "gate_out_image_base64": sample_b64},
        )
        self.assertTrue(out_cfm["ok"], out_cfm.get("error"))
        self.assertFalse(self.db.quan_ly_phuong_tien_ra_vao[0]["dang_trong_bai"])
        self.assertEqual(self.db._slot("B1-01")["trang_thai_vi_tri"], SlotStatus.DA_PHAN_CHO.value)
        self.assertEqual(self.db._zone("HAM_B1")["so_xe_dang_gui"], 0)
        self.assertEqual(self.db.bao_cao_luot_va_thu_phi[0]["so_luot_xe_cu_dan"], 1)

    def test_03_workflow03_04_visitor_ticketless_fee_and_shift_revenue(self) -> None:
        sample_b64 = _make_sample_png_base64()

        # 1. Ô tô vãng lai vào cổng (2.2.2 -> 2.2.3.2)
        chk = self._dispatch(self.staff_session, Actions.GATE_IN_CHECK, {"bien_so": "30A99988", "loai_xe": "O_TO"})
        self.assertTrue(chk["ok"], chk.get("error"))
        self.assertEqual(chk["data"]["phan_nhanh"], "vang_lai")
        self.assertEqual(chk["data"]["suggested_slot"]["ma_vi_tri"], "B1-02")

        ent = self._dispatch(
            self.staff_session,
            Actions.GATE_IN_CONFIRM,
            {"bien_so": "30A-999.88", "ma_loai_xe": "O_TO", "ma_vi_tri": "C-01", "gate_image_base64": sample_b64},
        )
        self.assertTrue(ent["ok"], ent.get("error"))
        self.assertEqual(self.db._slot("C-01")["trang_thai_vi_tri"], SlotStatus.DANG_CO_XE.value)
        self.assertEqual(self.db._zone("KHU_C")["so_xe_dang_gui"], 1)
        self.assertIsNotNone(self.state_store.get_visitor_by_plate("30A-999.88"))

        # Lùi thời gian vào 90 phút để kiểm tra tính phí 2 giờ (2 * 25,000 = 50,000)
        with self.state_store._lock:
            for sess_val in self.state_store._sessions.values():
                if sess_val.get("bien_so_xe") == "30A-999.88":
                    sess_val["thoi_gian_vao"] = (datetime.now() - timedelta(minutes=90)).isoformat(timespec="seconds")
            self.state_store._persist_locked()

        out_chk = self._dispatch(self.staff_session, Actions.GATE_OUT_CHECK, {"bien_so": "30A-999.88"})
        self.assertTrue(out_chk["ok"], out_chk.get("error"))
        self.assertEqual(out_chk["data"]["so_tien_phai_thu"], 50000.0)
        self.assertTrue(bool(out_chk["data"]["qr_image_base64"]))

        out_cfm = self._dispatch(
            self.staff_session,
            Actions.GATE_OUT_CONFIRM,
            {
                "bien_so": "30A-999.88",
                "phuong_thuc_thanh_toan": "chuyen_khoan_qr",
                "gate_out_image_base64": sample_b64,
            },
        )
        self.assertTrue(out_cfm["ok"], out_cfm.get("error"))
        self.assertIsNone(self.state_store.get_visitor_by_plate("30A-999.88"))
        self.assertEqual(self.db._slot("C-01")["trang_thai_vi_tri"], SlotStatus.TRONG.value)
        self.assertEqual(self.db._zone("KHU_C")["so_xe_dang_gui"], 0)

        # 2. Thêm 1 lượt xe máy vãng lai thanh toán tiền mặt (5,000)
        ent_xm = self._dispatch(
            self.staff_session,
            Actions.GATE_IN_CONFIRM,
            {"bien_so": "59P1-456.78", "ma_loai_xe": "XE_MAY"},
        )
        self.assertTrue(ent_xm["ok"], ent_xm.get("error"))
        with patch.object(self.logger, "log_parking_history", side_effect=OSError("Không ghi được nhật ký")):
            out_xm = self._dispatch(
                self.staff_session,
                Actions.GATE_OUT_CONFIRM,
                {"bien_so": "59P1-456.78", "phuong_thuc_thanh_toan": "tien_mat"},
            )
        self.assertTrue(out_xm["ok"], out_xm.get("error"))
        self.assertFalse(self.logger.query_logs("parking_history", filters={
            "ma_luot_gui": out_xm["data"]["exit"]["ma_luot_gui"], "trang_thai": "da_ra_bai",
        }))

        # 3. Kiểm tra doanh thu ca (2.4) & chốt ca
        rev = self._dispatch(self.staff_session, Actions.SHIFT_GET_REVENUE, {})
        self.assertTrue(rev["ok"], rev.get("error"))
        kpi = rev["data"]["kpi"]
        self.assertEqual(kpi["tong_doanh_thu"], 55000.0)
        self.assertEqual(kpi["doanh_thu_qr"], 50000.0)
        self.assertEqual(kpi["doanh_thu_tien_mat"], 5000.0)
        self.assertEqual(kpi["so_luot_thu_phi"], 2)

        closed = self._dispatch(self.staff_session, Actions.SHIFT_CLOSE, {"ghi_chu": "Bàn giao đủ"})
        self.assertTrue(closed["ok"], closed.get("error"))
        self.assertEqual(closed["data"]["closed_shift"]["trang_thai_ca"], "da_dong")
        self.assertEqual(closed["data"]["closed_shift"]["tong_doanh_thu_chot_ca"], 55000.0)

    def test_04_staff_lookup_and_rbac_permissions(self) -> None:
        sample_b64 = _make_sample_png_base64()
        self._dispatch(
            self.staff_session,
            Actions.GATE_IN_CONFIRM,
            {"bien_so": "51H-888.99", "gate_image_base64": sample_b64},
        )

        # 2.5.1 - 2.5.3 Tra cứu tìm thấy xe cư dân đang trong bãi kèm ảnh cổng vào
        res = self._dispatch(
            self.staff_session,
            Actions.GATE_LOOKUP_VEHICLE,
            {"search_plate": "88899", "trang_thai_filter": "dang_do_trong_bai"},
        )
        self.assertTrue(res["ok"], res.get("error"))
        self.assertEqual(res["data"]["total"], 1)
        item = res["data"]["items"][0]
        self.assertEqual(item["bien_so_xe"], "51H-888.99")
        self.assertTrue(item["dang_trong_bai"])
        self.assertTrue(bool(item["history"][0]["anh_vao_base64"]))

        self.logger.log_parking_history("OLDER-EXIT", "vang_lai", "30A-530.11", "O_TO", ma_khu_vuc="OTO_A",
                                        thoi_gian_vao="2025-11-03T08:00:00", thoi_gian_ra="2025-11-03T09:00:00",
                                        timestamp="2025-11-03T09:00:00", tien_thu=25000, trang_thai="da_ra_bai")
        for i in range(501):
            self.logger.log_parking_history(f"NOISE-{i}", "vang_lai", "30A-530.12", "O_TO",
                                            timestamp="2025-11-04T09:00:00")
        archive = self._dispatch(self.staff_session, Actions.GATE_LOOKUP_VEHICLE,
                                 {"search_plate": "30A53011", "trang_thai_filter": "ngoai_bai"})
        self.assertTrue(archive["ok"])
        older, = archive["data"]["items"]
        self.assertEqual(older["history"][0]["ma_luot_gui"], "OLDER-EXIT")
        self.logger.log_parking_history("ARCHIVED-RESIDENT", "cu_dan", "30A-530.13", "O_TO",
                                        thoi_gian_vao="2025-11-05T08:30:00", thoi_gian_ra="2025-11-05T09:45:00",
                                        timestamp="2025-11-05T09:45:00", trang_thai="da_ra_bai")
        archive = self._dispatch(self.staff_session, Actions.GATE_LOOKUP_VEHICLE,
                                 {"search_plate": "30A53013", "loai_khach_filter": "cu_dan"})
        self.assertTrue(archive["ok"])
        archived_resident, = archive["data"]["items"]
        self.assertEqual(archived_resident["history"][0]["ma_luot_gui"], "ARCHIVED-RESIDENT")

        # RBAC: Cư dân không được gọi nghiệp vụ cổng; Admin không được gọi thao tác ghi
        forb_res = self._dispatch(self.resident_session, Actions.GATE_IN_CHECK, {"bien_so": "51H-888.99"})
        self.assertFalse(forb_res["ok"])
        self.assertEqual(forb_res["error_code"], "FORBIDDEN")

        ro_admin = self._dispatch(
            self.admin_session,
            Actions.GATE_IN_CONFIRM,
            {"bien_so": "30A-999.88"},
        )
        self.assertFalse(ro_admin["ok"])
        self.assertEqual(ro_admin["error_code"], "ADMIN_READ_ONLY")

    def test_shift_metrics_isolate_night_shift_and_freeze_closed_snapshot(self) -> None:
        start = datetime(2026, 12, 31, 18)
        after_midnight = datetime(2027, 1, 1, 3)
        plan = {"ma_lich_ca": 70, "gio_bat_dau": start, "gio_ket_thuc": datetime(2027, 1, 1, 6),
                "bat_dau_thuc_te": start}

        def log_exit(stay, amount, *, shift_id="LICH-70", staff_id=2, guest="vang_lai", kind="O_TO",
                     method="tien_mat", timestamp="2027-01-01T02:15:00"):
            self.logger.log_parking_history(
                stay, guest, "51H-888.99", kind, ma_khu_vuc="OTO_A", tien_thu=amount,
                ma_nhan_vien_ra=staff_id, trang_thai="da_ra_bai", thoi_gian_ra=timestamp, timestamp=timestamp,
                extra={"ma_ca_lam_viec": shift_id, "ca_lam_viec": "ca_chieu", "phuong_thuc_thanh_toan": method},
            )

        self.db.shift_exits["LEDGER-1"] = {
            "ma_luot_gui": "LEDGER-1", "ma_ca_lam_viec": "LICH-70", "ma_nhan_vien": 2, "tien_thu": 25000.25,
            "chi_tiet": {"ma_luot_gui": "LEDGER-1", "thoi_gian_ra": "2026-12-31T20:00:00", "loai_khach": "vang_lai",
                         "ma_loai_xe": "O_TO", "ma_khu_vuc": "OTO_A", "phuong_thuc_thanh_toan": "tien_mat"},
        }
        log_exit("LEDGER-1", 100000)
        log_exit("QR-1", 5000.75, kind="XE_MAY", method="chuyen_khoan_qr")
        log_exit("QR-1", 5000.75, kind="XE_MAY", method="chuyen_khoan_qr")
        log_exit("RESIDENT-1", 0, guest="cu_dan")
        log_exit("RESIDENT-1", 0, guest="cu_dan")
        log_exit("WRONG-STAFF", 99999, staff_id=3)
        log_exit("NO-SHIFT-ID", 99999, shift_id="")
        log_exit("NEXT-SHIFT", 12500, shift_id="LICH-71", timestamp="2027-01-01T09:30:00")
        with patch("modules.gate_ai_ocr.server.models.gate.staff_schedule.get_shift", return_value=plan):
            with patch("modules.gate_ai_ocr.server.models.gate.staff_schedule.work_now", return_value=after_midnight):
                result = self._dispatch(self.staff_session, Actions.SHIFT_GET_REVENUE, {})
                self.assertTrue(result["ok"], result.get("error"))
                expected = {
                    "tong_doanh_thu": 30001.0, "doanh_thu_tien_mat": 25000.25, "doanh_thu_qr": 5000.75,
                    "so_luot_thu_phi": 2, "so_luot_oto_vang_lai": 1, "so_luot_xemay_vang_lai": 1,
                    "so_luot_xe_cu_dan": 1,
                }
                self.assertEqual(result["data"]["kpi"], expected)
                self.assertEqual([r["ma_luot_gui"] for r in result["data"]["transactions"]], ["QR-1", "LEDGER-1"])
                self.assertEqual(result["data"]["zone_reports"][0]["tong_tien_thu_vang_lai"], 30001.0)
                closed = self._dispatch(self.staff_session, Actions.SHIFT_CLOSE, {"ma_ca_lam_viec": "LICH-70"})
                self.assertTrue(closed["ok"], closed.get("error"))
                self.assertEqual(closed["data"]["kpi"], expected)

        log_exit("AFTER-CLOSE", 25000, timestamp="2027-01-01T03:30:00")
        archive = next(item for item in self.handler._load_shift_sessions() if item["ma_ca_lam_viec"] == "LICH-70")
        self.assertEqual(self.handler._collect_shift_metrics(self.db, archive)["kpi"], expected)
        next_shift = {"ma_ca_lam_viec": "LICH-71", "ma_nhan_vien": 2, "ngay_ghi_nhan": "2027-01-01",
                      "gio_ket_thuc_du_kien": "2027-01-01T18:00:00"}
        self.assertEqual(self.handler._collect_shift_metrics(self.db, next_shift)["kpi"]["tong_doanh_thu"], 12500.0)
        legacy_shift = {**next_shift, "ma_ca_lam_viec": "CA-OLD", "ca_lam_viec": "ca_chieu"}
        self.assertEqual(self.handler._collect_shift_metrics(self.db, legacy_shift)["kpi"]["tong_doanh_thu"], 0.0)

    def test_05_offscreen_ui_views_and_mainwindow_staff(self) -> None:
        win = create_main_window({"vai_tro": Roles.NHAN_VIEN.value, "ho_ten": "Trần Bảo Vệ"})
        try:
            gate_in = win.get_page("2.2_gate_in")
            gate_out = win.get_page("2.3_gate_out")
            shift_view = win.get_page("2.4_shift_revenue")
            lookup_view = win.get_page("2.5_lookup")

            self.assertIsInstance(gate_in, GateInView)
            self.assertIsInstance(gate_out, GateOutView)
            self.assertIsInstance(shift_view, ShiftRevenueView)
            self.assertIsInstance(lookup_view, StaffLookupView)
            self.assertFalse(shift_view.btn_close_shift.isEnabled())
            self.assertEqual(shift_view.btn_close_shift.text(), "Kết thúc ca")
            self.assertFalse(hasattr(shift_view, "btn_refresh"))
            self.assertIn("Lịch làm việc", [label.text() for label in shift_view.findChildren(QLabel)])
            win.select_page("2.4_shift_revenue")
            self.assertEqual(win.lbl_topbar_title.text(), "Quản lý ca & doanh thu")
            shift_button = win._nav_buttons["2.4_shift_revenue"]
            self.assertFalse(shift_button.icon().isNull())
            self.assertEqual(shift_button.accessibleName(), "Quản lý ca & doanh thu")
            self.assertEqual(win.page_keys()[2], "2.5_lookup")
            self.assertEqual(gate_in.lbl_branch_title.text(), "CHỜ NHẬN DIỆN BIỂN SỐ")
            self.assertEqual(gate_in.lbl_branch_title.alignment(), Qt.AlignmentFlag.AlignCenter)

            for gate in (gate_in, gate_out):
                self.assertFalse(hasattr(gate, "btn_load_sample"))
                self.assertEqual(gate.btn_toggle_cam.text(), "Bật Camera")
                gate._on_camera_error("Không thể mở camera.")
                self.assertEqual(gate.lbl_video.text(), "Không thể mở camera.")

            gate_in.apply_check_result(
                {
                    "phan_nhanh": "vang_lai",
                    "bien_so_xe": "30A-999.88",
                    "ma_loai_xe": "O_TO",
                    "available_car_slots": [{"ma_vi_tri": "C-01", "ma_khu_vuc": "KHU_C", "ten_khu_vuc": "Khu C"}],
                    "available_moto_zones": [],
                    "ghi_chu": "Khách vãng lai (Ticketless)",
                }
            )
            self.assertTrue(gate_in.btn_open_gate.isEnabled())
            self.assertEqual(gate_in.lbl_branch_title.text(), "Khách vãng lai")
            self.assertEqual(gate_in.lbl_branch_title.alignment(), Qt.AlignmentFlag.AlignCenter)
            self.assertTrue(gate_in.lbl_branch_desc.isHidden())
            self.assertEqual(gate_in.lbl_vis_ticketless.text(), "Định danh trực tiếp bằng biển số")
            gate_in._reset_after_entry()
            self.assertEqual(gate_in.lbl_branch_title.text(), "CHỜ NHẬN DIỆN BIỂN SỐ")
            self.assertEqual(gate_in.lbl_branch_title.alignment(), Qt.AlignmentFlag.AlignCenter)

            gate_out.apply_out_check_data(
                {
                    "loai_khach": "vang_lai",
                    "bien_so_xe": "30A-999.88",
                    "ma_loai_xe": "O_TO",
                    "ten_vi_tri": "C-01",
                    "ten_khu_vuc": "Khu C",
                    "thoi_gian_vao": "2026-11-16T10:00:00",
                    "thoi_gian_ra": "2026-11-16T11:30:00",
                    "thoi_luong_text": "1 giờ 30 phút",
                    "so_tien_phai_thu": 50000,
                    "cong_thuc_text": "2 giờ × 25,000 VNĐ/giờ",
                    "qr_image_base64": GateModel._render_qr_base64("TEST"),
                }
            )
            self.assertTrue(gate_out.btn_confirm_exit.isEnabled())
            self.assertFalse(hasattr(gate_out, "btn_show_qr"))
            self.assertEqual(gate_out.lbl_time_in.text(), "10:00:00 16-11-2026")
            self.assertTrue(gate_out.lbl_owner_info.isHidden())

            gate_out.apply_out_check_data({
                "loai_khach": "cu_dan",
                "bien_so_xe": "51H-888.99",
                "chu_xe": {"ho_ten": "Cư dân thử nghiệm", "ma_can_ho": "A1-01"},
                "so_tien_phai_thu": 0,
            })
            self.assertFalse(gate_out.lbl_owner_info.isHidden())
            self.assertTrue(gate_out.pay_box.isHidden())
            self.assertEqual(gate_out.btn_confirm_exit.text(), "MỞ CỔNG CHO RA")

            shift_view.apply_shift_data(
                {
                    "current_shift": {"ma_ca_lam_viec": "CA-01", "ho_ten": "Trần Bảo Vệ", "ten_ca": "Ca Sáng", "trang_thai_ca": "dang_mo"},
                    "kpi": {"tong_doanh_thu": 50000, "doanh_thu_tien_mat": 0, "doanh_thu_qr": 50000, "so_luot_thu_phi": 1},
                    "transactions": [{"ma_tham_chieu": "VL-01", "thoi_gian_ra": "2026-11-16T11:30:00", "bien_so_xe": "30A-999.88", "ma_loai_xe": "O_TO", "phuong_thuc_thanh_toan": "chuyen_khoan_qr", "tien_thu": 50000}],
                    "shift_history": [],
                }
            )
            self.assertEqual(shift_view.tbl_transactions.rowCount(), 1)
            self.assertTrue(shift_view.btn_close_shift.isEnabled())
            self.assertFalse(any("Trần Bảo Vệ" in label.text() for label in shift_view.findChildren(QLabel)))

            lookup_view.apply_lookup_data(
                {
                    "items": [
                        {
                            "bien_so_xe": "51H-888.99",
                            "ma_loai_xe": "O_TO",
                            "phan_loai_text": "Cư dân · A1-01",
                            "dang_trong_bai": True,
                            "ten_vi_tri": "B1-01",
                            "ten_khu_vuc": "Hầm B1",
                            "ho_ten_chu_xe": "Lê Minh Cư Dân",
                            "ma_can_ho": "A1-01",
                            "so_dien_thoai": "0909200101",
                            "thoi_gian_vao_gan_nhat": "2026-11-16T08:15:27",
                            "history": [
                                {"thoi_gian_vao": "2026-11-16T08:15:27"},
                                {"thoi_gian_vao": "2026-11-15T09:07:12", "thoi_gian_ra": "2026-11-15T18:06:43"},
                            ],
                        }
                    ]
                }
            )
            self.assertEqual(lookup_view.tbl_vehicles.rowCount(), 1)
            table = lookup_view.tbl_vehicles
            self.assertEqual(table.item(0, 5).text(), "08:15:27 16/11/2026")
            self.assertEqual(table.item(0, 6).text(), "18:06:43 15/11/2026")
            win.select_page("2.5_lookup")
            win.show()
            QApplication.processEvents()
            self.assertEqual(lookup_view.txt_search.font().family(), "Times New Roman")
            self.assertEqual(lookup_view.lbl_d_plate.font().family(), "Times New Roman")
            self.assertEqual(table.font().family(), "Times New Roman")
            for column in range(table.columnCount()):
                self.assertGreaterEqual(table.columnWidth(column), table.sizeHintForColumn(column))
            self.assertIsNone(lookup_view.findChild(QSplitter))
            self.assertIn("Chủ xe & lượt ra/vào", [label.text() for label in lookup_view.findChildren(QLabel)])
            history = lookup_view.tbl_history
            self.assertEqual(history.item(0, 2).text(), "Đang gửi")
            self.assertEqual(history.item(1, 1).text(), "09:07:12 15/11/2026")
            self.assertEqual(history.item(1, 2).text(), "18:06:43 15/11/2026")
            for column in (1, 2):
                self.assertGreaterEqual(history.columnWidth(column), history.sizeHintForColumn(column))
        finally:
            win.close()

    def test_shift_calendar_shows_overnight_shift_and_opens_closed_report(self) -> None:
        socket = MagicMock()
        shift = {
            "ma_ca_lam_viec": "LICH-22", "ma_lich_ca": 22, "ho_ten": "Trần Bảo Vệ", "so_dien_thoai": "0900000123",
            "gio_bat_dau": "2026-11-30T22:00:00", "gio_ket_thuc": "2026-12-01T06:00:00",
            "trang_thai_ca": "da_dong", "ghi_chu_ban_giao": "Đã bàn giao",
        }
        current = {"ma_ca_lam_viec": "LICH-23", "trang_thai_ca": "dang_mo"}

        def respond(action, payload):
            if action == Actions.SHIFT_LIST_SCHEDULE:
                return {"ok": True, "data": {"items": [shift]}}
            if action == Actions.SHIFT_SAVE_SCHEDULE:
                return {"ok": True, "data": {"total": 2}}
            selected = shift if payload.get("ma_ca_lam_viec") else current
            return {"ok": True, "data": {
                "current_shift": current, "selected_shift": selected, "kpi": {"tong_doanh_thu": 50000},
                "transactions": [
                    {"thoi_gian_ra": "2026-12-01T01:15:32", "phuong_thuc_thanh_toan": "chuyen_khoan_qr", "tien_thu": 40000},
                    {"thoi_gian_ra": "2026-12-01T01:05:13", "phuong_thuc_thanh_toan": "tien_mat", "tien_thu": 10000},
                ],
            }}

        socket.call.side_effect = respond
        view = ShiftRevenueView(socket_client=socket)
        dialog = StaffScheduleDialog({"ma_nhan_vien": 7, "ho_ten": "Trần Bảo Vệ"}, socket)
        try:
            view.resize(1120, 780)
            view.show()
            view.schedule.calendar.setSelectedDate(QDate(2026, 12, 1))
            view.refresh_data()
            table = view.schedule.table
            self.assertEqual(table.rowCount(), 1)
            self.assertEqual(table.item(0, 1).text(), "22:00 – 06:00 01/12")
            self.assertEqual(table.item(0, 2).text(), "0900000123")
            self.assertIsNone(view.schedule.day_label)
            self.assertEqual(table.geometry().top(), view.schedule.calendar.geometry().top())
            self.assertIsNotNone(dialog.schedule.day_label)
            table.selectRow(0)
            socket.call.assert_called_with(Actions.SHIFT_GET_REVENUE, {"ma_ca_lam_viec": "LICH-22"})
            self.assertIn("Đã bàn giao", view.lbl_closed_shift.text())
            self.assertEqual(view.card_total.lbl_value.text(), "50,000 đ")
            self.assertIsNone(view.findChild(QSplitter))
            self.assertEqual(view.tbl_transactions.item(0, 1).text(), "01:15:32 01/12/2026")
            self.assertEqual(
                [view.tbl_transactions.cellWidget(row, 4).findChild(QLabel).text() for row in range(2)],
                ["Chuyển khoản", "Tiền mặt"],
            )
            QApplication.processEvents()
            for widget in (view.card_total.lbl_value, view.schedule.calendar, table, view.tbl_transactions):
                self.assertEqual(widget.font().family(), "Times New Roman")
            transactions = view.tbl_transactions
            self.assertEqual(transactions.viewport().height(), 4 * transactions.verticalHeader().defaultSectionSize())
            for fixed_table in (table, view.tbl_transactions):
                header = fixed_table.horizontalHeader()
                self.assertGreaterEqual(header.length(), fixed_table.viewport().width())
                for column in range(fixed_table.columnCount()):
                    self.assertEqual(header.sectionResizeMode(column), QHeaderView.ResizeMode.Fixed)
                    self.assertGreaterEqual(fixed_table.columnWidth(column), fixed_table.sizeHintForColumn(column))
            self.assertFalse(view.btn_close_shift.isEnabled())
            self.assertFalse(hasattr(view, "btn_current_shift"))
            view._on_shift_selected(current)
            socket.call.assert_called_with(Actions.SHIFT_GET_REVENUE, {})
            self.assertTrue(view.btn_close_shift.isEnabled())
            view.schedule.calendar.setSelectedDate(QDate(2027, 1, 15))
            self.assertEqual(table.rowCount(), 0)
            with patch("modules.gate_ai_ocr.client.views.shift_calendar._today", return_value=QDate(2026, 12, 1)):
                view.schedule.btn_today.click()
            self.assertEqual(view.schedule.calendar.selectedDate(), QDate(2026, 12, 1))
            self.assertEqual(view.schedule.month(), "2026-12")
            self.assertEqual(table.rowCount(), 1)
            socket.call.assert_called_with(Actions.SHIFT_LIST_SCHEDULE, {"thang": "2026-12"})

            dialog.schedule.calendar.setSelectedDate(QDate(2026, 12, 15))
            dialog.last_day.setDate(QDate(2026, 12, 16))
            dialog.save_button.click()
            saved = next(call.args[1] for call in socket.call.call_args_list if call.args[0] == Actions.SHIFT_SAVE_SCHEDULE)
            self.assertEqual(saved, {
                "ma_nhan_vien": 7, "ma_lich_ca": None, "ngay_tu": "2026-12-15", "ngay_den": "2026-12-16",
                "gio_bat_dau": "06:00", "gio_ket_thuc": "18:00",
            })
        finally:
            dialog.close()
            view.close()

    def test_gate_in_looks_up_only_ocr_results_and_fills_image_frames(self) -> None:
        socket_client = MagicMock()
        checked = {
            "phan_nhanh": "cu_dan",
            "bien_so_xe": "51H-888.99",
            "ma_phuong_tien": 7,
            "ma_loai_xe": "O_TO",
            "ten_hang_dong_xe": "Toyota Camry",
            "mau_xe": "Trắng",
            "anh_xe_base64": _make_sample_png_base64(),
            "chu_xe": {"ho_ten": "Cư dân thử nghiệm", "ma_can_ho": "A1-01", "toa_nha": "A", "so_dien_thoai": "0900000000"},
        }
        socket_client.call.side_effect = [
            {"ok": True, "data": checked},
            {"ok": False, "error": "Xe đang ở trong bãi."},
            {"ok": True, "data": {**checked, "anh_xe_base64": ""}},
            {"ok": True, "data": {}},
        ]
        crop = QImage(300, 90, QImage.Format.Format_RGB32)
        crop.fill(0xFF246C70)
        recognized = {
            "success": True,
            "bien_so": "51h 88899",
            "loai_xe": "O_TO",
            "engine_used": "Gemini Vision AI",
            "confidence": 0.98,
            "elapsed_ms": 1366,
            "plate_crop_qimage": crop,
        }
        recognizer = MagicMock()
        recognizer.recognize_frame.side_effect = [recognized, {"success": False}, recognized, recognized]
        view = GateInView(socket_client=socket_client, recognizer=recognizer)
        window = create_main_window({"vai_tro": Roles.NHAN_VIEN.value}, extra_views={"2.2_gate_in": view})
        try:
            window.show()
            QApplication.processEvents()
            self.assertFalse(view.findChildren(QLineEdit))
            self.assertFalse(hasattr(view, "btn_recheck"))
            self.assertFalse(hasattr(view, "cbo_camera"))
            self.assertEqual(view.btn_open_gate.text(), "MỞ CỔNG CHO VÀO")
            self.assertNotIn("trang_thai_xe", view._res_vehicle_fields)

            view._camera.set_mock_frame(np.full((360, 640, 3), 127, dtype=np.uint8))
            self.assertEqual(view.lbl_video.pixmap().size(), view.lbl_video.contentsRect().size())
            preview = view.lbl_video.pixmap().toImage()
            uniform = QImage(preview.size(), preview.format())
            uniform.fill(preview.pixelColor(0, 0))
            self.assertEqual(preview, uniform)

            success_message = "Nhận diện thành công biển số 51H-888.99."
            for expected_plate, has_photo, error in (
                ("51H-888.99", True, ""),
                ("—", False, "Không đọc được biển số. Hãy thử nhận diện lại."),
                ("51H-888.99", False, "Xe đang ở trong bãi."),
                ("51H-888.99", False, ""),
            ):
                view.btn_capture_ocr.click()
                self.assertFalse(view.btn_open_gate.isEnabled())
                self.assertTrue(view._ocr_worker.wait(3000))
                QApplication.processEvents()
                self.assertEqual(view.btn_open_gate.isEnabled(), not error)
                self.assertEqual(view.btn_capture_ocr.text(), "Nhận diện biển số")
                visible_toasts = [
                    toast for toast in view.findChildren(ToastNotification) if toast.isVisible()
                ]
                self.assertEqual(len(visible_toasts), 1)
                toast = visible_toasts[0]
                self.assertEqual(toast.objectName(), "TopToast")
                self.assertEqual(toast.findChild(QLabel).text(), error or success_message)
                self.assertIn(Colors.ERROR_BG if error else Colors.SUCCESS_BG, toast.styleSheet())
                self.assertLessEqual(abs(toast.mapTo(window, toast.rect().center()).x() - window.width() // 2), 1)
                self.assertEqual(view.lbl_plate.text(), expected_plate)
                if not error:
                    self.assertEqual(view.lbl_branch_title.alignment(), Qt.AlignmentFlag.AlignCenter)
                    self.assertEqual(view.badge_confidence.text(), "98% · 1366 ms")
                    self.assertLess(view.lbl_plate.geometry().right(), view.badge_confidence.geometry().left())
                    self.assertLessEqual(abs(view.lbl_plate.geometry().center().y() -
                                             view.badge_confidence.geometry().center().y()), 1)
                    self.assertEqual(view.lbl_plate_crop.pixmap().size(), view.lbl_plate_crop.contentsRect().size())
                    self.assertTrue(view.lbl_branch_desc.isHidden())
                    self.assertEqual(view._res_vehicle_fields["ten_hang_dong_xe"].text(), "Toyota Camry")
                    self.assertEqual(view._res_owner_fields["ho_ten"].text(), "Cư dân thử nghiệm")
                    self.assertEqual(view._res_owner_fields["ma_can_ho"].text(), "A1-01 (Tòa A)")
                    self.assertEqual(view._res_owner_fields["so_dien_thoai"].text(), "0900000000")
                    self.assertEqual(view.lbl_res_photo.pixmap().isNull(), not has_photo)
                    headings = {
                        label.text(): label
                        for label in view.detail_stack.currentWidget().findChildren(QLabel)
                        if label.text() in {"Thông tin cư dân", "Thông tin xe"}
                    }
                    self.assertLess(view.lbl_res_photo.y(), headings["Thông tin cư dân"].y())
                    self.assertLess(headings["Thông tin cư dân"].y(), headings["Thông tin xe"].y())
                elif expected_plate == "—":
                    self.assertTrue(view.lbl_plate_crop.pixmap().isNull())

            self.assertEqual(socket_client.call.call_count, 3)
            for request in socket_client.call.call_args_list:
                self.assertEqual(request.args, (Actions.GATE_IN_CHECK, {"bien_so": "51H-888.99", "loai_xe": "O_TO"}))

            view.btn_open_gate.click()
            action, payload = socket_client.call.call_args.args
            self.assertEqual(action, Actions.GATE_IN_CONFIRM)
            self.assertEqual(payload["bien_so"], "51H-888.99")
            self.assertTrue(payload["gate_image_base64"])
            self.assertFalse(view.btn_capture_ocr.isEnabled())
            self.assertEqual(
                [toast.findChild(QLabel).text() for toast in view.findChildren(ToastNotification, "TopToast")
                 if toast.isVisible()],
                ["Đã mở cổng cho xe 51H-888.99 vào bãi."],
            )

            window.select_page("2.3_gate_out")
            gate_out = window.get_page("2.3_gate_out")
            gate_out.btn_capture_ocr.click()
            toast = gate_out.findChild(ToastNotification, "TopToast")
            self.assertIn("Chưa có hình ảnh từ camera.", toast.findChild(QLabel).text())
            self.assertIn(Colors.ERROR_BG, toast.styleSheet())
        finally:
            window.close()

    def test_gate_out_looks_up_ocr_and_only_confirms_checked_stay(self) -> None:
        picture = _make_sample_png_base64()
        recognized = {
            "success": True, "bien_so": "30a 99988", "confidence": 0.96, "elapsed_ms": 425,
            "plate_crop_qimage": QImage.fromData(base64.b64decode(picture)),
        }
        stay = {
            "bien_so_xe": "30A-999.88", "loai_khach": "vang_lai", "ma_loai_xe": "O_TO",
            "anh_cong_vao_base64": picture, "so_tien_phai_thu": 50000,
            "qr_image_base64": GateModel._render_qr_base64("TEST-30A-999.88"),
        }
        recognizer = MagicMock()
        recognizer.recognize_frame.side_effect = [recognized, {"success": False}, recognized, recognized]
        socket_client = MagicMock()
        socket_client.call.side_effect = [
            {"ok": True, "data": stay},
            {"ok": False, "error": "Không tìm thấy lượt gửi."},
            {"ok": True, "data": stay},
            {"ok": False, "error": "Chưa xác nhận thanh toán."},
            {"ok": True, "data": {}},
        ]
        view = GateOutView(socket_client=socket_client, recognizer=recognizer)
        window = create_main_window({"vai_tro": Roles.NHAN_VIEN.value}, extra_views={"2.3_gate_out": view})
        try:
            window.select_page("2.3_gate_out")
            window.show()
            QApplication.processEvents()
            self.assertFalse(view.findChildren(QLineEdit))
            self.assertFalse(hasattr(view, "cbo_camera"))
            self.assertFalse(hasattr(view, "btn_recheck"))
            self.assertTrue(window.lbl_topbar_subtitle.isHidden())
            self.assertEqual(view.lbl_fee_amount.font().family(), "Times New Roman")
            view._camera.set_mock_frame(np.full((360, 640, 3), 127, dtype=np.uint8))
            self.assertEqual(view.lbl_video.pixmap().size(), view.lbl_video.contentsRect().size())

            for index, (expected_plate, error) in enumerate((
                ("30A-999.88", ""),
                ("—", "Không đọc được biển số. Hãy thử nhận diện lại."),
                ("30A-999.88", "Không tìm thấy lượt gửi."),
                ("30A-999.88", ""),
            )):
                view.btn_capture_ocr.click()
                self.assertFalse(view.btn_confirm_exit.isEnabled())
                self.assertTrue(view._ocr_worker.wait(3000))
                QApplication.processEvents()
                self.assertEqual(view.lbl_plate.text(), expected_plate)
                self.assertEqual(view.btn_confirm_exit.isEnabled(), not error)
                self.assertEqual(view.details.isVisible(), not error)
                self.assertTrue(view.lbl_payment_qr.isHidden())
                self.assertEqual(socket_client.call.call_count, (1, 1, 2, 3)[index])
                toast, = [item for item in view.findChildren(ToastNotification, "TopToast") if item.isVisible()]
                self.assertIn(Colors.ERROR_BG if error else Colors.SUCCESS_BG, toast.styleSheet())
                self.assertEqual(toast.findChild(QLabel).text(), error or "Nhận diện thành công biển số 30A-999.88.")
                if not error:
                    self.assertEqual(view.badge_confidence.text(), "96% · 425 ms")
                    self.assertFalse(view.lbl_img_in.pixmap().isNull())
                    self.assertFalse(view.lbl_img_out.pixmap().isNull())
                    self.assertEqual(view.lbl_fee_amount.text(), "50,000 VNĐ")
                if index == 0:
                    view.rad_qr.click()
                    self.assertTrue(view.lbl_payment_qr.isVisible())

            for request in socket_client.call.call_args_list:
                self.assertEqual(request.args, (Actions.GATE_OUT_CHECK, {"bien_so": "30A-999.88"}))

            size_before_qr = window.size()
            view.rad_qr.click()
            QApplication.processEvents()
            self.assertIsNone(QApplication.activeModalWidget())
            self.assertTrue(view.lbl_payment_qr.isVisible())
            self.assertFalse(view.lbl_payment_qr.pixmap().isNull())
            self.assertGreater(view.lbl_payment_qr.y(), view.pay_box.geometry().bottom())
            viewport = view._details_scroll.viewport()
            qr_bottom = view.lbl_payment_qr.mapTo(viewport, view.lbl_payment_qr.rect().bottomRight())
            self.assertTrue(viewport.rect().contains(qr_bottom))
            self.assertEqual(window.size(), size_before_qr)
            view.rad_cash.click()
            self.assertTrue(view.lbl_payment_qr.isHidden())
            self.assertTrue(view.lbl_payment_qr.pixmap().isNull())

            view.rad_qr.click()
            view.btn_confirm_exit.click()
            self.assertTrue(view.btn_confirm_exit.isEnabled())
            self.assertTrue(view.lbl_payment_qr.isVisible())
            view.btn_confirm_exit.click()
            action, payload = socket_client.call.call_args.args
            self.assertEqual(action, Actions.GATE_OUT_CONFIRM)
            self.assertEqual(payload["bien_so"], "30A-999.88")
            self.assertEqual(payload["phuong_thuc_thanh_toan"], "chuyen_khoan_qr")
            self.assertTrue(payload["gate_out_image_base64"])
            self.assertFalse(view.btn_confirm_exit.isEnabled())
            self.assertFalse(view.btn_capture_ocr.isEnabled())
            self.assertTrue(view.lbl_payment_qr.isHidden())
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
