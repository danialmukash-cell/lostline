"""Mistakes that new test callers and a reviewer found after the first fixes, in several rounds."""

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
                self.assertEqual(call.clue, line)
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
                self.assertRegex(call.replies[-1], "did you lose|Which line")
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
            FINDER.known = {}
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


class ThirdRound(Conversation):
    def test_a_yes_with_a_reason_files(self):
        for line in [
            "Yes please, I can't get about without it.",
            "Yes, please, it is very important for me.",
            "Yes I want",
            "Yes, just file the thing",
            "Yes, if it's no trouble",
            "Yes please, please find it",
            "Yes please, I need it back",
            "Yes, please hurry",
            "Yes, I'm sure",
            "Yes please love",
            "Yes please, as soon as possible",
            "No... well actually yes, go on, file it",
            "ya",
            "proceed",
            "affirmative",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk("I lost my hat on Bus 6", line).filed, 1)

    def test_a_yes_with_something_else_does_not_file(self):
        for line in [
            "yes, but not today",
            "yes, later maybe",
            "yes, what happens then",
            "yes, wait a second",
            "yes it's red",
            "yes, Line 2",
            "yes, but it was a scarf",
            "yes, my gloves",
            "yes, I already filed one",
            "yes, I have a question",
            "yes, that is wrong",
            "yes, cancel it",
            "yes, let me ask my wife first",
            "yes, I did not say Bus 6",
            "yes, no",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk("I lost my hat on Bus 6", line).filed, 0)

    def test_a_word_that_is_no_mark_is_not_kept(self):
        for line in [
            "skip",
            "none",
            "next",
            "pass",
            "Anna Petrova",
            "anna at mail dot com",
            "hurry up",
        ]:
            with self.subTest(line):
                call = self.talk("I lost my hat on Line 1", line)
                self.assertEqual((call.notes, call.stage), ("", "confirm"))
                self.assertIn(call.turn("yes")[:5], "Filed")
        for line in ["negative", "decline", "never"]:
            with self.subTest(line):
                self.assertEqual(self.talk("I lost my hat on Line 1", line).stage, "cancelled")

    def test_personal_details_are_refused(self):
        for lines in [
            ["my name is Anna Petrova"],
            ["yes", "Can you add my phone number, 555 123 4567?", "new report"],
            ["yes", "Please add that it is john@example.com", "yes"],
            ["yes", "I also lost my scarf, it has my number 555 123 4567 on it"],
        ]:
            with self.subTest(lines):
                call = self.talk("I lost my hat on Line 1", *lines)
                self.assertIn("leave out personal details", " ".join(call.replies))
                self.assertNotRegex(call.notes, "555|john|Anna")
        call = self.talk("I lost my hat on Line 1", "my name is written inside")
        self.assertEqual(call.notes, "my name is written inside")

    def test_cancelling_and_leaving_in_one_breath(self):
        for line in [
            "I found it, bye",
            "cancel please, bye",
            "don't file it, bye",
            "I found it, I have to go now",
            "No need to file anything, bye",
        ]:
            with self.subTest(line):
                call = self.talk("I lost my hat on Line 1", line)
                self.assertTrue(call.ended)
                call.turn("okay")
                self.assertEqual(call.filed, 0)
        call = self.talk("Hi I lost my keys", "Oh hang on, I found them", "Sorry, never mind. Bye!")
        self.assertEqual((call.ended, call.notes), (True, ""))

    def test_the_item_is_back(self):
        for line in [
            "Actually, wait, my wife just told me she has it",
            "Oh wait, my son has it",
            "Oh, it's right here in my car",
            "found it",
        ]:
            with self.subTest(line):
                call = self.talk("I lost my scarf on bus 12", line)
                self.assertEqual(call.stage, "cancelled")
                self.assertIn("Glad", call.replies[-1])
        call = self.talk("I lost my hat on Line 1", "yes", "I found my hat, thank you")
        self.assertEqual((call.stage, call.filed), ("done", 1))
        self.assertIn("Glad", call.replies[-1])
        call = self.talk("I found my umbrella at home so I want to cancel my report")
        self.assertEqual(call.item, "")
        self.assertIn("transit desk", call.replies[-1])

    def test_a_second_item_without_my(self):
        for line, waiting in [
            ("and a purple scarf", "scarf"),
            ("yes, and a hat", "hat"),
            ("and gloves", "gloves"),
            ("and a brown wallet", "wallet"),
        ]:
            for first in ["I lost my black umbrella on Line 2", "I lost my black umbrella"]:
                with self.subTest(line, first=first):
                    call = self.talk(first, line)
                    self.assertEqual((call.label, call.waiting), ("black umbrella", [waiting]))

    def test_two_items_on_two_routes(self):
        call = self.talk("I lost my grey hat on Line 1 and an umbrella on bus 12")
        self.assertEqual((call.label, call.route), ("gray hat", "Line 1"))
        self.assertIn("One item per report", call.replies[-1])
        call.turn("yes")
        call.turn("new report")
        self.assertEqual((call.item, call.route), ("umbrella", "Bus 12"))

    def test_a_mark_and_a_second_item_in_one_sentence(self):
        call = self.talk(BAG, "It has a green dinosaur on the zipper, and I also lost my umbrella.")
        self.assertEqual((call.lead, call.waiting), ("B-024", ["umbrella"]))

    def test_an_answer_about_something_attached_is_a_detail(self):
        for line in ["Yes, a small toy.", "Yes, a key.", "Yeah, a little teddy bear."]:
            with self.subTest(line):
                call = self.talk(BAG, line)
                self.assertEqual((call.waiting, call.notes), ([], line))

    def test_a_bag_of_no_special_kind(self):
        for lines, label, words in [
            (
                [
                    "My bag stay in bus number thirty eight.",
                    "Color is yellow. Inside is book and lunch box.",
                ],
                "yellow bag",
                "book and lunch box",
            ),
            (["I left my bag on Line 2", "There's a wallet and a phone inside"], "bag", "wallet"),
            (
                [
                    "I left my bag on the train, Line 2, the white one",
                    "It's canvas with a print of a whale",
                ],
                "white bag",
                "whale",
            ),
            (["I left my bag on Line 2", "It's a small black one with a zip"], "black bag", "zip"),
            (["I left my bag on Line 2", "I don't know"], "bag", ""),
        ]:
            with self.subTest(lines):
                call = self.talk(*lines)
                self.assertEqual((call.label, call.waiting), (label, []))
                self.assertIn(words, call.notes)
        self.assertEqual(self.talk("I left my bag on Line 2", "A backpack").item, "backpack")

    def test_a_color_does_not_swallow_the_mark(self):
        for lines, label, words in [
            (
                ["my stroller on Line 2", "It's grey, and the hood has elephants printed on it."],
                "gray",
                "elephants",
            ),
            (["my thermos on Line 2", "Blue. Dent on the lid."], "blue", "Dent on the lid"),
            (
                [
                    "my thermos on Line 2",
                    "It's silver, covered in stickers, and there's a dent on it",
                ],
                "silver",
                "stickers",
            ),
            (["my wallet on bus 38. It's a brown leather one."], "brown", "leather"),
            (["my phone on Line 2, a white iPhone with a cracked screen"], "white", "iPhone"),
            (["my big striped umbrella on Line 3"], "", "big striped"),
        ]:
            with self.subTest(lines):
                call = self.talk("I left " + lines[0], *lines[1:])
                self.assertEqual(call.color, label)
                self.assertIn(words, call.notes)
        call = self.talk(
            "I left my backpack on Line 2",
            "It's orange, and the zip has a little green dinosaur on it.",
        )
        self.assertEqual(call.lead, "B-024")

    def test_staff_read_the_word_of_the_caller(self):
        for word in ["diary", "sunglasses", "AirPods", "thermos"]:
            with self.subTest(word):
                call = self.talk(f"I left my {word} on Line 1.")
                self.assertIn(word.lower(), call.notes.lower())
        self.assertEqual(self.talk("I left my backpack on Line 4.").notes, "")

    def test_only_a_real_change_starts_a_corrected_report(self):
        for remark in [
            "Okay, I have it.",
            "I don't have a pen.",
            "I'll come with my ID.",
            "please cancel it",
        ]:
            with self.subTest(remark):
                call = self.talk(BAG, DINO, "Yes.", remark, "Okay.", "Okay.", "okay thanks")
                self.assertEqual((call.filed, call.stage), (1, "done"))

    def test_the_named_report_is_corrected(self):
        call = self.talk(BAG, DINO, "Yes.", "The backpack was red, not orange.", "new report")
        self.assertEqual((call.label, call.route), ("red backpack", "Line 2"))
        self.assertIn("dinosaur", call.notes)
        call = self.talk(BAG, DINO, "Yes.")
        first = call.code
        for line in [
            "I also lost my scarf on Line 1.",
            "yes",
            "Actually, the backpack was red.",
            "new report",
        ]:
            call.turn(line)
        self.assertEqual((call.label, call.route, call.corrects), ("red backpack", "Line 2", first))

    def test_the_waiting_item_comes_before_a_correction_when_it_is_named(self):
        call = self.talk(
            "I lost my hat on Line 1 and an umbrella on bus 12", "yes", "It was Line 3."
        )
        call.turn("My umbrella")
        self.assertEqual((call.item, call.route, call.corrects), ("umbrella", "Bus 12", ""))
        call.turn("yes")
        self.assertIn("What else", call.turn("new report"))

    def test_a_question_in_between_keeps_the_correction(self):
        call = self.talk(
            BAG, DINO, "Yes.", "It was a red one.", "How long will it take?", "new report"
        )
        self.assertEqual(call.label, "red backpack")

    def test_questions_after_filing(self):
        for line in [
            "Can someone else pick them up for me?",
            "What if somebody took it?",
            "Will you call me?",
        ]:
            with self.subTest(line):
                reply = self.talk("I lost my hat on Line 1", "yes", line).replies[-1]
                self.assertNotIn("Your report is filed.", reply)
        self.assertTrue(self.talk("I lost my hat on Line 1", "yes", "Thank you, good day").ended)

    def test_after_filing_the_reference_is_said_again(self):
        for line in [
            "Could you say that number again, slowly please?",
            "Could you repeat that slower please?",
            "what was the first digit?",
            "is it filed?",
            "what did you file",
        ]:
            with self.subTest(line):
                call = self.talk("I lost my hat on Line 1", "yes", line)
                self.assertIn(call.spell(call.code), call.replies[-1])
                self.assertNotIn("can’t answer", call.replies[-1])
        for line, answer in [
            ("what now?", "Desk staff"),
            ("what else should I do", "Desk staff"),
            ("how do I check it later", "eight digits"),
            ("can you text it to me", "write it down"),
            ("Can you check another one", "eight digits"),
        ]:
            with self.subTest(line):
                self.assertIn(answer, self.talk("I lost my hat on Line 1", "yes", line).replies[-1])

    def test_a_question_about_finders_is_a_new_loss(self):
        call = self.talk("Can you check if anyone found a set of car keys, Toyota, on bus 12")
        self.assertEqual((call.item, call.route), ("keys", "Bus 12"))

    def test_opening_a_bag_is_no_question_about_hours(self):
        reply = self.talk(BAG, "the front pocket sticks a little when you open it").replies[-1]
        self.assertNotIn("opening hours", reply)

    def test_the_known_route_again(self):
        self.assertIn("What’s one detail", self.talk(BAG, "I took the 2.").replies[-1])
        self.assertIn(QUESTION, self.talk(BAG, "Line 2", "Line 2", "Line 2").replies[-1])

    def test_where_it_was_is_kept(self):
        for line in ["they are in a box", "it was in my bag"]:
            with self.subTest(line):
                self.assertEqual(self.talk("I left my shoes on bus 6", line).notes, line)

    def test_a_pause_with_the_answer_behind_it(self):
        call = self.talk(BAG, "Let me think. A little green dinosaur hangs from the zipper.")
        self.assertEqual(call.lead, "B-024")
        call = self.talk("I lost my hat on Line 1", "Wait, let me think, no don't file it.")
        self.assertEqual(call.stage, "cancelled")

    def test_nothing_special_in_other_words(self):
        call = self.talk("I lost my silver keys on Line 3.", "no keyring, just the keys")
        self.assertIn(QUESTION, call.replies[-1])
        call = self.talk(
            "I lost my silver keys on Line 3.", "it's silver keys", "they're silver keys"
        )
        self.assertIn(QUESTION, call.replies[-1])

    def test_a_place_is_not_a_question(self):
        for first, line, lead in [
            (
                "blue umbrella on Line 1",
                "so where you hold it there's a beak, it's a duck made out of wood",
                "U-053",
            ),
            ("red suitcase on Bus 7", "where you pull it there's a yellow ribbon", "S-132"),
            ("blue umbrella on Line 1", "when you hold it the handle is a duck", "U-053"),
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(f"I lost my {first}.", line).lead, lead)
        self.assertEqual(self.talk(BAG, "where is the office").notes, "")

    def test_the_color_of_the_item_beside_the_mark(self):
        for line in [
            "so it's white and there's a mountain picture stuck on the side",
            "it has a lilac mountain on it",
        ]:
            with self.subTest(line):
                self.assertEqual(
                    self.talk("I lost my white water bottle on Bus 12.", line).lead, "T-071"
                )
        call = self.talk("I lost my black headphones on Bus 12.", "red tape on the right ear cup")
        self.assertIsNone(call.lead)

    def test_a_denied_color_of_a_mark_leaves_the_item_alone(self):
        call = self.talk(BAG, "skip", "it has a red strap, not orange")
        self.assertEqual(
            (call.label, call.notes), ("orange backpack", "it has a red strap, not orange")
        )

    def test_a_wrong_color_with_the_right_one(self):
        for line in ["the color is wrong, it's black", "The color is wrong. It's black."]:
            with self.subTest(line):
                self.assertEqual(self.talk("I lost my gray hat on Line 2", line).label, "black hat")

    def test_finders_in_other_words(self):
        for line in [
            "Hello, I have found a black wallet on Line 2",
            "I have just found a phone on Line 3",
            "I have a wallet that isn't mine",
            "can I hand in a wallet I found",
            "is this where I hand in a wallet",
            "I have someone's bag",
        ]:
            with self.subTest(line):
                self.assertIn("hand it to the driver", self.talk(line).replies[-1])

    def test_an_earlier_report(self):
        for line in [
            "Hi I want to check if my umbrella was found",
            "Is there any news about my umbrella?",
        ]:
            with self.subTest(line):
                self.assertIn("eight digits", self.talk(line).replies[-1])
        call = self.talk("I want to cancel my report")
        self.assertIn("transit desk", call.replies[-1])

    def test_short_forms_are_not_names(self):
        for line in [
            "I think my jumper's still on Line 2",
            "Hiya, I think my sweater's still on Line 2",
        ]:
            with self.subTest(line):
                call = self.talk(line)
                self.assertRegex(call.item, "^(jumper|sweater)$")
                self.assertEqual(call.route, "Line 2")

    def test_a_mark_with_bye_in_it(self):
        call = self.talk(BAG, "A sticker that says bye bye Miami")
        self.assertIn("bye bye Miami", call.notes)


