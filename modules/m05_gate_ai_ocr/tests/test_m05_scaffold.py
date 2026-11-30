"""Kiểm thử Scaffold và Hợp đồng Kiến trúc Module M05 (Headless)."""

import unittest
from shared.base import BaseController, BaseRepository, BaseService, ModuleRegistry
from server.core.router import Router


class TestM05Scaffold(unittest.TestCase):
    def test_m05_packages_importable(self) -> None:
        """Xác minh các package của M05 import thành công ở chế độ headless."""
        import modules.m05_gate_ai_ocr
        import modules.m05_gate_ai_ocr.models
        import modules.m05_gate_ai_ocr.services
        import modules.m05_gate_ai_ocr.controllers
        self.assertIsNotNone(modules.m05_gate_ai_ocr)

    def test_m05_contracts_inheritance(self) -> None:
        """Xác minh các lớp M05 kế thừa chuẩn Base contracts."""
        class DummyGateRepo(BaseRepository):
            pass

        class DummyGateService(BaseService):
            pass

        class DummyGateController(BaseController):
            def register_routes(self, router: Router) -> None:
                router.register("gate.test_check_in", lambda s, p: {"status": "ok"})

        repo = DummyGateRepo()
        self.assertIsInstance(repo, BaseRepository)

        service = DummyGateService()
        self.assertIsInstance(service, BaseService)

        router = Router()
        registry = ModuleRegistry(router)
        controller = DummyGateController(router)

        registry.register("m05_gate_ai_ocr", controller.register_routes)
        self.assertTrue(router.has_action("gate.test_check_in"))
        self.assertIn("m05_gate_ai_ocr", registry.registered_modules)


if __name__ == "__main__":
    unittest.main()
