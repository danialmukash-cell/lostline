"""What a caller means: pure functions over recognized speech, with no state and no model."""

import re

COLORS = {
    "navy blue": "blue",
    "navy": "blue",
    "grey": "gray",
    "tangerine": "orange",
    "crimson": "red",
    **{
        c: c
        for c in "orange blue black white red purple brown pink green yellow silver gray gold".split()
    },
}
COLOR = "(?:" + "|".join(sorted(COLORS, key=len, reverse=True)) + ")"
SHADE = "(?:dark |light |bright |pale |deep )?"

# --- text -----------------------------------------------------------------------------

HESITATION = re.compile(r"\b(?:u+h+|u+m+|uhm|erm?|h+m+)\b[,.…]*\s*", re.I)
WORD = re.compile(r"[#'’]*[A-Za-z0-9#][A-Za-z0-9#'’]*")


def norm(text):
    text = text.lower().replace("’", "'").replace("'", "")
    return " ".join(re.sub(r"[^a-z0-9# ]", " ", text).split())


def tidy(raw):
    """Drop hesitation sounds and characters that cannot be encoded. Keep everything else."""
    raw = raw.encode("utf-8", "ignore").decode()
    return " ".join(HESITATION.sub("", raw).split())


def words_between(raw, start, end=None):
    """The caller's own spelling for characters start:end of norm(raw)."""
    text, spans = norm(raw), [m.span() for m in WORD.finditer(raw)]
    end = len(text) if end is None else end
    first, last = len(text[:start].split()), len(text[:end].split())
    if first >= last or last > len(spans):
        return ""
    return raw[spans[first][0] : spans[last - 1][1]]


def choice(*phrases):
    return "(?:" + "|".join(phrases) + ")"


def spoken_only(core, extra, lead=""):
    """A whole utterance made of known phrases, at least one of them from `core`."""
    any_phrase = choice(core, extra) if extra else core
    whole = re.compile(rf"{lead}{any_phrase}(?: {any_phrase})*")
    needed = re.compile(rf"\b{core}\b")
    return lambda text: bool(whole.fullmatch(text) and needed.search(text))


# --- yes, no and everything between -----------------------------------------------------

LEAD = r"(?:(?:oh|well|so|like|wait|actually|hey|hi|hello) )*"
POLITE = choice("please", "thanks", "thank you", "so much", "very much", "sorry", "mira")
IT = "(?: it| that| this| one| anything| the report| a report| my report| the claim)?"

# Consent is a closed list. Anything else, such as "yes, but not today", asks again.
is_yes = spoken_only(
    choice(
        "yes",
        "yeah",
        "yep",
        "yup",
        "yea",
        "sure thing",
        "sure",
        "absolutely",
        "definitely",
        "certainly",
        "of course",
        "please do",
        "please",
        "go ahead",
        "go for it",
        "do it",
        "lets do (?:it|that)",
        "i do",
        "i would",
        "i confirm",
        "confirm(?:ed)?",
        "correct",
        "exactly",
        "thats (?:right|correct)",
        "that is (?:right|correct)",
        "(?:that |it |this )?sounds (?:good|great|fine|perfect|right|lovely)",
        "that (?:would|will) be (?:good|great|fine|perfect|lovely|nice|helpful)",
        "(?:file|submit|log|send|make) (?:it|that|this|one|the report|a report|my report)",
        "you (?:can|may|should)",
        "id like that",
        "mhm",
        "uh huh",
    ),
    choice(
        "and", "then", "now", "just", "for me", "ok", "okay", "great", "perfect", "it is", POLITE
    ),
    LEAD,
)
# "Okay" also means "I heard you", so it only answers a question that was just asked.
is_okay = spoken_only(
    choice(
        "ok",
        "okay",
        "alright",
        "all right",
        "fine",
        "thats fine",
        "great",
        "good",
        "cool",
        "right",
        "perfect",
    ),
    choice("then", POLITE),
    LEAD,
)
_STOP = choice(
    rf"cancel{IT}",
    rf"stop{IT}",
    "never mind",
    "nevermind",
    "forget (?:it|that|about it)",
    rf"(?:i )?(?:dont|do not)(?: (?:want|need)(?: you)? to)?(?: (?:file|submit|log|send|make|do)){IT}",
    "i dont want (?:to|that|it|this|a report)",
)
_NO = choice(
    "no way",
    "no",
    "nope",
    "nah",
    "not (?:now|yet|today|really)",
    "(?:im|i am) (?:good|fine|ok|okay)",
    "dont",
    "do not",
    "id rather not",
    "i would rather not",
    "(?:of course|absolutely|definitely|certainly) not",
)
is_stop = spoken_only(_STOP, choice(_NO, "just", "at all", POLITE), LEAD)
is_no = spoken_only(choice(_STOP, _NO), choice("just", "at all", "i do", POLITE), LEAD)

