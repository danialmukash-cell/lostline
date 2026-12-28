"""Two separate searches. Private inventory evidence never enters spoken replies."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from .phrases import COLOR, alike, colors_in, everyday, norm

HERE = Path(__file__).resolve().parent
MODEL = HERE.parent / "model"
# Labels and paraphrases for the local semantic classifier. Some labels have no
# inventory record, so reporting an item does not imply it has been found.
TYPES = {
    "backpack": [
        "backpack",
        "school bag",
        "rucksack",
        "knapsack",
        "back pack",
        "daypack",
    ],
    "headphones": [
        "headphones",
        "headset",
        "wireless earbuds",
        "earbuds",
        "airpods",
        "earphones",
    ],
    "umbrella": ["umbrella", "parasol", "folding rain umbrella"],
    "keys": ["keys", "key ring", "ring of keys", "keychain with house keys"],
    "phone": ["phone", "iphone", "cellphone", "cell phone", "smartphone", "mobile phone"],
    "wallet": ["wallet", "card holder", "billfold"],
    "water bottle": ["water bottle", "flask", "thermos", "bottle"],
    "suitcase": ["suitcase", "rolling luggage", "luggage", "carry on", "trolley bag"],
    "laptop": ["laptop", "macbook", "notebook computer"],
    "handbag": ["handbag", "hand bag", "purse", "tote bag", "tote", "shoulder bag"],
    "scarf": ["scarf", "woollen neck warmer"],
    "jacket": ["jacket", "coat", "hoodie"],
    "glasses": ["glasses", "sunglasses", "spectacles"],
    "book": ["book", "diary", "notebook"],
    "hat": ["hat", "baseball cap", "beanie"],
    "camera": ["camera", "digital SLR"],
    "watch": ["watch", "smartwatch", "wristwatch"],
}
# Common things that the desk has no category for. The caller's own word is kept,
# because the nearest category would be wrong: an earring is not a pair of earphones.
OTHER = """
tablet, ipad, kindle, charger, power bank, usb stick, memory stick, passport, id card, credit card, bank card,
bus pass, travel card, drivers license, driving licence, documents, papers, folder, binder, envelope, letter,
package, parcel, box, gloves, glove, mittens, ring, earrings, earring, necklace, bracelet, brooch, jewelry, shoes,
shoe, boots, sneakers, trainers, slippers, sandals, jeans, trousers, pants, skirt, socks, sweater, jumper, cardigan, blazer, shirt, dress, belt, tie, shawl, beret, blanket,
towel, toy, doll, teddy bear, stuffed animal, stroller, pram, car seat, wheelchair, walking stick, cane, crutches,
helmet, hearing aid, hearing aids, contact lenses, medicine, inhaler, lunch box, lunchbox, coffee cup, travel mug,
mug, cooler, violin, guitar, trumpet, flute, ukulele, skateboard, scooter, bicycle, bike, drone, speaker,
calculator, lipstick, makeup, perfume, microphone, keyboard, mouse, tripod, briefcase, satchel, holdall, hatbox,
pen, pencil case, magazine, newspaper, sketchbook, planner, bookmark, painting, money, cash, fitbit, gopro,
chromebook, game console, nintendo switch, remote control, tennis racket, football, yoga mat, skis, tent, flowers,
cake, groceries, vape, lighter, cigarettes, dog, cat
"""
# Exact words that would mislead the classifier: "brooch" is spelled like "brolly".
EXACT = {
    "bookbag": "backpack",
    "book bag": "backpack",
    "headphone": "headphones",
    "head phones": "headphones",
    "ear phones": "headphones",
    "ear buds": "headphones",
    "suit case": "suitcase",
    "lap top": "laptop",
    "raincoat": "jacket",
    "brolly": "umbrella",
    "key": "keys",
    "mobile": "phone",
    "coin purse": "wallet",
}


NOUNS = {word.lower(): kind for kind, words in TYPES.items() for word in words}
NOUNS |= {word: word for word in " ".join(OTHER.split()).split(", ")} | EXACT
NOUN_WORDS = "(?:" + "|".join(sorted(map(re.escape, NOUNS), key=len, reverse=True)) + ")"
NOUN = re.compile(rf"\b{NOUN_WORDS}\b")
# "Laptop bag" is a bag and "phone charger" is a charger.
PART = re.compile(
    r" (bag|case|charger|cable|cord|strap|stand|cover|sleeve|card|fob|box|opener|pouch|adapter|leash|lead|collar|bow|"
    r"carrier|lens|tripod|lock(?! screen)|mouthpiece|helmet|pump)\b"
)
OTHER_BOTTLE = re.compile(r"\b(wine|baby|perfume|milk|beer|pill|medicine) $")
VERB = re.compile(r"\b(?:can|could|to|let me|let|please|would|will|ill|you|i) $|^$")
OBJECT = re.compile(r" (?:me|us|you|a|an|the|out)\b")
VAGUE = set(
    "my a an the this that our his her their big small large little new old leather nice plain same just heavy "
    "empty full whole lost missing left forgot and of in on with or is was it its other one i some kind".split()
)
BAG = re.compile(r"\b(?:(\w+) )?(bag|pack)s?\b")


@dataclass(frozen=True)
class Result:
    possible: int
    candidate: str | None = None
    conflict: bool = False


def nouns_in(text):
    """Known objects in the sentence as (start, end, item), in order."""
    found, matches = [], list(NOUN.finditer(text))
    for i, m in enumerate(matches):
        start, end, word = m.start(), m.end(), m[0]
        if NOUNS[word] not in TYPES and i + 1 < len(matches) and matches[i + 1].start() == end + 1:
            continue  # "My cat backpack" is a backpack
        before, after = text[:start], text[end:]
        if word in ("book", "phone", "watch") and VERB.search(before) and OBJECT.match(after):
            continue  # "Can you phone me", "let me watch the kids"
        kind = NOUNS[word]
        if part := PART.match(after):
            end += part.end()
            kind = text[start:end]
        elif word == "bottle" and (other := OTHER_BOTTLE.search(before)):
            start = other.start(1)
            kind = text[start:end]
        found.append((start, end, kind))
    return found


def bag_in(text):
    """None, "" for an unspecific bag, or the caller's words for one of their own kind."""
    m = BAG.search(text)
    if not m:
        return None
    word = m[1] or ""
    vague = not word or word in VAGUE or re.fullmatch(COLOR, word)
    return "" if vague else f"{word} {m[2]}"


