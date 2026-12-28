"""How well a caller's own words find the right item.

clues.json holds 373 true clues and 377 clues about something else, from three sets without the
repeats. Their authors saw only the inventory. On the first run the matcher found 148 of 150, 111 of 120 and 117 of 120
owners, and gave a lead to 10 of 150, 9 of 120 and 3 of 120 others. The rules were improved with
these sets afterwards, so the rates below guard against a step back and do not predict new callers."""

import json
import unittest
from pathlib import Path

from support import FINDER

CLUES = json.loads((Path(__file__).parent / "clues.json").read_text(encoding="utf-8"))
ITEMS = {x["id"]: x for x in FINDER.catalog}


def lead(code, clue):
    item = ITEMS[code]
    return FINDER.find(item["item"], item["color"], item["route"], clue).candidate


class Rates(unittest.TestCase):
    def test_owners_are_matched_and_never_with_a_wrong_item(self):
        found = [(code, lead(code, clue)) for code, x in CLUES.items() for clue in x["true"]]
        self.assertEqual([pair for pair in found if pair[1] not in (pair[0], None)], [])
        self.assertGreaterEqual(sum(a == b for a, b in found), 363)

    def test_other_descriptions_rarely_give_a_lead(self):
        wrong = [clue for code, x in CLUES.items() for clue in x["other"] if lead(code, clue)]
        self.assertLessEqual(len(wrong), 2, wrong)


class Marks(unittest.TestCase):
    def test_a_mark_that_is_gone_is_not_evidence(self):
        for code, clue in [
            ("B-036", "There was a guitar pin but that was on my other bag."),
            ("B-024", "The dinosaur keychain is on my other bag."),
            ("B-024", "There used to be a dinosaur on it but it fell off."),
            ("B-036", "I took the guitar pin off last month."),
            ("H-011", "I took the red tape off"),
            ("S-132", "The yellow ribbon fell off a year ago"),
            ("W-031", "a fox used to be there but it wore off"),
        ]:
            with self.subTest(clue):
                self.assertIsNone(lead(code, clue))
        self.assertEqual(lead("B-024", "One wheel fell off, and it has a green dinosaur."), "B-024")

    def test_the_word_of_a_mark_inside_another_name(self):
        for code, clue in [
            ("K-008", "a Leaning Tower of Pisa souvenir"),
            ("K-008", "There's a Tower Bridge souvenir on it."),
            ("K-008", "a CN Tower keychain"),
            ("K-008", "a Tokyo Tower keyring"),
            ("T-071", "It has a Mountain Dew sticker on it."),
            ("T-071", "a mountain bike sticker"),
            ("P-012", "There's a Daisy Duck sticker on the case."),
            ("P-012", "My name Daisy is written on the case."),
            ("B-087", "a Sailor Moon patch"),
            ("B-087", "a crescent wrench patch"),
            ("S-132", "a yellow bow tie sticker"),
            ("U-053", "It has little ducks printed on the fabric."),
            ("U-053", "a pattern of yellow ducks on it"),
        ]:
            with self.subTest(clue):
                self.assertIsNone(lead(code, clue))

    def test_other_words_for_a_mark(self):
        for code, clue in [
            ("U-053", "wooden handle that looks like a mallard"),
            ("U-053", "a drake's head on the handle"),
            ("T-071", "The sticker shows some peaks, purple ones."),
            ("K-008", "that famous tower in Paris"),
        ]:
            with self.subTest(clue):
                self.assertEqual(lead(code, clue), code)


if __name__ == "__main__":
    unittest.main()
