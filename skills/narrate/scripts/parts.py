#!/usr/bin/env python3
"""Split a long narration script into parts for parallel editing, and merge them back.

Usage: parts.py split NAME [MAX_WORDS]   writes parts/NN.jsonl in the article's directory, cutting at headings
       parts.py merge NAME               rebuilds script.json from the parts
"""

import json
import sys
from pathlib import Path

from paths import article_dir


def write_script(path: Path, head: dict, segments: list):
    lines = ",\n".join("    " + json.dumps(s, ensure_ascii=False) for s in segments)
    top = "".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)},\n" for k, v in head.items())
    path.write_text("{\n" + top + '  "segments": [\n' + lines + "\n  ]\n}\n")


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("split", "merge"):
        sys.exit(__doc__)
    outdir = article_dir(sys.argv[2])
    script = json.loads((outdir / "script.json").read_text())
    parts = outdir / "parts"
    if sys.argv[1] == "split":
        limit = int(sys.argv[3]) if len(sys.argv) > 3 else 8000
        parts.mkdir(exist_ok=True)
        groups, words = [[]], 0
        for seg in script["segments"]:
            if seg["kind"] == "heading" and words > limit:
                groups.append([])
                words = 0
            groups[-1].append(seg)
            words += len(seg["text"].split())
        for n, group in enumerate(groups, 1):
            path = parts / f"{n:02d}.jsonl"
            path.write_text("".join(json.dumps(s, ensure_ascii=False) + "\n" for s in group))
            todo = sum(s["text"].startswith("TODO") for s in group)
            print(f"{path}: {len(group)} segments, {sum(len(s['text'].split()) for s in group)} words, {todo} TODO")
    else:
        segments = []
        for path in sorted(parts.glob("*.jsonl")):
            segments += [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        head = {k: v for k, v in script.items() if k != "segments"}
        write_script(outdir / "script.json", head, segments)
        print(f"{outdir / 'script.json'}: {len(segments)} segments from {len(list(parts.glob('*.jsonl')))} parts")


if __name__ == "__main__":
    main()
