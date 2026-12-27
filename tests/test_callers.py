"""The second round: mistakes that new test callers and a reviewer found after the first fixes."""

import time

from support import BAG, DINO, FINDER, QUESTION, Conversation

from agent import phrases as say


class MarkColors(Conversation):
    def test_the_color_of_a_mark_is_not_the_color_of_the_item(self):
        for first, clue, label, lead in [
            (
                "red suitcase on Bus 7",
                "there's a ribbon on the handle, it's yellow",
                "red",
                "S-132",
            ),
            ("red suitcase on Bus 7", "a ribbon, yellow", "red", "S-132"),
            (
                "red suitcase on Bus 7",
                "There's a ribbon on the handle. It's yellow.",
                "red",
                "S-132",
            ),
            (
                "black backpack on Line 1",
                "there's a moon on the front, it's white",
                "black",
                "B-087",
            ),
            (
                "black headphones on Bus 12",
                "there's tape on the left ear, it's red",
                "black",
                "H-011",
            ),
            (
                "black headphones on Bus 12",
                "I wrapped tape round the left ear because it cracked, it's red",
                "black",
                "H-011",
            ),
            (
                "black headphones on Bus 12",
                "a strip of electrical tape, red, on the ear cup",
                "black",
                "H-011",
            ),
            ("black phone on Line 3", "there's a flower on the case, it's white", "black", "P-012"),
            ("silver keys on Line 3", "there's a little tower on it, it's gold", "silver", None),
        ]:
            with self.subTest(clue):
                call = self.talk(f"I lost my {first}.", clue)
                self.assertEqual(call.color, label)
                self.assertEqual(call.notes, clue)
                if lead:
                    self.assertEqual(call.lead, lead)

    def test_a_plain_color_still_corrects_the_item(self):
        for phrase in ["No, it's blue.", "Actually, it's a blue one.", "It's blue, not orange."]:
            with self.subTest(phrase):
                self.assertEqual(self.talk(BAG, phrase).label, "blue backpack")

    def test_contents_are_not_a_correction(self):
        for first, line, item in [
            ("my jacket on Line 3", "There were things in the pocket, my keys, a wallet", "jacket"),
            (
                "my handbag on Line 1",
                "Inside there is a phone, a red wallet, some makeup",
                "handbag",
            ),
            ("a birthday cake on Line 3", "It's in a white box", "cake"),
            ("my laptop on Line 1", "it was in a blue backpack", "laptop"),
        ]:
            with self.subTest(line):
                call = self.talk(f"I lost {first}.", line)
                self.assertEqual((call.item, call.color), (item, ""))
                self.assertEqual(call.notes, line)
                self.assertIn(QUESTION, call.replies[-1])

    def test_contents_at_the_route_question(self):
        call = self.talk("I lost my jacket.", "It had my keys in the pocket, a wallet, and a pen")
        self.assertEqual((call.item, call.waiting), ("jacket", []))
        self.assertIn("keys in the pocket", call.notes)

    def test_a_second_noun_in_a_description_is_not_a_second_item(self):
        call = self.talk(
            "My daughter left her doll on Bus 21", "it has yellow hair and a red dress"
        )
        self.assertEqual((call.item, call.waiting), ("doll", []))
        self.assertEqual(call.notes, "it has yellow hair and a red dress")

    def test_a_bag_of_another_kind_keeps_its_color(self):
        call = self.talk("I lost my black handbag on Line 2", "sorry I meant suitcase")
        self.assertEqual(call.label, "black suitcase")


