"""Explicit consent and small, interruptible turns shared across both channels."""

import hashlib
import re
import secrets

from . import phrases as say
from .phrases import COLOR, COLORS, SHADE, norm
from .search import NOUN_WORDS, TYPES, bag_in, nouns_in

HELLO = "Hi, I’m Mira, your AI lost and found assistant. What did you leave behind?"
PHONE_HELLO = "Hi, I’m Mira, Lostline’s AI assistant. Tell me what you lost. For an update, say or key in your eight-digit reference."
ASK_REFERENCE = "Please say your eight digits, one by one. You can pause halfway."
STATUS = {
    "pending": "Your report is waiting for staff review.",
    "desk": "Please take your reference to the transit desk for an in-person check.",
    "closed": "The desk has closed this report.",
}
NOT_FOUND = "I couldn’t find that reference. Please check the eight digits."
LOOKUP_LIMIT = "That’s the lookup limit for this call. Please visit the transit desk."
CANCELLED = (
    "All right. I haven’t filed anything. You can still correct a detail, or say start over."
)
PRIVACY = "Please leave out personal details and numbers. Just describe the item, its route or a visible feature."
ASK = "What’s one detail only you would know, like a mark or something attached to it?"
QUESTION = "Should I file a report for your"
BLOCKED = re.compile(
    r"(@|\d(?:[ .-]*\d){5,}|\b(?:passcode|password|pin code|credit card (?:number|is)|social security)\b)",
    re.I,
)
WAIT = "Take your time."
MAX_MISSES = 4
MAX_REPORTS = 3

# "Actually", "sorry" and the like divide what was said first from the correction.
FIX = re.compile(
    r"\b(?:actually|i meant|i mean|sorry|correction|(?<!to )wait(?! for)|it was really|make (?:that|it)|scratch that|"
    r"no (?=(?:it|its|line|bus|the|on|my|not|number|that)\b)|change (?:it|that|the \w+)(?: to)?)\b"
)
CLUE = re.compile(
    r"\b(?:with|it has|it had|they have|they had|theres|there is|there are|there was|its got|it s got|has got)\b"
)
DESCRIBES = re.compile(
    r"\b(?:has|have|had|theres|there is|there are|there was|its got|with|on the|inside|says|name|written|attached|"
    r"hanging|clipped|mark|scratch|stain|tear|torn|broken|sticker|the \w+(?: \w+)? (?:is|was|are|were|looks))\b"
)
# Words that may stand before a bare correction such as "no, it's a blue one".
OPENING = re.compile(
    r"^(?:no|nope|nah|yes|yeah|oh|well|so|like|i mean|i meant|i said|i think|i believe|it is|it was|it should be|its|"
    r"thats|that is|that was|this is|more like|rather|really|should be|is|was|a|an|the|my|in|maybe|probably|kind of|"
    r"sort of|definitely|just|and|but|on)\b ?"
)
CLOSING = re.compile(
    r" ?\b(?:please|sorry|actually|instead|i think|one|1|in colou?r|colou?red|on|on the|thanks|not)$"
)
PLACES = set(
    "train bus tram station stop platform house home office work seat carriage line metro subway building airport city "
    "country room hotel school way door queue escalator street".split()
)
NOT_AN_ITEM = re.compile(
    r"\b(?:what|who|where|why|when|how|tell|give|show|which|say|are|is|am|was|were|can|could|would|do|does|did|will|"
    r"hello|hi|hey|bye|goodbye|thank|thanks|sorry|please|representative|agent|operator|human|person|yes|no|ok|okay|i|"
    r"you|we|me|he|she|they|something|it|things|stuff|item|thing|everything|anything|nothing|one|that|them|this|here|"
    r"there|mothers|fathers|husbands|wifes|sons|daughters|friends|mind|wrong|number|again|later|today|tomorrow|line|bus|number|report|reference|know|think|try|hear|out)\b"
)


def spoken(code):
    return ", ".join(code[:4]) + ". " + ", ".join(code[4:])


