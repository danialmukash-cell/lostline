"""Explicit consent and small, interruptible turns shared across both channels."""

import copy
import hashlib
import re
import secrets

from . import phrases as say
from .phrases import COLOR, COLORS, SHADE, norm
from .search import NOUN_WORDS, TYPES, bag_in, claims, nouns_in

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
CANCELLED_NEXT = "All right. I haven’t filed this one. Your earlier report stays filed."
WITH_STAFF = "That report is already with staff, so I can’t change it."
UNCHANGED = WITH_STAFF + " Say new report to file a corrected one."
WITHDRAWN = (
    "I can’t withdraw a filed report. Please tell the transit desk that you no longer need it."
)
RETURNED = "Glad you have it back. If you filed a report, please tell the transit desk."
PRIVACY = "Please leave out personal details and numbers. Just describe the item, its route or a visible feature."
ONE_ITEM = "One item per report. After this one, you can say new report."
ASK = "What’s one detail only you would know, like a mark or something attached to it?"
MORE = "That detail wasn’t enough to tell. Can you describe another feature, or say skip for a manual search?"
QUESTION = "Should I file a report for your"
BLOCKED = re.compile(
    r"(@|\d(?:[ .-]*\d){5,}|\b(?:passcode|password|pin code|credit card (?:number|is)|social security)\b)",
    re.I,
)
WAIT = "Take your time."
MAX_MISSES = 4
MAX_REPORTS = 3
LIMIT = "That’s the limit of three reports for one call. Please call again for the next one."

# "Actually", "sorry" and the like divide what was said first from the correction.
FIX = re.compile(
    rf"\b(?:{say.AGAIN}|"
    r"actually|i meant|i mean|sorry|(?:one )?correction|(?<!to )wait(?! for)|it was really|make (?:that|it)|scratch that|"
    r"no (?=(?:it|its|line|bus|the|on|my|not|number|that|a|an)\b)|change (?:it|that|the \w+)(?: to)?|"
    # "Sorry, my bad, it's a hat". Nobody has lost a mistake.
    r"my (?:mistake|fault|apolog(?:y|ies)|god(?! of\b)|gosh|goodness)|"
    r"my (?:bad|error)(?=$| (?:its?|i|the|no|not|that|this|there|theres|they|theyre|my|an?)\b))\b"
)
CLUE = re.compile(
    r"\b(?:with(?! (?:me|us|him|her|them)\b)|it has|it had|they have|they had|theres|there is|there are|there was|"
    r"its got|has got)\b"
)
DESCRIBES = re.compile(
    r"\b(?:has|have|had|theres|there is|there are|there was|there were|its got|with|on the|inside|says|name|written|attached|"
    r"looks like|shaped|made of|wrapped|tied|painted|printed|"
    r"in (?:the|my|a|its) (?:\w+ )?(?:pocket|side|front|back|bottom|top)|(?:was|were|is|are) in it|"
    r"hanging|clipped|mark|scratch|stain|tear|torn|broken|sticker|"
    r"(?:the|one|its|both|each) \w+(?: \w+)? (?:is|was|are|were|isnt|wasnt|arent|werent|looks))\b"
)
REQUEST_TO_ADD = re.compile(
    r"^(?:(?:please|yes|and|oh|ok|okay) )*(?:can|could|would) you (?:please )?(?:also )?(?:add|note|write|mention|say)(?: down)?\b"
)
# "It fell off", "I took that off", "it's not there anymore". Not "it fell off the seat".
IT_IS_OFF = re.compile(
    r"\b(?:it|that|they|those) (?:has |have |just )?(?:fell|fallen|came|broke) off\b(?! (?:the|my|a)\b)|"
    r"\b(?:took|pulled|cut) (?:it|that|them|those) off\b(?! (?:the|my|a)\b)|"
    r"\b(?:its|thats|theyre|it|that|they) (?:(?:is|was|are|were) )?(?:not|isnt|wasnt|arent|werent|no longer) "
    r"(?:there|on (?:it|them|there))\b"
)
CHANGE = re.compile(r"\b(?:change|edit|update|add|fix|correct|forgot to)\b")
# "It also has a red tag" adds to a filed report. "Okay, I have a pen" does not.
ADDS = re.compile(
    r"^(?:(?:oh|also|and|actually|sorry|wait|please|no|but|well) )*(?:i forgot|it (?:also )?(?:has|had|is|was|says)|its|"
    r"they (?:also )?(?:have|had|are|were)|theres|there (?:is|was|are|were)|the \w+(?: \w+)? (?:is|was|has|had|are|says))\b"
)
# "No", "I said" and the like mark a correction even while Mira is asking for a detail.
MARKER = re.compile(
    r"\b(?:no|nope|nah|not|isnt|wasnt|i said|i meant|i mean|instead|rather|actually)\b"
)
# "And a pen" may end a list of what was inside. "And my gloves", "a scarf too" may not.
ANOTHER = re.compile(
    r"\b(?:also|too|as well|another|plus|lost|left|forgot|dropped)\b|^(?:yes|yeah)(?: please)? and\b"
)
OTHER_ONE = re.compile(r"\b(?:another|other|second|also|too|as well)\b")
# "No stickers, just white."
NO_MARK = re.compile(
    r"(?:(?:no|sorry|well|oh|its|it is|just|there|is|are|has|it|have|had|doesnt|didnt|they|i) )*"
    r"(?:(?:no|any|without) (?:\w+ )?(?:stickers?|marks?|tags?|labels?|scratch(?:es)?|key ?(?:chains?|rings?)|pins?|names?|logos?|patterns?|"
    r"designs?|decorations?|details?|features?|things?)|nothing)\b"
)
# "No, just the keys" says that there is no mark. "No, just the scarf" may correct the item.
JUST = re.compile(r"(?:no|nope|nah|not really)\b(?: \w+){0,3} (?:just|only)\b")
# What people say around an answer. A short line with none of these describes the item.
CHATTER = re.compile(
    r"\b(?:i|im|ill|ive|you|youre|we|he|she|me|us|can|could|will|would|do|does|did|dont|not|but|go|come|call|later|today|"
    r"tomorrow|what|who|when|where|why|how|yes|yeah|no|nope|ok|okay|maybe|know|think|please|thanks|thank|file|report|"
    r"hello|hi|hey|huh|eh|again|repeat|line|bus|something|anything|nothing|everything|one|that|this|there|sure)\b"
)
BAGS = re.compile(r"(?:backpack|handbag|suitcase|briefcase|satchel|holdall|(?:.* )?(?:bag|pack))$")
_THING = rf"(?:my|our|a|an|the|some)(?: {SHADE}{COLOR}| \w+)? (?:{NOUN_WORDS})(?! (?:was|were|is|are|has|had|in)\b)"
# "And my gloves too", "yes, and I also lost my gloves": a second item, not a correction.
SECOND = re.compile(
    rf"(?:^|\b(?:and|but|yes|yeah|please|oh|also|plus) )(?:i (?:also |just )?(?:lost|left|forgot|dropped|misplaced) )?"
    rf"(?:also )?{_THING}(?: (?:too|as well|also|please|there|with it))*$"
)
# "And gloves", "yes, and a pair of keys" right at the start.
AND_THINGS = re.compile(
    rf"(?:^|(?<= ))(?:and|plus|also) (?:(?:also|a|an|my|two|three|some|pair of) )*(?:{SHADE}{COLOR} )?"
    rf"(?:{NOUN_WORDS})(?: (?:too|as well|also|please))*$"
)
ALSO_LOST = re.compile(
    rf"\b(?:also|and) (?:lost|left|forgot|dropped) (?:my|our|a|an|the|some|two|(?:{COLOR} )?{NOUN_WORDS})\b|"
    r"\b(?:lost|left|forgot|dropped) (?:my|a|an|the) .*\b(?:too|as well)$"
)
# "My backpack with the dinosaur is gone": the backpack is.
ITEM_IS_GONE = re.compile(
    r"(?<! that)(?<! which) (?:is|are|was|were|has been|have been|has gone|have gone|went) "
    r"(?:gone|missing|lost|stolen)\b"
)
# "My backpack with ...", "I think the phone that has ...", but not "I lost my backpack with ..."
# or "I was in my car with ...".
_NOT_AFTER = "".join(
    rf"(?<!\b{word} )"
    for word in "in at on from near to with by of for off into inside under behind lost left forgot dropped "
    "misplaced missing took have had got found brought put see seen find".split()
)
OWNER_OF = re.compile(
    rf"\b{_NOT_AFTER}(?:my|our|the|his|her) \w+(?: \w+){{0,3}} "
    r"(?=(?:with|(?:that|which) (?:has|had|have))\b)"
)
# "My wallet was in my jacket pocket and it fell out": the wallet did.
_KEPT_IN = re.compile(
    r"\b(?:in|inside|into|on|onto|on top of|under|out of|from|next to|beside|behind) (?:the|my|our|a|an|his|her) "
    r"(?:(?!(?:and|or|but|so|when|while|my|our|the|an?|it|they|i|we|is|was|were|are)\b)\w+ ){0,2}?"
    rf"(?:{NOUN_WORDS}|bags?|pockets?|hands?|lap|seat|rack|shelf|table|floor)\b(?: pockets?\b)?(?: of (?:my|the) \w+)?"
)
# "I left my gym bag, my towel is in it": the bag was lost.
_IN_IT = re.compile(
    r"\b(?:and |with )?(?:my|the|an?|some) (?:(?!(?:my|the|its?|on|is|are|was|were)\b)\w+ ){1,6}"
    r"(?:is|are|was|were) (?:all |still |also )?(?:in it|inside|in there|in them)\b"
)
TOLD = re.compile(r"\b(?:says?|said|saying|thinks?|mine|should have|meant|remember|sure)\b")
# "I lost the guitar pin" is about a mark.
ON_IT = re.compile(
    r" (?:pin|badge|patch|sticker|decal|charm|key ?chain|key ?ring|toy|print|logo)s?\b"
)
# "It's yellow, the ribbon"
LAST_COMES_THE_PART = re.compile(
    rf"^(?:its|it is|theyre) {SHADE}{COLOR} the (\w+)\b(?! (?:is|was|are|were|isnt|has)\b)"
)
_MARK_FOLLOWS = re.compile(
    r"(?<=\w) (?:with|(?:that|which|and it|it|they) (?:has|have|had)|its got|theres|there is)\b"
)
_SAID_AGAIN = re.compile(
    r"(?<!its)(?<!is)(?<!was)(?<!theyre)(?<!are)(?<!were)(?<!and)(?<!not) (?=(?:its|it is|it was|theyre|they are|an?) )"
)
# "No books, no laptop, just clothes"
NOR = re.compile(
    r"\bno (?!no\b|wait\b|sorry\b)(?:\w+ ){1,2}(?:and |or )?no (?!(?:its?|no|not|an?|the|my|i)\b)\w"
)
SOMEONE_DOES = re.compile(r"\b(?:i|we|you|he|she|they|is|are|was|were|but)\b")
CONNECTED = re.compile(r"(?:(?:and|but|also|so|oh|plus|well)\b ?)*")
_NOT = (
    r"(?:not|isnt|wasnt|arent|werent|is not|was not|are not|were not|instead of|rather than|never)"
)
_QUITE = r"(?: (?:an?|the|my|really|actually|exactly|quite|even|that|so))*"
DENIED = re.compile(rf"\b{_NOT}{_QUITE} {SHADE}(?P<c>{COLOR})\b")
# "It's not really orange" and nothing else.
ONLY_DENIED = re.compile(
    rf"(?:(?:no|well|oh|sorry|actually|its|it|is|was|theyre|they|thats|that|the \w+) )*{_NOT}{_QUITE} {SHADE}{COLOR}"
)
# "I have to ask my wife first" and "no need to hurry" describe nothing.
NO_CLUE = re.compile(
    r"\bno (?:need|reason|time|point)\b|\b(?:i|we)(?: dont| do not)? (?:have|need|want) to\b"
)
# "I found my gloves but not my hat": only the hat is lost.
FOUND_OTHER = re.compile(
    r"^.*\bfound (?:my|our) (?:\w+ )?\w+ but (?:not|(?:i |we )?(?:still )?(?:cant|cannot|couldnt|didnt) find) (?=(?:my|our)\b)"
)
KEPT = re.compile(
    r"(?:its|it is|it was|theyre|they are|they were) (?:on|in|inside) (?:an?|the|my|its|their) \w"
)
SAME_ROUTE = re.compile(
    r"\b(?:on |in )?(?:the |that )?same (?:train|bus|line|route|tram|trip|ride|journey)\b"
)
NEXT_THING = re.compile(rf"(?: and| plus)?(?: also)?(?: (?:my|our|a|an|the|some))?(?: {COLOR})? $")
STORY = re.compile(r"\b(?:when|while|because|since|as|after|before|next to|near)\b")
OWN_WORDS = rf"(?: (?:my|our|a|an|the|this|that|some|{SHADE}{COLOR}|small|big|large|little|old|new|leather))* "
# Words that may stand before a bare correction such as "no, it's a blue one".
OPENING = re.compile(
    r"^(?:no|nope|nah|yes|yeah|oh|well|so|like|i mean|i meant|i said|i think|i believe|it is|it was|it should be|its|"
    r"theyre|they are|they were|they should be|these are|those are|colou?r(?= )|"
    rf"more(?= {SHADE}{COLOR}\b)|"
    r"thats|that is|that was|this is|more like|rather|really|should be|is|was|a|an|the|my|"
    rf"in(?= {SHADE}{COLOR}$)|maybe|probably|kind of|"
    r"sort of|definitely|just|and|but|on|more of|yep|sorry|sure)\b ?"
)
CLOSING = re.compile(
    r" ?\b(?:by the way|please|sorry|actually|instead|i think|one|1|in colou?r|colou?red|on|on the|thanks|not)$"
)
PLACES = set(
    "train bus tram station stop platform house home office work seat carriage line metro subway building airport city "
    "country room hotel school way door queue escalator street".split()
)
# How a caller names a thing beyond its kind and color: "library book", "big striped umbrella".
_BEFORE_THING = re.compile(
    r"\b(?:my|a|an|the|our|some|this|that|his|her|their|is|was|are|were|its|theyre|and|or|lost|left|forgot|dropped|missing|misplaced|find|for|"
    r"with|of|two|three|own)\b"
)
_SAYS_NOTHING = set(
    "favorite favourite beloved dear only stupid silly damn bloody poor other good nice really very pair of set bunch".split()
) | set(say.PERSON.split("|"))
OWNER = re.compile(r"(?:\S+ )*?(\S+)['’]s? ")
NOBODY = re.compile(
    r"(?:wo)?mens?|kids?|child(?:ren)?s?|lad(?:y|ies)|girls?|boys?|bab(?:y|ies)|drivers?|levis?",
    re.I,
)
_SAME_THING = set(
    "rucksack knapsack mobile smartphone smart cellphone cell phone brolly bottle key headphone wristwatch luggage "
    "spectacles billfold back pack hand bag".split()
)
NOT_AN_ITEM = re.compile(
    r"\b(?:what|who|where|why|when|how|tell|give|show|which|say|are|is|am|was|were|can|could|would|do|does|did|will|"
    r"hello|hi|hey|bye|goodbye|thank|thanks|sorry|please|representative|agent|operator|driver|conductor|passenger|police|human|person|yes|no|ok|okay|i|"
    r"you|we|me|he|she|they|something|it|things|stuff|item|thing|everything|anything|nothing|one|that|them|this|here|"
    r"there|mind|wrong|number|again|later|today|tomorrow|line|bus|report|reference|know|think|try|hear|out|thats|its|"
    r"im|ill|id|ive|names?(?! (?:tag|badge|plate)\b)|problem|question|address|email|all|set|done|finished|skip|pass|unknown|none|nope|nah|dunno|cancel|stop|mine|favorite|own|also|old|"
    rf"since|after|before|during|until|says?|said|saying|told|thinks?|(?:{say.PERSON})s?)\b|"
    r"\b(?:mistakes?|bad|fault|error|apolog(?:y|ies)|goodness|god|gosh)$"
)