class Descriptions(Conversation):
    def test_an_answer_to_the_invitation_is_never_dropped(self):
        for item, line, label in [
            ("wallet", "it's black leather", "black wallet"),
            ("scarf", "it's a red wool scarf", "red scarf"),
            ("umbrella", "small black one", "black umbrella"),
            ("gloves", "they were black, I think", "black gloves"),
            ("phone", "black Samsung", "black phone"),
            ("headphones", "black sony ones", "black headphones"),
            ("glasses", "They're in a black case.", "glasses"),
            ("coat", "beige", "beige jacket"),
            ("suitcase", "yellow ribbon", "suitcase"),
            ("hat", "wool, with a bobble", "hat"),
        ]:
            with self.subTest(line):
                call = self.talk(f"I left my {item} on Bus 6.", line)
                self.assertEqual(call.label, label)
                self.assertIn(QUESTION, call.replies[-1])
                call.turn("yes")
                row = self.rows(call)[0]
                said = f"{row[0]} {row[2]}".lower()
                for word in say.norm(line).split():
                    if word not in "its a they were i think ones one theyre in".split():
                        self.assertIn(word, say.norm(said))

    def test_other_colors(self):
        for lines, label in [
            (["my red suitcase on Bus 8", "sorry, it's burgundy, not red"], "burgundy suitcase"),
            (["my blue coat on Line 2", "no wait, it was turquoise"], "turquoise jacket"),
            (["my beige hat on Line 2"], "beige hat"),
            (["my red suitcase on Bus 8", "it's not red"], "suitcase"),
        ]:
            with self.subTest(lines):
                self.assertEqual(self.talk("I left " + lines[0], *lines[1:]).label, label)
        call = self.talk(
            "I left my red suitcase on Line 3",
            "it has a yellow ribbon on the handle",
            "no, the suitcase is burgundy",
        )
        self.assertEqual(call.label, "burgundy suitcase")

    def test_a_close_color_still_finds_the_item(self):
        call = self.talk("I left my navy umbrella on Line 1.", "the handle is a duck")
        self.assertEqual(call.lead, "U-053")
        call = self.talk("I left my burgundy suitcase on Bus 7.", "a yellow ribbon on the handle")
        self.assertEqual(call.lead, "S-132")

    def test_no_marks_at_all(self):
        for line in ["no stickers, just white", "no marks or anything", "nothing, just white"]:
            with self.subTest(line):
                call = self.talk("I lost my white water bottle on Bus 12.", line)
                self.assertIn(QUESTION, call.replies[-1])
                self.assertIsNone(call.lead)

    def test_a_yes_after_a_failed_detail_moves_on(self):
        call = self.talk(BAG, "it has a cracked buckle", "yes yes please")
        self.assertIn(QUESTION, call.replies[-1])


class LostThing(Conversation):
    def test_the_thing_that_is_gone_is_the_item(self):
        for line, item in [
            (
                "this morning we took Line 3 and I had my coffee and my phone and when I got off "
                "I realized I don't have my wallet anymore",
                "wallet",
            ),
            ("I was reading my book on Line 1 and when I got home my keys were gone", "keys"),
            (
                "We were on bus 15 with the stroller and at home I realized I don't have my phone",
                "phone",
            ),
            ("I took my umbrella on Line 2 and now my gloves are gone", "gloves"),
            (
                "I was on Line 1 reading my newspaper and I think my glasses fell on the floor",
                "glasses",
            ),
            ("I sat on bus 12 with my backpack and my wallet must have fallen out", "wallet"),
            ("My wallet is missing, I had it in my backpack on Line 2", "wallet"),
        ]:
            with self.subTest(line):
                call = self.talk(line)
                self.assertEqual((call.item, call.waiting), (item, []))

    def test_a_question_with_the_facts_in_it(self):
        call = self.talk("Hello did anyone find a wallet on bus 6")
        self.assertEqual((call.item, call.route), ("wallet", "Bus 6"))
        self.assertIn("can’t say what the desk holds", call.replies[-1])
        call.turn("it's brown with a photo of my dog")
        self.assertEqual(call.label, "brown wallet")
        self.assertIn("photo of my dog", call.notes)
        call = self.talk("Hi, did anyone find a brown wallet on Line 3?")
        self.assertEqual((call.label, call.route), ("brown wallet", "Line 3"))

    def test_a_photo_is_not_the_item(self):
        call = self.talk("it's brown with a photo of my dog")
        self.assertNotEqual(call.item, "dog")


class Owners(Conversation):
    def test_owners_are_not_taken_for_finders(self):
        for line, label, route in [
            (
                "Hi, did anybody turn in a brown wallet? I lost it on Line 3",
                "brown wallet",
                "Line 3",
            ),
            (
                "Good morning, did someone hand in a set of keys? I dropped them on bus 14 yesterday.",
                "keys",
                "Bus 14",
            ),
            ("Hi, I lost a wallet yesterday, maybe someone would turn it in", "wallet", ""),
            ("I left an umbrella on Line 1, did someone bring it back?", "umbrella", "Line 1"),
        ]:
            with self.subTest(line):
                call = self.talk(line)
                self.assertEqual((call.label, call.route), (label, route))

    def test_a_finder_who_also_lost_something_gets_out(self):
        for line, item in [
            ("okay, and I also lost a scarf", "scarf"),
            ("I lost a wallet", "wallet"),
            ("new report", ""),
        ]:
            with self.subTest(line):
                call = self.talk("I found a phone on Line 1", line)
                self.assertNotIn("hand it to", call.replies[-1])
                self.assertEqual(call.item, item)


