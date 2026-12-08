"""Xuất các hóa đơn phí gửi xe đã thanh toán từ dữ liệu do Server trả về."""

from datetime import date, datetime
from decimal import Decimal
from html import escape
from pathlib import Path

from PySide6.QtCore import QIODevice, QMarginsF, QSaveFile
from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPdfWriter, QTextDocument


_METHODS = {"chuyen_khoan_qr": "Chuyển khoản", "tien_mat": "Tiền mặt"}


def _money(value) -> str:
    integer, _, fraction = f"{Decimal(str(value or 0)):,.2f}".partition(".")
    formatted = integer.replace(",", ".")
    return f"{formatted} đ" if fraction == "00" else f"{formatted},{fraction} đ"


def _shown(value) -> str:
    return escape(str(value) if value not in (None, "") else "-")


def _paid_at(value) -> str:
    try:
        return datetime.fromisoformat(str(value)).strftime("%H:%M:%S %d-%m-%Y")
    except ValueError:
        return _shown(value)


def _invoice_html(receipts: list[dict], scope: str, *, new_page: bool) -> str:
    invoice = receipts[0]
    rows = []
    for row in receipts:
        rows.append(f"""<tr>
          <td>{_paid_at(row.get('thoi_gian_giao_dich'))}</td>
          <td>{_shown(_METHODS.get(row.get('hinh_thuc_thanh_toan')))}</td>
          <td>{_shown(row.get('ma_bien_lai'))}</td>
          <td>{_shown(row.get('ten_nhan_vien_thu') or 'Hệ thống')}</td>
          <td align="right">{_money(row.get('so_tien_thanh_toan'))}</td>
        </tr>""")
    total = sum((Decimal(str(row.get("so_tien_thanh_toan") or 0)) for row in receipts), Decimal(0))
    page_style = ' style="page-break-before: always;"' if new_page else ""
    return f"""
      <h1{page_style}>Hóa đơn phí gửi xe đã thanh toán</h1>
      <p class="muted">{scope}</p>
      <h2>Hóa đơn #{_shown(invoice.get('ma_hoa_don'))} &nbsp; | &nbsp; Căn hộ {_shown(invoice.get('ma_can_ho'))}</h2>
      <p>Kỳ thu <b>{_shown(invoice.get('ky_thu_thang_nam'))}</b></p>
      <table width="100%" cellspacing="0" cellpadding="8">
        <tr><th>Ô tô mặc định</th><th>Ô tô mua thêm</th><th>Xe máy</th><th>Tổng phải thu</th></tr>
        <tr align="center"><td>{_shown(invoice.get('so_cho_oto_mac_dinh'))}</td>
          <td>{_shown(invoice.get('so_cho_oto_mua_them'))}</td><td>{_shown(invoice.get('so_luong_xe_may'))}</td>
          <td>{_money(invoice.get('tong_tien_phai_thu'))}</td></tr>
      </table>
      <h2>Chi tiết các khoản đã thu</h2>
      <table width="100%" cellspacing="0" cellpadding="7">
        <thead><tr><th>Thời gian thu</th><th>Hình thức</th><th>Biên lai</th><th>Người thu</th><th>Số tiền</th></tr></thead>
        {''.join(rows)}
      </table>
      <p align="right" class="total">Tổng thực thu &nbsp; <b>{_money(total)}</b></p>
    """


def write_paid_invoices(path: Path, items: list[dict], filters: dict) -> int:
    invoices = {}
    for transaction in items:
        invoices.setdefault(transaction["ma_hoa_don"], []).append(transaction)

    first = date.fromisoformat(filters["tu_ngay"])
    last = date.fromisoformat(filters["den_ngay"])
    scope = f"Khoảng ngày thu {first:%d-%m-%Y} - {last:%d-%m-%Y}"
    pages = "".join(_invoice_html(receipts, scope, new_page=index > 0)
                    for index, receipts in enumerate(invoices.values()))
    document = QTextDocument()
    document.setDefaultFont(QFont("Segoe UI", 9))
    document.setHtml(f"""
      <style>
        h1 {{ font-size: 20pt; color: #173d31; margin-bottom: 6px; }}
        h2 {{ font-size: 12pt; color: #173d31; margin-top: 24px; }}
        p {{ color: #25362f; }} .muted {{ color: #536873; }}
        th {{ background-color: #e5efea; color: #173d31; text-align: left; }}
        td {{ border-bottom: 1px solid #dbe5e0; }}
        .total {{ font-size: 13pt; color: #173d31; }}
      </style>
      {pages}
    """)
    target = QSaveFile(str(path))
    if not target.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(target.errorString())
    writer = QPdfWriter(target)
    writer.setTitle("Hóa đơn phí gửi xe đã thanh toán")
    writer.setResolution(96)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                    QMarginsF(15, 15, 15, 15)))
    document.print_(writer)
    del writer
    if not target.commit():
        raise OSError(target.errorString())
    return len(invoices)
