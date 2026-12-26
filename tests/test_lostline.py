"""Offline system checks. All calls, identities and credentials are fictional."""

import asyncio
import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from agent.dialogue import HELLO, STATUS, Call
from app import build, serve_phone
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from twilio.request_validator import RequestValidator

BASE = "https://rail.example.invalid"
TOKEN = "test-only-placeholder"
SIGN = RequestValidator(TOKEN)
BAG = "I left my orange backpack on Line 2."
DINO = "A little green dinosaur hangs from the zipper."


class LostlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.db = Path(cls.temp.name) / "test.sqlite3"
        cls.app = build(cls.db, BASE, TOKEN, desk_password="test-desk-password")
        cls.client = cls.enterClassContext(TestClient(cls.app))

    def setUp(self):
        self.call = Call(self.app.state.finder, self.app.state.reports)

    def rows(self):
        db = sqlite3.connect(self.db)
        try:
            return db.execute(
                "SELECT code,lead FROM reports WHERE session=?", (self.call.session,)
            ).fetchall()
        finally:
            db.close()

    def test_two_similar_bags_and_no_details_in_reply(self):
        f = self.call.finder
        self.assertEqual(f.find("backpack", "orange", "Line 2").possible, 2)
        initial = self.call.turn(BAG)
        self.assertIn("similar", initial)
        self.assertNotIn("guitar", initial)
        self.assertNotIn("dinosaur", initial)
        self.call.turn("A tiny green T-rex toy attached to the zip.")
        self.assertEqual(self.call.lead, "B-024")
        self.assertNotIn("B-024", str(self.call.view()))
        self.assertEqual(self.rows(), [])
        self.call.turn("Yes, but wait.")
        self.assertEqual(self.rows(), [])
        self.call.turn("Yes, please.")
        self.assertEqual(self.call.stage, "done")
        self.assertEqual(self.call.turn("repeat"), self.call.turn("Yes"))
        self.assertEqual(self.rows(), [(self.call.code, "B-024")])

    def test_one_breath(self):
        self.call.turn("I lost an orange rucksack on line two with a black guitar pin on the flap.")
        self.assertEqual(self.call.lead, "B-036")
        self.assertEqual(self.call.stage, "confirm")

    def test_same_turn_correction_keeps_item(self):
        self.call.turn("I left my orange backpack on line one, sorry, actually line two.")
        self.assertEqual(self.call.label, "orange backpack")
        self.assertEqual(self.call.route, "Line 2")
        self.assertEqual(self.call.stage, "detail")

    def test_voice_status_in_parts_through_relay(self):
        self.call.turn(BAG)
        self.call.turn(DINO)
        self.call.turn("Yes")
        code = self.call.code
        self.call.reports.update_status(code, "desk")
        names = "oh one two three four five six seven eight nine".split()
        first = " ".join(names[int(d)] for d in code[:4])
        headers = {
            "X-Twilio-Signature": SIGN.compute_signature("wss://rail.example.invalid/relay", {})
        }
        with self.client.websocket_connect("/relay", headers=headers) as ws:
            ws.send_json({"type": "setup", "callSid": "CA_spoken_status"})
            for phrase, expected in [
                ("Check my report", "eight digits"),
                (first, "remaining 4"),
                (code[4:], STATUS["desk"]),
                ("Repeat", STATUS["desk"]),
                ("My reference number is " + code, STATUS["desk"]),
            ]:
                ws.send_json({"type": "prompt", "last": True, "voicePrompt": phrase})
                reply = ws.receive_json()["token"]
                self.assertIn(expected, reply)
                self.assertNotIn("dinosaur", reply)
                self.assertNotIn("B-024", reply)

    def test_reference_restart_and_limit(self):
        self.call.turn("Check status")
        self.call.turn("one oh two")
        self.assertEqual(self.call.partial_reference, "102")
        self.call.turn("Start over")
        self.assertEqual(self.call.partial_reference, "")
        self.assertIn("too many", self.call.turn("123456789"))
        self.call.turn("New report")
        self.assertEqual(self.call.stage, "item")
        for _ in range(4):
            self.call.turn("12345678")
        self.call.turn("Start over")
        self.assertIn("limit", self.call.turn("12345678"))
        self.assertEqual(self.rows(), [])

    def test_abandon_lookup_and_describe_a_loss(self):
        self.call.turn("Check status")
        self.call.turn("two three")
        self.call.turn(BAG)
        self.assertEqual(self.call.partial_reference, "")
        self.assertEqual(self.call.stage, "detail")

    def test_ambiguous_bag_and_conflicting_color(self):
        self.call.turn("I forgot an orange bag on line two")
        self.assertEqual(self.call.stage, "item")
        self.call.turn("A backpack")
        self.assertEqual(self.call.label, "orange backpack")
        self.assertEqual(self.call.stage, "detail")
        self.call.turn("A yellow dinosaur zipper pull")
        self.assertIsNone(self.call.lead)
        self.call.turn("A green toy dinosaur on the zipper")
        self.assertEqual(self.call.lead, "B-024")

    def test_novel_paraphrase_classified_by_minilm(self):
        self.call.turn("I forgot my schoolbag on Line 2")
        self.assertEqual(self.call.item, "backpack")
        self.assertEqual(self.call.stage, "detail")

    def test_missing_item_and_route(self):
        self.call.turn("I lost something")
        self.assertEqual(self.call.stage, "item")
        self.call.turn("My umbrella")
        self.assertEqual(self.call.stage, "route")
        self.call.turn("one")
        self.call.turn("The wooden handle looks like a duck.")
        self.assertEqual(self.call.lead, "U-053")

    def test_negative_and_weak_evidence(self):
        self.call.turn(BAG)
        self.call.turn("It doesn't have a green dinosaur on the zipper.")
        self.assertIsNone(self.call.lead)
        self.call.turn("a silver microphone")
        self.assertIsNone(self.call.lead)
        self.assertEqual(self.call.stage, "confirm")
        self.call.turn("Cancel")
        self.assertEqual(self.call.stage, "cancelled")
        self.assertEqual(self.rows(), [])

    def test_correction_invalidates_old_lead(self):
        self.call.turn(BAG)
        self.call.turn(DINO)
        self.call.turn("Actually, Line one, not line two")
        self.assertEqual(self.call.route, "Line 1")
        self.assertIsNone(self.call.lead)
        self.call.turn("I meant line two")
        self.assertEqual(self.call.lead, "B-024")
        self.call.turn("No, wait, actually I lost my blue umbrella on Line 1.")
        self.assertEqual(self.call.label, "blue umbrella")
        self.assertFalse(self.call.clue)
        self.assertIsNone(self.call.lead)

    def test_no_match_can_file_and_status(self):
        self.call.turn("I lost a purple scarf on the bus 38.")
        self.assertEqual(self.call.stage, "confirm")
        self.assertIsNone(self.call.lead)
        self.call.turn("yes")
        self.assertEqual(self.call.lookup(self.call.code), STATUS["pending"])
        self.assertNotIn("scarf", self.call.lookup(self.call.code))

    def test_skip_and_sensitive_text(self):
        self.call.turn("I left my phone")
        self.call.turn("my password is 09876543")
        self.assertEqual(self.call.stage, "route")
        self.call.turn("skip")
        self.assertEqual(self.call.route, "Unknown")
        self.assertFalse(self.call.clue)
        self.call.turn("no")
        self.assertEqual(self.rows(), [])

    def test_unsupported_item_and_no_consent(self):
        self.call.turn("I lost my violin on Bus 12")
        self.assertEqual(self.call.stage, "confirm")
        self.call.turn("yes but not today")
        self.assertEqual(self.rows(), [])

    def test_same_session_idempotent(self):
        r = self.call.reports
        args = (self.call.session, "phone", "orange backpack", "Line 2", DINO, "B-024")
        a, b = r.file(*args), r.file(*args)
        self.assertEqual(a, b)
        self.assertEqual(len(self.rows()), 1)

    def test_webhook_signatures_and_twiml(self):
        data = {"CallSid": "CA_test", "From": "+15550102030", "To": "+15550103040"}
        self.assertEqual(self.client.post("/voice", data=data).status_code, 403)
        headers = {"X-Twilio-Signature": SIGN.compute_signature(BASE + "/voice", data)}
        bad = self.client.post("/voice", data={**data, "CallSid": "wrong"}, headers=headers)
        self.assertEqual(bad.status_code, 403)
        good = self.client.post("/voice", data=data, headers=headers)
        relay = ET.fromstring(good.content).find("./Connect/ConversationRelay")
        self.assertEqual(relay.get("url"), "wss://rail.example.invalid/relay")
        self.assertEqual(relay.get("interruptible"), "any")
        self.assertEqual(relay.get("reportInputDuringAgentSpeech"), "any")
        self.assertEqual(relay.get("dtmfDetection"), "true")

    def test_unsigned_and_cross_origin_blocked(self):
        for route in ["/relay", "/demo"]:
            with self.assertRaises(WebSocketDisconnect):
                with self.client.websocket_connect(
                    route, headers={"Origin": "https://other.example.invalid"}
                ):
                    pass

    def test_browser_ws_samples(self):
        for desc, detail in [
            (BAG, DINO),
            ("I lost my headphones on Bus 12.", "There’s red tape on the left ear cup."),
            ("I forgot my blue umbrella on Line 1.", "The wooden handle looks like a duck."),
        ]:
            with (
                self.subTest(item=desc),
                self.client.websocket_connect(
                    "/demo", headers={"origin": "http://testserver"}
                ) as ws,
            ):
                self.assertEqual(ws.receive_json()["message"], HELLO)
                for text, phase in [(desc, "detail"), (detail, "confirm"), ("yes", "done")]:
                    ws.send_json({"text": text})
                    result = ws.receive_json()
                    self.assertEqual(result["phase"], phase)
                self.assertTrue(result["review"])
                self.assertRegex(result["code"], r"^\d{8}$")
                ws.send_json({"status": result["code"]})
                self.assertEqual(ws.receive_json()["message"], STATUS["pending"])

    def test_phone_setup_partial_interrupt_and_callback(self):
        headers = {
            "X-Twilio-Signature": SIGN.compute_signature("wss://rail.example.invalid/relay", {})
        }
        with self.client.websocket_connect("/relay", headers=headers) as ws:
            ws.send_json({"type": "setup", "callSid": "CA_demo_01", "sessionId": "VX1"})
            ws.send_json({"type": "prompt", "last": False, "voicePrompt": "I lost a cat"})
            ws.send_json({"type": "prompt", "last": True, "voicePrompt": BAG})
            answer = ws.receive_json()
            self.assertIn("similar", answer["token"])
            self.assertTrue(answer["interruptible"])
            ws.send_json({"type": "interrupt", "utteranceUntilInterrupt": "I found"})
            for text, want in [
                ("Actually line 1", "Line 1"),
                ("Sorry, line two", "similar"),
                (DINO, "possible match"),
                ("Yes please", "reference"),
            ]:
                ws.send_json({"type": "prompt", "last": True, "voicePrompt": text})
                answer = ws.receive_json()
                self.assertTrue(answer["last"])
                self.assertIn(want, answer["token"])
            code = "".join(ch for ch in answer["token"] if ch.isdigit())
            self.assertEqual(len(code), 8)
        with self.client.websocket_connect("/relay", headers=headers) as ws:
            ws.send_json({"type": "setup", "callSid": "CA_demo_02"})
            for digit in code:
                ws.send_json({"type": "dtmf", "digit": digit})
            self.assertEqual(ws.receive_json()["token"], STATUS["pending"])

    def test_interrupt_suppresses_queued_speech(self):
        class Stream:
            def __init__(self):
                self.replies = []
                self.done = asyncio.Event()
                self.frames = iter(
                    [
                        {"type": "prompt", "voicePrompt": BAG, "last": True},
                        {"type": "interrupt"},
                        {"type": "prompt", "voicePrompt": "Actually line one", "last": True},
                    ]
                )

            async def receive_json(self):
                msg = next(self.frames, None)
                if msg:
                    return msg
                await self.done.wait()
                return {"type": "error"}

            async def send_json(self, m):
                self.replies.append(m["token"])
                self.done.set()

            async def close(self):
                pass

        async def exercise():
            s = Stream()
            await asyncio.wait_for(serve_phone(s, self.call), 3)
            self.assertEqual(len(s.replies), 1)
            self.assertIn("Line 1", s.replies[0])

        asyncio.run(exercise())

    def test_no_phone_credentials(self):
        client = TestClient(build(self.db, "", ""))
        self.assertEqual(client.post("/voice").status_code, 503)
        self.assertFalse(client.get("/health").json()["phoneConfigured"])

    def test_staff_queue_requires_login_and_updates_caller_status(self):
        auth = ("desk", "test-desk-password")
        self.call.turn(BAG)
        self.call.turn(DINO)
        self.call.turn("yes")
        self.assertEqual(self.client.get("/desk").status_code, 401)
        self.assertEqual(
            self.client.get("/desk/api/reports", auth=("desk", "wrong")).status_code, 401
        )
        self.assertEqual(self.client.get("/desk", auth=auth).status_code, 200)
        response = self.client.get("/desk/api/reports", auth=auth)
        self.assertEqual(response.headers["cache-control"], "no-store")
        found = next(report for report in response.json() if report["code"] == self.call.code)
        self.assertEqual(found["lead"], "B-024")
        self.assertEqual(found["clue"], DINO)
        self.assertIn("dinosaur", found["inventoryMark"])
        self.assertNotIn("inventoryMark", self.call.view())
        route = f"/desk/api/reports/{self.call.code}"
        self.assertEqual(
            self.client.patch(route, json={"previous": "pending", "status": "desk"}).status_code,
            401,
        )
        self.assertEqual(
            self.client.patch(
                route, auth=auth, json={"previous": "pending", "status": "desk"}
            ).status_code,
            200,
        )
        self.assertEqual(self.call.lookup(self.call.code), STATUS["desk"])
        self.assertEqual(
            self.client.patch(
                route, auth=auth, json={"previous": "pending", "status": "closed"}
            ).status_code,
            409,
        )
        self.assertEqual(self.call.lookup(self.call.code), STATUS["desk"])

    def test_staff_queue_disabled_without_password(self):
        with TestClient(build(self.db, BASE, TOKEN, desk_password="")) as client:
            self.assertEqual(client.get("/desk").status_code, 404)
