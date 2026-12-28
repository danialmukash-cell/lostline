"""How people really talk: hesitation, side questions, changes of mind."""

from agent.dialogue import STATUS
from support import BAG, DINO, QUESTION, Conversation

from agent.search import TYPES


class Consent(Conversation):
    def test_yes_to_another_question_does_not_file(self):
        call = self.talk(BAG, DINO, "That's wrong.", "Yes.")
        self.assertIn("What should I change", call.replies[-2])
        self.assertIn(QUESTION, call.replies[-1])
        self.assertEqual(self.rows(call), [])
        call.turn("Yes.")
        self.assertEqual(len(self.rows(call)), 1)

    def test_yes_after_a_moment_to_think_files(self):
        call = self.talk(BAG, DINO, "Hold on.", "Yes.")
        self.assertEqual(len(self.rows(call)), 1)

    def test_a_remark_is_said_once(self):
        call = self.talk(BAG, DINO, "There is a scratch on the bottom.", "What was that?")
        self.assertIn("add that", call.replies[-2])
        self.assertNotIn("add that", call.replies[-1])
        self.assertIn(QUESTION, call.replies[-1])

    def test_natural_yes_files(self):
        for phrase in [
            "Yes.",
            "Yes, please.",
            "Uh, yes.",
            "Yup.",
            "Yes, yes.",
            "Yeah, sure.",
            "Yeah, go ahead and file it.",
            "Absolutely.",
            "Definitely.",
            "Of course.",
            "Yes, file a report.",
            "File a report.",
            "Yes, please file a report.",
            "Please go ahead.",
            "Please do.",
            "Please.",
            "That sounds good.",
            "Sounds good.",
            "Yeah, that sounds great.",
            "Yes, that would be great.",
            "That's right.",
            "That's correct.",
            "Correct.",
            "Yes, thank you so much.",
            "Yes, I do.",
            "Yes, that's correct.",
            "Sure, go ahead.",
            "Okay.",
            "Okay, go ahead.",
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, DINO, phrase)
                self.assertEqual(call.stage, "done", call.replies[-1])
                self.assertEqual(self.rows(call), [("orange backpack", "Line 2", DINO, "B-024")])

    def test_unclear_answers_never_file(self):
        for phrase in [
            "Yes, but not today.",
            "Yes, but wait.",
            "Yes, cancel.",
            "Yes, that's wrong.",
            "Yeah, hold on.",
            "Yeah, right.",
            "Correct that.",
            "Correct the report.",
            "Yes and no.",
            "No, yes.",
            "Of course not.",
            "Absolutely not.",
            "Definitely not.",
            "File a report later.",
            "Do it tomorrow.",
            "Thank you.",
            "Is that right?",
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, DINO, phrase)
                self.assertNotEqual(call.stage, "done", call.replies[-1])
                self.assertEqual(self.rows(call), [])

    def test_polite_refusals_cancel_and_a_later_okay_does_not_file(self):
        for phrase in [
            "No.",
            "No, thank you.",
            "No thanks.",
            "Nah.",
            "No no.",
            "No way.",
            "No, don't.",
            "No, don't file it.",
            "Please don't file it.",
            "Don't file a report.",
            "I don't want to file a report.",
            "Not yet.",
            "No, not yet.",
            "Forget it.",
            "No, forget it.",
            "Never mind.",
            "Cancel that.",
            "No, cancel that.",
            "No, I'm good.",
            "No, stop.",
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, DINO, phrase)
                self.assertEqual(call.stage, "cancelled", call.replies[-1])
                call.turn("Okay.")
                self.assertEqual(self.rows(call), [])

    def test_saying_it_is_wrong_asks_what_to_change(self):
        for phrase in ["No, that's wrong.", "That's not right.", "There was a mistake."]:
            with self.subTest(phrase):
                call = self.talk(BAG, DINO, phrase)
                self.assertEqual(call.stage, "confirm")
                self.assertIn("orange backpack on Line 2", call.replies[-1])
                self.assertEqual(call.lead, "B-024")
                call.turn("Okay.")
                self.assertEqual(self.rows(call), [])

    def test_okay_counts_only_as_an_answer_to_the_question(self):
        for phrase in ["Hold on a second.", "blah blah something"]:
            with self.subTest(phrase):
                call = self.talk(BAG, DINO, phrase)
                reply = call.turn("Okay, thanks.")
                self.assertEqual(self.rows(call), [])
                self.assertIn(QUESTION, reply)
                call.turn("Yes.")
                self.assertEqual(len(self.rows(call)), 1)

    def test_a_refusal_can_be_taken_back(self):
        call = self.talk(BAG, DINO, "No.")
        self.assertEqual(call.stage, "cancelled")
        self.assertIn(QUESTION, call.turn("Oh wait, yes, file it."))
        self.assertEqual(self.rows(call), [])
        call.turn("Yes.")
        self.assertEqual(len(self.rows(call)), 1)

        call = self.talk(BAG, DINO, "No.", "It was Line 3.")
        self.assertEqual((call.stage, call.route), ("confirm", "Line 3"))
        self.assertIn("on Line 3", call.replies[-1])

        call = self.talk(BAG, DINO, "No.", "Start over.")
        self.assertEqual((call.stage, call.item), ("item", ""))

        call = self.talk(BAG, DINO, "No.", "I lost my umbrella on Line 1.")
        self.assertEqual((call.label, call.route), ("umbrella", "Line 1"))


