// Home Chat: persona cards, a chat, and a "fridge" of saved facts beside it, with an inline Hard reset check.
// Layer: components. Imports only ../ui/dom.js. Talks to /api/chat on this same page origin.
// When Home Chat is off, the personas call fails and this panel says so in plain words.
import { el } from "../ui/dom.js";

// These mirror agl/core/home_chat.py. A test keeps the two in step, so change them together.
const MAX_FACTS = 30;
const FACTS_BUDGET = 2000;  // characters of facts that go out with one request
const MAX_FACT = 300;       // characters in one fact
const FACT_OVERHEAD = 3;    // the "- " and the line break in front of each fact

let refs = null;
let current = null;
let people = [];
let controller = null;
let busy = false;
let chatId = null;       // the chat on screen, sent with every message; null when the persona has no open chat yet
let loading = false;     // the chat on screen is not known yet: the persona's page, or a tab, is still on its way
let starting = false;    // New chat has been asked for and has not returned
let epoch = 0;           // moves when the chat on screen changes; an answer from before the move is dropped
const WAIT = "Wait for this reply to finish, or press Stop.";
let chats = [];           // this persona's chat list, as the server gives it (open and archived)
let showArchived = false; // the "Archived (n)" list is open
let answerer = null;      // the model that answered this persona last, so a change can be named
let switchSeen;           // the last switched model the page was shown (undefined until the first view)
let factCount = 0;        // notes on the fridge now, for the model line
const declined = new Set();  // facts answered No on this page, so they are not offered again

function token() {
  const meta = document.querySelector('meta[name="homeport-token"]');
  return meta ? meta.getAttribute("content") || "" : "";
}

// `signal` is only ever passed by send(): a reply can be stopped, but a saved note or a page load never shares that switch.
async function call(method, path, data, signal) {
  const res = await fetch(path, {
    method, cache: "no-store",
    headers: { "Content-Type": "application/json", "X-Homeport-Token": token() },
    body: data === undefined ? undefined : JSON.stringify(data),
    signal,
  });
  if (!res.ok) {
    let msg = "HTTP " + res.status;
    try { const body = await res.json(); if (body && typeof body.error === "string") msg = body.error; } catch { /* keep the status */ }
    const err = new Error(msg);
    err.status = res.status;  // refresh() tells "off" (404) from a passing failure with this
    throw err;
  }
  // A reply that is still being written comes back as the response itself, for readFrames().
  return (res.headers.get("Content-Type") || "").includes("ndjson") ? res : res.json();
}

function note(text) { if (refs) refs.note.textContent = text; }

// The server's "may forget" line, shown under the chat until the persona changes.
function showWindow(text) {
  refs.forgets.textContent = typeof text === "string" ? text : "";
  refs.forgets.hidden = !refs.forgets.textContent;
}

function personaName() {
  const person = people.find((p) => p.id === current);
  return person ? person.name : "";
}

function addLine(speaker, text) {
  const mine = speaker === "You";
  refs.log.querySelector(".chat-empty")?.remove();
  const row = el("div", "chat-row " + (mine ? "me" : "them"));
  row.append(el("span", "chat-who", mine ? "YOU" : (personaName() || "MODEL").toUpperCase()), el("p", "chat-line", text));
  refs.log.append(row);
  refs.log.scrollTop = refs.log.scrollHeight;
  return row;
}

function addThought(thought) {
  if (typeof thought !== "string" || !thought.trim()) return;
  const last = refs.log.lastElementChild;
  if (!last) return;
  const details = el("details", "chat-thought");
  details.append(el("summary", "", "Thinking (" + thought.length + " chars)"), el("pre", "chat-thought-text", thought));
  last.append(details);
  refs.log.scrollTop = refs.log.scrollHeight;
}

function setBusy(on) {
  busy = on;
  updateSend();
  refs.stop.disabled = !on;
  refs.thinking.hidden = !on;
  refs.thinking.textContent = (personaName() || "The persona").toUpperCase() + " IS THINKING";
}

// Send is off while a reply writes, and until the chat a message would land in is known.
function updateSend() { refs.send.disabled = busy || loading || starting; }

function setStarting(on) { starting = on; updateSend(); }

