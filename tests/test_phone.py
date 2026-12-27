"""The phone line over time: silence, keys with pauses, interruptions and hanging up."""

import asyncio
import sqlite3
import time
import unittest
from unittest import mock
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

from agent.dialogue import STATUS
from agent.phone import Timing, serve_phone
from app import build
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from support import BAG, DINO, QUESTION, Conversation
from twilio.request_validator import RequestValidator

BASE = "https://rail.example.invalid"
TOKEN = "test-only-placeholder"
SIGN = RequestValidator(TOKEN)
ORIGIN = {"origin": "http://testserver"}


class Line:
    """Stands in for Twilio: frames go in with real pauses, replies are collected."""

    def __init__(self):
        self.frames = asyncio.Queue()
        self.sent = []
        self.closed = False

    async def receive_json(self):
        frame = await self.frames.get()
        if frame is None:
            raise WebSocketDisconnect(1000)
        return frame

    async def send_json(self, message):
        if self.closed:
            raise RuntimeError("The socket is closed.")
        self.sent.append(message)

    async def close(self, code=1000):
        self.closed = True
        self.frames.put_nowait(None)

    @property
    def heard(self):
        return [m["token"] for m in self.sent if m["type"] == "text"]

    @property
    def ended(self):
        return any(m["type"] == "end" for m in self.sent)

    def frame(self, **data):
        self.frames.put_nowait(data)

    def speak(self, text):
        self.frame(type="prompt", voicePrompt=text, last=True)

    async def say(self, text):
        """Say it and wait for the answer."""
        return await self.answer(lambda: self.speak(text))

    async def keys(self, digits, gap=0.01):
        for digit in digits:
            self.frame(type="dtmf", digit=digit)
            await asyncio.sleep(gap)

    async def answer(self, action=None, timeout=5):
        before = len(self.sent)
        if action:
            action()
        await self.until(lambda: len(self.sent) > before, timeout)
        return self.heard[-1]

    async def until(self, ready, timeout=5):
        async with asyncio.timeout(timeout):
            while not ready():
                await asyncio.sleep(0.005)


class PhoneLine(Conversation):
    def play(self, script, **timing):
        """Runs an async script against a live line and returns (line, call)."""
        call = self.talk()
        defaults = {"silence": 60, "key_gap": 0.15, "key_pause": 60, "route_pause": 60}
        timing = Timing(**{**defaults, "per_letter": 0, "farewell": 0.05, **timing})

        async def run():
            line = Line()
            server = asyncio.create_task(serve_phone(line, call, timing))
            try:
                await script(line)
                line.frames.put_nowait(None)
                await asyncio.wait_for(server, 5)
            finally:
                server.cancel()
            return line

        return asyncio.run(run()), call

    def filed(self):
        call = self.talk(BAG, DINO, "yes")
        self.assertEqual(call.stage, "done")
        return call.code


class Silence(PhoneLine):
    def test_a_silent_caller_is_asked_twice_and_then_released(self):
        async def script(line):
            await line.say(BAG)
            await line.until(lambda: line.closed)

        line, _ = self.play(script, silence=0.2)
        first, *nudges, bye = line.heard
        self.assertEqual(len(nudges), 2)
        for nudge in nudges:
            self.assertIn("still there", nudge)
            self.assertIn("one detail", nudge)
        self.assertIn("Goodbye", bye)
        self.assertIn("filed", bye)
        self.assertEqual(line.sent[-1], {"type": "end"})

    def test_an_answer_starts_the_count_again(self):
        async def script(line):
            await line.say(BAG)
            for _ in range(3):
                self.assertIn("still there", await line.answer())
                await line.say("What was that?")
            self.assertFalse(line.ended)

        self.play(script, silence=0.2)

    def test_silence_at_the_last_question_files_nothing(self):
        before = self.count()

        async def script(line):
            await line.say(BAG)
            await line.say(DINO)
            await line.until(lambda: line.closed)

        self.play(script, silence=0.15)
        self.assertEqual(self.count(), before)


