from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QLabel


PLATE_PREVIEW_SIZE = QSize(150, 78)


def show_camera_frame(viewport: QLabel, image: QImage) -> None:
    if image.isNull():
        return
    target = viewport.contentsRect().size()
    scaled = QPixmap.fromImage(image).scaled(
        target,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = (scaled.width() - target.width()) // 2
    y = (scaled.height() - target.height()) // 2
    viewport.setPixmap(scaled.copy(x, y, target.width(), target.height()))


def show_plate_crop(label: QLabel, image: QImage) -> None:
    if image.isNull():
        return
    border = QSize(2, 2)
    pixmap = QPixmap.fromImage(image).scaled(
        PLATE_PREVIEW_SIZE - border,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    label.setFixedSize(pixmap.size() + border)
    label.setPixmap(pixmap)
