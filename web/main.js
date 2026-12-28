"use strict";
const $ = (id) => document.getElementById(id);
const station = document.querySelector(".station");
const samples = [
  [
    "bag",
    "I left my orange backpack on Line 2.",
    "A little green dinosaur hangs from the zipper.",
  ],
  [
    "cans",
    "I lost my headphones on Bus 12.",
    "There’s red tape on the left ear cup.",
  ],
  [
    "umbrella",
    "I forgot my blue umbrella on Line 1.",
    "The wooden handle looks like a duck.",
  ],
];
const historyKey = "lostline-tickets-v1";
const synth = window.speechSynthesis;
const Recognizer = window.SpeechRecognition || window.webkitSpeechRecognition;
const address =
  (location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/demo";
let ws,
  phase = "loading",
  waiting = false,
  sample = null,
  state,
  audio = false;
let inCall = false,
  speechToken = 0,
  listener = null,
  lastReply = "",
  timeout;
let historyList = [];
function readHistory() {
  // Another tab may have saved a report since this one was opened.
  try {
    historyList = JSON.parse(localStorage.getItem(historyKey) || "[]").filter(
      (v) => v && /^\d{8}$/.test(v.code),
    );
  } catch {}
}
readHistory();
function count() {
  $("count").hidden = !historyList.length;
  $("count").textContent = historyList.length;
}
count();
function node(tag, text = "", cls = "") {
  const n = document.createElement(tag);
  n.className = cls;
  n.textContent = text;
  return n;
}
function icon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  const use = document.createElementNS(svg.namespaceURI, "use");
  use.setAttribute("href", "#" + name);
  svg.append(use);
  svg.setAttribute("aria-hidden", "true");
  return svg;
}
function button(text, fn, cls = "", symbol = "") {
  const b = node("button", text, cls);
  b.type = "button";
  if (symbol) b.prepend(icon(symbol));
  b.onclick = fn;
  return b;
}
for (const [i, h] of [
  4, 8, 14, 9, 4, 9, 20, 31, 19, 9, 16, 7, 4, 10, 17, 34, 41, 23, 12, 22, 15, 6,
  5, 12, 19, 12, 7, 5, 14, 24, 31, 16, 8, 4, 8, 14, 8, 4,
].entries()) {
  const bar = node("i");
  bar.style.height = h + "px";
  bar.style.animationDelay = -(i * 0.19) + "s";
  document.querySelector(".waveform").append(bar);
}
function notice(s = "") {
  $("hint").textContent = s;
  $("hint").hidden = !s;
}
function message(text, mine = false) {
  const line = node("div", "", mine ? "turn mine" : "turn"),
    content = node("div");
  if (!mine) {
    const avatar = node("span", "", "avatar");
    avatar.append(icon("wave"));
    line.append(avatar);
    content.append(
      node("strong", "Mira"),
      node(
        "time",
        new Date().toLocaleTimeString("en-US", {
          hour: "numeric",
          minute: "2-digit",
        }),
      ),
    );
  }
  content.append(node("p", text));
  line.append(content);
  $("log").append(line);
}
function scrollEnd() {
  requestAnimationFrame(() => {
    $("thread").scrollTop = $("thread").scrollHeight;
  });
}
function receipt(ticket) {
  const block = node("div", "", "receipt"),
    number = node(
      "div",
      ticket.code.slice(0, 4) + " " + ticket.code.slice(4),
      "numbers",
    );
  const copy = button(
    "",
    async () => {
      try {
        await navigator.clipboard.writeText(ticket.code);
        copy.replaceChildren(icon("check"));
        setTimeout(() => copy.replaceChildren(icon("copy")), 1500);
      } catch {
        number.firstChild.textContent = ticket.code;
      }
    },
    "tool",
    "copy",
  );
  copy.setAttribute("aria-label", "Copy reference");
  number.append(copy);
  block.append(
    node("small", "Report reference"),
    number,
    node("p", ticket.item + " · " + ticket.route),
  );
  return block;
}
function suggest(label, symbol, fn) {
  const b = button(label, fn, "sample");
  const disc = node("span", "", symbol);
  disc.append(icon(symbol));
  b.prepend(disc);
  b.append(icon("arrow"));
  $("choices").append(b);
}
function choices(s) {
  const list = $("choices");
  list.replaceChildren();
  const buttons = node("div", "", "actions");
  if (phase === "item" && !s.item) {
    list.append(node("h3", "Try a sample report"));
    samples.forEach((ex) =>
      suggest(ex[1], ex[0], () => {
        sample = ex;
        submit(ex[1]);
      }),
    );
  } else if (phase === "lookup") {
    buttons.append(
      button("Clear digits", () => submit("Start over")),
      button("New report", () => submit("New report")),
    );
    list.append(buttons);
  } else if (phase === "detail" || phase === "retry") {
    const ex = samples.find(
      (ex) =>
        s.item.includes(
          { bag: "backpack", cans: "headphones", umbrella: "umbrella" }[ex[0]],
        ) && ex[1].includes(s.route),
    );
    if (sample && sample === ex && phase === "detail") {
      list.append(node("h3", "Sample caller’s reply"));
      suggest(ex[2], ex[0], () => submit(ex[2]));
    } else {
      buttons.append(
        button("Skip this detail", () => submit("Skip"), "secondary"),
      );
      list.append(buttons);
    }
  } else if (phase === "route") {
    for (const label of ["Line 1", "Line 2", "Bus 12", "Skip"])
      buttons.append(button(label, () => submit(label)));
    list.append(buttons);
  } else if (phase === "confirm") {
    buttons.append(
      button(
        "Yes, file report",
        () => submit("Yes, please."),
        "primary",
        "check",
      ),
      button("Cancel", () => submit("Cancel.")),
    );
    list.append(buttons);
  } else if (phase === "done" || phase === "cancelled") {
    if (s.code) {
      const ticket = { item: s.item, route: s.route, code: s.code };
      list.append(receipt(ticket));
      readHistory();
      if (!historyList.some((r) => r.code === s.code)) {
        historyList = [ticket, ...historyList].slice(0, 20);
        try {
          localStorage.setItem(historyKey, JSON.stringify(historyList));
        } catch {
          notice("Save the reference. History is unavailable in this browser.");
        }
        count();
      }
    }
    if (s.next)
      buttons.append(
        button(
          `Report your ${s.next}`,
          () => (ready() ? submit(`My ${s.next}`) : reset()),
          "primary",
        ),
      );
    if (s.correction && ready() && !s.ended)
      buttons.append(
        button("File a corrected one", () => submit("New report"), "primary"),
      );
    buttons.append(
      button(
        "New report",
        reset,
        s.next || s.correction ? "" : "primary",
        "refresh",
      ),
    );
    if (s.code)
      buttons.append(button("Check status", () => showHistory(s.code)));
    list.append(buttons);
  }
  scrollEnd();
}
function filed() {
  return phase === "done";
}
function finished() {
  // A filed report ends the conversation only after goodbye or a lost connection.
  return filed() && (state.ended || ws?.readyState !== WebSocket.OPEN);
}
function ready() {
  return ws?.readyState === WebSocket.OPEN && !waiting && phase !== "loading";
}
function enable() {
  $("send").disabled = !ready() || finished() || !$("message").value.trim();
  $("message").disabled = finished();
  $("restart").disabled = waiting;
  $("call").disabled = !ready() && !inCall && !filed();
  $("call").querySelector("span").textContent = inCall
    ? "End voice call"
    : filed()
      ? "New voice call"
      : "Start voice call";
}
function connect(autoVoice = false) {
  const sock = new WebSocket(address);
  ws = sock;
  enable();
  sock.onmessage = (event) => {
    if (ws !== sock) return;
    const s = JSON.parse(event.data);
    if (s.lookup) return;
    clearTimeout(timeout);
    waiting = false;
    state = s;
    phase = s.phase;
    lastReply = s.message;
    message(s.message);
    choices(s);
    enable();
    if (autoVoice) {
      autoVoice = false;
      startVoice();
    } else if (audio || inCall) speak(s.message, s.ended);
  };
  sock.onclose = () => {
    if (ws !== sock) return;
    clearTimeout(timeout);
    waiting = false;
    endVoice();
    enable();
    if (finished()) {
      if (state.ended) return;
      choices(state);
      notice("Connection closed. Your report stays filed.");
    } else {
      notice("Connection closed. Start over to reconnect.");
      $("choices").replaceChildren(
        button("Reconnect", reset, "secondary", "refresh"),
      );
    }
  };
}
function reset(start = false) {
  endVoice();
  clearTimeout(timeout);
  ws?.close();
  sample = null;
  phase = "loading";
  waiting = false;
  lastReply = "";
  $("log").replaceChildren();
  $("choices").replaceChildren();
  $("message").value = "";
  notice();
  connect(start === true);
}
function submit(value) {
  if (!ready() || finished() || !value.trim()) return;
  if (value.length > 400) {
    notice("Please use a shorter description.");
    return;
  }
  const reference =
    ["item", "lookup", "done"].includes(phase) &&
    privacy.isReference(value, phase === "lookup");
  if (!reference && privacy.isPrivate(value)) {
    const refusal =
      "Please leave out private details. Use My reports for references.";
    notice(refusal);
    if (inCall) speak(refusal);
    return;
  }
  stopListening();
  silence();
  notice();
  waiting = true;
  $("choices").replaceChildren();
  $("message").value = "";
  message(reference ? "Reference digits" : value, true);
  scrollEnd();
  enable();
  if (inCall) $("voiceState").textContent = "Searching…";
  ws.send(JSON.stringify({ text: value }));
  timeout = setTimeout(() => {
    ws.close();
  }, 16000);
}
$("composer").onsubmit = (e) => {
  e.preventDefault();
  submit($("message").value.trim());
};
$("message").oninput = enable;
$("restart").onclick = reset;
$("desk").onclick = () => {
  if (filed()) reset();
  else $("message").focus();
};
function soundButton() {
  $("sound").setAttribute("aria-pressed", String(audio));
  $("sound").title = audio ? "Mute replies" : "Read replies aloud";
  $("sound").replaceChildren(icon(audio ? "volume" : "quiet"));
}
$("sound").onclick = () => {
  if (!synth) {
    notice("Speech playback is unavailable. Try Chrome or Edge.");
    return;
  }
  audio = !audio;
  if (inCall && !audio) previousAudio = false;
  soundButton();
  if (audio && lastReply) speak(lastReply);
  else {
    silence();
    if (inCall) listen();
  }
};
function silence() {
  speechToken++;
  synth?.cancel();
}
function stopListening() {
  const current = listener;
  listener = null;
  station.classList.remove("listening");
  if (current) current.abort();
}
function speak(text, last = false) {
  silence();
  stopListening();
  if (!synth || !audio) {
    if (inCall) last ? endVoice() : listen();
    return;
  }
  if (inCall) $("voiceState").textContent = "Speaking…";
  const token = speechToken;
  const say = new SpeechSynthesisUtterance(
    text.replace(/\d{4} \d{4}/, (m) => m.replace(" ", "").split("").join(", ")),
  );
  say.lang = "en-US";
  const voice = synth
    .getVoices()
    .find(
      (v) =>
        v.lang === "en-US" &&
        /Zira|Aria|Samantha|Jenny|Google US English/.test(v.name),
    );
  if (voice) say.voice = voice;
  say.rate = 1.02;
  const resume = () => {
    if (token !== speechToken) return;
    if (inCall) finished() || last ? endVoice() : listen();
  };
  say.onend = resume;
  say.onerror = () => {
    if (token === speechToken) {
      notice("Voice playback failed. You can still type.");
      resume();
    }
  };
  synth.speak(say);
}
function heardNothing() {
  // One pause must not end the call, but a muted microphone must not loop.
  silences += 1;
  if (silences > 2) {
    endVoice();
    notice("I didn’t hear anything. Press Start voice call to try again, or type.");
  } else speak("I didn’t hear anything. Go ahead when you’re ready.");
}
function listen() {
  if (!inCall || waiting) return;
  if (finished()) {
    endVoice();
    return;
  }
  silence();
  stopListening();
  const rec = new Recognizer();
  listener = rec;
  rec.lang = "en-US";
  rec.continuous = false;
  rec.interimResults = true;
  rec.maxAlternatives = 1;
  rec.onstart = () => {
    if (listener === rec) {
      $("voiceState").textContent = "Listening…";
      station.classList.add("listening");
    }
  };
  rec.onresult = (e) => {
    if (listener !== rec) return;
    const r = e.results[e.resultIndex];
    if (r.isFinal) {
      silences = 0;
      submit(r[0].transcript.trim());
    } else $("voiceState").textContent = "Hearing you…";
  };
  rec.onerror = (e) => {
    if (listener !== rec) return;
    if (e.error === "no-speech") {
      heardNothing();
      return;
    }
    endVoice();
    notice(
      {
        "not-allowed":
          "Allow the microphone in your browser, or switch to typing.",
        network:
          "Browser speech recognition is offline. Text and examples still work.",
      }[e.error] ||
        "The microphone is unavailable. You can still type your reply.",
    );
  };
  rec.onend = () => {
    if (listener === rec) heardNothing();
  };
  try {
    rec.start();
  } catch {
    endVoice();
    notice("Could not start the microphone. Try typing.");
  }
}
let previousAudio = false,
  silences = 0;
