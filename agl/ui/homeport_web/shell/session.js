// The run token for this tab. A launcher opens the page with a single-use code in the #fragment,
// which the browser never sends to a server; the code is traded for the token once.
const KEY = "homeport-token";
export const OPEN_HELP = "This tab is not signed in. Open Homeport again: start it with run.bat (or your launcher), or run: python homeport.py open";

export function token() {
  return window.sessionStorage.getItem(KEY) || "";
}

export function forget() {
  window.sessionStorage.removeItem(KEY);
}

export async function pair() {
  window.addEventListener("hashchange", () => {
    if (window.location.hash.startsWith("#code=")) window.location.reload();
  });
  const found = /^#code=(.+)$/.exec(window.location.hash);
  if (!found) return token();
  window.history.replaceState(null, "", window.location.pathname);
  try {
    const res = await fetch("/api/token", {
      method: "POST", cache: "no-store",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: found[1] }),
    });
    if (res.ok) window.sessionStorage.setItem(KEY, (await res.json()).token);
  } catch { /* no token: the page says how to open Homeport again */ }
  return token();
}
