#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Convert article.md into a first-pass narration script with the text verbatim.

Usage: draft.py NAME

Writes script.json in the article's directory, one segment per line. Figures, tables and code blocks become
segments whose text starts with "TODO", which synth.py refuses until they are rewritten.
Footnotes are left out.
"""

import json
import re
import sys
from pathlib import Path

from paths import article_dir


def plain(text: str) -> str:
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    return re.sub(r"\*(.+?)\*", r"\1", text)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    outdir = article_dir(sys.argv[1])
    source = (outdir / "article.md").read_text()
    meta = dict(re.findall(r"<!-- (source|page title): (.*?) -->", source))
    body = re.sub(r"<!--.*?-->", "", source)

    levels = [len(m) for m in re.findall(r"^(#+) ", body, flags=re.M)]
    # The level that carries the chapters: the shallowest one used more than once.
    top = min((n for n in set(levels) if levels.count(n) > 1), default=0)
    segments = []
    seen_title = False
    for block in re.split(r"\n\s*\n", body):
        block = block.strip()
        if not block or block == "---":
            continue
        heading = re.match(r"(#+) (.*)", block)
        if heading:
            kind = "heading" if seen_title or len(heading[1]) > 1 else "title"
            seen_title = True
            segments.append({"kind": kind, "text": plain(heading[2]), **({"level": 1} if kind == "heading" and len(heading[1]) == top else {})})
        elif block.startswith("[[FOOTNOTE"):
            continue
        elif block.startswith("[[FIGURE"):
            segments.append({"kind": "figure", "text": "TODO describe: " + block})
        elif block.startswith("[[TABLE") or block.startswith("```"):
            segments.append({"kind": "figure", "text": "TODO narrate: " + block})
        elif re.match(r"(- |\d+\. )", block):
            for item in block.splitlines():
                segments.append({"kind": "text", "text": plain(re.sub(r"^\s*(- |\d+\. )", "", item)), "pause_after": 0.35})
            segments[-1].pop("pause_after")
        else:
            segments.append({"kind": "text", "text": plain(block.lstrip("> "))})

    lines = ",\n".join("    " + json.dumps(s, ensure_ascii=False) for s in segments)
    head = {"title": meta.get("page title", ""), "author": "", "source": meta.get("source", "")}
    out = "{\n" + "".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)},\n" for k, v in head.items())
    out += '  "segments": [\n' + lines + "\n  ]\n}\n"
    (outdir / "script.json").write_text(out)
    todo = sum(s["text"].startswith("TODO") for s in segments)
    print(f"{outdir / 'script.json'}: {len(segments)} segments, {todo} TODO")


if __name__ == "__main__":
    main()