class Consent(Conversation):
    def test_okay_after_another_reply_does_not_file(self):
        for pause in ["hold on, let me ask my wife", "hold on", "wait, let me look at something"]:
            for answer in ["alright", "okay", "okay, fine"]:
                with self.subTest(pause, answer=answer):
                    call = self.talk("I lost my hat on Line 1.", pause, answer)
                    self.assertEqual(call.filed, 0)
                    self.assertIn(QUESTION, call.replies[-1])
                    call.turn("yes")
                    self.assertEqual(call.filed, 1)

    def test_okay_after_hanging_up_does_not_file(self):
        call = self.talk("I lost my hat on Line 1.")
        for count in (1, 2, 3):
            call.nudge(count)
        self.assertIn(QUESTION, call.turn("okay"))
        self.assertEqual((call.filed, call.ended), (0, False))

    def test_okay_after_a_database_error_does_not_file(self):
        call = self.talk("I lost my hat on Line 1.")
        save, call.reports = call.reports, None
        with self.assertRaises(AttributeError):
            call.turn("yes")
        call.reports = save
        call.turn("okay")
        self.assertEqual(call.filed, 0)

    def test_more_ways_to_answer_the_filing_question(self):
        for line in [
            "yes, make report please",
            "yes file report",
            "Yes, please send it to the staff",
            "Yes, please file a report for my hat",
            "yes that is correct, please file the report for me",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk("I lost my hat on Bus 6", line).filed, 1)
        self.assertEqual(
            self.talk("I lost my hat on Bus 6", "yes, a report for my gloves").filed, 0
        )
        call = self.talk("I lost my hat on Bus 6", "no I don't think so")
        self.assertEqual(call.stage, "cancelled")


class Corrected(Conversation):
    def test_a_correction_after_filing_starts_a_new_report(self):
        for agree in ["yes please", "new report", "okay"]:
            with self.subTest(agree):
                call = self.talk("I lost my brown hat on Line 1", "yes")
                first = call.code
                self.assertIn("can’t change", call.turn("sorry, it was Line 2"))
                reply = call.turn(agree)
                self.assertIn(f"{QUESTION} brown hat on Line 2?", reply)
                call.turn("yes")
                rows = self.rows_of(first, call.code)
                self.assertEqual(
                    [r[:2] for r in rows], [("brown hat", "Line 1"), ("brown hat", "Line 2")]
                )
                self.assertIn(first, rows[1][2])

    def rows_of(self, *codes):
        import sqlite3
        from contextlib import closing

        with closing(sqlite3.connect(self.reports.path)) as db:
            return [
                db.execute("SELECT item,route,clue FROM reports WHERE code=?", (c,)).fetchone()
                for c in codes
            ]

    def test_a_yes_to_the_offer_never_sounds_like_a_change(self):
        call = self.talk("I lost my hat on Line 1", "yes", "please delete it", "yes please")
        self.assertNotIn("Filed for staff review", call.replies[-1])
        self.assertEqual(call.filed, 1)

    def test_no_offer_for_the_item_just_filed(self):
        for lines in [
            ["I lost my hat and my gloves on Line 1.", "no, just my gloves", "yes"],
            ["I lost my wallet and my keys on Line 2", "It's my keys", "yes"],
        ]:
            with self.subTest(lines):
                call = self.talk(*lines)
                self.assertEqual(call.stage, "done")
                self.assertNotIn(f"For your {call.item}", call.replies[-1])

    def test_no_offer_past_the_limit(self):
        call = self.talk("I lost my hat, my scarf, my gloves and my wallet on Line 1")
        for _ in range(3):
            while call.stage != "done":
                call.turn("yes")
            last = call.last
            call.turn("new report")
        self.assertNotIn("say new report", last)


class Leaving(Conversation):
    def test_the_reminder_is_a_sentence(self):
        call = self.talk("I lost my hat on Line 1.", "bye")
        self.assertIn("Your report is not filed yet.", call.replies[-1])

    def test_having_to_go_is_no_mark(self):
        call = self.talk("I lost my watch on Line 3", "sorry I have to go, my train is here")
        self.assertEqual(call.notes, "")
        self.assertIn("not filed yet", call.replies[-1])

    def test_warm_goodbyes(self):
        for line in [
            "Thank you so much dear, goodbye.",
            "Goodbye love",
            "Thank you, you've been very helpful. Goodbye.",
            "okay I will come tomorrow, bye bye",
        ]:
            with self.subTest(line):
                self.assertTrue(self.talk("I lost my hat on Line 1.", "yes", line).ended)

    def test_thanks_after_goodbye(self):
        call = self.talk("I lost my hat on Line 1.", "yes", "no, that's all", "thank you")
        self.assertTrue(call.ended)
        self.assertTrue(self.talk("bye", "thank you").ended)

    def test_nothing_else_after_a_filed_report(self):
        for line in ["nothing else", "no", "that's all"]:
            with self.subTest(line):
                call = self.talk("I lost my hat on Line 1.", "yes", "new report", line)
                self.assertTrue(call.ended)
                self.assertIn("stays filed", call.replies[-1])


