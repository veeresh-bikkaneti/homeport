// Renders the repo's guide markdown into Pages-ready HTML, so the site always shows exactly what the markdown says.
// Reads README.md, ZERO_TO_CODING.md and docs/coding-apps.md from the repo root. A missing file fails the build.
// Writes site/docs/*.html (git-ignored). Vite then picks them up as extra inputs (see vite.config.js).
import { readFileSync, writeFileSync, mkdirSync, existsSync } from "node:fs";
import { resolve, dirname, posix } from "node:path";
import { fileURLToPath } from "node:url";
import { Marked } from "marked";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "../..");
const outDir = resolve(here, "../docs");
const REPO = "https://github.com/veeresh-bikkaneti/homeport";

export const PAGES = [
  { src: "README.md", out: "index.html", title: "Full guide", blurb: "Everything in the README, rendered from the markdown at build time." },
  { src: "ZERO_TO_CODING.md", out: "zero-to-coding.html", title: "Zero to coding", blurb: "From nothing installed to your first real coding recipes." },
  { src: "docs/FIRST_RUN_WINDOWS.md", out: "first-run-windows.html", title: "First run on Windows", blurb: "Step by step for a first-time Windows user: which terminal, what you should see, how to chat and stop." },
  { src: "docs/HOMEPORT.md", out: "homeport.html", title: "Homeport", blurb: "The command center: panels, tiles, commands, ports and what is never stored." },
  { src: "docs/coding-apps.md", out: "coding-apps.html", title: "Connect your coding app", blurb: "VS Code, Continue, terminal agents, Antigravity, Gemini CLI and your own code." },
];

// Markdown file (path from the repo root) -> the Pages page that replaces it.
const PAGE_OF = new Map([
  ["README.md", "index.html"],
  ["ZERO_TO_CODING.md", "zero-to-coding.html"],
  ["docs/FIRST_RUN_WINDOWS.md", "first-run-windows.html"],
  ["FIRST_RUN_WINDOWS.md", "first-run-windows.html"],
  ["docs/HOMEPORT.md", "homeport.html"],
  ["HOMEPORT.md", "homeport.html"],
  ["docs/coding-apps.md", "coding-apps.html"],
  ["coding-apps.md", "coding-apps.html"],
  ["docs/KANBAN.md", "../iteration.html"],
  ["KANBAN.md", "../iteration.html"],
  ["docs/ROADMAP.md", "../product.html"],
  ["ROADMAP.md", "../product.html"],
]);