class HangingUp(PhoneLine):
    def test_goodbye_after_filing_ends_the_call(self):
        async def script(line):
            for text in (BAG, DINO, "Yes, please."):
                await line.say(text)
            self.assertIn("Goodbye", await line.say("Thank you, goodbye."))
            self.assertFalse(line.ended)
            await line.until(lambda: line.closed)

        line, _ = self.play(script, farewell=0.1)
        self.assertEqual(line.sent[-1], {"type": "end"})

    def test_a_last_word_keeps_the_line_open(self):
        async def script(line):
            for text in (BAG, DINO, "Yes, please.", "Goodbye."):
                await line.say(text)
            self.assertIn("reference", await line.say("Wait, can you repeat the number?"))
            await asyncio.sleep(0.4)
            self.assertFalse(line.ended)

        self.play(script, farewell=0.2)

    def test_hanging_up_right_after_yes_still_files(self):
        async def script(line):
            for text in (BAG, DINO):
                await line.say(text)
            line.speak("Yes.")

        _, call = self.play(script)
        self.assertEqual(len(self.rows(call)), 1)

    def test_speaking_over_the_goodbye_keeps_the_line_open(self):
        async def script(line):
            for text in (BAG, DINO, "Yes.", "That's all, thanks."):
                await line.say(text)
            line.frame(type="interrupt", utteranceUntilInterrupt="Keep your reference")
            await asyncio.sleep(0.3)
            self.assertFalse(line.closed)
            self.assertIn("reference is", await line.say("Wait, can you repeat the number?"))

        self.play(script, regret=2)

    def test_noise_over_the_goodbye_still_ends_the_call(self):
        async def script(line):
            for text in (BAG, DINO, "Yes.", "Goodbye."):
                await line.say(text)
            line.frame(type="interrupt", utteranceUntilInterrupt="Keep")
            await line.until(lambda: line.closed, 2)

        line, _ = self.play(script, regret=0.2)
        self.assertTrue(line.ended)


