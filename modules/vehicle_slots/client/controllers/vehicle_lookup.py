from typing import Optional
from modules.core_network.client.network.socket_client import SocketClient
from modules.core_network.shared.protocol import Actions
from modules.core_network.client.controllers.view_controller import ViewController


class VehicleLookupController(ViewController):
    def __init__(self, view, socket_client: Optional[SocketClient]) -> None:
        super().__init__(view, socket_client)
        view.lookup_requested.connect(self.lookup)

    def lookup(self, keyword: str) -> None:
        view = self.view
        if self.socket_client is None or not self.socket_client.is_connected():
            return
        resp = self.socket_client.call(
            Actions.VEHICLE_RESIDENT_LOOKUP,
            {"keyword": keyword},
        )
        if resp.get("ok") and isinstance(resp.get("data"), dict):
            view.set_data(resp["data"])
