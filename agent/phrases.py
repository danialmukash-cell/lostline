"""What a caller means: pure functions over recognized speech, with no state and no model."""

import re
import unicodedata

COLORS = {
    "navy blue": "blue",
    "navy": "blue",
    "grey": "gray",
    "tangerine": "orange",
    "crimson": "red",
    "scarlet": "red",
    "mustard": "yellow",
    **{
        c: c
        for c in "orange blue black white red purple brown pink green yellow silver gray gold "
        "burgundy maroon beige tan khaki cream ivory turquoise teal violet lilac lavender magenta "
        "charcoal olive plum mauve".split()
    },
    "golden": "gold",
}
# Two people rarely agree on these, so the search accepts either name.
_ALIKE = {
    "burgundy": "red purple",
    "maroon": "red brown",
    "beige": "brown white",
    "tan": "brown",
    "khaki": "green brown",
    "cream": "white",
    "ivory": "white",
    "turquoise": "blue green",
    "teal": "blue green",
    "violet": "purple",
    "lilac": "purple",
    "lavender": "purple",
    "plum": "purple",
    "mauve": "purple pink",
    "magenta": "pink purple",
    "charcoal": "gray black",
    "olive": "green",
    "silver": "gray",
    "gray": "silver",
}
# A small mark is seen for a moment: a white moon may be remembered as silver.
_ALIKE_MARK = {"silver": "white", "gray": "white black", "gold": "yellow"}
COLOR = "(?:" + "|".join(sorted(COLORS, key=len, reverse=True)) + ")"
SHADE = "(?:dark |light |bright |pale |deep )?"


_FIRST_COLOR = re.compile(
    rf"(?<!\bno )(?<!\bnot )\b{SHADE}{COLOR}(?: or {SHADE}{COLOR})?[,.]*"
    r"(?: (?:(?:well|no|sorry|or rather|rather|actually|i mean)[,.]*(?: (?:its|it's|it was))?(?: more(?: like)?)?|more like))+ "
    rf"(?={SHADE}{COLOR}\b(?! (?:tape|stickers?|ribbons?|patch|pins?|stripes?|straps?|zips?|zippers?|letters|dots|laces|buttons?|lining)\b))",
    re.I,
)
_WELL_COLOR = re.compile(
    rf"(?<!\bas),? well,? (?:more )?({SHADE}{COLOR}),? (?:really|actually)\b", re.I
)
_RARE = re.compile(r"\b(?:cream|ivory|tan|violet|lilac|lavender|plum|mauve|olive)\b")


def everyday(text):
    """Rare color names replaced by common ones, which the model knows better."""
    return _RARE.sub(lambda m: _ALIKE[m[0]].split()[0], text)


def alike(colors, mark=False):
    """These colors and the names that other people would use for them."""
    found = set(colors)
    for a, others in [*_ALIKE.items(), *(_ALIKE_MARK.items() if mark else ())]:
        for b in others.split():
            if a in colors:
                found.add(b)
            if b in colors:
                found.add(a)
    return found


# --- text -----------------------------------------------------------------------------

HESITATION = re.compile(r"\b(?:[Uu]+h+|[Uu]+m+|[Uu]hm|[Ee]rm?|[Hh]+m+|[Mm]m+)\b[,.…]*\s*")
HUMMED_YES = re.compile(r"\b(?:uh[ -]?huh|m+[ -]?h+m+)\b", re.I)
HUMMED_NO = re.compile(r"\b(?:nuh[ -]uh|uh[ -]uh)\b", re.I)
# "My jumper's still on Line 2" is one jumper.
_SHORT_IS = re.compile(
    r"\b(?!(?:it|that|there|what|he|she|where|who|here|let|how|when)['’])([a-z]+)['’]s (?=(?:still|on|in|at)\b)",
    re.I,
)
WORD = re.compile(r"[#'’]*[A-Za-z0-9#][A-Za-z0-9#'’]*")


def plain(text):
    """Letters without accents, one for one, so that positions stay the same."""
    if text.isascii():
        return text
    bases = (unicodedata.normalize("NFKD", c)[0] for c in text)
    return "".join(b if b.isascii() else c for b, c in zip(bases, text))


def norm(text):
    text = plain(text).lower().replace("’", "'").replace("'", "")
    return " ".join(re.sub(r"[^a-z0-9# ]", " ", text).split())


def tidy(raw):
    """Drop hesitation sounds and characters that cannot be encoded. Keep everything else."""
    raw = unicodedata.normalize("NFC", raw.encode("utf-8", "ignore").decode())
    raw = HUMMED_NO.sub("no", HUMMED_YES.sub("mhm", raw))
    return " ".join(_SHORT_IS.sub(r"\1 is ", HESITATION.sub("", raw)).split())


_OFFICE = re.compile(
    r"\b(?:lost (?:and|&|n) found|(?<!i )lost property)(?: (?:office|desk|department|line|service|centre|center))?\b",
    re.I,
)


def without_office(raw):
    """ "Is this the lost property?" names the desk, not something that was lost."""
    return _OFFICE.sub("desk", raw)


def corrected(raw):
    """The last word of "cream, well, white", "a brown no black jacket" and "Line two, two"."""
    raw = _FIRST_COLOR.sub("", raw)
    raw = _WELL_COLOR.sub(r", no, \1", raw)
    return _TWICE.sub(r"\1", raw)


def words_between(raw, start, end=None):
    """The caller's own spelling for characters start:end of norm(raw)."""
    text, spans = norm(raw), [m.span() for m in WORD.finditer(plain(raw))]
    end = len(text) if end is None else end
    first, last = len(text[:start].split()), len(text[:end].split())
    if first >= last or last > len(spans):
        return ""
    return raw[spans[first][0] : spans[last - 1][1]]


def clauses(raw):
    """norm(raw) cut at the punctuation, as (offset, words)."""
    found, at = [], 0
    for piece in re.split(r"[,.;:!?]+|\s[-–—]+\s", plain(raw)):
        if words := norm(piece):
            found.append((at, words))
            at += len(words) + 1
    return found


def choice(*phrases):
    return "(?:" + "|".join(phrases) + ")"


LEAD = r"(?:(?:oh|well|so|like|wait|actually|hey|hi|hello) )*"
_LEAD = re.compile(LEAD)
LONGEST = 9  # words in one known phrase


def spoken_only(core, extra):
    """A whole utterance made of known phrases, at least one of them from `core`.

    Every position is tried once. One expression for the whole line would try every way
    to split it, and a long "bye bye bye" would stall all calls."""
    needed, other = re.compile(core), re.compile(extra)
    quick = re.compile(rf"\b{core}\b")

    def read(text):
        if not quick.search(text):
            return False
        words = text[_LEAD.match(text).end() :].split()
        # Two ways to arrive behind a word: with a phrase from `core` so far, or without.
        # The "sure" in "I am sure" belongs to the longer phrase and does not count.
        reached = {(0, False)}
        for start in range(len(words)):
            for end in range(start + 1, min(start + LONGEST, len(words)) + 1):
                told = {t for t in (True, False) if (start, t) in reached}
                if not told:
                    break
                phrase = " ".join(words[start:end])
                if needed.fullmatch(phrase):
                    reached.add((end, True))
                if other.fullmatch(phrase):
                    reached.update((end, t) for t in told)
        return (len(words), True) in reached

    return read


# --- yes, no and everything between -----------------------------------------------------

POLITE = choice("please", "thanks", "thank you", "so much", "very much", "sorry", "mira")
IT = "(?: it| that| this| one| anything| the report| a report| my report| the claim)?"

