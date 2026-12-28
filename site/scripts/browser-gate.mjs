// Browser gate: serve site/dist, open the guide pages and #coding-apps at desktop and phone size,
// take screenshots, check that every link and summary can really be clicked (nothing sits on top
// of it) and that the console stays quiet. Run `npm run build` first, then `npm run gate`.
// Set GATE_CHANNEL=msedge (or chrome) to use a browser you already have instead of Playwright's own.
import { createServer } from "node:http";
import { readFile, mkdir } from "node:fs/promises";
import { existsSync } from "node:fs";
import { extname, join, resolve, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";
import { STEPS } from "../src/steps.js";

const here = dirname(fileURLToPath(import.meta.url));
const dist = resolve(here, "../dist");
const shots = resolve(here, "../gate-shots"); // gitignored
if (!existsSync(join(dist, "index.html"))) throw new Error("site/dist is missing; run `npm run build` first");

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
  ".png": "image/png", ".woff2": "font/woff2", ".woff": "font/woff", ".json": "application/json", ".mp4": "video/mp4" };
const server = createServer(async (req, res) => {
  let p = decodeURIComponent(new URL(req.url, "http://x").pathname);
  if (p.endsWith("/")) p += "index.html";
  try {
    const file = resolve(dist, "." + p);
    if (!file.startsWith(dist)) throw new Error("outside dist");
    const body = await readFile(file); // read first, so a missing file is a clean 404
    res.writeHead(200, { "content-type": TYPES[extname(file)] || "application/octet-stream" });
    res.end(body);
  } catch { if (!res.headersSent) res.writeHead(404); res.end("not found"); }
});
await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
const base = `http://127.0.0.1:${server.address().port}`;

const PAGES = [
  { name: "home-coding-apps", path: "/index.html#coding-apps", scope: "#coding-apps" },
  { name: "guide-hub", path: "/docs/index.html", scope: "body" },
  { name: "guide-zero-to-coding", path: "/docs/zero-to-coding.html", scope: "body" },
  { name: "guide-coding-apps", path: "/docs/coding-apps.html", scope: "body" },
  { name: "guide-first-run", path: "/docs/first-run-windows.html", scope: "body" },
  { name: "guide-homeport", path: "/docs/homeport.html", scope: "body" },
  { name: "product", path: "/product.html", scope: "body" },
  { name: "iteration", path: "/iteration.html", scope: "body" },
  ...["product", "tech/board", "tech/backlog", "tech/pulls"].map((v) => ({ name: `board-${v.replace("/", "-")}`, path: `/board.html#${v}`, scope: "body" })),
];
// A small stand-in for GitHub, so the board shows real cards here with or without a network.
const API = "https://api.github.com/repos/veeresh-bikkaneti/homeport/issues/";
const issue = (number, title, labels, over = {}) => ({ number, title, labels: labels.map((name) => ({ name })), state: "open", url: API + number, html_url: `https://github.com/veeresh-bikkaneti/homeport/issues/${number}`, created_at: "2026-12-18T00:00:00Z", closed_at: null, milestone: null, ...over });
const sprint = { title: "Sprint", state: "open", created_at: "2026-12-18T00:00:00Z", due_on: "2099-01-01T00:00:00Z" };
const ISSUES = [
  issue(1, "A story in the sprint", ["story", "state: active", "lane: Product", "goal: G6"], { milestone: sprint }),
  issue(2, "Its task", ["task"], { parent_issue_url: API + 1 }),
  issue(3, "A ready story with `code` in a long title that has to wrap on a phone", ["story", "ready", "lane: Quality", "size: M"]),
  issue(4, "A fixed bug", ["bug", "lane: Quality"], { state: "closed", closed_at: "2026-12-20T00:00:00Z" }),
  issue(5, "An issue the board cannot place", ["enhancement"]),
];
const VIEWPORTS = [{ name: "desktop", width: 1440, height: 900 }, { name: "phone", width: 390, height: 844 }];

await mkdir(shots, { recursive: true });
const browser = await chromium.launch({ channel: process.env.GATE_CHANNEL || undefined });
const problems = [];