# --- clues -----------------------------------------------------------------------------

HEDGE = re.compile(
    r"^(?:well )?(?:(?:i dont know|im not sure|i am not sure|not sure|i dont remember(?: much)?|not much|no idea|nothing (?:special|much))"
    r"(?: if (?:this|that|it) (?:helps|matters|is useful|counts))?(?: really| exactly)?)"
)
AFTER_HEDGE = re.compile(r"^ ?(?:$|(?:maybe|perhaps|just|only|except|i think|probably)\b ?)")
NEGATION = re.compile(
    r"\b(?:no|not|never|without|isnt|wasnt|dont|doesnt|didnt|arent|nothing|none|hasnt|havent)\b"
)
# "There was a guitar pin, but that was on my other bag." The thing that was lost may be gone,
# so "my bag is gone, it has a guitar pin" is no denial.
_OFF = "off|away|out"
_THINGS = r"(?:bag|one|pack|backpack|rucksack|case|phone|keys|suitcase|wallet|(?:water )?bottle|umbrella|headphones)"
# "It fell off the seat", "it fell out of my pocket": the whole thing did.
_FROM_PLACE = r" (?:of )?(?:the|my|a) (?:\w+ )?(?:seat|lap|bench|shelf|rack|table|pocket|bag|hand|bus|train|tram)\b"
GONE = re.compile(
    rf"\b(?:used to|(?:fell|fallen|came|come|broke|broken|wore|worn|peeled|rubbed|snapped|torn|tore|washed|faded) (?:{_OFF})(?!{_FROM_PLACE})|"
    rf"(?:took|taken|cut|ripped|peeled|tore|pulled) (?:\w+ ){{0,4}}off|(?:removed|threw away|lost) (?:it|that|them|the)|"
    rf"(?:(?:my|the|an) other|another|a different) {_THINGS}|my old one|got lost|(?:was|were|got|been) stolen|threw (?:\w+ ){{1,4}}away|had to take (?:\w+ ){{1,4}}off)\b|"
    # "The dinosaur's gone", but not "it's gone"
    r"\b(?!(?:its|is|was|has)\b)\w+s gone\b|"
    r"(?<!bag )(?<!backpack )(?<!phone )(?<!wallet )(?<!umbrella )(?<!suitcase )(?<!keys )(?<!headphones )(?<!bottle )"
    r"\b(?:is|are|was|were|went|has|been) (?:(?:now|all|been|just) )?(?:gone|missing|removed|lost)\b"
)
# Marks are recorded on the outside. What is inside or on a screen is something else.
ELSEWHERE = re.compile(
    r"\b(?:lock ?screen|home screen|screen ?saver|wallpaper|background (?:picture|photo|image))\b|"
    r"(?<!the )\binside\b(?! (?:flap|corner|cover))"
)
REFERS_BACK = re.compile(
    r"(?:and |then )?(?:its?|theyre|that|this|they|those|one(?! of\b| \w+ (?:is|are|was|were)\b)|i \w+ (?:it|them|that))\b"
)
# "There is no dinosaur", "it's not a dinosaur": the thing that follows is not there.
_A = r"(?: (?:an?|any|the|that|my)\b)?"
_LOOKS = rf"(?:{COLOR}|big|small|large|little|tiny|new|old|very|real|good|great|nice|bad|cheap|expensive|special)"
NOT_THERE = re.compile(
    rf"\b(?:(?<!\bi )(?<!\bwe )(?<!\byou )(?:doesnt|didnt|does not|did not|dont|do not|hasnt|havent|has not|have not|"
    rf"never|no longer)(?: (?!(?:i|it|we|you|they) )\w+)? (?:have|has|had|got)\b{_A}|"
    rf"no longer(?! (?:there|on|in|attached|have|has|had|got)\b){_A}|no(?! longer\b)|without(?! (?:the|my|that)\b){_A}|"
    rf"there (?:isnt|wasnt|arent|werent|is not|was not|are not|was never|never was)\b{_A}|"
    rf"(?:isnt|wasnt|arent|werent|not) (?:really |actually )?(?:shaped )?(?:like )?(?:an?|any|the)(?! {_LOOKS}\b)|"
    r"(?:dont|do not|didnt) (?:think|believe) (?:that )?(?:theres|there (?:is|was|are|were)|"
    rf"(?:its|it|they|this|that|(?:the|my|this|that|these|those) (?:\w+ )?\w+) (?:even |ever |still |actually |really )?(?:has|had|have|got))\b{_A}|"
    r"(?:(?<!\bi )(?<!dont )(?<!not )(?<!never )(?<!wont )(?<!cant )(?<!didnt )(?<!wouldnt )(?:forget|ignore)|"
    r"(?<!not )(?<!never )(?:wrong|mistaken|confused) about|(?:mistake|mixed up) (?:about|with)) (?:the|that|an?))\b"
)
# "No name just a dinosaur", "no writing on the dinosaur", "no wait the dinosaur is there": only
# the words up to here belong to the no. Speech recognition may leave out the comma.
THING_ENDS = re.compile(
    r"\b(?:the|(?<!\bof )(?<!\bwith )an?|its?|i|im|ive|id|ill|my|she|he|we|you|they|theyre|your|his|her|their|this|that|thats|"
    r"there|theres|these|those|is|are|was|were|has|have|had|on|in|at|to|for|from|next|near|beside|besides|about|around|"
    r"under|above|behind|because|since|so|and|if|when|who|which|just|only|other|another|more|better|than|one|dont)\b"
)
# "The dinosaur isn't there", "the dinosaur was a mistake": the thing that stands before is not there.
WAS_NOT = re.compile(
    r"\b(?:(?:isnt|wasnt|arent|werent|not|never|no longer) (?:\w+ )?(?:there|attached(?! (?:very|too|well|with|to (?!(?:it|them|this|that)\b))\b)|"
    rf"on (?:it|this|that|them|these|those|there|here|(?:the|my) {_THINGS}))|(?:was|is) (?:a mistake|wrong))\b"
)
IS_GONE = re.compile(
    r"(?:is|are|was|were|went|has|been) (?:\w+ )?(?:gone|missing|removed|lost)\b(?! (?:the|its|my|an?)\b)"
)
NOT_MINE = re.compile(rf"\bon my \w+s {_THINGS}\b")  # "It's on my wife's backpack"
# "The tag next to the dinosaur", "the edge of the ribbon", "the backpack with the dinosaur".
BESIDE = re.compile(
    r"\b(?:next to|near|beside|behind|above|below|under|around|on|(?<!sticker )(?<!picture )(?<!image )(?<!patch )(?<!stamp )(?<!decal )of|(?<!took )(?<!taken )(?<!cut )off) "
    rf"(?:the|my|its?|that|this|them)\b.*|\b(?:{_THINGS}|it) (?:with|(?:that|which) (?:has|had))\b.*"
)
# "The dinosaur's tail fell off" leaves the dinosaur.
PIECE_OF = re.compile(
    r"\b(?:legs?|arms?|tail|eyes?|ears?|foot|feet|nose|wings?|part|piece|bit|half|corner|name|colou?r|paint)\b"
)
# "It never came off", "it almost fell off", "nobody took it off", "I used to love it".
STAYS = re.compile(
    r"\b(?:never|not|hasnt|havent|hadnt|didnt|doesnt|dont|wont|cant|almost|nearly|(?<!had )(?<!decided )to(?! fall off so i took)|might|may|could|nobody|no one)"
    r"(?: \w+)? (?:come|came|fall|fell|fallen|take|took|taken|break|broke|broken|lose|lost|removed?|gone|missing)\b|"
    r"\bused to (?!(?:be|have)\b)|\bworn out\b"
)
# A fear, a condition or a thing that was repaired takes nothing back. "I'm afraid" is mere politeness.
FEARED = re.compile(
    r"\b(?:hope|hoping|hopefully|worried(?! because)|worry|scared|(?:if|in case)(?! (?:it|this|that) (?:helps|matters))|"
    r"unless|make sure|careful|wish)\b|"
    rf"^(?:(?:and|but|so) )?(?:my|the) other {_THINGS} (?:has|had|doesnt|never)\b"
)
PUT_BACK = re.compile(
    r"\b(?<!never )(?<!didnt )(?<!couldnt )(?<!not )(?<!cant )(?:put|glued|sewed|sewn|stuck|clipped|tied|taped|pinned) (?:it|them|that|the \w+) back\b"
)
NEXT_CLAUSE = re.compile(
    r"\bso (?=(?:i|we|my|now|its?)\b(?! not\b| (?:just )?(?:had|took|removed|cut|peeled)\b))|\band (?=(?:it|its|theres|there|has|the|an?|on|one)\b)"
)