# Consent is a closed list. Anything else, such as "yes, but not today", asks again.
_CLEAR_YES = choice(
    "yes",
    "yeah",
    "yep",
    "yup",
    "yea",
    "ya",
    "aye",
    "affirmative",
    "mhm",
    "sure thing",
    "sure",
    "absolutely",
    "definitely",
    "certainly",
    "of course",
)
_FILE = (
    "(?:(?:file|submit|log|send|register|write) (?:it|that|this|one|the thing)|"
    "(?:file|submit|log|send|make|create) (?:(?:the|a|my) )?(?:report|claim)|report (?:it|that|this))"
    "(?: (?:to|with) (?:the )?(?:staff|desk))?"
)
# "Yes please, I can't get about without it": a reason does not take the yes back. Without
# a yes it is only a plea, such as "please help me" or "please, it's important".
_WHY = choice(
    "i (?:(?:really|badly|do) )*(?:need|want|miss|love)(?: (?:it|them|that|this))?(?: back)?",
    r"i (?:really )?(?:cant|cannot|dont know how to) (?:\w+ ){1,3}without (?:it|them)",
    "(?:it|its|that|this|they|theyre)(?: (?:is|are|was|means|really|so|very|quite|extremely|a))* "
    "(?:important|valuable|expensive|special|precious|urgent|everything|lot)(?: (?:to|for) (?:me|us))?",
    "if (?:you (?:can|could|would|dont mind)|possible|"
    "(?:its|it is|thats|that is) (?:no (?:trouble|problem|bother)|possible|ok|okay|alright|all right))",
    "(?:quickly|badly|urgently|asap|right away)",
    "as (?:soon|fast|quickly) as (?:possible|you can)",
    "(?:im|i am) (?:very |quite |pretty |absolutely )?sure",
    "(?:my )?(?:love|darling|friend|mate|pal)",
    "(?:id|i would|i) (?:really |much )?appreciate (?:it|that)",
    "(?:id|i would) be (?:very |so |most )?(?:grateful|thankful|glad|happy)",
    "(?:i have|ive got|i have got|theres) no time|(?:im|i am) in a (?:hurry|rush)",
    "my (?:train|bus|tram|stop|ride) is (?:here|coming|arriving|leaving)",
)
# "Please do help me" and "I need to do that" are no consent, "yes, help me" is.
_PLEA = choice(
    "(?:help me|find (?:it|them)|hurry(?: up)?)",
    "i (?:(?:really|badly|do) )*(?:need|want) to",
    "i (?:really |just )?(?:have to|have got to|gotta|got to|need to|must) (?:go|run|leave)(?: now)?",
    "go",
    "(?:file|submit|log|register|write)",
)
_DO_IT = choice(
    "please do(?: so| report)?",
    "kindly do(?: so)?",
    "do (?:so|report)",
    "go for it",
    "(?:lets )?do (?:it|that)",
)
_FILE_IT = choice(
    "go ahead",
    "proceed",
    "i confirm",
    _FILE,
    rf"(?:can|could|would|will) you (?:(?:please|just|kindly) )*{_FILE}",
    rf"(?:id like (?:you )?to|i would like (?:you )?to|i want (?:you )?to|lets) {_FILE}",
)
_MILD_YES = choice(
    "confirm(?:ed)?",
    "correct",
    "exactly",
    "(?:thats|that is|its|it is|is|(?:everything|all)(?: is)?) (?:right|correct)",
    "(?:that |it |this )?sounds (?:good|great|fine|perfect|right|lovely)",
    "that (?:would|will) be (?:(?:very|so|really|just) )*(?:good|great|fine|perfect|lovely|nice|helpful|wonderful|kind)",
    "that works",
    "i agree",
    "i said (?:yes|yeah)",
    "(?:thats|that is) (?:exactly )?what i (?:want|need)",
)
_WEAK_YES = choice(
    "please",
    "go on",
    "submit",
    "very well",
    "i do",
    "i would",
    "you (?:can|may|should)",
    "(?:id|i would) like that",
)
_AROUND_YES = choice(
    "and",
    "then",
    "now",
    "right now",
    "just",
    "kindly",
    "for me",
    "ok",
    "okay",
    "alright",
    "all right",
    "fine",
    "good",
    "great",
    "perfect",
    "it is",
    "oh",
    "dear",
    "maam",
    "sir",
    "obviously",
    "why not",
    "no problem",
    "im back",
    "i (?:suppose|guess)(?: so)?",
    "thats (?:all|it|everything|fine|good|great|ok|okay|alright|perfect)",
    "a lot",
    "for (?:your|the) help",
    "(?:good ?)?bye",
    "have a (?:good|nice|great|lovely) (?:day|one|evening|night)",
    POLITE,
)
_CLEAR = choice(_CLEAR_YES, _FILE_IT, _MILD_YES)
_ways_to_agree = (
    spoken_only(choice(_CLEAR, _WEAK_YES), _AROUND_YES),
    spoken_only(choice(_CLEAR, _DO_IT), choice(_WEAK_YES, _AROUND_YES, _WHY)),
    spoken_only(_CLEAR, choice(_DO_IT, _WEAK_YES, _AROUND_YES, _WHY, _PLEA)),
)
_CUT_OFF = re.compile(r"\b(?:just|and|to|for|but|with|my|the)$")
# "File a report?" echoes the question. "Can you file it, please?" asks for it.
_YES_AT_ONCE = re.compile(
    LEAD + r"(?:yes|yeah|yep|yup|yea|ya|aye|mhm)\b|.*\b(?:please|(?:can|could|would|will) you)\b"
)
# "No, well, actually yes" is a yes. "No, yes" stays unclear.
_NO_BUT_YES = re.compile(
    rf"^(?:no|nope|nah) (?:(?:well|wait|oh|sorry|i mean|hold on|actually) )+(?={_CLEAR_YES}\b)"
)


def is_yes(text, asks=False):
    """ "Actually, make it" and "sorry, please" are corrections that were cut off."""
    text = _NO_BUT_YES.sub("", text)
    if _CUT_OFF.search(text) or asks and not _YES_AT_ONCE.match(text):
        return False
    if not any(agrees(text) for agrees in _ways_to_agree):
        return False
    halting = re.search(r"\b(?:actually|wait|sorry)\b", text)
    return not halting or bool(re.search(rf"\b{_CLEAR_YES}\b", text))


_ASKS_TO_FILE = re.compile(
    r"(?:^|\b(?:but|and|just|please|so|then|now|ok|okay|yes|yeah|no|wait|actually|sorry|go|anyway|lets|"
    r"(?:can|could|would|will) you|(?<!do )i (?:(?:still|do|really) )*(?:want|need) (?:you )?to|"
    rf"(?:id|i would) (?:still )?like (?:you )?to) ){_FILE}(?: (?:please|now|anyway|then))*$"
)