class Keys(PhoneLine):
    def test_a_doubled_key_does_not_spoil_the_next_try(self):
        code = self.filed()

        async def script(line):
            await line.keys(code[0] + code)
            await line.until(lambda: line.heard)
            self.assertIn("couldn’t find", line.heard[-1])
            await asyncio.sleep(0.3)
            await line.keys(code)
            await line.until(lambda: len(line.heard) == 2)
            self.assertIn(STATUS["pending"], line.heard[-1])

        self.play(script)

    def test_a_wrong_number_can_be_dialled_again_at_once(self):
        code = self.filed()
        wrong = code[:7] + str((int(code[7]) + 1) % 10)

        async def script(line):
            for pause in (0, 0.1, 0.35):
                before = len(line.sent)
                await line.keys(wrong, gap=0.01)
                await line.until(lambda: len(line.sent) > before)
                await asyncio.sleep(pause)
                before = len(line.sent)
                await line.keys(code, gap=0.04)
                await line.until(lambda: len(line.sent) > before, 2)
                self.assertEqual(line.heard[-1], STATUS["pending"], pause)
                await asyncio.sleep(0.5)

        self.play(script, key_gap=0.4)

    def test_a_pause_says_how_many_digits_came_in(self):
        code = self.filed()

        async def script(line):
            await line.keys("0")
            hint = await line.answer()
            self.assertIn("1 digit", hint)
            self.assertIn("star", hint)
            await line.answer(lambda: line.frame(type="dtmf", digit="*"))
            await line.keys(code)
            await line.until(lambda: len(line.heard) == 3)
            self.assertIn(STATUS["pending"], line.heard[-1])

        self.play(script, key_pause=0.2)

    def test_the_hint_waits_while_the_caller_says_the_rest(self):
        code = self.filed()

        async def script(line):
            await line.keys(code[:4])
            for _ in range(5):
                line.frame(type="prompt", voicePrompt="and then", last=False)
                await asyncio.sleep(0.1)
            self.assertEqual(line.heard, [])
            line.speak(" ".join(code[4:]))
            await line.until(lambda: line.heard)
            self.assertEqual(line.heard, [STATUS["pending"]])

        self.play(script, key_pause=0.2)

    def test_slow_keys_after_the_hint_complete_the_reference(self):
        code = self.filed()

        async def script(line):
            await line.keys(code[:7] + "#")
            await line.until(lambda: line.heard)
            self.assertIn("7 digits", line.heard[-1])
            await line.keys(code[7])
            await line.until(lambda: len(line.heard) == 2)
            self.assertIn(STATUS["pending"], line.heard[-1])

        self.play(script)

    def test_voice_and_keys_make_one_reference(self):
        code = self.filed()

        async def halves(line):
            await line.say("Check my report.")
            await line.say(" ".join(code[:4]))
            await line.keys(code[4:] + "#")
            await line.until(lambda: len(line.heard) == 3)
            self.assertIn(STATUS["pending"], line.heard[-1])

        async def keys_first(line):
            await line.say("Check my report.")
            await line.keys(code[:4])
            self.assertIn(STATUS["pending"], await line.say(" ".join(code[4:])))

        async def full_after_half(line):
            await line.say("Check my report.")
            await line.say(" ".join(code[:4]))
            await line.keys(code)
            await line.until(lambda: len(line.heard) == 3)
            self.assertIn(STATUS["pending"], line.heard[-1])

        for script in (halves, keys_first, full_after_half):
            with self.subTest(script.__name__):
                self.play(script)

    def test_keys_can_name_the_route(self):
        async def script(line):
            await line.say("I lost my black headphones.")
            await line.keys("12")
            self.assertIn("one detail", await line.answer())

        _, call = self.play(script, route_pause=0.15)
        self.assertEqual(call.route, "Bus 12")

    def test_keys_at_the_last_question_bring_the_question_back(self):
        code = self.filed()

        async def script(line):
            await line.say(BAG)
            await line.say(DINO)
            await line.keys(code)
            await line.until(lambda: len(line.heard) == 3)
            self.assertIn(STATUS["pending"], line.heard[-1])
            self.assertIn(QUESTION, line.heard[-1])
            await line.answer(lambda: line.frame(type="dtmf", digit="*"))
            self.assertIn(QUESTION, line.heard[-1])

        _, call = self.play(script)
        self.assertEqual(self.rows(call), [])


