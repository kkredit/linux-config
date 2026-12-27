---
name: narrate
description: >-
  Turn a web page into narrated audio with spoken descriptions of its figures
  and tables, played through a local web player. Use when the user gives a URL
  and asks for audio or a reading, or says /narrate URL. With no argument, or
  "serve", "stop" or "status", it only manages the local player server.
---

# Narrate a web page

`S` below stands for the `scripts` directory inside this skill's base directory (`~/.claude/skills/narrate/scripts` in a normal install). Write the full path in commands.

Articles are kept in `~/.local/share/narrate/<name>/`, or under `$NARRATE_HOME` if that is set. The scripts take the article's `<name>`, a short name made from the URL, and find the directory themselves.

## What was asked

- **No argument, or `serve`:** run `python3 S/serve.py start`, give the user the addresses it prints, and stop there. It leaves a server running in the background on port 8765 and does nothing if one is already up. The first page lists every article, including ones still converting.
- **`stop` or `status`:** run `python3 S/serve.py stop` or `python3 S/serve.py status` and report what it says.
- **A URL:** narrate it, following the rest of this file.

## Narrating a page

**Model.** Do not run this on Fable. Use the smallest model that can do the job: Haiku for a page that is only text, Sonnet when figures or tables need careful reading. If the session is on a larger model, hand the script editing (step 3) to a subagent on the smaller one and only run the commands yourself.

1. `uv run S/fetch.py URL <name>` writes `article.md` and saves images to `figures/`.
2. `uv run S/draft.py <name>` writes `script.json` with the article text verbatim, one segment per line.
3. Edit `script.json` (rules below).
4. `python3 S/serve.py start`. The user listens through this local server, not a published page.
5. Start `uv run S/synth.py <name>` in the background and give the user `http://<address from step 4>:8765/<name>/site/` straight away. They do not have to wait for it to finish:
   - Segments are spoken in order, start to finish.
   - The script is cut into parts at headings (a new part at every top-level heading, and otherwise at the first heading after about 800 words). Each part becomes `site/audio/NNN.mp3` and is playable as soon as its segments are done.
   - `site/status.json` records progress. The player page reads it every few seconds, shows the job as converting, lists which parts are ready, and moves on to the next part by itself when it is.
   - When everything is spoken, `site/full.mp3` holds the whole recording with chapter marks and `site/book.m4b` the same as an audiobook file. The player page has download buttons for both. Pass a second argument to `synth.py` to copy it elsewhere.
   - The player's Voice menu can also read the transcript with one of the browser's own voices, which works for parts that are not converted yet.
6. Spoken segments are cached in `.tts-cache` in the article's directory and finished parts are kept, so a re-run only does what is missing or changed. The speech service throttles: expect anything from three times real time down to slower than real time, and expect some segments to fail on a long job. `synth.py` exits non-zero when any did; run it again until it reports the full recording. For a long job, wrap it in a loop that retries a few times with a pause between passes.

Needs `uv`, `python3` and `ffmpeg` on the path. The speech service is reached through `HTTPS_PROXY` when that is set.

## Editing the script

Read `article.md` first and compare it with the page if anything looks missing. Then:

- **Keep the author's words.** Change text only where it would be read aloud badly: numbered lists in parentheses ("(1) ... (2)" becomes "first, ... second,"), symbols and units, citations in brackets, URLs, abbreviations the voice would mangle. Delete leftover page chrome (share buttons, "read more" links).
- **Figures.** Each `TODO describe` segment names a file in `figures/`. Look at the image with the Read tool, then replace the text with a description that starts with the callout "Figure N." followed by the caption title if there is one. Say what kind of figure it is, what the axes or parts are, and the main thing it shows, with the two or three numbers that matter. Aim for 40 to 90 words. End with "End of figure." so the listener knows the article has resumed. A figure with no file (drawn by script) gets a description from its caption and the surrounding text, and says the image was not available.
- **Tables.** Each `TODO narrate` segment holds the table as markdown. Open with "Table." and the caption, name the columns, then read small tables row by row and summarise large ones. End with "End of table."
- **Code blocks.** Say what the code does in a sentence; do not read it out.
- **Long paragraphs.** Split a paragraph of more than about 150 words into two or three segments where the argument turns, with `"pause_after": 0.35` on all but the last part.
- **Delivery.** Segment defaults are set by `kind` in `synth.py`. Override per segment only where the text calls for it, and keep the changes small so the voice stays consistent: `rate` within ±6%, `pitch` within ±2Hz. Typical uses are a slower rate for a caveat or a conclusion, a slightly raised pitch and a longer `pause_after` for a question the next section answers.
- Set the top-level `title` and `author`. Add `"chapter": "..."` to a segment to start a chapter mark there; headings get one automatically.
- Keep `"level": 1` on the headings that have it. It marks the document's main divisions, which is where the audio is cut into parts. If you rewrite or merge a heading line, carry the key over.

- **Math.** Formulas arrive as TeX between dollar signs. Write them as they would be said ("phi equals 0.001", "C sub F"). Replace one that cannot be followed by ear with a sentence on what it computes.
- **Citations and footnotes.** `fetch.py` drops parenthetical citations and `draft.py` leaves footnotes out (they stay in `article.md`). Remove pointers to them, such as "(see Footnote 68)", and delete a trailing "References" heading.
- **Headings with numbers.** "3 Title" becomes "Chapter 3. Title"; "3.2 Title" becomes "Section 3.2. Title".

When the script is edited, `python3 S/check.py FILE` (a `.jsonl` part, or run it on each part before merging) reports leftover TODOs, TeX, markdown and over-long segments.

## Long documents

Over about 10,000 words, edit in parallel:

1. `python3 S/parts.py split <name>` cuts `script.json` at headings into `parts/NN.jsonl` in the article's directory, one segment per line.
2. Start one subagent per part on the smaller model, all in one message. Give each the full path of its part and of `S/check.py`, the rules in this file, and any instruction that applies to the whole document (how to read the front matter, which sections to drop). Each runs `check.py` on its part and reports what it did with every figure, table and summarised formula, plus anything in the source that looked broken.
3. `python3 S/parts.py merge <name>` rebuilds `script.json`. Read a sample of the math and figure segments before synthesis.

The voice cannot stress single words, so drop emphasis rather than trying to fake it by splitting a sentence.

Figure and table segments use a second voice (`figure_voice`) so the listener can hear they are outside the article text. `uv run --with edge-tts edge-tts --list-voices` lists the alternatives.
