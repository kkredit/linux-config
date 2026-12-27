#!/usr/bin/env python3
"""Check edited script parts for things that would be read aloud badly.

Usage: check.py PART.jsonl [PART.jsonl ...]
"""

import json
import re
import sys

KEYS = {"kind", "text", "rate", "pitch", "pause_before", "pause_after", "chapter", "volume", "voice", "level", "part"}
KINDS = ("title", "heading", "text", "figure")
LEFTOVERS = ("TODO", "$", "\\", "[[", "| ---")
MAX_WORDS = 230


def problems(line: str) -> list[str]:
    try:
        seg = json.loads(line)
    except ValueError as exc:
        return [f"invalid JSON: {exc}"]
    text = seg.get("text", "")
    found = [mark for mark in LEFTOVERS if mark in text]
    if set(seg) - KEYS:
        found.append(f"unknown keys {sorted(set(seg) - KEYS)}")
    if seg.get("kind") not in KINDS:
        found.append("bad kind")
    if not text.strip():
        found.append("empty text")
    if seg.get("kind") == "text" and len(text.split()) > MAX_WORDS:
        found.append(f"{len(text.split())} words, split it")
    if re.search(r"[_^{}]", text):
        found.append("leftover math markup")
    return found


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    bad = 0
    for path in sys.argv[1:]:
        with open(path) as handle:
            for n, line in enumerate(handle, 1):
                found = problems(line) if line.strip() else []
                if found:
                    bad += 1
                    print(f"{path} line {n}: {', '.join(found)}: {line.strip()[:70]}")
    print(f"{bad} problem lines" if bad else "OK")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
