// Runs the real home-chat.js against a pretend page and a pretend server, so a test can decide who answers first.
// Usage: node home_chat_page.mjs <scenario>. Prints one JSON object of what happened.

class Node {
  constructor(tag) {
    this.tag = tag; this.kids = []; this.parent = null; this.attrs = {}; this.on = {};
    this.className = ""; this.value = ""; this.style = {}; this.hidden = false; this.disabled = false;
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

const scenario = process.argv[2];
const chats = scenario === "no_open_chat" ? [] : [{ id: 1, title: "Old", archived: false }];
if (scenario === "slow_tab" || scenario === "slow_archive") chats.push({ id: 2, title: "Other", archived: false });
let holdTab = false;
let answerTab = null;
const streams = [];     // one per message that left the page: its body, and the handles to answer it
let made = 0;           // how many times the page asked for a new chat
let holdNewChat = false;
let answerNewChat = null;
let holdDetail = false;
let answerDetail = null;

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

const detail = () => {
  const open = chats.filter((c) => !c.archived).at(-1);
  return json({ persona: { id: "p" }, chat_id: open ? open.id : null, chats: chats.map((c) => ({ ...c })),
    history: history(open && open.id), facts: ["tea"], answering: { model: "a:7b" } });
};
const history = (id) => (id === 1 ? [{ role: "user", content: "old history" }] : []);

globalThis.fetch = async (path, options) => {
  const body = options.body ? JSON.parse(options.body) : null;
  if (path === "/api/chat/stream") return stream(body, options.signal);
  const people = [{ id: "p", name: "Pat" }];
  if (scenario === "switch_persona") people.push({ id: "q", name: "Quinn" });
  if (path === "/api/chat/personas") return json({ personas: people });
  if (path === "/api/chat/personas/q") {
    return json({ persona: { id: "q" }, chat_id: 5, chats: [{ id: 5, title: "Quinn's chat", archived: false }], history: [], facts: [] });
  }
  const one = path.match(/^\/api\/chat\/personas\/p\/chats\/(\d+)$/);
  if (one) {
    const id = Number(one[1]);
    if (body) {
      chats.find((c) => c.id === id).archived = body.action === "archive";
      return json({ ok: true });
    }
    const now = json({ history: history(id) });
    if (!holdTab) return now;
    holdTab = false;
    return new Promise((resolve) => { answerTab = () => resolve(now); });
  }
  if (path === "/api/chat/personas/p/chats") {
    made += 1;
    const make = () => {
      const chat = { id: chats.length ? chats.at(-1).id + 1 : 7, title: "New chat", archived: false };
      chats.push(chat);
      return json({ chat }, 201);
    };
    if (!holdNewChat) return make();
    return new Promise((resolve) => { answerNewChat = (ok) => resolve(ok ? make() : json({ error: "chat storage failed" }, 500)); });
  }
  if (path === "/api/chat/personas/p") {
    if (body) return json({ error: "that fact moved" }, 400);  // Forget is refused, so the page reads the persona again
    const now = detail();     // what the server saw when it was asked, however late the answer lands
    if (!holdDetail) return now;
    holdDetail = false;       // only the read a scenario is watching is held; later ones answer at once
    return new Promise((resolve) => { answerDetail = () => resolve(now); });
  }
  throw new Error("unexpected request " + path);
};

const { mount, update } = await import("./components/home-chat.js");
const root = new Node("div");
if (scenario === "first_load") holdDetail = true;
mount(root);
await drain();

const button = (label) => root.all().find((n) => n.tag === "button" && n.textContent === label);
const box = root.querySelector(".chat-msg");
const click = async (label) => { button(label).on.click(); await drain(); };
const enter = async (text) => { box.value = text; box.on.keydown({ key: "Enter" }); await drain(); };
const sent = () => streams.map((s) => ({ message: s.body.message, chat_id: s.body.chat_id }));
const onScreen = () => root.querySelectorAll(".chat-line").map((n) => n.textContent);
const status = () => root.querySelector(".chat-status").textContent;
const sendOff = () => button("Send").disabled;
const finish = async (s) => { s.frame({ type: "done" }); s.end(); await drain(); };

const switched = async (model) => {
  update({ screens: { chat: { switched_model: model ? { value: model } : { not_reported: "none" } } } });
  await drain();
};
const switchLines = () => root.querySelectorAll(".chat-switch").map((n) => n.textContent);
const answer = async (s, model) => { s.frame({ type: "done", chat_id: 1, answering: { model } }); s.end(); await drain(); };
const tabTitles = () => root.querySelectorAll(".chat-tab-title").map((n) => n.textContent);
const labelled = async (label) => { root.all().find((n) => n.attrs["aria-label"] === label).on.click(); await drain(); };

const scenarios = {
  async switch_persona() {
    await enter("first");
    await labelled("Quinn");
    await finish(streams[0]);  // Pat's reply ends while Quinn is on screen
    return { tabs: tabTitles() };
  },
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
  async new_chat_tab() {
    await click("New chat");
    return { tabs: tabTitles(), screen: root.querySelector(".chat-log").textContent };
  },
  async slow_tab() {
    holdTab = true;
    await click("Old");
    const off = sendOff();
    await enter("for the old tab");
    await click("New chat");
    const early = { off, sentEarly: sent(), asked: made };
    answerTab();
    await drain();
    await enter(box.value);
    return { ...early, sent: sent() };
  },
  async slow_archive() {
    holdDetail = true;
    await labelled("Archive: Other");
    const off = sendOff();
    await enter("after archiving");
    const early = { off, sentEarly: sent(), asked: made };
    answerDetail();
    await drain();
    await enter(box.value);
    return { ...early, sent: sent() };
  },
  async during_reply() {
    await enter("old question");
    await click("New chat");
    const seen = { note: status(), madeDuringReply: made };
    await finish(streams[0]);
    seen.noteAfter = status();
    await click("New chat");
    await enter("fresh start");
    return { ...seen, sent: sent() };
  },
  async slow_new_chat() {
    holdNewChat = true;
    await click("New chat");
    const off = sendOff();
    await enter("fresh start");
    await click("New chat");
    const early = { off, sentEarly: sent(), box: box.value, asked: made };
    answerNewChat(true);
    await drain();
    const offAfter = sendOff();
    await enter(box.value);
    return { ...early, offAfter, sent: sent() };
  },
  async failed_new_chat() {
    holdNewChat = true;
    await click("New chat");
    await enter("fresh start");
    answerNewChat(false);
    await drain();
    return { sent: sent(), box: box.value, sendOff: sendOff(), note: status() };
  },
  async stale_reload() {
    holdDetail = true;
    await click("Take down");  // refused, so a reload is now on its way with the old chat in it
    await click("New chat");
    answerDetail();
    await drain();
    await enter("fresh start");
    return { sent: sent(), onScreen: onScreen() };
  },
  async first_load() {
    const off = sendOff();
    await enter("too soon");
    const early = { off, sentEarly: sent(), asked: made };
    answerDetail();
    await drain();
    await enter(box.value);
    return { ...early, sent: sent() };
  },
  async no_open_chat() {
    await enter("hello");
    return { sent: sent(), asked: made };
  },
};

console.log(JSON.stringify(await scenarios[scenario]()));
