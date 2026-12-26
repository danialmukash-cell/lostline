# Lostline

**Track 1 · The Voice AI Agent**

**Tagline**

Two identical backpacks. One detail only the owner knows. A phone call that gets the right lead to the transit desk.

## Project story

If you left a bag on a train, the first thing a busy desk might ask is “What color was it?” That helps until two orange backpacks turn up on the same line. Reading out the identifying details would give a stranger the answers.

Lostline asks the rider to supply the clue. Mira listens for the item and route, accepts corrections, then compares the rider’s description with the desk’s notes. A green T-rex clipped to a zip and a little dinosaur hanging from a zipper can mean the same thing. A local neural model helps connect those descriptions.

A likely match goes to a human reviewer. If the evidence is weak, the rider can still ask for a manual search. Only a clear confirmation creates the report. An eight-digit reference lets a caller check the status later, even from another phone. The desk makes the final ownership decision.

The prototype uses a fictional transit network and inventory. A real deployment would need protected inventory access, retention controls, a secure staff workflow and evaluation on multilingual calls.

## How it uses Twilio

An incoming Twilio Voice webhook returns TwiML with Connect and ConversationRelay. Twilio handles recognition, speech synthesis and interruption during playback. Our Python WebSocket service processes final prompts, handles caller corrections, suppresses stale replies and accepts keypad input on a follow-up call. It runs all-MiniLM-L6-v2 locally with ONNX Runtime, then saves confirmed reports in SQLite. The browser client provides a separate rehearsal path to the same engine.

**Built with**

Twilio Programmable Voice, ConversationRelay, Python, FastAPI, WebSockets, ONNX Runtime, MiniLM, SQLite, JavaScript, Web Speech API.

## Instructions for judges

Call the project number and say “I left my orange backpack on Line 2.” When asked, say “A tiny green dinosaur is hanging from the zipper.” Confirm by saying “Yes, please.” Save the reference. Dial again and enter the eight digits during the greeting. Try the browser’s umbrella and headphones examples for two more cases. No login is needed for the demo. Please use fictional information only.

## Recording plan for a 95-second video

| Time | Picture and sound |
| --- | --- |
| 0–12 s | Start on a **real incoming phone call**. Let the audience hear Mira and the rider say “I left an orange backpack on Line 1.” |
| 12–25 s | Interrupt before confirming. Say “Sorry, Line 2.” Let Mira ask for a detail. |
| 25–42 s | Say “A tiny green dinosaur on the zipper.” Show two illustrated bag records offline without exposing the answer to the caller. |
| 42–57 s | Say “Yes, please.” Capture the spoken reference. Show the new report in the staff review queue. |
| 57–73 s | Change the report status to At desk. Redial and enter the digits to hear the updated status. |
| 73–88 s | Show the architecture diagram. Explain the split between Twilio speech handling, local matching and a human decision. |
| 88–95 s | End with the caller’s benefit. “One call to report it. Eight digits to check back.” |

## Before publishing

Replace the testing instructions with the verified number and hosted demo URL. Add the public repository link with the license visible and a public YouTube link under three minutes. Verify the published number, reference lookup and access through judging. Capture the actual call. The browser simulator alone does not demonstrate telephony. Confirm all personal eligibility and affiliation answers yourself. [Official event](https://twilio.devpost.com/) · [Rules](https://twilio.devpost.com/rules)
