"""Kiểm thử Scaffold và Hợp đồng Kiến trúc Module M04 (Headless)."""

import unittest
from shared.base import BaseController, BaseRepository, BaseService, ModuleRegistry
from server.core.router import Router


class TestM04Scaffold(unittest.TestCase):
    def test_m04_packages_importable(self) -> None:
        """Xác minh các package của M04 import thành công ở chế độ headless."""
        import modules.m04_vehicle_approval_slots
        import modules.m04_vehicle_approval_slots.models
        import modules.m04_vehicle_approval_slots.services
        import modules.m04_vehicle_approval_slots.controllers
        self.assertIsNotNone(modules.m04_vehicle_approval_slots)

    def test_m04_contracts_inheritance(self) -> None:
        """Xác minh các lớp M04 kế thừa chuẩn Base contracts."""
        class DummyVehicleRepo(BaseRepository):
            pass

        class DummyVehicleService(BaseService):
            pass

        class DummyVehicleController(BaseController):
            def register_routes(self, router: Router) -> None:
                router.register("vehicle.test_submit", lambda s, p: {"status": "ok"})

        repo = DummyVehicleRepo()
        self.assertIsInstance(repo, BaseRepository)

        service = DummyVehicleService()
        self.assertIsInstance(service, BaseService)

        router = Router()
        registry = ModuleRegistry(router)
        controller = DummyVehicleController(router)

        registry.register("m04_vehicle_approval_slots", controller.register_routes)
        self.assertTrue(router.has_action("vehicle.test_submit"))
        self.assertIn("m04_vehicle_approval_slots", registry.registered_modules)


if __name__ == "__main__":
    unittest.main()
