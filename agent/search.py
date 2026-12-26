"""Two separate searches. Private inventory evidence never enters spoken replies."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

HERE = Path(__file__).resolve().parent
MODEL = HERE.parent / "model"
# Labels and paraphrases for the local semantic classifier. Some labels have no
# inventory record, so reporting an item does not imply it has been found.
TYPES = {
    "backpack": ["backpack", "school bag", "rucksack", "knapsack", "back pack", "daypack"],
    "headphones": ["headphones", "headset", "wireless earbuds", "airpods", "earphones"],
    "umbrella": ["umbrella", "parasol", "folding rain umbrella"],
    "keys": ["keys", "key ring", "keychain with house keys"],
    "phone": ["phone", "iphone", "cellphone", "smartphone"],
    "wallet": ["wallet", "card holder", "billfold"],
    "water bottle": ["water bottle", "flask", "thermos", "bottle"],
    "suitcase": ["suitcase", "rolling luggage", "carry on", "trolley bag"],
    "laptop": ["laptop", "macbook", "notebook computer"],
    "handbag": ["handbag", "purse", "tote bag", "shoulder bag"],
    "scarf": ["scarf", "woollen neck warmer"],
    "jacket": ["jacket", "coat", "hoodie"],
    "glasses": ["glasses", "sunglasses", "spectacles"],
    "book": ["book", "diary", "notebook"],
    "hat": ["hat", "baseball cap", "beanie"],
    "camera": ["camera", "digital SLR"],
    "watch": ["watch", "smartwatch", "wristwatch"],
}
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
NUMBERS = dict(
    zip(
        "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(),
        range(21),
    )
)
ROUTE = re.compile(
    r"\b(line|metro|train|bus|route|tram)\s*(?:number\s*|no\s*|#\s*)?(\d{1,3}|"
    + "|".join(NUMBERS)
    + r")\b"
)


def norm(text):
    return " ".join(
        re.sub(r"[^a-z0-9# ]", " ", text.lower().replace("’", "'").replace("'", "")).split()
    )


def route_in(text, bare=False):
    matches = list(ROUTE.finditer(text))
    if matches:
        kind, n = matches[-1].groups()
        kind = {"bus": "Bus", "route": "Bus", "tram": "Tram"}.get(kind, "Line")
        return f"{kind} {NUMBERS.get(n, n)}"
    if bare and (text in NUMBERS or re.fullmatch(r"\d{1,3}", text)):
        return f"Line {NUMBERS.get(text, text)}"
    return ""


def color_in(text):
    hits = re.findall(r"\b(" + "|".join(COLORS) + r")\b", text)
    return COLORS[hits[-1]] if hits else ""


@dataclass(frozen=True)
class Result:
    possible: int
    candidate: str | None = None


class Finder:
    def __init__(self):
        self.catalog = json.loads((HERE / "inventory.json").read_text(encoding="utf-8"))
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

    def item(self, phrase, allow_semantic=True):
        # Exact nouns are reliable even in long, disfluent ASR transcripts.
        hits = [
            (m.start(), -len(word), key)
            for key, word in self.labels
            if (m := re.search(r"\b" + word + r"\b", phrase))
        ]
        if hits:
            return min(hits)[-1]
        if re.search(r"\b(bag|pack)\b", phrase):
            return ""
        if not allow_semantic or not phrase:
            return ""
        scores = self.class_vectors @ self.embed([phrase])[0]
        index = int(np.argmax(scores))
        return self.labels[index][0] if scores[index] >= 0.51 else ""

    def find(self, item, color, route, clue=""):
        pool = [
            x
            for x in self.catalog
            if x["item"] == item and x["route"] == route and (not color or x["color"] == color)
        ]
        if not pool or not clue:
            return Result(len(pool))
        # Don't rank negations or an uninformative answer as positive evidence.
        clean = norm(clue)
        if len(clean.split()) < 2 or re.search(
            r"\b(no|not|never|without|isnt|wasnt|dont|doesnt|didnt|nothing)\b", clean
        ):
            return Result(len(pool))
        vec = self.embed([clue])[0]
        ranked = sorted(
            ((float(np.max(self.evidence[x["id"]] @ vec)), x["id"]) for x in pool), reverse=True
        )
        score, key = ranked[0]
        # Semantic proximity alone can overlook a contradictory color.
        mark = next(x for x in pool if x["id"] == key)
        described = color_in(clean)
        recorded = {color_in(norm(m)) for m in mark["marks"]} - {""}
        if described and recorded and described not in recorded:
            return Result(len(pool))
        clear = len(ranked) == 1 or score - ranked[1][0] >= 0.095
        # These gates nominate a lead for staff, never authenticate a caller.
        return Result(len(pool), key if clear and score >= 0.53 else None)