_ENOUGH = choice(
    rf"(?:id like to |lets |can i |can we |i want to |ill |just )?(?:skip|pass){IT}(?: (?:question|detail|part|step))?",
    "unknown",
    "(?:im |i am )?not sure",
    "i (?:dont|do not) (?:know|remember|recall)",
    "(?:i )?(?:cant|cannot) (?:remember|recall|think of (?:any|anything|one)(?: else)?)",
    "(?:i have |ive |ive got )?no (?:idea|clue)",
    "nothing(?: else| special| really| more| comes to mind| i can think of)*",
    "none",
    "no more",
    "(?:i think |i guess )?(?:thats|that is) (?:it|all|everything)(?: i (?:know|remember|have))?",
    "(?:a |do a |the )?manual search",
    "there (?:isnt|arent|is not|are not) (?:any|anything|one|much)(?: else)?",
    "there (?:is|are) (?:nothing|none)(?: else)?",
    "(?:it|i) (?:doesnt|dont) have (?:any|anything|one)",
    "move on",
    "(?:can you |could you |please |just )*(?:file|submit|log) (?:it|that|the report|a report|my report)",
)
is_enough = spoken_only(
    choice(_ENOUGH, _NO),
    choice("just", "now", "anyway", "anymore", "then", "about it", POLITE),
    LEAD,
)
NO_ROUTE = re.compile(
    r"\b(?:(?:dont|cant|cannot|didnt|not|never)(?: really| quite)? (?:know|remember|recall|sure|certain|notice\w*)|"
    r"no (?:idea|clue)|skip|unknown|unsure|forgot (?:which|the|what))\b"
)
is_wrong = re.compile(
    r"\b(?:wrong|mistake|mistaken|incorrect|error|not (?:right|correct|quite right|mine|my \w+)|isnt (?:right|correct|mine))\b"
).search
is_hold = re.compile(
    LEAD + r"(?:(?:yes|yeah|no|ok|okay|please|just|sorry|can you|could you) )*"
    r"(?:wait|hold on|hang on|bear with me|(?:give me |just )?(?:a|one) (?:second|sec|moment|minute)|"
    r"let me (?:think|check|see|look|find|get|watch|grab)\b.*)"
    r"(?: (?:please|a|one|just|for|second|sec|moment|minute|there|let me \w+.*))*"
).fullmatch
_AGAIN = r"(?:that|it|this|you|the (?:number|reference|question|code|digits)|my (?:number|reference|code))"
is_repeat = re.compile(
    LEAD + r"(?:(?:sorry|pardon|excuse me|can you|could you|would you|please|yes|ok|okay|what|"
    rf"i didnt (?:hear|catch|get) {_AGAIN}) )*"
    rf"(?:repeat(?: {_AGAIN})?|say {_AGAIN} again|read {_AGAIN} (?:again|back)|again|one more time|"
    rf"come again|what|pardon(?: me)?|excuse me|what (?:was|is) {_AGAIN}(?: again)?|what did you say|"
    rf"i didnt (?:hear|catch|get) {_AGAIN})"
    r"(?: (?:please|again|one more time|once more|thanks|thank you))*"
).fullmatch
RESTART = re.compile(
    LEAD
    + r"(?:please |can (?:we|i|you) |lets )*(?:start over|start again|restart|reset|begin again)(?: please)?"
)
NEW_REPORT = re.compile(
    LEAD
    + r"(?:please |yes |can (?:we|i) |i (?:want|need|would like) to |id like to |lets |make |file |start )*"
    r"(?:(?:a )?new report|(?:another|a second) (?:report|item|one|thing)|something else)(?: please| too)?"
)
_BYE = choice(
    "(?:good ?)?bye(?: now)?",
    "bye bye",
    "see you",
    "have a (?:good|nice|great|lovely) (?:day|one|evening|night)",
)
_CLOSING = choice(
    "ok",
    "okay",
    "great",
    "perfect",
    "good",
    "wonderful",
    "awesome",
    "no",
    "thats (?:all|it|everything)",
    "that is all",
    "for (?:your|the) help",
    "a lot",
    "you too",
    "and",
    POLITE,
)
is_goodbye = spoken_only(_BYE, _CLOSING, LEAD)
is_thanks = spoken_only(choice("thanks", "thank you"), _CLOSING, LEAD)
is_finished = spoken_only(
    choice("thats (?:all|it|everything)", "that is all", "no thanks", "no thank you"),
    _CLOSING,
    LEAD,
)