HAT = "I lost my hat on Line 1."


class FourthRound(Conversation):
    def test_a_plea_is_not_a_yes(self):
        for line in [
            "Please help me.",
            "Help me please.",
            "Please help me find it.",
            "Find it please.",
            "Please hurry up.",
            "Please, it's very important to me.",
            "I need it back if you can.",
            "If you can.",
            "Please, my friend.",
            "I am sure.",
            "I do love it.",
            "Please, I have to go.",
            "Yes please, my mum got it for me.",
        ]:
            with self.subTest(line):
                call = self.talk(HAT, line)
                self.assertEqual((call.filed, call.stage, call.item), (0, "confirm", "hat"))
                self.assertEqual(self.talk(HAT, line, "yes").filed, 1)

    def test_polite_ways_to_agree(self):
        for line in [
            "Yes, I would like you to file it.",
            "Yes, I'd like you to file it.",
            "Yes, please, do report.",
            "Yes, report it please.",
            "Yes, it's correct, file it.",
            "Yes, I'd appreciate that.",
            "Yes, I would be grateful.",
            "Yes, file a report for my hat on Line 1.",
            "Yes, file it, I have to go.",
            "I have no time, I must go, please file it.",
            "Yes, if you can.",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(HAT, line).filed, 1)
        for line in [
            "Yes, file a report for my hat on Line 2.",
            "Yes, file a report for my scarf.",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(HAT, line).filed, 0)

    def test_a_request_to_file_after_a_no_brings_the_question_back(self):
        call = self.talk(HAT, "no", "Wait, I have to go but file it.")
        self.assertEqual((call.filed, call.ended, call.stage), (0, False, "confirm"))
        call = self.talk(HAT, "no", "I have to go, don't file it.")
        self.assertEqual((call.filed, call.ended), (0, True))

    def test_a_present_is_not_a_found_item(self):
        for line in [
            "My wife got it for me.",
            "My husband got it for me for my birthday.",
            "My son got them engraved.",
            "My daughter has it covered in stickers.",
            "My sister has it too, in blue.",
            "I don't think my wife has it.",
            "I hope a friend found it.",
            "There's a sticker, it's right here on the front.",
            "The zip is broken, it's still here in my hand.",
        ]:
            with self.subTest(line):
                self.assertNotIn("Glad", self.talk(HAT, line).last_reply)
                self.assertNotEqual(self.talk(BAG, line).stage, "cancelled")
        call = self.talk(BAG, "A dinosaur keychain. My daughter got it for me.")
        self.assertEqual(call.lead, "B-024")
        call = self.talk("I lost a hat on Line 1, my wife got it for me.")
        self.assertEqual((call.item, call.route), ("hat", "Line 1"))

    def test_the_item_is_back(self):
        for line in [
            "My husband has it, he just called.",
            "Oh! My husband just called, he has the hat.",
            "Oh wait, it's right here.",
            "Never mind, it's here in my bag.",
            "My wife found it.",
            "She's got it now, sorry.",
            "I found my hat.",
        ]:
            with self.subTest(line):
                call = self.talk(HAT, line)
                self.assertIn("Glad you have it back", call.last_reply)
                self.assertEqual(call.stage, "cancelled")

    def test_finding_that_something_is_gone(self):
        for line, item in [
            ("I found my wallet was gone.", "wallet"),
            ("I just found my phone is missing.", "phone"),
            ("I found my backpack was gone on Line 2.", "backpack"),
            ("We found our keys were gone.", "keys"),
            ("I found my bag open and my wallet gone on Line 2.", "wallet"),
            ("I found my bag but my wallet is missing.", "wallet"),
            ("We have found my son's hat but lost his gloves.", "gloves"),
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(line).item, item)

    def test_a_name_never_reaches_the_report(self):
        for lines in [
            ["I lost my bag on Line 1.", "My name is Anna Smith.", "a handbag"],
            ["I lost my bag on Line 1.", "My name is Anna Smith, it's a small black one.", "bag"],
            ["I lost my hat on Line 1 with a tag, my name is Anna Smith."],
            ["I lost Anna Smith's hat on Line 1."],
            [BAG, "My name's Anna."],
        ]:
            with self.subTest(lines):
                call = self.talk(*lines)
                self.assertNotIn("Anna", call.notes)
                self.assertTrue(call.item)
        self.assertEqual(self.talk("I lost my men's hat on Line 1.").notes, "men's hat")

    def test_a_name_written_on_the_item_is_a_mark(self):
        for line in [
            "My name is painted on the front.",
            "My name is still on it.",
            "My name is handwritten on the tag.",
            "My name is just on the inside.",
            "My name is on the label.",
            "It has an amazon dot com sticker.",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(BAG, line).notes, line)

    def test_an_old_correction_does_not_come_back(self):
        call = self.talk(
            HAT, "yes", "It was Line 3.", "I also lost my umbrella on Bus 12.", "yes", "new report"
        )
        self.assertIn("What else did you leave behind", call.last_reply)
        call = self.talk(HAT, "yes", "It was Line 3.", "Cancel the report", "yes")
        self.assertEqual((call.stage, call.filed), ("done", 1))

    def test_starting_over_forgets_the_route_of_a_waiting_item(self):
        call = self.talk(
            "I lost my hat on Line 1 and an umbrella on Bus 12.",
            "start over",
            "I lost my hat and my umbrella on Line 3.",
            "yes",
            "new report",
        )
        self.assertEqual((call.item, call.route), ("umbrella", "Line 3"))

    def test_no_need_for_something_else_is_no_refusal(self):
        for line in [
            "No need to call me, just file it.",
            "There's no need to wait, please file it.",
            "No need for a description, just file the report.",
            "There's no need to hurry, but yes.",
        ]:
            with self.subTest(line):
                self.assertNotEqual(self.talk(HAT, line).stage, "cancelled")
        call = self.talk("I lost my hat.", "No need to be exact, I think Line 2.")
        self.assertEqual((call.item, call.route, call.stage), ("hat", "Line 2", "confirm"))
        self.assertNotEqual(
            self.talk(BAG, "No need to describe it, there's only one like it.").stage, "cancelled"
        )
        for line in ["No need.", "There's no need to file anything.", "No need for a report."]:
            with self.subTest(line):
                self.assertEqual(self.talk(HAT, line).stage, "cancelled")

    def test_the_color_of_things_that_come_in_pairs(self):
        for lines, label in [
            (["I lost my brown gloves on Line 4.", "Actually they're black."], "black gloves"),
            (["I lost my brown gloves on Line 4.", "They are black."], "black gloves"),
            (["I lost my gloves on Line 4.", "Sorry, they're black, not brown."], "black gloves"),
            (
                ["I lost my brown boots on Line 4.", "The boots are black, not brown."],
                "black boots",
            ),
            (["I lost my brown gloves on Line 4.", "yes", "They're black.", "yes"], "black gloves"),
            (
                [
                    "I lost my gloves on Line 4.",
                    "They are leather gloves, brown, with fur inside.",
                    "yes",
                    "Actually they're black, not brown. Can you change that?",
                    "new report",
                ],
                "black gloves",
            ),
            ([BAG, "It's not really orange, it's brown."], "brown backpack"),
            ([BAG, "It's more red than orange."], "red backpack"),
            (["I lost my black hat on Line 1.", "It isn't really black, more gray."], "gray hat"),
        ]:
            with self.subTest(lines):
                self.assertEqual(self.talk(*lines).label, label)
        call = self.talk(BAG, "A ribbon, not orange, yellow.")
        self.assertEqual(call.label, "orange backpack")

    def test_a_description_behind_the_route_is_kept(self):
        for line, clue in [
            ("Lost a silver ring on Line 3, has an engraving inside.", "an engraving inside"),
            (
                "I left my black backpack on bus 12, has a red keychain on the zipper.",
                "a red keychain on the zipper",
            ),
            ("I lost my wallet on Line 4, has my name inside.", "my name inside"),
            ("I left my guitar on bus 3, got stickers all over it.", "stickers all over it"),
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(line).notes, clue)
        for line in [
            "I lost my hat on Line 1, my son has a cold.",
            "I lost my hat on Line 1 when I got the bags.",
            "I lost my hat on Line 1, got off at the airport.",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(line).notes, "")

    def test_a_thing_named_twice_is_one_thing(self):
        call = self.talk("I lost my phone, a white iPhone, on Line 1.")
        self.assertEqual((call.label, call.waiting), ("white phone", []))
        self.assertIn("iPhone", call.notes)
        call = self.talk("I've lost a coat on Line 4, a long black winter coat.")
        self.assertEqual((call.label, call.waiting), ("black jacket", []))
        self.assertIn("long black winter coat", call.notes)

    def test_the_look_said_with_the_name(self):
        call = self.talk(
            "Hi, just finished a night shift and I left my badge on the bus, number 20 I think."
        )
        self.assertEqual((call.item, call.route), ("badge", "Bus 20"))
        call = self.talk("I lost something on Bus 20", "It's a white badge on a green lanyard.")
        self.assertIn("on a green lanyard", call.notes)
        call = self.talk(
            "I lost my suitcase on Line 5.",
            "It's dark green, hard shell, with a yellow strap around it.",
        )
        self.assertEqual(call.label, "green suitcase")
        self.assertIn("hard shell, with a yellow strap", call.notes)

    def test_a_new_name_for_a_filed_item(self):
        for line in [
            "Sorry, I said jacket, but it's actually a vest.",
            "Sorry, it's a vest, not a jacket.",
        ]:
            with self.subTest(line):
                call = self.talk("I left my jacket on bus 18.", "yes", line, "new report")
                self.assertEqual((call.item, call.route, call.stage), ("vest", "Bus 18", "confirm"))

    def test_a_second_item_with_a_route_of_its_own(self):
        for lines in [
            [HAT, "Yes please and also my umbrella on Bus 12."],
            [HAT, "I also lost my umbrella on Bus 12."],
            ["I lost my hat.", "Line 1, and an umbrella on Bus 12."],
            ["On Line 1 I lost my hat and on Bus 12 my umbrella."],
        ]:
            with self.subTest(lines):
                call = self.talk(*lines)
                self.assertEqual((call.item, call.route), ("hat", "Line 1"))
                call.turn("yes")
                self.assertEqual(call.filed, 1)
                call.turn("new report")
                self.assertEqual((call.item, call.route), ("umbrella", "Bus 12"))

        call = self.talk(HAT, "I also lost gloves on Bus 7.", "yes", "new report")
        self.assertEqual((call.item, call.route, call.filed), ("gloves", "Bus 7", 1))

    def test_a_pair_of_things_on_the_same_train(self):
        for line in [
            "I also lost a pair of black gloves on the same train.",
            "And also a pair of black gloves, on the same train.",
        ]:
            with self.subTest(line):
                call = self.talk("I lost my hat on Line 2.", "yes", line)
                self.assertEqual((call.label, call.route), ("black gloves", "Line 2"))
        call = self.talk("I lost my hat on Line 2.", "yes", "Oh and a pair of sunglasses.")
        self.assertEqual((call.item, call.stage), ("glasses", "route"))

    def test_the_office_is_not_lost(self):
        for line, answer in [
            ("Hello? Is this the lost property?", "lost item"),
            ("Hello, is this lost and found?", "lost item"),
            ("Hi, what time does the lost and found close?", "opening hours"),
            ("What time is the lost and found office open?", "opening hours"),
        ]:
            with self.subTest(line):
                call = self.talk(line)
                self.assertEqual(call.item, "")
                self.assertIn(answer, call.last_reply)
        call = self.talk("Is this lost and found? I lost my hat on Line 1.")
        self.assertEqual((call.item, call.route), ("hat", "Line 1"))

    def test_questions_about_recording_and_the_reference(self):
        for lines in [
            ["Is this call being recorded?"],
            [HAT, "Do you record this call?"],
            [HAT, "Are you recording this?"],
            [HAT, "Before that, do you record this call?"],
            [HAT, "yes", "Is this call recorded?"],
        ]:
            with self.subTest(lines):
                self.assertIn("no audio", self.talk(*lines).last_reply)
        self.assertIn("AI assistant", self.talk("Is this a recording?").last_reply)
        for line, answer in [
            ("What is the reference for?", "eight digits here"),
            ("How I can check it later?", "eight digits here"),
            ("When you will call me?", "Nobody will call you"),
            ("Do I have to go there?", "Check your reference"),
            ("Do I have to go in person?", "Check your reference"),
        ]:
            with self.subTest(line):
                call = self.talk(HAT, "yes", line)
                self.assertIn(answer, call.last_reply)
                self.assertFalse(call.ended)
        self.assertTrue(self.talk(HAT, "yes", "No, that's all for today, thanks.").ended)

    def test_leaving_a_report_is_not_leaving(self):
        for line in ["I need to leave a report for my hat.", "I must leave a report for my hat."]:
            with self.subTest(line):
                call = self.talk(line)
                self.assertEqual((call.item, call.ended), ("hat", False))
        self.assertFalse(self.talk("I need to leave a report.").ended)
        self.assertFalse(self.talk(HAT, "yes", "Do I have to leave my name?").ended)
        self.assertTrue(self.talk(HAT, "yes", "Thanks, I have to leave now").ended)

    def test_a_number_found_on_a_website(self):
        call = self.talk("Hello, is this the number I found on the website?")
        self.assertNotIn("hand it to the driver", call.last_reply)
        call = self.talk("Hello, this is about the wallet I found on the bus.")
        self.assertIn("hand it to the driver", call.last_reply)

    def test_more_answers_after_a_pause(self):
        self.assertEqual(self.talk("Let me think. My umbrella.").item, "umbrella")
        call = self.talk("I lost my bag on Line 1.", "Let me think. A handbag.")
        self.assertEqual(call.item, "handbag")
        for line in [
            "Let me see. A guitar.",
            "Let me think. Skip.",
            "Let me check. Nothing on it.",
        ]:
            with self.subTest(line):
                self.assertNotEqual(self.talk(BAG, line).last_reply, "Take your time.")
        for line in ["Hold on.", "Let me check my phone.", "One second, please."]:
            with self.subTest(line):
                self.assertEqual(self.talk(BAG, line).last_reply, "Take your time.")

    def test_tape_on_the_item_is_no_question_about_recording(self):
        call = self.talk("I lost black headphones on Bus 12.", "the left one is taped up")
        self.assertEqual(call.lead, "H-011")
        call = self.talk(
            "I forgot my drone on Line 2", "It's in a grey box, one propeller is taped"
        )
        self.assertIn("taped", call.notes)

    def test_where_the_things_are_kept_is_no_new_item(self):
        call = self.talk("I lost my keys on bus 5.", "They're on a ring with a small Eiffel Tower.")
        self.assertEqual(call.item, "keys")
        self.assertIn("Eiffel Tower", call.notes)

    def test_the_material_is_kept_with_a_color(self):
        for line, words in [
            ("They are leather gloves, brown, with fur inside.", "leather gloves"),
            ("They're big wool gloves, brown, with fur inside.", "big wool gloves"),
        ]:
            with self.subTest(line):
                call = self.talk("I lost my gloves on Line 4.", line)
                self.assertEqual(call.label, "brown gloves")
                self.assertIn(words, call.notes)
                self.assertIn("fur inside", call.notes)

    def test_no_need_is_no_mark(self):
        for line in ["There's no need to hurry.", "There's no need to thank me."]:
            with self.subTest(line):
                self.assertEqual(self.talk(HAT, line).notes, "")
        for line in [
            "There's no need for a detail.",
            "No need to describe it.",
            "No need to search, just file it.",
        ]:
            with self.subTest(line):
                call = self.talk(BAG, line)
                self.assertEqual((call.notes, call.stage), ("", "confirm"))


