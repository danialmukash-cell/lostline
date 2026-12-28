"""Mistakes that independent test callers found. Each one is a conversation from their notes."""

import time

from support import BAG, DINO, QUESTION, Conversation

from agent import phrases as say


class LongLines(Conversation):
    def test_repeated_words_do_not_stall_the_server(self):
        for words, end in [
            ("bye ", "x"),
            ("it was ", "x"),
            ("please ", "x"),
            ("thank you ", "x"),
            ("thats all ", "x"),
            ("just skip ", "x"),
            ("navy blue ", "x umbrella"),
            ("wait ", "x"),
            ("no thank you ", "x"),
            ("on the ", "x"),
            ("sorry again ", "x"),
            ("and my ", "x"),
            ("two ", "x"),
        ]:
            line = words * ((390 - len(end)) // len(words)) + end
            for lines in ([], ["I left my orange backpack."], [BAG], [BAG, "skip"]):
                with self.subTest(words, stage=len(lines)):
                    call = self.talk(*lines)
                    started = time.perf_counter()
                    call.turn(line)
                    self.assertLess(time.perf_counter() - started, 1)


class SecondItem(Conversation):
    def test_a_second_item_waits_for_its_own_report(self):
        for phrase in [
            "And my gloves too.",
            "I also lost my gloves.",
            "Yes please, and I also lost my gloves.",
            "Yes. Oh and also my gloves.",
            "yes and my gloves too",
        ]:
            with self.subTest(phrase):
                call = self.talk("I left my black umbrella on Line 2.", phrase)
                self.assertEqual(call.label, "black umbrella")
                self.assertIn("One item per report", call.replies[-1])
                while call.stage != "done":
                    call.turn("Yes.")
                self.assertEqual(self.rows(call)[0][:2], ("black umbrella", "Line 2"))
                self.assertIn("gloves", call.last)

    def test_polite_ways_to_go_on_with_the_next_item(self):
        for phrase in [
            "Okay, new report please.",
            "And now the wallet please.",
            "The wallet.",
            "I want to report another item.",
            "Yes, new report.",
        ]:
            with self.subTest(phrase):
                call = self.talk("I lost my black phone and my wallet on Line 2.", "Yes.")
                self.assertEqual(call.stage, "done")
                call.turn(phrase)
                self.assertEqual((call.item, call.route), ("wallet", "Line 2"), call.last)

    def test_every_item_of_a_list_is_remembered(self):
        call = self.talk("I lost my black phone, my wallet and my keys on Line 2.")
        self.assertEqual(call.item, "phone")
        self.assertIn("One item per report", call.replies[-1])
        call.turn("Yes.")
        self.assertEqual(call.view()["next"], "wallet")
        call.turn("New report.")
        self.assertEqual(call.item, "wallet")
        self.finish(call)
        call.turn("New report.")
        self.assertEqual(call.item, "keys")

    def finish(self, call):
        for line in ("Skip.", "Yes.", "Yes."):
            if call.stage != "done":
                call.turn(line)
        self.assertEqual(call.stage, "done", call.last)

    def test_a_different_item_after_filing(self):
        call = self.talk(BAG, DINO, "Yes.", "My hat, on Line 3.")
        self.assertEqual((call.item, call.route), ("hat", "Line 3"))


class OneItem(Conversation):
    def test_other_things_in_the_story_do_not_replace_the_item(self):
        for phrase in [
            "It's missing a button.",
            "I left it on the seat when I took out my phone.",
            "I must have left it when I was looking for my keys.",
            "I left it next to my coat.",
            "My initials.",
            "My name tag.",
            "My dog's picture.",
            "It's my brother's.",
            "It's my favorite.",
            "My wallet was in the pocket.",
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, phrase)
                self.assertEqual(call.label, "orange backpack", call.replies[-1])
        call = self.talk(
            "I lost my laptop on Line 3.", "There's a scratch on the left edge of the keyboard."
        )
        self.assertEqual(call.item, "laptop")

    def test_words_that_are_not_an_item(self):
        for phrase in ["skip", "pass", "That's all.", "I'm all set.", "I don't know."]:
            with self.subTest(phrase):
                call = self.talk("I left something on Line 1.", "I can't say.", phrase)
                self.assertEqual(call.item, "", call.replies[-1])


class ChangedMind(Conversation):
    def test_corrections_with_more_words_around_them(self):
        for lines, label, route in [
            (
                ["I lost my jacket. No wait, it's my scarf, the jacket is here."],
                "scarf",
                "",
            ),
            (["Hi I lost a wallet, no, a purse, a red purse, on bus 12"], "red handbag", "Bus 12"),
            (
                [BAG, "skip", "It's not a backpack, it's more of a duffel bag"],
                "orange duffel bag",
                "Line 2",
            ),
            (["A gray hat on Line 2.", "yes but the line is three"], "gray hat", "Line 3"),
            (
                [BAG, "skip", "oh sorry, not orange, it's blue, the orange one is my sister's"],
                "blue backpack",
                "Line 2",
            ),
            (
                ["I lost my phone on Line 2", "White. Oh, and it's a tablet, not a phone"],
                "white tablet",
                "Line 2",
            ),
            ([BAG, "No, it's a black backpack with a guitar pin."], "black backpack", "Line 2"),
            (
                ["I left my orange backpack on the train.", "No, a red suitcase with a ribbon."],
                "red suitcase",
                "",
            ),
        ]:
            with self.subTest(lines[-1]):
                call = self.talk(*lines)
                self.assertEqual((call.label, call.route), (label, route), call.replies[-1])
                self.assertEqual(self.rows(call), [])

    def test_a_new_item_keeps_its_mark(self):
        call = self.talk(BAG, "No, it's a black backpack with a guitar pin.")
        self.assertIn("guitar pin", call.notes)

    def test_the_color_of_a_line_does_not_repaint_the_item(self):
        call = self.talk("I left my orange backpack on the train.", "It was the red one.")
        self.assertEqual((call.label, call.stage), ("orange backpack", "route"))
        self.assertIn("by number", call.replies[-1])

    def test_a_cut_off_correction_is_not_a_yes(self):
        for phrase in [
            "Actually, make it",
            "Wait, sorry, make it",
            "Sorry, please",
            "Make that",
            "Well, actually, please",
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, "skip", phrase)
                self.assertEqual(self.rows(call), [])


class Colors(Conversation):
    def test_a_color_said_after_the_item(self):
        for lines, label in [
            (["phone. bus twelve. black."], "black phone"),
            (["I lost headphones on line 1, the black ones"], "black headphones"),
            (["a suitcase, black, line one, I mean line two"], "black suitcase"),
            (["My umbrella is missing, big red one, Line 2"], "red umbrella"),
            (["I lost my umbrella on Line 2", "yes, it's red by the way"], "red umbrella"),
        ]:
            with self.subTest(lines[-1]):
                self.assertEqual(self.talk(*lines).label, label)

    def test_a_report_without_a_description_invites_one(self):
        call = self.talk("I lost my umbrella on Bus 40.")
        self.assertEqual(call.stage, "confirm")
        self.assertIn("Its color or a mark would help", call.replies[-1])
        self.assertIn("black umbrella on Bus 40", call.turn("It's black."))
        self.assertNotIn("would help", call.last)
        call = self.talk("I lost my umbrella on Bus 40.", "It has a bent spoke.")
        self.assertEqual((call.stage, call.clue), ("confirm", "It has a bent spoke."))


class Answers(Conversation):
    def test_more_ways_to_say_yes(self):
        for phrase in [
            "mm-hmm",
            "Uh huh.",
            "yep go",
            "yeah fine",
            "Yes please, oh thank you",
            "fine, yes, file it",
            "YES, obviously, file it",
            "sorry I'm back, yes",
            "no problem, go ahead",
            "yes I suppose so",
            "sure why not",
            "Yes. Thank you. Have a nice day.",
            "Yes, thank you, goodbye.",
            "Yes, that's fine.",
            "Yes, that works.",
            "Yes, alright.",
            "Yes, I'd like to file a report.",
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, "skip", phrase)
                self.assertEqual(call.stage, "done", call.replies[-1])

    def test_more_ways_to_refuse(self):
        for phrase in [
            "Oh wait, hold on, I found it! It was in my pocket",
            "Actually, don't file it, I'll come in person",
            "no, leave it",
            "no, that's okay, thanks",
            "I'd like to cancel",
            "what? no!",
            "you know what, forget it",
            "No need.",
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, "skip", phrase)
                self.assertEqual(call.stage, "cancelled", call.replies[-1])
        call = self.talk(BAG, "you know what, forget it")
        self.assertEqual(call.stage, "cancelled")

    def test_the_second_goodbye_ends_the_call(self):
        for lines in [("bye", "bye"), ("No, goodbye.",), ("goodbye", "I have to go, bye")]:
            with self.subTest(lines):
                call = self.talk(BAG, "skip", *lines)
                self.assertTrue(call.ended, call.replies[-1])
                self.assertEqual(self.rows(call), [])
                self.assertIn("othing is filed", call.replies[-1])

    def test_questions_at_the_last_step_are_answered(self):
        for phrase, words in [
            ("Is there a fee?", "free"),
            ("what happens after you file it?", "staff"),
            ("Did somebody hand it in already?", "can’t say"),
            ("who will see this?", "staff"),
            ("what does file mean", "staff"),
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, "skip", phrase)
                self.assertIn(words, call.replies[-1].split("Should I")[0])
                self.assertIn(QUESTION, call.replies[-1])
        for phrase in ["what do you mean?", "Like what?"]:
            with self.subTest(phrase):
                self.assertIn("For example", self.talk(BAG, phrase).replies[-1])

    def test_small_talk_does_not_swallow_the_report(self):
        for lines in [
            ("Hi, how are you? I left my orange backpack on Line 2.",),
            ("Let me see, I left my orange backpack on Line 2.",),
            ("I left my orange backpack.", "Let me think, I believe it was Line 2."),
        ]:
            with self.subTest(lines):
                call = self.talk(*lines)
                self.assertEqual((call.label, call.route), ("orange backpack", "Line 2"))
        call = self.talk(BAG, "Let me see, it has a green dinosaur keychain.")
        self.assertEqual(call.lead, "B-024")
        call = self.talk("Where can I report a lost phone? It was on Line 3.")
        self.assertEqual((call.item, call.route), ("phone", "Line 3"))
        for phrase in ["Let me check my ticket.", "Let me think.", "Hold on, let me look."]:
            with self.subTest(phrase):
                self.assertEqual(self.talk(BAG, phrase).replies[-1], "Take your time.")


class People(Conversation):
    def test_a_missing_child_never_becomes_an_item(self):
        call = self.talk("I left my son on the train.", "my son, he's six", "my daughter")
        for reply in call.replies:
            self.assertIn("emergency services", reply)
            self.assertNotIn("What did you lose", reply)
        self.assertEqual(call.item, "")
        call = self.talk("I lost my dad's watch on Line 2.")
        self.assertEqual(call.item, "watch")

    def test_a_finder_is_not_asked_about_a_loss(self):
        for lines in [
            ("I picked up a backpack that isn't mine on line 3", "no, I want to give it back"),
            (
                "Somebody left a phone on the seat next to me on Line 2",
                "No it's not mine, I found it",
            ),
            ("I want to hand in a phone I found",),
        ]:
            with self.subTest(lines):
                call = self.talk(*lines)
                self.assertEqual(call.item, "")
                for reply in call.replies:
                    self.assertIn("hand it to the driver", reply)
        call.turn("I also lost my umbrella on Line 1.")
        self.assertEqual(call.item, "umbrella")


class AfterFiling(Conversation):
    def test_a_filed_report_is_not_said_to_change(self):
        for phrase in [
            "Wait, I said Line 1 but it was Line 3, can you change it?",
            "oh and it's brown",
            "It also has a red ribbon on the handle.",
            "I forgot to mention there is a laptop inside.",
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, DINO, "Yes.", phrase)
                self.assertIn("can’t change", call.replies[-1])
                self.assertIn("new report", call.replies[-1])
                self.assertEqual(call.stage, "done")
                self.assertEqual(len(self.rows(call)), 1)
        call = self.talk(BAG, DINO, "Yes.", "cancel the report")
        self.assertIn("can’t withdraw", call.replies[-1])
        self.assertEqual((call.stage, len(self.rows(call))), ("done", 1))

    def test_other_words_after_filing(self):
        call = self.talk(BAG, DINO, "Yes.", "can you text it to me")
        self.assertNotIn("Filed for staff review", call.replies[-1])
        spoken = ", ".join(call.code[:4])
        self.assertIn(spoken, call.replies[-1])
        self.assertIn(spoken, call.turn("Hello?"))
        self.assertIn(spoken, call.turn("What was that?"))
        self.assertIn("waiting for staff", call.turn("is it found?"))

    def test_goodbye_in_many_words(self):
        for phrase in [
            "Alright, goodbye",
            "Fine. Bye.",
            "got it bye",
            "goodbye then",
            "Okay, that's all, cheers.",
            "Take care.",
            "No, I'm all set.",
        ]:
            with self.subTest(phrase):
                self.assertTrue(self.talk(BAG, DINO, "Yes.", phrase).ended)

    def test_nothing_is_filed_is_only_said_when_true(self):
        call = self.talk(BAG, DINO, "Yes.", "New report.", "cancel", "goodbye")
        self.assertNotIn("haven’t filed anything", call.replies[-2])
        self.assertNotIn("nothing is filed", call.replies[-1].lower())
        self.assertTrue(call.ended)

    def test_own_status_after_too_many_wrong_references(self):
        call = self.talk(BAG, DINO, "Yes.")
        call.misses = 9
        self.assertIn("waiting for staff", call.turn("What is the status of my report?"))


class References(Conversation):
    def setUp(self):
        self.code = self.reports.file("known" + self.id(), "phone", "hat", "Line 1", "", None)
        self.digits = " ".join(self.code)

    def test_a_reference_in_ordinary_words(self):
        for phrase in [
            "I'd like to check my report {}",
            "My ticket number is {}",
            "Can you check {}?",
            "Any update on {}?",
            "The digits are {}",
            "Hello Mira, {}",
            "Do you have any update on my case? The number is {}",
        ]:
            for code in (self.code, self.digits):
                with self.subTest(phrase.format(code)):
                    call = self.talk(phrase.format(code))
                    self.assertIn("waiting for staff", call.replies[-1])

    def test_a_reference_in_the_middle_of_a_report(self):
        call = self.talk("Did you find my backpack? Somebody on Line 2 said so", self.digits)
        self.assertIn("waiting for staff", call.replies[-1])

    def test_a_caller_with_an_existing_report_is_asked_for_its_number(self):
        for phrase in [
            "Did you find my backpack? I reported it on Monday",
            "I made a report on Monday, I want the status",
            "I called yesterday about my umbrella, is there any news?",
            "I already filed a report for my phone",
        ]:
            with self.subTest(phrase):
                call = self.talk(phrase)
                self.assertEqual((call.stage, call.item), ("lookup", ""), call.replies[-1])

    def test_halves_with_words_between(self):
        first, last = " ".join(self.code[:4]), " ".join(self.code[4:])
        call = self.talk("check my report please", f"okay it's, uh, {first}, and then", last)
        self.assertIn("waiting for staff", call.replies[-1])
        call = self.talk("check my report", f"{first} and then {last}")
        self.assertIn("waiting for staff", call.replies[-1])

    def test_a_caller_without_the_number(self):
        for phrase in [
            "I don't have the number",
            "I lost it",
            "I threw it away",
            "I don't have one.",
            "I don't know it.",
        ]:
            with self.subTest(phrase):
                call = self.talk("check my report", phrase)
                self.assertIn("transit desk", call.replies[-1])
                call.turn("I lost my umbrella on Line 1.")
                self.assertEqual(call.item, "umbrella")

    def test_reporting_is_not_checking(self):
        call = self.talk("I have to report a stolen wallet.")
        self.assertEqual(call.item, "wallet")
        call = self.talk("Is this where I report a stolen wallet?")
        self.assertEqual(call.item, "wallet")
        call = self.talk("check my report", "I want to file a report.")
        self.assertEqual(call.stage, "item")
        call = self.talk("check my report", "My bag was stolen.")
        self.assertIn("What kind of bag", call.replies[-1])

    def test_a_caller_who_only_checks_a_report_can_finish(self):
        for phrase in ["That's all.", "No.", "No thanks.", "No, that's all.", "I'm all set."]:
            with self.subTest(phrase):
                call = self.talk(self.digits, phrase)
                self.assertTrue(call.ended, call.replies[-1])
        call = self.talk(self.digits, "Okay.")
        self.assertIn("goodbye", call.replies[-1])
        self.assertFalse(call.ended)


class Routes(Conversation):
    def test_ways_to_name_the_route(self):
        for phrase, route in [
            ("38", "Bus 38"),
            ("I took the 2.", "Line 2"),
            ("I was taking the 2", "Line 2"),
            ("it was the 12, I'm pretty sure", "Bus 12"),
            ("number 2 I guess", "Line 2"),
            ("I don't know, the 2 maybe?", "Line 2"),
            ("Well I took the bus, I think it's the thirty eight", "Bus 38"),
            ("Bus 38, I'm sure of it", "Bus 38"),
            ("Line 2, yesterday morning.", "Line 2"),
        ]:
            with self.subTest(phrase):
                call = self.talk("I lost my orange backpack.", phrase)
                self.assertEqual((call.route, call.notes), (route, ""), call.replies[-1])
        self.assertEqual(self.talk("lost my keys on the 38").route, "Bus 38")
        call = self.talk("I left my orange backpack with a dinosaur sticker on Line 2.")
        self.assertEqual((call.route, call.notes), ("Line 2", "a dinosaur sticker"))

    def test_times_and_counts_are_not_routes(self):
        for phrase in [
            "I lost my hat on the first metro this morning.",
            "I lost my hat on the eight thirty train.",
            "I lost my hat on the five fifteen bus.",
            "I lost my hat on the train, two bags were next to me.",
        ]:
            with self.subTest(phrase):
                self.assertEqual(self.talk(phrase).route, "")

    def test_two_possible_routes_are_a_question(self):
        for phrase in ["My glasses, either Line 1 or Line 2", "My glasses, on line 1 or 2"]:
            with self.subTest(phrase):
                call = self.talk(phrase)
                self.assertEqual((call.stage, call.route), ("route", ""))
                self.assertIn("Line 1 or Line 2", call.replies[-1])
                call.turn("Two.")
                self.assertEqual(call.route, "Line 2")


class Notes(Conversation):
    def test_only_descriptions_are_kept_for_staff(self):
        call = self.talk(
            "I had my brown handbag with me on Line 2 and it wasn't there when I got off."
        )
        self.assertNotIn("me", call.notes.split())
        call = self.talk("I lost my hat.", "Line 1 I believe, or was it, yes, Line 1")
        self.assertEqual(call.notes, "")
        for phrase in ["Can you add that there's a whistle in the pocket?", "My wallet was in it."]:
            with self.subTest(phrase):
                call = self.talk("I lost my blue jacket on Bus 12.", phrase)
                self.assertEqual(call.notes, phrase)
                self.assertEqual(call.label, "blue jacket")

    def test_a_mark_next_to_a_corrected_route_is_kept(self):
        call = self.talk(
            "I left my orange backpack.", "It has a green dinosaur keychain, sorry, it was Line 2."
        )
        self.assertEqual((call.route, call.lead), ("Line 2", "B-024"))

    def test_nothing_special_is_not_a_mark(self):
        for phrase in ["There's nothing special about it.", "Not that I can think of."]:
            with self.subTest(phrase):
                call = self.talk(BAG, phrase)
                self.assertEqual((call.stage, call.notes), ("confirm", ""))

    def test_accents_survive(self):
        for clue in ["It has a tag from the café", "a tag that says “Zoë”", "İstanbul sticker"]:
            with self.subTest(clue):
                call = self.talk(BAG, clue)
                self.assertIn(clue.strip("“”"), call.notes + "”")
        call = self.talk("I left my orange backpack on Line 2 with a tag from the café")
        self.assertEqual(call.notes, "a tag from the café")
        self.assertEqual(say.tidy("a tag from the ER, um, and HMM"), "a tag from the ER, and HMM")


class Keys(Conversation):
    def setUp(self):
        self.code = self.reports.file("known" + self.id(), "phone", "hat", "Line 1", "", None)

    def press(self, call, keys):
        reply = None
        for key in keys:
            reply = call.key(key)
        return reply

    def test_a_lone_key_repeats_the_question_and_okay_does_not_file(self):
        call = self.talk(BAG, DINO)
        call.key("1")
        self.assertIn(QUESTION, call.keys_done())
        call = self.talk(BAG, DINO)
        self.press(call, "12")
        self.assertIn("2 digits", call.keys_done())
        call.turn("Okay.")
        self.assertEqual(self.rows(call), [])

    def test_half_on_the_keypad_and_half_by_voice(self):
        first, last = self.code[:4], " ".join(self.code[4:])
        call = self.talk()
        self.press(call, first)
        call.keys_done()
        self.assertIn("waiting for staff", call.turn(last))

        call = self.talk()
        self.press(call, first)
        self.assertEqual(call.turn("Hold on."), "Take your time.")
        self.assertIn("waiting for staff", self.press(call, self.code[4:]))

        call = self.talk("Check my report.")
        self.press(call, first)
        self.assertIn("remaining 4", call.turn(" ".join(first)))
        self.press(call, self.code[4:])
        self.assertIn("waiting for staff", call.keys_done())
        self.assertEqual(call.misses, 0)