// Asks for a new chat and makes it the page's chat. False when it failed, or the persona changed meanwhile.
async function newChat() {
  const who = current;
  const seen = epoch;
  setStarting(true);
  try {
    const data = await call("POST", "/api/chat/personas/" + encodeURIComponent(who) + "/chats", { action: "new" });
    if (seen !== epoch) return false;
    epoch += 1;
    chatId = data.chat.id;
    setStarting(false);
    return true;
  } catch (err) {
    if (seen !== epoch) return false;
    setStarting(false);
    note(err && err.message ? err.message : "Could not start a new chat.");
    return false;
  }
}

// The persona cards: who you are talking to, and what it was told to be.
function renderCards() {
  const focused = refs.cards.contains(document.activeElement) ? document.activeElement.getAttribute("data-key") : null;
  refs.cards.textContent = "";
  for (const p of people) {
    const card = el("button", "chat-card");
    card.setAttribute("type", "button");
    card.setAttribute("aria-pressed", p.id === current ? "true" : "false");
    const text = el("span", "chat-card-text");
    const head = el("span", "chat-card-head", p.name);
    if (p.model) head.append(" ", el("span", "chat-mono", p.model));
    text.append(head, el("span", "chat-card-sub", p.system_prompt || "No instructions yet."));
    card.setAttribute("aria-label", p.name);  // the button's name is the persona alone; the rest is for eyes
    card.setAttribute("data-key", p.id);
    card.append(el("span", "chat-initial", (Array.from(String(p.name || "?"))[0] || "?").toUpperCase()), text);
    card.addEventListener("click", () => { if (p.id !== current) select(p.id); });  // the same card again changes nothing
    refs.cards.append(card);
  }
  const add = el("button", "chat-card chat-new", refs.create.hidden ? "New persona" : "Close");
  add.setAttribute("type", "button");
  add.setAttribute("data-key", "");
  add.addEventListener("click", () => { refs.create.hidden = !refs.create.hidden; renderCards(); });
  refs.cards.append(add);
  // The cards were rebuilt, so put the keyboard back on the same one (the New persona toggle has the empty key).
  if (focused !== null) {
    const again = Array.from(refs.cards.children).find((c) => c.getAttribute("data-key") === focused);
    if (again) again.focus();
  }
}

// The small line under a reply. Numbers in `strong` are drawn in ink; a missing one is left out.
function showStats(row, parts, live) {
  let line = row.querySelector(".chat-stats");
  if (!line) { line = el("span", "chat-stats"); row.append(line); }
  line.classList.toggle("writing", !!live);
  line.textContent = "";
  parts.filter(Boolean).forEach((part, index) => {
    if (index) line.append(" \u00b7 ");
    if (Array.isArray(part)) line.append(el("strong", "", String(part[0])), " " + part[1]);
    else line.append(part);
  });
}

const count = (value, unit) => value === null || value === undefined ? "" : [value, unit];
const seconds = (value, label) => value === null || value === undefined ? "" : label + value + " s";

// One JSON frame per line, handed to `onFrame` as each arrives.
async function readFrames(res, onFrame) {
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop();
    lines.filter(Boolean).forEach((line) => onFrame(JSON.parse(line)));
  }
}

// The ONE place that decides who "current" is. Pick, create, refresh and reset all come through here, so the
// log, the notes, the reset question, `busy` and `controller` can never disagree with `current`.
// It aborts nothing: a reply still on its way is only disowned (controller = null), and send() then drops it.
function select(id) {
  current = id;
  epoch += 1;
  chatId = null;
  starting = false;
  loading = !!id;
  chats = [];
  answerer = null;
  controller = null;
  setBusy(false);
  refs.confirm.hidden = true;
  refs.log.textContent = "";
  refs.notes.textContent = "";
  showWindow("");
  note("");
  renderCards();
  renderTabs();
  loadDetail();
}

