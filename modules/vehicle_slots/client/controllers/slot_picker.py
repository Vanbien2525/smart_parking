from modules.core_network.shared.protocol import Actions


class SlotPickerController:
    def __init__(self, socket_client):
        self.socket_client = socket_client

    def connected(self):
        return self.socket_client is not None and self.socket_client.is_connected()

    def registration_image(self, vehicle_id=None, path=None):
        payload = {}
        if vehicle_id is not None:
            payload["ma_phuong_tien"] = vehicle_id
        if path:
            payload["duong_dan_cavet"] = path
        return self.socket_client.call(Actions.VEHICLE_GET_CAVET, payload, timeout=8.0)

    def available_spaces(self, vehicle_type, apartment_id):
        return self.socket_client.call(
            Actions.VEHICLE_GET_ASSIGNABLE,
            {"ma_loai_xe": vehicle_type, "ma_can_ho": apartment_id},
            timeout=6.0,
        )
