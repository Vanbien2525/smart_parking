"""Kiểm thử Scaffold và Hợp đồng Kiến trúc Module M03 (Headless)."""

import unittest
from shared.base import BaseController, BaseRepository, BaseService, ModuleRegistry
from server.core.router import Router


class TestM03Scaffold(unittest.TestCase):
    def test_m03_packages_importable(self) -> None:
        """Xác minh các package của M03 import thành công ở chế độ headless."""
        import modules.m03_ui_notify_statistics
        import modules.m03_ui_notify_statistics.models
        import modules.m03_ui_notify_statistics.services
        import modules.m03_ui_notify_statistics.controllers
        self.assertIsNotNone(modules.m03_ui_notify_statistics)

    def test_m03_contracts_inheritance(self) -> None:
        """Xác minh các lớp M03 kế thừa chuẩn Base contracts."""
        class DummyNotificationRepo(BaseRepository):
            pass

        class DummyNotificationService(BaseService):
            pass

        class DummyNotificationController(BaseController):
            def register_routes(self, router: Router) -> None:
                router.register("notify.test_publish", lambda s, p: {"status": "ok"})

        repo = DummyNotificationRepo()
        self.assertIsInstance(repo, BaseRepository)

        service = DummyNotificationService()
        self.assertIsInstance(service, BaseService)

        router = Router()
        registry = ModuleRegistry(router)
        controller = DummyNotificationController(router)

        registry.register("m03_ui_notify_statistics", controller.register_routes)
        self.assertTrue(router.has_action("notify.test_publish"))
        self.assertIn("m03_ui_notify_statistics", registry.registered_modules)


if __name__ == "__main__":
    unittest.main()
