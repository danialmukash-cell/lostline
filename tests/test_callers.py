"""Mistakes that new test callers and a reviewer found after the first fixes, in two rounds."""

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
