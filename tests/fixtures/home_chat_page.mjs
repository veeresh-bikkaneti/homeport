// Runs the real home-chat.js against a pretend page and a pretend server, so a test can decide who answers first.
// Usage: node home_chat_page.mjs <scenario>. Prints one JSON object of what happened.

class Node {
  constructor(tag) {
    this.tag = tag; this.kids = []; this.parent = null; this.attrs = {}; this.on = {};
    this.className = ""; this.value = ""; this.hidden = false; this.disabled = false;
    const names = () => this.className.split(" ").filter(Boolean);
    this.classList = {
      add: (n) => this.classList.toggle(n, true),
      remove: (n) => this.classList.toggle(n, false),
      toggle: (n, on) => { this.className = names().filter((x) => x !== n).concat(on ? [n] : []).join(" "); },
    };
  }
  get textContent() { return this.kids.map((k) => (typeof k === "string" ? k : k.textContent)).join(""); }
  set textContent(text) { this.kids = []; if (String(text)) this.kids.push(String(text)); }
  get children() { return this.kids.filter((k) => typeof k !== "string"); }
  get lastElementChild() { return this.children.at(-1) || null; }
  append(...more) { for (const k of more) { if (typeof k !== "string") k.parent = this; this.kids.push(k); } }
  remove() { if (this.parent) this.parent.kids = this.parent.kids.filter((k) => k !== this); this.parent = null; }
  before(node) { node.parent = this.parent; this.parent.kids.splice(this.parent.kids.indexOf(this), 0, node); }
  replaceWith(node) { this.before(node); this.remove(); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return this.attrs[k] ?? null; }
  addEventListener(type, fn) { this.on[type] = fn; }
  contains(node) { return node === this || this.children.some((k) => k.contains(node)); }
  focus() {}
  all() { return this.children.flatMap((k) => [k, ...k.all()]); }
  querySelectorAll(sel) {
    if (sel.startsWith("[")) return this.all().filter((n) => sel.slice(1, -1) in n.attrs);
    const want = sel.split(".").filter(Boolean);
    return this.all().filter((n) => want.every((w) => n.className.split(" ").includes(w)));
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

globalThis.document = { createElement: (tag) => new Node(tag), activeElement: null, querySelector: () => null };

const drain = async () => { for (let i = 0; i < 20; i++) await new Promise((done) => setImmediate(done)); };
const json = (data, status = 200) => ({ ok: status < 400, status, headers: { get: () => "application/json" }, json: async () => data });

const chats = [{ id: 1, title: "Old", archived: false }];
const streams = [];     // one per message that left the page: its body, and the handles to answer it
let holdNewChat = false;
let answerNewChat = null;

function stream(body, signal) {
  const queue = [];
  let wake = null, fail = null;
  const one = {
    body,
    aborted: false,
    frame(data) { queue.push({ done: false, value: new TextEncoder().encode(JSON.stringify(data) + "\n") }); wake?.(); },
    end() { queue.push({ done: true }); wake?.(); },
  };
  signal.addEventListener("abort", () => {
    one.aborted = true;
    fail?.(Object.assign(new Error("aborted"), { name: "AbortError" }));
  });
  streams.push(one);
  const read = () => new Promise((resolve, reject) => {
    fail = reject;
    wake = () => { if (queue.length) { wake = null; resolve(queue.shift()); } };
    wake();
  });
  return { ok: true, status: 200, headers: { get: () => "application/x-ndjson" }, body: { getReader: () => ({ read }) } };
}

globalThis.fetch = async (path, options) => {
  const body = options.body ? JSON.parse(options.body) : null;
  if (path === "/api/chat/stream") return stream(body, options.signal);
  if (path === "/api/chat/personas") return json({ personas: [{ id: "p", name: "Pat" }] });
  if (path === "/api/chat/personas/p/chats") {
    const make = () => { chats.push({ id: 2, title: "New chat", archived: false }); return json({ chat: chats[1] }, 201); };
    if (!holdNewChat) return make();
    return new Promise((resolve) => { answerNewChat = (ok) => resolve(ok ? make() : json({ error: "chat storage failed" }, 500)); });
  }
  if (path === "/api/chat/personas/p") {
    return json({ persona: { id: "p" }, chat_id: chats.at(-1).id, chats: [...chats], history: [], facts: [], answering: { model: "a:7b" } });
  }
  throw new Error("unexpected request " + path);
};

const { mount, update } = await import("./components/home-chat.js");
const root = new Node("div");
mount(root);
await drain();

const button = (label) => root.all().find((n) => n.tag === "button" && n.textContent === label);
const box = root.querySelector(".chat-msg");
const click = async (label) => { button(label).on.click(); await drain(); };
const enter = async (text) => { box.value = text; box.on.keydown({ key: "Enter" }); await drain(); };
const sent = () => streams.map((s) => ({ message: s.body.message, chat_id: s.body.chat_id }));
const onScreen = () => root.querySelectorAll(".chat-line").map((n) => n.textContent);
const finish = async (s, chat_id) => { s.frame({ type: "done", chat_id }); s.end(); await drain(); };

const switched = async (model) => {
  update({ screens: { chat: { switched_model: model ? { value: model } : { not_reported: "none" } } } });
  await drain();
};
const switchLines = () => root.querySelectorAll(".chat-switch").map((n) => n.textContent);
const answer = async (s, model) => { s.frame({ type: "done", chat_id: 1, answering: { model } }); s.end(); await drain(); };

const scenarios = {
  async switch_during_reply() {
    await switched("");  // the first view only sets the baseline
    await enter("first");
    await switched("b:7b");
    await answer(streams[0], "a:7b");  // the reply already on its way was written by the old model
    const afterOld = switchLines();
    await enter("second");
    await answer(streams[1], "b:7b");
    return { afterOld, afterNew: switchLines() };
  },
  async during_reply() {
    await enter("old secret");
    await click("New chat");
    await enter("fresh start");
    const oldReplyStopped = streams[0].aborted;
    await finish(streams[0], 1);  // the old reply's last words arrive late
    if (streams[1]) await finish(streams[1], 2);
    await enter("and again");
    return { sent: sent(), oldReplyStopped };
  },
  async slow_new_chat() {
    holdNewChat = true;
    await click("New chat");
    await enter("fresh start");
    const sentEarly = sent();
    answerNewChat(true);
    await drain();
    return { sentEarly, sent: sent(), onScreen: onScreen() };
  },
  async failed_new_chat() {
    holdNewChat = true;
    await click("New chat");
    await enter("fresh start");
    answerNewChat(false);
    await drain();
    return { sent: sent(), box: box.value, sendDisabled: button("Send").disabled };
  },
};

console.log(JSON.stringify(await scenarios[process.argv[2]]()));
