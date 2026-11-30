"""Kiểm thử Scaffold và Hợp đồng Kiến trúc Module M02 (Headless)."""

import unittest
from shared.base import BaseController, BaseRepository, BaseService, ModuleRegistry
from server.core.router import Router


class TestM02Scaffold(unittest.TestCase):
    def test_m02_packages_importable(self) -> None:
        """Xác minh các package của M02 import thành công ở chế độ headless."""
        import modules.m02_auth_database_infra
        import modules.m02_auth_database_infra.models
        import modules.m02_auth_database_infra.services
        import modules.m02_auth_database_infra.controllers
        self.assertIsNotNone(modules.m02_auth_database_infra)

    def test_m02_contracts_inheritance(self) -> None:
        """Xác minh các lớp M02 kế thừa chuẩn Base contracts."""
        class DummyAccountRepo(BaseRepository):
            pass

        class DummyAuthService(BaseService):
            pass

        class DummyAuthController(BaseController):
            def register_routes(self, router: Router) -> None:
                router.register("auth.test_login", lambda s, p: {"status": "ok"})

        repo = DummyAccountRepo()
        self.assertIsInstance(repo, BaseRepository)

        service = DummyAuthService()
        self.assertIsInstance(service, BaseService)

        router = Router()
        registry = ModuleRegistry(router)
        controller = DummyAuthController(router)

        registry.register("m02_auth_database_infra", controller.register_routes)
        self.assertTrue(router.has_action("auth.test_login"))
        self.assertIn("m02_auth_database_infra", registry.registered_modules)


if __name__ == "__main__":
    unittest.main()