_ONE_SIDE = re.compile(
    r"\b(left|right)(?: \w+)? (?:one|side|ear|earcup|cup|half|strap|handle|wheel)\b"
)


# "There is no sticker anymore", "I took that sticker off", but not "no rose sticker".
_CARRIER = re.compile(
    r"\b(?:stickers?|keychains?|keyrings?|pins?|badges?|patch|ribbons?|tape|charms?)\b"
)
_ONLY_CARRIER = re.compile(
    rf" ?(?:(?:actually|i|we|he|she|they|it|has|have|had|took|taken|peeled|removed|lost|the|that|this|a|any|my) )*{_CARRIER.pattern}"
    r"(?: (?:is|was|has|fell|came|come|off|away|out|gone|anymore|any ?more|now|on|it|them|sorry|there|at all|myself))* ?"
)


def everything_said(clue):
    """The words of a clue, with a comma where "not a dog a fox" lacks one."""
    text = clue.lower().replace("’", "'").replace("'", "")
    text = re.sub(
        r"\b(not (?:an?|the) \w+) (?=(?:its |it is |it was )?(?:an?|the) )", r"\1, ", text
    )
    text = re.sub(r"(?<=\w) (?=not an? \w+$)", ", ", text)
    return re.sub(
        r"^((?:no|sorry|oh|well|actually|wait) )+(?=(?:its |it is |it was )?an? )", "", text
    )


