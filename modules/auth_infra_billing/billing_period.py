from datetime import date, datetime


def payment_deadline(period):
    try:
        month = datetime.strptime(str(period), "%m/%Y")
        return date(month.year + (month.month == 12), month.month % 12 + 1, 5)
    except ValueError:
        return None


def resident_invoice(invoice, today=None):
    deadline = payment_deadline(invoice.get("ky_thu_thang_nam"))
    status = invoice.get("trang_thai_hoa_don")
    if status == "chua_thanh_toan" and deadline and (today or date.today()) > deadline:
        status = "qua_han"
    return dict(invoice, trang_thai_hoa_don=status, han_thanh_toan=deadline)
