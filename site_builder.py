"""Render stored stories as a static CSS website in output/."""

import base64
import json
import shutil
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from urllib.parse import urlparse

LOGO = Path(__file__).resolve().parent / "assets" / "luld-logo.png"

STYLE = """\
/* The Liquored Up Low Down: black and white, condensed Didone display type */
:root {
  --bg: #ffffff; --surface: #ffffff; --text: #000000; --muted: #555555;
  --border: #d4d4d4; --strong: #000000; --on-strong: #ffffff;
  --display: "Oranienbaum", "Bodoni 72", Didot, "Times New Roman", serif;
  color-scheme: light dark;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #000000; --surface: #0d0d0d; --text: #ffffff; --muted: #a8a8a8;
    --border: #333333; --strong: #ffffff; --on-strong: #000000;
  }
  .logo { filter: invert(1); }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 16px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
header { border-bottom: 3px double var(--strong); }
.wrap { max-width: 1100px; margin: 0 auto; padding: 0 16px; }
.layout {
  max-width: 1100px; margin: 0 auto; padding: 20px 16px 48px;
  display: grid; grid-template-columns: 240px minmax(0, 1fr); gap: 28px; align-items: start;
}
.brand { display: flex; align-items: center; gap: 14px; padding: 14px 0 10px; }
.logo { width: 64px; height: 64px; object-fit: contain; flex: none; }
.brand h1 {
  margin: 0; font: 400 2.4rem/1 var(--display); text-transform: uppercase; letter-spacing: .02em;
}
.brand .tagline { display: block; font: 400 .95rem/1.2 var(--display); text-transform: uppercase;
  letter-spacing: .08em; color: var(--muted); }
.brand small { margin-left: auto; color: var(--muted); font-size: .8rem; text-align: right; }
/* categories: a sidebar on wide screens, a swipeable row on narrow ones */
nav {
  position: sticky; top: 16px; display: flex; flex-direction: column; gap: 4px;
  max-height: calc(100vh - 32px); overflow-y: auto;
}
nav a {
  display: flex; justify-content: space-between; align-items: baseline; gap: 12px;
  white-space: nowrap; padding: 3px 10px; border-radius: 2px;
  font: 400 1.05rem/1.4 var(--display); text-transform: uppercase; letter-spacing: .04em;
  color: var(--text); text-decoration: none; border: 1px solid var(--strong);
}
nav a:hover { background: var(--border); }
nav a.active { background: var(--strong); color: var(--on-strong); }
nav a.done:not(.active) { color: var(--muted); border-color: var(--border); }
nav a.done .count::before { content: "\\2713  "; }
/* the decision steps under the search bar: Unread -> Maybe -> Yes! -> FINAL */
.steps { display: flex; align-items: stretch; gap: 6px; margin: 0 0 14px; }
.steps a {
  flex: 1; display: flex; align-items: center; justify-content: center; gap: 8px;
  padding: 7px 10px; border: 1px solid var(--strong); border-radius: 2px;
  color: var(--text); text-decoration: none; white-space: nowrap;
  font: 400 1rem/1.2 var(--display); text-transform: uppercase; letter-spacing: .05em;
}
.steps a:hover { background: var(--border); }
.steps .count { font: 600 .8rem/1 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  font-variant-numeric: tabular-nums; letter-spacing: 0; }
.steps .count:empty { display: none; }
.steps .arrow { align-self: center; color: var(--muted); font-size: 1.1rem; }
.steps a.active { background: var(--strong); color: var(--on-strong); border-color: var(--strong); }
.steps a.active[data-slug="maybe"] { background: var(--maybe); border-color: var(--maybe); color: var(--btn-text); }
.steps a.active[data-slug="yes"] { background: var(--new); border-color: var(--new); color: var(--btn-text); }
.steps a.done:not(.active) { color: var(--muted); border-color: var(--border); }
.steps a.done .count::before { content: "\\2713  "; }
@media (max-width: 520px) {
  .steps { gap: 4px; }
  .steps .arrow { display: none; }
  .steps a { padding: 6px 4px; font-size: .85rem; gap: 5px; }
}
nav .count { font: 600 .8rem/1 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  font-variant-numeric: tabular-nums; letter-spacing: 0; }
.info {
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px;
  font-size: .85rem; color: var(--muted); margin: 0 0 14px;
}
.info a { color: var(--text); }
.info .tools { margin-left: auto; display: flex; gap: 6px; }
button.tool, .readbtn, .pickbtn {
  font: 400 .8rem/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; cursor: pointer;
  background: none; color: var(--text); border: 1px solid var(--strong); border-radius: 2px;
  padding: 0 9px;
}
button.tool:hover { background: var(--border); }
button.tool[aria-pressed="true"] { background: var(--strong); color: var(--on-strong); }
.post {
  display: flex; gap: 14px; background: var(--surface); border: 1px solid var(--border);
  border-radius: 2px; padding: 14px 16px; margin-bottom: 10px; transition: border-color .15s;
}
.post:hover { border-color: var(--strong); }
.post[hidden] { display: none; }
/* green NEW! on unread stories that arrived since the last visit */
:root { --new: #0a7d32; }
@media (prefers-color-scheme: dark) { :root { --new: #3ddc6a; } }
.newbadge { display: none; color: var(--new); font-weight: 800; letter-spacing: .04em; }
.post.new .newbadge { display: inline; }
.content { flex: 1; min-width: 0; }
.thumb {
  flex: none; width: 112px; height: 84px; border-radius: 2px; object-fit: cover;
  background: var(--border); filter: grayscale(1); transition: filter .2s;
}
.post:hover .thumb { filter: none; }
.meta { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; font-size: .8rem; color: var(--muted); }
.badge {
  padding: 0 7px; border-radius: 2px; text-decoration: none;
  font: 400 .9rem/1.5 var(--display); text-transform: uppercase; letter-spacing: .05em;
}
.source { background: var(--strong); color: var(--on-strong); }
.tag { border: 1px solid var(--strong); color: var(--text); }
.post h2 {
  margin: 6px 0 4px; font: 700 1.15rem/1.3 Georgia, "Times New Roman", serif;
  overflow-wrap: anywhere;
}
.post h2 a { color: inherit; text-decoration: none; }
.post h2 a:hover { text-decoration: underline; }
.domain { font-size: .8rem; color: var(--muted); }
.domain a { color: inherit; }
.body { margin: 6px 0 0; font-size: .9rem; color: var(--muted); overflow-wrap: anywhere; }
.stats { margin-top: 8px; display: flex; align-items: center; gap: 14px; font-size: .8rem; color: var(--muted); }
/* story buttons: bright red Mark read, dark yellow Maybe, Yes! in the NEW! green;
   a ring and a check mark show which are on */
:root { --red: #e60000; --maybe: #b8860b; --btn-text: #ffffff; }
@media (prefers-color-scheme: dark) { :root { --red: #ff3b30; --maybe: #d4a017; --btn-text: #000000; } }
.readbtn, .pickbtn { font-weight: 600; color: var(--btn-text); }
.readbtn { margin-left: auto; background: var(--red); border-color: var(--red); }
.maybebtn { background: var(--maybe); border-color: var(--maybe); }
.yesbtn { background: var(--new); border-color: var(--new); }
.readbtn:hover, .pickbtn:hover { filter: brightness(1.15); }
.readbtn[aria-pressed="true"], .pickbtn[aria-pressed="true"] { outline: 2px solid var(--text); outline-offset: 1px; }
.stats .readbtn ~ .pickbtn { margin-left: -6px; }
/* Maybe, Yes! and FINAL tabs: only the stories picked for them. FINAL is ranked:
   drag a story, or use its arrows */
.post.notpicked { display: none; }
.rank, .rankbtns { display: none; }
body.pick-final .rank { display: inline; font: 800 1.1rem/1 Georgia, serif; color: var(--text); }
body.pick-final .rankbtns { display: inline-flex; gap: 4px; }
.rankbtns button { font: 600 .8rem/1.6 -apple-system, BlinkMacSystemFont, sans-serif; cursor: pointer;
  background: none; color: var(--text); border: 1px solid var(--strong); border-radius: 2px; padding: 0 7px; }
.rankbtns button:hover { background: var(--border); }
.rankbtns button:disabled { opacity: .3; cursor: default; background: none; }
body.pick-final .post { cursor: grab; }
.post.dragging { opacity: .4; }
.post.dropbefore { box-shadow: 0 -3px 0 var(--new); }
.post.dropafter { box-shadow: 0 3px 0 var(--new); }
.post.read .content > :not(.stats), .post.read .thumb { opacity: .4; }
.post.read h2 a { text-decoration: line-through; text-decoration-thickness: 1px; }
body.hide-read:not(.unread-tab):not(.pick-tab) .post.read { display: none; }
/* search box; non-matching stories, and stories already read when the Unread tab opened */
.post.nomatch, .post.wasread { display: none; }
.search { display: flex; align-items: center; gap: 6px; flex: 0 1 300px; }
.search input {
  flex: 1; min-width: 0; font: inherit; font-size: .85rem; color: var(--text); background: var(--bg);
  border: 1px solid var(--strong); border-radius: 2px; padding: 2px 8px;
}
.search .help { cursor: help; border: 1px solid var(--border); border-radius: 50%; width: 1.4em;
  text-align: center; line-height: 1.3; flex: none; }
body.unread-tab #hideread, body.pick-tab #hideread { display: none; }
.stats a { color: inherit; text-decoration: none; }
.stats a:hover { color: var(--text); text-decoration: underline; }
.empty { color: var(--muted); text-align: center; padding: 48px 0; }
.bottom { display: flex; justify-content: center; gap: 8px; padding: 12px 0 4px; }
.bottom button.tool { font-size: .9rem; padding: 4px 16px; }
@media (max-width: 860px) {
  .layout { grid-template-columns: minmax(0, 1fr); gap: 0; padding-top: 0; }
  /* one swipeable row, pinned to the top; the fade shows there are more */
  nav {
    top: 0; z-index: 1; flex-direction: row; overflow-x: auto; max-height: none;
    background: var(--bg); padding: 10px 0; margin-bottom: 8px; scrollbar-width: none;
    -webkit-mask-image: linear-gradient(to right, #000 85%, transparent);
    mask-image: linear-gradient(to right, #000 85%, transparent);
  }
  nav::-webkit-scrollbar { display: none; }
}
@media (max-width: 520px) {
  .thumb { width: 72px; height: 72px; }
  .logo { width: 48px; height: 48px; }
  .brand h1 { font-size: 1.5rem; }
  .brand small { display: none; }
  .search { flex-basis: 100%; }
}
"""