// The facts list: sticky notes drawn as plain text (textContent), each with a Forget button, and a budget bar.
function renderFacts(facts) {
  factCount = facts.length;
  const forgetAt = refs.notes.contains(document.activeElement)
    ? Array.from(refs.notes.querySelectorAll(".chat-forget")).indexOf(document.activeElement) : -1;
  refs.notes.textContent = "";
  refs.count.textContent = facts.length + " of " + MAX_FACTS + " notes";
  if (!facts.length) {
    refs.notes.append(el("p", "muted", "Nothing on the fridge yet. Stick up a note and " + (personaName() || "the persona") + " will keep it in mind."));
  }
  facts.forEach((text, index) => {
    const sticky = el("div", "chat-sticky");
    sticky.append(el("span", "chat-fact", String(text)));
    const btn = el("button", "chat-forget", "Take down");
    btn.setAttribute("type", "button");
    btn.setAttribute("aria-label", "Take down: " + String(text));
    btn.addEventListener("click", () => forgetFact(index, String(text)));
    sticky.append(btn);
    refs.notes.append(sticky);
  });
  let used = 0;
  let sent = 0;
  for (let i = facts.length - 1; i >= 0; i--) {  // the newest facts that fit are the ones that go out
    const cost = String(facts[i]).length + FACT_OVERHEAD;
    if (used + cost > FACTS_BUDGET) break;
    used += cost;
    sent += 1;
  }
  if (forgetAt >= 0) {  // the Forget button that had the keyboard is gone: land on the next one, or the fact box
    const buttons = refs.notes.querySelectorAll(".chat-forget");
    (buttons[Math.min(forgetAt, buttons.length - 1)] || refs.fact).focus();
  }
  refs.meter.value = used;
  refs.fridgeBtn.textContent = refs.fridge.hidden ? "What I know about you (" + facts.length + ")" : "Close the fridge";
  refs.budget.textContent = "Room on the fridge: " + used + " of " + FACTS_BUDGET + " characters go out with each request."
    + (facts.length > sent ? " " + (facts.length - sent) + " oldest stay saved but are left out." : "");
}

// The fridge is a drawer beside the chat, shut by default. Its one button says what it will do next.
function setFridgeOpen(open) {
  refs.fridge.hidden = !open;
  refs.grid.classList.toggle("drawer-open", open);
  refs.fridgeBtn.setAttribute("aria-expanded", open ? "true" : "false");
  refs.fridgeBtn.textContent = open ? "Close the fridge" : "What I know about you (" + factCount + ")";
}

// One persona's saved page: its chat so far and its notes. Only the persona that is still selected draws.
async function loadDetail() {
  if (!current) { renderFacts([]); renderTabs(); return; }
  const seen = epoch;
  const mine = current;
  try {
    const data = await call("GET", "/api/chat/personas/" + encodeURIComponent(mine));
    if (seen !== epoch) return;
    chats = data.chats || [];
    // The chat already on screen stays, while it is still open; otherwise the server's newest open chat is shown.
    if (!(chatId !== null && chats.some((c) => c.id === chatId && !c.archived))) chatId = data.chat_id ?? null;
    if (chatId !== (data.chat_id ?? null)) {
      data.history = (await call("GET", "/api/chat/personas/" + encodeURIComponent(mine) + "/chats/" + chatId)).history || [];
      if (seen !== epoch) return;
    }
    answerer = data.answering ? data.answering.model : null;
    refs.log.textContent = "";
    for (const row of data.history || []) addLine(row.role === "user" ? "You" : "Model", String(row.content));
    if (!(data.history || []).length) refs.log.append(el("p", "muted chat-empty", "What are you working on?"));
    renderFacts(data.facts || []);
    showWindow(data.notice);
    renderTabs();
  } catch (err) { if (seen === epoch) note(err && err.message ? err.message : "Could not load that persona."); }
  if (seen === epoch) { loading = false; updateSend(); }
}