function startVoice() {
  if (!Recognizer || !window.isSecureContext) {
    notice(
      "Use Chrome or Edge on localhost or HTTPS for voice. You can also type.",
    );
    return;
  }
  notice();
  inCall = true;
  silences = 0;
  previousAudio = audio;
  audio = !!synth;
  soundButton();
  station.classList.add("active");
  $("barge").hidden = false;
  $("subline").textContent = "Tap the mic to interrupt";
  enable();
  speak(lastReply);
}
function endVoice() {
  stopListening();
  silence();
  station.classList.remove("active");
  $("barge").hidden = true;
  if (inCall) audio = previousAudio;
  inCall = false;
  soundButton();
  enable();
  $("voiceState").textContent = "AI voice assistant";
  $("subline").textContent = "Browser call  ·  English (US)";
}
$("call").onclick = () =>
  inCall ? endVoice() : filed() ? reset(true) : startVoice();
$("barge").onclick = listen;
function dialog(title) {
  endVoice();
  $("modalTitle").textContent = title;
  $("body").replaceChildren();
  $("modal").showModal();
}
$("dismiss").onclick = () => $("modal").close();
$("modal").onclick = (e) => {
  if (e.target === $("modal")) {
    const b = $("modal").getBoundingClientRect();
    if (
      e.clientX < b.left ||
      e.clientX > b.right ||
      e.clientY < b.top ||
      e.clientY > b.bottom
    )
      $("modal").close();
  }
};
$("help").onclick = () => {
  dialog("How it works");
  const sections = [
    [
      "1. Describe your item",
      "Speak in English, type, or choose an example. Tell Mira what you lost and which line or bus you took. Say “Actually, Line 2” to correct a route.",
    ],
    [
      "2. Add one distinguishing detail",
      "A local MiniLM model compares your clue with fictional inventory. The desk keeps its own descriptions private. You can skip a question.",
    ],
    [
      "3. Confirm before filing",
      "Say yes to file a report. To follow up, start a new conversation and say “Check my report.” Read the eight digits one by one, pausing halfway if you like.",
    ],
    [
      "About this demo",
      "No real transit operator is contacted. Browser calls use your browser’s speech services, which may process audio online. Confirmed reports store item, route and clue on this server. This browser remembers up to 20 references. Use fictional details only.",
    ],
  ];
  sections.forEach(([title, body]) =>
    $("body").append(node("h3", title), node("p", body)),
  );
};
function checkStatus(digits, done) {
  // A closed conversation keeps its receipt on screen, so the check gets a socket of its own.
  const own = !ready(),
    sock = own ? new WebSocket(address) : ws;
  const ask = () => sock.send(JSON.stringify({ status: digits }));
  const finish = (text) => {
    clearTimeout(timer);
    sock.removeEventListener("message", answer);
    sock.removeEventListener("close", lost);
    if (own) sock.close();
    done(text);
  };
  const answer = (event) => {
    const s = JSON.parse(event.data);
    if (s.lookup === digits) finish(s.message);
  };
  const lost = () => finish("The desk is offline. Please try again later.");
  const timer = setTimeout(
    () => finish("The desk did not answer. Please try again."),
    8000,
  );
  sock.addEventListener("message", answer);
  sock.addEventListener("close", lost);
  if (own) sock.onopen = ask;
  else ask();
}
function showHistory(code = "") {
  dialog("My reports");
  readHistory();
  count();
  const form = node("form"),
    inp = node("input"),
    out = node("p");
  out.setAttribute("role", "status");
  inp.id = "lookup";
  inp.placeholder = "8-digit reference";
  inp.setAttribute("aria-label", "Report reference");
  inp.inputMode = "numeric";
  inp.maxLength = 20;
  inp.required = true;
  const lookup = (value) => {
    inp.value = value;
    const digits = value.replace(/\D/g, "");
    if (!/^\d{8}$/.test(digits)) {
      out.textContent = "Enter the eight digits of your reference.";
      return;
    }
    out.textContent = "Checking…";
    checkStatus(digits, (text) => {
      if (inp.value === value) out.textContent = text;
    });
  };
  const check = node("button", "Check status", "primary");
  form.onsubmit = (e) => {
    e.preventDefault();
    lookup(inp.value);
  };
  form.append(inp, check);
  $("body").append(
    node("h3", "Look up a report"),
    form,
    out,
    node("hr"),
    node("h3", "Saved in this browser"),
  );
  if (!historyList.length)
    $("body").append(
      node("p", "Once you file a report, your reference will appear here."),
    );
  for (const t of historyList) {
    const card = receipt(t);
    card.append(
      button(
        "Check this report",
        () => {
          lookup(t.code);
          $("modal").scrollTop = 0;
        },
        "secondary",
      ),
    );
    $("body").append(card);
  }
  if (historyList.length)
    $("body").append(
      button(
        "Clear browser history",
        () => {
          historyList = [];
          count();
          try {
            localStorage.removeItem(historyKey);
          } catch {}
          $("modal").close();
          showHistory();
        },
        "secondary",
      ),
    );
  if (code) lookup(code);
}
$("history").onclick = () => showHistory();
window.addEventListener("pagehide", () => {
  endVoice();
  ws?.close();
});
connect();