class Corrections(Conversation):
    def test_corrections_at_the_last_question(self):
        for phrase, label, route in [
            ("No, it's a blue backpack.", "blue backpack", "Line 2"),
            ("No, it's a suitcase.", "orange suitcase", "Line 2"),
            ("I said suitcase, not backpack.", "orange suitcase", "Line 2"),
            ("Suitcase.", "orange suitcase", "Line 2"),
            ("No, my umbrella.", "umbrella", "Line 2"),
            ("It's not orange, it's blue.", "blue backpack", "Line 2"),
            ("It's more like red.", "red backpack", "Line 2"),
            ("No, blue.", "blue backpack", "Line 2"),
            ("The backpack is blue.", "blue backpack", "Line 2"),
            ("It was blue, not orange.", "blue backpack", "Line 2"),
            ("No, it was the 12 bus.", "orange backpack", "Bus 12"),
            ("No, it was the 3 train.", "orange backpack", "Line 3"),
            ("No, number three.", "orange backpack", "Line 3"),
            ("Not two, three.", "orange backpack", "Line 3"),
            ("It was Line 3 instead of Line 2.", "orange backpack", "Line 3"),
            ("It was Line 3, it wasn't Line 2.", "orange backpack", "Line 3"),
            ("Actually, my gloves.", "gloves", "Line 2"),
            ("No, I lost my violin on Line 1.", "violin", "Line 1"),
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, DINO, phrase)
                self.assertEqual((call.label, call.route), (label, route), call.replies[-1])
                self.assertNotEqual(call.stage, "done")
                self.assertEqual(self.rows(call), [])

    def test_talk_about_the_mark_never_changes_the_bag(self):
        for phrase in [
            "Actually the dinosaur is blue.",
            "Wait, the dinosaur was red.",
            "Actually it's a black guitar pin on the flap.",
            "The dinosaur is purple, not green.",
            "It's a phone charm.",
            "No, it's a dragon, not a dinosaur.",
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, DINO, phrase)
                self.assertEqual((call.label, call.route), ("orange backpack", "Line 2"))
                self.assertIn("orange backpack on Line 2", call.replies[-1])
        for phrase in [
            "Sorry, a green dinosaur key ring on the zipper.",
            "sorry, a green dinosaur",
            "wait, a green dinosaur",
            "actually a green dinosaur",
            "I left a red scarf inside.",
            "I left my laptop in it.",
            "a sticker that says line 7",
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, phrase)
                self.assertEqual((call.label, call.route), ("orange backpack", "Line 2"))
                self.assertIn(phrase.split()[-1].strip("."), call.notes)

    def test_same_breath_corrections_keep_the_rest(self):
        for phrase, label, route in [
            ("I lost my backpack on Line 2, actually it's orange.", "orange backpack", "Line 2"),
            ("I left my umbrella on Line 1, I mean, it's blue.", "blue umbrella", "Line 1"),
            ("I lost my wallet on Line 2, sorry for the noise.", "wallet", "Line 2"),
            ("I lost my wallet, sorry, I'm a bit stressed.", "wallet", ""),
            ("Sorry, I lost my wallet on Line 2.", "wallet", "Line 2"),
            ("I left my orange backpack on Line 1, no, Line 2.", "orange backpack", "Line 2"),
        ]:
            with self.subTest(phrase):
                call = self.talk(phrase)
                self.assertEqual((call.label, call.route), (label, route), call.replies[-1])