# --- side questions ---------------------------------------------------------------------

LOSS = re.compile(
    r"\b(?:lost|left(?! (?:side|ear|strap|cup|hand|one|pocket|wheel|earcup|earpiece|earphone|corner|shoulder|handle)\b)|"
    r"forgot|forgotten|misplaced|dropped|losing|leaving|missing|(?:cant|cannot|couldnt|can not) find|looking for|"
    r"havent found|found my)\b"
)
_PERSON = (
    "child|children|son|daughter|kid|kids|baby|toddler|boy|girl|husband|wife|mother|mom|mum|father|dad|"
    "brother|sister|grandmother|grandfather|grandma|grandpa|grandson|granddaughter|friend"
)
_URGENT = "please hang up and call emergency services, or speak to station staff right away."
ASIDES = [
    (
        re.compile(
            rf"\b(?:lost|left|cant find|cannot find|missing|looking for) (?:my |our |a |the )?(?:\w+ )?(?:{_PERSON})"
            r"(?: (?:on|in|at|near|and|is|was|at|from|somewhere|please|today|he|she|they)\b|$)|"
            rf"\bmy (?:{_PERSON}) is (?:missing|lost|gone)\b|\b(?:someone|somebody|i) (?:is |am |was |got )?(?:hurt|injured|bleeding)\b|"
            r"\bthis is an emergency\b|\b(?:need|call) (?:an ambulance|the police)\b"
        ),
        "If a person is missing or needs help, " + _URGENT,
    ),
    (
        re.compile(
            r"\b(?:are|is) (?:you|this) (?:really |actually |just )?(?:an? )?(?:real |actual |live )?"
            r"(?:robot|bot|ai|human|real|person|machine|computer|recording|automated)\b|"
            r"\b(?:am i|are we) (?:speaking|talking) (?:to|with) an? \w+|\bwho (?:are you|am i (?:speaking|talking))\b"
        ),
        "I’m Mira, an AI assistant. A person at the desk reviews every report.",
    ),
    (
        re.compile(
            r"\b(?:talk|speak|connect me|transfer me|put me through|chat)(?: \w+)? (?:to|with) (?:an? |the |some |your )?(?:\w+ )?"
            r"(?:human|person|people|agent|someone|somebody|representative|operator|staff|manager|supervisor)\b|"
            r"^(?:an? |the )?(?:human|agent|operator|representative|real person|customer service)(?: please)?$|"
            r"\bis (?:there )?any(?:one|body) (?:there|else)?.*\b(?:talk|speak)\b"
        ),
        "I can’t transfer this call, but a person at the desk reads every report.",
    ),
    (
        re.compile(
            r"\bhow (?:long|soon|quickly)\b|\bwhen (?:will|can|do|should) (?:i|you|they|we)\b|\bhow (?:will|do) (?:i|you) (?:know|contact|find out|get)\b"
        ),
        "I can’t promise a time. You get a reference, and you can check it here whenever you like.",
    ),
    (
        re.compile(
            r"\bwhy (?:do|are|would|did|does|is|should)\b.*\b(?:need|want|ask|asking|know|matter|important|that|this)\b|^why(?: not)?$|\bwhat (?:do you need|is) (?:that|it|this) for\b"
        ),
        "Your own detail helps staff tell your item from a similar one. I never read out what they have on record.",
    ),
    (
        re.compile(
            r"\bwhere (?:are you|is (?:the|your)|do i|can i|should i|will i)\b|\bwhat (?:is|are) (?:the|your) (?:address|hours|opening hours|location)\b|"
            r"\bwhat time (?:do|are) you\b|\bare you open\b"
        ),
        "Lostline is a prototype with a fictional transit desk, so I have no address or opening hours to give.",
    ),
    (
        re.compile(
            r"\bwhat (?:can|do) (?:you|i) (?:do|say)\b|\bhow does (?:this|it) work\b|\bwhat is (?:this|lostline)\b|\bis this (?:lostline|the lost and found)\b|"
            r"^(?:please )?help(?: me)?(?: please)?$"
        ),
        "I can file a report for a lost item, or check an eight-digit reference.",
    ),
    (
        re.compile(
            r"\bcan you hear me\b|\b(?:is|are) (?:you|any(?:one|body)) (?:still )?(?:there|listening)\b|^hello(?: hello)*$|\bare you there\b"
        ),
        "I’m here.",
    ),
    (
        re.compile(r"^(?:hi |hello |hey )*how (?:are you|is it going|are things)\b.*"),
        "I’m well, thank you.",
    ),
    (
        re.compile(r"^(?:hi|hey|good (?:morning|afternoon|evening|day))(?: (?:there|mira))*$"),
        "Hello.",
    ),
]
FOUND = re.compile(
    r"\b(?:i|we|ive|weve)(?: just| also| have)? found (?!out\b|my\b|it\b)|\b(?:someone|somebody)(?: else)?(?: has| have)? (?:left|forgot|lost|dropped)\b"
)
FOUND_REPLY = (
    "Thank you. Please hand it to the driver or the transit desk. "
    "I can only file reports for people who lost something."
)
OTHER_QUESTION = re.compile(
    LEAD
    + r"(?:what|where|when|why|who|whose|which|how|can (?:you|i|we)|could (?:you|i)|do (?:you|i)|does|did|"
    r"will (?:you|i|it|they)|would you|are (?:you|there)|is (?:this|that|it|there)|am i|have you|has any\w*)\b"
)