class FifthRound(Conversation):
    def stays(self, first, lines, stage="confirm", **facts):
        """Each line leaves the report open, with these facts."""
        for line in lines:
            with self.subTest(line):
                call = self.talk(first, line)
                self.assertEqual((call.stage, call.filed), (stage, 0), call.last_reply)
                for name, value in facts.items():
                    self.assertEqual(getattr(call, name), value)

    def test_these_are_no_yes(self):
        self.stays(
            HAT,
            [
                "You can go now.",
                "You should go.",
                "Please go.",
                "File a report?",
                "Report it?",
                "Do that?",
                "Sure you can find it?",
                "Please do find it.",
                "Please do help me.",
                "I would just",
                "Please just",
                "I need to do that.",
                "I have to go do that.",
                "Help me do that.",
            ],
        )

    def test_a_yes_in_more_words(self):
        for line in [
            "That's right, I need it back.",
            "Correct, I really need it.",
            "That's correct, I'm sure.",
            "That would be great, I need it back.",
            "That would be wonderful.",
            "Yes, that would be very helpful.",
            "Yes, is correct.",
            "Yes ma'am, kindly do.",
            "Yes, please write.",
            "Yes, you can file.",
            "Yes, everything is right.",
            "Yes, please register it.",
            "Please do so.",
            "Great, thank you.",
            "Okay, thanks.",
            "I said yes.",
            "Yes, I agree.",
            "Yes, right now.",
            "Yes, that's what I want.",
            "That works.",
            "Yes please, my train is here.",
            "Yes, can you file it please?",
            "Can you file it, please?",
            "Please file it, hurry.",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(HAT, line).filed, 1)

    def test_a_yes_for_another_color_asks_again(self):
        for first, line, label in [
            ("I lost my black hat on Line 1.", "Yes, please file a report for my red hat.", "red"),
            ("I lost my black hat on Line 1.", "File a report for my blue hat on Line 1.", "blue"),
            ("I lost my black hat on Line 1.", "Yes, for the red hat.", "red"),
            (HAT, "Yes, for my red hat.", "red"),
        ]:
            with self.subTest(line):
                call = self.talk(first, line)
                self.assertEqual((call.filed, call.label), (0, f"{label} hat"))
        call = self.talk("I lost my black hat on Line 1.", "Yes, file a report for my black hat.")
        self.assertEqual(call.filed, 1)

    def test_a_refusal_after_cancel_does_not_reopen_the_question(self):
        for line in [
            "I don't want to file a report.",
            "Did you file it?",
            "You didn't file it?",
            "I don't need to file a report.",
            "I decided not to file it.",
            "I'll come back later to file it.",
            "Someone else will file it.",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(HAT, "cancel", line, "okay").filed, 0)
        for line in [
            "Wait, file it.",
            "Actually, can you file it?",
            "I want you to file a report.",
        ]:
            with self.subTest(line):
                self.assertIn(QUESTION, self.talk(HAT, "cancel", line).last_reply)

    def test_more_ways_to_have_it_back(self):
        lines = [
            "You don't have to file it, I found it.",
            "Don't worry, I found it.",
            "I don't need it anymore, I found it.",
            "I don't believe it, I just found it!",
            "My wife found it on the sofa.",
            "My wife found it this morning.",
            "My husband found it yesterday.",
            "My son found it in our car.",
            "My dad found it for me.",
            "My wife got it back.",
            "I'm sorry, it's right here.",
            "Oh, it's right here on my head.",
            "I have it back.",
            "I got my hat back.",
            "It's at home.",
            "It was in my bag all along.",
            "It's been found.",
            "Someone gave it back to me.",
            "My colleague has it.",
            "My neighbor found it.",
        ]
        for line in lines:
            with self.subTest(line):
                call = self.talk(HAT, line)
                self.assertEqual((call.stage, call.notes), ("cancelled", ""), call.last_reply)
                self.assertIn("Glad you have it back", call.last_reply)
        self.assertIn("Glad you", self.talk(HAT, "yes", "Don't bother, I found it.").last_reply)

    def test_these_do_not_bring_it_back(self):
        self.stays(
            HAT,
            [
                "I found my bag, but my hat is missing.",
                "I found my gloves but not my hat.",
                "I found it at a flea market.",
                "I found it in a shop in Paris.",
                "I found it online for ten dollars.",
                "My dad got it and gave it to me.",
                "My wife got it so cheap.",
                "My friend got it at work as a present.",
                "I don't think I found it.",
                "I don't know if my wife found it.",
                "I hope my wife found it yesterday.",
            ],
        )
        call = self.talk(HAT, "yes", "I have it.")
        self.assertNotIn("Glad", call.last_reply)  # the number is written down

    def test_the_color_of_a_part_stays_with_the_part(self):
        for first, line, label in [
            ("umbrella on Line 1", "The handle is not black, it's brown.", "umbrella"),
            ("blue backpack on Line 2", "The straps are not blue, they're black.", "blue backpack"),
            ("hat on Line 1", "The logo is not white, it's yellow.", "hat"),
            ("phone on Line 2", "The case is not black, it's blue.", "phone"),
        ]:
            with self.subTest(line):
                call = self.talk(f"I lost my {first}.", line)
                self.assertEqual((call.label, call.notes), (label, line))
        call = self.talk(
            "I lost my brown boots on Line 4.", "The boots are not brown, they're black."
        )
        self.assertEqual(call.label, "black boots")

    def test_a_remark_behind_the_item_is_no_new_item(self):
        self.stays(
            HAT,
            [
                "I said hat, it's important.",
                "I said hat, it's knitted.",
                "I said hat, a woolly one.",
                "It's not my hat, it's his.",
                "I said a hat, not a bag.",
                "I said a hat, not a scarf.",
            ],
            item="hat",
        )
        call = self.talk(HAT, "it has a feather", "I said a hat, not a bag.")
        self.assertIn("feather", call.notes)
        self.assertEqual(self.talk(HAT, "I said hat, but it's a vest.").item, "vest")

    def test_a_question_behind_the_route_is_no_mark(self):
        for line in [
            "I lost my hat on Line 2, has anyone found it?",
            "I lost my hat on Line 1, has someone handed it in?",
            "I lost my hat on Line 1, got a call and forgot it.",
            "I lost my hat on Line 1, the bus has a red seat.",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(line).notes, "")
        call = self.talk("I lost my umbrella on Line 1, has anybody found it?")
        self.assertIn("one detail only you", call.last_reply)

    def test_the_second_item_after_cancel_keeps_its_route(self):
        call = self.talk(
            "I lost my hat on Line 1 and my umbrella on Bus 12.", "cancel", "My umbrella"
        )
        self.assertEqual((call.item, call.route, call.waiting), ("umbrella", "Bus 12", []))

    def test_a_second_item_of_the_same_kind(self):
        call = self.talk("I lost my black hat and a red hat on Line 1.", "yes", "My hat")
        self.assertIn(QUESTION, call.last_reply)
        self.assertEqual((call.item, call.route, call.waiting), ("hat", "Line 1", []))

    def test_the_office_is_no_item_later_either(self):
        for line in [
            "When does the lost and found open?",
            "Is this the lost and found?",
            "Where is lost and found?",
            "Can I call the lost and found?",
        ]:
            with self.subTest(line):
                call = self.talk(HAT, "yes", line)
                self.assertEqual((call.stage, call.item), ("done", "hat"), call.last_reply)
        call = self.talk("I lost my umbrella on Line 1.", "Is this the lost and found?")
        self.assertIn("I can file a report", call.last_reply)

    def test_names_stay_out(self):
        for line in [
            "Hello, this is Anna Smith.",
            "I'm Anna Smith.",
            "My surname is Kowalski.",
            "Call me Anna.",
            "File it under Anna Smith.",
            "It belongs to Anna Smith.",
            "My name is painted on it, Peter Johnson.",
            "My name is painted on the back, it says Peter Johnson.",
            "It has my name on it, Anna Smith.",
            "It has a name tag that says Anna Smith.",
        ]:
            for first in (HAT, "I lost my backpack on Line 2."):
                with self.subTest(line, first=first):
                    call = self.talk(first, line)
                    for name in ("Anna", "Smith", "Kowalski", "Peter", "Johnson"):
                        self.assertNotIn(name, call.notes)
        call = self.talk(HAT, "My name is painted on it, Peter Johnson.")
        self.assertIn("name is painted on it", call.notes)
        for line in ["This is a Samsonite.", "It's Samsung.", "It says Miami Beach on it."]:
            with self.subTest(line):
                self.assertNotIn("personal details", self.talk(BAG, line).last_reply)

    def test_a_name_is_no_item(self):
        for lines in [
            ("My name's Anna Smith.",),
            ("Hello, I need help.", "My name is actually Anna Smith."),
        ]:
            with self.subTest(lines):
                self.assertEqual(self.talk(*lines).item, "")
        self.assertEqual(self.talk("Hi, my name's Anna and I lost my hat on Line 1.").item, "hat")

    def test_other_personal_details_stay_out(self):
        for line in [
            "I live at 14 Baker Street.",
            "My address is 14 Baker Street.",
            "It has my address on it, 14 Baker Street.",
            "My date of birth is March 3rd 1980.",
            "My PIN is 4 4 2 1.",
            "My number is five five five twelve thirty four.",
            "My number is triple seven four five six.",
        ]:
            with self.subTest(line):
                call = self.talk("I lost my backpack on Line 2.", line)
                self.assertIn("personal details", call.last_reply)
                self.assertEqual(call.notes, "")
        call = self.talk(BAG, "It has the number twenty three on it.")
        self.assertIn("twenty three", call.notes)

    def test_the_callers_own_word_for_the_item(self):
        for first, line, label in [
            ("black cap on Bus 38", "Sorry, the cap is blue, not black.", "blue hat"),
            (
                "black hoodie on Bus 38",
                "Actually the hoodie is dark blue, not black.",
                "blue jacket",
            ),
            (
                "blue rucksack on Bus 38",
                "Sorry, the rucksack is green, not blue.",
                "green backpack",
            ),
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(f"I left my {first}.", line).label, label)
        for line, label in [
            ("I left my cap on Line 1. The cap is green with a white logo.", "green hat"),
            ("I left my cap on Line 1, the cap is black with a red logo.", "black hat"),
            ("I left my cap on Bus 12, it's red.", "red hat"),
            ("I left my raincoat on Bus 12, it's yellow.", "yellow jacket"),
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(line).label, label)

    def test_the_callers_word_is_not_replaced_by_the_denied_one(self):
        for first, line, word in [
            ("shopping trolley on Bus 38", "No, not a suitcase, a shopping trolley.", "trolley"),
            ("raincoat on Bus 12", "It's a raincoat, not a jacket.", "raincoat"),
            ("cap on Line 1", "No, it's a cap, not a hat.", "cap"),
        ]:
            with self.subTest(line):
                self.assertIn(word, self.talk(f"I left my {first}.", line).notes)

    def test_a_part_or_a_case_is_not_the_whole_thing(self):
        for line, item in [
            ("I lost my dog leash on Line 1.", "dog leash"),
            ("I left my violin bow on Line 1.", "violin bow"),
            ("I left my cat carrier on Bus 12, it's red.", "cat carrier"),
            ("I lost my camera lens on Line 2.", "camera lens"),
            ("I left my bike lock on Line 1.", "bike lock"),
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(line).item, item)

    def test_what_is_said_about_the_second_item_is_kept(self):
        call = self.talk(
            "I lost my umbrella and my gloves on Line 2.",
            "Skip.",
            "Yes.",
            "And the gloves are grey wool, also on Line 2.",
        )
        self.assertEqual((call.item, call.color, call.route), ("gloves", "gray", "Line 2"))
        self.assertIn("wool", call.notes)
        call = self.talk("I lost my keys on Line 5, the keys have a red tag and a bottle opener.")
        self.assertEqual((call.label, call.notes), ("keys", "a red tag and a bottle opener"))

    def test_the_waiting_item_is_not_mixed_into_this_report(self):
        call = self.talk("I left my charger and my hoodie on Line 2.", "The hoodie is green.")
        self.assertEqual((call.label, call.notes), ("charger", ""))
        self.assertIn("charger first", call.last_reply)

    def test_a_bus_number_at_the_bag_question(self):
        call = self.talk(
            "I lost my bag on the bus, I'm not sure which one.",
            "Maybe the 12? Or the 38. I think the 38.",
        )
        self.assertEqual(call.route, "Bus 38")
        call = self.talk(
            "Oh hello, I left my knitting on the bus.",
            "What was it now, the number 12, yes, the 12.",
        )
        self.assertEqual(call.route, "Bus 12")

    def test_the_rest_of_the_description_is_kept(self):
        for first, line, label, words in [
            ("tripod on Line 1", "Black, one leg is loose.", "black tripod", "one leg is loose"),
            ("hat on Line 1", "It is beige. Bucket hat.", "beige hat", "Bucket hat"),
            ("suitcase on Bus 3", "It's a tartan one, with a wobbly wheel.", "suitcase", "tartan"),
        ]:
            with self.subTest(line):
                call = self.talk(f"I left my {first}.", line)
                self.assertEqual(call.label, label)
                self.assertIn(words, call.notes)
        call = self.talk("I lost my backpack on Line 2.", "Color green, there is a rainbow badge.")
        self.assertEqual(call.label, "green backpack")

    def test_more_questions_with_an_answer(self):
        self.assertIn(QUESTION, self.talk(HAT, "What have you got so far?").last_reply)
        self.assertNotIn("can’t answer", self.talk(HAT, "What have you got so far?").last_reply)
        self.assertIn(
            "does not store your phone number",
            self.talk(HAT, "Do you keep my phone number?").last_reply,
        )
        self.assertIn(
            "timetable", self.talk("Hi, when does the next Line 1 train leave?").last_reply
        )

    def test_a_remark_is_no_description(self):
        self.stays(
            HAT,
            [
                "I have to ask my wife first.",
                "I have no time for this.",
                "There is no reason to file it.",
            ],
            notes="",
        )

    def test_a_time_is_no_line(self):
        for line in ["The 8:30 train.", "The 5:15 bus.", "The 8:42 train.", "The twelve thirty."]:
            with self.subTest(line):
                call = self.talk("I left my orange backpack on the train.", line)
                self.assertEqual((call.stage, call.route), ("route", ""), call.last_reply)
        call = self.talk("I lost my bag on the bus.", "Maybe the 12? Or the 38. I think the 38.")
        self.assertEqual((call.item, call.route), ("", "Bus 38"), call.last_reply)

    def test_a_question_is_not_a_find(self):
        for line in [
            "I lost my hat on Line 1, has it been found?",
            "I lost my hat on Line 1, was it found?",
            "I lost my hat on Line 1, has it turned up?",
        ]:
            with self.subTest(line):
                call = self.talk(line)
                self.assertEqual((call.item, call.route), ("hat", "Line 1"), call.last_reply)
                self.assertNotIn("Glad", call.last_reply)

    def test_found_one_but_not_the_other(self):
        for line, item in [
            ("I found my bag but not my phone.", "phone"),
            ("I found my gloves, but I can't find my hat.", "hat"),
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(line).item, item)

    def test_words_that_are_no_item(self):
        self.assertIn("staff", self.talk("I lost sight of my daughter.").last_reply)
        self.assertEqual(self.talk("The driver has it.").item, "")
        call = self.talk("I lost track of time and left my hat on Line 1.")
        self.assertEqual(call.item, "hat")

    def test_i_said_one_i_meant_another(self):
        call = self.talk("I lost my jacket on Line 1.", "I said jacket, I meant vest.")
        self.assertEqual(call.item, "vest")

    def test_no_need_to_file_is_no_mark(self):
        for line in ["Thanks, I don't have to file it.", "I do not have to report it."]:
            with self.subTest(line):
                call = self.talk(HAT, line)
                self.assertEqual((call.filed, call.clues), (0, []))
                call = self.talk(HAT, "Cancel.", line)
                self.assertEqual((call.stage, call.clues), ("cancelled", []))

    def test_a_brand_is_no_name(self):
        call = self.talk(
            "I lost my watch on Line 1.", "It's a Casio, my name's scratched on the back."
        )
        self.assertIn("Casio", " ".join(call.clues))

    def test_what_is_told_about_the_item_is_no_new_item(self):
        self.stays(
            "I lost my jacket on Line 1.",
            [
                "No, my jacket is really expensive.",
                "I said a jacket, I mean my jacket is really expensive.",
            ],
            item="jacket",
        )

    def test_a_name_after_the_word_name(self):
        for line in [
            "The name is Anna Smith.",
            "Name is Anna Smith.",
            "The name on it is Anna Smith.",
            "The name inside is Anna Smith.",
            "It has the name Anna Smith on it.",
            "There's a label with the name Anna Smith.",
            "There's a name tag with Anna Smith on it.",
            "First name Anna, last name Smith.",
            "The owner is Anna Smith.",
            "My wife's name is Anna Smith and it's hers.",
            "File it under the name Anna Smith.",
            "Anna Smith here.",
            "Anna Smith speaking.",
        ]:
            for first in (HAT, "I lost my backpack on Line 2."):
                with self.subTest(line, first=first):
                    call = self.talk(first, line)
                    self.assertNotRegex(f"{call.item} {call.clues}", "(?i)anna|smith")

    def test_a_brand_name_is_kept(self):
        for line, word in [
            ("The brand name is Samsonite.", "Samsonite"),
            ("It has the name of a band on it, Metallica.", "Metallica"),
        ]:
            with self.subTest(line):
                call = self.talk("I lost my backpack on Line 2.", line)
                self.assertIn(word, " ".join(call.clues))

    def test_no_name_is_seen_where_none_is(self):
        for line in ["It's here.", "Right here.", "Still here.", "Hello, still here."]:
            with self.subTest(line):
                self.assertNotIn("personal", self.talk(HAT, line).last_reply)
        call = self.talk(
            "I lost my book on Line 2.", "It's called Dune and my name is written inside."
        )
        self.assertIn("Dune", " ".join(call.clues))


