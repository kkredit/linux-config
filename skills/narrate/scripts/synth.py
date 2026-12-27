#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["edge-tts>=7"]
# ///
"""Turn a narration script (JSON) into audio, part by part, with a web player.

Usage: synth.py NAME [COPY_OF_FULL.mp3]

NAME is an article's short name under the narrate home directory (see paths.py), or the path of
a script.json. Segments are spoken in order. The script is cut into parts at headings, and each part becomes
SITE/audio/NNN.mp3 as soon as all of its segments are spoken, where SITE is the "site" directory
next to the script. SITE/status.json tracks progress for the player page. When everything is
done, SITE/full.mp3 holds the whole recording with chapter marks and SITE/book.m4b the same as an
audiobook file.

Script format:
{
  "title": "...", "author": "...", "source": "https://...",
  "voice": "en-US-AndrewMultilingualNeural",       (optional)
  "figure_voice": "en-US-AvaMultilingualNeural",   (optional)
  "segments": [
    {"kind": "title|heading|text|figure", "text": "...",
     "rate": "-5%", "pitch": "+2Hz", "volume": "+0%", "voice": "...",
     "pause_before": 0.8, "pause_after": 0.5, "chapter": "...", "level": 1, "part": true}
  ]
}
Only "text" is required in a segment; "kind" defaults to "text". "level": 1 marks a top-level heading, which starts a
new part; "part": true forces one anywhere.
"""

import array
import asyncio
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

import edge_tts

from paths import article_dir
from player import write_page

SAMPLE_RATE = 24000
DEFAULT_VOICE = "en-US-AndrewMultilingualNeural"
DEFAULT_FIGURE_VOICE = "en-US-AvaMultilingualNeural"
CONCURRENCY = 3
ATTEMPTS = 8
SILENCE_THRESHOLD = 300
EDGE_PADDING = 0.03
# A part ends at the first heading after this many words, so the first audio is ready within minutes.
PART_WORDS = 800
# A top-level heading starts a new part unless the current one is shorter than this.
PART_WORDS_MIN = 150
PART_WORDS_HARD = 4000
# aiohttp ignores proxy environment variables for the websocket unless told explicitly.
PROXY = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")

# kind -> (rate, pitch, pause_before, pause_after)
KIND_DEFAULTS = {
    "title": ("-6%", "+0Hz", 0.3, 1.1),
    "heading": ("-6%", "+0Hz", 1.1, 0.6),
    "text": ("+0%", "+0Hz", 0.0, 0.55),
    "figure": ("-2%", "+0Hz", 0.9, 0.9),
}


def resolve(seg: dict, script: dict) -> dict:
    kind = seg.get("kind", "text")
    if kind not in KIND_DEFAULTS:
        sys.exit(f"unknown segment kind: {kind!r}")
    rate, pitch, before, after = KIND_DEFAULTS[kind]
    voice = script.get("voice", DEFAULT_VOICE)
    if kind == "figure":
        voice = script.get("figure_voice", DEFAULT_FIGURE_VOICE)
    return {
        "kind": kind,
        "text": seg["text"].strip(),
        "voice": seg.get("voice", voice),
        "rate": seg.get("rate", rate),
        "pitch": seg.get("pitch", pitch),
        "volume": seg.get("volume", "+0%"),
        "pause_before": seg.get("pause_before", before),
        "pause_after": seg.get("pause_after", after),
        "chapter": seg.get("chapter"),
        "part": bool(seg.get("part")),
        "major": kind == "title" or seg.get("level") == 1,
    }


def cache_path(seg: dict, cache: Path) -> Path:
    key = json.dumps([seg[k] for k in ("text", "voice", "rate", "pitch", "volume")])
    return cache / (hashlib.sha256(key.encode()).hexdigest()[:20] + ".mp3")


def plan_parts(segments: list[dict], paths: list[Path]) -> list[dict]:
    parts, words = [], 0
    for i, seg in enumerate(segments):
        opens = seg["kind"] in ("title", "heading") or bool(seg["chapter"])
        chapter_start = seg["major"] and words >= PART_WORDS_MIN
        if not parts or seg["part"] or chapter_start or (opens and words >= PART_WORDS) or words >= PART_WORDS_HARD:
            parts.append({"name": None, "indexes": [], "major": seg["major"]})
            words = 0
        part = parts[-1]
        if part["name"] is None and opens:
            part["name"] = seg["chapter"] or seg["text"]
        part["indexes"].append(i)
        words += len(seg["text"].split())
    for n, part in enumerate(parts, 1):
        part["name"] = part["name"] or f"Part {n}"
        part["file"] = f"audio/{n:03d}.mp3"
        shape = [(paths[i].name, segments[i]["pause_before"], segments[i]["pause_after"]) for i in part["indexes"]]
        part["key"] = hashlib.sha256(json.dumps(shape).encode()).hexdigest()[:16]
        part["ready"] = False
        part["building"] = False
        part["duration"] = 0.0
        part["times"] = []
    return parts


