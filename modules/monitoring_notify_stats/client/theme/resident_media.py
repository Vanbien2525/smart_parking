import base64

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImageReader, QPainter, QPainterPath, QPen, QPixmap, QTransform


def _outline_icon(path: QPainterPath, color: str = "#3D5668") -> QIcon:
    pixmap = QPixmap(96, 96)
    pixmap.setDevicePixelRatio(4)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 1.65)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.drawPath(path)
    painter.end()
    return QIcon(pixmap)


def overview_icon() -> QIcon:
    """Biểu tượng ngôi nhà nét mảnh cho mục Tổng quan."""
    house = QPainterPath()
    house.moveTo(3, 11)
    house.lineTo(12, 3.5)
    house.lineTo(21, 11)
    house.moveTo(5.5, 9)
    house.lineTo(5.5, 20.5)
    house.lineTo(18.5, 20.5)
    house.lineTo(18.5, 9)
    house.moveTo(9.5, 20.5)
    house.lineTo(9.5, 14)
    house.lineTo(14.5, 14)
    house.lineTo(14.5, 20.5)
    return _outline_icon(house)


def profile_icon(color: str = "#3D5668") -> QIcon:
    """Biểu tượng hồ sơ nét mảnh dùng cho thanh điều hướng và ảnh đại diện trống."""
    person = QPainterPath()
    person.addEllipse(QRectF(8, 3.25, 8, 8))
    person.moveTo(4.6, 20.5)
    person.lineTo(4.6, 18.6)
    person.cubicTo(4.6, 12.5, 19.4, 12.5, 19.4, 18.6)
    person.lineTo(19.4, 20.5)
    return _outline_icon(person, color)


def people_icon(color: str = "#3D5668") -> QIcon:
    people = QPainterPath()
    people.addEllipse(QRectF(4.5, 4, 7.3, 7.3))
    people.moveTo(2.5, 20)
    people.lineTo(2.5, 18.5)
    people.cubicTo(2.5, 12.5, 14, 12.5, 14, 18.5)
    people.lineTo(14, 20)
    people.moveTo(15, 4.5)
    people.cubicTo(20, 4.5, 20, 11, 15, 11)
    people.moveTo(17, 14)
    people.cubicTo(20, 14.5, 21.5, 16, 21.5, 18.5)
    people.lineTo(21.5, 20)
    return _outline_icon(people, color)


def lock_icon() -> QIcon:
    lock = QPainterPath()
    lock.addRoundedRect(QRectF(5, 10, 14, 10.5), 2, 2)
    lock.moveTo(8, 10)
    lock.lineTo(8, 7.5)
    lock.cubicTo(8, 2.25, 16, 2.25, 16, 7.5)
    lock.lineTo(16, 10)
    lock.moveTo(12, 14.25)
    lock.lineTo(12, 16.25)
    return _outline_icon(lock)


def vehicle_icon() -> QIcon:
    """Biểu tượng ô tô nhìn chính diện, cùng nét với biểu tượng hồ sơ."""
    car = QPainterPath()
    car.addRoundedRect(QRectF(3, 10.5, 18, 7.5), 2.4, 2.4)
    car.moveTo(4.5, 10.7)
    car.lineTo(6.2, 6.2)
    car.quadTo(6.6, 5.1, 8, 5.1)
    car.lineTo(16, 5.1)
    car.quadTo(17.4, 5.1, 17.8, 6.2)
    car.lineTo(19.5, 10.7)
    for x in (6.2, 15.8):
        car.moveTo(x, 14.2)
        car.lineTo(x + 2, 14.2)
    for x in (5.7, 18.3):
        car.moveTo(x, 17.9)
        car.lineTo(x, 20.3)
    return _outline_icon(car)


def location_icon() -> QIcon:
    """Biểu tượng ghim vị trí cùng nét với các mục điều hướng của cư dân."""
    pin = QPainterPath()
    pin.moveTo(12, 21)
    pin.cubicTo(9.6, 18.6, 5, 13.6, 5, 9.8)
    pin.cubicTo(5, 5.9, 8.1, 3, 12, 3)
    pin.cubicTo(15.9, 3, 19, 5.9, 19, 9.8)
    pin.cubicTo(19, 13.6, 14.4, 18.6, 12, 21)
    pin.closeSubpath()
    pin.addEllipse(QRectF(9.5, 7.3, 5, 5))
    return _outline_icon(pin)


def search_icon() -> QIcon:
    lens = QPainterPath()
    lens.addEllipse(QRectF(3.5, 3.5, 12, 12))
    lens.moveTo(13.8, 13.8)
    lens.lineTo(20.5, 20.5)
    return _outline_icon(lens)


