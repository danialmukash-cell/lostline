# Lostline
[MIT license](LICENSE) · Twilio Voice AI Hackathon · Track 1

Two orange backpacks came off the same train. A rider calls, corrects the line number and describes a toy hanging from the zipper. Mira finds a possible lead and asks permission to file it. A human at the transit desk decides whether the item goes home.

[Live browser demo](https://lostline.hostless.app/) · [Русская инструкция](START_RU.md) · [Devpost copy and recording plan](DEVPOST.md) · [Architecture](ARCHITECTURE.md)

![Lostline browser demo with the voice assistant and three sample reports](docs/call-desk.png)

## Run a local demo

Use Python 3.11 x64. On Windows, double-click **Run.cmd**. The first run needs internet for Python dependencies. It creates a project-local virtual environment and opens [the call desk](http://127.0.0.1:8755). The model weights, tokenizer, font and illustration are included.

On macOS or Linux with a supported x86-64 CPU, from this directory run the following commands.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python launch.py
```

The text path works without accounts or external inference. For microphone access try Chrome or Edge on localhost or HTTPS. Browser speech recognition and synthesis depend on the browser and installed voices and may use online services. Click the mic during playback to interrupt. The browser is a separate client of the same dialogue engine. **It does not place a Twilio phone call.**

### Reproduce the main story

1. Choose the orange backpack example or say “I left my orange backpack on Line 2.”
2. When asked for a clue, say “A little green dinosaur hangs from the zipper.” The agent should offer staff review without reading either stored description aloud.
3. Say “Yes, please.” Save the eight digits and open **My reports**. The status starts at pending. To try a manual search, report a purple scarf on Bus 38. To cancel, decline the last question.
4. To test a correction, start with Line 1, then interrupt or type “Actually, Line 2” before confirming. “Repeat”, “skip” and “start over” are also understood during intake. Ask “Are you a robot?” or “How long will it take?” at any point, and Mira answers and returns to her question.
5. Start a new conversation and say “Check my report.” Read your reference one digit at a time. Pause after four digits and Mira will ask for the remaining four. Say “start over” to clear a partial number. You can also enter an entire reference in **My reports**.
6. After filing, say “I also lost my umbrella on Line 1” for a second report with its own reference, or “Goodbye” to end the call.

### See the staff side

Open the [staff review queue](http://127.0.0.1:8755/desk) and sign in as `desk` with the password printed in the launcher window. Refresh the queue after filing a report, or find one by its reference. Each tab shows its latest 100 reports and the total. The orange backpack example should show candidate `B-024`. Move it to **At desk**, then check the reference again in the browser or by phone. Report lookups return a generic status.

The reviewer can compare the rider’s exact words with the stored mark. The caller only hears the review status on a follow-up call.

![Sample review showing the rider’s clue and the suggested item’s inventory mark](docs/review-queue.png)

The launcher generates a password each time it starts, unless `LOSTLINE_DESK_PASSWORD` is set. When serving `app:app` directly, leave the variable unset to disable the staff routes, or set a strong ASCII password through a secret manager and serve the desk only over HTTPS.

The CLI is also available. From the same environment and database as the server, run `python desk.py` to see the queue. Run `python desk.py --update 12345678 desk` using the actual reference. The state values are `pending`, `desk` and `closed`.

`LOSTLINE_DB` overrides the default `data/reports.sqlite3`. The server stores a reference, item, route, optional clue, possible lead ID, timestamp, channel, session key and review state. It does not save audio, the full conversation or the caller’s phone number. The agent asks callers to leave out names, addresses and phone numbers, and it drops a name when the sentence introduces one. A bare name, or one read from a label (“it says Anna Smith”), can still enter the clue. Use fictional information. The browser remembers up to 20 reports locally. Clearing history does not delete server records.

## Hostless deployment

Use the repository Dockerfile with [hostless.yaml](hostless.yaml). The single web replica uses up to 0.09 vCPU and 256 MiB RAM. Create a PostgreSQL database with 0.2 vCPU, 256 MiB RAM and 512 MiB storage in the same project. Link its connection string as the runtime secret `DATABASE_URL`. Set a separate `LOSTLINE_DESK_PASSWORD` for staff. The hosted app needs no local data disk when connected to PostgreSQL. Local runs without a database URL keep using SQLite.

Check `/health`, file a fictional report and verify its reference again after a restart. Set `PUBLIC_BASE_URL` to the actual HTTPS origin and add `TWILIO_AUTH_TOKEN` only when enabling phone calls. Keep all credentials outside the repository. To exercise the optional PostgreSQL integration test locally, set `TEST_PG_URL` to a disposable PostgreSQL database before running the test suite.

## Connect a real Twilio number

The included phone adapter is ready for live testing. Credentials, a phone number and a hosting account are yours to add. No outgoing call endpoint is present.

1. Use a Twilio account with access to [ConversationRelay](https://www.twilio.com/docs/voice/conversationrelay/onboarding), complete the required onboarding and obtain a voice-capable number. Check your available balance and the [hackathon resources](https://twilio.devpost.com/resources) first.
2. Put the app online. The **Put online** workflow deploys it to Fly.io with [fly.toml](fly.toml) and needs the repository secrets `FLY_API_TOKEN` (an organization token), `LOSTLINE_DESK_PASSWORD` and `TWILIO_AUTH_TOKEN`. [render.yaml](render.yaml) is a blueprint for Render. Both keep the reports on a disk, and both fill in the public address themselves, so step 3 is only for other hosts. The [guide in Russian](HOSTING_RU.md) has every click. Elsewhere, serve the app behind a trusted TLS reverse proxy. Use one public hostname, standard HTTPS, no path prefix and WebSocket upgrades on `/relay` and `/demo`. Preserve the Host header. Keep the SQLite file on persistent storage. For local testing, a trusted HTTPS tunnel can forward to port 8755. Keep the tunnel URL stable.
3. Set `PUBLIC_BASE_URL` to your external origin such as `https://lostline.example.org`. Set `TWILIO_AUTH_TOKEN` through a secret manager or a private environment variable. Never commit it. Restart the server after setting both values. This demo uses Twilio's account-token webhook signatures. A custom shared signing key would need separate configuration in code.
4. In the number’s incoming voice configuration set **A call comes in** to **Webhook**, method **HTTP POST**, URL `https://your-host/voice`. Replace the hostname. The signed webhook returns TwiML that starts a session at `wss://your-host/relay`. Both entrances reject unsigned traffic. `GET /health` reports configuration presence only.
5. Call the number, test the three turns above, hang up and dial again. Speak the reference digit by digit or use the keypad. Press `*` to clear a partial keypad entry and `#` to finish one early. Half a reference may be spoken and the other half keyed. Test both input methods. A silent caller is asked twice and then released, so a forgotten call does not keep running. If you hear an error, inspect Twilio's Debugger, the exact external hostname, signature settings, proxy upgrades, account entitlements and your balance. Keep signature validation enabled.

For a server with Python dependencies installed, run `python -m uvicorn app:app --host 0.0.0.0 --port 8000 --ws-max-size 65536 --no-access-log` behind the proxy. A Dockerfile is provided for linux/amd64 as an alternative. The image runs as UID 10001. For SQLite, mount a volume writable by that user at `/service/data`. For a root-owned disk on a host that permits changing UID, build with `--build-arg LOSTLINE_START_UID=0` to hand over the volume before dropping privileges. Use an edge rate limit, short call limits and spending alerts before public exposure.

## Verification

Run `python -m unittest discover -s tests -v` from this directory in the installed environment, and `node --test` for the browser’s privacy filter and lost connections. GitHub Actions runs both on Linux and Windows and starts the Docker image. The suite uses real local MiniLM inference, a temporary database, simulated signed Twilio messages, and browser WebSocket requests. It does not contact Twilio. `tests/clues.json` holds 373 true descriptions and 377 of something else, written without seeing the code. On its first run on the newest 240 of them, the matcher found the item for 117 of 120 owners and gave a false lead for 3 of 120 others. One author wrote each set after reading the marks, so real callers will do worse. The rules were tuned on these descriptions afterwards, and the suite fails if the matcher loses more than a few of them or ever names a wrong item. Live speech recognition, carrier audio quality, the public proxy and a real call require a separate test.

## Scope and credits

This is an English-language prototype with ten fictional items. Its semantic classifier and clue matcher use a neural sentence encoder. Dialogue, consent, route extraction and database operations use explicit code. The agent handles a bounded set of phrases and says so when it has no answer. Similarity can miss a good lead or nominate a wrong one. References disclose a generic status and cannot serve as proof of ownership. For deployment with real inventory, keep evidence outside the public repository, add authenticated staff access, retention limits, abuse controls and operational review.

- Original code under [MIT](LICENSE). Art created for this prototype using OpenAI image generation. The city view is an illustration inspired by Almaty. The transit network is fictional.
- [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41), Sentence Transformers, [Apache 2.0](model/LICENSE.txt). The unmodified `onnx/model_quint8_avx2.onnx` and `tokenizer.json` come from the linked revision. Model SHA-256 `b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21`.
- [DM Sans](https://fontsource.org/fonts/dm-sans/about) Latin variable font, [SIL OFL](web/assets/OFL.txt). Third-party components retain their own licenses.