// The chat tabs: one per open chat (its Archive button named for it), then "Archived (n)" for the ones put away.
function renderTabs() {
  const focusKey = refs.tabs.contains(document.activeElement) ? document.activeElement.getAttribute("data-key") : null;
  refs.tabs.textContent = "";
  for (const chat of chats.filter((c) => !c.archived)) {
    const tab = el("div", "chat-tab");
    const title = el("button", "chat-tab-title", chat.title || "New chat");
    title.setAttribute("type", "button");
    title.setAttribute("aria-pressed", chat.id === chatId ? "true" : "false");
    title.setAttribute("data-key", "open:" + chat.id);
    title.addEventListener("click", () => openChat(chat.id));
    const put = el("button", "chat-archive", "Archive");
    put.setAttribute("type", "button");
    put.setAttribute("aria-label", "Archive: " + chat.title);
    put.setAttribute("data-key", "put:" + chat.id);
    put.addEventListener("click", () => setArchived(chat.id, true));
    tab.append(title, put);
    refs.tabs.append(tab);
  }
  const archived = chats.filter((c) => c.archived);
  const toggle = el("button", "chat-archived-toggle", "Archived (" + archived.length + ")");
  toggle.setAttribute("type", "button");
  toggle.setAttribute("aria-expanded", showArchived ? "true" : "false");
  toggle.setAttribute("data-key", "toggle");
  toggle.addEventListener("click", () => { showArchived = !showArchived; renderTabs(); });
  refs.tabs.append(toggle);
  if (showArchived) {
    const list = el("div", "chat-archived");
    if (!archived.length) list.append(el("p", "muted", "No archived chats. Archive one with the Archive button beside its name."));
    for (const chat of archived) {
      const row = el("div", "chat-archived-row");
      const back = el("button", "act", "Bring back");
      back.setAttribute("type", "button");
      back.setAttribute("aria-label", "Bring back: " + chat.title);
      back.setAttribute("data-key", "back:" + chat.id);
      back.addEventListener("click", () => setArchived(chat.id, false));
      row.append(el("span", "chat-archived-title", chat.title || "New chat"), back);
      list.append(row);
    }
    refs.tabs.append(list);
  }
  if (focusKey !== null) {  // the control that had the keyboard may be gone: land on the same key, or on New chat
    const again = Array.from(refs.tabs.querySelectorAll("[data-key]")).find((b) => b.getAttribute("data-key") === focusKey);
    (again || refs.newBtn).focus();
  }
}

// The tab list again, without redrawing the chat: titles can change after a reply.
async function loadTabs(who) {
  const seen = epoch;
  try {
    const data = await call("GET", "/api/chat/personas/" + encodeURIComponent(who));
    // Dropped when another persona is on screen, or the list was asked for before the chat moved.
    if (who === current && seen === epoch) { chats = data.chats || []; renderTabs(); }
  } catch { /* the tabs keep what they had */ }
}

// A tab was picked: read that chat (its history only) and show it. Nothing changes while a reply is on its way.
async function openChat(cid) {
  if (!current || busy || loading || starting) return;
  if (cid === chatId) return;
  const who = current;
  const seen = ++epoch;
  loading = true;  // until it is here, a message would land in the chat being left
  updateSend();
  try {
    const data = await call("GET", "/api/chat/personas/" + encodeURIComponent(who) + "/chats/" + cid);
    if (seen !== epoch) return;
    chatId = cid;
    refs.log.textContent = "";
    for (const row of data.history || []) addLine(row.role === "user" ? "You" : "Model", String(row.content));
    if (!(data.history || []).length) refs.log.append(el("p", "muted chat-empty", "What are you working on?"));
    renderTabs();
  } catch (err) { if (seen === epoch) note(err && err.message ? err.message : "Could not open that chat."); }
  if (seen === epoch) { loading = false; updateSend(); }
}

// Archive puts a chat away and deletes nothing; Bring back opens it again.
async function setArchived(cid, archive) {
  if (!current || busy || loading || starting) return;
  const who = current;
  const seen = ++epoch;
  loading = true;  // the chat on screen may be about to change
  updateSend();
  try {
    await call("POST", "/api/chat/personas/" + encodeURIComponent(who) + "/chats/" + cid, { action: archive ? "archive" : "restore" });
    if (seen !== epoch) return;
    if (archive && cid === chatId) chatId = null;  // the newest open chat is shown next
    if (!archive) chatId = cid;                    // a restored chat opens
    await loadDetail();  // turns Send back on
  } catch (err) {
    if (seen !== epoch) return;
    loading = false;
    updateSend();
    note(err && err.message ? err.message : "Could not change that chat.");
  }
}

