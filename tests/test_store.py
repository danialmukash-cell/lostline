"""The local queue when many callers confirm at once."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from agent.reports import Reports


class Store(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "queue.sqlite3"
        self.reports = Reports(self.path)

    def file(self, session, item="hat", clue=""):
        return self.reports.file(session, "phone", item, "Line 1", clue, None)

    def test_forty_callers_at_the_same_moment(self):
        with ThreadPoolExecutor(40) as pool:
            codes = list(pool.map(lambda n: self.file(f"call-{n}"), range(40)))
        self.assertEqual(len(set(codes)), 40)
        self.assertEqual(self.reports.recent(1)[1], 40)

    def test_two_processes_share_the_queue(self):
        other = Reports(self.path)
        with ThreadPoolExecutor(8) as pool:
            jobs = [
                pool.submit(r.file, f"{n}-{i}", "phone", "hat", "Line 1", "", None)
                for n in range(8)
                for i, r in enumerate((self.reports, other))
            ]
            self.assertEqual(len({j.result() for j in jobs}), 16)

    def test_a_repeated_save_is_one_report_but_another_item_is_not_lost(self):
        first = self.file("same call")
        self.assertEqual(self.file("same call"), first)
        second = self.file("same call", "umbrella", "a duck")
        self.assertNotEqual(second, first)
        self.assertEqual(self.file("same call", "umbrella", "a duck"), second)
        self.assertEqual(self.file("same call"), first)
        self.assertEqual(self.reports.recent()[1], 2)


if __name__ == "__main__":
    unittest.main()
