"""Automated tests for the station-nearby restaurant database system."""

from __future__ import annotations

import io
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from wsgiref.simple_server import make_server

import app as web_app
import db


class DatabaseLayerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_restaurant.db"
        db.init_db(self.db_path)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_initial_stations_and_restaurants_seeded(self) -> None:
        stations = db.list_stations(self.db_path)
        self.assertGreaterEqual(len(stations), 10)
        names = {s["name"] for s in stations}
        self.assertIn("新宿", names)
        self.assertIn("渋谷", names)
        for st in stations:
            self.assertGreaterEqual(
                st["restaurant_count"],
                5,
                f"Expected at least 5 seeded restaurants for {st['name']}",
            )
            restaurants = db.list_restaurants(station_id=st["id"], db_path=self.db_path)
            self.assertGreaterEqual(len(restaurants), 5)
            for rest in restaurants:
                self.assertGreaterEqual(len(rest["reviews"]), 1)

        # Re-running init_db is idempotent
        before_total = len(db.list_restaurants(db_path=self.db_path))
        db.init_db(self.db_path)
        after_total = len(db.list_restaurants(db_path=self.db_path))
        self.assertEqual(before_total, after_total)

    def test_add_station_normalizes_suffix(self) -> None:
        st_id_1 = db.add_station("本郷三丁目駅", self.db_path)
        st_id_2 = db.add_station("本郷三丁目", self.db_path)
        self.assertEqual(st_id_1, st_id_2)
        station = db.get_station(st_id_1, self.db_path)
        self.assertIsNotNone(station)
        assert station is not None
        self.assertEqual(station["name"], "本郷三丁目")

    def test_add_and_filter_restaurants_by_station(self) -> None:
        stations = db.list_stations(self.db_path)
        shinjuku = next(s for s in stations if s["name"] == "新宿")
        shibuya = next(s for s in stations if s["name"] == "渋谷")

        initial_shinjuku = len(db.list_restaurants(station_id=shinjuku["id"], db_path=self.db_path))
        initial_shibuya = len(db.list_restaurants(station_id=shibuya["id"], db_path=self.db_path))
        initial_all = len(db.list_restaurants(db_path=self.db_path))

        db.add_restaurant_info(shinjuku["id"], "麺屋新規", "つけ麺が濃厚で美味しい", self.db_path)
        db.add_restaurant_info(shinjuku["id"], "麺屋新規", "チャーシューが厚切り", self.db_path)
        db.add_restaurant_info(shibuya["id"], "カフェ青葉", "パンケーキがふわふわ", self.db_path)

        shinjuku_list = db.list_restaurants(station_id=shinjuku["id"], db_path=self.db_path)
        self.assertEqual(len(shinjuku_list), initial_shinjuku + 1)
        added_shinjuku = next(r for r in shinjuku_list if r["restaurant_name"] == "麺屋新規")
        self.assertEqual(len(added_shinjuku["reviews"]), 2)

        shibuya_list = db.list_restaurants(station_id=shibuya["id"], db_path=self.db_path)
        self.assertEqual(len(shibuya_list), initial_shibuya + 1)
        self.assertTrue(any(r["restaurant_name"] == "カフェ青葉" for r in shibuya_list))

        all_list = db.list_restaurants(db_path=self.db_path)
        self.assertEqual(len(all_list), initial_all + 2)

    def test_delete_review_cleans_orphan_restaurant(self) -> None:
        stations = db.list_stations(self.db_path)
        tokyo_id = stations[0]["id"]
        initial_count = len(db.list_restaurants(tokyo_id, self.db_path))
        rev_id = db.add_restaurant_info(tokyo_id, "テスト食堂", "コスパ最高", self.db_path)
        self.assertEqual(len(db.list_restaurants(tokyo_id, self.db_path)), initial_count + 1)

        deleted_station = db.delete_review(rev_id, self.db_path)
        self.assertEqual(deleted_station, tokyo_id)
        self.assertEqual(len(db.list_restaurants(tokyo_id, self.db_path)), initial_count)


class WebIntegrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "web_test.db"
        wsgi_app = web_app.create_app(self.db_path)
        self.httpd = make_server(
            "127.0.0.1",
            0,
            wsgi_app,
            server_class=web_app.ThreadingWSGIServer,
        )
        self.port = self.httpd.server_port
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmpdir.cleanup()

    def test_index_and_static_css_and_health(self) -> None:
        with urllib.request.urlopen(f"{self.base_url}/") as resp:
            self.assertEqual(resp.status, 200)
            body = resp.read().decode("utf-8")
            self.assertIn("駅近レストランデータベース", body)
            self.assertIn("新宿駅", body)
            self.assertIn("というレストランは", body)

        with urllib.request.urlopen(f"{self.base_url}/static/style.css") as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/css", resp.headers.get("Content-Type", ""))

        with urllib.request.urlopen(f"{self.base_url}/health") as resp:
            self.assertEqual(resp.status, 200)
            self.assertEqual(resp.read(), b'{"status":"ok"}')

    def test_post_restaurant_and_filter_by_station(self) -> None:
        stations = db.list_stations(self.db_path)
        shinjuku = next(s for s in stations if s["name"] == "新宿")
        ikebukuro = next(s for s in stations if s["name"] == "池袋")

        # Register Shinjuku restaurant
        data = urllib.parse.urlencode(
            {
                "station_id": str(shinjuku["id"]),
                "restaurant_name": "ビストロ新宿亭",
                "description": "デミグラスハンバーグが絶品",
            }
        ).encode("utf-8")
        req = urllib.request.Request(f"{self.base_url}/restaurants", data=data, method="POST")
        with urllib.request.urlopen(req) as resp:
            self.assertEqual(resp.status, 200)
            html_text = resp.read().decode("utf-8")
            self.assertIn("「新宿駅」近くのレストラン一覧", html_text)
            self.assertIn("ビストロ新宿亭", html_text)
            self.assertIn("デミグラスハンバーグが絶品", html_text)

        # Register Ikebukuro restaurant
        initial_ikebukuro = ikebukuro["restaurant_count"]
        data2 = urllib.parse.urlencode(
            {
                "station_id": str(ikebukuro["id"]),
                "restaurant_name": "洋食キッチン太陽",
                "description": "オムライスが有名",
            }
        ).encode("utf-8")
        req2 = urllib.request.Request(f"{self.base_url}/restaurants", data=data2, method="POST")
        with urllib.request.urlopen(req2) as resp2:
            html_text2 = resp2.read().decode("utf-8")
            self.assertIn("「池袋駅」近くのレストラン一覧", html_text2)
            self.assertIn(f"{initial_ikebukuro + 1}件のレストラン", html_text2)
            self.assertIn("洋食キッチン太陽", html_text2)
            self.assertNotIn("ビストロ新宿亭", html_text2)

    def test_xss_escaping_and_validation_error(self) -> None:
        stations = db.list_stations(self.db_path)
        st_id = stations[0]["id"]

        # XSS payload should be escaped in HTML output
        xss_data = urllib.parse.urlencode(
            {
                "station_id": str(st_id),
                "restaurant_name": "<script>alert(1)</script>",
                "description": "<b>テスト</b>",
            }
        ).encode("utf-8")
        req = urllib.request.Request(f"{self.base_url}/restaurants", data=xss_data, method="POST")
        with urllib.request.urlopen(req) as resp:
            html_text = resp.read().decode("utf-8")
            self.assertNotIn("<script>alert(1)</script>", html_text)
            self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html_text)

        # Empty restaurant name should return HTTP 400
        bad_data = urllib.parse.urlencode(
            {
                "station_id": str(st_id),
                "restaurant_name": "   ",
                "description": "美味しい",
            }
        ).encode("utf-8")
        bad_req = urllib.request.Request(
            f"{self.base_url}/restaurants", data=bad_data, method="POST"
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(bad_req)
        self.assertEqual(ctx.exception.code, 400)
        err_body = ctx.exception.read().decode("utf-8")
        self.assertIn("レストラン名（△△）を入力してください", err_body)
        ctx.exception.close()

    def test_wsgi_direct_add_station(self) -> None:
        wsgi_app = web_app.create_app(self.db_path)
        payload = urllib.parse.urlencode({"station_name": "秋津駅"}).encode("utf-8")
        captured: dict[str, object] = {}

        def start_response(status: str, headers: list[tuple[str, str]]) -> None:
            captured["status"] = status
            captured["headers"] = dict(headers)

        environ = {
            "REQUEST_METHOD": "POST",
            "PATH_INFO": "/stations",
            "QUERY_STRING": "",
            "CONTENT_LENGTH": str(len(payload)),
            "wsgi.input": io.BytesIO(payload),
        }
        list(wsgi_app(environ, start_response))
        self.assertEqual(captured["status"], "303 See Other")


if __name__ == "__main__":
    unittest.main()
