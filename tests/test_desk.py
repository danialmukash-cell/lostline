"""The staff queue: nothing is hidden by newer reports, and every report can be found."""

import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from app import build
from fastapi.testclient import TestClient


class Queue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        app = build(Path(cls.temp.name) / "desk.sqlite3", "", "", desk_password="test-desk")
        cls.client = cls.enterClassContext(TestClient(app))
        store = app.state.reports
        cls.old = [store.file(f"old{i}", "phone", "umbrella", "Line 1", "", None) for i in range(3)]
        newer = [
            (f"new{i}", str(20_000_000 + i), "2099-01-01T00:00:00+00:00", "web", "scarf", "Bus 38")
            for i in range(105)
        ]
        with closing(sqlite3.connect(store.path)) as db, db:
            db.executemany(
                "INSERT INTO reports(session,code,created,source,item,route,status) "
                "VALUES(?,?,?,?,?,?,'closed')",
                newer,
            )

    def get(self, query=""):
        response = self.client.get("/desk/api/reports" + query, auth=("desk", "test-desk"))
        self.assertEqual(response.status_code, 200)
        return response

    def test_older_pending_reports_stay_visible(self):
        response = self.get("?status=pending")
        self.assertEqual({r["code"] for r in response.json()}, set(self.old))
        self.assertEqual(response.headers["x-total-count"], "3")

    def test_a_long_list_says_how_many_there_are(self):
        response = self.get("?status=closed")
        self.assertEqual(len(response.json()), 100)
        self.assertEqual(response.headers["x-total-count"], "105")

    def test_any_report_is_found_by_its_reference(self):
        found = self.get(f"?code={self.old[0]}").json()
        self.assertEqual([r["code"] for r in found], [self.old[0]])
        self.assertEqual(self.get("?code=00000000").json(), [])

    def test_bad_filters_are_refused(self):
        for query in ("?status=lost", "?code=12", "?code=1234567a"):
            with self.subTest(query):
                response = self.client.get("/desk/api/reports" + query, auth=("desk", "test-desk"))
                self.assertEqual(response.status_code, 422)

    def test_the_picture_has_its_type(self):
        response = self.client.get("/static/assets/transit.webp")
        self.assertEqual(response.headers["content-type"], "image/webp")
        self.assertLess(len(response.content), 200_000)