class Interruptions(PhoneLine):
    def test_a_yes_before_the_question_was_sent_does_not_file(self):
        async def script(line):
            await line.say(BAG)
            line.speak(DINO)
            line.speak("Yeah.")
            await line.until(lambda: len(line.heard) == 2)
            self.assertIn(QUESTION, line.heard[-1])
            self.assertEqual(self.rows(call), [])
            self.assertIn("reference", await line.say("Yes."))

        call = self.talk()
        self.play_with(call, script)
        self.assertEqual(len(self.rows(call)), 1)

    def test_a_question_that_was_cut_off_is_asked_again(self):
        async def script(line):
            await line.say(BAG)
            await line.say(DINO)
            line.frame(type="interrupt", utteranceUntilInterrupt="I have a possible")
            self.assertIn(QUESTION, await line.say("Yeah."))
            line.frame(
                type="interrupt",
                utteranceUntilInterrupt="I have a possible match. Staff will need to verify it. "
                "Should I file a report for your orange",
            )
            self.assertIn("reference", await line.say("Yeah."))

        _, call = self.play(script)
        self.assertEqual(len(self.rows(call)), 1)

    def test_the_reference_is_spoken_even_if_the_caller_coughs(self):
        call = self.talk()
        reports = call.reports

        class Slow:
            status = staticmethod(reports.status)

            @staticmethod
            def file(*report):
                time.sleep(0.3)
                return reports.file(*report)

        async def script(line):
            await line.say(BAG)
            await line.say(DINO)
            line.speak("Yes.")
            await asyncio.sleep(0.15)
            line.frame(type="interrupt", utteranceUntilInterrupt="")
            await line.until(lambda: len(line.heard) == 3)
            self.assertIn("reference", line.heard[-1])

        call.reports = Slow
        self.play_with(call, script)

    def play_with(self, call, script):
        talk, self.talk = self.talk, lambda: call
        try:
            return self.play(script)
        finally:
            self.talk = talk

    def test_noise_does_not_leave_the_caller_in_silence(self):
        async def script(line):
            question = await line.say(BAG)
            line.frame(type="interrupt", utteranceUntilInterrupt="I found a")
            self.assertEqual(await line.answer(timeout=2), question)

        self.play(script, cut=0.1)

    def test_an_answer_held_back_by_noise_still_comes(self):
        async def script(line):
            await line.say(BAG)
            line.speak(DINO)
            line.frame(type="interrupt", utteranceUntilInterrupt="")
            self.assertIn(QUESTION, await line.answer(timeout=2))

        self.play(script, cut=0.1)

    def test_a_long_answer_is_not_talked_over(self):
        async def script(line):
            await line.say(BAG)
            line.frame(type="interrupt", utteranceUntilInterrupt="I found a few")
            for _ in range(5):
                await asyncio.sleep(0.06)
                line.frame(type="prompt", voicePrompt="it has a small", last=False)
            before = len(line.heard)
            self.assertIn(QUESTION, await line.say(DINO))
            self.assertEqual(len(line.heard), before + 1)

        self.play(script, cut=0.15)
        self.assertGreaterEqual(Timing().cut, 8)

    def test_endless_noise_falls_back_to_silence(self):
        async def script(line):
            await line.say(BAG)
            for _ in range(8):
                line.frame(type="interrupt", utteranceUntilInterrupt="")
                await asyncio.sleep(0.05)
            self.assertLessEqual(len(line.heard), 5)

        self.play(script, cut=0.02)

    def test_other_replies_do_not_push_the_reference_out(self):
        async def script(line):
            for text in (BAG, DINO, "Yes."):
                await line.say(text)
            await line.say("Thank you.")

        line, _ = self.play(script)
        self.assertFalse(line.sent[-2]["preemptible"])
        self.assertTrue(line.sent[-1]["preemptible"])

    def test_a_reference_that_was_cut_off_is_said_before_goodbye(self):
        async def script(line):
            for text in (BAG, DINO, "Yes."):
                await line.say(text)
            line.frame(type="interrupt", utteranceUntilInterrupt="Filed for staff")
            await line.say("Thanks, bye.")

        line, call = self.play(script)
        self.assertIn(call.spell(call.code), line.heard[-1])