# record: (first sentence, mark, "the ...", "a ...", with its color, item)
MARKED = {
    "B-024": (BAG, DINO, "dinosaur", "a dinosaur", "a green dinosaur", "backpack"),
    "B-036": (
        BAG,
        "It has a black guitar pin.",
        "guitar",
        "a guitar",
        "a black guitar",
        "backpack",
    ),
    "B-087": (
        "I left my black backpack on Line 1.",
        "There is a white moon patch on it.",
        "moon",
        "a moon",
        "a white moon",
        "backpack",
    ),
    "H-011": (
        "I lost my black headphones on Bus 12.",
        "There is red tape on the left ear cup.",
        "red tape",
        "red tape",
        "any red tape",
        "headphones",
    ),
    "U-053": (
        "I left my blue umbrella on Line 1.",
        "The handle is shaped like a duck.",
        "duck",
        "a duck",
        "a brown duck",
        "umbrella",
    ),
    "K-008": (
        "I lost my silver keys on Line 3.",
        "There is an Eiffel Tower keyring on them.",
        "Eiffel Tower",
        "an Eiffel Tower",
        "a little Eiffel Tower",
        "keys",
    ),
    "P-012": (
        "I lost my black phone on Line 3.",
        "It has a daisy sticker on the case.",
        "daisy",
        "a daisy",
        "a white daisy",
        "phone",
    ),
    "S-132": (
        "I left my red suitcase on Bus 7.",
        "There is a yellow ribbon tied to the handle.",
        "ribbon",
        "a ribbon",
        "a yellow ribbon",
        "suitcase",
    ),
    "W-031": (
        "I lost my brown wallet on Line 2.",
        "There is a small fox embossed in the corner.",
        "fox",
        "a fox",
        "a small fox",
        "wallet",
    ),
    "T-071": (
        "I left my white water bottle on Bus 12.",
        "It has a sticker of a purple mountain.",
        "mountain",
        "a mountain",
        "a purple mountain",
        "water bottle",
    ),
}