def spoken(code):
    return ", ".join(code[:4]) + ". " + ", ".join(code[4:])


def nickname(text, second_try=False):
    """The caller's own words for an object without a category, or nothing."""
    text = re.sub(
        r"^(?:(?:its|it was|it is|just|maybe|i think|i mean|and|like|oh|so|well|yeah|hi|hello|hey|hiya|good|morning|"
        r"afternoon|evening|there|mira) )*",
        "",
        text,
    )
    text = re.split(
        r"\b(?:on|at|in|near|from|under|behind|when|while|because|somewhere|yesterday|last|this morning|and|or|but|with|to|for|"
        r"is|was|are|were|still|i think|i guess|i believe|maybe|probably|please|sorry)\b",
        text,
    )[0].strip()
    owned = re.match(r"(?:my|a|an|the|our|some|his|her|their)\b ?", text)
    if not (owned or second_try):
        return ""
    text = re.sub(rf"\b{SHADE}{COLOR}\b", "", text[owned.end() if owned else 0 :])
    # "My cap, it's red" and "my cap, the cap is green" name a cap.
    text = re.split(
        r"\b(?:its|it|theyre|they|the|my|a|an|has|have|had|got|which|that|who)\b", text
    )[0]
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


def names_a_thing(text):
    return bool(nickname(say.without_routes(text)))


def without_places(text):
    """Blanks for "in my jacket pocket", so that the other words keep their positions."""
    for other in (_IN_IT, _KEPT_IN):
        text = other.sub(lambda m: " " * len(m[0]), text)
    return text


