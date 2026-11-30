"""Bộ kiểm thử Nền tảng Dùng chung (Shared Foundation & Base Contracts) - Chạy Headless 100%."""

import unittest
from server.core.router import Router
from shared.base import (
    BaseClientController,
    BaseController,
    BaseRepository,
    BaseService,
    BusinessError,
    ModuleRegistrationError,
    ModuleRegistry,
    ServiceResult,
)
from shared.protocol import (
    Actions,
    HEADER_STRUCT,
    MAX_FRAME_SIZE,
    MsgType,
    PushEvents,
    make_request,
    make_response,
)
from shared.validators import (
    normalize_plate,
    validate_cccd,
    validate_email,
    validate_phone,
    validate_plate,
)


class MockDbProvider:
    """Mock Database Provider cho unit test headless không cần kết nối PostgreSQL thật."""

    def __init__(self) -> None:
        self.queries = []

    def fetch_one(self, query, params=None):
        self.queries.append((query, params))
        return {"id": 1, "test": "mock_data"}

    def fetch_all(self, query, params=None):
        self.queries.append((query, params))
        return [{"id": 1}, {"id": 2}]

    def execute(self, query, params=None):
        self.queries.append((query, params))
        return 1

    def execute_returning(self, query, params=None):
        self.queries.append((query, params))
        return {"id": 99}

    def transaction(self):
        class MockTx:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
        return MockTx()


class TestSharedFoundation(unittest.TestCase):
    def test_base_repository_with_mock_db(self) -> None:
        mock_db = MockDbProvider()
        repo = BaseRepository(db_provider=mock_db)

        row = repo.fetch_one("SELECT * FROM tai_khoan WHERE id = %s", (1,))
        self.assertEqual(row["test"], "mock_data")

        rows = repo.fetch_all("SELECT * FROM khu_vuc")
        self.assertEqual(len(rows), 2)

        ret = repo.execute_returning("INSERT INTO thong_bao VALUES (%s) RETURNING id", ("test",))
        self.assertEqual(ret["id"], 99)
        self.assertEqual(len(mock_db.queries), 3)

    def test_base_service_and_business_error(self) -> None:
        service = BaseService()
        with self.assertRaises(BusinessError) as ctx:
            service.fail("Dữ liệu đầu vào không hợp lệ", error_code="INVALID_DATA")
        self.assertEqual(ctx.exception.message, "Dữ liệu đầu vào không hợp lệ")
        self.assertEqual(ctx.exception.error_code, "INVALID_DATA")

    def test_service_result_dto(self) -> None:
        res_ok = ServiceResult.success({"token": "xyz"})
        d_ok = res_ok.to_dict()
        self.assertTrue(d_ok["ok"])
        self.assertEqual(d_ok["data"]["token"], "xyz")

        res_err = ServiceResult.fail("Lỗi xác thực", error_code="AUTH_FAIL")
        d_err = res_err.to_dict()
        self.assertFalse(d_err["ok"])
        self.assertEqual(d_err["error"], "Lỗi xác thực")
        self.assertEqual(d_err["error_code"], "AUTH_FAIL")

    def test_module_registry_and_duplicate_prevention(self) -> None:
        router = Router()
        registry = ModuleRegistry(router)

        def register_m01(r):
            r.register("m01.action1", lambda s, p: {"status": "ok1"})
            r.register("m01.action2", lambda s, p: {"status": "ok2"})

        registry.register("m01_core", register_m01)
        self.assertIn("m01_core", registry.registered_modules)
        self.assertEqual(registry.get_module_actions("m01_core"), ["m01.action1", "m01.action2"])
        self.assertTrue(router.has_action("m01.action1"))

        # Thử đăng ký lại: registry phải bỏ qua và cảnh báo, không ghi đè hoặc crash
        registry.register("m01_core", register_m01)
        self.assertEqual(len(registry.registered_modules), 1)

    def test_base_client_controller(self) -> None:
        class MockSocketClient:
            def is_connected(self):
                return True
            def call(self, action, payload=None, timeout=10.0):
                return {"ok": True, "data": {"action": action, "echo": payload}}

        client = MockSocketClient()
        ctrl = BaseClientController(client)
        self.assertTrue(ctrl.is_connected())

        resp = ctrl.call("test.ping", {"time": 123})
        self.assertTrue(resp["ok"])
        self.assertEqual(resp["data"]["action"], "test.ping")

        data = ctrl.request_data("test.ping", {"time": 123})
        self.assertEqual(data["echo"]["time"], 123)

    def test_protocol_contracts(self) -> None:
        req = make_request(Actions.PING, {"test": True})
        self.assertEqual(req["msg_type"], MsgType.REQUEST)
        self.assertEqual(req["action"], Actions.PING)
        self.assertIn("request_id", req)

        resp = make_response(req["request_id"], ok=True, data={"pong": True})
        self.assertEqual(resp["msg_type"], MsgType.RESPONSE)
        self.assertEqual(resp["request_id"], req["request_id"])
        self.assertTrue(resp["ok"])

    def test_shared_validators(self) -> None:
        self.assertEqual(normalize_plate("51h-88899"), "51H-888.99")
        ok, norm = validate_plate("59a112345", "XE_MAY")
        self.assertTrue(ok)
        self.assertEqual(norm, "59A1-123.45")

        self.assertTrue(validate_email("user@example.com"))
        self.assertFalse(validate_email("invalid-email"))

        self.assertTrue(validate_phone("0901234567"))
        self.assertFalse(validate_phone("123"))

        self.assertTrue(validate_cccd("079123456789"))
        self.assertFalse(validate_cccd("123"))

    def test_server_entrypoints_importable_headless(self) -> None:
        import server.main
        import server.gateway
        self.assertIsNotNone(server.main)
        self.assertIsNotNone(server.gateway)


if __name__ == "__main__":
    unittest.main()