def side_answer(text):
    return next((answer for pattern, answer in ASIDES if pattern.search(text)), "")


def found_something(text):
    return bool(FOUND.search(text)) and not re.search(
        r"\b(?:lost|left|forgot|misplaced|dropped) (?:my|our|mine)\b", text
    )


# --- eight-digit references --------------------------------------------------------------

_DIGIT = dict(zip("zero one two three four five six seven eight nine".split(), "0123456789"))
_DIGIT["oh"] = "0"
_BEFORE_DIGITS = set(
    "ok okay yes yeah sure sorry no its it is was the my number reference report code here so well and then "
    "thats hi hello again i said think goes".split()
)
_AFTER_DIGITS = set("please thanks thank you so much ok okay thats it".split())
_REQUEST = re.compile(
    r"\b(?:check(?:ing)?|status|update|about|look up|look into|follow(?:ing)? up|news|heard|happen\w*|have|got|is)\b"
    r"(?: \w+){0,4}? (?:report|reference|status|claim)"
    r"(?: (?:of|on|for|about) (?:my |the |a )?(?:\w+ )?(?:report|reference|claim))?(?: number| code)?(?: is)?\b|"
    r"^(?:(?:hi|hello|yes|my|the|a|check|please) )*(?:report status|status|reference|report)(?: number| code| status)?(?: is)?(?= [0-9]|$| (?:"
    + "|".join(_DIGIT)
    + r"|please)\b)"
)
_NEW = re.compile(r"\b(?:file|make|start|submit|open|create|new) (?:an? )?(?:new )?report\b")


def _digits(words):
    out, times = "", 1
    for word in words:
        if word in ("double", "triple"):
            times = 2 if word == "double" else 3
        elif word.isdigit():
            out, times = out + word * times, 1
        elif word in _DIGIT:
            out, times = out + _DIGIT[word] * times, 1
        else:
            return ""
    return out


def reference_digits(text, loose=False):
    """Digits and digit names only. Loose drops words such as "it's" and "please" around them.

    Digits are never collected from the middle of a sentence."""
    words = text.split()
    if loose:
        while words and (
            words[0] in _BEFORE_DIGITS
            or words[0] == "oh"
            and words[1:2]
            and words[1] in _BEFORE_DIGITS
        ):
            words.pop(0)
        while words and words[-1] in _AFTER_DIGITS:
            words.pop()
    return _digits(words)


def reference_request(text):
    """None, or what was said after a request to check a report."""
    if LOSS.search(text) or _NEW.search(text):
        return None
    match = None
    for match in _REQUEST.finditer(text):
        pass
    return text[match.end() :].strip() if match else None


