# From a call to a reference

```mermaid
flowchart TD
    A[Rider] -->|Incoming phone call| B[Twilio Voice]
    B -->|Signed POST /voice| C[FastAPI]
    C -->|TwiML Connect| D[ConversationRelay]
    B <--> D
    D <-->|Signed WSS /relay · speech events and text| E[Phone adapter]
    F[Browser · speech or text] <-->|Same-origin WS /demo| G[Demo adapter]
    E <--> H[Per-call dialogue state]
    G <--> H
    H -->|Item, route and clue| I[Local MiniLM · ONNX Runtime]
    J[Fictional inventory] --> I
    I -->|Possible lead or abstain| H
    H -->|Explicit yes| K[(Report queue)]
    L[Staff CLI] -->|Review and update| K
    J -->|Stored mark for the suggested item| M[Authenticated review page]
    K -->|Caller clue and lead ID| M
    M -->|Save review decision| K
    K -->|Status only| H
```

The hosted service and staff panel share a PostgreSQL database on the Hostless private network. Replacing the application container preserves confirmed reports. Local runs use SQLite by default. Both stores use the same report fields and session uniqueness checks.

## What happens when two bags look alike

1. The application pre-encodes the inventory’s distinguishing marks and item labels. For each utterance, known nouns can resolve immediately. Unfamiliar wording goes through the local sentence encoder and needs a similarity of 0.65 to count as a category. Below that the caller’s own word is kept, so an earring does not become earphones. An ambiguous bag prompts a clarification.
2. Route, category and optional color narrow the candidates. The caller supplies evidence in their own words. The service scores the best paraphrase per candidate with cosine similarity between normalized, mean-pooled 384-dimensional vectors.
3. A lead needs three things. The clue must resemble a stored mark (0.45), some word or word pair in it must name the mark’s distinctive feature (0.58), and it must beat the next candidate by 0.095. The second test is what tells “a dinosaur on the zipper” from “a scratch on the zipper”. Each clue is matched on its own, so a later remark cannot dilute a good one. Denials, a mark that fell off or sits on another bag, and a conflicting mark color block the lead. A mark that the caller takes back later (“actually, there is no dinosaur”) takes its lead with it. An unusual wording, or “it fell off” without a name, may leave the lead in place; staff verify every lead in person. The naming word must also be closer to the feature than to any other common motif, so a swan is no duck. Each record can list compound lookalikes, such as “mountain bike” for a mountain sticker, and those words are left out before matching. These are prototype thresholds on illustrative data. They are neither probabilities nor a verified identity decision.
4. An unclear clue can get a second attempt. The caller can opt for manual review. Only affirmative confirmation creates a record. A plain “okay” counts only right after the filing question, and a yes to a question that was cut off or never spoken repeats the question. A unique session constraint prevents repeated saves of one report. A second item never replaces the first one. It waits, and gets its own session key and reference after the first is filed, up to three per call. If both were lost on different routes, each keeps its own. Status queries disclose only the review state.
5. A filed report is never changed or withdrawn by the caller. A new fact, such as “it was Line 3”, offers a corrected report that carries the first reference in its note. A remark such as “okay, I have a pen” offers nothing. Staff also read the caller’s own word when it says more than the category, for example “library book” or “sunglasses”.

## Where the code is

`agent/phrases.py` holds pure functions that read one sentence: yes, no, side questions, digits, routes and colors. Consent is a closed list of phrases, read word by word. A reason or a polite “if you can” may follow a yes. A plea without a yes (“please help me find it”), a new fact, a question or a condition asks again. The list is checked in one pass, so that a long repeated line cannot stall the server. “I found it” cancels an open report, but not when the sentence tells where the item was bought, doubts the find or names something else that is still gone. `agent/search.py` recognizes items and matches clues. `agent/dialogue.py` keeps the state of one conversation and decides what to ask next. `agent/phone.py` turns ConversationRelay frames, keys and silence into turns. `app.py` checks signatures and connects the two clients.

## Voice path

The server checks signatures using the Twilio SDK and an explicitly configured external URL. It uses interim recognition results only as a sign that the caller is still speaking. A single worker serializes changes per call. An interrupt advances the response generation, so an earlier search cannot speak over a later correction. The reference of a saved report is the exception and is always spoken. ConversationRelay handles interruption of audio that is already playing. Responses are short complete utterances. The browser uses push-to-interrupt controls. The worker also owns the clock. After 30 seconds of silence Mira asks whether the caller is still there, and after the second unanswered question she says goodbye and sends ConversationRelay an `end` message. When noise cuts her off and no words follow, she repeats the question after eight seconds. Unfinished prompts show that the caller is still speaking, so a long answer is not talked over. A caller who speaks over the goodbye keeps the line. No call recording, outbound dialer or external LLM key is involved.

On a follow-up call the rider can use the keypad or say “Check my report.” The dialogue stores partial spoken digits for this call only. An eight-digit utterance or keypad entry replaces a partial one, and a spoken half can be completed on the keypad. Keys pressed within two seconds after a complete entry belong to that entry, so a doubled key does not spoil the next try. A lookup retrieves the status alone. After four references that do not exist, a call gets no more lookups, even if the rider restarts the dialogue. Checking a real reference again is not limited.

[Twilio WebSocket protocol](https://www.twilio.com/docs/voice/conversationrelay/websocket-messages) · [TwiML settings](https://www.twilio.com/docs/voice/twiml/connect/conversationrelay) · [Webhook security](https://www.twilio.com/docs/usage/webhooks/webhooks-security)