class RoughEdges(PhoneLine):
    def test_an_error_frame_does_not_hang_up(self):
        async def script(line):
            await line.say(BAG)
            with self.assertLogs("lostline", "WARNING") as log:
                line.frame(type="error", description="Invalid message")
                self.assertIn("possible match", await line.say(DINO))
            self.assertIn("Invalid message", log.output[0])
            with self.assertLogs("lostline", "WARNING"):
                for _ in range(5):
                    line.frame(type="error", description="Invalid message")
                await line.until(lambda: line.closed)

        self.play(script)

    def test_a_burst_of_speech_is_answered_once(self):
        async def script(line):
            for _ in range(30):
                line.speak("Hello?")
            self.assertIn("backpack", await line.say("I left my backpack on the train."))

        self.play(script)

    def test_frames_that_are_not_objects_are_ignored(self):
        async def script(line):
            for frame in ([], "text", 5, {"type": "prompt", "last": True, "voicePrompt": 7}):
                line.frames.put_nowait(frame)
            self.assertIn("similar", await line.say(BAG))

        self.play(script)

    def test_a_failing_turn_keeps_the_line(self):
        call = self.talk()
        turn, calls = call.turn, []

        def broken(text):
            calls.append(text)
            if len(calls) == 1:
                raise ZeroDivisionError
            return turn(text)

        call.turn = broken

        async def script(line):
            with self.assertLogs("lostline", "ERROR"):
                self.assertIn("Sorry", await line.say(BAG))
            self.assertIn("similar", await line.say(BAG))

        Interruptions.play_with(self, call, script)


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Conversation.setUpClass.__func__(cls)
        cls.app = build(cls.reports.path, BASE, TOKEN, timing=Timing(setup=0.2, idle=0.3))
        cls.client = cls.enterClassContext(TestClient(cls.app))

    def relay(self):
        signature = SIGN.compute_signature("wss://rail.example.invalid/relay", {})
        return self.client.websocket_connect("/relay", headers={"X-Twilio-Signature": signature})

    def test_voice_refuses_a_body_that_is_not_text(self):
        headers = {"Content-Type": "application/x-www-form-urlencoded", "X-Twilio-Signature": "x"}
        response = self.client.post("/voice", content=b"\xff\xfe=1", headers=headers)
        self.assertEqual(response.status_code, 400)

    def test_speech_recognition_gets_the_route_names(self):
        fields = {"CallSid": "CA_demo"}
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "X-Twilio-Signature": SIGN.compute_signature(BASE + "/voice", fields),
        }
        response = self.client.post("/voice", content=urlencode(fields), headers=headers)
        hints = ET.fromstring(response.text).find("Connect/ConversationRelay").get("hints")
        for word in ("Line 2", "Bus 12", "backpack"):
            self.assertIn(word, hints)

    def test_a_setup_that_is_not_an_object_is_refused(self):
        with self.relay() as ws:
            ws.send_json([1])
            with self.assertRaises(WebSocketDisconnect) as closed:
                ws.receive_json()
            self.assertEqual(closed.exception.code, 1008)

    def test_idle_sockets_are_closed(self):
        with self.relay() as ws:
            with self.assertRaises(WebSocketDisconnect) as closed:
                ws.receive_json()
            self.assertEqual(closed.exception.code, 1000)
        with self.client.websocket_connect("/demo", headers=ORIGIN) as ws:
            ws.receive_json()
            with self.assertRaises(WebSocketDisconnect) as closed:
                ws.receive_json()
            self.assertEqual(closed.exception.code, 1000)

    def test_a_busy_database_does_not_end_the_conversation(self):
        with self.client.websocket_connect("/demo", headers=ORIGIN) as ws:
            ws.receive_json()
            ws.send_json({"text": BAG})
            ws.receive_json()
            reports = self.client.app.state.reports
            with mock.patch.object(reports, "status", side_effect=sqlite3.OperationalError):
                ws.send_json({"status": "12345678"})
                self.assertIn("unavailable", ws.receive_json()["message"])
            ws.send_json({"text": DINO})
            self.assertIn(QUESTION, ws.receive_json()["message"])

    def test_a_deeply_nested_frame_only_closes_its_own_socket(self):
        with self.client.websocket_connect("/demo", headers=ORIGIN) as ws:
            ws.receive_json()
            ws.send_text("[" * 30000)
            with self.assertRaises(WebSocketDisconnect):
                ws.receive_json()

    def test_a_reset_in_the_browser_keeps_the_count_of_misses(self):
        with self.client.websocket_connect("/demo", headers=ORIGIN) as ws:
            ws.receive_json()
            for _ in range(4):
                ws.send_json({"status": "00000000"})
                self.assertIn("couldn’t find", ws.receive_json()["message"])
            ws.send_json({"reset": True})
            ws.receive_json()
            ws.send_json({"status": "00000000"})
            self.assertIn("limit", ws.receive_json()["message"])