# --- lines and buses ----------------------------------------------------------------------

_ONES = dict(zip("one two three four five six seven eight nine".split(), range(1, 10)))
_TEENS = dict(
    zip(
        "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(),
        range(10, 20),
    )
)
_TENS = dict(
    zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10))
)
_ORDINALS = dict(
    zip("first second third fourth fifth sixth seventh eighth ninth tenth".split(), range(1, 11))
)
_o, _te, _t = ("(?:" + "|".join(d) + ")" for d in (_ONES, _TEENS, _TENS))
_small = rf"(?:{_t}(?: {_o})?|{_te})"
NUMBER = (
    rf"(?:\d(?: \d){{1,2}}|{_o}(?: {_o}){{1,2}}|\d{{1,3}}[a-f]?|{_o} hundred(?: and)?(?: (?:{_small}|{_o}))?|{_o} (?:oh|zero) {_o}|{_o} {_small}|"
    rf"{_t} {_o}|{_t}(?! {_o}\b)|{_te}|{_o}(?! hundred)|zero)"
)
# "Not two, three" names two numbers, not twenty-three.
NOT_NUMBER = re.compile(rf"\bnot (?:number )?(?:\d{{1,3}}[a-f]?|{_t} {_o}|{_t}|{_te}|{_o})\b")
_ORDINAL = r"(?:\d{1,3}(?:st|nd|rd|th)|" + "|".join(_ORDINALS) + ")"
_VEHICLE = "(?:line|metro|subway|train|bus|route|tram|streetcar)"
# "On the train two hours ago" names no line.
_NOT_A_ROUTE = (
    rf"(?!(?: (?:or|to) {NUMBER})? (?:seconds?|minutes?|mins?|hours?|hrs?|days?|nights?|evenings?|mornings?|afternoons?|"
    r"weeks?|months?|years?|times?|stops?|stations?|am|pm|a m|p m|oclock|o clock|ago|hundred|people|of|percent)\b)"
)
ROUTE = re.compile(
    rf"\b(?P<kind>{_VEHICLE})(?: line| route| train| bus)?(?: number| no)?\s*#?\s*(?P<n>{NUMBER})\b{_NOT_A_ROUTE}"
)
_BEFORE_ROUTE = r"(?:the|number|no|on|in|off|that|a|to|from|took|was)"
_AFTER_VEHICLE = r"(?! (?:tickets?|stops?|rides?|drivers?|pass(?:es)?|stations?|cars?|seats?)\b)"
ROUTE_LAST = re.compile(
    rf"\b(?P<lead>{_BEFORE_ROUTE} (?:{_BEFORE_ROUTE} )*)(?:(?P<n>{NUMBER}) (?P<kind>{_VEHICLE})|"
    rf"(?P<o>{_ORDINAL}) (?P<kind2>line|metro|subway|tram))\b{_AFTER_VEHICLE}"
)
_ANSWER = r"^(?:(?:no|yes|oh|well|sorry|actually|i think|i believe|it|its|it is|it was|i was|was|that was|maybe|probably|on|in|the|number|like) )*"
ROUTE_ANSWER = re.compile(
    rf"{_ANSWER}(?:(?P<n>{NUMBER}) (?P<kind>{_VEHICLE})|(?P<o>{_ORDINAL})(?: (?P<kind2>line|metro|subway|tram|one))?)"
    r"(?: (?:please|i think|maybe|sorry))*$"
)
BARE_NUMBER = re.compile(rf"{_ANSWER}(?P<n>{NUMBER})(?: (?:please|i think|maybe|sorry))*$")
_NEGATED = re.compile(
    r"\b(?:not|wasnt|isnt|was not|is not|instead of|rather than)(?: (?:on|in|the|a|an|my|number|even))* ?$"
)
_WRITTEN = re.compile(
    r"\b(?:says?|saying|said on it|reads?|reading|written|printed|logo|label|sticker)(?: \w+){0,2} ?$"
)
_TRANSFER = re.compile(
    r"\b(?:chang\w+|transferr?\w*|switch\w*|then|before|wait\w*|connect\w*|on my way|heading|caught|catch|to get)\b"
)
COLORED_LINE = re.compile(rf"\b{COLOR} (?:line|route|train|bus|tram|metro)\b")


