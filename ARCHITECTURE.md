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
    H -->|Explicit yes| K[(SQLite queue)]
    L[Staff CLI] -->|Review and update| K
    J -->|Stored mark for the suggested item| M[Authenticated review page]
    K -->|Caller clue and lead ID| M
    M -->|Save review decision| K
    K -->|Status only| H
```

## What happens when two bags look alike

1. The application pre-encodes the inventory’s distinguishing marks and item labels. For each utterance, known nouns can resolve immediately. Unfamiliar wording goes through the local sentence encoder. An ambiguous bag prompts a clarification.
2. Route, category and optional color narrow the candidates. The caller supplies evidence in their own words. The service scores the best paraphrase per candidate with cosine similarity between normalized, mean-pooled 384-dimensional vectors.
3. A lead needs a score of at least 0.53 and a gap of at least 0.095 over the next candidate, when present. Explicit negation or a conflicting mark color blocks the lead. These are prototype thresholds on illustrative data. They are neither probabilities nor a verified identity decision.
4. An unclear clue can get a second attempt. The caller can opt for manual review. Only affirmative confirmation creates a record. A unique session constraint prevents repeated saves for that call. Status queries disclose only the review state.

## Voice path

The server checks signatures using the Twilio SDK and an explicitly configured external URL. It ignores interim recognition results. A single worker serializes changes per call. An interrupt advances the response generation, so an earlier search cannot speak over a later correction. ConversationRelay handles interruption of audio that is already playing. Responses are short complete utterances. The browser uses push-to-interrupt controls. No call recording, outbound dialer or external LLM key is involved.

On a follow-up call the rider can use the keypad or say “Check my report.” The dialogue stores partial spoken digits for this call only. An eight-digit utterance replaces a partial entry. A lookup retrieves the status alone. The application limits each call to four lookups, even if the rider restarts the dialogue.

[Twilio WebSocket protocol](https://www.twilio.com/docs/voice/conversationrelay/websocket-messages) · [TwiML settings](https://www.twilio.com/docs/voice/twiml/connect/conversationrelay) · [Webhook security](https://www.twilio.com/docs/usage/webhooks/webhooks-security)
