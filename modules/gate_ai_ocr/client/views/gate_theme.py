from pathlib import Path

from PySide6.QtWidgets import QFrame, QLabel, QWidget

from modules.monitoring_notify_stats.client.theme.role_shell import ArrivalPage


class GatePage(ArrivalPage):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(Path(__file__).with_name("gate.qss"), parent)


def set_gate_result_style(banner: QFrame, title: QLabel, state: str) -> None:
    for widget in (banner, title):
        widget.setProperty("gateState", state)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()
