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

    def vehicle_photos(self, vehicle) -> tuple[str, list[str]]:
        if not self.connected() or vehicle.get("ma_phuong_tien") is None:
            return "", []
        media = vehicle.get("ho_so_xe") or {}

        def fetch(path):
            if not path:
                return ""
            response = self.registration_image(vehicle["ma_phuong_tien"], path)
            return (response.get("data") or {}).get("image_base64") or ""

        documents = (vehicle.get("duong_dan_cavet"), *(media.get("anh_cavet_bo_sung") or []))
        return fetch(media.get("anh_xe")), [image for path in documents if (image := fetch(path))]

    def available_spaces(self, vehicle_type, apartment_id):
        return self.socket_client.call(
            Actions.VEHICLE_GET_ASSIGNABLE,
            {"ma_loai_xe": vehicle_type, "ma_can_ho": apartment_id},
            timeout=6.0,
        )