# Read tracking, kept in the browser's localStorage (works on the site and in a snapshot).
READ_JS = """
const READ_KEY = "oddnews-read", HIDE_KEY = "oddnews-hide-read";
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
};
const read = new Set(store.get(READ_KEY, []));
const save = () => store.set(READ_KEY, [...read].slice(-20000));
// stories on screen: not filtered out by a snapshot tab, the search, or the Unread tab
const shown = () => [...document.querySelectorAll(".post")].filter(p =>
  !p.hidden && !p.classList.contains("nomatch") && !p.classList.contains("wasread")
  && !p.classList.contains("notpicked"));

// NEW!: stories that reached the site since the previous visit. A visit is a browser
// tab session, so moving between pages keeps the labels; a first visit uses 24 hours.
const VISIT_KEY = "oddnews-last-visit";
let since = 0;
try { since = Number(sessionStorage.getItem(VISIT_KEY)) || 0; } catch {}
if (!since) {
  const now = Math.floor(Date.now() / 1000);
  since = store.get(VISIT_KEY, now - 86400);
  try { sessionStorage.setItem(VISIT_KEY, since); } catch {}
  store.set(VISIT_KEY, now);
}
const ids = p => JSON.parse(p.dataset.ids);
// Maybe / Yes! picks, by story id; a story is one or the other (or neither)
const PICK_KEY = "oddnews-picks", PICK_TABS = ["maybe", "yes", "final"];
const picks = store.get(PICK_KEY, {});
const savePicks = () => store.set(PICK_KEY, picks);
const pickOf = p => ids(p).map(i => picks[i]).find(Boolean) || "";
const setPick = (p, v) => ids(p).forEach(i => v ? picks[i] = v : delete picks[i]);
const groupPick = g => g.map(i => picks[i]).find(Boolean) || "";
const pickTab = () => PICK_TABS.find(k => document.body.classList.contains("pick-" + k)) || "";
const fits = (v, tab) => tab === "final" ? !!v : v === tab;
// FINAL: every pick in your ranked order (saved by story id); other tabs keep the
// page's order. New picks join at the bottom, Yes! ahead of Maybe.
const RANK_KEY = "oddnews-rank";
let rank = store.get(RANK_KEY, []);
const ORDER = [...document.querySelectorAll(".post")];
const rankOf = p => Math.min(...ids(p).map(i => { const k = rank.indexOf(i); return k < 0 ? Infinity : k; }));
function arrange(list) {
  const end = document.querySelector(".bottom");
  list.forEach(p => p.parentNode.insertBefore(p, end && end.parentNode === p.parentNode ? end : null));
}
function rankPosts() {
  const picked = ORDER.filter(p => pickOf(p))
    .map((p, n) => [rankOf(p), pickOf(p) === "yes" ? 0 : 1, n, p])
    .sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]).map(x => x[3]);
  rank = picked.map(p => ids(p)[0]);
  store.set(RANK_KEY, rank);
  arrange([...picked, ...ORDER.filter(p => !pickOf(p))]);
}
function moveTo(p, to) {  // put story p at rank position `to` (0 = top)
  const from = rankOf(p);
  if (from === Infinity) return;
  const [k] = rank.splice(from, 1);
  rank.splice(Math.max(0, Math.min(to, rank.length)), 0, k);
  rankPosts(); paint();
}
let dragged = null;
const clearDrop = () => document.querySelectorAll(".dropbefore, .dropafter")
  .forEach(p => p.classList.remove("dropbefore", "dropafter"));
document.addEventListener("dragstart", e => {
  const p = pickTab() === "final" && e.target.closest && e.target.closest(".post");
  if (!p) return;
  dragged = p; p.classList.add("dragging");
  e.dataTransfer.effectAllowed = "move";
  e.dataTransfer.setData("text/plain", "");
});
document.addEventListener("dragover", e => {
  const p = dragged && e.target.closest(".post");
  if (!p || p === dragged) return;
  e.preventDefault();
  const r = p.getBoundingClientRect(), after = e.clientY > r.top + r.height / 2;
  clearDrop(); p.classList.add(after ? "dropafter" : "dropbefore");
});
document.addEventListener("drop", e => {
  const p = dragged && e.target.closest(".post");
  if (!p || p === dragged) return;
  e.preventDefault();
  const after = p.classList.contains("dropafter"), from = rankOf(dragged);
  let to = rankOf(p) + (after ? 1 : 0);
  if (from < to) to--;
  clearDrop(); moveTo(dragged, to);
});
document.addEventListener("dragend", () => {
  if (dragged) dragged.classList.remove("dragging");
  dragged = null; clearDrop();
});
const isRead = p => ids(p).some(i => read.has(i));
const mark = (p, on) => ids(p).forEach(i => on ? read.add(i) : read.delete(i));
function paint() {
  const tab = pickTab();
  document.querySelectorAll(".post").forEach(p => {
    const r = isRead(p), b = p.querySelector(".readbtn"), v = pickOf(p);
    p.classList.toggle("read", r);
    p.classList.toggle("new", !r && Number(p.dataset.fetched) > since);
    p.classList.toggle("notpicked", !!tab && !fits(v, tab));
    const final = tab === "final" && !!v, n = final ? rankOf(p) : Infinity;
    p.draggable = final;
    p.querySelector(".rank").textContent = n < Infinity ? `#${n + 1}` : "";
    p.querySelectorAll(".rankbtns button").forEach(b => {
      b.disabled = n === Infinity || (b.dataset.move < 0 ? n === 0 : n === rank.length - 1);
    });
    b.textContent = r ? "\u2713 Read" : "Mark read";
    b.setAttribute("aria-pressed", r);
    p.querySelectorAll(".pickbtn").forEach(pb => {
      const on = pb.dataset.pick === v;
      pb.textContent = (on ? "\u2713 " : "") + pb.dataset.label;
      pb.setAttribute("aria-pressed", on);
    });
  });
  const cats = window.ODD_IDS || {};  // category -> each story's ids
  const everything = Object.values(cats).flat();
  document.querySelectorAll("nav a[data-slug], .steps a[data-slug]").forEach(a => {
    const slug = a.dataset.slug;
    if (PICK_TABS.includes(slug)) {  // how many stories are picked for this tab
      const n = everything.filter(g => fits(groupPick(g), slug)).length;
      a.querySelector(".count").textContent = n || "";
      a.title = n ? `${n} picked` : "Nothing picked yet";
      return;
    }
    if (slug === "unread") {  // how many stories are left to read, everywhere
      const left = everything.filter(g => !g.some(i => read.has(i))).length;
      a.classList.toggle("done", everything.length > 0 && !left);
      a.querySelector(".count").textContent = left || "";
      a.title = left ? `${left} unread` : "All read";
      return;
    }
    const groups = slug === "index" ? everything
      : (a.dataset.sources || slug).split(" ").flatMap(s => cats[s] || []);
    const total = groups.length, n = groups.filter(g => g.some(i => read.has(i))).length;
    const done = total > 0 && n === total;
    a.classList.toggle("done", done);
    // "25" = none read, "3/25" = 3 of 25 read, "\u2713 25" = all read
    a.querySelector(".count").textContent = n && !done ? `${n}/${total}` : total;
    a.title = done ? "All read" : n ? `${n} of ${total} read` : `${total} stories`;
  });
  const cnt = document.getElementById("count");
  if (cnt) cnt.textContent = shown().length;
  const rc = document.getElementById("readcount");
  if (rc) rc.textContent = shown().filter(isRead).length;
  const msg = document.getElementById("nomsg"), box = document.getElementById("search");
  const bottom = document.querySelector(".bottom");
  if (bottom) bottom.style.display = shown().length ? "" : "none";
  if (msg) {
    const q = box ? box.value.trim() : "";
    msg.hidden = !document.querySelector(".post") || shown().length > 0;
    const tab = pickTab();
    msg.textContent = q ? `No stories match “${q}”.`
      : tab === "final" ? "Nothing marked Maybe or Yes! yet."
      : tab ? `Nothing marked ${tab === "yes" ? "Yes!" : "Maybe"} yet.`
      : document.body.classList.contains("unread-tab") ? "All caught up." : "No stories.";
  }
}

// Search: AND, OR, NOT (uppercase only), -word, "exact phrase", ( ). Words side by side
// mean AND. Each term matches at the start of a word, so "man" finds "manhunt" but not
// "woman". Half-typed queries (a trailing AND, an open bracket or quote) still work.
const SEARCH_KEY = "oddnews-search";
function tokenize(q) {
  const out = [];
  for (let [tok] of q.matchAll(/\\(|\\)|-?"[^"]*"?|[^\\s()"]+/g)) {
    if (tok === "(" || tok === ")") { out.push({ t: tok }); continue; }
    if (tok === "AND" || tok === "OR" || tok === "NOT") { out.push({ op: tok }); continue; }
    if (tok.startsWith("-") && tok.length > 1) { out.push({ op: "NOT" }); tok = tok.slice(1); }
    const text = tok.replace(/^"|"$/g, "").trim();
    if (text && text !== "-") out.push({ term: text });
    else if (out.at(-1)?.op === "NOT" && tok !== "NOT") out.pop();  // "-" or -"" alone
  }
  return out;
}
function termTest(text) {
  const esc = text.replace(/[.*+?^${}()|[\\]\\\\]/g, "\\\\$&").replace(/\\s+/g, "\\\\s+");
  const re = new RegExp("(?:^|[^\\\\p{L}\\\\p{N}])" + esc, "iu");
  return s => re.test(s);
}
function compileQuery(q) {  // returns a test function, or null for "match everything"
  const t = tokenize(q);
  let i = 0;
  const peek = () => t[i] || {};
  const both = (a, b) => a && b ? s => a(s) && b(s) : a || b;
  const either = (a, b) => a && b ? s => a(s) || b(s) : a || b;
  function unary() {
    const k = peek();
    if (k.op === "NOT") { i++; const e = unary(); return e && (s => !e(s)); }
    if (k.op === "AND") { i++; return null; }  // stray AND
    if (k.t === "(") { i++; const e = orExpr(); if (peek().t === ")") i++; return e; }
    if (k.term) { i++; return termTest(k.term); }
    return null;  // OR, ")" or the end: nothing to read here
  }
  function andExpr() {
    let e = unary();
    while (i < t.length && peek().t !== ")" && peek().op !== "OR") {
      if (peek().op === "AND") i++;
      e = both(e, unary());
    }
    return e;
  }
  function orExpr() {
    let e = andExpr();
    while (peek().op === "OR") { i++; e = either(e, andExpr()); }
    return e;
  }
  let e = null;
  while (i < t.length) { e = both(e, orExpr()); if (peek().t === ")") i++; }  // skip a stray ")"
  return e;
}
function applySearch() {
  const box = document.getElementById("search");
  if (!box) return paint();
  try { sessionStorage.setItem(SEARCH_KEY, box.value); } catch {}
  const test = compileQuery(box.value);
  document.querySelectorAll(".post").forEach(p => {
    // search the title, source, tag, author, site and summary (not the buttons)
    // (each bit of text separately, so the "Fark" and "Florida" badges don't run together)
    if (p._text === undefined) {
      const parts = [], w = document.createTreeWalker(p.querySelector(".content"), NodeFilter.SHOW_TEXT);
      while (w.nextNode()) if (!w.currentNode.parentElement.closest(".stats")) parts.push(w.currentNode.data);
      p._text = parts.join(" \\n ");
    }
    p.classList.toggle("nomatch", !!test && !test(p._text));
  });
  paint();
}
// Unread tab: stories already read when it opens are left out; ones read while there
// stay (dimmed, so a misclick can be undone) until the tab is opened again.
function freezeUnread() {
  const on = document.body.classList.contains("unread-tab");
  document.querySelectorAll(".post").forEach(p => p.classList.toggle("wasread", on && isRead(p)));
}
function setHide(on) {
  document.body.classList.toggle("hide-read", on);
  const b = document.getElementById("hideread");
  if (b) b.setAttribute("aria-pressed", on);
  store.set(HIDE_KEY, on);
}
function onClick(e) {
  const btn = e.target.closest(".readbtn");
  if (btn) {
    const p = btn.closest(".post");
    mark(p, !isRead(p));
    save(); paint(); return;
  }
  const pb = e.target.closest(".pickbtn");
  if (pb) {  // clicking the pick a story already has takes it off
    const p = pb.closest(".post");
    setPick(p, pickOf(p) === pb.dataset.pick ? "" : pb.dataset.pick);
    savePicks();
    if (pickTab() === "final") rankPosts();
    paint(); return;
  }
  const rb = e.target.closest(".rankbtns button");
  if (rb) { const p = rb.closest(".post"); moveTo(p, rankOf(p) + Number(rb.dataset.move)); return; }
  const link = e.target.closest(".post h2 a");  // opening a story checks it off
  if (link) { mark(link.closest(".post"), true); save(); setTimeout(paint, 400); return; }
  if (e.target.id === "hideread") setHide(!document.body.classList.contains("hide-read"));
  if (e.target.closest(".markall")) { shown().forEach(p => mark(p, true)); save(); paint(); }
}
document.addEventListener("click", onClick);
document.addEventListener("auxclick", onClick);
const searchBox = document.getElementById("search");
if (searchBox) {
  try { searchBox.value = sessionStorage.getItem(SEARCH_KEY) || ""; } catch {}
  searchBox.addEventListener("input", applySearch);
  searchBox.addEventListener("keydown", e => {
    if (e.key === "Escape") { searchBox.value = ""; applySearch(); }
  });
}
setHide(store.get(HIDE_KEY, false));
freezeUnread();
if (pickTab() === "final") rankPosts();
applySearch();
"""