for (const vp of VIEWPORTS) {
  const ctx = await browser.newContext({ viewport: { width: vp.width, height: vp.height } });
  for (const pg of PAGES) {
    const page = await ctx.newPage();
    const tag = `${pg.name}@${vp.name}`;
    page.on("console", (m) => { if (m.type() === "error") problems.push(`${tag}: console error: ${m.text()}`); });
    page.on("pageerror", (e) => problems.push(`${tag}: page error: ${e.message}`));
    page.on("response", (r) => { if (r.status() >= 400) problems.push(`${tag}: HTTP ${r.status()} ${r.url()}`); });
    await page.route("https://api.github.com/**", (r) => r.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(r.request().url().includes("/events") ? [] : ISSUES) }));
    await page.goto(base + pg.path, { waitUntil: "networkidle" });
    const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    if (wide > 0) problems.push(`${tag}: the page scrolls sideways by ${wide}px`);
    // every fold opens except the phone menu, which would drop over the links under it
    await page.evaluate(() => document.querySelectorAll("details:not(.menu)").forEach((d) => (d.open = true)));
    await page.screenshot({ path: join(shots, `${tag}.png`), fullPage: true });

    let checked = 0;
    // the phone menu is checked last and on its own, because it opens over the page
    const menu = page.locator(`${pg.scope} details.menu > summary`);
    const inMenu = (n) => Boolean(n.closest("details.menu > div"));
    const targets = [];
    for (const el of await page.locator(`${pg.scope} :is(a[href], summary)`).elementHandles()) targets.push({ el, menu: await el.evaluate(inMenu) });
    targets.sort((a, b) => a.menu - b.menu);
    for (const { el, menu: isMenu } of targets) {
      if (isMenu) {
        if (!(await menu.isVisible())) continue;
        await page.evaluate(() => { document.querySelector("details.menu").open = true; });
      }
      const label = await el.evaluate((n) => `${n.tagName.toLowerCase()} "${(n.textContent || "").trim().slice(0, 40)}" ${n.getAttribute("href") || ""}`);
      const visible = await el.evaluate((n) => { const r = n.getBoundingClientRect(); const s = getComputedStyle(n); return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none" && !n.classList.contains("skip"); });
      if (!visible) continue; // skip-links and the like; hidden things cannot be covered
      await el.evaluate((n) => n.scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" }));
      await page.evaluate(() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)))); // let content-visibility sections lay out
      const ok = await el.evaluate((n) => {
        const r = n.getBoundingClientRect();
        // Test the middle of the first line box, which is where a person clicks.
        const rect = n.getClientRects()[0] || r;
        const hit = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
        return !!hit && (hit === n || n.contains(hit));
      });
      checked++;
      if (!ok) problems.push(`${tag}: something covers ${label}`);
    }
    if (checked === 0) problems.push(`${tag}: found no clickable links or summaries; the selector or page is wrong`);
    console.log(`${tag}: ${checked} links/summaries checked`);
    await page.close();
  }
  await ctx.close();
}
// Game links on the home page open the real game page: no embed, no card.
for (const vp of VIEWPORTS) {
  for (const [what, pick] of [["nav", 'header a[href="game/"]:visible'], ["section", '#game a[href="game/"]']]) {
    const tag = `home-game-${what}@${vp.name}`;
    const ctx = await browser.newContext({ viewport: { width: vp.width, height: vp.height } });
    const page = await ctx.newPage();
    page.on("pageerror", (e) => problems.push(`${tag}: page error: ${e.message}`));
    page.on("response", (r) => { if (r.status() >= 400) problems.push(`${tag}: HTTP ${r.status()} ${r.url()}`); });
    await page.goto(base + "/index.html", { waitUntil: "networkidle" });
    if (await page.locator("#game iframe").count() !== 0) problems.push(`${tag}: the game section holds an iframe`);
    if (what === "nav" && vp.name === "phone") await page.locator("details.menu > summary").click();
    await page.locator(pick).first().click();
    await page.waitForFunction(() => location.pathname.endsWith("/game/") && document.body.innerText.includes("Checkpoint 1 of 10"), null, { timeout: 15000 })
      .catch(() => problems.push(`${tag}: did not land on the game at checkpoint 1 of 10`));
    console.log(`${tag}: opens the game page`);
    await ctx.close();
  }
}

// Without WebGL the hero shows a still of the pyramid: ten readable labels, Install at the bottom.
for (const vp of VIEWPORTS) {
  const tag = `home-no-3d@${vp.name}`;
  const ctx = await browser.newContext({ viewport: { width: vp.width, height: vp.height } });
  await ctx.addInitScript(() => {
    const real = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function (kind, ...rest) { return /webgl/.test(kind) ? null : real.call(this, kind, ...rest); };
  });
  const page = await ctx.newPage();
  await page.goto(base + "/index.html", { waitUntil: "networkidle" });
  await page.waitForFunction(() => document.documentElement.classList.contains("no-3d"), null, { timeout: 10000 })
    .catch(() => problems.push(`${tag}: the page never switched to no-3d`));
  const labels = await page.evaluate(() => {
    const lum = (rgb) => rgb.map((v) => v / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
    const bg = lum([42, 60, 75]); // the lightest surface behind a label (--panel-2)
    return [...document.querySelectorAll(".hero-art .ha-label")].map((el) => {
      const box = el.getBoundingClientRect(), fill = getComputedStyle(el).fill.match(/[0-9]+/g).slice(0, 3).map(Number);
      return { text: el.textContent, y: box.top, seen: box.width > 0 && box.left >= 0 && box.right <= innerWidth, size: box.height, contrast: (lum(fill) + 0.05) / (bg + 0.05) };
    });
  });
  const wanted = STEPS.map((s) => s.name).join("|");
  const got = [...labels].sort((a, b) => b.y - a.y).map((l) => l.text).join("|");
  if (got !== wanted) problems.push(`${tag}: labels bottom to top are "${got}", want "${wanted}"`);
  for (const l of labels) if (!l.seen || l.size < 11 || l.contrast < 4.5) problems.push(`${tag}: label not legible ${JSON.stringify(l)}`);
  await page.locator(".hero-art").screenshot({ path: join(shots, `home-no-3d-${vp.name}.png`) });
  console.log(`${tag}: ${labels.length} labels checked`);
  await ctx.close();
}

await browser.close();
server.close();

if (problems.length) { console.error(`\nBrowser gate FAILED (${problems.length}):\n- ` + problems.join("\n- ")); process.exit(1); }
console.log(`\nBrowser gate passed. Screenshots in ${shots}`);
