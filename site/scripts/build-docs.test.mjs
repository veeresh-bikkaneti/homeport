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
