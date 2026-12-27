#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Write the web player page for a narrated article.

Usage: player.py NAME      (writes site/index.html in the article's directory)

The page holds no article data. It reads status.json, which synth.py keeps up to date, so it
shows a job that is still converting and lets finished parts be played straight away.
"""

import sys
from pathlib import Path

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Narrated article</title>
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>&#128266;</text></svg>">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&display=swap" rel="stylesheet">
<style>
/* Layout: a sticky player bar on top, then one reading column whose paragraphs light up as they are spoken. */
:root {
  --paper: #f3f5f6;
  --surface: #ffffff;
  --ink: #17232b;
  --muted: #5c6b75;
  --rule: #d5dce1;
  --accent: #0b6b74;
  --accent-wash: #dff0f1;
  --figure: #8a5a12;
  --figure-wash: #f6ecd9;
  --ui: "IBM Plex Sans", system-ui, sans-serif;
  --read: "Source Serif 4", Georgia, serif;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    color-scheme: dark;
    --paper: #10181d; --surface: #18232a; --ink: #e4ebef; --muted: #94a3ad; --rule: #2b3941;
    --accent: #5cc5cf; --accent-wash: #173238; --figure: #e0ae5b; --figure-wash: #33291a;
  }
}
* { box-sizing: border-box; }
html { scroll-padding-top: 10rem; }
body { margin: 0; background: var(--paper); color: var(--ink); font-family: var(--ui); line-height: 1.5; }
.wrap { max-width: 44rem; margin: 0 auto; padding: 0 1.25rem; }
header.top { padding: 2rem 0 1rem; }
.back, .pill { display: inline-block; margin-bottom: 1rem; padding: .3rem .75rem; border: 1px solid var(--rule); border-radius: 999px; background: var(--surface); color: var(--accent); font-size: .85rem; font-weight: 500; text-decoration: none; }
.back:hover, .pill:hover { border-color: var(--accent); }
.downloads { display: flex; flex-wrap: wrap; gap: .5rem; margin-top: .75rem; }
.pill { margin-bottom: 0; }
.pill[hidden] { display: none; }
h1 { font-family: var(--read); font-weight: 600; font-size: 1.7rem; line-height: 1.2; margin: 0 0 .4rem; text-wrap: balance; }
.meta { color: var(--muted); font-size: .9rem; display: flex; flex-wrap: wrap; gap: .25rem 1rem; }
.meta a { color: var(--accent); overflow-wrap: anywhere; }
.job { margin-top: .9rem; font-size: .9rem; display: flex; flex-direction: column; gap: .35rem; }
.job[hidden] { display: none; }
.bar { height: 6px; background: var(--rule); border-radius: 3px; overflow: hidden; }
.bar span { display: block; height: 100%; background: var(--accent); width: 0; }
.job.stalled .bar span { background: var(--figure); }
.player { position: sticky; top: 0; z-index: 2; background: var(--surface); border-bottom: 1px solid var(--rule); border-top: 1px solid var(--rule); }
.player .wrap { display: flex; flex-direction: column; gap: .5rem; padding-top: .75rem; padding-bottom: .75rem; }
#playing { font-weight: 600; font-size: .95rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
#note { font-size: .85rem; color: var(--figure); }
#note:empty { display: none; }
audio { width: 100%; height: 2.5rem; }
audio[hidden], .browser[hidden] { display: none; }
.browser { display: flex; align-items: center; gap: .75rem; min-height: 2.5rem; font-size: .9rem; color: var(--muted); }
#toggle { min-width: 5.5rem; padding: .4rem .9rem; background: var(--accent); border-color: var(--accent); color: var(--surface); font-weight: 600; }
#voice { max-width: 15rem; }
.controls { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem 1rem; font-size: .85rem; color: var(--muted); }
.controls label { display: flex; align-items: center; gap: .4rem; }
select, button { font: inherit; color: var(--ink); background: var(--paper); border: 1px solid var(--rule); border-radius: 6px; padding: .25rem .5rem; }
button { cursor: pointer; }
button:disabled { cursor: default; opacity: .5; }
select:focus-visible, button:focus-visible, .seg:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
.layout { display: flex; flex-direction: column; }
.sidehead { display: flex; align-items: center; justify-content: space-between; margin-top: 2rem; }
.sidehead h2.label { margin: 0; }
#navtop { font-size: .76rem; padding: .15rem .5rem; }
#top { position: fixed; right: 1.25rem; bottom: 1.25rem; z-index: 3; box-shadow: 0 2px 8px rgb(0 0 0 / .2); }
#top[hidden] { display: none; }
main { display: contents; }
.intro { order: 1; width: 100%; }
.player { order: 2; }
.side { order: 3; width: 100%; max-width: 44rem; margin: 0 auto; padding: 0 1.25rem; }
.reading { order: 4; width: 100%; }
.parts { margin: 1rem 0 1.5rem; padding: 0; list-style: none; border-top: 1px solid var(--rule); max-height: 22rem; overflow-y: auto; }
@media (min-width: 64rem) {
  .layout { display: grid; grid-template-columns: 20rem minmax(0, 1fr); align-items: start; }
  .intro { grid-column: 2; grid-row: 1; }
  main { display: block; grid-column: 2; grid-row: 2; }
  .side { grid-column: 1; grid-row: 1 / span 2; order: 0; position: sticky; top: 0; height: 100vh; overflow-y: auto; max-width: none; margin: 0; padding: 1.25rem 1rem 2rem; border-right: 1px solid var(--rule); background: var(--surface); }
  .sidehead { position: sticky; top: 0; margin: -1.25rem -1rem 0; padding: 1.25rem 1rem .5rem; background: var(--surface); z-index: 1; }
  .parts { max-height: none; overflow: visible; margin-bottom: 0; }
}
.parts > li { border-bottom: 1px solid var(--rule); }
.parts .row { display: flex; align-items: center; gap: .5rem; }
.parts .get { color: var(--accent); font-size: .8rem; white-space: nowrap; padding: 0 .25rem; text-decoration: none; }
.parts.grouped > li:not(.major) { padding-left: .9rem; border-bottom: 0; }
.parts.grouped > li.major { margin-top: .5rem; border-bottom: 0; border-top: 1px solid var(--rule); }
.parts li.major > .row button { font-weight: 600; }
.subs { list-style: none; margin: 0 0 .3rem; padding: 0 0 0 .9rem; border-left: 2px solid var(--rule); margin-left: .3rem; }
.subs:empty { display: none; }
.parts > li:has(.get:hover), .parts > li:has(.get:focus-visible) { background: var(--accent-wash); border-radius: 6px; }
.parts > li:has(.get:hover) button, .parts > li:has(.get:focus-visible) button { color: var(--ink); }
.subs button { display: block; width: 100%; text-align: left; padding: .12rem .25rem; background: none; border: 0; border-radius: 0; font-size: .76rem; line-height: 1.3; color: var(--muted); }
.subs button:hover:not(:disabled), .subs li.current button { color: var(--accent); }
.subs li.current button { font-weight: 600; }
/* Within a chapter, a heading looks the same whether or not an audio file happens to start at it. */
.parts.grouped .subs { margin-left: 0; border-left: 0; padding-left: 0; }
.parts.grouped > li.major > .subs { padding-left: .9rem; }
.parts.grouped > li:not(.major) > .row button { font-size: .76rem; color: var(--muted); padding: .12rem .25rem; }
.parts.grouped > li:not(.major).current > .row button { color: var(--accent); }
.parts .row button { display: flex; justify-content: space-between; gap: .75rem; flex: 1; min-width: 0; text-align: left; padding: .3rem .25rem; background: none; border: 0; border-radius: 0; font-size: .82rem; line-height: 1.3; }
.parts .row button:hover:not(:disabled) { color: var(--accent); }
.parts .when { color: var(--muted); font-size: .74rem; font-weight: 400; font-variant-numeric: tabular-nums; white-space: nowrap; }
.parts li.current > .row button { color: var(--accent); font-weight: 600; }
h2.label { font-size: .8rem; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--muted); margin: 2rem 0 0; }
.transcript { display: flex; flex-direction: column; gap: .35rem; padding-bottom: 5rem; }
.seg { font-family: var(--read); font-size: 1.1rem; line-height: 1.6; margin: 0; padding: .4rem .75rem; border-left: 3px solid transparent; border-radius: 0 6px 6px 0; }
.seg.ready { cursor: pointer; }
.seg.ready:hover { background: var(--surface); }
.seg:not(.ready) { color: var(--muted); }
.seg.heading, .seg.title { font-family: var(--ui); font-weight: 600; font-size: 1.15rem; line-height: 1.3; margin-top: 1.25rem; }
.seg.figure { font-family: var(--ui); font-size: .98rem; background: var(--figure-wash); border-left-color: var(--figure); }
.seg.figure::before { content: "Described figure or table"; display: block; font-size: .72rem; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--figure); }
.seg.active { background: var(--accent-wash); border-left-color: var(--accent); }
.seg.figure.active { background: var(--figure-wash); border-left-color: var(--accent); }
</style>
</head>
<body>
<div class="layout">
<nav class="side" id="nav" aria-label="Parts">
  <div class="sidehead"><h2 class="label">Parts</h2><button id="navtop" type="button">&uarr; Top</button></div>
  <ol class="parts" id="parts"></ol>
</nav>
<div class="wrap intro">
  <header class="top">
    <a class="back" href="../../">&larr; All recordings</a>
    <h1 id="title">Loading</h1>
    <div class="meta"><span id="length"></span><a id="source" hidden></a></div>
    <div class="downloads"><a class="pill" id="full" hidden>&darr; Whole recording (MP3)</a><a class="pill" id="book" hidden title="For audiobook apps: chapters, remembered position">&darr; Audiobook (M4B)</a></div>
    <div class="job" id="job" hidden>
      <span id="jobtext"></span>
      <div class="bar"><span id="jobbar"></span></div>
    </div>
  </header>
</div>
<main>
<div class="player">
  <div class="wrap">
    <div id="playing">Nothing is ready to play yet</div>
    <audio id="audio" controls preload="metadata"></audio>
    <div class="browser" id="browser" hidden>
      <button id="toggle" type="button">Play</button>
      <span id="where"></span>
    </div>
    <div id="note" role="status"></div>
    <div class="controls">
      <button id="prev" type="button">Previous part</button>
      <button id="back" type="button">Back 15 s</button>
      <button id="fwd" type="button">Forward 30 s</button>
      <button id="next" type="button">Next part</button>
      <label for="speed">Speed
        <select id="speed">
          <option>0.8</option><option selected>1</option><option>1.15</option><option>1.3</option><option>1.5</option><option>1.75</option><option>2</option>
        </select>
      </label>
      <label for="voice">Voice
        <select id="voice"><option value="">Recorded narration</option></select>
      </label>
      <label for="follow"><input id="follow" type="checkbox" checked> Scroll with the audio</label>
    </div>
  </div>
</div>
<div class="wrap reading">
  <h2 class="label">Transcript (select a paragraph to play from there)</h2>
  <div class="transcript" id="transcript"></div>
</div>
</main>
</div>
<button id="top" type="button" hidden>&uarr; Top</button>
<script>
const $ = id => document.getElementById(id);
const audio = $('audio'), speed = $('speed'), follow = $('follow');
const STORE = 'reader-position:' + location.pathname;
const clock = s => {
  s = Math.floor(s);
  const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60), r = String(s % 60).padStart(2, '0');
  return h ? h + ':' + String(m).padStart(2, '0') + ':' + r : m + ':' + r;
};

let status = null;      // latest status.json
let shape = '';         // changes when the script itself changed, which forces a rebuild of the page
let rows = [];          // per part: {li, button, when, nodes}
let current = -1;       // part loaded in the audio element
let active = null;      // highlighted transcript node
let waiting = false;    // reached the end of a part whose successor is still converting

// The browser's own speech can stand in for the recording. It reads the transcript text, so it
// also works for parts that are not converted yet.
const synth = window.speechSynthesis;
const voiceSelect = $('voice');
let voices = [];
let browser = null;                         // chosen browser voice, or null for the recording
let spot = { part: 0, seg: 0, chunk: 0 };   // where the browser voice is
let speaking = false;
let turn = 0;                               // invalidates callbacks from cancelled speech
const playable = part => part.ready || !!browser;
// Sentence-sized pieces: some browsers cut off a long utterance.
const chunksOf = text => text.split(/(?<=[.!?]["'\u201d\u2019)\]]*)\s+(?=[A-Z"\u201c(])/);

const sidebar = matchMedia('(min-width: 64rem)');
addEventListener('scroll', () => { $('top').hidden = scrollY < 400; }, { passive: true });
const toTop = () => { scrollTo({ top: 0, behavior: 'smooth' }); $('nav').scrollTop = 0; };
$('top').addEventListener('click', toTop);
$('navtop').addEventListener('click', toTop);

let marked = '';        // part and heading currently highlighted in the outline
// Highlight the part, and the heading within it, that passage si of part pi falls under.
function mark(pi, si = 0) {
  if (!rows[pi]) return;
  const under = rows[pi].subs.filter(s => s.si <= si).pop();
  const key = pi + ':' + (under ? under.si : -1);
  if (key === marked) return;
  marked = key;
  rows.forEach((row, n) => {
    row.li.classList.toggle('current', n === pi);
    row.subs.forEach(s => s.li.classList.toggle('current', s === under));
  });
  // Scroll only the outline: scrollIntoView would move the page as well.
  const list = sidebar.matches ? $('nav') : $('parts');
  const box = list.getBoundingClientRect(), at = (under ? under.li : rows[pi].row).getBoundingClientRect();
  if (at.top < box.top || at.bottom > box.bottom) list.scrollTop += at.top - box.top - list.clientHeight / 3;
}

const slug = location.pathname.split('/').filter(Boolean).slice(-2, -1)[0] || 'recording';

function build() {
  $('parts').textContent = '';
  $('transcript').textContent = '';
  rows = status.parts.map((part, pi) => {
    const li = document.createElement('li');
    const button = document.createElement('button');
    button.type = 'button';
    const name = document.createElement('span');
    name.textContent = part.name;
    const when = document.createElement('span');
    when.className = 'when';
    button.append(name, when);
    button.addEventListener('click', () => browser ? speakFrom(pi, 0, 0, true) : play(pi, 0));
    const get = document.createElement('a');
    get.className = 'get';
    get.textContent = '\u2193';
    get.title = 'Download this part as MP3';
    get.hidden = true;
    const row = document.createElement('div');
    row.className = 'row';
    row.append(button, get);
    const list = document.createElement('ol');
    list.className = 'subs';
    li.classList.toggle('major', !!part.major);
    li.append(row, list);
    $('parts').append(li);
    const go = si => {
      const s = status.parts[pi];
      if (browser) speakFrom(pi, si, 0, true);
      else if (s.ready) play(pi, s.segments[si].start);
    };
    // The first heading names the part; the rest become its outline.
    const subs = part.segments.map((seg, si) => ({ seg, si }))
      .filter(x => x.seg.kind === 'heading' || x.seg.kind === 'title').slice(1)
      .map(({ seg, si }) => {
        const item = document.createElement('li');
        const jump = document.createElement('button');
        jump.type = 'button';
        jump.textContent = seg.text;
        jump.addEventListener('click', () => go(si));
        item.append(jump);
        list.append(item);
        return { si, li: item, button: jump };
      });
    const nodes = part.segments.map((seg, si) => {
      const p = document.createElement('p');
      p.className = 'seg ' + seg.kind;
      p.textContent = seg.text;
      p.addEventListener('click', () => go(si));
      p.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(si); } });
      $('transcript').append(p);
      return p;
    });
    return { li, row, button, when, get, subs, nodes };
  });
  $('parts').classList.toggle('grouped', status.parts.filter(p => p.major).length > 1);
}

function apply() {
  const next = status.parts.map(p => p.segments.length).join(',') + '|' + status.total;
  if (next !== shape) { shape = next; current = -1; active = null; marked = ''; build(); }
  document.title = status.title;
  $('title').textContent = status.title;
  if (status.source && /^https?:/.test(status.source)) {
    $('source').hidden = false; $('source').href = status.source; $('source').textContent = status.source;
  }
  $('full').hidden = !status.full;
  if (status.full) { $('full').href = status.full; $('full').download = slug + '.mp3'; }
  $('book').hidden = !status.book;
  if (status.book) { $('book').href = status.book; $('book').download = slug + '.m4b'; }

  const ready = status.parts.filter(p => p.ready);
  const seconds = ready.reduce((sum, p) => sum + p.duration, 0);
  $('length').textContent = clock(seconds) + (status.state === 'done' ? ' of audio' : ' of audio ready so far');
  const firstPending = status.parts.findIndex(p => !p.ready);
  status.parts.forEach((part, pi) => {
    const row = rows[pi];
    row.button.disabled = !playable(part);
    row.subs.forEach(s => { s.button.disabled = !playable(part); });
    row.get.hidden = !part.ready;
    if (part.ready) {
      row.get.href = part.file;
      row.get.download = slug + '-' + String(pi + 1).padStart(3, '0') + '.mp3';
      row.get.setAttribute('aria-label', 'Download ' + part.name + ' as MP3');
    }
    row.when.textContent = part.ready ? clock(part.duration)
      : pi === firstPending && status.state === 'running' ? 'converting ' + part.done + '/' + part.segments.length
      : 'waiting';
    row.nodes.forEach(n => { n.classList.toggle('ready', playable(part)); n.tabIndex = playable(part) ? 0 : -1; });
  });

  const job = $('job');
  const stale = status.state === 'running' && Date.now() / 1000 - status.updated > 900;
  job.hidden = status.state === 'done';
  job.classList.toggle('stalled', status.state !== 'running' || stale);
  $('jobbar').style.width = (100 * status.done / status.total).toFixed(1) + '%';
  const counts = status.done + ' of ' + status.total + ' passages converted, ' + ready.length + ' of ' + status.parts.length + ' parts ready to play.';
  $('jobtext').textContent =
    stale ? 'Conversion seems to have stopped. ' + counts
    : status.state === 'running' ? 'Converting now. ' + counts
    : status.state === 'failed' ? 'Conversion stopped with ' + status.failed + ' passages missing. Run it again to retry. ' + counts
    : 'Conversion was stopped before it finished. ' + counts;

  if (current < 0 && ready.length && !browser) restore();
  if (waiting && status.parts[current + 1] && status.parts[current + 1].ready) { waiting = false; play(current + 1, 0); }
  note();
  buttons();
}

function note() {
  $('note').textContent = waiting
    ? (status.state === 'running' ? 'The next part is still converting. It will start by itself when it is ready.'
                                  : 'The next part has not been converted.')
    : '';
}

function buttons() {
  $('prev').disabled = current <= 0;
  const after = status && status.parts[current + 1];
  $('next').disabled = !(after && playable(after));
}

function load(pi, t, autoplay) {
  const part = status.parts[pi];
  current = pi;
  waiting = false;
  mark(pi);
  $('playing').textContent = (pi + 1) + ' of ' + status.parts.length + ': ' + part.name;
  audio.src = part.file + '?' + part.key;
  audio.addEventListener('loadedmetadata', () => {
    audio.currentTime = t;
    audio.playbackRate = Number(speed.value);
    if (autoplay) audio.play().catch(() => { $('note').textContent = 'Press play to continue.'; });
  }, { once: true });
  audio.load();
  note();
  buttons();
}

function play(pi, t) {
  if (!status.parts[pi] || !status.parts[pi].ready) return;
  if (pi !== current) return load(pi, t, true);
  audio.currentTime = t;
  audio.play().catch(() => {});
}

function restore() {
  let saved = null;
  try { saved = JSON.parse(localStorage.getItem(STORE)); } catch (e) {}
  const ok = saved && status.parts[saved.part] && status.parts[saved.part].ready && status.parts[saved.part].key === saved.key;
  if (ok) load(saved.part, saved.time, false);
  else if (status.parts[0].ready) load(0, 0, false);
}

function setActive(node, scroll) {
  if (node === active) return;
  if (active) active.classList.remove('active');
  active = node;
  if (!node) return;
  node.classList.add('active');
  if (scroll && follow.checked) {
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    node.scrollIntoView({ block: 'center', behavior: calm ? 'auto' : 'smooth' });
  }
}

function remember(pi, key, time) {
  try { localStorage.setItem(STORE, JSON.stringify({ part: pi, key, time })); } catch (e) {}
}

function segmentAt(part, t) {
  return part.segments.findIndex((s, n) => t < (part.segments[n + 1] ? part.segments[n + 1].start : Infinity));
}

function tick() {
  if (current < 0 || browser) return;
  const part = status.parts[current], t = audio.currentTime;
  const si = segmentAt(part, t);
  setActive(audio.paused && t === 0 ? null : rows[current].nodes[si], !audio.paused);
  mark(current, si);
  remember(current, part.key, t);
}

function showBrowser() {
  const part = status.parts[spot.part];
  const before = status.parts.slice(0, spot.part).reduce((sum, p) => sum + p.segments.length, 0);
  $('toggle').textContent = speaking ? 'Pause' : 'Play';
  $('where').textContent = 'Passage ' + (before + spot.seg + 1) + ' of ' + status.total + ', read by this browser';
  $('playing').textContent = (spot.part + 1) + ' of ' + status.parts.length + ': ' + part.name;
  mark(spot.part, spot.seg);
  buttons();
}

function stopSpeaking() {
  turn++;
  if (synth) synth.cancel();
  speaking = false;
  if (browser) showBrowser();
}

function speakFrom(pi, si, ci, jump) {
  const part = status.parts[pi];
  if (!part || si < 0) return stopSpeaking();
  if (si >= part.segments.length) return speakFrom(pi + 1, 0, 0, jump);
  const pieces = chunksOf(part.segments[si].text);
  if (ci >= pieces.length) return speakFrom(pi, si + 1, 0, jump);
  spot = { part: pi, seg: si, chunk: ci };
  current = pi;
  const mine = ++turn;
  if (jump) synth.cancel();
  const say = new SpeechSynthesisUtterance(pieces[ci]);
  say.voice = browser;
  say.lang = browser.lang;
  say.rate = Number(speed.value);
  say.onend = () => { if (mine === turn) speakFrom(pi, si, ci + 1, false); };
  say.onerror = event => {
    if (mine !== turn || event.error === 'interrupted' || event.error === 'canceled') return;
    speaking = false;
    showBrowser();
    $('note').textContent = 'The browser could not speak with this voice.';
  };
  speaking = true;
  $('note').textContent = '';
  setActive(rows[pi].nodes[si], true);
  showBrowser();
  remember(pi, part.key, part.ready ? part.segments[si].start : 0);
  synth.speak(say);
}

function listVoices() {
  const all = synth.getVoices();
  const english = all.filter(v => /^en/i.test(v.lang));
  voices = english.length ? english : all;
  const chosen = voiceSelect.value;
  voiceSelect.length = 1;
  voices.forEach(v => voiceSelect.add(new Option('(browser) ' + v.name, v.name)));
  voiceSelect.value = voices.some(v => v.name === chosen) ? chosen : '';
}

function switchVoice() {
  if (!status) return;
  const chosen = voices.find(v => v.name === voiceSelect.value) || null;
  const wasPlaying = browser ? speaking : !audio.paused;
  let pi = Math.max(current, 0), si = 0;
  if (browser) { pi = spot.part; si = spot.seg; stopSpeaking(); }
  else if (current >= 0) { si = Math.max(0, segmentAt(status.parts[pi], audio.currentTime)); audio.pause(); }
  browser = chosen;
  audio.hidden = !!browser;
  $('browser').hidden = !browser;
  $('back').textContent = browser ? 'Previous passage' : 'Back 15 s';
  $('fwd').textContent = browser ? 'Next passage' : 'Forward 30 s';
  apply();
  if (browser) {
    spot = { part: pi, seg: si, chunk: 0 };
    current = pi;
    if (wasPlaying) speakFrom(pi, si, 0, true);
    else { setActive(rows[pi].nodes[si], false); showBrowser(); }
  } else if (status.parts[pi].ready) {
    load(pi, status.parts[pi].segments[si].start, wasPlaying);
  } else {
    current = -1;
    restore();
    $('note').textContent = 'That part has no recording yet, so the recording is back at your last recorded position.';
  }
}

audio.addEventListener('timeupdate', tick);
audio.addEventListener('seeked', tick);
audio.addEventListener('ended', () => {
  const after = status.parts[current + 1];
  if (!after) return;
  if (after.ready) play(current + 1, 0);
  else { waiting = true; note(); }
});
$('back').addEventListener('click', () => {
  if (!browser) { audio.currentTime = Math.max(0, audio.currentTime - 15); return; }
  if (spot.seg > 0) speakFrom(spot.part, spot.seg - 1, 0, true);
  else if (spot.part > 0) speakFrom(spot.part - 1, status.parts[spot.part - 1].segments.length - 1, 0, true);
});
$('fwd').addEventListener('click', () => {
  if (browser) speakFrom(spot.part, spot.seg + 1, 0, true);
  else audio.currentTime = audio.currentTime + 30;
});
$('prev').addEventListener('click', () => browser ? speakFrom(current - 1, 0, 0, true) : play(current - 1, 0));
$('next').addEventListener('click', () => browser ? speakFrom(current + 1, 0, 0, true) : play(current + 1, 0));
$('toggle').addEventListener('click', () => speaking ? stopSpeaking() : speakFrom(spot.part, spot.seg, spot.chunk, true));
voiceSelect.addEventListener('change', switchVoice);
if (synth) {
  listVoices();
  synth.addEventListener('voiceschanged', listVoices);
  addEventListener('pagehide', () => synth.cancel());
}
speed.addEventListener('change', () => {
  if (browser && speaking) speakFrom(spot.part, spot.seg, spot.chunk, true);
  audio.playbackRate = Number(speed.value);
  try { localStorage.setItem('reader-speed', speed.value); } catch (e) {}
});
try {
  const saved = localStorage.getItem('reader-speed');
  if (saved && [...speed.options].some(o => o.value === saved)) speed.value = saved;
} catch (e) {}

async function refresh() {
  try {
    const response = await fetch('status.json', { cache: 'no-store' });
    if (response.ok) { status = await response.json(); apply(); }
  } catch (e) {}
  setTimeout(refresh, status && status.state === 'running' ? 10000 : 60000);
}
refresh();
</script>
</body>
</html>
"""


def write_page(site: Path):
    site.mkdir(parents=True, exist_ok=True)
    (site / "index.html").write_text(PAGE)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    from paths import article_dir

    write_page(article_dir(sys.argv[1]) / "site")
    print(article_dir(sys.argv[1]) / "site" / "index.html")