class SmallTalk(Conversation):
    def test_an_answer_does_not_repeat_the_whole_greeting(self):
        call = self.talk("Are you a robot?")
        self.assertIn("AI", call.replies[-1])
        self.assertLess(len(call.replies[-1]), 120)
        self.assertTrue(call.replies[-1].endswith("?"))

    def test_verbs_are_not_objects(self):
        for phrase in ["Book me a taxi", "Watch out", "Can you phone me?", "It was my mother's"]:
            with self.subTest(phrase):
                self.assertEqual(self.talk(phrase).item, "")

    def test_chat_never_becomes_an_item(self):
        for lines in [
            ("Are you a robot?", "Are you a robot?"),
            ("Hi, how are you?", "Goodbye."),
            ("Can I talk to a person?", "I want to speak to an agent.", "Representative."),
            ("Can you hear me?", "Hello?", "Can you hear me?"),
            ("Um.", "Uh, let me think."),
            ("Uh.", "Thank you."),
            ("Am I speaking to a real person?", "Hello?", "Is anyone there?"),
            ("I forgot.", "I lost my way."),
            ("Can I book a ticket?", "Can you phone me back?", "hold on, let me watch the kids"),
        ]:
            with self.subTest(lines):
                call = self.talk(*lines)
                self.assertEqual((call.item, call.stage), ("", "item"), call.replies)

    def test_side_questions_get_an_answer_and_keep_the_place(self):
        for opening, stage in [((), "item"), ((BAG,), "detail"), ((BAG, DINO), "confirm")]:
            for question, answer in [
                ("Are you a robot?", "AI"),
                ("Can I talk to a human?", "transfer"),
                ("How long does it take?", "reference"),
                ("Why do you need to know that?", "similar"),
                ("Where are you located?", "prototype"),
            ]:
                with self.subTest(stage=stage, question=question):
                    call = self.talk(*opening)
                    pending, notes = call.last, call.notes
                    reply = call.turn(question)
                    self.assertIn(answer, reply)
                    self.assertEqual((call.stage, call.last, call.notes), (stage, pending, notes))

    def test_unusual_objects_still_work_on_the_second_try(self):
        self.assertEqual(self.talk("Hmm", "My umbrella").item, "umbrella")
        self.assertEqual(self.talk("Hmm", "ukulele").item, "ukulele")

    def test_a_colour_alone_is_not_an_item(self):
        call = self.talk("Hmm", "brown")
        self.assertEqual(call.item, "")
        call.turn("a wallet on Line 2")
        self.assertEqual(call.label, "brown wallet")

    def test_finders_are_not_owners(self):
        for phrase in [
            "Hi, I found a brown wallet on Line 2.",
            "Someone left a black phone on Line 3.",
        ]:
            with self.subTest(phrase):
                call = self.talk(phrase)
                self.assertEqual((call.item, call.stage), ("", "item"))
                self.assertIn("hand it", call.replies[-1])
        for phrase, item in [
            ("I found out I lost my wallet on Line 2.", "wallet"),
            ("Has anyone found my umbrella?", "umbrella"),
            ("I haven't found my wallet.", "wallet"),
        ]:
            with self.subTest(phrase):
                self.assertEqual(self.talk(phrase).item, item)

    def test_a_missing_person_is_not_property(self):
        for phrase in ["I lost my child on Line 2.", "I lost my son on the train."]:
            with self.subTest(phrase):
                call = self.talk(phrase)
                self.assertEqual(call.item, "")
                self.assertIn("emergency", call.replies[-1])