def asks_to_file(text):
    """ "I have to go, but file it" ends with the request."""
    return bool(_ASKS_TO_FILE.search(text))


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
        "excellent",
        "wonderful",
        "lovely",
        "awesome",
        "why not",
        "got it",
    ),
    choice("then", POLITE),
)
_STOP = choice(
    rf"(?:(?:id|i would) like to |i want to |lets |just |can you |can we )*cancel{IT}",
    rf"stop{IT}",
    "leave it",
    rf"(?:theres |there is )?no need(?: to (?:file|submit|log|send|make|do){IT})?",
    "(?:dont|do not) bother",
    "i(?:ve| have)? changed my mind",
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
    "negative",
    "never",
    "(?:i )?(?:decline|refuse|reject)",
    "id rather not",
    "i would rather not",
    "i (?:dont|do not) think so",
    "i think not",
    "(?:of course|absolutely|definitely|certainly) not",
)
_REFUSING = choice(
    "just", "at all", "you know what", "what", "thats (?:ok|okay|fine|alright|all right)", POLITE
)
is_stop = spoken_only(_STOP, choice(_NO, _REFUSING))
is_no = spoken_only(choice(_STOP, _NO), choice("i do", _REFUSING))
# A refusal with a reason behind it: "don't file it, I'll come in person".
REFUSAL = re.compile(
    LEAD + r"(?:(?:no|nope|nah|please|just|sorry|you know what) )*"
    r"(?:(?:dont|do not) (?:file|submit|log|send|bother)|"
    r"(?:theres |there is )?no need(?=$| (?:to (?:file|submit|log|send|make|do|report)|for (?:it|this|that|an? report|the report)|"
    r"thanks|thank you|any ?more|now|sorry)\b)|cancel|forget (?:it|that|about)|never ?mind|"
    r"leave it|i(?:ve| have)? changed my mind|ill (?:come|go|call back|check))\b"
)
PERSON = (
    "child|children|son|daughter|kid|kids|baby|toddler|boy|girl|husband|wife|mother|mom|mum|father|dad|"
    "brother|sister|grandmother|grandfather|grandma|grandpa|grandson|granddaughter|friend"
)
_HOLDER = (
    f"{PERSON}|colleague|coworker|partner|roommate|flatmate|boss|neighbou?r|cousin|aunt|uncle|nephew|niece|"
    "girlfriend|boyfriend|teacher|classmate"
)
_GONE = r"(?: (?:was|is|were|are|had|has|have|been|went|to|be|just|also|all))* (?:missing|gone|stolen|lost|open|empty)\b"
# "I found it at a flea market" tells where it once came from.
_ORIGIN = (
    r"(?! (?:\w+ ){0,6}(?:market|shop|store|online|ebay|etsy|amazon|sale|dollars|bucks|euros|pounds|cheap\w*|vintage|"
    r"thrift\w*|mall|boutique|holiday|vacation|trip|present|gift|birthday|christmas|anniversary|signed|years? ago)\b)"
)
_NOW = (
    r"(?=$| (?:now|here|there|at home|at work|in (?:his|her|the|their) \w+|all along|already|after all|again|safe|so|"
    r"and(?! gave)|but|back|sorry|thanks|thank|never|no|bye|goodbye|he|she|i|we|please|with (?:him|her|them))\b)"
)
_WHERE = (
    r"(?= (?:(?:under|behind|on|at|in|inside|near|next to|beside) (?:my|our|his|her|the|their|home|work|school)|"
    r"yesterday|today|tonight|this|last|earlier|outside|upstairs|downstairs|for (?:me|us)$|a (?:minute|moment|while|few))\b)"
)
_OPEN = (
    r"^(?:(?:oh|wait|actually|no|never|mind|ok|okay|sorry|im sorry|i am sorry|hang|hold|on|just|look|well|wow|hey|ah|"
    r"yes|my god|my goodness|guess what|good news|dont worry|you know what) )*"
)
_ITS = r"(?:its|it is|theyre|they are) (?:(?:still|just|actually) )*"
_BACK = re.compile(
    rf"\b(?:i|ive|we|weve)(?: just| have| already| actually| finally)* found (?:it|them|(?:my|our) \w+)\b(?!{_GONE}){_ORIGIN}|"
    rf"{_OPEN}found (?:it|them)\b(?!{_GONE}){_ORIGIN}|"
    r"\b(?:it|they) (?:just )?turned up\b|"
    # "My wife got it for me" and "my sister has it too" tell nothing of the kind.
    rf"\b(?:he|she|hes|shes|{_HOLDER}) (?:actually |already |just |has |had )*"
    rf"(?:(?:has|got|found) (?:it|them)\b{_NOW}|found (?:it|them)\b{_WHERE}){_ORIGIN}|"
    # "There's a sticker, it's right here on the front" is about the sticker.
    rf"{_OPEN}{_ITS}(?:right here|here in my \w+)(?=$| (?:all along|sorry|now|in my|with me|thanks|thank|bye|goodbye|"
    r"under|behind me|next to|beside|in front of|on my (?:head|desk|table|shoulder|back|lap|arm|wrist|finger|neck|chair|bed)|"
    r"on the (?:table|desk|floor|chair|sofa|couch|bed|seat|shelf|counter))\b)|"
    rf"{_OPEN}{_ITS}(?:at home|in my (?:\w+ )?(?:bag|pocket|car|room|coat|jacket|backpack|purse|drawer|house|hands?|kitchen|"
    r"bedroom|office|locker))(?=$| (?:sorry|after all|all along|now|thanks|thank|bye)\b)|"
    r"\b(?:it|they) (?:was|were) (?:right here|with me|(?:at|in|under|behind|on) (?:home|work|my|the))(?: \w+){0,3} "
    r"(?:all along|the whole time|all the time)\b|"
    r"\b(?:i|we|ive|weve) (?:(?:have|already|just|now|finally|actually) )*(?:have|got) (?:it|them) back\b|\bive (?:it|them) back\b|"
    r"\b(?:it|its|they|theyve) (?:(?:has|have|was|were|got|just|already|actually|now) )*(?:been )?found"
    r"(?=$| (?:by|yesterday|today|already|now|sorry|thanks|thank|at home|at work)\b)|"
    r"(?<!\bi )\b(?:gave|brought|handed|returned|mailed|sent) (?:it|them) back\b"
)
_HAVE_IT = re.compile(
    rf"{_OPEN}(?:i have|ive got|i(?: have)? got) (?:it|them)(?: (?:now|here|with me|sorry|thanks))*$"
)
# "Don't worry, I found it" holds no doubt. "I don't think I found it" does.
_DOUBT = re.compile(
    r"\b(?:(?:dont|doesnt|didnt|do not|does not|did not|not|never|cant|cannot) (?:really |even )?"
    r"(?:know|think|believe|say|sure|certain|remember|see)(?: (?:if|whether|that))?|"
    r"hopes?|hoped|hoping|wish|if|may ?be|perhaps|whether|nobody|no one|not|never|until|unless|when|once|in case|wonder|wondering|"
    r"before|thinks?|believes?|guess)(?: that)?(?: (?:i|we|my|our|the|a|an|some|his|her|their|one of my))* $"
)
# "I found my bag, but my wallet is missing": something else is gone.
_ALSO_GONE = re.compile(
    r"\b(?:lost|left|forgot|dropped) (?:my|our|his|her|their|the)\b|"
    r"\b(?:my|our|his|her|their|the) \w+(?: (?:is|are|was|were|has|have|been|just|still|also))* (?:gone|missing|stolen|lost)\b|"
    r"\b(?:it is|its|it)(?: (?:still|also|now))* (?:gone|missing|stolen|lost)\b|\bbut (?:still )?(?:not|no)\b|"
    r"\b(?:cant|cannot|couldnt|didnt) find (?:my|our)\b"
)
_ASKED_IF = re.compile(r"\b(?:has|have|had|is|are|was|were|did|does) $")


def got_it_back(text, item="", filed=False):
    """The lost thing has turned up, and nothing else is lost in the same sentence."""
    if item:
        text = re.sub(rf"\b(?:my|the|that) (?:{COLOR} )?{re.escape(item)}\b", "it", text)
    if _HAVE_IT.match(text):
        return not filed  # after filing it means "I wrote the number down"
    if not (back := _BACK.search(text)):
        return False
    before, after = text[: back.start()], text[back.end() :]
    asks = other_question(text) or re.match(r"(?:has|have|did|does|is|was)\b", text)
    asks = asks or _ASKED_IF.search(before)  # "I lost my hat, has it been found?"
    lost = OWN_LOSS.search(after) or _ALSO_GONE.search(after)
    return not (asks or lost or _DOUBT.search(before))


# A report that was filed before cannot be withdrawn on this line.
WITHDRAWS = re.compile(
    r"\b(?:cancel|withdraw|delete|remove|close|take back) (?:my|the|that|this|an?) (?:\w+ )?(?:report|claim)\b"
)

_ENOUGH = choice(
    rf"(?:id like to |lets |can i |can we |i want to |ill |just )?(?:skip|pass){IT}(?: (?:question|detail|part|step))?",
    "unknown",
    "dunno",
    "(?:im |i am )?not sure",
    "i (?:really |honestly )?(?:dont|do not) (?:really )?(?:know|remember|recall)",
    "i (?:cant|cannot|couldnt) (?:say|tell)",
    "not that i (?:can think of|know of|know|remember|recall)",
    "(?:theres |there is )?nothing (?:special|unusual|particular)(?: about it| on it)?",
    "(?:i )?(?:cant|cannot) (?:remember|recall|think of (?:any|anything|one)(?: else)?)",
    "(?:i have |ive |ive got )?no (?:idea|clue)",
    "nothing(?: else| special| really| more| comes to mind| i can think of| on it| in it| about it)*",
    "none",
    "no more",
    "(?:i think |i guess )?(?:thats|that is) (?:it|all|everything)(?: i (?:know|remember|have))?",
    "(?:a |do a |the )?manual search",
    "(?:theres |there is )?no need (?:for (?:an?|any|another|more) (?:details?|descriptions?|features?|marks?)|"
    "to (?:describe|search|look|check|wait|ask)(?: (?:it|that|more|further|any more))?)",
    "there (?:isnt|arent|is not|are not) (?:any|anything|one|much)(?: else)?",
    "there (?:is|are) (?:nothing|none)(?: else)?",
    "(?:it|i) (?:doesnt|dont) have (?:any|anything|one)",
    "move on",
    "(?:can you |could you |please |just )*(?:file|submit|log) (?:it|that|the report|a report|my report)",
)
is_enough = spoken_only(
    choice(_ENOUGH, _NO),
    choice("just", "now", "anyway", "anymore", "then", "about it", POLITE),
)
NO_ROUTE = re.compile(
    r"\b(?:(?:dont|cant|cannot|didnt|not|never)(?: really| quite)? (?:know|remember|recall|sure|certain|notice\w*)|"
    r"no (?:idea|clue)|skip|unknown|unsure|forgot (?:which|the|what))\b"
)
is_wrong = re.compile(
    r"\b(?:wrong|mistake|mistaken|incorrect|error|not (?:right|correct|quite right|mine|my \w+)|isnt (?:right|correct|mine))\b"
).search
# At the question about a detail, "a wrong label" would be a detail.
is_misheard = re.compile(
    r"\b(?:you (?:got|have|heard|misheard)\b.*\b(?:wrong|me)|(?:thats|that is|this is|the (?:line|bus|route|item|color) is) "
    r"(?:wrong|not right|not correct|incorrect|a mistake))\b"
).search
_RETELL = r"(?:say|start|try|do|repeat|rephrase|correct)\b"
# "Let me say it again", "that's not right", "wrong color": what follows is the correction.
AGAIN = (
    rf"let me {_RETELL}(?: (?:it|that|this|over|again|myself|all))*|"
    r"(?:thats|that is|its) (?:wrong|not right|not correct|incorrect)|you (?:got|have) (?:that|it|this) wrong|"
    r"(?:i got (?:that|it)|i said (?:that|it)|the|thats the) wrong(?: (?:colou?r|item|thing|line|route|bus))?|"
    r"wrong (?:colou?r|item|thing|line|route|bus)|im mixing (?:things|it|that|them) up|"
    r"i (?:mixed|messed) (?:things|it|that|them) up"
)
is_hold = re.compile(
    LEAD + r"(?:(?:yes|yeah|no|ok|okay|please|just|sorry|can you|could you) )*"
    r"(?:wait|hold on|hang on|bear with me|(?:give me |just )?(?:a|one) (?:second|sec|moment|minute)|"
    r"let me (?:think|check|see|look|find|get|watch|grab)\b.*)"
    rf"(?: (?:please|a|one|just|for|second|sec|moment|minute|there|let me (?!{_RETELL})\w+.*))*"
).fullmatch
_AGAIN = r"(?:that|it|this|you|the (?:number|reference|question|code|digits)|my (?:number|reference|code))"
_repeats = re.compile(
    LEAD + r"(?:(?:sorry|pardon|excuse me|can you|could you|would you|please|yes|ok|okay|what|"
    rf"i didnt (?:hear|catch|get) {_AGAIN}) )*"
    rf"(?:repeat(?: {_AGAIN})?|say {_AGAIN} again|read {_AGAIN} (?:again|back)|again|one more time|"
    r"what (?:have|did|do) you (?:got|get|have|written|write|noted)(?: down)?(?: so far| for me)|"
    rf"come again|what|pardon(?: me)?|excuse me|what (?:was|is) {_AGAIN}(?: again)?|what did you say|"
    rf"i didnt (?:hear|catch|get) {_AGAIN})"
    r"(?: (?:please|again|one more time|once more|thanks|thank you|(?:a )?(?:bit |little )?(?:more )?slow(?:er|ly)))*"
).fullmatch