# "There was a dinosaur on it but somebody stole it", "... but it broke".
_THEN_GONE = re.compile(
    r"\b(?:theres|there (?:was|were|is)|(?:it|they) (?:had|has|have))\b[^.;!?]*?\b(?:but|until|till)\b[^.;!?]*?"
    r"\b(?:(?:stole|lost|broke|gave|sold|threw|took|removed|cut|ripped|swapped) (?:it|them|that)|"
    r"(?:it|they|that) broke|(?:got|was|were|been) (?:stolen|lost|broken|removed))\b[^,.;!?]*"
)


def claims(clue):
    """The parts of a clue that say what the item has. A denied mark is not evidence for it."""
    text = _THEN_GONE.sub(" ", everything_said(clue))
    kept = []
    for piece in re.split(r"[,.;:!?]+|\b(?:but|except|although|though|however)\b", text):
        piece = norm(piece)
        if hedge := HEDGE.match(piece):
            rest = piece[hedge.end() :]
            # "I'm not sure it has a dinosaur" is a doubt about the mark itself.
            if " if " in f" {hedge[0]} " or AFTER_HEDGE.match(rest):
                piece = AFTER_HEDGE.sub("", rest).strip()
        if not piece:
            continue
        doubtful = any(p.search(piece) for p in (GONE, NEGATION, ELSEWHERE))
        # "A guitar pin on it and my laptop inside"
        cut = re.compile(r"\band\b") if ELSEWHERE.search(piece) else NEXT_CLAUSE
        for part in cut.split(piece) if doubtful else [piece]:
            part = part.strip()
            if GONE.search(part):
                if REFERS_BACK.match(part):
                    kept = kept[:-1]
            elif NEGATION.search(part):
                if len(part.split()) <= 3 and not re.fullmatch(r"not (?:an?|the) \w+", part):
                    kept = []  # "a yellow ribbon, but not anymore"
            elif part and not ELSEWHERE.search(part):
                kept.append(part)
    return kept