class FirstSentence(Conversation):
    def test_one_word_names_a_common_thing(self):
        for phrase in ["a mug", "pen", "my cat", "Driver's license.", "a brooch", "contact lenses"]:
            with self.subTest(phrase):
                call = self.talk(phrase)
                self.assertEqual(call.stage, "route")
                self.assertNotIn(call.item, TYPES)
        self.assertEqual(self.talk("my coin purse").item, "wallet")

    def test_item_and_route_in_ordinary_sentences(self):
        for phrase, label, route in [
            ("Hi, I left my gloves on Line 2.", "gloves", "Line 2"),
            ("Um, I lost my passport on Line 2.", "passport", "Line 2"),
            ("I've lost my passport on Line 2.", "passport", "Line 2"),
            ("Yes, I lost my passport.", "passport", ""),
            ("So I left my gloves on Line 2", "gloves", "Line 2"),
            ("I can't find my passport. I think it was Line 2.", "passport", "Line 2"),
            ("My gloves.", "gloves", ""),
            ("I left the train and lost my hat.", "hat", ""),
            ("I lost my umbrella on Line 1 when I left the train.", "umbrella", "Line 1"),
            ("I forgot my wallet on Line 2 when I left the station.", "wallet", "Line 2"),
            ("I lost my phone when I dropped my bag on Line 3", "phone", "Line 3"),
            ("I'm calling from my friend's phone, I lost my wallet on Line 2.", "wallet", "Line 2"),
            ("I was reading a book and left my umbrella on Line 1.", "umbrella", "Line 1"),
            ("I still have my keys but I lost my wallet on Line 2", "wallet", "Line 2"),
            ("I put my backpack down and forgot my umbrella on Line 1.", "umbrella", "Line 1"),
            ("I left my scarf at home and forgot my umbrella on Line 1", "umbrella", "Line 1"),
            (
                "I was on Line 2 with my kids and left my orange backpack.",
                "orange backpack",
                "Line 2",
            ),
            ("There was a delay on Line 1 and I forgot my umbrella", "umbrella", "Line 1"),
            ("My umbrella, I left it on Line 1", "umbrella", "Line 1"),
            ("I lost my violin on Bus 12", "violin", "Bus 12"),
            ("I lost my ring on Line 2.", "ring", "Line 2"),
            ("I lost my laptop bag on Line 2.", "laptop bag", "Line 2"),
            ("I lost my phone charger on Line 3.", "phone charger", "Line 3"),
            ("I lost my orange book bag on Line 2", "orange backpack", "Line 2"),
            ("I lost my house keys on Line 3", "keys", "Line 3"),
            ("I lost my gym bag on Line 2", "gym bag", "Line 2"),
            ("I left my red and black suitcase on Bus 7", "red and black suitcase", "Bus 7"),
            ("I left my phone in a blue case on Line 3", "phone", "Line 3"),
            ("This is Tom Brown, I left my umbrella on Line 1", "umbrella", "Line 1"),
            ("I lost my umbrella on Line 1 near Green Street", "umbrella", "Line 1"),
            ("I left my wallet on the red line.", "wallet", ""),
            ("My umbrella is navy blue, I left it on Line 1", "blue umbrella", "Line 1"),
        ]:
            with self.subTest(phrase):
                call = self.talk(phrase)
                self.assertEqual((call.label, call.route), (label, route), call.replies[-1])

    def test_a_bag_of_any_kind_gets_through(self):
        call = self.talk("I lost my bag on Line 2")
        self.assertEqual((call.stage, call.item), ("item", ""))
        call.turn("just a plain bag")
        self.assertIn("bag", call.item)
        self.assertEqual(self.talk("a hand bag").item, "handbag")
        call = self.talk(
            "I left a bag with a green dinosaur on the zipper on Line 2.", "A backpack."
        )
        self.assertEqual(call.lead, "B-024")

    def test_short_answers_keep_the_callers_word(self):
        for phrase in ["my iPad", "tablet", "gloves", "an earring", "shoes", "a doll"]:
            with self.subTest(phrase):
                call = self.talk(phrase)
                self.assertEqual(call.item, phrase.split()[-1].lower())

    def test_two_items_are_not_dropped_silently(self):
        call = self.talk("I lost my wallet and my keys on Line 3.")
        self.assertEqual(call.item, "wallet")
        self.assertIn("one item", call.replies[-1].lower())