def parking_icon(color: str = "#3D5668") -> QIcon:
    sign = QPainterPath()
    sign.addRoundedRect(QRectF(3.5, 3.5, 17, 17), 3, 3)
    sign.moveTo(9.5, 16.5)
    sign.lineTo(9.5, 7.5)
    sign.lineTo(12.5, 7.5)
    sign.cubicTo(16.5, 7.5, 16.5, 12.5, 12.5, 12.5)
    sign.lineTo(9.5, 12.5)
    return _outline_icon(sign, color)


def invoice_icon() -> QIcon:
    """Biểu tượng hóa đơn cùng nét với các mục điều hướng của cư dân."""
    receipt = QPainterPath()
    receipt.addRoundedRect(QRectF(5, 3.5, 14, 17), 2, 2)
    for y, end in ((8, 15.5), (12, 15.5), (16, 12.5)):
        receipt.moveTo(8.5, y)
        receipt.lineTo(end, y)
    return _outline_icon(receipt)


def payment_icon(color: str = "#3D5668") -> QIcon:
    card = QPainterPath()
    card.addRoundedRect(QRectF(3, 5, 18, 14), 2.5, 2.5)
    card.moveTo(3, 9.5)
    card.lineTo(21, 9.5)
    card.moveTo(6.5, 14.5)
    card.lineTo(10.5, 14.5)
    return _outline_icon(card, color)


def price_tag_icon(color: str = "#3D5668") -> QIcon:
    tag = QPainterPath()
    tag.moveTo(4, 5)
    tag.quadTo(4, 4, 5, 4)
    tag.lineTo(11, 4)
    tag.quadTo(12, 4, 13, 5)
    tag.lineTo(20.5, 12.5)
    tag.quadTo(21.5, 13.5, 20.5, 14.5)
    tag.lineTo(14.5, 20.5)
    tag.quadTo(13.5, 21.5, 12.5, 20.5)
    tag.lineTo(5, 13)
    tag.quadTo(4, 12, 4, 11)
    tag.closeSubpath()
    tag.addEllipse(QRectF(7.2, 7.2, 3.2, 3.2))
    return _outline_icon(tag, color)


def statistics_icon(color: str = "#3D5668") -> QIcon:
    chart = QPainterPath()
    chart.moveTo(3.5, 4.5)
    chart.lineTo(3.5, 18.5)
    chart.quadTo(3.5, 20.5, 5.5, 20.5)
    chart.lineTo(21, 20.5)
    for x, y in ((8, 12.5), (13.5, 8.5), (19, 4.5)):
        chart.moveTo(x, 16.5)
        chart.lineTo(x, y)
    return _outline_icon(chart, color)


def server_icon() -> QIcon:
    path = QPainterPath()
    for y in (4, 13):
        path.addRoundedRect(QRectF(3.5, y, 17, 7), 2, 2)
        path.moveTo(7.5, y + 3.5)
        path.lineTo(8, y + 3.5)
        path.moveTo(13, y + 3.5)
        path.lineTo(16.5, y + 3.5)
    return _outline_icon(path)


def database_icon() -> QIcon:
    path = QPainterPath()
    path.addEllipse(QRectF(4.5, 3.5, 15, 6))
    path.moveTo(4.5, 6.5)
    path.lineTo(4.5, 17.5)
    path.cubicTo(4.5, 21.5, 19.5, 21.5, 19.5, 17.5)
    path.lineTo(19.5, 6.5)
    path.moveTo(4.5, 12)
    path.cubicTo(4.5, 16, 19.5, 16, 19.5, 12)
    return _outline_icon(path)


def connection_icon() -> QIcon:
    path = QPainterPath()
    path.addRoundedRect(QRectF(9, 3, 6, 5), 1, 1)
    path.addRoundedRect(QRectF(3, 16, 6, 5), 1, 1)
    path.addRoundedRect(QRectF(15, 16, 6, 5), 1, 1)
    path.moveTo(12, 8)
    path.lineTo(12, 12)
    path.moveTo(6, 16)
    path.lineTo(6, 12)
    path.lineTo(18, 12)
    path.lineTo(18, 16)
    return _outline_icon(path)


def approval_icon(color: str = "#3D5668") -> QIcon:
    clipboard = QPainterPath()
    clipboard.addRoundedRect(QRectF(5, 5.5, 14, 15), 2, 2)
    clipboard.addRoundedRect(QRectF(9, 3.5, 6, 4), 1.4, 1.4)
    clipboard.moveTo(8.5, 13.5)
    clipboard.lineTo(11, 16)
    clipboard.lineTo(15.5, 11)
    return _outline_icon(clipboard, color)