/// What is on screen now, for the switch panel.
export function carried() {
  return { messages: refs ? refs.log.querySelectorAll(".chat-row").length : 0, notes: factCount };
}

// When the model that answers changes, the chat says which model it is and what it was given.
// `carried` is the reply's own count; a switch has none, so the counts come from the page.
function modelLine(model, carried, anchor) {
  const messages = carried ? carried.messages : refs.log.querySelectorAll(".chat-row").length;
  const notes = carried ? carried.notes : factCount;
  const line = el("p", "chat-switch");
  line.setAttribute("role", "status");
  line.append("Now using ", el("strong", "", String(model)), ". It has this chat (" + messages + " messages) and your " + notes + " fridge notes.");
  if (anchor) anchor.before(line); else refs.log.append(line);
  answerer = model;
  refs.log.scrollTop = refs.log.scrollHeight;
}

// "Remember this?" under a finished reply: the exact words that would be saved. Only Yes saves them.
function offerFact(row, text) {
  if (typeof text !== "string" || !text || declined.has(text)) return;
  const who = current;
  const box = el("div", "chat-offer");
  box.setAttribute("role", "group");
  box.setAttribute("aria-label", "Remember this?");
  const head = el("div", "chat-offer-head");
  head.append(el("strong", "", "Remember this?"), el("span", "chat-mono", text.length + " of " + MAX_FACT + " characters"));
  const yes = el("button", "act yes", "Yes"); yes.setAttribute("type", "button");
  const no = el("button", "act", "No"); no.setAttribute("type", "button");
  const said = el("span", "chat-mono", "Saved only if you say Yes.");
  said.setAttribute("role", "status");
  const buttons = el("div", "chat-offer-btns");
  buttons.append(yes, no, said);
  box.append(head, el("p", "chat-offer-text", text), buttons);
  no.addEventListener("click", () => { declined.add(text); box.remove(); refs.msg.focus(); });
  yes.addEventListener("click", async () => {
    yes.disabled = true;
    try {
      const facts = await saveFact(who, text);
      if (who !== current) return;
      renderFacts(facts);
      const done = el("span", "chat-offer-done", "Saved. It is on the fridge now.");
      done.setAttribute("role", "status");
      box.replaceWith(done);
      refs.msg.focus();
    } catch (err) { yes.disabled = false; said.textContent = err && err.message ? err.message : "Could not save that fact."; }
  });
  row.append(box);
}

async function saveFact(who, text) {
  const data = await call("POST", "/api/chat/personas/" + encodeURIComponent(who), { action: "remember", fact: text });
  return data.facts || [];
}

async function rememberFact() {
  const text = refs.fact.value;
  if (!current) { note("Pick or create a persona first."); return; }
  const who = current;
  try {
    const facts = await saveFact(who, text);
    if (who !== current) { note("Saved. Switch back to that persona to see its list."); return; }
    refs.fact.value = "";
    renderFacts(facts);
    note("Saved. The persona will keep that in mind.");
  } catch (err) { note(err && err.message ? err.message : "Could not save that fact."); }
}

// Forget sends the fact's text along with its place in the list, so a stale list (another tab, a quick
// persona switch) is refused by the server instead of removing a different fact.
async function forgetFact(index, text) {
  if (!current) return;
  const who = current;
  try {
    const data = await call("POST", "/api/chat/personas/" + encodeURIComponent(who),
      { action: "forget", index, fact: text });
    if (who !== current) return;
    renderFacts(data.facts || []);
    note("Forgotten.");
  } catch (err) {
    note(err && err.message ? err.message : "Could not forget that fact.");
    loadDetail();  // the list may be out of date; show what is really saved
  }
}

// Home Chat is off: the form would only fail, so every input is disabled and the panel
// collapses to the one useful thing, the exact restart that turns Home Chat on.
function showChatOff() {
  note("Home Chat is off. Run python homeport.py stop, then python homeport.py --home-chat. Or set AGL_HOME_CHAT=1 in .env, run the stop command, then .\\run.bat.");
  refs.msg.disabled = true;
  refs.send.disabled = true;
  refs.fact.disabled = true;
  if (refs.remember) refs.remember.disabled = true;
  refs.name.disabled = true;
  refs.sys.disabled = true;
  refs.model.disabled = true;
  if (refs.createBtn) refs.createBtn.disabled = true;
  if (refs.newBtn) refs.newBtn.disabled = true;
  refs.create.hidden = true;
  refs.cards.textContent = "";
  refs.tabs.textContent = "";
  // The note above is in the fridge drawer, which starts closed, so say it in the chat too.
  refs.log.textContent = "";
  refs.log.append(el("p", "chat-switch chat-off", refs.note.textContent));
}

