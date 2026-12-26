"""Explicit consent and small, interruptible turns shared across both channels."""

import re
import secrets

from .search import COLORS, ROUTE, color_in, norm, route_in

HELLO = "Hi, I’m Mira, your AI lost and found assistant. What did you leave behind?"
PHONE_HELLO = HELLO + " For an existing report, enter your eight digit reference."
STATUS = {
    "pending": "Your report is waiting for staff review.",
    "desk": "Please take your reference to the transit desk for an in-person check.",
    "closed": "The desk has closed this report.",
}
NOT_FOUND = "I couldn’t find that reference. Please check the eight digits."
YES = re.compile(
    r"^(yes|yeah|yep|sure|correct|confirm|go ahead|file it|submit it|please do|ok|okay|please file (?:it|the report))( (please|do|that is right|thats right|go ahead|file it|file (?:the )?report|submit it|thanks|thank you|confirm|thats correct))*$"
)
NO = re.compile(
    r"^(no|nope|no thanks|not now|never mind|nevermind|stop|cancel|dont|do not)( (it|please|the|report|cancel|file|submit|this))*$"
)
FIX = re.compile(
    r"\b(actually|i meant|i mean|sorry|correction|instead|wait|change|it was really|make that)\b"
)
SKIP = {
    "skip",
    "unknown",
    "im not sure",
    "not sure",
    "i dont know",
    "i dont remember",
    "no idea",
    "cant remember",
    "i cant remember",
    "nothing",
    "none",
}
BLOCKED = re.compile(
    r"(@|\d(?:[ .-]*\d){5,}|\b(passcode|password|pin code|credit card|social security)\b)", re.I
)
PRIVACY = "Please leave out personal details and numbers. Just describe the item, its route or a visible feature."
ASK = "What’s one detail only you would know, like a mark or something attached to it?"


def spoken(code):
    return ", ".join(code[:4]) + ". " + ", ".join(code[4:])


