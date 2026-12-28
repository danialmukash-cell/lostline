"""Optional integration test. Use TEST_PG_URL with a disposable database."""

import os
import unittest
from uuid import uuid4

from agent.reports import Reports


@unittest.skipUnless(os.getenv("TEST_PG_URL"), "set TEST_PG_URL for the PostgreSQL test")
class PostgresQueue(unittest.TestCase):
    def test_reconnect_and_safe_updates(self):
        url = os.environ["TEST_PG_URL"]
        queue = Reports(url)
        key = uuid4().hex
        args = (key, "browser", "backpack", "Line 2", "rider's ? mark %", "B-024")
        try:
            code = queue.file(*args)
            other = Reports(url)
            self.assertEqual(code, other.file(*args))
            rows, count = other.recent(limit=1, status="pending", code=code)
            self.assertEqual(count, 1)
            self.assertEqual(rows[0]["clue"], args[4])
            self.assertTrue(other.update_status(code, "desk", previous="pending"))
            self.assertFalse(queue.update_status(code, "closed", previous="pending"))
            self.assertEqual(queue.status(code), "desk")
            self.assertEqual(other.recent(code=code)[1], 1)
        finally:
            with queue.connection() as conn:
                conn.execute("DELETE FROM reports WHERE session=%s", (key,))
