"""Shared pieces for the offline checks. All calls and identities are fictional."""

import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from agent.dialogue import Call
from agent.reports import Reports
from agent.search import Finder

BAG = "I left my orange backpack on Line 2."
DINO = "A little green dinosaur hangs from the zipper."
QUESTION = "Should I file a report for your"
FINDER = Finder()


class Conversation(unittest.TestCase):
    """Plays whole conversations with the engine that both channels use."""

    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.reports = Reports(Path(cls.temp.name) / "talk.sqlite3")

    def talk(self, *lines, source="phone"):
        call = Call(FINDER, self.reports, source)
        call.replies = [call.turn(line) for line in lines]
        call.last_reply = call.replies[-1] if lines else ""
        return call

    def rows(self, call):
        with closing(sqlite3.connect(self.reports.path)) as db:
            return db.execute(
                "SELECT item,route,clue,lead FROM reports WHERE session LIKE ?",
                (call.session + "%",),
            ).fetchall()

    def count(self):
        with closing(sqlite3.connect(self.reports.path)) as db:
            return db.execute("SELECT count(*) FROM reports").fetchone()[0]