# Snapshot tabs: show a group's stories (#g-slug), one source's (#slug, from a story's
# source badge), or all (#index, #unread).
SNAPSHOT_JS = """
function show() {
  const pick = location.hash.slice(1) || "index";
  const everything = pick === "index" || pick === "unread" || PICK_TABS.includes(pick);
  const tabs = [...document.querySelectorAll("nav a, .steps a")];
  // the tab for this page, or for a lone source, the group tab it belongs to
  const tab = tabs.find(a => a.getAttribute("href") === "#" + pick)
    || tabs.find(a => (a.dataset.sources || "").split(" ").includes(pick));
  const members = tab && tab.getAttribute("href") === "#" + pick && tab.dataset.sources
    ? tab.dataset.sources.split(" ") : [pick];
  document.querySelectorAll(".post").forEach(p => {
    p.hidden = !(everything || members.includes(p.dataset.source));
  });
  tabs.forEach(a => a.classList.toggle("active", a === tab));
  document.body.classList.toggle("unread-tab", pick === "unread");
  document.body.classList.toggle("pick-tab", PICK_TABS.includes(pick));
  PICK_TABS.forEach(k => document.body.classList.toggle("pick-" + k, pick === k));
  if (pick === "final") rankPosts(); else arrange(ORDER);
  freezeUnread();
  applySearch();
  window.scrollTo(0, 0);
}
addEventListener("hashchange", show);
show();
"""