class TakenBack(Conversation):
    """A mark that the caller takes back no longer supports a possible match."""

    def after_mark(self, check, patterns):
        """Say each pattern after the mark of each of the ten records."""
        for code, (first, mark, the, a, colored, item) in MARKED.items():
            for pattern in patterns:
                line = pattern.format(the=the, a=a, colored=colored, item=item)
                with self.subTest(line, code=code):
                    call = self.talk(first, mark)
                    self.assertEqual((call.stage, call.lead), ("confirm", code))
                    known = call.label, call.route
                    reply = call.turn(line)
                    self.assertEqual((call.stage, call.label, call.route), ("confirm", *known))
                    check(call, reply)

    def drops(self, *patterns):
        def check(call, reply):
            self.assertIsNone(call.lead)
            self.assertNotIn("possible match", reply)
            self.assertGreater(len(call.clues), 1, "the remark is for staff")

        self.after_mark(check, patterns)

    def keeps(self, *patterns):
        self.after_mark(lambda call, reply: self.assertIsNotNone(call.lead), patterns)

    def test_the_lead_goes_with_its_mark(self):
        self.drops(
            "Actually, there is no {the}.",
            "No, it has no {the}.",
            "It doesn't have {a}.",
            "It doesn't have the {the} any more.",
            "It no longer has {a}.",
            "I don't think it has {a}.",
            "There isn't {a} on it.",
            "There isn't {colored} on it.",
            "There wasn't {colored}.",
            "There was never {a}.",
            "It has no tag and no {the}.",
            "There is no longer {a} on it.",
            "I don't think that {item} has {a}.",
            "in case it matters the {the} fell off",
        )

    def test_a_mark_that_is_gone_or_elsewhere(self):
        self.drops(
            "The {the} fell off.",
            "The {the} fell off and I never put it back on.",
            "The {the} started to fall off so I took it off.",
            "The {the}'s gone.",
            "I threw the {the} away.",
            "I had to take the {the} off.",
            "I took the {the} off last week.",
            "The {the} isn't there.",
            "The {the} is no longer there.",
            "The {the} isn't on this one.",
            "The {the} is not on the {item}.",
            "The {the} isn't on them.",
            "Sorry, the {the} is on my other bag.",
            "The {the} is on my other {item}.",
            "The {the} is on a different {item}.",
            "The {the} is on another {item}.",
            "The {the} is on my wife's {item}.",
            "There is no {the}. My other {item} has the {the}.",
        )

    def test_a_mark_that_was_a_mistake(self):
        self.drops(
            "I was wrong about the {the}.",
            "I made a mistake about the {the}.",
            "Forget the {the}.",
            "Ignore the {the}.",
            "The {the} was a mistake.",
            "The {the} isn't there, my mistake.",
        )

    def test_a_denial_beside_a_known_fact(self):
        for code, (first, mark, the, a, _, item) in MARKED.items():
            color, route = first.split()[3], first.rsplit(" ", 2)[1:]
            for line in [
                f"I was on {' '.join(route)[:-1]}, and the {the} fell off.",
                f"My {item} is {color}, there is no {the}.",
                f"I lost my {color} {item} without {a}.",
            ]:
                with self.subTest(line, code=code):
                    call = self.talk(first, mark)
                    known = call.label, call.route
                    call.turn(line)
                    self.assertEqual((call.label, call.route), known)
                    self.assertIsNone(call.lead)
                    self.assertGreater(len(call.clues), 1)

    def test_a_remark_that_confirms_the_mark(self):
        self.keeps(
            "No, the {the} is right there.",
            "no the {the} is right there",
            "no wait the {the} is right there",
            "no actually it has {a}",
            "no please don't lose the {the}",
            "no I'm sure about the {the}",
            "Don't forget the {the}.",
            "I'm not wrong about the {the}.",
            "There is no doubt about the {the}.",
            "I wouldn't recognize it without the {the}.",
            "I wouldn't forget the {the}.",
            "It's not an expensive {the}.",
            "There's no name on it, just the {the}.",
            "it has no name just {a}",
            "it doesn't have a tag only the {the}",
            "no marks other than the {the}",
            "it has no lock it has {a}",
            "I never go anywhere without that {the}.",
        )

    def test_a_remark_about_a_detail_of_the_mark(self):
        self.keeps(
            "There's also a scratch.",
            "i got off and then it was gone it has {a} on it",
            "It has no name on it.",
            "There is no writing on the {the}.",
            "There's no tag next to the {the}.",
            "The tag next to the {the} fell off.",
            "The paint on the {the} came off.",
            "Some of the {the} came off.",
            "It's not a big {the}.",
            "The {the} isn't attached very well.",
            "The {the} is not attached to the front pocket, it's on the side.",
            "It's not a very good {the}.",
            "I don't have a photo of the {the}.",
            "I don't remember where the {the} came from.",
        )

    def test_worry_about_the_mark(self):
        self.keeps(
            "I hope nobody took the {the} off.",
            "I'm worried the {the} fell off.",
            "If the {the} fell off, please tell me.",
            "Please make sure nobody took the {the} off.",
            "Please don't lose the {the}.",
            "The {the} never came off.",
            "The {the} hasn't fallen off.",
            "The {the} doesn't come off.",
            "I never took the {the} off.",
            "The {the} almost fell off.",
            "The {the} has lost one eye.",
            "The {the} came off but I put it back on.",
        )

    def test_the_lost_item_is_not_its_mark(self):
        self.keeps(
            "The one with the {the} is gone.",
            "The {item} with the {the} is missing.",
            "The {item} with the {the} fell off the seat.",
            "I lost it with the {the} on it.",
        )
        call = self.talk(BAG, DINO, "My backpack with the dinosaur is gone.")
        self.assertEqual(call.lead, "B-024")
        self.assertNotIn("gone", call.notes)
        call = self.talk("My orange backpack with the green dinosaur is missing.", "Line 2.")
        self.assertEqual((call.lead, call.notes), ("B-024", "the green dinosaur"))

    def test_a_remark_that_may_mean_the_mark_reaches_staff(self):
        for line in [
            "Actually it fell off.",
            "I took it off.",
            "I took that off last week.",
            "Actually it's not there anymore.",
            "Actually that's not on it.",
        ]:
            with self.subTest(line):
                call = self.talk(BAG, DINO, line)
                self.assertEqual(call.stage, "confirm")
                self.assertIn(line.strip("."), call.notes)

    def test_a_mark_that_is_said_to_be_a_sticker(self):
        first, mark, *_ = MARKED["T-071"]
        for line in [
            "The sticker of the mountain peeled off.",
            "The picture of the mountain is gone.",
        ]:
            with self.subTest(line):
                call = self.talk(first, mark, line)
                self.assertIsNone(call.lead)
                self.assertIn(line.strip("."), call.notes)

    def test_a_mark_that_left_its_part_of_the_item(self):
        lost = "I lost my black headphones on Bus 12."
        for line in [
            "The red tape came off the left ear.",
            "the red tape has come off the ear cup",
        ]:
            with self.subTest(line):
                self.assertIsNone(self.talk(lost, "red tape on them", line).lead)

    def test_a_remark_about_the_mark_reaches_staff(self):
        for line in [
            "I moved the dinosaur to my jacket.",
            "I decided to take the dinosaur off.",
            "I gave the dinosaur to my niece.",
            "I don't see a dinosaur on it.",
            "No, it's a guitar pin.",
        ]:
            with self.subTest(line):
                call = self.talk(BAG, DINO, line)
                self.assertEqual(call.label, "orange backpack")
                self.assertIn(line.strip(".").split(", ")[-1], call.notes)

    def test_a_mark_with_the_name_of_a_thing(self):
        first, mark, *_ = MARKED["B-036"]
        for line in ["No guitar.", "It is orange, no guitar.", "It's plain, no guitar."]:
            with self.subTest(line):
                call = self.talk(first, mark, line)
                self.assertEqual((call.label, call.lead), ("orange backpack", None))
                self.assertIn("no guitar", call.notes.lower())
        call = self.talk(BAG, DINO, "Sorry, it's a dog, not a dinosaur.")
        self.assertEqual((call.label, call.lead), ("orange backpack", None))
        for line in ["I can't believe I lost the guitar pin.", "I lost my guitar pin with it."]:
            with self.subTest(line):
                self.assertEqual(self.talk(first, mark, line).label, "orange backpack")

    def test_a_mark_may_come_back(self):
        self.assertEqual(self.talk(BAG, DINO, "no just the dinosaur").lead, "B-024")
        call = self.talk(BAG, DINO, "It has no dinosaur.", "Oh wait, it has a green dinosaur.")
        self.assertEqual(call.lead, "B-024")

    def test_a_corrected_report_loses_the_lead(self):
        for line in [
            "Actually, there is no dinosaur on it.",
            "I made a mistake, there is no dinosaur.",
            "I was wrong about the dinosaur, actually.",
        ]:
            with self.subTest(line):
                call = self.talk(BAG, DINO, "Yes.", line, "New report", "Yes.")
                self.assertEqual(call.filed, 2, call.replies)
                self.assertIsNone(call.lead)
                self.assertIn("dinosaur", call.clues[-1])
                self.assertEqual(len(call.clues), 2)
        for line in ["The dinosaur fell off.", "I was wrong about the dinosaur."]:
            with self.subTest(line):
                call = self.talk(BAG, DINO, "Yes.", "I need to correct my report.", "Yes.")
                call.turn(line)
                call.turn("Yes, please.")
                self.assertEqual((call.filed, call.lead), (2, None))
                self.assertIn(line.strip("."), call.notes)

    def test_a_thing_named_after_a_mistake(self):
        for line, label in [
            ("I lost my god of war figurine on Line 2.", "god of war figurine"),
            ("I lost my bad weather jacket on Line 2.", "bad weather jacket"),
        ]:
            with self.subTest(line):
                self.assertIn(label, " ".join([self.talk(line).label, self.talk(line).notes]))
        self.assertIn("mistakes", self.talk("I lost my mistakes notebook on Line 2.").notes)

    def test_my_mistake_is_no_lost_thing(self):
        for line in ["Sorry, my mistake.", "My bad.", "My mistake, there is no dinosaur."]:
            with self.subTest(line):
                call = self.talk(BAG, DINO, line)
                self.assertEqual((call.label, call.route), ("orange backpack", "Line 2"))
                self.assertIn("dinosaur", call.notes)

    def test_a_telephone_number_is_no_reference(self):
        for text in ["my telephone number is 9123 4567", "check my landline 91234567"]:
            self.assertEqual(say.reference_in(text, asked=True), "")
        text = "i reported it by telephone my reference is 25623406"
        self.assertEqual(say.reference_in(text), "25623406")