def denied(clue):
    """The words of a clue for what the item does not have, or has no longer."""
    text = everything_said(clue)
    if PUT_BACK.search(text):
        return
    for piece in re.split(r"[,.;:!?]+|\b(?:but|except|although|though|however)\b", text):
        for part in NEXT_CLAUSE.split(norm(piece)):
            if FEARED.search(part):
                continue
            things = [THING_ENDS.split(part[m.end() :])[0] for m in NOT_THERE.finditer(part)]
            if m := WAS_NOT.search(part):
                things.append(BESIDE.sub("", part[: m.start()]))
            elif STAYS.search(part) or PIECE_OF.search(BESIDE.sub("", part)):
                pass  # "the dinosaur has lost one eye"
            elif m := GONE.search(part) or NOT_MINE.search(part):
                # "It was gone, it has a dinosaur": what follows is not gone.
                ends = IS_GONE.match(part, m.start())
                things.append(BESIDE.sub("", part[: m.start()] if ends else part))
            yield from (thing for thing in things if not PIECE_OF.search(thing))


# Things that people hang, pin and print on what they carry. A word of a clue that is closer to
# one of these than to the recorded feature names something else: a swan is no duck.
MOTIFS = """
cat, dog, wolf, bear, teddy bear, lion, tiger, panda, monkey, elephant, horse, unicorn, cow, pig, sheep, rabbit,
squirrel, raccoon, mouse, deer, crocodile, lizard, dragon, snake, turtle, frog, fish, shark, whale, dolphin, octopus,
bird, swan, goose, chicken, parrot, eagle, owl, penguin, flamingo, butterfly, bee, spider,
rose, tulip, sunflower, poppy, lily, orchid, lavender, cherry blossom, cactus, leaf, palm tree, tree, mushroom,
sun, star, planet, rocket, cloud, rainbow, lightning, snowflake, volcano, beach wave, island, forest, city skyline,
castle, bridge, Big Ben, Statue of Liberty, pyramid, windmill, TV tower, London bus, French flag, flag, map, globe,
anchor, compass, heart, skull, crown, key, bell, diamond, cross, peace sign, smiley face, football, basketball,
violin, piano, drum, saxophone, trumpet, microphone, music notes, headphones, cassette, camera, bicycle, car,
airplane, train, boat, robot, superhero, princess, clown, ghost, pumpkin, Christmas tree, pizza, coffee cup, burger,
ice cream, apple, banana, lemon, avocado, cherry, book, pencil, paintbrush, luggage tag, name tag, padlock,
carabiner, whistle, scarf, bandana, rope, sock, sticker, beret, croissant, Louvre, zipper, strap, scratch, dent, paint stain, ink stain, crack, initials, logo, barcode, price tag
"""
# These words cannot name a thing.
STOP = set(
    "a an the and or of on in at to with it its is was are were has had have there theres this that my your i im so like "
    "some one from by for as be got just very really kind sort thing bit little small big".split()
)


