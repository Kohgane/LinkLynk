import unittest
from unittest.mock import MagicMock, patch

from flask import Flask
import cctv_v1 as api


class CCTVRoleTests(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)
        app.register_blueprint(api.cctv_bp)
        self.client = app.test_client()
        self.review = {"id": 7, "via": "review", "status": "ok"}
        patcher = patch.object(api, "_cn", return_value=MagicMock())
        self.db = patcher.start()
        self.addCleanup(patcher.stop)
        patcher = patch.object(api, "_user", return_value=self.review)
        self.user = patcher.start()
        self.addCleanup(patcher.stop)

    def test_privileged_operations_forbidden(self):
        for method, path in [("GET", "invite"), ("POST", "invite"),
                             ("POST", "priv"), ("DELETE", "priv/1")]:
            with self.subTest(method=method, path=path):
                r = self.client.open("/cctv/api/" + path, method=method)
                self.assertEqual(r.status_code, 403)
        self.db.assert_not_called()

    def test_public_map_and_account_deletion(self):
        self.assertEqual(self.client.get("/cctv/api/me").json["status"], "public")
        with self.client.application.test_request_context(), patch.object(api, "_ANON", {}):
            user, error = api._viewer()
            self.assertIsNone(error)
            self.assertTrue(user["anon"])
        self.assertTrue(self.client.post("/cctv/api/delete").json["ok"])

    def test_only_approved_investigators(self):
        for via in ("mail", "invite"):
            self.user.return_value = {"via": via, "status": "ok", "id": 2}
            self.assertEqual(api._need_ok(), (self.user.return_value, None))
            self.assertEqual(api._viewer(), (self.user.return_value, None))
        for status in ("held", "verify", "blocked", "pending"):
            self.assertFalse(api._investigator({"via": "mail", "status": status}))
        self.assertFalse(api._investigator({"status": "ok", "via": None}))

    def test_registration_no_longer_uses_review_setting(self):
        with patch.object(api, "_kv") as settings:
            r = self.client.post("/cctv/api/apply", json=dict(
                name="Test", org="Test", rnk="Test", email="demo@example.org",
                phone="000", invite="NOTAREALCODE", agree=True))
            self.assertFalse(r.json["ok"])
            settings.assert_not_called()
            self.db.assert_not_called()