def is_repeat(text):
    slowly = re.search(
        r"(?<!let me )\b(?:say|repeat|read) (?:it|that|this|the|them)\b.*\b(?:again|slow(?:er|ly))\b",
        text,
    )
    return bool(_repeats(text) or slowly) and text != "like what"


RESTART = re.compile(
    LEAD
    + r"(?:please |can (?:we|i|you) |lets )*(?:start over|start again|restart|reset|begin again)(?: please)?"
)
NEW_REPORT = re.compile(
    LEAD
    + r"(?:(?:please|yes|yeah|no|ok|okay|and|now|then|can (?:we|i)|could i|i (?:want|need|would like) to|id like to|"
    r"i have|lets|make|file|start|report|open|do) )*"
    r"(?:(?:a )?new report|(?:another|a second|one more) (?:report|item|one|thing)|something else)(?: please| too)*"
)
_BYE = choice(
    "(?:good ?)?bye(?: now)?",
    "bye bye",
    "see you(?: later| soon)?",
    "take care",
    "talk to you later",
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
    "alright",
    "all right",
    "fine",
    "got it",
    "then",
    "cheers",
    "for (?:now|today|tonight|the moment)",
    "i (?:have to|have got to|gotta|got to|need to|must) (?:go|run|leave)",
    "thats (?:all|it|everything)(?: i (?:need|needed|wanted|have))?",
    "(?:im|i am) (?:done|finished|all set|all good)",
    "all (?:set|good|done)",
    "that is all",
    "for (?:your|the) help",
    "a lot",
    "you too",
    "and",
    "(?:my )?(?:dear|love|darling|friend)",
    "you(?:ve| have)? (?:been|were|are) (?:(?:very|so|really|most) )*(?:helpful|kind|great|lovely|nice)",
    POLITE,
)
# "Okay, I will come tomorrow, bye bye" and "I have to go, my train is here".
LEAVING = re.compile(
    r"\b(?:good ?)?bye\b|(?<!do )(?<!did )(?<!will )(?<!should )\b(?:i|ive|we) (?:(?:really|just|do) )*"
    r"(?:have to|have got to|got to|gotta|need to|must) "
    r"(?:(?:go|hang up)\b(?! (?:to|there|in person)\b)|run\b(?! (?:to|an?)\b)|"
    r"leave\b(?! (?:to|an?|it|this|my (?:name|number|report|message|details|address))\b))"
)
_READ_ALOUD = re.compile(
    r"\b(?:says?|saying|reads?|reading|written|printed|writing|words?|letters?|stickers?|label)\b"
)


def leaves(text):
    """A goodbye inside a longer sentence, but not "a sticker that says bye bye Miami"."""
    m = LEAVING.search(text)
    return bool(m) and not _READ_ALOUD.search(text[: m.start()])


is_goodbye = spoken_only(_BYE, _CLOSING)
is_thanks = spoken_only(choice("thanks", "thank you"), _CLOSING)
is_finished = spoken_only(
    choice(
        "thats (?:all|it|everything)",
        "that is all",
        "that will be all",
        "no thanks",
        "no thank you",
        "nothing else",
        "(?:im|i am) (?:done|finished|all set|all good|good)",
        "all (?:set|done)",
    ),
    _CLOSING,
)

# --- side questions ---------------------------------------------------------------------

LOSS = re.compile(
    r"\b(?:lost(?! (?:sight|track|count|touch|interest|my way)\b)|left(?! (?:side|ear|strap|cup|hand|one|pocket|wheel|earcup|earpiece|earphone|corner|shoulder|handle)\b)|"
    r"forgot(?! to\b)|forgotten|misplaced|dropped(?! (?:out|off|down|from|between|behind|onto)\b)|losing|leaving|missing|stolen|stole|(?:cant|cannot|couldnt|can not) find|"
    r"looking for|havent found|found my)\b"
)
# "I realized I don't have my phone" is a loss only next to a thing, not next to a reference.
NOT_HAVING = re.compile(
    r"\b(?:dont|do not|didnt|did not|no longer) (?:have|see) (?:my|our)\b(?! (?:reference|number|report|code|ticket)\b)"
)
# "My keys were gone", "my wallet must have fallen out": the thing comes before the verb.
_WAS = r"(?:is|are|was|were|went|got|has|have|had|been|must|might|may|could|just|all|also|now|probably)"
WENT = re.compile(
    rf"\b(?:{_WAS} )+(?:gone|missing|stolen|lost|forgotten|nowhere|left|not (?:there|here|with me)|"
    r"fell|fallen|slipped|disappeared|vanished)\b|"
    r"\b(?:fell|slipped|disappeared|vanished|(?:dropped|slid|tumbled|rolled) (?:out|off|down|from|between|behind))\b|"
    r"\bgone(?=$| (?:on|from|in|at)\b)"
)
OWN_LOSS = re.compile(
    r"\b(?:i|we|ive|weve) (?:(?:also|just|have|had|must|may|might|accidentally|probably|actually|really|think|i) )*"
    r"(?:lost|left|forgot|forgotten|dropped|misplaced)\b|"
    r"\b(?:lost|left|forgot|misplaced|dropped|hand(?:ed)? in|turn(?:ed)? in) (?:my|our|mine)\b|"
    r"\b(?:its|it is|thats|theyre|they are) (?:mine|my)\b"
)
_EMERGENCY = re.compile(
    rf"\b(?:lost|left|cant find|cannot find|missing|looking for) (?:(?:sight|track) of )?(?:my |our |a |the )?(?:\w+ )?(?:{PERSON})"
    r"(?: (?:on|in|at|near|and|is|was|from|somewhere|please|today|he|she|they|hes|shes)\b|$)|"
    rf"\bmy (?:{PERSON}) is (?:missing|lost|gone)\b|\b(?:someone|somebody|i) (?:is |am |was |got )?(?:hurt|injured|bleeding)\b|"
    r"\bthis is an emergency\b|\b(?:need|call) (?:an ambulance|the police)\b"
)
_ABOUT_PERSON = re.compile(
    rf"^(?:(?:no|yes|oh|its|it is|hes|shes|he is|she is|i mean|i said) )*(?:my|our) (?:(?:little|older|younger|big|own) )?"
    rf"(?:{PERSON})(?! (?:has|had|gave|lost|left|forgot|dropped|said|told|bought|made|works|was wearing)\b)\b"
)
EMERGENCY = (
    "If a person is missing or needs help, please hang up and call emergency services, "
    "or speak to station staff right away. I can only take reports about things."
)


def is_emergency(text):
    return bool(_EMERGENCY.search(text))


def about_person(text):
    """ "My son, he's six" is no item. "My son's bag" is one."""
    return bool(_ABOUT_PERSON.search(text))