// The fridge drawer starts closed, so a passing failure is said in the chat too,
// below whatever conversation is already there.
function sayUnreached(text) {
  note(text);
  refs.log.querySelector(".chat-unreached")?.remove();
  const line = el("p", "chat-switch chat-unreached", text);
  line.setAttribute("role", "status");
  refs.log.append(line);
  refs.log.scrollTop = refs.log.scrollHeight;
}

async function refresh() {
  try {
    const data = await call("GET", "/api/chat/personas");
    refs.log.querySelector(".chat-unreached")?.remove();
    people = data.personas || [];
    if (people.some((p) => p.id === current)) renderCards();
    else select(people.length ? people[0].id : null);  // the persona is gone, or none was picked yet
    if (!people.length) note("No personas yet. Create one with New persona.");
  } catch (err) {
    // 404 is Home Chat saying it is off (the endpoint itself is gone). Anything else,
    // a restart blip or a 500, is a passing failure: say so and leave the panel usable.
    if (err && err.status === 404) showChatOff();
    else sayUnreached("Home Chat could not be reached just now. It may still be on; try again in a moment.");
  }
}

async function create() {
  try {
    const data = await call("POST", "/api/chat/personas", {
      name: refs.name.value, system_prompt: refs.sys.value, model: refs.model.value,
    });
    refs.name.value = ""; refs.sys.value = ""; refs.model.value = "";
    refs.create.hidden = true;
    await refresh();  // refresh first, so it cannot move the pick away from the new persona afterwards
    select(data.persona.id);
    note("Persona created: " + data.persona.name);
  } catch (err) {
    const why = err && err.message ? err.message : "Could not create that persona. Give it a name and try again.";
    note(why === "chat storage failed"
      ? why + ". Homeport can't save to its data folder; the Homeport window or start log says why."
      : why);
  }
}

async function send() {
  if (loading || starting) return;  // the text stays in the box
  if (!refs.msg.value.trim() || !current) { note("Pick or create a persona first."); return; }
  if (busy) return;
  if (chatId === null && !(await newChat())) return;
  const text = refs.msg.value.trim();
  if (!text || busy) return;
  addLine("You", text);
  refs.msg.value = "";
  const mine = new AbortController();
  controller = mine;
  setBusy(true);
  const who = current;
  const before = answerer;
  // The reader may switch persona, or reset this one, while it writes: select() disowns the reply then.
  const ours = () => who === current && controller === mine;
  let row = null, tokens = 0, finished = false;
  const bubble = () => {
    if (!row) { row = addLine("Model", ""); row.classList.add("writing"); showStats(row, ["writing"], true); }
    return row;
  };
  const onFrame = (data) => {
    if (!ours()) { mine.abort(); return; }  // nobody is reading: stop the model too
    if (data.type === "delta") { refs.thinking.hidden = true; bubble().querySelector(".chat-line").textContent += data.text; }
    else if (data.type === "stats") {
      tokens = data.tokens;
      if (row) showStats(row, ["writing", count(data.tokens, "tokens"), count(data.tok_s, "tok/s")], true);
    } else if (data.type === "done") {
      finished = true;
      if (data.chat_id) chatId = data.chat_id;
      // A switch made while this was writing has already named the new model; this reply's model is the old one.
      if (data.answering && answerer === before) {
        if (before !== null && data.answering.model !== before) modelLine(data.answering.model, data.carried, bubble());
        answerer = data.answering.model;
      }
      showStats(bubble(), [count(data.tokens, "tokens"), count(data.tok_s, "tok/s"),
        seconds(data.total_s, ""), seconds(data.ttft_s, "first token "), seconds(data.first_word_s, "first word ")]);
      addThought(data.thinking || "");
      offerFact(row, data.remember);
      showWindow(data.notice);
    } else if (data.type === "error") { finished = true; note(data.error); }
    refs.log.scrollTop = refs.log.scrollHeight;
  };
  try {
    const res = await call("POST", "/api/chat/stream", { persona_id: who, chat_id: chatId, message: text }, mine.signal);
    bubble();
    await readFrames(res, onFrame);
    loadTabs(who);
    if (!finished && ours()) note("The answer was cut off. Check the model is running.");
  } catch (err) {
    if (err && err.name === "AbortError") { if (ours()) showStats(bubble(), ["stopped", count(tokens, "tokens")]); }
    else if (controller === mine) note(err && err.message ? err.message : "No answer came back. Check the model is running.");
  }
  if (row) {
    row.classList.remove("writing");
    const line = row.querySelector(".chat-stats.writing");
    if (line) line.remove();  // cut off or failed: nothing is being written any more
  }
  if (controller === mine) { controller = null; setBusy(false); }
  if (!busy && refs.note.textContent === WAIT) note("");
}

