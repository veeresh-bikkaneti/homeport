// The Product view and the view switch. Run: node --test site/scripts
import { test } from "node:test";
import assert from "node:assert/strict";
import { parseGoals, slicesOf, meterHtml, donutHtml, productHtml, releaseKind } from "./board-product.mjs";
import { pullsHtml } from "./board-tech.mjs";
import { readRoute, writeRoute, isRoute } from "./board-route.mjs";

const goals = parseGoals("- G1: Safe | Delivered | Refuses\n- G6: Proof <b> | Now | Run it\n- G7: Worth | Next | Measure\n");
const issue = (number, labels, state = "open", over = {}) => ({ number, title: `T${number}`, state, state_reason: null, labels, html_url: `u/${number}`, closed_at: state === "closed" ? "2026-12-20T00:00:00Z" : null, ...over });
const all = [...Array.from({ length: 8 }, (_, i) => issue(i + 1, ["story"], "closed")), issue(9, ["story", "goal: G6"]), issue(10, ["enhancement"], "open", { title: "<img src=x>" })];
const data = { goals, all, stories: [], tasks: [], tests: [], releases: [], pulls: [] };

test("the slices add up to every counted ticket", () => {
  assert.deepEqual(slicesOf(data).map((s) => s.n), [8, 1, 0, 0, 1]);
});

test("the meter says done, left and that tickets are not features", () => {
  assert.match(meterHtml(data), /8 of 10 tickets are done and 2 are left\./);
  assert.match(meterHtml(data), /Tickets are not features/);
});

test("the donut speaks every number, marks passed milestones and escapes", () => {
  const html = donutHtml(data);
  assert.match(html, /aria-label="80% done, Done 8, Now 1, Next 0, Later 0, No goal yet 1, 80% milestone passed, 90% milestone not passed, Now: G6 Proof &lt;b&gt;"/);
  assert.equal(html.match(/class="dot passed"/g).length, 1);
});

test("the Product view keeps issue text as text", () => {
  assert.doesNotMatch(productHtml(data), /<img/);
  assert.match(productHtml(data), /Now: 1 open/);
});

test("a release is named by its version", () => {
  assert.deepEqual(["v2.0.0", "v1.4.0", "v1.4.1"].map((tag) => releaseKind({ tag })), ["Major release", "Minor release", "Patch release"]);
});

test("pull requests show the merge commit when the build knew it", () => {
  const html = pullsHtml({ pulls: [{ number: 3, title: "x", state: "closed", merged_at: "2026-12-01T00:00:00Z", html_url: "u/3" }], shas: { 3: "abc1234" } });
  assert.match(html, /abc1234/);
  assert.match(html, /No pull request is open/);
});

test("the address wins over the remembered view, and old tab links still open Tech", () => {
  assert.deepEqual(readRoute("#product", "tech"), { view: "product", tab: "board" });
  assert.deepEqual(readRoute("", "tech"), { view: "tech", tab: "board" });
  assert.deepEqual(readRoute("#backlog"), { view: "tech", tab: "backlog" });
  assert.equal(writeRoute(readRoute("#tech/pulls")), "#tech/pulls");
  assert.equal(readRoute("", "nonsense").view, "product");
  assert.deepEqual(["#tech/pulls", "#board-views", ""].map(isRoute), [true, false, false]);
});