class WhatIsGone(Conversation):
    """The thing that is missing is the subject of the sentence, not the last thing named."""

    def test_an_item_with_something_is_gone(self):
        for line, label, notes in [
            ("My backpack with my laptop is gone.", "backpack", "my laptop"),
            ("My backpack with my laptop in it was stolen.", "backpack", "my laptop in it"),
            ("My wallet with my credit card has been stolen.", "wallet", "my credit card"),
            ("My wallet with my bus pass is missing.", "wallet", "my bus pass"),
            ("My suitcase with all my shoes is missing.", "suitcase", "all my shoes"),
            (
                "My purse with my phone and my keys is gone.",
                "handbag",
                "purse; my phone and my keys",
            ),
            ("I think my backpack with my laptop was stolen.", "backpack", "my laptop"),
            ("My ukulele with my name tag is gone.", "ukulele", "my name tag"),
            ("I got off and now my wallet with the fox is gone.", "wallet", "the fox"),
            ("My orange backpack with a guitar pin is gone.", "orange backpack", "a guitar pin"),
            (
                "My black phone with the daisy sticker is missing since yesterday.",
                "black phone",
                "the daisy sticker",
            ),
            (
                "My red suitcase with a yellow ribbon on the handle has been missing since Monday.",
                "red suitcase",
                "a yellow ribbon on the handle",
            ),
            (
                "My phone with a black leather case has been missing since this morning.",
                "phone",
                "a black leather case",
            ),
            (
                "My black phone with the daisy sticker is missing. I was on Line 3.",
                "black phone",
                "the daisy sticker",
            ),
        ]:
            with self.subTest(line):
                call = self.talk(line)
                self.assertEqual((call.label, call.notes), (label, notes), call.last_reply)

    def test_the_last_thing_is_gone_where_it_is_the_subject(self):
        for line, label in [
            ("I was on the bus with my friend and my phone was gone.", "phone"),
            ("I got off the train with my bag but my keys were gone.", "keys"),
            ("I was in my office with my laptop and my wallet was stolen.", "wallet"),
            ("My keys were gone.", "keys"),
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(line).item, label)

    def test_a_missing_part_stays_in_the_note(self):
        for line, notes in [
            (
                "I left my red suitcase on Line 9, it has a scratch and one wheel is missing.",
                "a scratch and one wheel is missing",
            ),
            (
                "I left my orange backpack on Line 2, it had a green dinosaur but it is gone.",
                "a green dinosaur but it is gone",
            ),
        ]:
            with self.subTest(line):
                call = self.talk(line)
                self.assertEqual((call.notes, call.lead), (notes, None))