const escapeHtml = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// GitHub's heading slug: lowercase, drop punctuation, each space becomes a hyphen, repeats get -1, -2.
export function slugger() {
  const seen = new Map();
  return (text) => {
    const base = text.toLowerCase().replace(/<[^>]*>/g, "").replace(/&[a-z#0-9]+;/g, "")
      .replace(/[^\p{L}\p{N}\- _]/gu, "").replace(/ /g, "-");
    const n = seen.get(base) ?? 0;
    seen.set(base, n + 1);
    return n ? `${base}-${n}` : base;
  };
}

// Where a link in the markdown should go on the site. `src` is the file the link sits in: a relative
// link starts from that file's folder, the way GitHub reads it.
export function rewriteHref(href, src = "README.md") {
  if (!href) return href;
  const own = href.replace(`${REPO}/blob/main/`, "");
  const fromRepo = own !== href; // a full GitHub link to this repo already counts from the root
  if (!fromRepo && /^([a-z][a-z0-9+.-]*:|\/\/|#)/i.test(href)) return href; // absolute URL, mailto, same-page anchor
  const [raw, hash] = own.split("#");
  const path = posix.join(fromRepo ? "" : posix.dirname(src), raw); // join also folds ./ and ../
  const tail = hash ? `#${hash}` : "";
  // A bare folder has no page on Pages (its index 404s), so it goes to the folder on GitHub.
  if (path.replace(/\/$/, "") === "docs/diagrams") return `${REPO}/tree/main/docs/diagrams`;
  // Diagrams are copied into the site (see copyDiagrams in vite.config.js), so they stay on Pages.
  if (path.startsWith("docs/diagrams/")) return `../diagrams/${path.slice("docs/diagrams/".length)}${tail}`;
  if (fromRepo) return href;
  const page = PAGE_OF.get(path);
  if (page) return page + tail;
  return `${REPO}/blob/main/${path}${tail}`; // code, wiki and other repo files stay on GitHub
}

function rewriteSrc(src) {
  if (!src || /^([a-z][a-z0-9+.-]*:|\/\/)/i.test(src)) return src;
  return `${REPO}/raw/main/${src.replace(/^(\.\/)+/, "")}`;
}

export function render(markdown, src = "README.md") {
  const slug = slugger();
  const toc = [];
  const marked = new Marked({
    renderer: {
      heading({ tokens, depth }) {
        const inner = this.parser.parseInline(tokens);
        const id = slug(inner);
        if ((depth === 2 || depth === 3) && !/^table of contents$/i.test(inner)) toc.push({ depth, id, text: inner.replace(/<[^>]*>/g, "") });
        return `<h${depth} id="${id}">${inner}</h${depth}>\n`;
      },
      link({ href, title, tokens }) {
        const t = title ? ` title="${escapeHtml(title)}"` : "";
        return `<a href="${escapeHtml(rewriteHref(href, src))}"${t}>${this.parser.parseInline(tokens)}</a>`;
      },
      image({ href, title, text }) {
        const t = title ? ` title="${escapeHtml(title)}"` : "";
        return `<img src="${escapeHtml(rewriteSrc(href))}" alt="${escapeHtml(text)}"${t} loading="lazy">`;
      },
      code({ text, lang }) {
        const cls = lang ? ` class="language-${escapeHtml(lang.split(/\s/)[0])}"` : "";
        const label = `Copy this ${lang ? escapeHtml(lang.split(/\s/)[0]) + " " : ""}code block`;
        return `<div class="code"><pre><code${cls}>${escapeHtml(text)}</code></pre><button class="copy" type="button" aria-label="${label}">Copy</button></div>\n`;
      },
      table(token) {
        const head = token.header.map((c, i) => this.tablecell(c)).join("");
        const rows = token.rows.map((r) => `<tr>${r.map((c) => this.tablecell(c)).join("")}</tr>`).join("\n");
        return `<div class="tablewrap" tabindex="0" role="region" aria-label="Table, scrolls sideways"><table><thead><tr>${head}</tr></thead><tbody>\n${rows}</tbody></table></div>\n`;
      },
      tablecell(token) {
        const tag = token.header ? "th" : "td";
        const align = token.align ? ` style="text-align:${token.align}"` : "";
        return `<${tag}${align}>${this.parser.parseInline(token.tokens)}</${tag}>`;
      },
    },
  });
  // On the site, "read this on the website" would be a link from the page to itself.
  return { html: marked.parse(markdown.replace(/^Read this guide on the website: .*$/m, "")), toc };
}

function nav(current) {
  // The current page is a link too (aria-current marks it), so it takes the same size, box and baseline as its neighbours.
  const links = PAGES.map((p) => `<a href="${p.out}"${p.out === current ? ' aria-current="page"' : ""}>${p.title}</a>`).join("");
  return `<a href="../index.html">Home</a>${links}<a href="../product.html">Product</a><a href="../board.html">Board</a><a href="${REPO}">GitHub</a>`;
}

function template(page, { html, toc }) {
  const items = toc.map((t) => `<li class="d${t.depth}"><a href="#${t.id}">${t.text}</a></li>`).join("\n");
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="icon" href="../brand/homeport-mark.svg" type="image/svg+xml">
  <title>${page.title} | Homeport</title>
  <meta name="description" content="${escapeHtml(page.blurb)}">
  <meta name="color-scheme" content="dark light">
  <meta name="theme-color" content="#e4ddcf" media="(prefers-color-scheme: light)">
  <meta name="theme-color" content="#1d1d20" media="(prefers-color-scheme: dark)">
</head>
<body class="docs-page">
  <a class="skip" href="#doc">Skip to the guide</a>
  <header class="bar">
    <a class="mark" href="../index.html"><img class="logo" src="../brand/homeport-mark.svg" alt="" width="28" height="28">Homeport</a>
    <nav aria-label="Guides">${nav(page.out)}</nav>
  </header>
  <main class="doc-wrap">
    <details class="toc" open>
      <summary>On this page</summary>
      <ol>
${items}
      </ol>
    </details>
    <article class="doc" id="doc">
${html}
    </article>
  </main>
  <footer class="doc-foot">
    <p>Source: <a href="${REPO}/blob/main/${page.src}">${page.src}</a> on GitHub. Edited on GitHub, rendered here at build.</p>
  </footer>
  <script type="module" src="../src/docs.js"></script>
</body>
</html>
`;
}

export function build() {
  mkdirSync(outDir, { recursive: true });
  for (const page of PAGES) {
    const file = resolve(root, page.src);
    if (!existsSync(file)) throw new Error(`${page.src} not found; run the build from the repo checkout`);
    writeFileSync(resolve(outDir, page.out), template(page, render(readFileSync(file, "utf8"), page.src)));
  }
  console.log(`docs: rendered ${PAGES.length} pages into site/docs`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) build();