class Finder:
    MARK, FEATURE, GAP, GUESS, SAME = 0.45, 0.58, 0.095, 0.65, 0.8

    def __init__(self):
        self.catalog = json.loads((HERE / "inventory.json").read_text(encoding="utf-8"))
        self.routes = {x["route"] for x in self.catalog}
        opt = ort.SessionOptions()
        opt.intra_op_num_threads = 2
        opt.inter_op_num_threads = 1
        self.encoder = ort.InferenceSession(
            str(MODEL / "model_quint8_avx2.onnx"), opt, providers=["CPUExecutionProvider"]
        )
        self.tokenizer = Tokenizer.from_file(str(MODEL / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=96)
        self.tokenizer.enable_padding()
        self.labels = [(key, word) for key, examples in TYPES.items() for word in examples]
        self.class_vectors = self.embed([word for _, word in self.labels])
        self.evidence = {x["id"]: self.embed(x["marks"]) for x in self.catalog}
        self.features = {x["id"]: self.embed(x["feature"]) for x in self.catalog}
        others = self.embed(" ".join(MOTIFS.split()).split(", "))
        # A near-synonym of the feature itself is no other thing.
        self.others = {
            key: others[np.max(others @ vec.T, axis=1) < self.SAME]
            for key, vec in self.features.items()
        }
        # A tower that is not the Eiffel Tower, a mountain bike: close in words, not in kind.
        self.unlike = {
            x["id"]: re.compile(r"\b(?:" + "|".join(x["unlike"]) + r")\b") for x in self.catalog
        }
        self.known = {}  # phrase: vector, for clues that are matched again after a correction

    def embed(self, phrases):
        tokens = self.tokenizer.encode_batch(phrases)
        mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
        hidden = self.encoder.run(
            None,
            {
                "input_ids": np.array([t.ids for t in tokens], dtype=np.int64),
                "attention_mask": mask,
                "token_type_ids": np.zeros_like(mask),
            },
        )[0]
        vec = (hidden * mask[:, :, None].astype(np.float32)).sum(axis=1)
        return vec / np.maximum(np.linalg.norm(vec, axis=1, keepdims=True), 1e-9)

    def vectors(self, phrases):
        """Like embed, but each phrase is computed once. Short ones are not padded to long ones."""
        known = self.known if len(self.known) < 4000 else {}
        missing = sorted({p for p in phrases if p not in known}, key=len)
        for i in range(0, len(missing), 32):
            batch = missing[i : i + 32]
            known.update(zip(batch, self.embed(batch)))
        self.known = known
        return np.array([known[p] for p in phrases])

    def guess(self, phrase):
        """The category of an object that no label names exactly, or nothing."""
        if not phrase:
            return ""
        scores = self.class_vectors @ self.embed([phrase])[0]
        index = int(np.argmax(scores))
        return self.labels[index][0] if scores[index] >= self.GUESS else ""

    def compare(self, clue, record):
        """(what the clue claims, how close it is to a mark, whether it names the feature)."""
        own = "|".join(alike({record["color"]}))
        # "It's white and there's a mountain": white is the bottle, not the mountain.
        itself = re.compile(rf"\b(?:its|it is|it was|theyre|they are) (?:{own})\b(?= and\b|$)")
        kept = [
            words
            for part in claims(clue)
            if (words := itself.sub(" ", self.unlike[record["id"]].sub(" ", everyday(part))))
            and (words := " ".join(words.split()))
        ]
        text = " ".join(kept)
        words = text.split()
        if not words:
            return "", 0.0, 0.0
        feature = self.names(words, record)
        # The whole clue, its parts, and windows of a long one: a mark mentioned at the
        # end of a long description must not be averaged away.
        chunks = [text, *(k for k in kept if len(k.split()) > 1)]
        chunks += [" ".join(words[i : i + 8]) for i in range(0, max(0, len(words) - 4), 4)]
        mark = float(np.max(self.vectors(chunks) @ self.evidence[record["id"]].T))
        # One word is no sentence, so compare it with the feature alone.
        return text, feature if len(set(words) - STOP) == 1 else mark, feature

    def record(self, code):
        return next(x for x in self.catalog if x["id"] == code)

    def names(self, words, record):
        """How closely a word or a pair of words names the distinctive feature of the record."""
        pieces = [
            " ".join(pair)
            for n in (1, 2)
            for i in range(len(words) - n + 1)
            if not STOP.issuperset(pair := words[i : i + n])
        ] or [" ".join(words)]
        named = self.vectors(pieces)
        near = np.max(named @ self.features[record["id"]].T, axis=1)
        other = np.max(named @ self.others[record["id"]].T, axis=1)
        return float(np.max(np.where(near > other, near, 0)))

    def motif(self, text):
        """Whether these few words name the feature of any record: "dinosaur", "guitar pin"."""
        return any(self.mentions(text, x["id"]) for x in self.catalog)

    def mentions(self, text, code):
        """Whether these words name the feature of a record, in whatever sense."""
        return self.names(everyday(norm(text)).split(), self.record(code)) >= self.FEATURE

    def takes_back(self, clue, code):
        """Whether these words deny the feature of a record that an earlier clue has named."""
        record = self.record(code)
        # "There is no tape on the right side" says nothing about the left one.
        side = _ONE_SIDE.search(norm(clue))
        if side and side[1] not in norm(" ".join(record["marks"])).split():
            return False
        marks = norm(" ".join(record["marks"]))
        # "It's not a sticker, the daisy is printed on"
        if not self.mentions(clue, code) and any(
            _ONLY_CARRIER.fullmatch(x) and _CARRIER.search(x)[0].rstrip("s") in marks
            for x in denied(clue)
        ):
            return True
        return any(
            self.names(words, record) >= self.FEATURE
            for part in denied(clue)
            if (words := self.unlike[code].sub(" ", everyday(part)).split())
        )

    def find(self, item, color, route, clue=""):
        colors = alike(color.split())
        pool = [
            x
            for x in self.catalog
            if x["item"] == item and x["route"] == route and (not colors or x["color"] in colors)
        ]
        if not pool or not clue:
            return Result(len(pool))
        ranked = []
        for x in pool:
            text, mark, feature = self.compare(clue, x)
            if text:
                ranked.append((mark, feature, x, text))
        if not ranked:
            return Result(len(pool))
        ranked.sort(key=lambda r: r[0], reverse=True)
        score, feature, best, text = ranked[0]
        # Semantic proximity alone can overlook a contradictory color. The color of the
        # item itself ("hanging from my orange bag") says nothing about the mark.
        own = "|".join(colors or [best["color"]])
        body = rf"(?:bag|pack|one|{re.escape(item)}|case)"
        described = re.sub(
            rf"\b(?:{own})(?: \w+)? {body}\b|\b{body} (?:is|was|itself is) (?:{own})\b", " ", text
        )
        named = set(colors_in(described))
        recorded = {c for m in best["marks"] for c in colors_in(norm(m))}
        if named and recorded and not alike(named, mark=True) & recorded:
            return Result(len(pool), conflict=feature >= self.FEATURE)
        clear = len(ranked) == 1 or score - ranked[1][0] >= self.GAP
        # A shared place such as "on the zipper" is not enough: the clue has to name the
        # distinctive thing. This nominates a lead for staff, never authenticates a caller.
        sure = clear and score >= self.MARK and feature >= self.FEATURE
        return Result(len(pool), best["id"] if sure else None)
