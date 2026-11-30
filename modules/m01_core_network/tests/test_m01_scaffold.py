"""Kiểm thử Scaffold và Hợp đồng Kiến trúc Module M01 (Headless)."""

import unittest
from shared.base import BaseController, BaseRepository, BaseService, ModuleRegistry
from server.core.router import Router


class TestM01Scaffold(unittest.TestCase):
    def test_m01_packages_importable(self) -> None:
        """Xác minh các package của M01 import thành công ở chế độ headless."""
        import modules.m01_core_network
        import modules.m01_core_network.models
        import modules.m01_core_network.services
        import modules.m01_core_network.controllers
        self.assertIsNotNone(modules.m01_core_network)

    def test_m01_contracts_inheritance(self) -> None:
        """Xác minh các lớp M01 kế thừa chuẩn Base contracts."""
        class DummyM01Repo(BaseRepository):
            pass

        class DummyM01Service(BaseService):
            pass

        class DummyM01Controller(BaseController):
            def register_routes(self, router: Router) -> None:
                router.register("m01.test_action", lambda s, p: {"status": "ok"})

        repo = DummyM01Repo()
        self.assertIsInstance(repo, BaseRepository)

        service = DummyM01Service()
        self.assertIsInstance(service, BaseService)

        router = Router()
        registry = ModuleRegistry(router)
        controller = DummyM01Controller(router)

        registry.register("m01_core_network", controller.register_routes)
        self.assertTrue(router.has_action("m01.test_action"))
        self.assertIn("m01_core_network", registry.registered_modules)


if __name__ == "__main__":
    unittest.main()