class Clues(Conversation):
    def test_an_object_named_as_the_detail_is_a_clue(self):
        for phrase in [
            "a guitar",
            "A small guitar.",
            "It's a guitar.",
            "a toy",
            "a red hat",
            "keys",
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, phrase)
                self.assertEqual(call.label, "orange backpack")
                self.assertIn(phrase, call.notes)
        self.assertEqual(self.talk(BAG, "No, it's a guitar.").item, "guitar")
        self.assertEqual(self.talk(BAG, "It's my blue suitcase.").label, "blue suitcase")

    def test_a_number_alone_is_not_a_clue(self):
        call = self.talk("I lost my headphones on Bus 12", "number 12")
        self.assertEqual((call.stage, call.route, call.notes), ("detail", "Bus 12", ""))
        self.assertIn("Bus 12", call.replies[-1])
        call = self.talk("I lost my scarf", "thirty eight")
        self.assertEqual((call.route, call.notes), ("Bus 38", ""))

    NAME = "My name is written inside in black marker."

    def test_noise_does_not_replace_a_clue(self):
        for phrase in [
            "Yes.",
            "That's it.",
            "No, that's all.",
            "Uh, I think that's all.",
            "Can you just file it?",
            "Manual search.",
            "Skip it.",
            "Nope.",
            "No, nothing.",
            "Not really.",
            "There isn't any.",
            "No thanks.",
        ]:
            with self.subTest(phrase):
                call = self.talk(BAG, self.NAME, phrase)
                self.assertEqual(call.notes, self.NAME)
                self.assertNotEqual(call.stage, "cancelled")

    def test_noise_at_the_first_question_is_not_a_clue(self):
        for phrase in ["Skip please.", "Um.", "Okay.", "Yes.", "Can you say that again?"]:
            with self.subTest(phrase):
                call = self.talk(BAG, phrase)
                self.assertEqual(call.notes, "")
                self.assertIn(call.stage, ("detail", "confirm"))

    def test_staff_get_every_clue_in_full(self):
        call = self.talk(BAG, self.NAME, "There is a coffee stain on the pocket", "yes")
        clue = self.rows(call)[0][2]
        self.assertIn("marker", clue)
        self.assertIn("coffee", clue)
        long = (
            "It is quite old and the left strap was sewn back on with blue thread, the front "
            "pocket sticks a little when you open it, and most importantly there is this little "
            "green dinosaur hanging from the zipper."
        )
        call = self.talk(BAG, long, "yes")
        self.assertEqual(self.rows(call), [("orange backpack", "Line 2", long, "B-024")])

    def test_a_clue_at_the_last_question_counts(self):
        call = self.talk(BAG, "skip", "There's a green dinosaur on the zipper.")
        self.assertEqual((call.stage, call.lead), ("confirm", "B-024"))
        call.turn("yes")
        self.assertIn("dinosaur", self.rows(call)[0][2])
        call = self.talk("I lost my blue suitcase on Line 4.", "It has a yellow ribbon.", "yes")
        self.assertIn("yellow ribbon", self.rows(call)[0][2])

    def test_a_clue_before_the_route_counts(self):
        call = self.talk("I left my black headphones", "they have some red tape on the left side")
        self.assertEqual((call.label, call.stage), ("black headphones", "route"))
        call.turn("Bus 12")
        self.assertEqual(call.lead, "H-011")

    def test_a_route_next_to_a_clue_keeps_both(self):
        call = self.talk(BAG, "Green dinosaur on the zipper, and it was Line 2.")
        self.assertEqual((call.route, call.lead), ("Line 2", "B-024"))


class Routes(Conversation):
    def test_digits_said_one_by_one(self):
        for phrase, route in [
            ("bus one two", "Bus 12"),
            ("bus 1 2", "Bus 12"),
            ("bus one two three", "Bus 123"),
            ("line two two stops ago", "Line 2"),
            ("bus 12a", "Bus 12A"),
        ]:
            with self.subTest(phrase):
                self.assertEqual(self.talk("I lost my scarf", phrase).route, route)

    def test_answers_to_the_route_question(self):
        for phrase, route in [
            ("The 12 bus.", "Bus 12"),
            ("12 bus.", "Bus 12"),
            ("the number 12 bus", "Bus 12"),
            ("the 2 train", "Line 2"),
            ("second line", "Line 2"),
            ("Bus thirty eight.", "Bus 38"),
            ("um, one", "Line 1"),
            ("It was one.", "Line 1"),
            ("number one", "Line 1"),
            ("twenty one", "Bus 21"),
            ("I'm not sure, maybe Line 2", "Line 2"),
            ("I think it was line two", "Line 2"),
        ]:
            with self.subTest(phrase):
                self.assertEqual(self.talk("I lost my umbrella", phrase).route, route)

    def test_not_knowing_the_route_moves_on(self):
        for phrase in [
            "I don't remember the line.",
            "I'm not sure which line it was.",
            "No idea, sorry.",
            "I have no idea.",
            "Skip please.",
            "I'd like to skip.",
            "Skip that.",
        ]:
            with self.subTest(phrase):
                call = self.talk("I lost my umbrella", phrase)
                self.assertEqual((call.route, call.stage), ("Unknown", "confirm"))

    def test_the_route_question_never_loops(self):
        call = self.talk("I lost my umbrella", "the blue one", "downtown", "to the airport")
        self.assertNotEqual(call.replies[1], call.replies[2])
        self.assertEqual((call.route, call.stage), ("Unknown", "confirm"))

    def test_coloured_lines_are_not_the_colour_of_the_item(self):
        call = self.talk("I lost my umbrella", "The green line.")
        self.assertEqual((call.label, call.stage), ("umbrella", "route"))
        self.assertIn("number", call.replies[-1])


