// The header and footer every page shares. The home page (site/index.html) is the one place they are written;
// this module copies them for the other pages, so the menus and the footer cannot drift apart.
// base is the way back to the site root ("" or "../"). active is the home page's own href for the current page.
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HOME = resolve(dirname(fileURLToPath(import.meta.url)), "../index.html");

export function rebase(html, base) {
  return html.replace(/\b(href|src)="([^"]*)"/g, (whole, attr, to) => {
    if (/^[a-z][a-z0-9+.-]*:/i.test(to)) return whole;
    if (to === "#top") return `${attr}="${base}index.html"`;
    return `${attr}="${base}${to.startsWith("#") ? "index.html" : ""}${to}"`;
  });
}

export function siteChrome({ base = "", active = "", home = readFileSync(HOME, "utf8") } = {}) {
  const part = (tag) => {
    const found = home.match(new RegExp(`<${tag}>[\\s\\S]*?</${tag}>`));
    if (!found) throw new Error(`site/index.html has no plain <${tag}> for the other pages to share`);
    return rebase(found[0], base);
  };
  const header = part("header").replaceAll(`<a href="${base}${active}">`, active ? `<a href="${base}${active}" class="on" aria-current="page">` : "$&");
  return { header, footer: part("footer") };
}