class Call:
    def __init__(self, finder, reports, source="web", session=None):
        self.finder, self.reports, self.source = finder, reports, source
        self.first_session = session or secrets.token_hex(18)
        self.filed = 0
        self.misses = 0
        self.finder_calls = self.looked = self.parted = self.renamed = self.meant = False
        self.called = ""  # an unknown word that has just replaced the item
        self.correction = None  # (filed report, what the caller wants changed in it)
        # The last turn asked for a change, so a yes answers that. "changed": with a new fact.
        self.fresh = ""
        self.history = []  # the reports filed in this call
        self.other_routes = {}  # where the waiting items were lost, if somewhere else
        self.greeting = PHONE_HELLO if source == "phone" else HELLO
        self.reset(self.greeting)

    def reset(self, opening, waiting=()):
        self.session = self.first_session
        if self.filed:
            # One row per session keeps a repeated save harmless, so another item in
            # the same call needs a session of its own.
            name = f"{self.first_session}/{self.filed + 1}"
            self.session = hashlib.sha256(name.encode()).hexdigest()
        self.stage, self.last = "item", opening
        self.item = self.color = self.route = self.code = self.vehicle = ""
        self.clues, self.waiting = [], list(waiting)  # waiting: items for later reports
        self.other_routes = {k: v for k, v in self.other_routes.items() if k in self.waiting}
        self.words = []  # the caller's own names for the item, for staff
        self.partial_reference = self.keys = self.corrects = ""
        self.lead = None
        self.tries = self.route_tries = 0
        # What a yes would answer now. "asked": the filing question. "offered": a
        # reminder to say yes. Empty: something else, so a yes brings the question back.
        self.consent = ""
        self.ended = self.asked_kind = self.skipped = self.leaving = False
        self.cut_off = False  # the reference may not have been heard to the end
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
        corrects = [f"corrects reference {self.corrects}"] if self.corrects else []
        return "; ".join(corrects + self.words + self.clues)

    @property
    def place(self):
        return "with the route unknown" if self.route in ("", "Unknown") else "on " + self.route

    def spell(self, code):
        return spoken(code) if self.source == "phone" else f"{code[:4]} {code[4:]}"

    def view(self):
        return {
            "message": self.last,
            "phase": self.stage,
            "item": self.label,
            "route": self.route,
            "code": self.code,
            "ended": self.ended,
            "next": self.waiting[0] if self.waiting else "",
            "correction": bool(self.correction) and self.stage == "done",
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
        """The last reply was cut off or never sent."""
        self.consent = ""
        self.cut_off = self.stage == "done"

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
        self.looked = True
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
        # A lone key, such as 1 for yes, is no reference.
        if not keys or (self.item and len(keys) == 1):
            return self.asking(self.last)
        self.keys = keys
        count, left = len(keys), 8 - len(keys)
        return self.asking(
            f"I have {count} digit{'s' if count > 1 else ''}. Please key in the other {left}, "
            "or press star to start again."
        )

    def join_keys(self, text):
        """The caller keyed a part of a reference and speaks now. Returns a reply or None."""
        if self.item or not (heard := say.reference_digits(text, loose=True)):
            if self.item:
                self.keys = ""
            return None
        keys, self.keys = self.keys, ""
        if len(heard) == 8 or self.partial_reference:
            return None
        self.stage, self.partial_reference = "lookup", keys
        if heard == keys:  # read aloud while keying
            return self.say("lookup", f"Please say the remaining {8 - len(keys)} digits.")
        return None

    def nudge(self, count):
        """The caller has been silent for a while."""
        if count > 2:
            self.ended, self.consent = True, ""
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
        if self.stage == "done" and self.spell(self.code) in reply:
            self.cut_off = False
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
        if asked and say.WANTS_REPORT.search(text) and not say.LOSS.search(text):
            self.partial_reference = ""
            return self.say("item", "All right. What did you lose?")
        if (asked or rest is not None) and (
            say.NO_REFERENCE.search(text) or (asked and say.is_enough(text))
        ):
            self.partial_reference = ""
            return self.say("item", say.NO_REFERENCE_REPLY)
        if rest is not None:
            self.partial_reference = ""
        if not digits:
            if rest is None and (
                say.LOSS.search(text) or nouns_in(text) or bag_in(text) is not None
            ):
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
        parted, self.parted, self.ended = self.parted, False, False
        raw = say.tidy(raw)[:400]
        if not self.item or self.stage == "done" or say.other_question(norm(raw)):
            raw = say.without_office(raw)
        if not self.item and not self.asked_kind:
            raw = say.without_own_name(raw)
        text = norm(raw)
        if parted and not self.cut_off and self.is_farewell(text):
            self.ended = self.parted = True
            return "Goodbye."
        reply = self.join_keys(text) if self.keys else None
        if reply is None:
            reply = self.respond(raw, text)
        if self.item:
            self.keys = ""
        if reply == WAIT:
            # "Okay" now answers the pause, not the question before it.
            self.consent = self.consent and "offered"
            return reply
        return self.asking(reply)

    @staticmethod
    def is_farewell(text):
        """More polite words after the goodbye."""
        return (
            say.is_thanks(text)
            or say.is_okay(text)
            or say.is_goodbye(text)
            or say.is_finished(text)
            or say.is_no(text)
        )

    def respond(self, raw, text):
        if not text or say.is_repeat(text):
            return self.last
        raw, text = self.after_pause(raw, text)
        leaving, self.leaving = self.leaving, False
        if say.is_emergency(text) or (
            not self.item and say.about_person(text) and not nouns_in(text) and bag_in(text) is None
        ):
            return say.EMERGENCY
        if self.stage == "done":
            return self.after_filing(raw, text)
        if code := say.reference_in(text, self.stage == "lookup"):
            return self.answer_lookup(code)
        if self.stage == "cancelled":
            return self.after_cancel(raw, text)
        # A pleasantry or a question may come with a fact in the same breath.
        tells = self.tells(text)
        goodbye = say.is_goodbye(text)
        asks = raw.endswith("?")
        if self.stage == "confirm" and not goodbye and say.is_yes(self.without_item(text), asks):
            if self.consent:
                return self.file()
            if QUESTION in self.last:
                return self.last
            return "Please tell me the right item, color or route, or say cancel."
        # "It's not mine, I found it" comes from a finder.
        back = say.got_it_back(text, self.item) and not (
            self.finder_calls or say.FOUND.search(text)
        )
        if goodbye or (say.leaves(text) and not tells):
            gives_up = back or say.is_stop(text) or say.REFUSAL.match(text) or say.is_no(text)
            glad = "Glad you have it back. " if back and self.item else ""
            return glad + self.goodbye(leaving or bool(gives_up or re.search(r"\bno\b", text)))
        answer = say.side_answer(text)
        if answer and not tells:
            return self.aside(answer)
        if say.is_hold(text) and not tells:
            return WAIT
        if not self.item:
            if back or say.WITHDRAWS.search(text):
                self.looked = True
                return self.say("item", RETURNED if back else WITHDRAWN)
            if self.looked:
                if reply := self.after_lookup(text):
                    return reply
                self.looked = say.is_thanks(text)
            if self.stage in ("item", "lookup"):
                reply = self.reference_turn(text)
                if reply is not None:
                    return reply
            if self.has_found_something(text):
                return say.FOUND_REPLY
        elif say.reference_request(text) is not None and self.stage != "detail":
            return self.aside("Say start over if you would rather check a report.")
        if self.is_private(raw, text):
            return self.aside(PRIVACY) if self.stage == "confirm" else PRIVACY
        if say.RESTART.fullmatch(text) or say.NEW_REPORT.fullmatch(text):
            return self.reset(self.greeting)
        agrees = self.stage == "confirm" and self.consent == "asked" and say.is_okay(text)
        if agrees and re.search(r"\bfine\b.*\bthank", text):
            return self.aside("Is that a yes?")  # "fine, thanks" may also be a no
        if say.is_thanks(text) and not say.is_no(text) and not agrees:
            return self.aside("You’re welcome.")
        if self.item and back:
            return "Glad you have it back. " + self.cancel()
        if (
            say.is_stop(text)
            or (self.item and say.REFUSAL.match(text))
            or (say.is_no(text) and self.stage == "confirm")
        ):
            return self.cancel()
        if self.stage == "confirm" and say.is_okay(text):
            return self.file() if self.consent == "asked" else self.aside("Is that a yes?")
        reply = self.take_facts(raw, text)
        return f"{answer} {reply}" if answer else reply

    @staticmethod
    def after_pause(raw, text):
        """ "Let me think. A green dinosaur": what follows the pause is the answer."""
        if say.is_hold(text):
            for offset, words in say.clauses(raw):
                if say.is_hold(words):
                    continue
                rest = say.words_between(raw, offset)
                told = norm(rest)
                if (
                    say.is_no(told)
                    or say.REFUSAL.match(told)
                    or say.route_in(told)
                    or say.colors_in(told)
                    or DESCRIBES.search(told)
                    or say.is_enough(told)
                    or any(told.endswith(told[a:b]) for a, b, _ in nouns_in(told))
                    or re.fullmatch(r"an? \w+(?: \w+)?", told)
                ) and not say.is_hold(told):
                    return rest, told
                break
        return raw, text

    def is_private(self, raw, text):
        """ "Hi, my name is Anna, I lost my hat" is no reason to stop a caller."""
        known = bool(self.item or self.asked_kind)
        return (
            bool(BLOCKED.search(raw))
            or say.is_personal(text, named=known)
            or known
            and say.introduces(raw)
        )

    def without_item(self, text):
        """ "Please file a report for my black hat on Line 1" agrees only when all is right."""
        named = re.compile(
            rf" (?:for|about) (?:my|the|that|this) (?:{SHADE}(?P<c>{COLOR}) )?{re.escape(self.item)}\b"
        )
        m = named.search(text)
        if m and m["c"] and COLORS[m["c"]] not in self.color.split(" and "):
            return text
        if m and say.route_in(text) == self.route:
            text = say.without_routes(text)
        return named.sub("", text)

    def tells(self, text):
        """Whether the sentence holds a fact, not only a question or a pleasantry."""
        if self.item:
            return bool(say.route_in(text, self.stage == "route") or CLUE.search(text))
        about = say.LOSS.search(text) or re.search(
            r"\b(?:have|has|had|find|found|seen|got|hand(?:ed)? in|turn(?:ed)? in|br(?:ing|ought)(?: in)?|about) "
            r"(?:my|our|an?|the|some|any)\b",
            text,
        )
        return bool(about and self.find_object(text))

    def after_lookup(self, text):
        """The caller has heard a status and may be done."""
        if say.WANTS_REPORT.search(text) and not self.find_object(text):
            return "All right. What did you lose?"
        if say.is_finished(text) or (
            self.stage == "item" and (say.is_no(text) or say.is_enough(text))
        ):
            return self.goodbye(sure=True)
        if self.stage == "item" and (say.is_okay(text) or say.is_yes(text)):
            return "Say goodbye to finish, or tell me about something you lost."
        return ""

    def has_found_something(self, text):
        """A finder stays a finder until something of their own is lost."""
        own = say.OWN_LOSS.search(text) or say.WANTS_REPORT.search(text)
        again = say.RESTART.fullmatch(text) or say.NEW_REPORT.fullmatch(text)
        self.finder_calls = say.found_something(text) or (
            self.finder_calls and not own and not again
        )
        return self.finder_calls

    def cancel(self):
        return self.say("cancelled", CANCELLED_NEXT if self.filed else CANCELLED)

    def goodbye(self, sure):
        """The first goodbye in the middle of a report gets a reminder. The next one ends the call."""
        if self.item and not sure:
            self.leaving = True
            return self.aside(f"{'This' if self.filed else 'Your'} report is not filed yet.")
        self.ended = self.parted = True
        if self.item and not self.filed:
            return "All right, nothing is filed. Goodbye."
        if self.filed:
            return "All right. Your earlier report stays filed. Goodbye."
        return "Thank you for calling Lostline. Goodbye."

    def file(self):
        self.consent = "offered"  # if the database fails, only a clear yes tries again
        self.code = self.reports.file(
            self.session, self.source, self.label, self.route, self.notes, self.lead
        )
        self.filed += 1
        self.history.append(
            (self.code, (self.item, self.color, self.route), self.words, self.clues)
        )
        hint = " You can say repeat." if self.source == "phone" else ""
        if self.waiting and self.filed < MAX_REPORTS:
            hint += f" For your {self.waiting[0]}, say new report."
        return self.say(
            "done",
            f"Filed for staff review. Your reference is {self.spell(self.code)}. "
            f"Keep it for the transit desk.{hint}",
        )

    def after_filing(self, raw, text):
        reference = f"Your reference is {self.spell(self.code)}."
        fresh, self.fresh = self.fresh, ""
        new = say.NEW_REPORT.fullmatch(text)
        if self.correction:
            # "Okay" agrees only when there is a new fact to file.
            agrees = say.is_yes(text) or (fresh == "changed" and say.is_okay(text))
            if fresh and agrees or new and not re.search(r"\b(?:another|second|more|else)\b", text):
                return self.corrected_report()
        still = f"Your report is filed. {reference} Say new report, repeat or goodbye."
        if say.is_yes(text):
            return still if fresh else self.last
        refused = say.is_no(text) and not say.is_stop(text)
        leaves = say.leaves(text) and not say.LOSS.search(text)
        polite = say.is_thanks(re.sub(r" good (?:day|night|evening)$", "", text))
        if (
            refused
            or leaves
            or say.is_goodbye(text)
            or say.is_finished(text)
            or (polite and not say.is_thanks(text))
        ):
            self.ended = self.parted = True
            if self.cut_off:
                return f"{reference} Goodbye."
            return "Keep your reference for the transit desk. Goodbye."
        if polite:
            return "You’re welcome. Say repeat to hear the reference again, or goodbye to finish."
        code = say.reference_in(text)
        if code and code != self.code:
            return self.lookup(code)
        if not code and self.is_private(raw, text):
            return f"{PRIVACY} {reference}"
        if say.got_it_back(text, self.item, filed=True):
            return f"Glad you have it back. Please tell the transit desk. {reference}"
        if say.WITHDRAWS.search(text) or re.search(r"\b(?:cancel|withdraw|delete)\b", text):
            self.correction, self.fresh = None, "asked"
            return f"{WITHDRAWN} {reference}"
        if new or self.names_next(text):
            return self.next_report(raw, text)
        if (
            code
            or (say.reference_request(text) is not None and not say.HOW_TO_CHECK.search(text))
            or re.search(
                r"\b(?:is|was|has|have(?! to)|did)\b.*\b(?:found|find|there|ready|news)\b", text
            )
        ):
            return f"{STATUS[self.reports.status(self.code)]} {reference}"
        if answer := say.side_answer(text):
            return f"{answer} {reference}"
        if say.is_hold(text):
            return WAIT
        wondering = say.other_question(text) or raw.endswith("?")
        report, change = self.report_to_correct(raw, text, wondering)
        if change:
            if self.filed >= MAX_REPORTS:
                return f"{WITH_STAFF} {LIMIT} {reference}"
            self.correction, self.fresh = (report, raw), change
            return f"{UNCHANGED} {reference}"
        if re.search(r"\b(?:check|look up) (?:another|a different|my other)\b", text):
            return "Please say its eight digits, one by one."
        if wondering and not re.search(
            r"\b(?:filed?|report|reference|status|numbers?|digits?)\b", text
        ):
            return f"I can’t answer that one, but staff can. {reference}"
        return still

    def report_to_correct(self, raw, text, wondering):
        """(filed report, "changed" or "asked") for a correction. A mere remark changes nothing."""
        named = {kind for *_, kind in nouns_in(text)}
        report = next((r for r in reversed(self.history) if r[1][0] in named), self.history[-1])
        trial = copy.copy(self)
        trial.start_from(report)
        trial.take_facts(raw, text)
        if (trial.item, trial.color, trial.route) != report[1]:
            return report, "changed"
        asked = REQUEST_TO_ADD.match(text) or (ADDS.match(text) and not wondering)
        if asked and trial.clues != report[3]:
            return report, "changed"
        meant = re.search(r"\bi (?:said|meant)\b", text)
        return report, "asked" if meant or say.is_wrong(text) or CHANGE.search(text) else ""

    def start_from(self, report):
        """A new report with the facts of a filed one."""
        code, facts, words, clues = report
        self.reset("What should I change?", self.waiting)
        self.item, self.color, self.route = facts
        self.words, self.clues = list(words), list(clues)
        self.corrects, self.stage = code, "confirm"
        self.search()

    def corrected_report(self):
        """A second report with the facts of the filed one and the correction."""
        (report, raw), self.correction = self.correction, None
        code = self.code
        self.start_from(report)
        reply = self.take_facts(raw, norm(raw))
        if report[1] == (self.item, self.color, self.route) and report[3] == self.clues:
            return self.say(
                "confirm", f"I have your {self.label} {self.place}. What should I change?"
            )
        return f"Your last reference was {self.spell(code)}. {reply}"

    def names_next(self, text):
        """The caller goes on with another item: "I also lost my hat", "and now the wallet"."""
        found = nouns_in(text)
        if self.names_waiting(text):
            return True
        if any(kind == facts[0] for *_, kind in found for _, facts, *_ in self.history):
            if not OTHER_ONE.search(text):
                return None  # "The backpack was red" is about a filed report
        if say.LOSS.search(text):
            return self.find_object(text)
        filler = r"(?:(?:ok|okay|and|now|then|next|also|for|please|yes|my|the|a|an|our|oh|what|about|some|two|pair of) )*"
        return found and re.fullmatch(rf"{filler}(?:{SHADE}{COLOR} )?", text[: found[0][0]])

    def names_waiting(self, text):
        """ "My umbrella", and nothing else, for an item that still waits for its report."""
        found = nouns_in(text)
        only = found and re.fullmatch(
            rf"(?:(?:and|now|then|next|for|please|yes|ok|okay|my|the|{SHADE}{COLOR}) )*",
            text[: found[0][0]],
        )
        if only and text[found[0][1] :] in ("", " please") and found[0][2] in self.waiting:
            return found[0][2]
        return ""

    def next_report(self, raw, text):
        if self.filed >= MAX_REPORTS:
            return LIMIT
        self.correction = None
        first, route, waiting = self.code, self.route, self.waiting
        start = f"Your last reference was {self.spell(first)}. "
        found = None if say.NEW_REPORT.fullmatch(text) else self.names_next(text) and nouns_in(text)
        named = found[0][2] if found else ""
        if waiting and (not text or say.NEW_REPORT.fullmatch(text)):
            named = waiting[0]
        there = self.other_routes.get(named, route)
        self.reset("What else did you leave behind?", [w for w in waiting if w != named])
        if say.NEW_REPORT.fullmatch(text) and not named:
            return start + self.last
        if named in waiting:
            # Things lost together were on the same route.
            self.item, self.route = named, there
            if say.NEW_REPORT.fullmatch(text) or not text:
                return self.next_question(start)
            self.stage = "confirm"
            reply = self.take_facts(raw, text)
            return start + (reply if self.last in reply else self.next_question())
        if SAME_ROUTE.search(text):
            self.route = route
        return start + self.take_facts(raw, text)

    def after_cancel(self, raw, text):
        if say.RESTART.fullmatch(text) or say.NEW_REPORT.fullmatch(text):
            return self.reset(self.greeting)
        tells = self.tells(text)
        if self.item and say.asks_to_file(text):
            return self.next_question()
        if say.is_goodbye(text) or say.is_finished(text) or (say.leaves(text) and not tells):
            return self.goodbye(sure=True)
        if say.is_no(text) or say.is_okay(text) or say.is_thanks(text) or say.REFUSAL.match(text):
            return self.last
        if say.got_it_back(text, self.item):
            return "Glad you have it back. " + self.last
        if (answer := say.side_answer(text)) and not tells:
            return self.aside(answer)
        if say.is_hold(text):
            return WAIT
        if self.is_private(raw, text):
            return PRIVACY
        if not self.item:
            self.stage, self.last = "item", self.greeting
            return self.take_facts(raw, text)
        if named := self.names_waiting(text):
            there = self.other_routes.get(named, self.route)
            self.reset(self.greeting, [w for w in self.waiting if w != named])
            self.item, self.route = named, there
            return self.next_question()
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
        losses = sorted(
            [*say.LOSS.finditer(text), *say.NOT_HAVING.finditer(text)], key=lambda m: m.start()
        )
        # "I found my hat but lost his gloves": the gloves are gone.
        losses = [m for m in losses if m[0] != "found my"] or losses
        went = self.went_missing(text)
        spans, unnamed = [], None
        for i, loss in enumerate(losses):
            if went and went[0] <= loss.start() < went[1]:
                return went[2]
            end = losses[i + 1].start() if i + 1 < len(losses) else len(text)
            part = text[loss.end() : end]
            if stop := re.search(r"\b(?:because|when|while|but|which)\b|" + CLUE.pattern, part):
                part = part[: stop.start()]
            if re.search(r"\bat (?:home|work|the office)\b", part):
                continue
            alone = without_places(part)
            things, inside = nouns_in(alone), nouns_in(part)
            if inside and not things and (bag_in(alone) is not None or names_a_thing(alone)):
                part = alone  # "my retainer in a blue box"
            else:
                things = things or inside
            spans += [(a + loss.end(), b + loss.end(), kind) for a, b, kind in things]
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
        if went:
            return went[2]
        # "Brown, with a photo of my dog": the dog is not lost.
        picture = re.search(r"\b(?:with an?|it has|it had|its got|photo of|picture of)\b", text)
        told = text[: picture.start()] if picture and not losses else text
        alone = without_places(told)
        # "My retainer in a blue box"
        found = [] if names_a_thing(alone) and not nouns_in(alone) else nouns_in(told)
        return found[0] if found and unnamed is None else None

    def went_missing(self, text):
        """(start, end, thing) for "my keys were gone": the thing right before the verb."""
        for m in say.WENT.finditer(text):
            before = without_places(text[: m.start()])
            # "My backpack with my laptop is gone": not the laptop.
            owner = OWNER_OF.search(before)
            if owner and not SOMEONE_DOES.search(before, owner.end()):
                before = before[: owner.end()]
            near = [
                n
                for n in nouns_in(before)
                if len(rest := before[n[1] :].split()) <= 3
                and not {"i", "we", "you", "he", "she", "someone"} & set(rest)
            ]
            if near:
                return m.start(), m.end(), near[-1]
            mine = re.search(r"\b(?:my|our) (?:\w+ ){1,3}$", before)
            if mine and bag_in(mine[0]) is None and (name := nickname(mine[0])):
                thing = self.locate(text, name, self.finder.guess(name) or name)
                return m.start(), m.end(), thing
        return None

    @staticmethod
    def locate(text, name, kind=None):
        start = text.find(name)
        start = start if start >= 0 else len(text)
        return start, start + len(name), kind or name

    def names(self, text):
        """The words that stand for the item: its kind, "bag" and the caller's own word."""
        own = [norm(words).split()[-1] for words in self.words if norm(words)]
        said = [text[a:b] for a, b, kind in nouns_in(text) if self.item and kind == self.item]
        return {w for w in (self.item, *self.item.split()[-1:], "bag", *own, *said) if w}

    def own_names(self, text):
        """`names` where "a red bag" is another thing than the laptop in it."""
        names = self.names(text) - (set() if BAGS.search(self.item) else {"bag"})
        return names | (
            {"cover"} if self.item in ("book", "notebook", "passport", "diary") else set()
        )

    def about_part(self, clause):
        """ "The handle is not brown", but not "the boots are not brown"."""
        thing = (
            re.search(r"\bthe (?:\w+ )?(\w+) (?:is|was|are|were|isnt|wasnt|arent|werent)\b", clause)
            # "It's not a red ribbon"
            or re.search(rf"\b{_NOT} an? {SHADE}{COLOR} (?!its?\b|not?\b|but\b|and\b)(\w+)", clause)
            or LAST_COMES_THE_PART.search(clause)
        )
        item = self.names(clause) | {"item", "thing", "one", "color", "colour"}
        return bool(thing) and thing[1] not in item

    def statement(self, text, marked=False):
        """(item, color) when the sentence only names them: "no, it's a blue suitcase"."""
        # "A guitar" answers the question about a detail. "No, a guitar" corrects the item.
        asking_detail = self.stage in ("detail", "retry")
        corrected = marked
        marked = marked or not asking_detail
        if KEPT.match(text) or re.search(r"\bmy other\b", text):
            return "", ""  # "They're on a ring with a small tower", "that's my other one"
        its = re.match(r"(?:its|it is|it was|thats|that was|theyre|they are|they were)\b", text)
        text = re.sub(rf"\bmore ({SHADE}{COLOR}) than {SHADE}{COLOR}\b", r"\1", text)
        text = _MARK_FOLLOWS.split(text)[0]
        current = "|".join(map(re.escape, sorted(self.names(text), key=len, reverse=True)))
        subject = re.compile(
            rf"^(?:{current}|item|colou?r|thing)(?: itself)? (?:is|was|are|were|should be)\b ?"
        )
        text = re.sub(
            rf"\b(?:and |but )?(?:(?:it|they) )?{_NOT}{_QUITE} {SHADE}(?:{COLOR}|{NOUN_WORDS}|bag)\b",
            " ",
            text,
        )
        text = " ".join(text.split())
        owned = re.search(rf"\bmy (?!(?:{current})\b)(?=\w)", text)
        article = self.renamed and (
            re.search(r"\ban? (?=\w)(?!.* one$)", text) or self.meant and not its
        )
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
                rf"(?:(?:{SHADE}{COLOR}|and|small|big|large|little|old|new|leather) )*+",
                text[:start],
            ):
                if not (marked or (its and kind in TYPES)):
                    return "", ""
                return kind, say.color_of(text, start, end, text[start:end])
        if marked and (bag := bag_in(text)) and len(text.split()) <= 3:
            return bag, ""
        # "My initials" is a detail. Only a plain correction brings in an unknown word.
        told = re.search(r" (?:is|are|was|were)\b", text)  # "sorry, my English is bad"
        if (
            (owned or article)
            and corrected
            and not (asking_detail or told)
            and len(text.split()) <= 3
        ):
            if name := nickname("my " + text):
                self.called = name
                return self.finder.guess(name) or name, " and ".join(say.colors_in(text))
        return "", ""

    def parts(self, raw, text):
        """The sentence cut where a correction starts: (offset, words, clauses)."""
        found, at, ends = [], 0, []
        for m in FIX.finditer(text):
            # "The handle is actually black" is one statement about the handle.
            told = re.search(r"\bthe \w+ (?:is|are|was|were) $", text[: m.start()])
            if not (told and m[0] == "actually" and self.about_part(told[0])):
                ends.append((m.start(), m.end()))
        ends.append((len(text), len(text)))
        for end, following in ends:
            clauses = [
                text[max(a, at) : min(a + len(words), end)].strip()
                for a, words in say.clauses(raw)
                if a < end and a + len(words) > at
            ]
            if text[at:end].strip():
                found.append((at, text[at:end], [c for c in clauses if c]))
            at = following
        return found

    def second_item(self, text):
        """Another lost thing in the same call, as (start, item). It waits for its own report."""
        # An answer about the mark may list things: "it has a pen and a notebook".
        asked = self.stage in ("detail", "retry")
        whole, text = text, self.without_last_route(text)
        m = SECOND.search(text)
        if m and text != whole and not re.search(r"\b(?:and|plus|also|too|as well)\b", m[0]):
            m = None  # "I left my scarf on Bus 12" corrects both
        if m and not ANOTHER.search(m[0]):
            joined = re.search(r"\b(?:and|plus|also)\b|\bbut (?:my|our)\b", m[0])
            if asked or not joined or DESCRIBES.search(text[: m.start()]):
                m = None
        if m or (not asked and (m := self.and_things(text))):
            kind = nouns_in(m[0])[-1][2]
        elif (m := ALSO_LOST.search(whole)) and (found := self.find_object(whole[m.start() :])):
            kind = found[2]
        else:
            return None
        return (m.start(), kind) if kind != self.item else None

    def about_waiting(self, text):
        """ "The hoodie is green" while the report is about the charger."""
        for start, end, kind in nouns_in(text)[:1]:
            told = re.match(r" (?:is|was|are|were|has|have|had|says)\b", text[end:])
            if told and re.fullmatch(r"(?:(?:and|the|my|oh|so|also) )*", text[:start]):
                return kind if kind in self.waiting and kind != self.item else ""
        return ""

    @staticmethod
    def without_last_route(text):
        """ "And my umbrella on Bus 12" without the route at the end."""
        spans = say.route_spans(text)
        same = [m.span() for m in SAME_ROUTE.finditer(text)]
        start, end = max([(a, b) for a, b, *_ in spans] + same, default=(0, 0))
        if not end or text[end:].strip() not in ("", "please", "too", "i think"):
            return text
        return re.sub(
            r"(?: (?:on|in|from|off|at|the|it was|i think|number))*$", "", text[:start].rstrip()
        )

    def and_things(self, text):
        """ "And gloves" or "Line 2, and gloves": nothing but a route may come before."""
        if not (m := AND_THINGS.search(text)):
            return None
        before = say.without_routes(text[: m.start()], self.stage == "route")
        return (
            m
            if re.fullmatch(r"(?:(?:yes|yeah|oh|please|ok|okay|it was|on|in|the)\b ?)*", before)
            else None
        )

    def note(self, clue):
        """Keep the caller's words for staff, without the caller's name."""
        clue = say.without_names(clue)
        if clue and clue not in self.clues:
            self.clues.append(clue)

    def take_facts(self, raw, text):
        """Read item, color, route and clue from a sentence, then ask the next question."""
        raw = say.corrected(raw)
        text = norm(raw)
        known, old = bool(self.item), (self.item, self.color, self.route)
        # "I said jacket, but it's a vest": an unknown word may take the place of the item.
        self.renamed = known and any(
            kind == self.item
            for m in re.finditer(rf"\b(?:i said|{_NOT}){_QUITE} (?={NOUN_WORDS}\b)", text)
            for _, end, kind in nouns_in(text[m.end() :])[:1]
            if m[0][0] != "i"
            or m[0].startswith(("isnt", "is not", "instead"))
            or re.match(r" (?:but|i meant?|actually)\b", text[m.end() + end :])
        )
        # "I said jacket, I meant vest" needs no article.
        self.meant = self.renamed and bool(re.search(r"\bi meant? (?!(?:my|the)\b)\w", text))
        self.called = ""
        if not known and (other := FOUND_OTHER.search(text)):
            raw = say.words_between(raw, other.end(), len(text))
            text = norm(raw)
        wondering = say.other_question(text) and not say.LOSS.search(text)
        prefix = ""
        if known and (other := self.about_waiting(text)):
            return self.aside(f"Let’s finish your {self.item} first. Your {other} comes next.")
        if rides := re.findall(r"\b(bus|train|tram|metro|subway)\b", text):
            self.vehicle = {"bus": "Bus", "tram": "Tram"}.get(rides[-1], "Line")
        if known and (second := self.second_item(text)):
            start, kind = second
            if kind not in self.waiting:
                self.waiting.append(kind)
                if route := say.route_in(text[start:]):
                    self.other_routes[kind] = self.numbered(route)
            raw = say.words_between(raw, 0, start)
            text = norm(raw)
            told = say.route_in(text, self.stage == "route") or say.colors_in(text)
            if not told and not DESCRIBES.search(text):
                return self.aside(ONE_ITEM)
            prefix = ONE_ITEM + " "
        bag = not known and self.describes_bag(text)
        if bag:
            # "What kind of bag?" - "It's a small black one with a zip."
            self.item, self.stage, known = "bag", "confirm", True
        if known and self.stage in ("detail", "retry") and self.denies_marks(raw, text):
            self.note(raw)
            self.skipped = True
            return self.propose()
        clue = aside = ""
        facts = False
        for offset, part, clauses in self.parts(raw, text):
            if self.item and known:
                marked = offset > 0 or bool(MARKER.search(text))
                done, piece = self.known_facts(raw, offset, part, clauses, marked)
                if not done and len(part.split()) >= 3 and DESCRIBES.search(part):
                    aside = self.quote(raw, offset, part)
            else:
                done, piece = self.first_facts(raw, offset, part, clauses)
            facts = facts or done
            clue = piece or clue
        if not self.item:
            return self.ask_item(text, clue)
        if self.waiting and not known:
            prefix = f"One item per report, so let’s start with your {self.item}. "
        if old[0] and old[0] != self.item and not bag:
            prefix = f"All right, your {self.item} instead. "
        unsure = say.route_choice(text)
        if unsure:
            self.route = ""
        changed = old != (self.item, self.color, self.route)
        clue = clue or (aside if facts else "")
        if facts and self.lead and old[0] == self.item:
            # "My backpack is orange, no dinosaur"
            if self.finder.takes_back(raw, self.lead) and not self.finder.takes_back(
                clue, self.lead
            ):
                clue = raw
        if bag and not facts:
            clue = raw if say.looks(text) or DESCRIBES.search(text) else ""
        elif known and not facts:
            handled = self.without_facts(raw, text, wondering)
            if handled is not None:
                return handled
            clue = clue or raw
        if known and not changed and not clue and self.stage in ("detail", "retry"):
            # The caller only said again what Mira knows: "they're silver keys".
            if self.tries:
                return self.propose(prefix)
            self.tries += 1
            again = say.route_in(text) and self.stage == "detail"
            return self.say("retry", ASK if again else MORE, prefix)
        if changed:
            self.tries = 0
        self.note(clue)
        if unsure:
            return self.say(
                "route", f"Was it {' or '.join(unsure)}? You can also say skip.", prefix
            )
        if known and clue and not changed and self.stage == "confirm":
            prefix = prefix or "I’ll add that. "
        return self.next_question(prefix, changed)

    def denies_marks(self, raw, text):
        """ "No stickers, just white", "no, just the keys": nothing special, and no correction."""
        said = [self.statement(claim, marked=True) for claim in claims(raw)]
        if say.is_enough(text) or say.route_in(text) or ("", "") in said:
            return False
        if any(item not in ("", self.item) for item, _ in said):
            return False
        same = all(color in ("", self.color) for _, color in said)
        return bool(NO_MARK.match(text) or (JUST.match(text) and same))

    def describes_bag(self, text):
        """The answer to "what kind of bag" tells how it looks or what is in it, not its kind."""
        if not self.asked_kind or say.LOSS.search(text) or say.other_question(text):
            return False
        plain = say.without_routes(text)
        if any(BAGS.match(kind) for *_, kind in nouns_in(plain)) or bag_in(plain):
            return False
        if self.statement(plain, marked=True)[0]:
            return False
        looks = say.looks(plain) or say.colors_in(plain) or DESCRIBES.search(plain)
        return bool(looks or not (nickname(plain, second_try=True) or say.last_number(plain)))

    def first_facts(self, raw, offset, part, clauses):
        """A sentence before the item is known, or a later part of the same sentence."""
        if route := say.route_in(part) or (
            self.asked_kind and not self.route and say.last_number(part)
        ):
            self.route = self.numbered(route)
        if self.item:  # a correction in the same breath
            item, color = self.restated(clauses, marked=True)
            self.replace(item, color)
            if item or color:
                return True, self.rest(raw, offset, part, clauses)
            return bool(route), self.tail(raw, offset, part, 0)
        found = self.find_object(part)
        plain = say.without_routes(part)
        bag = bag_in(plain) if not found else None
        if (
            say.is_enough(plain)
            or say.is_finished(plain)
            or say.is_okay(plain)
            or say.is_yes(plain)
        ):
            pass
        elif not found and bag is None:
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
                self.color = (
                    say.color_of(part, m.start(), m.end(), "bag")
                    or say.color_nearby(part, m.end(), clauses)
                    or self.color
                )
                return False, self.tail(raw, offset, part, m.end())
            alone = re.fullmatch(rf"(?:(?:my|an?|the) )?{SHADE}{COLOR} \w+", plain)
            # "Yellow raincoat, Line 5": the color is good even when the thing is not known.
            shade = say.colors_in(plain) if alone else []
            self.color = self.statement(plain)[1] or "".join(shade) or self.color
            return False, ""
        start, end, self.item = found
        self.color = (
            say.color_of(part, start, end, part[start:end])
            or say.color_nearby(part, end, clauses, self.item)
            or self.color
        )
        self.words = self.own_words(raw, offset, part, start, end)
        if not self.color:
            # "It's orange, my backpack"
            first = re.search(
                rf"\b(?:its|it is|it was) {SHADE}(?P<c>{COLOR}) (?:my|the|our) $", part[:start]
            )
            head = CLUE.split(say.without_routes(without_places(part)[end:]))[0]
            found = [COLORS[first["c"]]] if first else say.free_colors(head, self.own_names(part))
            self.color = "".join(found[:1])
        at, again = end, []
        for a, b, kind in nouns_in(part):
            if a <= at or re.match(r" (?:was|were|is|are|has|had|in)\b", part[b:]):
                continue
            gap = part[at:a]
            joined = re.search(r"\b(?:and|plus)\b", gap)
            if kind == self.item and not joined:
                # "My phone, a white iPhone" is one phone.
                self.color = self.color or say.color_of(part, a, b, part[a:b])
                again += self.own_words(raw, offset, part, a, b)
                continue
            routes = say.route_spans(gap)
            elsewhere = bool(routes and joined)
            # "My hat on Line 1 and an umbrella on Bus 12", "... and on Bus 12 my umbrella".
            before = elsewhere and joined.start() < routes[0][0]
            if elsewhere:
                gap = f" {say.without_routes(gap)} "
            if NEXT_THING.fullmatch(gap):
                if elsewhere:
                    if not self.waiting:
                        own = say.route_in(part[:end] if before else part[:a])
                        self.route = self.numbered(own) if own else ""
                    if before:
                        self.other_routes[kind] = self.numbered(routes[0][2])
                    elif later := say.route_spans(part[b:]):
                        self.other_routes[kind] = self.numbered(later[0][2])
                self.waiting.append(kind)
                at = b
        # A later clause may correct the first one: "a wallet, no, a purse, a red purse".
        if any(re.match(r"no\b|not\b", c) for c in clauses):
            self.replace(*self.restated(clauses, marked=True))
        self.words += again or self.looks_after(raw, offset, part, end, clauses)
        clue = self.tail(raw, offset, part, end)
        bare, cut = say.described_from(part, end, clauses), CLUE.search(part, end)
        if bare and not (cut and cut.start() < bare):
            clue = self.quote(raw, offset, part, bare)
        if not clue and self.tries and not say.LOSS.search(part):
            # "It's a white badge on a green lanyard" answers "just name the object".
            behind = say.without_routes(part[end:])
            if say.colors_in(behind) or say.looks(behind) or DESCRIBES.search(behind):
                clue = self.quote(raw, offset, part, end)
        return True, clue

    def own_words(self, raw, offset, part, start, end):
        """["library book"] when the caller's name for the item says more than its kind and color."""
        name, before = part[start:end], _BEFORE_THING.split(part[:start])[-1]
        lead = re.sub(rf"\b{SHADE}{COLOR}\b", "", before).split()
        if len(lead) > 3 or NOT_AN_ITEM.search(before) or say.route_in(before):
            lead = []
        nothing = _SAYS_NOTHING.issuperset(w.removesuffix("s") for w in lead)
        if nothing and (name.startswith(self.item) or _SAME_THING.issuperset(name.split())):
            return []
        first = start if nothing else start - len(before.lstrip())
        words = say.words_between(raw, offset + first, offset + end)
        # "Anna Smith's hat" is told without the name, "men's hat" is not.
        if (owner := OWNER.match(words)) and not NOBODY.fullmatch(owner[1]):
            words = words[owner.end() :]
            if words.lower().startswith(self.item):
                return []
        return [words]

    def looks_after(self, raw, offset, part, end, clauses):
        """The plain look of an item behind its name: "my phone, a white iPhone"."""
        found, at = [], 0
        for clause in clauses:
            a = part.find(clause, at)
            at = a + len(clause)
            cut = CLUE.search(clause)
            head = clause[: cut.start()] if cut else clause
            if a >= end and say.looks(head) and say.plain_color(head.strip(), self.item):
                found.append(say.words_between(raw, offset + a, offset + a + len(head)))
        return found

    def rest(self, raw, offset, part, clauses):
        """The description in a sentence that also names the item, its color or its route."""
        cut, at = CLUE.search(part), 0
        for clause in clauses:
            a = part.find(clause, at)
            at = a + len(clause)
            if cut and a <= cut.start() < at and CONNECTED.fullmatch(part[a : cut.start()]):
                break
            named = self.named_twice([say.without_routes(clause)], marked=True)
            if any(self.statement(piece, marked=True) != ("", "") for piece in named):
                if cut and cut.start() < at:
                    break
                continue
            about_me = re.match(r"(?:(?:and|but|so|because) )*(?:i|im|ive|we|you|he|she)\b", clause)
            others = re.match(r"the \w+ ones? (?:is|are|was|were)\b", clause)
            if about_me or others or say.is_misheard(clause) or DENIED.match(clause):
                continue
            # "It's dark green, hard shell, with a yellow strap".
            short = cut and at <= cut.start() and len(clause.split()) <= 3
            if (
                say.looks(clause)
                or DESCRIBES.search(clause)
                or (short and not CHATTER.search(clause) and not say.colors_in(clause))
            ):
                return self.quote(raw, offset, part, a + len(CONNECTED.match(clause)[0]))
        return self.tail(raw, offset, part, 0)

    def restated(self, clauses, marked):
        """(item, color) from the clauses that only name them. The last one wins."""
        item = color = ""
        described = False
        for clause in self.named_twice(clauses, marked):
            if say.is_misheard(clause):
                marked = True  # "The color is wrong, it's black"
                continue
            named, shade = self.statement(say.without_routes(clause), marked)
            if not named and not shade:
                described = described or (
                    self.describes(clause)
                    and (self.about_part(clause) or not ONLY_DENIED.fullmatch(clause))
                    or bool(re.search(rf"\b{_NOT} an? ", clause) and self.about_part(clause))
                )
            elif not described:
                if named and item and named != item:
                    color = ""
                item, color = named or item, shade or color
        # "Yellow, a ribbon on the handle": without a no, the known color stays.
        if described and not marked and self.color:
            color = ""
        return item, color

    def named_twice(self, clauses, marked):
        """ "It's a suitcase a small red suitcase" without the comma is two clauses."""
        for clause in clauses:
            pieces = _SAID_AGAIN.split(_MARK_FOLLOWS.split(say.without_routes(clause))[0])
            twice = len(pieces) > 1 and all(self.statement(x, marked) != ("", "") for x in pieces)
            yield from pieces if twice else [clause]

    def describes(self, clause):
        """What follows such a clause is about a mark or the contents: "a ribbon, yellow"."""
        if say.is_hold(clause) or say.is_yes(clause) or say.is_no(clause):
            return False
        if DESCRIBES.search(clause) or re.match(r"(?:a|an|some|my|two|three) \w", clause):
            return True
        told = re.match(
            r"(?:i|we|he|she) (?:think|believe|guess|checked|remember|said|told)", clause
        )
        if self.stage not in ("detail", "retry") or told:
            return False
        # "Dinosaur, green"
        named = len(clause.split()) <= 3 and self.finder.motif(clause)
        return len(clause.split()) >= 4 or named

    def tail(self, raw, offset, part, end):
        """The mark in a one-breath report: "... on Line 2 with a guitar pin on the flap"."""
        cut = CLUE.search(part, end)
        if not cut or not part[cut.end() :].strip():
            return ""
        owner = OWNER_OF.search(part[: cut.end()])
        lost = ITEM_IS_GONE.search(part, cut.end()) if owner else None
        if lost and not DESCRIBES.search(part, lost.end()):
            part = part[: lost.start()]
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

    def known_facts(self, raw, offset, part, clauses, marked):
        """Later turns. A mark's color must never overwrite the color of its item."""
        answering = self.stage in ("route", "confirm")
        route = say.route_in(part, answering)
        if not route and answering:
            bare = say.NOT_NUMBER.sub(" ", part).strip()
            m = say.BARE_NUMBER.search(bare)
            if self.stage == "route":
                m = m or say.LAST_NUMBER.search(bare)
            if m:
                self.route = self.numbered("#" + say.number(m["n"]))
                return True, ""
            if self.stage == "route" and (last := say.last_number(bare)):
                self.route = self.numbered(last)
                return True, ""
        item, color = self.restated(clauses, marked)
        if self.stage == "route" and self.color and not marked and say.COLORED_ONE.fullmatch(part):
            color = ""  # "The red one" names a line
        if not item and (lost := self.lost_instead(part)):
            item, color = lost
        settled = any(self.about_part(clause) for clause in clauses)
        if item and item != self.item:
            # "No guitar", "it's a dog, not a duck", "the guitar isn't brown, it's black" are about
            # the mark.
            if self.lead and (
                self.finder.takes_back(raw, self.lead)
                or re.search(rf"\bthe {re.escape(item)}\b", part)
                and self.finder.mentions(item, self.lead)
            ):
                item = color = ""
            elif NOR.search(part):
                item = ""
        elif color and LAST_COMES_THE_PART.search(part) and self.about_part(part):
            color, settled = "", True
        elif color and (other := DENIED.search(part)) and COLORS[other["c"]] != self.color:
            if COLORS[other["c"]] in say.colors_in(norm(self.clue)):
                color, settled = "", True  # "It's yellow, not green" is about the ribbon
        if not color and not item:
            denied = DENIED.search(part)
            if denied and COLORS[denied["c"]] == self.color:
                part_of_it = self.about_part(
                    part[: denied.end() + len(re.match(r"(?: \w+)?", part[denied.end() :])[0])]
                )
                if not (part_of_it or self.about_mark(part[: denied.start()], clauses)):
                    others = say.free_colors(say.without_routes(part), self.own_names(part))
                    self.color = next((c for c in others if c != self.color), "")
                    return True, ""
            asked_for = re.search(
                rf"\b(?:for|about) (?:my|the|that|this) {SHADE}(?P<c>{COLOR}) {re.escape(self.item)}\b",
                part,
            )
            if asked_for:
                color = COLORS[asked_for["c"]]  # "Yes, file a report for my red hat"
            elif not self.color:
                color = self.loose_color(clauses, answering)
        # "Just the wallet for now, it's brown" after a wallet and a phone
        named = any(kind == self.item for *_, kind in nouns_in(part))
        chosen = self.waiting and named and not self.color
        told = (marked or chosen or TOLD.search(part)) and not CLUE.search(part)
        if told and not item and not color and not (settled or self.finder.motif(part)):
            plain = say.free_colors(say.without_routes(part), self.own_names(part))
            color = next((c for c in reversed(plain) if c != self.color), "")
        self.replace(item, color)
        if item and self.called and self.called != item:
            self.words = [self.called]
        for start, end, kind in nouns_in(part):
            if kind != self.item or re.search(rf"\b{_NOT}{_QUITE} (?:\w+ )?$", part[:start]):
                continue
            words = self.own_words(raw, offset, part, start, end)
            if words or item and not self.words:
                self.words = words
        if route:
            self.route = self.numbered(route)
        if item or color:
            return True, self.rest(raw, offset, part, clauses)
        if route:
            plain = say.without_routes(part, answering)
            return True, self.quote(raw, offset, part) if DESCRIBES.search(plain) else ""
        return False, ""

    @staticmethod
    def about_mark(before, clauses):
        """ "The zipper is black, not orange" denies nothing about the item."""
        at = 0
        for clause in clauses:
            at += len(clause) + 1
            if at > len(before) + 1:
                break
            # "A ribbon, not orange, yellow" is about the ribbon.
            thing = re.match(r"an? \w", clause) and not nouns_in(clause)
            if thing or DESCRIBES.search(clause):
                return True
        return bool(CLUE.search(before))

    def loose_color(self, clauses, answering):
        """The color between other plain words: "it's a small black one with a zip"."""
        for clause in clauses:
            head = CLUE.split(say.without_routes(clause, answering))[0].strip()
            thing = "|".join(map(re.escape, self.names(head)))
            head = re.sub(
                rf"^(?:and |but )?(?:the|my) (?:{thing}) (?=(?:is|are|was|were)\b)", "", head
            )
            named = re.match(r"(?:its|it is|it was|theyre|they are|they were)\b", head)
            if (answering or named) and (color := say.plain_color(head, self.item)):
                return color
            if self.describes(clause):
                break
        return ""

    @staticmethod
    def lost_instead(part):
        """(item, color) after "I lost my": another object, not a word from the story."""
        for loss in say.LOSS.finditer(part):
            rest = part[loss.end() :]
            if STORY.search(part[: loss.start()]) or loss[0] in ("missing", "looking for"):
                continue
            if re.search(r"\b(?:inside|in it|on it|in there|in (?:the|my) \w+)\b", rest):
                continue
            for start, end, kind in nouns_in(rest):
                if ON_IT.match(rest[end:]):
                    break
                if re.fullmatch(OWN_WORDS, rest[:start]) and re.search(
                    r"\b(?:my|our|a|an|the)\b", rest[:start]
                ):
                    return kind, say.color_of(rest, start, end, rest[start:end])
                break
        return None

    def numbered(self, route):
        """A bare number, "#38", keeps the kind of route already named or one that exists."""
        if not route.startswith("#"):
            return route
        value = route[1:]
        kind = self.route.split()[0] if self.route and self.route != "Unknown" else self.vehicle
        if f"Bus {value}" in self.finder.routes and f"Line {value}" not in self.finder.routes:
            kind = kind if self.vehicle else "Bus"
        if not kind:
            high = int(re.match(r"\d+", value)[0]) > 10
            kind = "Bus" if high else "Line"
        return f"{kind} {value}"

    def replace(self, item, color):
        if item and item != self.item:
            self.words = []
            if self.item and not (BAGS.match(item) and BAGS.match(self.item)):
                self.color, self.clues = "", []
            self.item = item
            self.waiting = [w for w in self.waiting if w != item]
        if color:
            self.color = color

    # --- questions -----------------------------------------------------------------------

    def ask_item(self, text, clue):
        if self.filed and (say.is_no(text) or say.is_finished(text) or say.is_enough(text)):
            return self.goodbye(sure=True)
        self.note(clue)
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
            if self.lead and not wondering and self.finder.takes_back(raw, self.lead):
                return None
            if self.clues and not wondering and IT_IS_OFF.search(text):
                return None  # the mark or the item itself: staff will see
            if say.is_wrong(text):
                return f"I have your {self.label} {self.place}. What should I change? You can also say cancel."
            asked_to_add = REQUEST_TO_ADD.match(text)
            wondering = wondering and not asked_to_add
            needless = NO_CLUE.search(text)
            if len(text.split()) >= 3 and DESCRIBES.search(text) and not (wondering or needless):
                return None
            if wondering:
                return self.aside("I can’t answer that one, but staff can.")
            if self.lead and self.finder.mentions(raw, self.lead):
                return None  # whatever is said about the mark, staff should read it
            # "Black leather" or "a frog" describes the item. "Skip" or a name does not.
            bare = re.sub(
                r"^(?:(?:no|oh|well|sorry) )+(?:(?:its|it is|it was) )?(?=an? )", "", text
            )
            tells = say.looks(text) or re.search(
                r"^(?:an?|two|three|some|with|made) \w|\b(?:its|is|was|are|were) in (?:an?|my|the|its) \w",
                bare,
            )
            if say.colors_in(text) or (
                tells and len(bare.split()) <= 6 and not CHATTER.search(bare)
            ):
                return None
            return (
                f"I still have your {self.label} {self.place}. Say yes to file that, no to cancel, "
                "or tell me the right item, color or route."
            )
        if say.is_misheard(text):
            return f"I have your {self.label} {self.place}. What should I change?"
        if m := say.BARE_NUMBER.search(text):
            if self.route != "Unknown":
                return self.aside(f"I have {self.route}.")
            self.route = self.numbered("#" + say.number(m["n"]))
            return self.next_question(changed=True)
        if say.is_enough(text) or say.is_no(text):
            self.skipped = True
            return self.propose()
        if say.is_yes(text) or say.is_okay(text):
            if self.stage == "retry":
                return self.propose()
            return self.aside("Please describe it in a few words.")
        if wondering:
            return self.aside("I can’t answer that one, but staff can.")
        return None

    def route_missed(self, raw, text):
        if say.is_enough(text) or say.NO_ROUTE.search(text):
            self.route = "Unknown"
            return self.next_question()
        if DESCRIBES.search(text) and len(text.split()) >= 3 and not say.other_question(text):
            self.note(raw)
            return self.say(
                "route", "Got it. And which line or bus were you on? You can also say skip."
            )
        self.route_tries += 1
        if self.route_tries > 1:
            self.route = "Unknown"
            return self.next_question("I’ll note the route as unknown. ")
        hint = (
            "Our lines go by number"
            if say.COLORED_LINE.search(text) or say.COLORED_ONE.fullmatch(text)
            else "I didn’t catch the route"
        )
        return self.say("route", f"{hint}. Say it like Line 2 or Bus 12, or say skip.")

    def search(self):
        """Match every clue on its own, so that a later remark cannot dilute a good one."""
        result = self.finder.find(self.item, self.color, self.route)
        self.lead = None
        for clue in self.clues:
            was = self.lead
            match = self.finder.find(self.item, self.color, self.route, clue)
            if match.candidate or match.conflict:
                self.lead = match.candidate
            if was and self.lead == was and self.finder.takes_back(clue, was):
                self.lead = None  # "Actually, there is no dinosaur"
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
            MORE,
            prefix,
        )

    def propose(self, prefix=""):
        reason = (
            "I have a possible match. Staff will need to verify it."
            if self.lead
            else "I couldn’t narrow it down safely. I can log it for a manual search."
            if self.color or self.clues
            else "I can log it for a manual search. Its color or a mark would help staff find it."
        )
        return self.say("confirm", f"{reason} {QUESTION} {self.label} {self.place}?", prefix)
