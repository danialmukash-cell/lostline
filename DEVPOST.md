# Lostline

**Track 1 · The Voice AI Agent**

**Tagline**

Lostline helps transit riders report a lost item by phone and check back using an eight-digit reference.

## Project story

If you left a bag on a train, the first thing a busy desk might ask is “What color was it?” That helps until two orange backpacks turn up on the same line. Reading out the identifying details would give a stranger the answers.

Lostline asks the rider to supply the clue. Mira listens for the item and route, accepts corrections, then compares the rider’s description with the desk’s notes. A green T-rex clipped to a zip and a little dinosaur hanging from a zipper can mean the same thing. A local neural model helps connect those descriptions.

A likely match goes to a human reviewer. If the evidence is weak, the rider can still ask for a manual search. Only a clear confirmation creates the report. An eight-digit reference lets a caller check the status later, even from another phone. The desk makes the final ownership decision.

The prototype uses a fictional transit network and inventory. A real deployment would need protected inventory access, retention controls, a secure staff workflow and evaluation on multilingual calls.

## How it uses Twilio

An incoming Twilio Voice webhook returns TwiML with Connect and ConversationRelay. Twilio handles recognition, speech synthesis and interruption during playback. Our Python WebSocket service processes final prompts, handles caller corrections and suppresses stale replies. It notices a silent caller, asks twice and then ends the session with an `end` message. On a follow-up call it accepts spoken digits across several turns or keypad input. It runs all-MiniLM-L6-v2 locally with ONNX Runtime, then saves confirmed reports in PostgreSQL on Hostless. Local installations default to SQLite. The [browser demo](https://lostline.hostless.app/) uses the same dialogue and matching engine.

**Built with**

Twilio Programmable Voice, ConversationRelay, Python, FastAPI, WebSockets, ONNX Runtime, MiniLM, PostgreSQL, SQLite, Hostless, JavaScript, Web Speech API.

## Instructions for judges

For the [browser demo](https://lostline.hostless.app/), type or speak the sample phrases using fictional details. For the phone test, call the project number and say “I left my orange backpack on Line 2.” When asked, say “A tiny green dinosaur is hanging from the zipper.” Confirm by saying “Yes, please.” Save the reference. Dial again, say “Check my report” and read the digits in two groups of four. You can also key in all eight digits. A new report starts in staff review. Go off script if you like: correct yourself, ask “Are you a robot?”, or report a second item. The browser’s umbrella and headphones examples offer two more cases. The caller demo requires no login. The staff queue at /desk uses the login given in the private testing notes of this submission. Please use fictional information only.

## Recording plan for a 95-second video

| Time | Picture and sound |
| --- | --- |
| 0–12 s | Start on a **real incoming phone call**. Let the audience hear Mira and the rider say “I left an orange backpack on Line 1.” |
| 12–25 s | Interrupt before confirming. Say “Sorry, Line 2.” Let Mira ask for a detail. |
| 25–42 s | Say “A tiny green dinosaur on the zipper.” Let Mira explain that a staff member must verify the possible match. |
| 42–57 s | Say “Yes, please.” Capture the spoken reference. Refresh the review queue and point out the caller’s words next to the inventory mark for B-024. |
| 57–73 s | Set the status to At desk. Cut to the second call, read the reference in two parts and play the updated status. |
| 73–88 s | Show the architecture diagram. Explain the split between Twilio speech handling, local matching and a human decision. |
| 88–95 s | End with the caller’s benefit. “One call to report it. Eight digits to check back.” |

## Before publishing

Use the [public repository](https://github.com/danialmukash-cell/lostline) with its [MIT license](LICENSE) for the code field. Add the tested international number, working demo URL and public YouTube video under three minutes. Set a fixed `LOSTLINE_DESK_PASSWORD` on the host and put it only in the testing instructions of the submission form, never in this repository. Verify the call, reference lookup and access through judging, which ends on 16 February 2027. Confirm personal eligibility and affiliation answers. [Official event](https://twilio.devpost.com/) · [Rules](https://twilio.devpost.com/rules)
