// The Progress tab: what is delivered and what is left. Run: node --test site/scripts
import { test } from "node:test";
import assert from "node:assert/strict";
import { client } from "./board-github.mjs";
import { progressRowHtml } from "./board-tech.mjs";
import { progressOf } from "./board-progress.mjs";
import { render } from "./build-live-board.mjs";

const issue = (number, labels, over = {}) => ({ number, title: `T${number}`, state: "open", html_url: `https://github.com/o/r/issues/${number}`, url: `u/${number}`, labels, assignees: [], ...over });
const done = { state: "closed", state_reason: "completed" };
const load = (issues) => client({ repo: "o/r", fetch: async (u) => ({ ok: true, status: 200, headers: { get: () => null }, json: async () => (u.includes("/events") ? [] : issues) }) }).load();

test("counts every ticket: done, open, and not planned left out", async () => {
  const p = progressOf(await load([
    issue(1, ["story", "bug", "lane: Docs"], done), issue(2, ["enhancement"], done), issue(3, [], { ...done, state_reason: null }),
    issue(4, ["task", "lane: Debt", "size: S"]), issue(5, ["story"], { state: "closed", state_reason: "not_planned" }),
    issue(6, ["story"], { state: "closed", state_reason: "duplicate" }), { ...issue(7, []), pull_request: {} },
  ]));
  assert.deepEqual([p.done, p.open, p.dropped, p.donePct, p.openPct], [3, 1, 2, 75, 25]);
  assert.deepEqual(p.byType.map((r) => [r.name, r.done, r.open]), [["Bug", 1, 0], ["Task", 0, 1], ["Enhancement", 1, 0], ["Unlabelled", 1, 0]]);
  assert.deepEqual(p.byLane.map((r) => [r.name, r.done, r.open]), [["Debt", 0, 1], ["Docs", 1, 0], ["No lane", 2, 0]]);
  assert.equal(p.openList[0].size, "S");
});

test("the two percents always add to 100, and titles stay text", async () => {
  const data = await load([issue(1, [], done), issue(2, [], done), issue(3, ["story"], { title: "<img src=x>" })]);
  assert.deepEqual([progressOf(data).donePct, progressOf(data).openPct], [67, 33]);
  const html = progressRowHtml(data);
  assert.doesNotMatch(html, /<img/);
  assert.match(html, /2 done of 3 issues/);
});

// Spec, Tech view progress row: numbers sit beside every bar, including when there is nothing to count.
test("nothing to count and nothing open draw no broken numbers", async () => {
  assert.doesNotMatch(progressRowHtml({}), /NaN|undefined/);
  const html = progressRowHtml(await load([issue(1, [], done)]));
  assert.match(html, /Nothing is left/);
  assert.doesNotMatch(html, /NaN|undefined/);
});

// Spec, Tech view tabs: Board, Backlog, Pull requests.
test("the built page has the three Tech tabs and no old ones", () => {
  const html = render({ snapshot: null });
  for (const id of ["board", "backlog", "pulls"]) assert.match(html, new RegExp(`id="view-${id}" role="tabpanel"`));
  assert.doesNotMatch(html, /tab-(progress|tasks|dash|rules)"/);
});