HOW_TO_CHECK = re.compile(
    r"\bhow (?:do |can |will |would |could )?(?:i|we) (?:can |do |will |could )?(?:check|follow|track)\b|"
    r"\bwhat(?:s| is) (?:the|my|this|that) (?:reference|number|code)(?: number)? for\b"
)
ASIDES = [
    (
        re.compile(
            r"\b(?:do|are|will) (?:you|they)(?: \w+)? (?:record|recording)\b|\bam i (?:being )?recorded\b|"
            r"\b(?:is|are|will|does|do) (?:this|the|it|my|our|these)(?: (?:calls?|line|conversations?))?(?: \w+)? (?:recorded|record)\b"
        ),
        "Lostline keeps no audio and no transcript, only the report you file.",
    ),
    (
        re.compile(r"\bdo (?:i|we) (?:have|need) to (?:go|come|visit|be there|show up)\b"),
        "Check your reference here first. The status tells you when to come to the desk.",
    ),
    (
        re.compile(
            r"\b(?:can|could|may) (?:someone|somebody|anyone|(?:my|a|another) \w+)(?: else)? (?:pick|collect|get|fetch|come)\b"
        ),
        "That is for the transit desk to decide. Please ask staff there.",
    ),
    (
        re.compile(
            r"\b(?:will|would|can|could) (?:you|they|someone|somebody|anyone|staff) (?:call|phone|ring|text|email|contact|notify) (?:me|us)\b|"
            r"\b(?:you|they|someone|somebody|staff) (?:will|would|can) (?:call|phone|ring|text|email|contact|notify) (?:me|us)\b"
        ),
        "Nobody will call you. You can check your reference here whenever you like.",
    ),
    (
        re.compile(
            r"\bdo (?:you|they) (?:want|need) my (?:phone |mobile |cell |contact |full )?(?:number|name|address|email|details)\b"
        ),
        "No, I don’t take personal details. The reference is all you need.",
    ),
    (
        re.compile(
            r"\b(?:do|will|did) you (?:(?:keep|save|store|see|know) my (?:phone |mobile |cell )?|have my (?:phone |mobile |cell ))number\b"
        ),
        "Lostline does not store your phone number.",
    ),
    (
        re.compile(
            r"\b(?:when|what time) (?:does|do|is|will|are) (?:the |my |our )?(?:\w+ ){0,3}(?:train|bus|tram|metro|line \w+|bus \w+)\b"
            r".*\b(?:leave|arrive|come|coming|go|run|depart|due|here)\b"
        ),
        "I only help with lost items, so I have no timetable.",
    ),
    (
        HOW_TO_CHECK,
        "Say your eight digits here at any time, and I’ll read you the status.",
    ),
    (
        re.compile(r"\b(?:text|e ?mail|send) (?:it|that|this|the \w+|me)\b.*\bme\b|\btext me\b"),
        "I can’t send messages, so please write it down.",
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
            r"\bhow (?:long|soon|quickly)\b|\bwhen (?:(?:will|can|do|should) (?:i|you|they|we)|i can)\b|\bhow (?:will|do) (?:i|you) (?:know|contact|find out|get)\b"
        ),
        "I can’t promise a time. You get a reference, and you can check it here whenever you like.",
    ),
    (
        re.compile(
            r"\bwhy (?:do|are|would|did|does|is|should)\b.*\b(?:need|want|ask|asking|know|matter|important|that|this)\b|^why$|\bwhat (?:do you need|is) (?:that|it|this) for\b"
        ),
        "Your own detail helps staff tell your item from a similar one. I never read out what they have on record.",
    ),
    (
        re.compile(
            r"\b(?:is there|is it|is this|does it|do i|will i|what does)\b.*\b(?:fee|cost|charge|free|pay|price)\b|\bhow much\b"
        ),
        "Filing a report is free.",
    ),
    (
        re.compile(
            r"\bwhat (?:happens|will happen|is next|comes next)\b|\bwhats next\b|^(?:and |so |ok |okay )*what now\b|"
            r"\bwhat (?:else )?should i do\b|\bwhat (?:do )?i do (?:now|next)\b|\bwhat does (?:file|filing|that|it|this) mean\b|"
            r"\bwhat is an? (?:report|manual search|reference)\b|\bwho (?:will |can |is going to |gets to )?(?:sees?|reads?|gets?)\b"
        ),
        "Desk staff read your report, compare it with the items they hold and decide.",
    ),
    (
        re.compile(
            r"\b(?:did|has|have|was|is|were) (?:any\w*|some\w*|it|they|my \w+|the \w+)(?: \w+)? (?:hand|turn|bring|found|find|handed|turned|brought|there)\b|"
            r"\bdo you (?:guys )?have (?:it|my)\b|\bhave you (?:got|found|seen) (?:it|my)\b|\b(?:will|can) i get it back\b"
        ),
        "I can’t say what the desk holds. Staff will compare your report with it.",
    ),
    (
        re.compile(
            r"^(?:(?:such as|like) what|what do you mean|for example|(?:what|which) (?:kind|sort) of (?:detail|mark|thing|feature)s?)\b"
        ),
        "For example, a name tag, a scratch or something in a pocket.",
    ),
    (
        re.compile(
            r"\bwhere (?:are you|is (?:the|your)|do i|can i|should i|will i)\b|\bwhat (?:is|are) (?:the|your) (?:address|hours|opening hours|location)\b|"
            r"\bwhat time (?:do|does|are|is) (?:you|they|the \w+)\b|\bare (?:you|they) open\b|\bwhen(?:s| is| does| do| will) .*\bopen\b|"
            r"\bopening (?:hours|times)\b"
        ),
        "Lostline is a prototype with a fictional transit desk, so I have no address or opening hours to give.",
    ),
    (
        re.compile(
            r"\bwhat (?:can|do) (?:you|i) (?:do|say)\b|\bhow does (?:this|it) work\b|\bwhat is (?:this|lostline)\b|\bis (?:this|it|that) (?:lostline|the desk|desk)\b|"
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
    r"\b(?:i|we|ive|weve)(?: just| also| have)* (?:found|picked up) (?!(?:that )?(?:out|my|our|it|them)\b)|"
    r"\b(?:someone|somebody)(?: else)?(?: has| have)? (?:left|forgot|lost|dropped)\b|"
    r"\b(?:hand|turn|give|bring) (?:(?:it|this|that|them|(?:an?|the) \w+) )?(?:in|back)\b|"
    r"\b(?:an?|the) \w+ (?:that )?i (?:just )?found\b|\b(?:isnt|not|is not) mine\b"
)
FOUND_REPLY = (
    "Thank you. Please hand it to the driver or the transit desk. "
    "I can only file reports for people who lost something."
)
_OTHER_QUESTION = re.compile(
    LEAD
    + r"(?:what|where|when|why|who|whose|which|how|can (?:you|i|we)|could (?:you|i)|do (?:you|i)|does|did|"
    r"will (?:you|i|it|they)|would you|are (?:you|there)|is (?:this|that|it|there)|am i|have you|has any\w*)\b"
)
# "Where you hold it there's a duck" names a place and asks nothing.
_PLACE = re.compile(
    LEAD + r"(?:where|when) (?:you|the|it|they|my|your|i)\b.*"
    r"\b(?:theres|there is|there are|it has|its|is|are|has|have|says) \w+"
)
_ASKS = re.compile(
    r"\b(?:can|could|will|would|do|does|did|should|shall) (?:you|i|it|they|we|the|my|some\w+|any\w+)\b|\b(?:what|how|why|who)\b"
)


# "What makes it special is the dinosaur", "how do I describe it, there's a fox" ask nothing either.
_TELLS = re.compile(
    LEAD
    + r"(?:what (?:makes|sets|stands|sticks|helps|else|i (?:do |can |also )?(?:remember|recall|noticed?|say|tell))\b.*"
    r"\b(?:is|are|was|were|its|theres|there is|it has)|"
    r"what (?:makes|sets) (?:it|them|mine) (?:special|different|unique|apart|stand out)(?: \w+){3,}|"
    r"how (?:do|can|should|would|could) i (?:describe|put|say|explain)\b.*\b(?:its|theres|there is|it has)) \w"
)


def other_question(text):
    if _TELLS.match(text):
        return False
    return bool(_OTHER_QUESTION.match(text)) and (
        not _PLACE.match(text) or bool(_ASKS.search(text))
    )


def side_answer(text):
    return next((answer for pattern, answer in ASIDES if pattern.search(text)), "")


_HANDS_IN = re.compile(
    r"\b(?:i|we|ive|weve)(?: just| also| have)* (?:found|picked up) (?:an?|one|the|some|this)\b|"
    r"\b(?:an?|the|this|some) (?!(?:\w+ ){0,2}(?:number|website|site|page|link|app|address)\b)(?:\w+ ){1,3}(?:i|we) (?:just )?found\b|"
    r"\b(?:i|we) (?:hand|turn|bring|give)(?: \w+){0,3} in\b(?! my\b)|"
    r"\b(?:i|ive) (?:have|got|took|picked up) (?:someones|somebodys|(?:someone|somebody) elses)\b"
)


def found_something(text):
    if OWN_LOSS.search(text):
        return False
    asks = re.match(
        rf"{LEAD}(?:(?:good|morning|afternoon|evening|there|mira|please|excuse|me|i|was|am|im|wonder|wondering|if) )*"
        r"(?:did|has|(?<!\bi )have|was|is|were|can|could|would|any\w*) ",
        text,
    )
    return bool(_HANDS_IN.search(text) or FOUND.search(text) and not asks)


# --- eight-digit references --------------------------------------------------------------

_DIGIT = dict(zip("zero one two three four five six seven eight nine".split(), "0123456789"))
_DIGIT["oh"] = "0"
_BEFORE_DIGITS = set(
    "ok okay yes yeah sure sorry no its it is was the my number reference report code here so well and then "
    "thats hi hello hey mira there again i said think goes".split()
)
_AFTER_DIGITS = set("please thanks thank you so much ok okay thats it and then".split())
_BETWEEN_DIGITS = {"and", "then", "dash", "hyphen"}
_REQUEST = re.compile(
    r"\b(?:check(?:ing)?|status|update|about|look up|look into|follow(?:ing)? up|news|heard|happen\w*|have|got|is)\b"
    r"(?: \w+){0,4}? (?:report|reference|status|claim)"
    r"(?: (?:of|on|for|about) (?:my |the |a )?(?:\w+ )?(?:report|reference|claim))?(?: number| code)?(?: is)?\b|"
    r"^(?:(?:hi|hello|yes|my|the|a|check|please) )*(?:report status|status|reference|report)(?: number| code| status)?(?: is)?(?= [0-9]|$| (?:"
    + "|".join(_DIGIT)
    + r"|please)\b)"
)
# "I have to report a stolen wallet" is a new report, not a question about one.
WANTS_REPORT = re.compile(
    r"\b(?:file|make|start|submit|open|create|new) (?:an? )?(?:new )?report\b|"
    r"\b(?:to|i|can|and|you|we) report\b(?! (?:status|number|code)\b)"
)
_ALREADY = re.compile(
    r"\b(?:i|ive|we|weve)(?: already| have| just| had)* (?:reported (?:it|this|that|them|my|a|the)|"
    r"(?:filed|made|submitted|opened) (?:it|an? (?:report|claim|case)|my (?:report|claim|case))|"
    r"called (?:yesterday|earlier|before|last|on|about))\b|"
    r"\b(?:any|some) (?:news|updates?)\b|\b(?:for|like|want|need|get) (?:an|the|some) (?:update|status)\b|"
    r"^(?:please )?(?:an )?update(?: please)?$|"
    r"\b(?:check|know|see|hear|ask|find out) (?:if|whether) (?:my|the|it|you) (?:\w+ )*"
    r"(?:found|find|turned up|handed in|there)\b"
)
NO_REFERENCE = re.compile(
    r"\b(?:dont|do not|didnt|did not|never|cant|cannot) (?:have|know|remember|find|got|get|recall|write|wrote|keep)\b|"
    r"\b(?:lost|threw|forgot|deleted) (?:it|that|them|(?:the|my) (?:number|reference|code|paper|note))\b|"
    r"\bno (?:reference|number)\b|\b(?:havent|have not) (?:filed|reported|made)\b"
)
NO_REFERENCE_REPLY = (
    "I can’t look a report up without its reference, but the transit desk can help in person. "
    "If it isn’t reported yet, what did you lose?"
)
_ABOUT_REFERENCE = re.compile(
    r"\b(?:report|reference|ticket|code|digits?|number|status|updates?|news|case|claim|check|look up|happened)\b"
)
_OTHER_NUMBER = re.compile(
    r"\b(?:phone|call|text|card|account|passport|license|licence|id|zip|mobile|cell|landline|(?:tele|cell)phone number)\b"
)


def _digits(words, joined=False):
    out, times = "", 1
    for word in words:
        if word in ("double", "triple"):
            times = 2 if word == "double" else 3
        elif word.isdigit():
            out, times = out + word * times, 1
        elif word in _DIGIT:
            out, times = out + _DIGIT[word] * times, 1
        elif not (joined and word in _BETWEEN_DIGITS):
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
    return _digits(words, joined=loose)


def reference_in(text, asked=False):
    """A whole reference inside a sentence such as "can you check 2562 3406"."""
    if len(code := reference_digits(text, loose=True)) == 8:
        return code
    if _OTHER_NUMBER.search(text) or not (asked or _ABOUT_REFERENCE.search(text)):
        return ""
    # Only one run of digits, so that a line or a date cannot join in.
    runs, run = [], []
    for word in [*text.split(), ""]:
        if word.isdigit() or word in _DIGIT or run and word in _BETWEEN_DIGITS:
            run.append(word)
        elif run:
            runs.append(_digits(run, joined=True))
            run = []
    whole = [r for r in runs if len(r) == 8]
    return whole[0] if len(whole) == 1 else ""


def reference_request(text):
    """None, or what was said after a request to check a report."""
    if already := _ALREADY.search(text):
        rest = text[already.end() :].strip()
        return rest if reference_digits(rest, loose=True) else ""
    if LOSS.search(text) or WANTS_REPORT.search(text):
        return None
    match = None
    for match in _REQUEST.finditer(text):
        pass
    return text[match.end() :].strip() if match else None


# "My name is painted on it" tells no name.
_MY_NAME = re.compile(
    r"\bmy (?:full |first |last |family |middle |maiden )?(?:sur)?name(?:s| is) (?!(?:(?:still|just|only|also|even|clearly|actually|not) )*"
    r"(?:on|in|inside|at|under|there|visible|missing|faded|written|handwritten|engraved|printed|painted|sewn|stitched|"
    r"embroidered|embossed|stamped|etched|marked|carved|scratched|scribbled|drawn|labell?ed|taped|glued)\b)|"
    r"\b(?:im|i am) called\b|\bcall me (?!(?:back|later|when|if|again|at|on|an?|in|tomorrow|today|please|once|as)\b)\w|"
    r"\b(?:file|put|log|register) (?:it|this|that) under (?!(?:the|an?)\b)\w|"
    r"\bbelongs to (?!(?:me|my|an?|the|us|our|him|her|some\w*|no|this|that|it)\b)\w"
)
# Recognized speech writes names with a capital: "this is Anna Smith", "I'm Anna".
_CAPITALS = r"[A-Z][a-z'’-]+(?: [A-Z][a-z'’-]+){0,2}"
_I_AM = re.compile(
    rf"\b(?:[Ii]['’]m|I am|[Tt]his is) (?P<who>{_CAPITALS})(?=\s*(?:[.,;!]|$|(?:and|speaking|here|calling|again|from)\b))|"
    rf"^(?:(?:Hi|Hello|Yes),? )?(?P<caller>[A-Z][a-z]+ [A-Z][a-z'’-]+ here|{_CAPITALS} speaking)\b[.,!]?$"
)
_OWN_NAME = re.compile(
    r"\b[Mm]y (?:full |first |last |family )?(?:sur)?[Nn]ame(?:['’]?s| is)\b(?: actually| really)?(?: [\w'’-]+)"
    r"(?: [A-Z][\w'’-]+)*[.,!]?\s*(?:and\b\s*)?"
)
_NAME_WRITTEN = re.compile(
    rf"[,;:.]?\s*(?:and )?(?:(?:it|that|which) )?(?:(?:says?|reads?|saying|reading) )?"
    rf"(?P<who>{_CAPITALS})(?=\s*(?:[.,;!]|$|(?:on|in|inside|at|and|written|printed|embroidered)\b))"
)
_ARTICLE = re.compile(r"\b(?:a|an|the|called|titled)$", re.I)  # "it's a Casio", "called Dune"
_ABOUT_NAME = re.compile(
    r"(?<!\bbrand )(?<!\bband )\bnames?\b(?! (?:of|brand)\b)|\bname(?:tag|badge|plate|label)\b|\bowners?\b"
)
_DETAILS = re.compile(
    r"\bi live (?:at|in)\b|\bmy (?:home |street |postal )?address is (?!on\b|in\b|inside|written|printed|there|still)|"
    r"\baddress\b.* \d{1,4} \w+|\bdate of birth\b|\bmy (?:birthday|birth date) is\b|\bi was born\b|"
    r"\bmy (?:pin|passport|licen[sc]e|card|account|id)(?: code| number)? is (?=\w*\d|"
    + "|".join(_DIGIT)
    + r")"
)
_MAIL = re.compile(
    r"\b\w+ at \w+(?: \w+)? dot \w+\b|\b(?:e ?mail|gmail|yahoo|hotmail|outlook)\b.*\bdot (?:com|org|net)\b"
)


def is_personal(text, named=True):
    """A spoken phone number or mail address, or the caller's name and address."""
    run = longest = 0
    for word in text.split():
        if word.isdigit():
            run += len(word)
        elif word in _DIGIT or word in _TENS or word == "double":
            run += 1
        elif word in _TEENS or word == "triple":
            run += 2
        else:
            run = 0
        longest = max(longest, run)
    if longest >= 6 or _MAIL.search(text):
        return True
    return named and bool(_MY_NAME.search(text) or _DETAILS.search(text))


def introduces(raw):
    """ "This is Anna Smith" and "I'm Anna", but not "this is Samsonite"."""
    m = _I_AM.search(raw)
    who = norm(m["who"] or m["caller"]) if m else ""
    return bool(who) and not looks(who) and not colors_in(who)


def without_own_name(raw):
    """ "My name's Anna and I lost my hat" without the name."""
    return _OWN_NAME.sub("", raw).strip() if _MY_NAME.search(norm(raw)) else raw


def without_names(raw):
    """The caller's words without the clause that tells their name."""
    said = clauses(raw)
    kept = [(at, words) for at, words in said if not _MY_NAME.search(words)]
    if len(kept) != len(said):
        raw = ", ".join(words_between(raw, at, at + len(words)) for at, words in kept)
    if _ABOUT_NAME.search(norm(raw)):
        # "My name is on it, Anna Smith", "a name tag that says Anna Smith".
        raw = _NAME_WRITTEN.sub(
            lambda m: (
                m[0]
                if not m.start() or looks(norm(m["who"])) or _ARTICLE.search(raw[: m.start()])
                else ""
            ),
            raw,
        )
    return raw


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
_TWICE = re.compile(rf"\b({NUMBER})[,.]+ \1\b", re.I)
_VEHICLE = "(?:line|metro|subway|train|bus|route|tram|streetcar)"
# "On the train two hours ago" names no line.
_NOT_A_ROUTE = (
    rf"(?!(?: (?:or|to) {NUMBER})? (?:seconds?|minutes?|mins?|hours?|hrs?|days?|nights?|evenings?|mornings?|afternoons?|"
    r"weeks?|months?|years?|times?|stops?|stations?|am|pm|a m|p m|oclock|o clock|ago|hundred|people|of|percent)\b|"
    r" (?:\w+ )?(?:bags|boxes|suitcases|umbrellas|things|items|phones|books|jackets|kids|friends|seats)\b)"
)
ROUTE = re.compile(
    rf"\b(?P<kind>{_VEHICLE})(?: line| route| train| bus)?(?: number| no)?(?: is| was| should be)?"
    rf"\s*#?\s*(?P<n>{NUMBER})\b{_NOT_A_ROUTE}"
)
_BEFORE_ROUTE = r"(?:the|number|no|on|in|off|that|a|to|from|took|was)"
_AFTER_VEHICLE = r"(?! (?:tickets?|stops?|rides?|drivers?|pass(?:es)?|stations?|cars?|seats?)\b)"
ROUTE_LAST = re.compile(
    rf"\b(?P<lead>{_BEFORE_ROUTE} (?:{_BEFORE_ROUTE} )*)(?:(?P<n>{NUMBER}) (?P<kind>{_VEHICLE})|"
    rf"(?P<o>{_ORDINAL}) (?P<kind2>line|metro|subway|tram)(?! (?:this|in|of|yesterday|today|out|after|before)\b))\b{_AFTER_VEHICLE}"
)
# "The eight thirty train" is a time.
_CLOCK = re.compile(rf"(?:{_o}|{_te}) (?:fifteen|thirty|forty five)")
# "On the 38": the caller leaves out whether it is a bus or a line.
_THE_NUMBER = re.compile(
    rf"\b(?:on|took|take|taking|rode|riding|ride|caught|catch) the (?P<n>(?!one\b){NUMBER})"
    r"(?= (?:and|at|around|this|yesterday|today|last|near|from|to|i|it|when|with|please|maybe)\b|$)"
)
# Single words only: with "it was" next to "it" and "was", a long line could be split in
# too many ways.
_ANSWER = (
    r"^(?:(?:im not sure|not sure|no|yes|oh|well|sorry|actually|i|think|believe|dont|know|guess|it|its|is|was|that|maybe|"
    r"probably|on|in|the|number|like|took|taking|rode|riding|caught|bus|train|but) )*"
)
_TAIL = r"(?: (?:please|i think|i guess|i believe|maybe|sorry|yeah|probably|im (?:pretty |quite )?sure(?: of it)?))*$"
ROUTE_ANSWER = re.compile(
    rf"{_ANSWER}(?:(?P<n>{NUMBER}) (?P<kind>{_VEHICLE})|(?P<o>{_ORDINAL})(?: (?P<kind2>line|metro|subway|tram|one))?){_TAIL}"
)
BARE_NUMBER = re.compile(rf"{_ANSWER}(?P<n>{NUMBER}){_TAIL}")
LAST_NUMBER = re.compile(
    rf"\b(?:its|it was|it is|think|believe|guess|number)(?: (?:the|number|its|it was))* (?P<n>{NUMBER}){_TAIL}"
)
# "The number 12, yes, the 12": small words such as "the two" may count something else.
_ANY_NUMBER = re.compile(
    rf"\b(?:the|number) (?P<n>\d{{1,3}}[a-f]?|{_t} {_o}|{_t}|{_te})\b{_NOT_A_ROUTE}"
    # "The 8:30 train", "the twelve thirty".
    rf"(?! (?:[0-5][05]|[0-5]\d {_VEHICLE}|fifteen|thirty|forty five)\b)"
)


def last_number(text):
    """The last line or bus number in a longer answer, as "#38"."""
    found = [m for m in _ANY_NUMBER.finditer(text) if not _NEGATED.search(text[: m.start("n")])]
    return "#" + number(found[-1]["n"]) if found else ""


_NEGATED = re.compile(
    r"\b(?:not|wasnt|isnt|was not|is not|instead of|rather than)(?: (?:on|in|the|a|an|my|number|even))* ?$"
)
_WRITTEN = re.compile(
    r"\b(?:says?|saying|said on it|reads?|reading|written|printed|logo|label|sticker)(?: (?!on\b|in\b)\w+){0,2} ?$"
)
# "My husband says it was Line 1", "I meant to say Bus 14", "it says Line 3 on my ticket" are no labels.
_ON_IT = r"(?:stickers?|labels?|tags?|badges?|patch(?:es)?|pins?|logos?|prints?|key ?(?:chains?|rings?)|cards?|notes?|it|that|which)"
_TOLD_BY = re.compile(
    r"\b(?:to say|(?:im|i am|i was|hes|shes|theyre|he|she|they|every(?:one|body)|some(?:one|body)|people)(?: (?:just|now|here|is|are))* (?:says?|saying)|"
    r"(?:my|our|his|her|the|a) (?:\w+ ){1,5}(?<!\bit )(?:is |was )?(?:says?|saying))"
    r"(?: (?:that|it|is|was|it is|it was|i was|its|we were|now|here))* ?$"
)
_LABEL_SAYS = re.compile(
    rf"\b{_ON_IT} (?:on it |on the \w+ )?(?:is |was )?(?:says?|saying)(?: \w+){{0,3}} ?$"
)
_SOURCE = re.compile(
    r"\b(?:tickets?|receipt|app|maps?|email|message|timetable|schedule|board|website)\b"
)


def _is_label(text, before):
    """Whether the route at the end of `before` is only written on the thing that was lost."""
    if (
        not _WRITTEN.search(before)
        or _SOURCE.search(text)
        or re.search(r"\bit says here\b", before)
    ):
        return False
    return bool(_LABEL_SAYS.search(before)) or not _TOLD_BY.search(before)


_TRANSFER = re.compile(
    r"\b(?:chang\w+|transferr?\w*|switch\w*|then|before|wait\w*|connect\w*|on my way|heading|caught|catch|to get)\b"
)
COLORED_LINE = re.compile(rf"\b{COLOR} (?:line|route|train|bus|tram|metro)\b")
# "The red one" at the question about the line.
COLORED_ONE = re.compile(
    rf"(?:(?:it was|its|i was|i think|on|in) )*(?:the )?{COLOR}(?: one)?(?: i think| maybe| please)*"
)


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
    """Every line or bus in the sentence as (start, end, name), without the ones ruled out.

    A number without a vehicle is named "#38"."""
    spans = [(m.start(), m.end(), _named(m)) for m in ROUTE.finditer(text)]
    for m in ROUTE_LAST.finditer(text):
        if m["n"] == "one" and "number" not in m["lead"]:
            continue  # "I was on one train"
        if m["n"] and _CLOCK.fullmatch(m["n"]):
            continue
        start = m.start() + len(m["lead"])
        if not any(a < m.end() and start < b for a, b, _ in spans):
            spans.append((start, m.end(), _named(m)))
    if answering and not spans and (m := ROUTE_ANSWER.search(text)):
        spans.append((m.start("n") if m["n"] else m.start("o"), m.end(), _named(m)))
    if not spans and (m := _THE_NUMBER.search(text)):
        spans.append((m.start("n"), m.end("n"), "#" + number(m["n"])))
    return sorted(
        s
        for s in spans
        if not _NEGATED.search(before := text[: s[0]]) and not _is_label(text, before)
    )


def route_in(text, answering=False):
    """The route the item was on. The last one wins unless the caller describes a transfer."""
    spans = route_spans(text, answering)
    if not spans:
        return ""
    if len({name for *_, name in spans}) > 1:
        for (_, end, name), (start, _, _) in zip(spans, spans[1:]):
            # "I lost it on Line 3 and then took bus 9", but not "... and then I lost it on bus 9".
            losses = [m.end() for m in LOSS.finditer(text[:start])]
            if losses and _TRANSFER.search(text[max(end, losses[-1]) : start]):
                return name
    return spans[-1][2]


def route_choice(text):
    """The two names in "Line 1 or Line 2", or nothing."""
    spans = route_spans(text)
    for (_, end, first), (start, _, second) in zip(spans, spans[1:]):
        if first != second and re.fullmatch(
            r" or(?: (?:maybe|on|the|it was|was it|perhaps))* ", text[end:start]
        ):
            return first, second
    pair = re.search(rf"\b(?P<kind>{_VEHICLE}) (?P<n>{NUMBER}) or (?:the )?(?P<m>{NUMBER})$", text)
    if pair:
        return tuple(f"{_kind(pair['kind'])} {number(pair[n])}" for n in ("n", "m"))
    return ()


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


_SIZE = "small|big|large|little|old|new|long|short|thin|thick"
_MATERIAL = (
    "leather|wool|woolen|woollen|woolly|tartan|plaid|straw|felt|cotton|plastic|metal|nylon|canvas|denim|suede|silk|fabric|cloth|knitted|velvet|rubber|"
    "wooden|steel|fleece|linen|corduroy|shiny|faded|checked|striped|plain|samsung|sony|apple|iphone|android|pixel|bose|"
    "jbl|beats|nike|adidas|puma|dewalt|bosch|lenovo|dell|hp|asus|gucci|prada|zara|samsonite|osprey|jansport"
)


def color_of(text, start, end, noun):
    """The color that belongs to the noun at start:end, not to a strap, a street or a surname."""
    own = re.split(r"\b(?:my|a|an|the|our|some|this|that|his|her|their|is|was)\b", text[:start])[-1]
    if not (colors := colors_in(own)):
        after = re.match(
            rf"(?: it)?(?: (?:is|was|are|were|in|thats|which is|which was|its|it is|it was|theyre|they are|they were|and its|"
            rf"i think its))+ {SHADE}(?P<c>{COLOR})(?: and {SHADE}(?P<d>{COLOR}))?\b"
            rf"(?! \w*(?:case|bag)| (?:line|bus|train|tram)\b(?! {NUMBER}\b))",
            text[end:],
        ) or re.search(
            rf"\b(?:it is|it was|its|theyre|they are|they were|{re.escape(noun)} (?:is|was|are|were)) "
            rf"(?:(?:an?|and|{_SIZE}|{_MATERIAL}) )*{SHADE}(?P<c>{COLOR})(?: and {SHADE}(?P<d>{COLOR}))?(?: colou?r)?"
            rf"(?=$| (?:and|on|i|it|with|but|ones?|{_MATERIAL}|{_VEHICLE} {NUMBER})\b)",
            text,
        )
        colors = [COLORS[c] for c in after.group("c", "d") if c] if after else []
    return " and ".join(colors)


_BARE_HAS = re.compile(
    rf"\b(?P<who>\w+ )?(?:has|have|got) (?=(?:an?|my|the|some|two|three|{COLOR}|\w+s)\b)"
)


def described_from(part, start, pieces):
    """Where a description without "it" begins: "on Line 3, has an engraving inside"."""
    at = 0
    for piece in pieces:
        at = part.find(piece, at)
        if at >= start and (
            m := re.match(
                r"(?:and )?(?:has|got) (?=\w)(?!(?:off|on|out|in|up|to|home|there|it|lost|stolen|distracted|any\w*|some(?:one|body)|"
                r"been|he|she|they|a (?:call|text|message|phone call|lift|ride))\b)",
                piece,
            )
        ):
            return at + m.end()
        at += len(piece)
    for m in _BARE_HAS.finditer(part, start):
        who = (m["who"] or "").strip()
        if m[0].endswith(("has ", "have ")) and not re.fullmatch(
            rf"i|we|he|she|it|they|you|who|to|must|may|might|could|would|should|will|bus|train|tram|line|metro|driver|station|{PERSON}",
            who,
        ):
            return m.end()
    return None


_MARKS = (
    "cracks?|cracked|dents?|dented|scratch(?:es|ed)?|stains?|stained|stickers?|logos?|tags?|labels?|straps?|zips?|zippers?|"
    "handles?|pockets?|patch(?:es)?|pins?|badges?|ribbons?|bow|keychains?|keyrings?|charms?|stripes?|patterns?|patterned|"
    "dots?|dotted|spots?|spotted|flowers?|floral|initials|engraved|engraving|embroidered|buckles?|wheels?|holes?|torn|"
    "ripped|worn|broken|fringes?|tassels?|fur|furry|hood|hooded|lining|lace|chain|lid|covered in|full of|photos?|"
    "pictures?|drawings?|print|printed|writing|written|foldable|folding"
)
_LOOKS = re.compile(rf"\b(?:{_MATERIAL}|{_SIZE}|{_MARKS})\b")


def looks(text):
    """Whether these words tell what a thing looks like. "Skip" and a name do not."""
    return bool(_LOOKS.search(text))


_PLAIN_COLOR = re.compile(
    rf"(?:(?:yes|oh|well|no|it|its|is|was|they|theyre|were|are|these|those|a|an|the|my|just|sort of|kind of|mostly|"
    rf"{_SIZE}|{_MATERIAL}) )*"
    rf"{SHADE}(?P<c>{COLOR})(?: and {SHADE}(?P<d>{COLOR}))?"
    rf"(?: (?:{_MATERIAL}|{_SIZE}|(?:over|on|in) ear|wireless|ones?|colou?r|i think|i guess|i believe|maybe|and|(?P<noun>\w+)$))*"
)


def plain_color(text, item):
    """The color in "it's black leather" or "small black one", but not in "yellow ribbon"."""
    m = _PLAIN_COLOR.fullmatch(text)
    if not m or (m["noun"] and m["noun"] not in item.split()):
        return ""
    return " and ".join(COLORS[c] for c in m.group("c", "d") if c)


_COLOR_ALONE = re.compile(
    rf"(?:(?:and|the|a|an|its|it is|it was|theyre|they are|they were|in|yes|oh|big|small|large|little|old|new|just|all|i think) )*"
    rf"{SHADE}(?P<c>{COLOR})(?: and {SHADE}(?P<d>{COLOR}))?(?: (?:ones?|colou?r|by the way|i think))*"
)
_COLOR_ONE = re.compile(
    rf"\b(?<!has )(?<!have )(?<!had )(?:the|a|big|small|large|little|old|new) {SHADE}(?P<c>{COLOR}) ones?\b"
)


# Words of a closed class: after them, "its black do you have it", the color stands on its own.
_FUNCTION = set(
    "one ones i im ive we weve he she it its theres there they theyre theyve you your my our his her the a an this that "
    "these those and but so because or if when while where with without on in at to from for of by near about around do "
    "does did dont can could would will please have has had is was are were be like just also too maybe really probably "
    "actually definitely sorry thanks thank last yesterday today tonight earlier ago somewhere not no yes yeah ok okay "
    "well size made looks instead then now still wood".split()
)
_BESIDE_COLOR = re.compile(rf"^(?: (?:{_SIZE}|{_MATERIAL}|{COLOR}|and|colou?red|colou?r))*")
_WHOSE = re.compile(
    r"\b(?:the|my|our|his|her|its|their) (?:\w+ ){0,2}?(\w+) (?:(?:is|are|was|were) )(?:\w+ )?$"
)


def free_colors(text, names):
    """The plain reading, for want of a better one: colors that no other thing in the text claims."""
    found = []
    for m in re.finditer(rf"\b{COLOR}\b", text):
        before, after = text[: m.start()], _BESIDE_COLOR.sub("", text[m.end() :]).split()
        if after[1:2] in (["one"], ["ones"]):
            after = after[1:]  # "A black puffer one"
        if after and after[0] not in _FUNCTION and after[0] not in names:
            continue
        if re.match(
            r"ones? (?:is|are|was|were) (?!missing|gone|lost|mine|the\b|it\b)", " ".join(after)
        ):
            continue  # "The blue one is at home"
        if m[0] == "cream" and re.search(r"\b(?:hand|ice|sun|face|shaving|whipped) $", before):
            continue
        mine = re.search(rf"\b(?:i|we|he|she) had (?:the|my) {SHADE}$", before)
        if mine and after[:1] == ["one"]:
            found.append(COLORS[m[0]])
            continue
        # "The one I lost is green"
        before = re.sub(
            r"\b(?:that )?(?:i|we|he|she|they) (?:lost|left|had|took|mean|want) (?=(?:is|was|are|were)\b)",
            "",
            before,
        )
        whose = _WHOSE.search(before)
        if whose and whose[1] not in names | {
            "it",
            "mine",
            "itself",
            "one",
            "thing",
            "color",
            "colour",
            "that",
        }:
            continue  # "The buttons are white"
        if re.search(
            rf"\b(?:has|have|had|with|without|got|theres|there is|not|no|never|isnt|wasnt|arent|werent)(?: an?| the| really)? {SHADE}$"
            r"|\b(?:old|other|(?!this )\w+s) one (?:is|was) $",
            before,
        ):
            continue
        found.append(COLORS[m[0]])
    return found


_FRAMES = re.compile(rf"\b(?P<c>{COLOR}) (?:frames?|rims?)\b")


def color_nearby(text, end, pieces, item=""):
    """The color of an item named elsewhere: "headphones on Line 1, the black ones"."""
    after = re.match(
        rf" {SHADE}(?P<c>{COLOR})(?=$| (?:on|and|with|it|i|{_VEHICLE} {NUMBER})\b)", text[end:]
    )
    if after:
        return COLORS[after["c"]]
    if item == "glasses" and (m := _FRAMES.search(text, end)):
        return COLORS[m["c"]]
    # "My keys, Line 3, silver" without the commas.
    if color := plain_color(without_routes(text[end:]), item):
        return color
    for piece in pieces:
        piece = without_routes(piece)
        if m := _COLOR_ALONE.fullmatch(piece):
            return " and ".join(COLORS[c] for c in m.group("c", "d") if c)
        if color := plain_color(re.split(r" (?:with|and it has|that has)\b", piece)[0], item):
            return color
    ones = {COLORS[m["c"]] for m in _COLOR_ONE.finditer(text)}
    return ones.pop() if len(ones) == 1 else ""