class SelfCorrection(Conversation):
    def test_a_correction_after_an_apology(self):
        for said, label in [
            ("sorry, my bad, it's a blue scarf", "blue scarf"),
            ("Sorry, my mistake, it's a blue scarf.", "blue scarf"),
            ("no, my mistake, it is a hat", "hat"),
            ("sorry, my fault, it's a hat", "hat"),
            ("My apologies, it's a hat.", "hat"),
            ("My mistake, it was a brown handbag, not a scarf.", "brown handbag"),
            ("Sorry, my mistake, my scarf is black.", "black scarf"),
            ("Sorry, my mistake, a hat.", "hat"),
            ("Actually, my mistake, black, not green.", "black scarf"),
            ("my goodness, it was a brown handbag, not a scarf", "brown handbag"),
            ("oh my god it was a brown handbag, not a scarf", "brown handbag"),
        ]:
            for before in (["I lost my green scarf on Line 9."], ["I lost my green scarf."]):
                with self.subTest(said, before=before):
                    self.assertEqual(self.talk(*before, said).label, label)
        call = self.talk(
            "I lost my green scarf on Line 9.", "Yes.", "sorry, my mistake, it was a hat"
        )
        call.turn("Yes.")
        call.turn("Yes.")
        self.assertEqual((call.filed, call.label), (2, "hat"))

    def test_one_correction_is_no_route(self):
        call = self.talk(*MARKED["S-132"][:2], "One correction, there's no ribbon on it.")
        self.assertEqual((call.route, call.lead), ("Bus 7", None))
        call = self.talk(*MARKED["S-132"][:2], "One correction, the suitcase is blue.")
        self.assertEqual((call.label, call.route), ("blue suitcase", "Bus 7"))

    def test_the_color_of_a_part(self):
        for code, line in [
            ("S-132", "The ribbon isn't red, it's yellow."),
            ("S-132", "The wheels aren't black, they're white."),
            ("P-012", "The case is actually white."),
            ("S-132", "The ribbon is actually yellow."),
            ("S-132", "It's yellow, the ribbon, not the suitcase."),
            ("S-132", "It's not a red ribbon, it's yellow."),
            ("T-071", "It's not a blue mountain, it's purple."),
            ("K-008", "The Eiffel Tower isn't silver, it's brown."),
            ("B-036", "The guitar isn't brown, it's black."),
        ]:
            with self.subTest(line):
                first, mark, *_ = MARKED[code]
                before = self.talk(first, mark).label
                self.assertEqual(self.talk(first, mark, line).label, before)
        self.assertEqual(
            self.talk(BAG, DINO, "The backpack is actually blue.").label, "blue backpack"
        )
        call = self.talk("I lost my umbrella on Line 1.", "Black, the handle is broken.")
        self.assertEqual(call.label, "black umbrella")

    def test_a_neutral_color_keeps_the_lead(self):
        first, mark, *_ = MARKED["S-132"]
        for line in ["It has black wheels.", "It has a white name tag."]:
            with self.subTest(line):
                self.assertEqual(self.talk(first, mark, line).lead, "S-132")
        self.assertIsNone(self.talk(first, mark, "The ribbon is orange.").lead)

    def test_the_story_of_an_item_changes_nothing(self):
        call = self.talk("I lost my hat on Line 1.", "cancel", "It was a gift.")
        self.assertEqual(call.stage, "cancelled")
        call = self.talk("I lost my hat on Line 1.", "yes", "It was a gift from my mother.")
        self.assertIn("Your report is filed", call.last_reply)

    def test_a_list_of_what_was_not_inside(self):
        call = self.talk(BAG, DINO, "no books, no laptop, just clothes")
        self.assertEqual(call.label, "orange backpack")
        self.assertEqual(self.talk(BAG, DINO, "no, no, it's a laptop").item, "laptop")

    def test_a_route_that_somebody_else_remembers(self):
        for line in [
            "no, my husband says it was Line 1",
            "my wife says Line 1",
            "he says it was Line 1",
            "my ticket says Line 1",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(BAG, DINO, line).route, "Line 1")
                self.assertEqual(self.talk("I left my orange backpack.", line).route, "Line 1")
        call = self.talk(BAG, "the sticker says Line 1")
        self.assertEqual(call.route, "Line 2")

    def test_a_mark_and_a_missing_part(self):
        call = self.talk(
            "I left my red suitcase on Bus 7, it has a yellow ribbon and one wheel is missing"
        )
        self.assertEqual(call.lead, "S-132")

    def test_small_talk_is_no_lost_thing(self):
        for line in [
            "sorry, my English is bad",
            "sorry, my dog is barking",
            "sorry, my battery is low",
            "sorry, my connection is bad",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(BAG, DINO, line).label, "orange backpack")


class WithoutPunctuation(Conversation):
    """What speech recognition writes down: no commas, no stops, and a color anywhere."""

    def check(self, cases, **want):
        for lines, label, *route in cases:
            with self.subTest(lines):
                call = self.talk(*([lines] if isinstance(lines, str) else lines))
                self.assertEqual([call.label, call.route][: 1 + len(route)], [label, *route])

    def test_the_route_after_then_is_where_it_was_left(self):
        self.check(
            [
                ("i was on line 3 and then i left my gray scarf on bus 9", "gray scarf", "Bus 9"),
                (
                    ["black umbrella", "I took Line 2, then I left it on bus 4."],
                    "black umbrella",
                    "Bus 4",
                ),
                (
                    ["black umbrella", "line 2 and then i forgot it on bus 4"],
                    "black umbrella",
                    "Bus 4",
                ),
                ("I lost my hat on Line 3 and then took bus 9.", "hat", "Line 3"),
                ("I was on Line 3, left my hat there, then changed to bus 9.", "hat", "Line 3"),
            ]
        )

    def test_the_place_where_it_was_kept_is_no_lost_thing(self):
        self.check(
            [
                ("My black wallet was in my pocket and it fell out on Line 1.", "black wallet"),
                ("My keys were in my jacket pocket and they fell out on Line 3.", "keys"),
                ("my keys were in my pocket and fell out on line 3", "keys"),
                ("the keys were in the pocket of my jacket and fell out on line 3", "keys"),
                ("my black phone was in my coat and it fell out on line 3", "black phone"),
                ("i had my black phone in my pocket and it slipped out on line 3", "black phone"),
                ("my glasses were in my shirt pocket and fell out on bus 7", "glasses"),
                ("black wallet it was in my jacket and it fell out on line 1", "black wallet"),
                (
                    "my black gloves were on top of my backpack and fell off on line 2",
                    "black gloves",
                ),
                ("i lost my retainer in a blue box on line 1", "retainer"),
                ("my retainer in a blue box line 1", "retainer"),
                ("i lost my gym bag with a blue box on line 1", "gym bag"),
                ("I looked in my bag and my phone was gone, Line 2", "phone"),
                ("I had a tablet in my backpack and the backpack is gone, Line 2", "backpack"),
                ("I left it in my backpack on Line 2.", "backpack"),
                (
                    "I was working on my laptop on Line 3, answered the phone, and got off.",
                    "laptop",
                ),
                ("I was on my phone and then it slipped down on Line 2.", "phone"),
            ]
        )

    def test_a_color_that_trails(self):
        self.check(
            [
                ("i lost my backpack its orange line 2", "orange backpack", "Line 2"),
                ("i left my handbag on line 1 it is brown leather", "brown handbag"),
                ("i left my headphones on bus 12 theyre black", "black headphones"),
                ("i lost my gloves on tram 6 they are grey", "gray gloves"),
                ("i left my jacket black leather on line 2", "black jacket"),
                ("i left my jacket on bus 3 it is blue denim", "blue jacket"),
                ("i lost my scarf on line 1 it is dark red wool", "red scarf"),
                ("umbrella line 3 green", "green umbrella", "Line 3"),
                ("black head phones bus 12", "black headphones", "Bus 12"),
                ("i left my suitcase on line 2 its big and black", "black suitcase"),
                ("i lost my glasses on line 1 they have black frames", "black glasses"),
                ("keys line three silver", "silver keys", "Line 3"),
                ("i lost my hat its green line 2 this morning", "green hat", "Line 2"),
                (["it was on line 2", "my backpack an orange one"], "orange backpack"),
                ("A backpack, sort of orange, on Line 2.", "orange backpack"),
                ("Headphones. Black over-ear ones. Bus 12.", "black headphones"),
                ("My grandma's glasses, red frames, bus 11.", "red glasses"),
                ("i lost my backpack on the orange line", "backpack"),
                ("I lost my backpack, it has an orange strap, line 2.", "backpack"),
                ("I lost my umbrella, my coat is green, line 2", "umbrella"),
            ]
        )

    def test_the_whole_thing_again(self):
        jacket, umbrella = "black jacket line 1", "black umbrella line 2"
        self.check(
            [
                (
                    [jacket, "wait let me say it again green jacket line 3"],
                    "green jacket",
                    "Line 3",
                ),
                (
                    [jacket, "Wait, let me say it again. Green jacket, Line 3."],
                    "green jacket",
                    "Line 3",
                ),
                (
                    [jacket, "thats not right its a green jacket on line 3"],
                    "green jacket",
                    "Line 3",
                ),
                ([jacket, "you got that wrong green jacket line 3"], "green jacket", "Line 3"),
                ([umbrella, "let me start again blue umbrella line 1"], "blue umbrella", "Line 1"),
                (
                    [umbrella, "thats wrong it was a blue umbrella on line 1"],
                    "blue umbrella",
                    "Line 1",
                ),
                ([umbrella, "sorry blue its a blue umbrella"], "blue umbrella", "Line 2"),
                (["silver laptop tram 2", "wrong color its black"], "black laptop", "Tram 2"),
                (
                    ["red backpack bus 7", "actually its a suitcase a small red suitcase"],
                    "red suitcase",
                ),
                (["red backpack bus 7", "actually its a suitcase a blue one"], "blue suitcase"),
                (["yellow raincoat line 5", "a raincoat"], "yellow jacket"),
            ]
        )
        self.assertEqual(self.talk(jacket, "wait").label, "black jacket")

    def test_no_mark_on_the_other_side(self):
        lost, tape = "Black headphones, bus 12.", "Red tape on the left ear cup."
        for line in [
            "The right one is fine, no tape there.",
            "There is no tape on the right side.",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(lost, tape, line).lead, "H-011")
        self.assertIsNone(self.talk(lost, tape, "There is no tape on the left side.").lead)

    def test_another_mark_instead(self):
        for lost, wrong, line, code in [
            ("black phone line 3", "a rose sticker", "not a rose a daisy", "P-012"),
            ("black phone line 3", "a rose sticker", "sorry its a daisy", "P-012"),
            ("black phone line 3", "a rose sticker", "its a daisy not a rose", "P-012"),
            ("brown wallet line 2", "a dog stamped on it", "not a dog a fox", "W-031"),
            (
                "orange backpack line 2",
                "theres a crocodile on the zipper",
                "its not a crocodile its a dinosaur",
                "B-024",
            ),
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(lost, wrong, line).lead, code)

    def test_the_color_of_the_mark_instead(self):
        call = self.talk("red suitcase bus 7", "a green ribbon", "its yellow not green")
        self.assertEqual(call.label, "red suitcase")
        self.assertIn("yellow", call.notes)


