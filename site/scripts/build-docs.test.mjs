// Link rewriting for the rendered guides. Run: node --test site/scripts
import { test } from "node:test";
import assert from "node:assert/strict";
import { rewriteHref } from "./build-docs.mjs";

const REPO = "https://github.com/veeresh-bikkaneti/homeport";

test("a bare docs/diagrams folder link goes to the folder on GitHub", () => {
  assert.equal(rewriteHref("docs/diagrams/"), `${REPO}/tree/main/docs/diagrams`);
  assert.equal(rewriteHref("./docs/diagrams/"), `${REPO}/tree/main/docs/diagrams`);
  assert.equal(rewriteHref("docs/diagrams"), `${REPO}/tree/main/docs/diagrams`);
});

test("a diagram file link still points at the copy on Pages", () => {
  assert.equal(rewriteHref("docs/diagrams/system-topology.html"), "../diagrams/system-topology.html");
});

test("a ../ link from a docs page reaches the guide, not blob/main/../", () => {
  assert.equal(rewriteHref("../README.md#a-fix", "docs/FIRST_RUN_WINDOWS.md"), "index.html#a-fix");
});

test("a relative link from a docs page keeps the docs/ folder", () => {
  assert.equal(rewriteHref("mockups/verifier.md", "docs/coding-apps.md"), `${REPO}/blob/main/docs/mockups/verifier.md`);
  assert.equal(rewriteHref("HOMEPORT.md#ports", "docs/coding-apps.md"), "homeport.html#ports");
});