async def speak(seg: dict, path: Path):
    for attempt in range(ATTEMPTS):
        # Checked on every attempt: an identical segment elsewhere shares this file.
        if path.exists() and path.stat().st_size > 0:
            return
        try:
            tts = edge_tts.Communicate(
                seg["text"], seg["voice"], rate=seg["rate"], pitch=seg["pitch"], volume=seg["volume"], proxy=PROXY
            )
            tmp = path.with_suffix(f".{id(seg)}.part")
            await tts.save(str(tmp))
            tmp.rename(path)
            return
        except Exception as exc:
            if attempt == ATTEMPTS - 1:
                raise RuntimeError(f"TTS failed for segment starting {seg['text'][:50]!r}: {exc}") from exc
            # The service drops connections when it is busy or throttling; back off up to a minute.
            await asyncio.sleep(min(60, 3 * 2**attempt))


def decode_trimmed(path: Path) -> array.array:
    """Decode to mono PCM and strip edge silence so pauses are set only by the script."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(SAMPLE_RATE), "-"],
        check=True, capture_output=True,
    ).stdout
    pcm = array.array("h")
    pcm.frombytes(raw)
    pad = int(EDGE_PADDING * SAMPLE_RATE)
    start = next((i for i, s in enumerate(pcm) if abs(s) > SILENCE_THRESHOLD), 0)
    end = next((i for i in range(len(pcm) - 1, -1, -1) if abs(pcm[i]) > SILENCE_THRESHOLD), len(pcm) - 1)
    return pcm[max(0, start - pad): min(len(pcm), end + pad)]


def silence(seconds: float) -> array.array:
    return array.array("h", bytes(2 * int(seconds * SAMPLE_RATE)))


def mp3_duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return float(out.strip())


def build_part(part: dict, segments: list[dict], paths: list[Path], site: Path):
    pcm = silence(0.3)
    times = []
    for n, i in enumerate(part["indexes"]):
        if n > 0:
            pcm.extend(silence(max(segments[i - 1]["pause_after"], segments[i]["pause_before"])))
        start = len(pcm) / SAMPLE_RATE
        pcm.extend(decode_trimmed(paths[i]))
        times.append([round(start, 2), round(len(pcm) / SAMPLE_RATE, 2)])
    pcm.extend(silence(max(0.8, segments[part["indexes"][-1]]["pause_after"])))
    dest = site / part["file"]
    tmp = dest.with_suffix(".tmp.mp3")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", "pipe:0",
         "-c:a", "libmp3lame", "-b:a", "64k", str(tmp)],
        input=pcm.tobytes(), check=True,
    )
    tmp.rename(dest)
    part["times"] = times
    part["duration"] = round(mp3_duration(dest), 2)
    part["ready"] = True


def ffescape(text: str) -> str:
    for ch in "\\=;#\n":
        text = text.replace(ch, " " if ch == "\n" else "\\" + ch)
    return text


def build_full(script: dict, parts: list[dict], segments: list[dict], site: Path, cache: Path):
    """Join the part files without re-encoding and add chapter marks at every heading."""
    listing = cache / "concat.txt"
    listing.write_text("".join(f"file '{(site / p['file']).resolve()}'\n" for p in parts))
    marks, offset = [], 0.0
    for part in parts:
        for i, (start, _) in zip(part["indexes"], part["times"]):
            seg = segments[i]
            if seg["chapter"] or seg["kind"] in ("title", "heading"):
                marks.append((offset + start, seg["chapter"] or seg["text"]))
        offset += part["duration"]
    meta = [";FFMETADATA1"]
    for key, field in (("title", "title"), ("author", "artist"), ("source", "comment")):
        if script.get(key):
            meta.append(f"{field}={ffescape(script[key])}")
    for n, (start, name) in enumerate(marks):
        end = marks[n + 1][0] if n + 1 < len(marks) else offset
        meta += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(start * 1000)}", f"END={int(end * 1000)}",
                 f"title={ffescape(name)}"]
    meta_path = cache / "meta.txt"
    meta_path.write_text("\n".join(meta) + "\n")
    tmp = site / "full.tmp.mp3"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(meta_path),
         "-map_metadata", "1", "-map_chapters", "1", "-c", "copy", str(tmp)],
        check=True,
    )
    tmp.rename(site / "full.mp3")
    return offset, len(marks)


def build_book(script: dict, site: Path):
    """The whole recording as an M4B, which audiobook apps play with chapters and a remembered position."""
    tmp = site / "book.tmp.m4b"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(site / "full.mp3"), "-map", "0:a", "-map_chapters", "0",
         "-map_metadata", "0", "-c:a", "aac", "-b:a", "64k", "-ac", "1",
         "-metadata", f"album={script.get('title') or 'Narrated article'}", "-metadata", "genre=Audiobook",
         "-metadata", "media_type=2", "-movflags", "+faststart", str(tmp)],
        check=True,
    )
    tmp.rename(site / "book.m4b")


async def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    script_path = Path(sys.argv[1]) if sys.argv[1].endswith(".json") else article_dir(sys.argv[1]) / "script.json"
    script = json.loads(script_path.read_text())
    segments = [resolve(s, script) for s in script["segments"] if s.get("text", "").strip()]
    todo = [s["text"][:70] for s in segments if s["text"].startswith("TODO")]
    if todo:
        sys.exit("unwritten segments:\n  " + "\n  ".join(todo))

    cache = script_path.parent / ".tts-cache"
    site = script_path.parent / "site"
    (site / "audio").mkdir(parents=True, exist_ok=True)
    cache.mkdir(exist_ok=True)
    paths = [cache_path(s, cache) for s in segments]
    parts = plan_parts(segments, paths)
    part_of = {i: part for part in parts for i in part["indexes"]}
    done = [False] * len(segments)
    failed: list[str] = []

    status_path = site / "status.json"
    try:
        before = json.loads(status_path.read_text())
        previous = {p["file"]: p for p in before["parts"]}
    except (OSError, ValueError, KeyError):
        before, previous = {}, {}
    # The audiobook takes minutes to encode for a long recording, so it is kept while nothing in it changed.
    book = site / "book.m4b"
    book_key = hashlib.sha256(
        json.dumps([[p["key"] for p in parts], script.get("title"), script.get("author")]).encode()
    ).hexdigest()[:16]
    if before.get("book_key") != book_key:
        book.unlink(missing_ok=True)
    wanted = {p["file"] for p in parts}
    for stale in list((site / "audio").glob("*.mp3")) + [site / "full.mp3"]:
        if stale.exists() and str(stale.relative_to(site)) not in wanted:
            stale.unlink()
    for part in parts:
        old = previous.get(part["file"])
        if old and old.get("key") == part["key"] and old.get("ready") and (site / part["file"]).exists():
            part.update(ready=True, duration=old["duration"], times=[[s["start"], s["end"]] for s in old["segments"]])
            for i in part["indexes"]:
                done[i] = True

    def write_status(state: str):
        data = {
            "title": script.get("title") or "Narrated article",
            "author": script.get("author", ""),
            "source": script.get("source", ""),
            "state": state,
            "updated": int(time.time()),
            "done": sum(done),
            "total": len(segments),
            "failed": len(failed),
            "full": "full.mp3" if (site / "full.mp3").exists() else None,
            "book": "book.m4b" if book.exists() else None,
            "book_key": book_key,
            "parts": [
                {
                    "name": p["name"], "major": p["major"], "file": p["file"], "key": p["key"], "ready": p["ready"],
                    "duration": p["duration"], "done": sum(done[i] for i in p["indexes"]),
                    "segments": [
                        {"kind": segments[i]["kind"], "text": segments[i]["text"],
                         **({"start": p["times"][n][0], "end": p["times"][n][1]} if p["ready"] else {})}
                        for n, i in enumerate(p["indexes"])
                    ],
                }
                for p in parts
            ],
        }
        tmp = status_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False))
        tmp.rename(status_path)

    write_page(site)
    write_status("running")
    queue = deque(i for i in range(len(segments)) if not done[i])
    spoken = 0

    async def worker():
        nonlocal spoken
        while queue:
            i = queue.popleft()
            try:
                await speak(segments[i], paths[i])
            except Exception as exc:
                failed.append(str(exc))
                write_status("running")
                continue
            done[i] = True
            spoken += 1
            if spoken % 25 == 0:
                print(f"spoken {sum(done)}/{len(segments)}", flush=True)
            part = part_of[i]
            if all(done[j] for j in part["indexes"]) and not part["ready"] and not part["building"]:
                part["building"] = True
                await asyncio.to_thread(build_part, part, segments, paths, site)
                print(f"ready: {part['file']}  {part['name'][:60]}", flush=True)
            write_status("running")

    state = "stopped"
    try:
        await asyncio.gather(*(worker() for _ in range(CONCURRENCY)))
        if failed:
            state = "failed"
            sys.exit(f"{len(failed)} of {len(segments)} segments failed; run again to retry them.\nfirst error: {failed[0]}")
        total, marks = await asyncio.to_thread(build_full, script, parts, segments, site, cache)
        if not book.exists():
            write_status("running")
            await asyncio.to_thread(build_book, script, site)
        state = "done"
        if len(sys.argv) == 3:
            shutil.copyfile(site / "full.mp3", sys.argv[2])
        print(f"{site / 'full.mp3'}: {int(total) // 60}m{int(total) % 60:02d}s, {len(segments)} segments, "
              f"{len(parts)} parts, {marks} chapters")
    finally:
        write_status(state)


def run():
    loop = asyncio.new_event_loop()
    task = loop.create_task(main())
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, task.cancel)
    try:
        loop.run_until_complete(task)
    except asyncio.CancelledError:
        sys.exit("stopped; run again to continue")


if __name__ == "__main__":
    run()
