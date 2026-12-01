import json
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from modules.core_network.shared.protocol import Actions, PushEvents
from modules.vehicle_slots.client.controllers.vehicle_lookup import VehicleLookupController
from server.main import build_server_context


def test_route_contract():
    expected = json.loads(Path(__file__).with_name("tcp_contract.json").read_text())
    router = build_server_context().router
    actual = {
        action: [sorted(route.allowed_roles) if route.allowed_roles is not None else None,
                 route.is_mutation, route.require_auth]
        for action, route in router._routes.items()
    }
    assert actual == expected["routes"]
    for action, route in router._routes.items():
        if action != Actions.PING:
            assert ".server.controllers." in route.handler.__module__, action
    assert {k: v for k, v in vars(PushEvents).items() if k.isupper()} == expected["push_events"]


def test_lookup_uses_the_resident_request_and_ignores_disconnect():
    class View(QObject):
        lookup_requested = Signal(str)

        def set_data(self, data):
            self.data = data

    class Client:
        connected = True

        def is_connected(self):
            return self.connected

        def call(self, action, payload):
            assert action == Actions.VEHICLE_RESIDENT_LOOKUP
            assert payload == {"keyword": "51H"}
            return {"ok": True, "data": {"vehicles": []}}

    view = View()
    client = Client()
    controller = VehicleLookupController(view, client)
    view.lookup_requested.emit("51H")
    assert view.data == {"vehicles": []}
    client.connected = False
    view.data = None
    controller.lookup("offline")
    assert view.data is None