class Call:
    def __init__(self, finder, reports, source="web", session=None):
        self.finder, self.reports, self.source = finder, reports, source
        self.session = session or secrets.token_hex(18)
        self.stage, self.last = "item", HELLO
        self.item = self.color = self.route = self.clue = self.code = ""
        self.lead = None
        self.tries = 0
        self.lookup_count = 0

    @property
    def label(self):
        return " ".join(filter(None, [self.color, self.item]))

    def view(self):
        return {
            "message": self.last,
            "phase": self.stage,
            "item": self.label,
            "route": self.route,
            "code": self.code,
            "hasDetail": bool(self.clue),
            "review": bool(self.lead) if self.stage in ("confirm", "done") else False,
        }

    def say(self, stage, text):
        self.stage, self.last = stage, text
        return text

    def lookup(self, code):
        self.lookup_count += 1
        if self.lookup_count > 4:
            return "That’s the lookup limit for this call. Please visit the transit desk."
        return STATUS.get(self.reports.status(code), NOT_FOUND)

    def propose(self):
        reason = (
            "I have a possible match. Staff will need to verify it."
            if self.lead
            else "I couldn’t narrow it down safely. I can log it for a manual search."
        )
        place = "with the route unknown" if self.route == "Unknown" else "on " + self.route
        return self.say(
            "confirm", f"{reason} Should I file a report for your {self.label} {place}?"
        )

    def turn(self, raw):
        raw = " ".join(raw.split())[:400]
        text = norm(raw)
        if not text:
            return self.last
        if self.stage in ("done", "cancelled"):
            return self.last
        if text in (
            "repeat",
            "please repeat",
            "say that again",
            "can you repeat that",
            "what",
            "pardon",
        ):
            return self.last
        if NO.fullmatch(text) and (self.stage == "confirm" or text not in ("no", "nope")):
            return self.say("cancelled", "All right. I haven’t filed anything.")
        if BLOCKED.search(raw):
            return PRIVACY
        if text in ("help", "what can i say", "hello", "hi", "hey", "good morning"):
            return self.last
        if self.stage == "confirm" and YES.fullmatch(text):
            self.code = self.reports.file(
                self.session, self.source, self.label, self.route, self.clue, self.lead
            )
            ref = (
                spoken(self.code) if self.source == "phone" else self.code[:4] + " " + self.code[4:]
            )
            hint = " You can say repeat." if self.source == "phone" else ""
            return self.say(
                "done",
                f"Filed for staff review. Your reference is {ref}. Keep it for the transit desk.{hint}",
            )
        if text in ("start over", "restart", "reset", "new report"):
            self.__init__(self.finder, self.reports, self.source, self.session)
            return self.last

        # Corrections override earlier route and item facts. A mark's color
        # must never overwrite the color of the item it is attached to.
        changed = bool(FIX.search(text))
        if changed:
            text = FIX.split(text)[-1].strip() or text
        text = re.sub(r"\bnot (?:the )?(line|bus|train|route|tram) \w+\b", "", text).strip()
        text = re.sub(r"\bnot (" + "|".join(COLORS) + r")\b", "", text)
        # Split a one-breath report into the public description and optional mark.
        parts = re.split(
            r"\b(?:with|it has|it had|theres|there is|there was|it s got|its got)\b",
            text,
            maxsplit=1,
        )
        head = parts[0].strip()
        tail = parts[1].strip() if len(parts) > 1 else ""
        route = route_in(text, self.stage == "route")
        guessing = not self.item
        named = self.finder.item(ROUTE.sub("", head).strip(), allow_semantic=guessing)
        color = color_in(head)
        if (
            self.stage in ("detail", "retry", "confirm")
            and color
            and re.fullmatch(
                r"(?:(?:no |the )?(?:(?:bag|item|it) (?:is|was) |its |its actually |actually ))?("
                + "|".join(COLORS)
                + r")",
                head,
            )
        ):
            changed = True
        if (
            self.stage in ("detail", "retry", "confirm")
            and not changed
            and not route
            and not re.search(r"\b(?:i lost|i left|it was a|it was an|bag is|backpack is)\b", head)
        ):
            named = color = ""
        if self.stage == "confirm" and not (named or color or route or (changed and tail)):
            return "Say yes to file, no to cancel, or tell me what to change."
        old = (self.item, self.color, self.route)
        if named and named != self.item:
            self.item, self.color, self.clue = named, "" if old[0] else self.color, ""
        if color and (
            named
            or self.stage in ("item", "route", "confirm")
            or (changed and len(head.split()) <= 4 and not tail)
        ):
            self.color = color
        if route:
            self.route = route
        elif self.stage == "route" and text in SKIP:
            self.route = "Unknown"
        if not self.item:
            if (
                text in SKIP
                or len(head.split()) <= 1
                and head in ("ok", "yes", "no", "thanks", "bye")
            ):
                return self.say(
                    "item", "What kind of item did you lose? For example, a bag or a phone."
                )
            if re.search(r"\b(bag|pack)\b", head):
                self.color = color or self.color
                return self.say("item", "What kind of bag was it? A backpack, handbag or suitcase?")
            if re.match(r"^(?:i )?(lost|left|forgot|misplaced|dropped)\b", head) or self.tries > 0:
                label = re.sub(
                    r"^(?:i )?(lost|left|forgot|misplaced|dropped) (?:my |a |an |the )?", "", head
                )
                label = re.split(r"\b(?:on|at|in|near)\b", label)[0].strip()
                if (
                    label
                    and label
                    not in {
                        "something",
                        "it",
                        "things",
                        "stuff",
                        "an item",
                        "item",
                        "thing",
                        "everything",
                    }
                    and len(label.split()) <= 6
                    and not re.search(
                        r"\b(what|who|where|why|when|how|tell|give|show|which|say)\b", label
                    )
                ):
                    self.item, self.color = label, ""
            if not self.item:
                self.tries += 1
                return self.say(
                    "item", "I didn’t catch the item. Could you just name the object you lost?"
                )
        if old != (self.item, self.color, self.route):
            self.lead = None
            self.tries = 0
        new_clue = self.stage in ("detail", "retry") and not (
            route or named or color and self.color != old[1]
        )
        if new_clue and text not in SKIP and text != "no":
            self.clue = raw[:180]
        elif tail:
            self.clue = ROUTE.sub("", tail).strip()[:180]
        if not self.route:
            return self.say(
                "route", f"Your {self.label}. Which line or bus were you on? You can also say skip."
            )
        result = self.finder.find(self.item, self.color, self.route, self.clue)
        self.lead = result.candidate
        if not result.possible or self.lead or (new_clue and (text in SKIP or text == "no")):
            return self.propose()
        if not self.clue:
            lead_in = (
                "I found a few similar items." if result.possible > 1 else "Let’s check one thing."
            )
            return self.say("detail", f"{lead_in} {ASK}")
        if self.tries >= 1:
            return self.propose()
        self.tries += 1
        return self.say(
            "retry",
            "That detail wasn’t enough to tell. Can you describe another feature, or say skip for a manual search?",
        )