// Hard reset asks first, right on the page: the question names the persona, and nothing is deleted until Yes.
function askReset() {
  if (!current) { note("Pick a persona first."); return; }
  refs.confirmText.textContent = "";
  refs.confirmText.append(el("strong", "", "Hard reset for " + personaName() + "? "),
    "This deletes its chat history and fridge notes. It cannot be undone.");
  refs.yes.textContent = "Yes, reset " + personaName();
  refs.confirm.hidden = false;
  refs.keep.focus();  // the safe answer gets the keyboard
}

async function hardReset() {
  if (!current) { note("Pick a persona first."); return; }
  const who = current;
  const name = personaName();
  refs.confirm.hidden = true;
  refs.reset.focus();
  try {
    await call("POST", "/api/chat/reset", { persona_id: who, confirm: true });
    if (who !== current) return;  // the reader moved on; that persona's page is not ours to redraw
    select(who);  // clears the page, disowns any reply still on its way, loads the now-empty detail
    note("Hard reset done. " + name + " starts empty now.");
  } catch { if (who === current) note("Hard reset did not run."); }
}

function field(cls, placeholder, label) {
  const input = el("input", cls);
  input.setAttribute("placeholder", placeholder);
  input.setAttribute("aria-label", label || placeholder);
  return input;
}

function onEnter(input, run) {
  // isComposing: an Enter that only confirms an IME candidate (Japanese, Chinese, Korean) must not send.
  input.addEventListener("keydown", (ev) => { if (ev.key === "Enter" && !ev.isComposing) run(); });
}

