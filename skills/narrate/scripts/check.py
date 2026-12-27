import json, re, sys
bad = 0
keys = {"kind", "text", "rate", "pitch", "pause_before", "pause_after", "chapter", "volume", "voice", "level", "part"}
for n, line in enumerate(open(sys.argv[1]), 1):
    try:
        seg = json.loads(line)
    except ValueError as exc:
        print(f"line {n}: invalid JSON: {exc}"); bad += 1; continue
    text = seg.get("text", "")
    problems = [p for p in ("TODO", "$", "\\", "[[", "| ---") if p in text]
    if set(seg) - keys: problems.append(f"unknown keys {set(seg) - keys}")
    if seg.get("kind") not in ("title", "heading", "text", "figure"): problems.append("bad kind")
    if not text.strip(): problems.append("empty text")
    if seg.get("kind") == "text" and len(text.split()) > 230: problems.append(f"{len(text.split())} words, split it")
    if re.search(r"[_^{}]", text): problems.append("leftover math markup")
    if problems:
        print(f"line {n}: {', '.join(problems)}: {text[:60]!r}"); bad += 1
print("OK" if not bad else f"{bad} problem lines")
sys.exit(1 if bad else 0)