def nickname(text, second_try=False):
    """The caller's own words for an object without a category, or nothing."""
    text = re.sub(r"^(?:(?:its|it was|it is|just|maybe|i think|i mean|and|like) )*", "", text)
    text = re.split(
        r"\b(?:on|at|in|near|from|under|behind|when|while|because|somewhere|yesterday|last|this morning|and|but|with|to|for)\b",
        text,
    )[0].strip()
    owned = re.match(r"(?:my|a|an|the|our|some|his|her|their)\b ?", text)
    if not (owned or second_try):
        return ""
    text = re.sub(rf"\b{SHADE}{COLOR}\b", "", text[owned.end() if owned else 0 :])
    words = text.split()
    if (
        not words
        or len(words) > 4
        or NOT_AN_ITEM.search(text)
        or words[-1] in PLACES
        or words[-1].isdigit()
    ):
        return ""
    return " ".join(words)


class Call:
    def __init__(self, finder, reports, source="web", session=None):
        self.finder, self.reports, self.source = finder, reports, source
        self.first_session = session or secrets.token_hex(18)
        self.filed = 0
        self.misses = 0
        self.greeting = PHONE_HELLO if source == "phone" else HELLO
        self.reset(self.greeting)

    def reset(self, opening):
        self.session = self.first_session
        if self.filed:
            # One row per session keeps a repeated save harmless, so another item in
            # the same call needs a session of its own.
            name = f"{self.first_session}/{self.filed + 1}"
            self.session = hashlib.sha256(name.encode()).hexdigest()
        self.stage, self.last = "item", opening
        self.item = self.color = self.route = self.code = self.also = ""
        self.clues = []
        self.partial_reference = self.keys = ""
        self.lead = None
        self.tries = self.route_tries = 0
        # What a yes would answer now. "asked": the filing question. "offered": a
        # reminder to say yes. Empty: something else, so a yes brings the question back.
        self.consent = ""
        self.ended = self.asked_kind = self.skipped = False
        return opening

    @property
    def label(self):
        return " ".join(filter(None, [self.color, self.item]))

    @property
    def clue(self):
        return self.clues[-1] if self.clues else ""

    @property
    def notes(self):
        """Everything the caller said about the mark, for staff."""
        return "; ".join(self.clues)

    @property
    def place(self):
        return "with the route unknown" if self.route in ("", "Unknown") else "on " + self.route

    def view(self):
        return {
            "message": self.last,
            "phase": self.stage,
            "item": self.label,
            "route": self.route,
            "code": self.code,
            "hasDetail": bool(self.clues),
            "ended": self.ended,
            "review": bool(self.lead) if self.stage in ("confirm", "done") else False,
        }

    def say(self, stage, text, prefix=""):
        """Ask something. A prefix is said once and left out when the question is repeated."""
        self.stage, self.last = stage, text
        return prefix + text

    def aside(self, text):
        """Answer without losing the place: the pending question follows."""
        pending = "What did you lose?" if self.last == self.greeting else self.last
        return f"{text} {pending}"

    def not_heard(self):
        """The filing question was cut off or never sent."""
        self.consent = ""

    # --- references -----------------------------------------------------------------

    def lookup(self, code):
        if self.misses >= MAX_MISSES:
            return LOOKUP_LIMIT
        status = self.reports.status(code)
        if status is None:
            self.misses += 1
            return NOT_FOUND
        return STATUS[status]

    def answer_lookup(self, code):
        self.partial_reference = ""
        reply = self.lookup(code)
        if self.item:
            return self.aside(reply)
        return self.say("lookup" if reply == NOT_FOUND else "item", reply)

    def key(self, digit):
        """One key of the phone. Returns a reply once an entry is complete."""
        self.ended = False
        if digit == "*":
            self.keys = self.partial_reference = ""
            if self.item or self.stage in ("done", "cancelled"):
                return self.asking(self.last)
            return self.say("item", "Enter the eight digits again, or describe your item.")
        if digit != "#":
            self.keys += digit
            if len(self.keys) < 8:
                return None
        return self.keys_done()

    def keys_done(self):
        """Eight keys, the pound key or a pause ends an entry."""
        keys, self.keys = self.keys, ""
        if self.stage == "route" and 0 < len(keys) <= 3:
            return self.turn(keys)
        # Half of a reference may have been spoken. Eight keys always stand alone.
        both = keys if len(keys) == 8 else self.partial_reference + keys
        if len(both) == 8:
            return self.asking(self.answer_lookup(both))
        if not keys:
            return self.asking(self.last)
        self.keys = keys
        count, left = len(keys), 8 - len(keys)
        return (
            f"I have {count} digit{'s' if count > 1 else ''}. Please key in the other {left}, "
            "or press star to start again."
        )

    def nudge(self, count):
        """The caller has been silent for a while."""
        if count > 2:
            self.ended = True
            kept = "Your report is filed." if self.stage == "done" else "Nothing more was filed."
            return f"I can’t hear you, so I’ll hang up now. {kept if self.filed else 'Nothing was filed.'} Goodbye."
        if self.stage == "done":
            return "Are you still there? Say repeat to hear your reference again, or goodbye to finish."
        return self.asking(self.aside("Are you still there?"))

    def asking(self, reply):
        """Remember whether this reply puts the filing question to the caller."""
        self.consent = ""
        if self.stage == "confirm":
            self.consent = (
                "asked" if QUESTION in reply else "offered" if "Say yes to file" in reply else ""
            )
        return reply

    def reference_turn(self, text):
        asked = self.stage == "lookup"
        rest = say.reference_request(text)
        digits = say.reference_digits(text)
        if not digits:
            digits = say.reference_digits(text if rest is None else rest, loose=True)
            if rest is None and not asked and not 3 <= len(digits) <= 8:
                return None
        if asked and (say.RESTART.fullmatch(text) or text == "try again"):
            self.partial_reference = ""
            return self.say("lookup", ASK_REFERENCE)
        if asked and (say.is_no(text) or say.NEW_REPORT.fullmatch(text)):
            self.partial_reference = ""
            return self.say("item", self.greeting)
        if rest is not None:
            self.partial_reference = ""
        if not digits:
            if rest is None and (say.LOSS.search(text) or nouns_in(text)):
                self.partial_reference = ""
                self.stage = "item"
                return None
            return self.say(
                "lookup",
                ASK_REFERENCE
                if not self.partial_reference
                else "Please continue with the remaining digits, or say start over.",
            )
        # A complete reference replaces a partial attempt after an interruption.
        code = digits if len(digits) == 8 else self.partial_reference + digits
        if len(code) > 8:
            self.partial_reference = ""
            return self.say("lookup", "I heard too many digits. " + ASK_REFERENCE)
        if len(code) < 8:
            self.partial_reference = code
            left = 8 - len(code)
            return self.say(
                "lookup",
                "One more digit, please."
                if left == 1
                else f"Please say the remaining {left} digits.",
            )
        return self.answer_lookup(code)

    # --- one turn --------------------------------------------------------------------

    def turn(self, raw):
        self.ended = False
        # Speech after half an entry on the keypad continues that entry.
        keys, self.keys = self.keys, ""
        if keys and self.stage == "lookup" and not self.partial_reference:
            self.partial_reference = keys
        reply = self.respond(raw)
        return reply if reply == WAIT else self.asking(reply)

    def respond(self, raw):
        raw = say.tidy(raw)[:400]
        text = norm(raw)
        if not text or say.is_repeat(text):
            return self.last
        if self.stage == "done":
            return self.after_filing(raw, text)
        if self.stage == "cancelled":
            return self.after_cancel(raw, text)
        if say.is_goodbye(text):
            return self.goodbye()
        if answer := say.side_answer(text):
            return self.aside(answer)
        if say.is_hold(text):
            return WAIT
        if not self.item:
            if self.stage in ("item", "lookup"):
                reply = self.reference_turn(text)
                if reply is not None:
                    return reply
            if say.found_something(text):
                return say.FOUND_REPLY
        elif say.reference_request(text) is not None and self.stage != "detail":
            return self.aside("Say start over if you would rather check a report.")
        if BLOCKED.search(raw):
            return self.aside(PRIVACY) if self.stage == "confirm" else PRIVACY
        if say.RESTART.fullmatch(text) or say.NEW_REPORT.fullmatch(text):
            return self.reset(self.greeting)
        if say.is_thanks(text) and not say.is_no(text):
            return self.aside("You’re welcome.")
        if say.is_stop(text) or (say.is_no(text) and self.stage == "confirm"):
            return self.say("cancelled", CANCELLED)
        if self.stage == "confirm":
            if say.is_yes(text):
                return self.file() if self.consent else self.last
            if say.is_okay(text):
                return self.file() if self.consent == "asked" else self.aside("Is that a yes?")
        return self.take_facts(raw, text)

    def goodbye(self):
        if self.item:
            return self.aside("Nothing is filed yet.")
        self.ended = True
        return "Thank you for calling Lostline. Goodbye."

    def file(self):
        self.code = self.reports.file(
            self.session, self.source, self.label, self.route, self.notes, self.lead
        )
        self.filed += 1
        ref = spoken(self.code) if self.source == "phone" else self.code[:4] + " " + self.code[4:]
        hint = " You can say repeat." if self.source == "phone" else ""
        if self.also and self.source == "phone":
            hint += f" For your {self.also}, say new report."
        return self.say(
            "done",
            f"Filed for staff review. Your reference is {ref}. Keep it for the transit desk.{hint}",
        )

    def after_filing(self, raw, text):
        if say.is_goodbye(text) or say.is_finished(text):
            self.ended = True
            return "Keep your reference for the transit desk. Goodbye."
        if say.is_thanks(text):
            return "You’re welcome. Say repeat to hear the reference again, or goodbye to finish."
        lost = say.LOSS.search(text) and self.find_object(text)
        if say.NEW_REPORT.fullmatch(text) or lost:
            if self.filed >= MAX_REPORTS:
                return "That’s the limit of three reports for one call. Please call again for the next one."
            first = self.code
            self.reset("What else did you leave behind?")
            if lost:
                return "I’ll start a separate report. " + self.take_facts(raw, text)
            return f"Your last reference was {spoken(first)}. {self.last}"
        if (
            say.reference_request(text) is not None
            or say.reference_digits(text, loose=True) == self.code
        ):
            return f"{self.lookup(self.code)} Your reference is {spoken(self.code)}."
        return say.side_answer(text) or self.last

    def after_cancel(self, raw, text):
        if say.RESTART.fullmatch(text) or say.NEW_REPORT.fullmatch(text):
            return self.reset(self.greeting)
        if say.is_goodbye(text) or say.is_finished(text):
            self.ended = True
            return "All right, nothing is filed. Goodbye."
        if say.is_no(text) or say.is_okay(text) or say.is_thanks(text):
            return self.last
        if BLOCKED.search(raw):
            return PRIVACY
        if not self.item:
            self.stage, self.last = "item", self.greeting
            return self.take_facts(raw, text)
        # A yes after a no only brings the question back. It never files.
        if say.is_yes(text) or say.is_yes(re.sub(r"\bno\b ?", "", text)):
            return self.next_question()
        self.stage = "confirm"
        before = self.last
        reply = self.take_facts(raw, text)
        if self.stage == "confirm" and QUESTION not in reply:
            return self.say("cancelled", before)
        return reply

    # --- facts -------------------------------------------------------------------------

    def find_object(self, text):
        """(start, end, item) of the thing that was lost. It follows the verb of losing."""
        losses = list(say.LOSS.finditer(text))
        spans, unnamed = [], None
        for i, loss in enumerate(losses):
            end = losses[i + 1].start() if i + 1 < len(losses) else len(text)
            part = text[loss.end() : end]
            if stop := re.search(r"\b(?:because|when|while|but|which)\b|" + CLUE.pattern, part):
                part = part[: stop.start()]
            if re.search(r"\bat (?:home|work|the office)\b", part):
                continue
            spans += [(a + loss.end(), b + loss.end(), kind) for a, b, kind in nouns_in(part)]
            if spans:
                return spans[0]
            if unnamed is None:
                bare = say.without_routes(part)
                if (bag := bag_in(bare)) is not None:
                    unnamed = self.locate(text, bag) if bag else ()
                elif name := nickname(bare, second_try=True):
                    kind = self.finder.guess(name) or name
                    unnamed = self.locate(text, name, kind)
        if unnamed:
            return unnamed
        found = nouns_in(text)
        return found[0] if found and unnamed is None else None

    @staticmethod
    def locate(text, name, kind=None):
        start = text.find(name)
        start = start if start >= 0 else len(text)
        return start, start + len(name), kind or name

    def statement(self, text, marked=False):
        """(item, color) when the sentence only names them: "no, it's a blue suitcase"."""
        # "A guitar" answers the question about a detail. "No, a guitar" corrects the item.
        marked = (
            marked
            or self.stage not in ("detail", "retry")
            or re.match(r"(?:no|nope|nah|not|i said)\b|.*\bmy \w", text)
        )
        its = re.match(r"(?:its|it is|it was|thats|that was)\b", text)
        current = "|".join(
            sorted(
                {
                    re.escape(w)
                    for w in (self.item, self.item.split()[-1] if self.item else "", "bag")
                    if w
                },
                key=len,
                reverse=True,
            )
        )
        subject = re.compile(
            rf"^(?:{current}|item|colou?r|thing)(?: itself)? (?:is|was|should be)\b ?"
        )
        text = re.sub(
            rf"\b(?:and |but )?(?:it )?(?:not|isnt|wasnt|is not|was not|instead of|rather than)(?: an?| the| my)* {SHADE}(?:{COLOR}|{NOUN_WORDS})\b",
            " ",
            text,
        )
        text = " ".join(text.split())
        owned = re.search(r"\bmy (?=\w)", text)
        previous = None
        while text != previous:
            previous = text
            text = subject.sub("", OPENING.sub("", text)).strip()
        previous = None
        while text != previous:
            previous = text
            text = CLOSING.sub("", text).strip()
        if m := re.fullmatch(rf"{SHADE}(?P<c>{COLOR})(?:(?: and)? {SHADE}(?P<d>{COLOR}))?", text):
            return "", " and ".join(COLORS[c] for c in m.group("c", "d") if c)
        for start, end, kind in nouns_in(text):
            if end == len(text) and re.fullmatch(
                rf"(?:(?:{SHADE}{COLOR}|and|small|big|large|little|old|new|leather) ?)*",
                text[:start],
            ):
                if not (marked or (its and kind in TYPES)):
                    return "", ""
                return kind, say.color_of(text, start, end, text[start:end])
        if marked and (bag := bag_in(text)) and len(text.split()) <= 3:
            return bag, ""
        if owned and len(text.split()) <= 3 and (name := nickname("my " + text)):
            return self.finder.guess(name) or name, " and ".join(say.colors_in(text))
        return "", ""

    def take_facts(self, raw, text):
        """Read item, color, route and clue from a sentence, then ask the next question."""
        known, old = bool(self.item), (self.item, self.color, self.route)
        wondering = say.OTHER_QUESTION.match(text) and not say.LOSS.search(text)
        parts, at = [], 0
        for fix in FIX.finditer(text):
            parts.append((at, text[at : fix.start()]))
            at = fix.end()
        parts.append((at, text[at:]))
        clue, facts, prefix = "", False, ""
        for offset, part in parts:
            if not part.strip():
                continue
            done, piece = (
                self.known_item_facts(raw, offset, part)
                if self.item and known
                else self.first_facts(raw, offset, part)
            )
            facts = facts or done
            clue = piece or clue
        if not self.item:
            return self.ask_item(text, clue)
        if self.also and not known:
            prefix = f"One item per report, so let’s start with your {self.item}. "
        changed = old != (self.item, self.color, self.route)
        if known and not facts:
            handled = self.without_facts(raw, text, wondering)
            if handled is not None:
                return handled
            clue = clue or raw
        if changed:
            self.tries = 0
        if clue and clue not in self.clues:
            self.clues.append(clue)
        if known and clue and not changed and self.stage == "confirm":
            prefix = "I’ll add that. "
        return self.next_question(prefix, changed)

    def first_facts(self, raw, offset, part):
        """A sentence before the item is known, or a later part of the same sentence."""
        if route := say.route_in(part):
            self.route = route
        if self.item:  # a correction in the same breath
            item, color = self.statement(say.without_routes(part))
            self.replace(item, color)
            return bool(item or color or route), ""
        found = self.find_object(part)
        plain = say.without_routes(part)
        bag = bag_in(plain) if not found else None
        if not found and bag is None:
            name = nickname(plain, second_try=self.tries > 0) if not say.LOSS.search(plain) else ""
            if (
                not name
                and len(plain.split()) <= 3
                and not NOT_AN_ITEM.search(plain)
                and not say.colors_in(plain)
            ):
                kind = self.finder.guess(plain)
                found = self.locate(part, plain, kind) if kind else None
            elif name:
                found = self.locate(part, name, self.finder.guess(name) or name)
        elif not found and (bag or self.asked_kind):
            name = bag or (nickname(plain, second_try=True) or "bag")
            found = self.locate(part, name)
        if not found:
            if bag == "" and (m := re.search(r"\b(?:bag|pack)s?\b", part)):
                self.color = say.color_of(part, m.start(), m.end(), "bag") or self.color
                return False, self.tail(raw, offset, part, m.end())
            self.color = self.statement(plain)[1] or self.color
            return False, ""
        start, end, self.item = found
        self.color = say.color_of(part, start, end, part[start:end]) or self.color
        if second := re.match(rf" and (?:my |a |an |the )?(?:{COLOR} )?", part[end:]):
            others = [n for n in nouns_in(part) if n[0] == end + second.end()]
            self.also = others[0][2] if others else ""
        return True, self.tail(raw, offset, part, end)

    def tail(self, raw, offset, part, end):
        """The mark in a one-breath report: "... on Line 2 with a guitar pin on the flap"."""
        cut = CLUE.search(part, end)
        if not cut or not part[cut.end() :].strip():
            return ""
        return self.quote(raw, offset, part, cut.end())

    @staticmethod
    def quote(raw, offset, part, start=0):
        """The caller's own words from part[start:], leaving out the route."""
        stop = len(part.rstrip())
        for a, b, _ in reversed([s for s in say.route_spans(part) if s[0] >= start]):
            lead = re.search(
                r"(?:\b(?:and|it was|i was|i think|on|in|the|its)\s+)*$", part[start:a]
            )
            if not part[b:].strip():
                stop = start + lead.start()
            elif not part[start : start + lead.start()].strip():
                start = b
        if not part[start:stop].strip():
            return ""
        return say.words_between(raw, offset + start, offset + stop)

    def known_item_facts(self, raw, offset, part):
        """Later turns. A mark's color must never overwrite the color of its item."""
        answering = self.stage in ("route", "confirm")
        route = say.route_in(part, answering)
        if (
            not route
            and answering
            and (m := say.BARE_NUMBER.search(say.NOT_NUMBER.sub(" ", part).strip()))
        ):
            self.route = self.numbered(say.number(m["n"]))
            return True, ""
        plain = say.without_routes(part, answering) if route else part.strip()
        item, color = self.statement(plain, marked=offset > 0)
        lost = say.LOSS.search(plain)
        inside = re.search(
            rf"\b(?:inside|in it|on it|in there|in (?:the|my) (?:bag|{re.escape(self.item)}))\b",
            plain,
        )
        found = self.find_object(part) if lost and not inside and not item else None
        if found and re.search(r"\b(?:my|a|an|the|our)\b", part[: found[0]]):
            item = found[2]
            color = say.color_of(part, found[0], found[1], part[found[0] : found[1]])
        self.replace(item, color)
        if route:
            self.route = route
        if item or color:
            return True, self.tail(raw, offset, part, found[1]) if found else ""
        if route:
            rest = re.sub(
                r"\b(?:no|yes|it|its|was|is|i|the|on|and|think|maybe|line|bus|not|to|take|took|be|should|probably|number)\b",
                " ",
                plain,
            )
            return True, self.quote(raw, offset, part) if len(rest.split()) >= 2 else ""
        return False, ""

    def numbered(self, value):
        """A bare number keeps the kind of route already named, or one that exists."""
        kind = self.route.split()[0] if self.route and self.route != "Unknown" else ""
        if not kind:
            kind = (
                "Bus"
                if f"Line {value}" not in self.finder.routes
                and f"Bus {value}" in self.finder.routes
                else "Line"
            )
        return f"{kind} {value}"

    def replace(self, item, color):
        if item and item != self.item:
            if self.item:
                self.color, self.clues = "", []
            self.item, self.also = item, ""
        if color:
            self.color = color

    # --- questions -----------------------------------------------------------------------

    def ask_item(self, text, clue):
        if clue:
            self.clues.append(clue)
        bag = re.search(r"\b(?:bag|pack)\b", text)
        if bag and not self.asked_kind:
            self.asked_kind = True
            return self.say("item", "What kind of bag was it? A backpack, handbag or suitcase?")
        self.tries += 1
        if self.color and say.colors_in(text):
            return self.say("item", f"All right, {self.color}. What was the object?")
        if self.route and say.route_in(text) and not say.LOSS.search(say.without_routes(text)):
            return self.say("item", f"{self.route}. And what did you lose there?")
        if (
            self.tries > 1
            or say.is_yes(text)
            or say.is_no(text)
            or say.is_okay(text)
            or say.is_enough(text)
        ):
            return self.say(
                "item", "What kind of item did you lose? For example, a bag or a phone."
            )
        return self.say("item", "I didn’t catch the item. Could you just name the object you lost?")

    def without_facts(self, raw, text, wondering):
        """A reply without an item, color or route. None means that it is a clue."""
        if self.stage == "route":
            return self.route_missed(raw, text)
        if self.stage == "confirm":
            if say.is_wrong(text):
                return f"I have your {self.label} {self.place}. What should I change? You can also say cancel."
            added = say.words_between(raw, 0)
            also = [n for n in nouns_in(text) if n[2] != self.item]
            if (
                re.match(r"(?:and|also|plus)\b", text)
                and also
                and re.search(r"\btoo\b|\balso\b|\bas well\b", text)
            ):
                self.also = also[0][2]
                return self.aside("One item per report. After this one, you can say new report.")
            if len(text.split()) >= 3 and DESCRIBES.search(text) and not wondering and added:
                return None
            return (
                f"I still have your {self.label} {self.place}. Say yes to file that, no to cancel, "
                "or tell me the right item, color or route."
            )
        if m := say.BARE_NUMBER.search(text):
            if self.route != "Unknown":
                return self.aside(f"I have {self.route}.")
            self.route = self.numbered(say.number(m["n"]))
            return self.next_question(changed=True)
        if say.is_enough(text) or say.is_no(text):
            self.skipped = True
            return self.propose()
        if say.is_yes(text) or say.is_okay(text):
            return self.aside("Please describe it in a few words.")
        if wondering:
            return self.aside("I can’t answer that one, but staff can.")
        return None

    def route_missed(self, raw, text):
        if say.is_enough(text) or say.NO_ROUTE.search(text):
            self.route = "Unknown"
            return self.next_question()
        if DESCRIBES.search(text) and len(text.split()) >= 3 and not say.OTHER_QUESTION.match(text):
            self.clues.append(raw)
            return self.say(
                "route", "Got it. And which line or bus were you on? You can also say skip."
            )
        self.route_tries += 1
        if self.route_tries > 1:
            self.route = "Unknown"
            return self.next_question("I’ll note the route as unknown. ")
        hint = (
            "Our lines go by number"
            if say.COLORED_LINE.search(text)
            else "I didn’t catch the route"
        )
        return self.say("route", f"{hint}. Say it like Line 2 or Bus 12, or say skip.")

    def search(self):
        """Match every clue on its own, so that a later remark cannot dilute a good one."""
        result = self.finder.find(self.item, self.color, self.route)
        self.lead = None
        for clue in self.clues:
            match = self.finder.find(self.item, self.color, self.route, clue)
            if match.candidate or match.conflict:
                self.lead = match.candidate
        return result.possible

    def next_question(self, prefix="", changed=False):
        if not self.route:
            return self.say(
                "route",
                f"Your {self.label}. Which line or bus were you on? You can also say skip.",
                prefix,
            )
        was = self.stage
        possible = self.search()
        # A corrected route can lead to similar items for the first time.
        asked = self.clues or self.skipped or not changed
        if not possible or self.lead or (was in ("confirm", "cancelled") and asked):
            return self.propose(prefix)
        if not self.clues:
            lead_in = "I found a few similar items." if possible > 1 else "Let’s check one thing."
            return self.say("detail", f"{lead_in} {ASK}", prefix)
        if self.tries >= 1:
            return self.propose(prefix)
        self.tries += 1
        return self.say(
            "retry",
            "That detail wasn’t enough to tell. Can you describe another feature, or say skip for a manual search?",
            prefix,
        )

    def propose(self, prefix=""):
        reason = (
            "I have a possible match. Staff will need to verify it."
            if self.lead
            else "I couldn’t narrow it down safely. I can log it for a manual search."
        )
        return self.say("confirm", f"{reason} {QUESTION} {self.label} {self.place}?", prefix)
