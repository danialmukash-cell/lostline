"""Two separate searches. Private inventory evidence never enters spoken replies."""

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from .phrases import COLOR, colors_in, norm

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
shoe, boots, sneakers, socks, sweater, jumper, cardigan, blazer, shirt, dress, belt, tie, shawl, beret, blanket,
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
    r" (bag|case|charger|cable|cord|strap|stand|cover|sleeve|card|fob|box|opener|pouch|adapter)\b"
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
# "There was a guitar pin, but that was on my other bag."
GONE = re.compile(
    r"\b(?:used to|(?:fell|came|broke|wore|worn|fallen|peeled) off|(?:took|taken|cut|ripped|peeled) (?:\w+ ){0,4}off|"
    r"(?:my|the|an) other (?:bag|one|pack|case|phone|keys|suitcase|wallet|bottle|umbrella)|another (?:bag|one))\b"
)
REFERS_BACK = re.compile(r"(?:and |then )?(?:it|that|this|they|those|one)\b")


def claims(clue):
    """The parts of a clue that say what the item has. A denied mark is not evidence for it."""
    text = clue.lower().replace("’", "'").replace("'", "")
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
        if GONE.search(piece):
            if REFERS_BACK.match(piece):
                kept = kept[:-1]
            continue
        if NEGATION.search(piece):
            if len(piece.split()) <= 3:
                kept = []  # "a yellow ribbon, but not anymore"
            continue
        kept.append(piece)
    return kept


class Finder:
    MARK, FEATURE, GAP, GUESS = 0.45, 0.58, 0.095, 0.65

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
        # A tower that is not the Eiffel Tower, a mountain bike: close in words, not in kind.
        self.unlike = {
            x["id"]: re.compile(r"\b(?:" + "|".join(x["unlike"]) + r")\b") for x in self.catalog
        }
        self.find = lru_cache(maxsize=512)(self.find)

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
        """Like embed, for the short phrases that repeat from one candidate to the next."""
        return self.embed(list(dict.fromkeys(phrases)))

    def guess(self, phrase):
        """The category of an object that no label names exactly, or nothing."""
        if not phrase:
            return ""
        scores = self.class_vectors @ self.embed([phrase])[0]
        index = int(np.argmax(scores))
        return self.labels[index][0] if scores[index] >= self.GUESS else ""

    def compare(self, clue, record):
        """(what the clue claims, how close it is to a mark, whether it names the feature)."""
        kept = [
            words
            for part in claims(clue)
            if (words := " ".join(self.unlike[record["id"]].sub(" ", part).split()))
        ]
        text = " ".join(kept)
        words = text.split()
        if not words:
            return "", 0.0, 0.0
        # The whole clue, its parts, and windows of a long one: a mark mentioned at the
        # end of a long description must not be averaged away.
        chunks = [text, *(k for k in kept if len(k.split()) > 1)]
        chunks += [" ".join(words[i : i + 8]) for i in range(0, max(0, len(words) - 4), 4)]
        pieces = [" ".join(words[i : i + n]) for n in (1, 2) for i in range(len(words) - n + 1)]
        mark = float(np.max(self.vectors(chunks) @ self.evidence[record["id"]].T))
        feature = float(np.max(self.vectors(pieces) @ self.features[record["id"]].T))
        # One word is no sentence, so compare it with the feature alone.
        return text, feature if len(words) == 1 else mark, feature

    def find(self, item, color, route, clue=""):
        colors = color.split()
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
        if named and recorded and not named & recorded:
            return Result(len(pool), conflict=True)
        clear = len(ranked) == 1 or score - ranked[1][0] >= self.GAP
        # A shared place such as "on the zipper" is not enough: the clue has to name the
        # distinctive thing. This nominates a lead for staff, never authenticates a caller.
        sure = clear and score >= self.MARK and feature >= self.FEATURE
        return Result(len(pool), best["id"] if sure else None)
