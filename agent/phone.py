"""One phone call over Twilio ConversationRelay: speech, keys, silence and hanging up."""

import asyncio
import logging
from contextlib import suppress
from dataclasses import dataclass

from starlette.websockets import WebSocketDisconnect

from agent.reports import STORE_ERRORS

log = logging.getLogger("lostline")
MAX_FRAMES = 10_000  # a sentence arrives in many unfinished pieces
MAX_WAITING = 64
MAX_ERRORS = 5
MAX_CUTS = 3  # noises in a row that bring the question back
GONE = (WebSocketDisconnect, RuntimeError)


@dataclass(frozen=True)
class Timing:
    """Seconds. Tests shorten them."""

    silence: float = 30  # without a word before Mira asks whether the caller is there
    key_gap: float = 2  # keys this soon after a full entry belong to that entry
    key_pause: float = 6  # before Mira says how many digits came in
    route_pause: float = 2.5  # before keys such as 1, 2 count as Bus 12
    per_letter: float = 0.07  # to speak a reply
    farewell: float = 1.5  # after goodbye, for a last word
    regret: float = 8  # when the caller speaks over the goodbye
    cut: float = 8  # after an interruption without words
    setup: float = 8  # for Twilio to introduce the call
    idle: float = 900  # for a browser tab


async def hang_up(ws, **reason):
    """The server keeps a socket open when its handler just returns."""
    with suppress(*GONE):
        await ws.close(**reason)