class AfterStatus(Conversation):
    def test_a_new_report_after_a_status_check(self):
        code = self.talk("I lost my hat on Line 1.", "yes").code
        for lines in [["I lost my bag", "I don't remember"], ["Can you file a report?"]]:
            with self.subTest(lines):
                call = self.talk(code, *lines)
                self.assertFalse(call.ended)
                self.assertIn("lose", call.replies[-1])
        self.assertTrue(self.talk(code, "okay", "no").ended)


class Emergencies(Conversation):
    def test_an_emergency_is_heard_at_any_point(self):
        for before in ["cancel", "yes"]:
            for line in ["my son is missing", "someone is hurt", "this is an emergency"]:
                with self.subTest(before, line=line):
                    call = self.talk("I lost my hat on Line 1.", before, line)
                    self.assertEqual(call.replies[-1], say.EMERGENCY)

    def test_questions_after_a_cancel_are_answered(self):
        call = self.talk("I lost my hat on Line 1.", "cancel", "how long does it take")
        self.assertIn("can’t promise a time", call.replies[-1])


class Speed(Conversation):
    def test_long_descriptions_are_answered_in_time(self):
        story = (
            "it is a fairly large bag with two side pockets and a broken buckle on the left strap, "
            "inside there is a grey pencil case, a chemistry book, a bottle of water, a charger and "
            "a library card, the zipper has some paint on it from art class and the bottom is worn"
        )
        for line in [" ".join("bcdefghjklmnpqrstvwxyz" * 9)[:399], story]:
            FINDER.forget()
            call = self.talk("I left my backpack on Line 2.")
            started = time.perf_counter()
            call.turn(line)
            self.assertLess(time.perf_counter() - started, 1, line[:30])
        started = time.perf_counter()
        call.turn("Actually, it was Line 1")
        self.assertLess(time.perf_counter() - started, 0.5)


class NoLead(Conversation):
    def test_a_match_is_not_offered_for_something_else(self):
        for first, clue in [
            ("my black backpack on Line 1", "it had a moon patch but I took it off"),
            ("my blue umbrella on Line 1", "the duck's head snapped off, so it's just a stick now"),
            ("my brown wallet on Line 2", "there was a fox on it but it's all worn away now"),
            ("my black backpack on Line 1", "the moon patch is gone"),
            ("my black backpack on Line 1", "there was a moon patch but I removed it"),
            ("my blue umbrella on Line 1", "the duck is missing"),
            ("my brown wallet on Line 2", "the fox rubbed off"),
            ("my black phone on Line 3", "there's a sunflower on the back"),
            ("my black phone on Line 3", "a poppy sticker"),
            ("my black phone on Line 3", "a cherry blossom sticker"),
            ("my black phone on Line 3", "the lock screen is a picture of a daisy"),
            ("my black phone on Line 3", "my wallpaper is a daisy"),
            ("my orange backpack on Line 2", "it has a dinosaur book inside"),
            ("my orange backpack on Line 2", "it has a guitar pick inside the front pocket"),
            ("my blue umbrella on Line 1", "the handle is a swan"),
            ("my silver keys on Line 3", "a French flag keychain"),
            ("my silver keys on Line 3", "a beret keychain from France"),
        ]:
            with self.subTest(clue):
                self.assertIsNone(self.talk(f"I lost {first}.", clue).lead)

    def test_the_rest_of_a_sentence_about_a_lost_part_still_counts(self):
        call = self.talk(BAG, "One wheel is missing and it has a green dinosaur on the zipper")
        self.assertEqual(call.lead, "B-024")
        self.assertEqual(self.talk(BAG, DINO).lead, "B-024")

    def test_loose_names_for_the_right_mark(self):
        for first, clue, lead in [
            ("my black backpack on Line 1", "a silver moon patch", "B-087"),
            ("my orange backpack on Line 2", "a grey guitar badge pinned on the flap", "B-036"),
            ("my blue umbrella on Line 1", "it's a mallard", "U-053"),
            ("my brown wallet on Line 2", "a vixen stamped in the corner", "W-031"),
            ("my red suitcase on Bus 7", "a bit of yellow fabric tied to the handle", "S-132"),
        ]:
            with self.subTest(clue):
                self.assertEqual(self.talk(f"I lost {first}.", clue).lead, lead)
