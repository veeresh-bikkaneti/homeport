// Posting a command and showing the engine's answer. The page never builds a command or a sentence:
// the words come back from the engine and go in with textContent.
import { el } from "./dom.js";

const SHOW_MS = 6000;
let box = null;
let timer = 0;

function toastBox() {
  if (!box) {
    box = el("div", "toast");
    box.setAttribute("role", "status");
    box.setAttribute("aria-live", "polite");
    box.hidden = true;
    document.body.append(box);
  }
  return box;
}

// Show the engine's answer for a few seconds.
export function say(message) {
  const toast = toastBox();
  toast.textContent = message;
  toast.hidden = !message;
  window.clearTimeout(timer);
  timer = window.setTimeout(() => {
    toast.hidden = true;
  }, SHOW_MS);
}

// Show the engine's question with Yes and Cancel, and its raw line (if any) under it. Yes sends the same line
// again with confirm: true.
export function ask(question, onYes, raw, alt) {
  const toast = toastBox();
  window.clearTimeout(timer);
  toast.textContent = "";
  const yes = el("button", "yes", "Yes");
  const no = el("button", "no", "Cancel");
  for (const btn of [yes, no]) btn.setAttribute("type", "button");
  yes.addEventListener("click", () => {
    toast.hidden = true;
    onYes();
  });
  no.addEventListener("click", () => {
    toast.hidden = true;
  });
  toast.append(el("span", "toast-q", question), yes);
  if (alt) {
    const other = el("button", "yes", alt.label);
    other.setAttribute("type", "button");
    other.addEventListener("click", () => {
      toast.hidden = true;
      alt.pick();
    });
    toast.append(other);
  }
  toast.append(no);
  if (raw) toast.append(el("span", "toast-raw", raw));
  toast.hidden = false;
  yes.focus();
}

// Every POST from the page goes through here. The token goes only in a header; the browser adds the Origin itself.
async function postJson(url, token, body) {
  const res = await fetch(url, {
    method: "POST",
    cache: "no-store",
    headers: { "Content-Type": "application/json", "X-Homeport-Token": token },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error("HTTP " + res.status);
  return res.json();
}

// One command to the engine.
export function post(token, line, confirm) {
  return postJson("/api/run", token, { line, confirm });
}

// Turn keeping of agent requests on or off.
export function postRecord(token, agents) {
  return postJson("/api/exact", token, { agents });
}