class PhoneCall:
    """One worker owns the dialogue. Interruptions invalidate stale audio, while a
    consented database write remains idempotent across retries."""

    def __init__(self, ws, call, timing):
        self.ws, self.call, self.timing = ws, call, timing
        self.clock = asyncio.get_running_loop().time
        self.inbox = asyncio.Queue()
        self.generation = 0
        self.connected = True
        self.quiet_since = self.speaking = self.clock()
        self.last_key = 0.0
        self.hinted = False
        self.entry_end = None  # when the last full entry on the keypad ended
        self.extra_keys = []  # pressed right after it
        self.nudges = self.cuts = 0
        self.cut = False  # interrupted, and no words since

    # --- what the caller does ----------------------------------------------------------

    async def listen(self):
        errors = 0
        for _ in range(MAX_FRAMES):
            # Frames already buffered by the socket are drained before a reply is
            # scheduled, so only the last of several sentences is answered.
            try:
                data = await self.ws.receive_json()
            except (ValueError, KeyError, RecursionError):
                data = {"type": "error", "description": "Unreadable frame"}
            kind = data.get("type") if isinstance(data, dict) else None
            if kind == "error":
                errors += 1
                log.warning("ConversationRelay: %.200s", data.get("description", ""))
                if errors == MAX_ERRORS:
                    return
                continue
            errors = 0
            if kind == "interrupt":
                self.generation += 1
                self.put("interrupt", data.get("utteranceUntilInterrupt"))
            elif kind == "dtmf":
                digit = str(data.get("digit", ""))
                if len(digit) == 1 and digit in "0123456789*#":
                    self.put("key", digit)
            elif kind == "prompt" and data.get("last") is not True:
                self.speaking = self.clock()  # the sentence is not over yet
            elif kind == "prompt":
                text = data.get("voicePrompt")
                if isinstance(text, str) and text.strip():
                    self.generation += 1
                    self.put("speech", text[:400])

    def put(self, kind, value):
        if self.inbox.qsize() < MAX_WAITING:
            self.inbox.put_nowait((kind, value, self.generation, self.clock()))

    # --- what Mira does ------------------------------------------------------------------

    async def work(self):
        while True:
            try:
                async with asyncio.timeout_at(self.deadline()):
                    item = await self.inbox.get()
            except TimeoutError:
                if not await self.on_quiet():
                    return
                continue
            if item is None:
                return
            kind, value, stamp, when = item
            self.quiet_since = max(self.quiet_since, when)
            if kind == "interrupt":
                self.quiet_since = when
                self.cut = True
                if isinstance(value, str) and "should i file" not in value.lower():
                    self.call.not_heard()
                continue
            self.nudges = self.cuts = 0
            self.cut = False
            if kind == "key":
                keys = self.fresh_keys(value, when)
                if not keys:
                    continue
                self.last_key, self.hinted = when, False
                reply = None
                for key in keys:
                    reply = await self.ask(self.call.key, key) or reply
                self.entry_end = when if reply is not None and value not in "*#" else None
                stamp = self.generation
            else:
                reply = await self.ask(self.call.turn, value)
            if reply is not None:
                await self.speak(reply, stamp)

    def fresh_keys(self, key, when):
        """The keys to read now. A doubled key makes an entry too long, and its last digits
        come after the answer. A whole new entry comes just as fast, but has more keys."""
        if self.entry_end is None or key == "*":
            self.extra_keys = []
            return [key]
        soon = when - self.entry_end < self.timing.key_gap
        steady = self.extra_keys and when - self.last_key < self.timing.key_gap / 2
        if not soon and not steady:
            self.extra_keys = []
            return [key]
        self.extra_keys.append(key)
        self.last_key = when
        if len(self.extra_keys) < 3:
            return []
        keys, self.extra_keys = self.extra_keys, []
        return keys

    async def ask(self, action, *value):
        self.filed = self.call.filed
        try:
            return await asyncio.to_thread(action, *value)
        except STORE_ERRORS:
            log.exception("The report database failed")
            return "The desk is temporarily unavailable. Please try again."
        except Exception:
            # A caller cannot see an error page. Keep the line and the question.
            log.exception("A turn failed")
            return f"Sorry, something went wrong. {self.call.last}"

    async def speak(self, reply, stamp):
        # A reference is always spoken in full, because its report is already saved.
        filing = self.call.filed != self.filed
        if stamp != self.generation and not filing:
            self.call.not_heard()
            return
        if not self.connected:
            return
        with suppress(*GONE):
            await self.ws.send_json(
                {
                    "type": "text",
                    "token": reply,
                    "last": True,
                    "interruptible": True,
                    "preemptible": not filing,
                }
            )
        self.quiet_since = self.clock() + len(reply) * self.timing.per_letter

    def deadline(self):
        if not self.connected:
            return self.clock() + 60
        if self.call.ended:
            return self.quiet_since + (self.timing.regret if self.cut else self.timing.farewell)
        if self.cut and self.cuts < MAX_CUTS:
            return self.quiet_since + self.timing.cut
        silence = self.quiet_since + self.timing.silence
        if self.call.keys and not self.hinted:
            # The caller may be saying the remaining digits right now.
            return min(silence, max(self.last_key, self.speaking) + self.key_pause)
        return silence

    @property
    def key_pause(self):
        route = self.call.stage == "route" and len(self.call.keys) <= 3
        return self.timing.route_pause if route else self.timing.key_pause

    async def on_quiet(self):
        """Nothing was said or keyed for a while. False ends the call."""
        if self.speaking > self.quiet_since:
            self.quiet_since = self.speaking
            return True
        if self.call.ended:
            with suppress(*GONE):
                await self.ws.send_json({"type": "end"})
            return False
        if self.cut and self.cuts < MAX_CUTS:
            # A cough or a voice nearby stopped Mira, so she says it again.
            self.cut = False
            self.cuts += 1
            self.filed = self.call.filed
            reply = self.call.asking(self.call.last)
        elif self.call.keys and not self.hinted:
            self.hinted = True
            reply = await self.ask(self.call.keys_done)
        else:
            self.nudges += 1
            reply = await self.ask(self.call.nudge, self.nudges)
        await self.speak(reply, self.generation)
        return True

    async def run(self):
        listener = asyncio.create_task(self.listen())
        worker = asyncio.create_task(self.work())
        try:
            await asyncio.wait({listener, worker}, return_when=asyncio.FIRST_COMPLETED)
            if not worker.done():
                # The caller hung up. A yes that came before that still counts.
                self.connected = False
                self.inbox.put_nowait(None)
                await asyncio.wait({worker}, timeout=10)
        finally:
            for task in (listener, worker):
                task.cancel()
            await asyncio.gather(listener, worker, return_exceptions=True)
            await hang_up(self.ws)


async def serve_phone(ws, call, timing=Timing()):
    await PhoneCall(ws, call, timing).run()