def calendar_icon() -> QIcon:
    calendar = QPainterPath()
    calendar.addRoundedRect(QRectF(3.5, 5.5, 17, 15), 2.5, 2.5)
    calendar.moveTo(3.5, 10)
    calendar.lineTo(20.5, 10)
    for x in (8, 16):
        calendar.moveTo(x, 3.5)
        calendar.lineTo(x, 7.5)
    return _outline_icon(calendar)


def shift_icon() -> QIcon:
    shift = QPainterPath()
    shift.addEllipse(QRectF(3.5, 3.5, 17, 17))
    shift.moveTo(12, 7)
    shift.lineTo(12, 12)
    shift.lineTo(15.5, 14.5)
    return _outline_icon(shift)


def notification_icon(color: str = "#3D5668") -> QIcon:
    """Biểu tượng chuông thông báo nét mảnh."""
    bell = QPainterPath()
    bell.moveTo(12, 3)
    bell.cubicTo(8.7, 3, 6.2, 5.6, 6.2, 9.1)
    bell.lineTo(6.2, 12)
    bell.cubicTo(6.2, 13.8, 5.5, 15.6, 4.2, 17)
    bell.lineTo(19.8, 17)
    bell.cubicTo(18.5, 15.6, 17.8, 13.8, 17.8, 12)
    bell.lineTo(17.8, 9.1)
    bell.cubicTo(17.8, 5.6, 15.3, 3, 12, 3)
    bell.closeSubpath()
    bell.moveTo(9.5, 20)
    bell.quadTo(12, 22.5, 14.5, 20)
    return _outline_icon(bell, color)


def alert_icon(color: str = "#3D5668") -> QIcon:
    alert = QPainterPath()
    alert.moveTo(10.7, 4.7)
    alert.quadTo(12, 2.5, 13.3, 4.7)
    alert.lineTo(21, 18.4)
    alert.quadTo(22.1, 20.5, 19.8, 20.5)
    alert.lineTo(4.2, 20.5)
    alert.quadTo(1.9, 20.5, 3, 18.4)
    alert.closeSubpath()
    alert.moveTo(12, 9)
    alert.lineTo(12, 13.1)
    alert.addEllipse(QRectF(11.7, 16.35, .6, .6))
    return _outline_icon(alert, color)


def gate_icon(*, outgoing: bool = False) -> QIcon:
    gate = QPainterPath()
    gate.addRoundedRect(QRectF(3, 11, 4, 9), 1, 1)
    gate.moveTo(5, 11)
    gate.lineTo(18, 5)
    gate.moveTo(10, 15)
    gate.lineTo(20.5, 15)
    gate.moveTo(17, 11.5)
    gate.lineTo(20.5, 15)
    gate.lineTo(17, 18.5)
    if outgoing:
        gate = QTransform(-1, 0, 0, 1, 24, 0).map(gate)
    return _outline_icon(gate)


def camera_icon() -> QIcon:
    camera = QPainterPath()
    camera.moveTo(3, 8)
    camera.lineTo(7, 8)
    camera.lineTo(8.5, 5.5)
    camera.lineTo(15.5, 5.5)
    camera.lineTo(17, 8)
    camera.lineTo(21, 8)
    camera.lineTo(21, 19)
    camera.lineTo(3, 19)
    camera.closeSubpath()
    camera.addEllipse(QRectF(9, 10, 6, 6))
    return _outline_icon(camera)


def logout_icon() -> QIcon:
    """Biểu tượng cửa ra cùng nét với các mục điều hướng của cư dân."""
    door = QPainterPath()
    door.moveTo(11, 4)
    door.lineTo(5, 4)
    door.quadTo(3.5, 4, 3.5, 5.5)
    door.lineTo(3.5, 18.5)
    door.quadTo(3.5, 20, 5, 20)
    door.lineTo(11, 20)
    door.moveTo(9, 12)
    door.lineTo(20.5, 12)
    door.moveTo(16.5, 8)
    door.lineTo(20.5, 12)
    door.lineTo(16.5, 16)
    return _outline_icon(door)


def image_upload(path, size=1280):
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    dimensions = reader.size()
    if dimensions.isValid() and max(dimensions.width(), dimensions.height()) > size:
        reader.setScaledSize(dimensions.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        raise ValueError("Không đọc được ảnh đã chọn.")
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "JPEG", 85):
        raise ValueError("Không thể lưu ảnh đã chọn.")
    return base64.b64encode(buffer.data().data()).decode("ascii")


def photo(encoded, width, height, radius):
    pix = QPixmap()
    if not encoded or not pix.loadFromData(base64.b64decode(encoded)):
        return pix
    scaled = pix.scaled(width, height, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        Qt.TransformationMode.SmoothTransformation)
    result = QPixmap(width, height)
    result.fill(Qt.GlobalColor.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, width, height), radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap((width - scaled.width()) // 2, (height - scaled.height()) // 2, scaled)
    painter.end()
    return result
