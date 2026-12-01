from typing import Optional

from PySide6.QtCore import QObject

from modules.core_network.client.network.socket_client import SocketClient


class ViewController(QObject):
    def __init__(self, view: QObject, socket_client: Optional[SocketClient]) -> None:
        super().__init__(view)
        self.socket_client = socket_client

    @property
    def view(self):
        return self.parent()