def safe_url(url):
    """Return url only if it's http(s); feeds could otherwise inject javascript: links."""
    if url and urlparse(url.strip()).scheme.lower() in ("http", "https"):
        return url.strip()
    return None


def _ago(ts, now):
    secs = int(now - ts)
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if secs >= size:
            return f"{secs // size}{unit} ago"
    return "just now"


def _link(href, text, cls=None):
    attr = f' class="{cls}"' if cls else ""
    return f'<a{attr} href="{escape(href)}" target="_blank" rel="noopener">{text}</a>'


def _fetched(it):
    """When the story first reached the database (Unix seconds), for the NEW! label."""
    try:
        return int(datetime.fromisoformat(it["fetched_at"]).timestamp())
    except (KeyError, TypeError, ValueError):
        return int(it["created_utc"])


def _post_html(it, now, snapshot=False):
    stamp = datetime.fromtimestamp(it["created_utc"], timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    url, discussion = it["url"], it["discussion_url"]
    host = urlparse(url).netloc if url else ""
    external = url and url != discussion
    main_link = url or discussion

    src_href = f'#{it["source"]}' if snapshot else f'{it["source"]}.html'
    meta = ['<span class="rank"></span>', f'<a class="badge source" href="{escape(src_href)}">{escape(it["source_name"])}</a>']
    if it["tag"]:
        meta.append(f'<span class="badge tag">{escape(it["tag"])}</span>')
    if it["author"]:
        meta.append(f'<span>{escape(it["author"])}</span>')
    meta.append(f'<time title="{stamp}">{_ago(it["created_utc"], now)}</time>')
    meta.append('<span class="newbadge">NEW!</span>')

    title = _link(main_link, escape(it["title"])) if main_link else escape(it["title"])
    parts = [f'<article class="post" data-source="{escape(it["source"])}" data-ids="{escape(json.dumps(it.get("ids", [it["id"]])))}" data-fetched="{_fetched(it)}"><div class="content"><div class="meta">{"".join(meta)}</div>',
             f"<h2>{title}</h2>"]
    if external and "fark.com" not in host and host != "news.google.com":
        parts.append(f'<div class="domain">{_link(url, escape(host.removeprefix("www.")))}</div>')
    if it["summary"]:
        s = it["summary"]
        snippet = s if len(s) <= 280 else s[:280].rsplit(" ", 1)[0] + "…"
        parts.append(f'<p class="body">{escape(snippet)}</p>')

    # score/comments are unknown for some sources (e.g. RSS feeds)
    stats = []
    if it["score"] is not None:
        stats.append(f"<span>▲ {it['score']}</span>")
    if discussion:
        label = f"{it['num_comments']} comments" if it["num_comments"] is not None else "comments"
        stats.append(_link(discussion, f"💬 {label}"))
    stats.append('<span class="rankbtns"><button type="button" data-move="-1" title="Move up" '
                 'aria-label="Move up">▲</button><button type="button" data-move="1" '
                 'title="Move down" aria-label="Move down">▼</button></span>')
    stats.append('<button class="readbtn" type="button" aria-pressed="false">Mark read</button>'
                 '<button class="pickbtn maybebtn" type="button" data-pick="maybe" data-label="Maybe" '
                 'aria-pressed="false">Maybe</button>'
                 '<button class="pickbtn yesbtn" type="button" data-pick="yes" data-label="Yes!" '
                 'aria-pressed="false">Yes!</button>')
    parts.append(f'<div class="stats">{"".join(stats)}</div>')
    parts.append("</div>")
    if it["image"]:  # hotlinked from the news site, never copied
        parts.append(f'<img class="thumb" src="{escape(it["image"])}" alt="" loading="lazy" '
                     f'referrerpolicy="no-referrer" onerror="this.remove()">')
    parts.append("</article>")
    return "".join(parts)


def _page(title, active, groups, counts, posts_html, info_html, generated, snapshot=False,
          ids_js="", body_class=""):
    tabs = [("index", "All", None)] + [
        (g["slug"], g["name"], g["sources"] if len(g["sources"]) > 1 else None) for g in groups]
    nav = "".join(
        f'<a href="{"#" if snapshot else ""}{escape(slug)}{"" if snapshot else ".html"}"'
        f' data-slug="{escape(slug)}"'
        + (f' data-sources="{escape(" ".join(members))}"' if members else "")
        + f'{" class=active" if slug == active else ""}>'
        f'<span>{escape(label)}</span><span class="count">{counts.get(slug, 0)}</span></a>'
        for slug, label, members in tabs
    )
    steps = '<span class="arrow" aria-hidden="true">→</span>'.join(
        f'<a href="{"#" if snapshot else ""}{slug}{"" if snapshot else ".html"}" data-slug="{slug}"'
        f'{" class=active" if slug == active else ""}><span>{label}</span><span class="count"></span></a>'
        for slug, label in STEPS)
    if snapshot:  # one self-contained file: inline CSS and logo, tabs filter in place
        logo = "data:image/png;base64," + base64.b64encode(LOGO.read_bytes()).decode()
        css = f"<style>{STYLE}</style>"
        script = f"<script>{ids_js}</script><script>{READ_JS}{SNAPSHOT_JS}</script>"
    else:
        logo, css = LOGO.name, '<link rel="stylesheet" href="style.css">'
        script = f'<script src="ids.js?v={ids_js}"></script><script>{READ_JS}</script>'

    body = posts_html or '<p class="empty">No stories yet. Run <code>./oddnews.py</code>.</p>'
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Oranienbaum&display=swap">
<link rel="icon" href="{logo}">{css}</head>
<body{f' class="{body_class}"' if body_class else ""}><header><div class="wrap">
<div class="brand"><img class="logo" src="{logo}" alt="The Liquored Up Low Down">
<div><h1>{escape(SITE_NAME)}</h1><span class="tagline">{escape(SITE_TAGLINE)}</span></div>
<small>Updated {generated}</small></div></div></header>
<div class="layout"><nav>{nav}</nav>
<main>{info_html}<div class="steps" role="navigation" aria-label="Decide">{steps}</div><p class="empty" id="nomsg" hidden></p>{body}{BOTTOM if posts_html else ""}</main></div>{script}</body></html>
"""


# the decision tabs, left to right, shown under the search bar on every page
SITE_NAME = "THE LULDINATOR"
SITE_TAGLINE = "THE CRAZY NEWS AGGREGATOR"
SITE_TITLE = f"{SITE_NAME}: {SITE_TAGLINE}"

STEPS = [("unread", "Unread"), ("maybe", "Maybe"), ("yes", "Yes!"), ("final", "FINAL")]


def _counts(items, groups):
    counts = {"index": len(items), "unread": len(items)}
    for i in items:
        counts[i["source"]] = counts.get(i["source"], 0) + 1
    for g in groups:
        counts[g["slug"]] = sum(counts.get(s, 0) for s in g["sources"])
    return counts


def _ids_js(items):
    """window.ODD_IDS: each category's stories, as lists of ids (a story plus its duplicates)."""
    cats = {}
    for i in items:
        cats.setdefault(i["source"], []).append(i.get("ids", [i["id"]]))
    return "window.ODD_IDS = " + json.dumps(cats, separators=(",", ":")).replace("</", "<\\/") + ";"


# bottom of every page: mark everything just scrolled through, without scrolling back up
BOTTOM = ('<div class="bottom"><button class="tool markall" type="button">Mark all read</button>'
          '<button class="tool" type="button" onclick="window.scrollTo(0, 0)">Back to top</button></div>')

SEARCH = ('<span class="search"><input type="search" id="search" placeholder="Search (AND, OR, NOT)" '
          'aria-label="Search stories" autocomplete="off"><span class="help" title="'
          + escape('Search this tab. AND, OR, NOT (in capitals), -word to leave out, '
                   '"exact phrase", ( ) to group. Example: (gator OR alligator) -florida')
          + '">?</span></span>')

TOOLS = ('<span><span id="readcount">0</span> read</span><span class="tools">'
         '<button class="tool" id="hideread" type="button" aria-pressed="false">Hide read</button>'
         '<button class="tool markall" type="button">Mark all read</button></span>')


def _generated():
    t = datetime.now()  # %-d / %-I aren't available on Windows
    return f"{t:%b} {t.day}, {t.hour % 12 or 12}:{t:%M %p}"


def build_snapshot(items, sources, groups, path: Path, hidden=0):
    """Write the whole site as one self-contained HTML file to send to someone."""
    now = datetime.now(timezone.utc).timestamp()
    html = "".join(_post_html(i, now, snapshot=True) for i in items)
    note = f" · {hidden} hidden by filter" if hidden else ""
    info = (f'<div class="info">{SEARCH}<span><span id="count">{len(items)}</span> stories · '
            f'snapshot, does not update{note}</span> · {TOOLS}</div>')
    page = _page(SITE_TITLE, "index", groups, _counts(items, groups), html, info, _generated(),
                 snapshot=True, ids_js=_ids_js(items))
    path.write_text(page, encoding="utf-8")
    return path


def build_site(items, sources, groups, out_dir: Path, hidden=0, exclude=()):
    out_dir.mkdir(exist_ok=True)
    (out_dir / "style.css").write_text(STYLE, encoding="utf-8")
    shutil.copyfile(LOGO, out_dir / LOGO.name)
    now = datetime.now(timezone.utc).timestamp()
    generated = _generated()
    counts = _counts(items, groups)
    (out_dir / "ids.js").write_text(_ids_js(items), encoding="utf-8")
    version = int(now)  # cache-buster so browsers pick up the new ids.js after each refresh
    filter_note = (f" · {hidden} hidden for mentioning {escape(', '.join(exclude))}"
                   if hidden else "")

    group_of = {s: g for g in groups for s in g["sources"]}
    # (page slug, title, stories, highlighted tab, note): All, Unread, each group tab, then
    # every source's own page (reached from story badges), shown under its group's tab
    pages = [("index", SITE_TITLE, items, "index", ""),
             ("unread", "Unread · " + SITE_NAME, items, "unread", ""),
             ("maybe", "Maybe · " + SITE_NAME, items, "maybe", ""),
             ("yes", "Yes! · " + SITE_NAME, items, "yes", ""),
             ("final", "FINAL · " + SITE_NAME, items, "final", "")]
    pages += [(g["slug"], f"{g['name']} · " + SITE_NAME,
               [i for i in items if i["source"] in g["sources"]], g["slug"], "")
              for g in groups if len(g["sources"]) > 1]
    for s in sources:
        g = group_of.get(s["slug"], {"slug": s["slug"], "sources": [s["slug"]]})
        note = (f' · only {escape(s["name"])}, <a href="{escape(g["slug"])}.html">'
                f'see all {escape(g["name"])}</a>' if len(g["sources"]) > 1 else "")
        pages.append((s["slug"], f"{s['name']} · " + SITE_NAME,
                      [i for i in items if i["source"] == s["slug"]], g["slug"], note))
    for slug, title, page_items, tab, note in pages:
        html = "".join(_post_html(i, now) for i in page_items)
        feed = "all" if slug == "index" else slug
        personal = slug in ("unread", "maybe", "yes", "final")  # per browser: no RSS feed
        rss = "" if personal else f' · <a href="{escape(feed)}.xml">RSS</a>'
        info = (f'<div class="info">{SEARCH}<span><span id="count">{len(page_items)}</span> stories'
                f'{rss}{note}{filter_note if slug == "index" else ""}</span> · {TOOLS}</div>')
        body_class = ("unread-tab" if slug == "unread"
                      else f"pick-tab pick-{slug}" if personal else "")
        page = _page(title, tab, groups, counts, html, info, generated, ids_js=version,
                     body_class=body_class)
        (out_dir / f"{slug}.html").write_text(page, encoding="utf-8")
    return out_dir / "index.html"
