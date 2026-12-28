// One read of the board for the page and the build: the GitHub read, cached in the browser for ten minutes.
// The cache is stamped when a read STARTS, so a slow read cannot make the next one look fresh for longer than
// ten minutes. Events from the snapshot and the cache are merged into each read, so numbers do not move on refresh.
// Browser-safe: no node: imports. Storage is passed in (localStorage in the page, a Map in tests).
import { client, mergeEvents } from "./board-github.mjs";

export { mergeEvents };
// v3: the Product and Tech views read pulls, releases and more fields of every issue, so a v2 copy is not reused.
export const CACHE_KEY = "homeport-board-v3";
export const TEN_MINUTES = 10 * 60 * 1000;

export async function readBoard({ fetch, repo, token = "", storage = null, now = () => Date.now(), maxAge = TEN_MINUTES, snapshot = null }) {
  let cached = null;
  try { cached = JSON.parse(storage?.getItem(CACHE_KEY) || "null"); } catch { cached = null; } // blocked storage means no cache
  if (cached && cached.v === 3 && now() - cached.startedAt < maxAge) return { all: snapshot?.all, ...cached.data, from: "cache" }; // a copy saved before the Progress tab has no ticket list
  const startedAt = now();
  const snapshotEvents = mergeEvents(snapshot?.events || [], cached?.data?.events || []);
  const data = await client({ repo, fetch, token }).load({ eventPages: 0, since: snapshot?.at || null, snapshotEvents }) // no view reads label events since the Story dashboard went;
  try { storage?.setItem(CACHE_KEY, JSON.stringify({ v: 3, startedAt, data })); } catch { /* a full or blocked store only means no cache */ }
  return { ...data, from: "live" };
}
