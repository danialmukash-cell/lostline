// The page script with a stand-in for the browser. Run with: node --test tests
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

class Node {
  constructor() {
    this.children = [];
    this.classList = { add() {}, remove() {} };
    this.style = {};
    this.value = this.text = "";
  }
  append(...nodes) {
    this.children.push(...nodes);
  }
  prepend(...nodes) {
    this.children.unshift(...nodes);
  }
  replaceChildren(...nodes) {
    this.children = nodes;
  }
  set textContent(text) {
    this.text = text;
    this.children = [];
  }
  get textContent() {
    return [this.text, ...this.children.map((n) => n.textContent)].join(" ");
  }
  get firstChild() {
    return this.children[0];
  }
  querySelector() {
    return (this.inner ||= new Node());
  }
  setAttribute() {}
  focus() {}
}

function openPage() {
  const nodes = {},
    sockets = [];
  const find = (id) => (nodes[id] ||= new Node());
  class Socket {
    static OPEN = 1;
    readyState = 0;
    constructor() {
      sockets.push(this);
    }
    sent = [];
    send(data) {
      this.sent.push(JSON.parse(data).text);
    }
    close() {
      this.readyState = 3;
      this.onclose();
    }
    addEventListener() {}
  }
  const page = {
    document: {
      getElementById: find,
      querySelector: find,
      createElement: () => new Node(),
      createElementNS: () => new Node(),
    },
    location: { protocol: "http:", host: "localhost" },
    localStorage: { getItem: () => null, setItem() {} },
    navigator: {},
    WebSocket: Socket,
    addEventListener() {},
    requestAnimationFrame: (f) => f(),
    setTimeout: () => 0,
    clearTimeout() {},
  };
  page.window = page;
  vm.createContext(page);
  for (const file of ["privacy.js", "main.js"])
    vm.runInContext(fs.readFileSync(path.join(__dirname, "../web", file), "utf8"), page);
  const answer = (state) => {
    sockets[0].readyState = 1;
    const empty = { item: "", route: "", code: "", next: "", ended: false };
    sockets[0].onmessage({ data: JSON.stringify({ ...empty, ...state }) });
  };
  const type = (text) => {
    nodes.message.value = text;
    nodes.composer.onsubmit({ preventDefault() {} });
  };
  return { nodes, socket: sockets[0], answer, type };
}

const filed = {
  phase: "done",
  message: "Filed for staff review.",
  item: "orange backpack",
  route: "Line 2",
  code: "25623406",
};

test("a lost connection leaves the receipt on the page", () => {
  for (const question of ["", "How long will it take?"]) {
    const page = openPage();
    page.answer({ phase: "item", message: "Hello." });
    page.answer(filed);
    if (question) page.type(question);
    page.socket.close();
    const shown = page.nodes.choices.textContent;
    assert.match(shown, /2562 3406/, question);
    assert.match(shown, /New report/, question);
    assert.match(page.nodes.hint.textContent, /Connection closed/, question);
  }
  const page = openPage();
  page.answer({ phase: "item", message: "Hello." });
  page.answer({ ...filed, ended: true });
  page.socket.close();
  assert.doesNotMatch(page.nodes.hint?.textContent ?? "", /Connection closed/);
});

test("the button for a second item names it, so a pending correction cannot take its place", () => {
  const page = openPage();
  page.answer({ phase: "item", message: "Hello." });
  page.answer({ ...filed, next: "umbrella" });
  const buttons = page.nodes.choices.children.at(-1).children;
  buttons.find((b) => /Report your umbrella/.test(b.textContent)).onclick();
  assert.deepStrictEqual(page.socket.sent, ["My umbrella"]);
});

test("a corrected report goes through the running call", () => {
  const page = openPage();
  page.answer({ phase: "item", message: "Hello." });
  const press = (text) => {
    const buttons = page.nodes.choices.children.at(-1).children;
    buttons.find((b) => b.textContent.includes(text)).onclick();
  };
  page.answer({ ...filed, correction: true });
  press("File a corrected one");
  assert.deepStrictEqual(page.socket.sent, ["New report"]);
  page.answer(filed);
  assert.doesNotMatch(page.nodes.choices.textContent, /corrected/);
  // After the goodbye nothing more can be sent through this call.
  page.answer({ ...filed, correction: true, ended: true });
  assert.doesNotMatch(page.nodes.choices.textContent, /corrected/);
});

test("a connection lost before filing offers to reconnect", () => {
  const page = openPage();
  page.answer({ phase: "confirm", message: "Should I file it?", item: "hat" });
  page.type("yes");
  page.socket.close();
  assert.match(page.nodes.choices.textContent, /Reconnect/);
  assert.match(page.nodes.hint.textContent, /Connection closed/);
});