class PlainFallback(Conversation):
    """When no exact rule fits, the plain reading of a color, a correction or a route is used."""

    JACKET, RED_CASE = "I left my blue jacket on Line 2.", "I left my red suitcase on Bus 7."

    def check(self, cases):
        for lines, label, *rest in cases:
            with self.subTest(lines):
                call = self.talk(*([lines] if isinstance(lines, str) else lines))
                self.assertEqual(
                    [call.label, call.route, call.lead][: 1 + len(rest)], [label, *rest]
                )

    def test_a_color_in_running_speech(self):
        self.check(
            [
                ("i left my jacket on bus five its black its got a hood", "black jacket", "Bus 5"),
                (
                    "i left my umbrella on line one its black its got a duck handle",
                    "black umbrella",
                    "Line 1",
                    None,
                ),
                ("i left my jacket on bus five its black do you have it", "black jacket"),
                (
                    "i lost my wallet on line two brown um it has a fox on it",
                    "brown wallet",
                    "Line 2",
                    "W-031",
                ),
                ("i left my backpack on line one this morning black", "black backpack"),
                (
                    "hi i think i left my jacket on line three like a black leather one",
                    "black jacket",
                ),
                ("My boy left his baseball cap on Line 2, a white cap.", "white hat"),
                ("I lost my keys on Line 2. They're gold colored.", "gold keys"),
                ("I left my handbag on Line 1. It's a brown bag.", "brown handbag"),
                ("a brown no black jacket line one", "black jacket"),
                (["i left my charger and my hoodie on line 2", "the hoodies green"], "charger"),
                ("its a blue no black backpack with a white moon line one", "black backpack"),
                ("I lost a blue scarf, well, green really, on Line 1.", "green scarf"),
                (
                    ["i lost my wallet and my phone", "just the wallet for now its brown"],
                    "brown wallet",
                ),
                ("I lost my scarf on Line 1. It's cream, well, white really.", "white scarf"),
                ("its orange my backpack and theres a dinosaur on it line two", "orange backpack"),
                ("its red the jacket and i was on bus nine", "red jacket"),
                ("i left my jacket on line three its a black puffer one", "black jacket"),
                ("i left my jacket on line one its blue well no black", "black jacket"),
                ("i left my scarf on line two its pink or red more like red", "red scarf"),
                ("I lost a scarf on Line 1. It's blue. Well, more green actually", "green scarf"),
                ("I left my notebook on Tram 6, black cover.", "black book"),
                (
                    "My father left his walking stick on Line 1. It's brown wood.",
                    "brown walking stick",
                ),
                (
                    "My laptop was in a red bag, the laptop itself is black, I left it on Bus 7.",
                    "black laptop",
                ),
                ("I lost my ring on Line 2, I took it off to put on hand cream.", "ring"),
                (
                    "I lost my phone on Line 3, it's black. Actually, white tape on the back.",
                    "black phone",
                ),
                ("I left my jacket on Bus 5, it has a red lining and a white zip.", "jacket"),
                ("i left my suitcase on bus 7 my wife has a green one", "suitcase"),
                ("i lost my hat on the green line", "hat"),
            ]
        )

    def test_a_correction_with_a_mark_in_the_same_breath(self):
        self.check(
            [
                (
                    "i lost my wallet no sorry my phone on line three its black it has a daisy sticker",
                    "black phone",
                    "Line 3",
                    "P-012",
                ),
                (
                    "i left my backpack on line one no wait line two its orange with a green dinosaur on the zipper",
                    "orange backpack",
                    "Line 2",
                    "B-024",
                ),
                (
                    "I left my red suitcase on Bus 6, sorry, Bus 7, with a yellow ribbon on the handle.",
                    "red suitcase",
                    "Bus 7",
                    "S-132",
                ),
            ]
        )
        call = self.talk("i left my jacket on bus four i mean bus five its black it has a hood")
        self.assertEqual((call.label, call.route, call.notes), ("black jacket", "Bus 5", "a hood"))

    def test_a_color_corrected_in_other_words(self):
        self.check(
            [
                ([self.JACKET, line], f"{color} jacket", "Line 2")
                for line, color in [
                    ("Actually my husband says it was green.", "green"),
                    ("Sorry, I meant to say green.", "green"),
                    ("Sorry, I should have said green.", "green"),
                    ("Actually mine was green.", "green"),
                    ("Sorry, I've just checked and it's black.", "black"),
                    ("No, sorry, I took the black one today.", "black"),
                    ("No, wait, I was wearing the red one.", "red"),
                    ("Wait, the blue one is here at home. It was the black one.", "black"),
                    ("Sorry, no, the blue one is my husband's. Mine is black.", "black"),
                    ("Sorry, the one I lost is green.", "green"),
                    ("Sorry, the jacket I lost was the green one.", "green"),
                    ("Sorry, that's my other jacket. This one's brown.", "brown"),
                    ("No, sorry, that's my other one, this one is brown.", "brown"),
                    ("Sorry, I meant to say green, not blue.", "green"),
                    ("Actually I had the green one with me.", "green"),
                    # about something else
                    ("Actually it has a green zip.", "blue"),
                    ("Sorry, my dog has a green collar.", "blue"),
                    ("Actually the buttons are white.", "blue"),
                ]
            ]
        )

    def test_a_route_that_is_said(self):
        self.check(
            [
                ([self.JACKET, line], "blue jacket", route)
                for line, route in [
                    ("Sorry, I meant to say Bus 14.", "Bus 14"),
                    ("No, I'm saying Line 3.", "Line 3"),
                    ("My wife is saying it was Line 3.", "Line 3"),
                    ("Sorry, my colleague says it was Line 1.", "Line 1"),
                    ("Sorry, my ticket says Line 3.", "Line 3"),
                    ("The lady next to me says it was Line 3.", "Line 3"),
                    ("Everyone here is saying it was Line 3.", "Line 3"),
                    ("Sorry, she now says it was Line 3.", "Line 3"),
                    ("What I'm saying is Line 3, not Line 2.", "Line 3"),
                    ("Wait, it says here Line 3.", "Line 3"),
                    ("Sorry, I'm looking at my ticket, it says Line 3.", "Line 3"),
                    ("It has a sticker that says Line 3.", "Line 2"),
                    ("There is a label on it, it says Line 3.", "Line 2"),
                ]
            ]
            + [("I lost white gloves, Line two, two.", "white gloves", "Line 2")]
        )

    def test_what_it_fell_out_of(self):
        self.check(
            [
                (
                    "My phone dropped out of my jacket on Line 1. It's black.",
                    "black phone",
                    "Line 1",
                ),
                ("My keys dropped out of my backpack on Line 3.", "keys", "Line 3"),
                (
                    "I left my gym bag on Line 2, it's black, and my towel is in it.",
                    "black gym bag",
                    "Line 2",
                ),
                ("I dropped my hat on Line 2.", "hat", "Line 2"),
            ]
        )

    def test_the_mark_in_other_words(self):
        bag = "I left my orange backpack on Line 2."
        self.check(
            [
                ([bag, line], "orange backpack", "Line 2", lead)
                for line, lead in [
                    ("What makes it special is the dinosaur on the zipper.", "B-024"),
                    ("What I remember is a little dinosaur on the zipper.", "B-024"),
                    ("How do I describe it, there's a dinosaur on the zipper.", "B-024"),
                    (
                        "What makes it special... my son clipped a plastic dinosaur on the zipper.",
                        "B-024",
                    ),
                    ("Dinosaur, green.", "B-024"),
                    ("There's a guitar pin on it and my laptop inside.", "B-036"),
                    ("The tag came off so I put a dinosaur keychain on it instead.", "B-024"),
                    ("A dinosaur keychain, one of its legs is missing.", "B-024"),
                    ("There was a dinosaur on it but somebody stole it.", None),
                    ("There was a dinosaur on it, but it got stolen.", None),
                    ("It had a dinosaur on it but he lost it at school.", None),
                    ("There was a dinosaur on it but he gave it to a friend.", None),
                    ("There was a dinosaur keychain on it but my son took it off.", None),
                    (
                        "The dinosaur keychain was stolen a while ago, so now there's nothing on it.",
                        None,
                    ),
                ]
            ]
        )

    def test_the_color_of_the_mark_does_not_repaint_the_item(self):
        for lines, label in [
            (
                [self.RED_CASE, "There's a ribbon.", "Actually mine is yellow, the ribbon."],
                "red suitcase",
            ),
            (
                [
                    self.RED_CASE,
                    "A yellow ribbon.",
                    "My wife's suitcase has a blue ribbon, mine is yellow.",
                ],
                "red suitcase",
            ),
            (
                [
                    "I lost my white water bottle on Bus 12.",
                    "A mountain.",
                    "The mountain has no snow, just purple.",
                ],
                "white water bottle",
            ),
        ]:
            with self.subTest(lines):
                self.assertEqual(self.talk(*lines).label, label)
        bag, dinosaur = "I left my orange backpack on Line 2.", "A dinosaur on the zipper."
        call = self.talk(
            bag, dinosaur, "I have the dinosaur right here so it's not on the backpack."
        )
        self.assertIsNone(call.lead)

    def test_the_carrier_of_the_mark_is_gone(self):
        lost, daisy = "I lost my black phone on Line 3.", "There's a daisy sticker on the case."
        for line in [
            "No wait, I peeled that off, there's no sticker anymore.",
            "Actually no, there's no sticker, sorry.",
            "Actually I took that sticker off.",
        ]:
            with self.subTest(line):
                self.assertIsNone(self.talk(lost, daisy, line).lead)
        for line in [
            "There's no other sticker on it.",
            "There's no rose sticker on it.",
            "It's not a sticker, the daisy is printed on.",
        ]:
            with self.subTest(line):
                self.assertEqual(self.talk(lost, daisy, line).lead, "P-012")
