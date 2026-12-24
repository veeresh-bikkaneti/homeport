// Every page shares the home page's header and footer. Run: node --test site/scripts
import { test } from "node:test";
import assert from "node:assert/strict";
import { siteChrome, rebase } from "./site-chrome.mjs";
import { template } from "./build-docs.mjs";
import { shell } from "./board-data.mjs";

const labels = (html) => [...html.match(/<nav aria-label="Page sections">([\s\S]*?)<\/nav>/)[1].matchAll(/<a [^>]*>([^<]+)</g)].map((m) => m[1]);
const home = labels(siteChrome().header);

test("a guide and a dashboard carry the home page's menu, mark and footer", () => {
  const guide = template({ out: "homeport.html", src: "docs/HOMEPORT.md", title: "Homeport", blurb: "b" }, { html: "", toc: [] });
  const board = shell({ title: "t", description: "d", active: "board.html", skipTo: "x", main: "" });
  assert.ok(home.length >= 8);
  for (const page of [guide, board]) {
    assert.deepEqual(labels(page), home);
    assert.equal(page.match(/<footer>/g).length, 1);
  }
  assert.match(guide, /src="\.\.\/brand\/homeport-mark\.svg"/);
  assert.match(guide, /<a href="\.\.\/docs\/" class="on" aria-current="page">Docs</);
  assert.match(board, /<a href="board\.html" class="on" aria-current="page">Board</);
});

test("links are rebased, outside links are left alone", () => {
  assert.equal(rebase('<a href="#guide">', "../"), '<a href="../index.html#guide">');
  assert.equal(rebase('<a href="#top">', "../"), '<a href="../index.html">');
  assert.equal(rebase('<a href="https://x.test/a">', "../"), '<a href="https://x.test/a">');
});