def number(words):
    """The digits of a written or spoken number: "38", "12a", "thirty eight", "one oh five"."""
    parts = [w for w in words.split() if w != "and"]
    values = {**_ONES, **_TEENS, **_TENS, "oh": 0, "zero": 0}
    if parts[0][0].isdigit():
        return "".join(parts).upper()
    if all(values.get(p, 10) < 10 for p in parts):
        return "".join(str(values[p]) for p in parts)
    if len(parts) > 1 and parts[0] in _ONES:
        rest = [p for p in parts[1:] if p != "hundred"]
        return str(_ONES[parts[0]] * 100 + sum(values[p] for p in rest))
    return str(sum(values[p] for p in parts))


def _kind(word):
    return {"bus": "Bus", "route": "Bus", "tram": "Tram", "streetcar": "Tram"}.get(word, "Line")


def _named(match):
    found = match.groupdict()
    if found.get("o"):
        value = _ORDINALS.get(found["o"]) or int(re.match(r"\d+", found["o"])[0])
        return f"{_kind(found.get('kind2'))} {value}"
    return f"{_kind(found['kind'])} {number(found['n'])}"


def route_spans(text, answering=False):
    """Every line or bus in the sentence as (start, end, name), without the ones ruled out."""
    spans = [(m.start(), m.end(), _named(m)) for m in ROUTE.finditer(text)]
    for m in ROUTE_LAST.finditer(text):
        if m["n"] == "one" and "number" not in m["lead"]:
            continue  # "I was on one train"
        start = m.start() + len(m["lead"])
        if not any(a < m.end() and start < b for a, b, _ in spans):
            spans.append((start, m.end(), _named(m)))
    if answering and not spans and (m := ROUTE_ANSWER.search(text)):
        spans.append((m.start("n") if m["n"] else m.start("o"), m.end(), _named(m)))
    return sorted(
        s for s in spans if not _NEGATED.search(text[: s[0]]) and not _WRITTEN.search(text[: s[0]])
    )


def route_in(text, answering=False):
    """The route the item was on. The last one wins unless the caller describes a transfer."""
    spans = route_spans(text, answering)
    if not spans:
        return ""
    if len({name for *_, name in spans}) > 1 and (loss := LOSS.search(text)):
        for (_, end, name), (start, _, _) in zip(spans, spans[1:]):
            if start > loss.end() and _TRANSFER.search(text[end:start]):
                return name
    return spans[-1][2]


def without_routes(text, answering=False):
    for start, end, _ in reversed(route_spans(text, answering)):
        head = re.sub(
            r"(?:\b(?:and|it was|i was|i think|maybe|on|in|off|the|at|number|a|to|from|was)\s+)*$",
            "",
            text[:start],
        )
        text = head + " " + text[end:]
    return " ".join(ROUTE.sub(" ", text).split())


# --- colors -------------------------------------------------------------------------------

_PLACE_COLOR = re.compile(
    rf"\b{COLOR} (?:line|route|train|bus|tram|metro|street|st|road|avenue|square|park|station|house|friday)\b"
)


def colors_in(text):
    hits = re.findall(rf"\b{COLOR}\b", _PLACE_COLOR.sub(" ", text))
    return list(dict.fromkeys(COLORS[h] for h in hits))


def color_of(text, start, end, noun):
    """The color that belongs to the noun at start:end, not to a strap, a street or a surname."""
    own = re.split(r"\b(?:my|a|an|the|our|some|this|that|his|her|their|is|was)\b", text[:start])[-1]
    if not (colors := colors_in(own)):
        after = re.match(
            rf"(?: it)?(?: (?:is|was|in|thats|which is|which was|its|it is|it was|and its|i think its))+ {SHADE}(?P<c>{COLOR})(?: and {SHADE}(?P<d>{COLOR}))?\b(?! \w*(?:line|bus|train|tram|case|bag))",
            text[end:],
        ) or re.search(
            rf"\b(?:it is|it was|its|{re.escape(noun)} (?:is|was)) {SHADE}(?P<c>{COLOR})(?: and {SHADE}(?P<d>{COLOR}))?(?: colou?r)?(?=$| (?:and|on|i|it|with|but)\b)",
            text,
        )
        colors = [COLORS[c] for c in after.group("c", "d") if c] if after else []
    return " and ".join(colors)