export function mount(root) {
  root.textContent = "";
  root.classList.add("home-chat");
  const title = el("h2", "", "Home Chat");
  const cards = el("div", "chat-cards");

  const name = field("chat-name", "New persona name");
  const sys = field("chat-sys", "Instructions for this persona");
  const model = field("chat-model", "Preferred model (optional)");
  const createBtn = el("button", "act", "Create persona"); createBtn.setAttribute("type", "button");
  createBtn.addEventListener("click", create);
  const createBox = el("div", "chat-create");
  createBox.hidden = true;
  createBox.append(name, sys, model, createBtn);

  const log = el("div", "chat-log");
  log.setAttribute("role", "log");
  log.setAttribute("aria-live", "polite");
  const thinking = el("p", "chat-thinking");
  thinking.hidden = true;
  const forgets = el("p", "muted chat-forgets");
  forgets.setAttribute("role", "status");
  forgets.hidden = true;

  const resetBtn = el("button", "act chat-danger-ghost", "Hard reset"); resetBtn.setAttribute("type", "button");
  const confirmText = el("span", "chat-confirm-text");
  const yesBtn = el("button", "act chat-danger"); yesBtn.setAttribute("type", "button");
  yesBtn.addEventListener("click", hardReset);
  const keepBtn = el("button", "act", "Keep it"); keepBtn.setAttribute("type", "button");
  const confirmBox = el("div", "chat-confirm");
  confirmBox.setAttribute("role", "alert");
  confirmBox.hidden = true;
  keepBtn.addEventListener("click", () => { confirmBox.hidden = true; resetBtn.focus(); });
  confirmBox.append(confirmText, yesBtn, keepBtn);

  const msg = field("chat-msg", "Type a message", "Message");
  onEnter(msg, send);
  const sendBtn = el("button", "act", "Send"); sendBtn.setAttribute("type", "button");
  sendBtn.addEventListener("click", send);
  const stopBtn = el("button", "act", "Stop"); stopBtn.setAttribute("type", "button");
  stopBtn.disabled = true;
  stopBtn.addEventListener("click", () => { if (controller) controller.abort(); });
  const newBtn = el("button", "act", "New chat"); newBtn.setAttribute("type", "button");
  newBtn.addEventListener("click", async () => {
    if (!current || loading || starting) return;
    if (busy) { note(WAIT); return; }
    if (!(await newChat())) return;
    log.textContent = "";
    log.append(el("p", "muted chat-empty", "What are you working on?"));
    showWindow("");
    note("");
    loadTabs(current);  // the new chat gets its tab
  });
  const tabs = el("div", "chat-tabs");
  const tabbar = el("div", "chat-tabbar");
  tabbar.append(newBtn, tabs);
  resetBtn.addEventListener("click", askReset);
  const compose = el("div", "chat-compose");
  const sendRow = el("div", "chat-send");
  sendRow.append(msg, sendBtn, stopBtn);
  const moreRow = el("div", "chat-more");
  moreRow.append(resetBtn);
  compose.append(sendRow, moreRow);
  const main = el("section", "chat-main");
  main.setAttribute("aria-label", "Conversation");
  main.append(tabbar, log, thinking, forgets, confirmBox, compose);

  const count = el("span", "muted");
  const fridgeHead = el("div", "chat-fridge-head");
  fridgeHead.append(el("span", "chat-mono", "THE FRIDGE"), count);
  const notes = el("div", "chat-notes");
  const fact = field("chat-fact-input", "A note about you");
  fact.setAttribute("aria-label", "New note");
  onEnter(fact, rememberFact);
  const rememberBtn = el("button", "act", "Remember this"); rememberBtn.setAttribute("type", "button");
  rememberBtn.addEventListener("click", rememberFact);
  const factRow = el("div", "chat-fact-row");
  factRow.append(fact, rememberBtn);
  const meter = el("progress", "chat-meter");
  meter.max = FACTS_BUDGET;
  meter.value = 0;
  meter.setAttribute("aria-label", "Room on the fridge");
  const budget = el("p", "muted chat-budget");
  const noteP = el("p", "muted chat-status");
  noteP.setAttribute("role", "status");
  const fridge = el("aside", "chat-fridge");
  fridge.setAttribute("aria-label", "The fridge");
  fridge.append(fridgeHead, notes, factRow, meter, budget, noteP);
  fridge.hidden = true;

  const fridgeBtn = el("button", "act chat-fridge-btn", "What I know about you (0)");
  fridgeBtn.setAttribute("type", "button");
  fridgeBtn.setAttribute("aria-expanded", "false");
  fridgeBtn.addEventListener("click", () => setFridgeOpen(refs.fridge.hidden));
  tabbar.append(fridgeBtn);

  const grid = el("div", "chat-grid");
  grid.append(main, fridge);
  root.append(title, cards, createBox, grid);
  refs = { cards, tabs, newBtn, create: createBox, name, sys, model, log, thinking, forgets, confirm: confirmBox, confirmText, yes: yesBtn, keep: keepBtn, reset: resetBtn,
    msg, send: sendBtn, stop: stopBtn, fact, remember: rememberBtn, createBtn, notes, count, meter, budget, note: noteP, fridge, fridgeBtn, grid };
  refresh();
}

// The page's view. A switch of model is shown in the open chat once, when it happens; the first view only sets the baseline.
export function update(view) {
  const shown = view && view.screens && view.screens.chat ? view.screens.chat.switched_model : null;
  const model = shown && typeof shown.value === "string" ? shown.value : "";
  if (switchSeen === undefined) { switchSeen = model; return; }
  if (model === switchSeen) return;
  switchSeen = model;
  if (!model || !refs || !current || chatId === null) return;
  modelLine(model, null, null);
}