class References(Conversation):
    def setUp(self):
        self.code = self.talk(BAG, DINO, "yes").code

    def test_a_reference_in_ordinary_speech(self):
        spaced = self.code[:4] + " " + self.code[4:]
        for lines in [
            ("Check my report", f"It's {spaced}."),
            ("Check my report", f"Sure, {self.code}"),
            ("Check my report", f"The number is {self.code}, thank you"),
            ("Check my report", f"um, {self.code}"),
            (f"It's {self.code}",),
            (f"Hi, my reference is {self.code}",),
            (f"What is the status of my report {self.code}?",),
            (f"Check my report {spaced}",),
            (" ".join(self.code[:2]), *[" ".join(self.code[i : i + 2]) for i in (2, 4, 6)]),
            tuple(self.code),
        ]:
            with self.subTest(lines):
                call = self.talk(*lines)
                self.assertIn(STATUS["pending"], call.replies[-1])

    def test_asking_for_a_status(self):
        for phrase in [
            "I'd like to check on my report.",
            "Hi, I want to check my report.",
            "What's the status of my report?",
            "I'm calling about my report.",
            "Any update on my report?",
        ]:
            with self.subTest(phrase):
                self.assertEqual(self.talk(phrase).stage, "lookup")
        for phrase in [
            "I want to report a lost umbrella",
            "I need to report my wallet",
            "I left my report on Line 2",
        ]:
            with self.subTest(phrase):
                self.assertNotEqual(self.talk(phrase).stage, "lookup")

    def test_a_wrong_number_can_be_corrected(self):
        call = self.talk("Check my report", "12345678")
        self.assertIn("couldn’t find", call.replies[-1])
        self.assertNotIn(STATUS["pending"], call.turn("Sorry, wrong number"))
        self.assertIn(STATUS["pending"], call.turn(f"No, it's {self.code}"))

    def test_private_numbers_are_still_refused(self):
        for phrase in ["My number is 555 123 4567.", "my password is 09876543"]:
            with self.subTest(phrase):
                self.assertIn("personal details", self.talk(phrase).replies[-1])

    def test_only_misses_use_up_the_limit(self):
        call = self.talk()
        for _ in range(7):
            self.assertEqual(call.lookup(self.code), STATUS["pending"])
        for _ in range(4):
            call.lookup("12345678")
        self.assertIn("limit", call.lookup(self.code))

    def test_goodbye_after_a_status(self):
        call = self.talk("Check my report", self.code, "Great, thank you so much.", "Goodbye.")
        self.assertEqual(call.item, "")
        self.assertIn("Goodbye", call.replies[-1])
        self.assertTrue(call.ended)


class AfterFiling(Conversation):
    def test_goodbye_is_answered(self):
        call = self.talk(BAG, DINO, "yes", "Thank you, goodbye.")
        self.assertIn("Goodbye", call.replies[-1])
        self.assertTrue(call.ended)
        self.assertEqual(len(self.rows(call)), 1)

    def test_repeat_gives_the_reference_again(self):
        call = self.talk(BAG, DINO, "yes")
        for phrase in ["repeat", "Can you repeat the number?", "Start over", "sorry, what was it?"]:
            with self.subTest(phrase):
                self.assertIn(call.code[0] + ", " + call.code[1], call.turn(phrase))
                self.assertEqual(call.stage, "done")

    def test_status_right_after_filing(self):
        call = self.talk(BAG, DINO, "yes", "What's the status of my report?")
        self.assertIn(STATUS["pending"], call.replies[-1])

    def test_a_second_item_gets_its_own_reference(self):
        for lines in [
            ("I also lost my umbrella on Line 1.", "skip", "yes"),
            ("New report", "my umbrella", "Line 1", "skip", "yes"),
        ]:
            with self.subTest(lines):
                before = self.count()
                call = self.talk(BAG, DINO, "yes")
                first = call.code
                for line in lines:
                    call.turn(line)
                self.assertEqual(call.stage, "done")
                self.assertNotEqual(call.code, first)
                self.assertEqual(self.count(), before + 2)
