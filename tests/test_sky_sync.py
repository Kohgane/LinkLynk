import json
import unittest
from unittest.mock import MagicMock, patch

from flask import Flask

import acct_v1 as api


class SkySyncTest(unittest.TestCase):
    def setUp(self):
        self.entry = {"c": ["#123456", "#abcdef", "#112233"], "h": 17}
        self.data = {"sky_2026-12": json.dumps({"1": dict(self.entry, t="data:image/jpeg;base64,ABC")}),
                     "sky_last": "photo", "sky_bgimg": "background", "sky_q": "pending",
                     "sky_lang": "ko", "sky_theme": "data:image/jpeg;base64,XYZ", "game": "progress"}

    def test_filter(self):
        clean = api._sync_data("sky", self.data)
        self.assertEqual(set(clean), {"sky_lang", "sky_2026-12"})
        self.assertEqual(json.loads(clean["sky_2026-12"]), {"1": self.entry})
        self.assertEqual(api._sync_data("majak", self.data), {"game": "progress"})
        self.assertEqual(api._sync_data("sky", {"sky_2026-01": "{"}), {})

    def test_read_and_write(self):
        app = Flask(__name__)
        app.register_blueprint(api.ac_bp)
        conn = MagicMock()
        cur = conn.cursor.return_value.__enter__.return_value
        cur.fetchone.return_value = (self.data, 42)
        with patch.object(api, "_cn", return_value=conn), patch.object(api, "_uid", return_value=1):
            client = app.test_client()
            self.assertEqual(client.get("/api/acct/kv?app=sky").status_code, 409)
            clean = api._sync_data("sky", self.data)
            self.assertEqual(client.get("/api/acct/kv?app=sky&format=2").json["data"], clean)
            self.assertTrue(client.post("/api/acct/kv", json={"app": "sky", "data": self.data}).json["ok"])
            self.assertEqual(json.loads(cur.execute.call_args.args[1][2]), clean)
