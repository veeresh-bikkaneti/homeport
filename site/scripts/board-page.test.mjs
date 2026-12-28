// The board's backlog, summary, filters and left-out note. Run: node --test site/scripts
import { test } from "node:test";
import assert from "node:assert/strict";
import { client } from "./board-github.mjs";
import { factsHtml } from "./board-tech.mjs";
import { boardHtml, backlogHtml, titleHtml, storyCard } from "./board-view.mjs";
import { readFilters, writeFilters, matches } from "./board-filter.mjs";
import { goalChannels } from "./board-charts.mjs";

const API = "https://api.github.com/repos/o/r/issues/";
const issue = (number, labels, over = {}) => ({ number, title: `T${number}`, state: "open", url: API + number, html_url: `https://github.com/o/r/issues/${number}`, labels, assignees: [], created_at: "2026-12-01T00:00:00Z", closed_at: null, parent_issue_url: null, milestone: null, ...over });
const load = (issues) => client({ repo: "o/r", fetch: async (u) => ({ ok: true, status: 200, headers: { get: () => null }, json: async () => (u.includes("/events") ? [] : issues) }) }).load();
const closed = { state: "closed", closed_at: "2026-12-20T00:00:00Z" };

test("a fixed bug moves to Closed instead of vanishing", async () => {
  const data = await load([issue(1, ["bug"], closed)]);
  assert.match(boardHtml(data), /id="story-1" data-col="Closed"/);
});

// Spec, Board tab: "An open issue with no lane gets a 'Needs a lane' tag instead of being left off."
test("an open issue the board cannot place gets a card tagged Needs a lane, and a placed task does not", async () => {
  const data = await load([issue(1, ["story"]), issue(2, ["task"], { parent_issue_url: API + 1 }), issue(3, ["enhancement"]), issue(4, ["task"]), issue(5, ["enhancement"], closed)]);
  assert.deepEqual(data.leftOut.map((i) => i.number), [3, 4]);
  const html = boardHtml(data);
  assert.match(html, /id="story-3" data-col="New"[\s\S]*?Needs a lane/);
  assert.match(html, /id="story-5" data-col="Closed"/);
  assert.doesNotMatch(html, /id="story-[24]"/);
});

test("backticks in a title become code, and markup stays text", () => {
  assert.equal(titleHtml("Try `a<b>` now"), "Try <code>a&lt;b&gt;</code> now");
  assert.equal(titleHtml("`<img src=x>`"), "<code>&lt;img src=x&gt;</code>");
});

test("the backlog lists Ready work first, and the board counts match", async () => {
  const data = await load([issue(1, ["story"]), issue(2, ["story", "ready", "goal: G6", "size: S"]), issue(3, ["bug"], closed)]);
  const html = backlogHtml(data);
  assert.ok(html.indexOf("#2<") < html.indexOf("#1<"));
  assert.equal(html.match(/<tr data-item/g).length, 2);
  assert.match(factsHtml(data), /2 New, 0 Active, 0 Resolved, 1 Closed/);
});

test("a long Closed column shows the newest five and folds the rest", () => {
  const stories = Array.from({ length: 8 }, (_, i) => issue(i + 1, ["story", "lane: Docs"], { state: "closed", closed_at: `2026-12-0${i + 1}T00:00:00Z` }));
  const html = boardHtml({ stories, tasks: [], tests: [] });
  assert.match(html, /Show all 8/);
  assert.ok(html.indexOf("story-8") < html.indexOf("story-4"));
  assert.ok(html.indexOf("Show all 8") < html.indexOf("story-3"));
});

test("a story about to close is good news, not a warning", () => {
  const html = storyCard(issue(1, ["story"]), [issue(2, ["task"], closed)]);
  assert.match(html, /class="good">every task is done/);
});

test("filters read from and write to the address, and must all match", () => {
  const f = readFilters("?type=Bug&q=menu%20font&x=1");
  assert.deepEqual(f, { q: "menu font", goal: "", lane: "", type: "Bug" });
  assert.equal(writeFilters("?type=Bug&x=1", { q: "", goal: "G6", lane: "", type: "" }), "?x=1&goal=G6");
  const item = { type: "Bug", lane: "Quality", goal: "", text: "#12 Font in the Menu" };
  assert.equal(matches(item, f), true);
  assert.equal(matches({ ...item, type: "Story" }, f), false);
  assert.equal(matches({ ...item, text: "Font" }, f), false);
});

test("a Delivered goal stays docked when a follow-up is filed on it", () => {
  const goals = [{ id: "G1", name: "Done thing", when: "Delivered", note: "n", hue: 1 }];
  const cards = [{ id: "D-01", goal: "G1", status: "Done" }, { id: "#9", goal: "G1", status: "Backlog" }];
  const html = goalChannels({ goals, cards, statuses: ["Backlog", "Done"], inline: (s) => s });
  assert.match(html, /data-state="docked"/);
  assert.match(html, /1 follow-up open/);
});
