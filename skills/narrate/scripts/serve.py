#!/usr/bin/env python3
"""Serve the narrated articles with a listing page.

Usage: serve.py [start|stop|status|run] [PORT] [BIND]     (defaults: start, 8765, 0.0.0.0)

start   leave a server running in the background, unless one already is, and print its addresses
stop    stop the background server
status  say whether one is running
run     serve in the foreground
"""

import html
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from paths import home

ROOT = home()
PID_FILE = ROOT / ".server.pid"
LOG_FILE = ROOT / ".server.log"
SERVER_NAME = "narrate"


# Same palette and type as the player page (player.py).
LISTING = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="60">
<title>Narrated articles</title>
<link rel="icon" href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='.9em' font-size='90'>&#128266;</text></svg>">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&display=swap" rel="stylesheet">
<style>
:root {
  --paper: #f3f5f6; --surface: #ffffff; --ink: #17232b; --muted: #5c6b75; --rule: #d5dce1;
  --accent: #0b6b74; --accent-wash: #dff0f1; --figure: #8a5a12;
  --ui: "IBM Plex Sans", system-ui, sans-serif; --read: "Source Serif 4", Georgia, serif;
}
@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --paper: #10181d; --surface: #18232a; --ink: #e4ebef; --muted: #94a3ad; --rule: #2b3941;
    --accent: #5cc5cf; --accent-wash: #173238; --figure: #e0ae5b;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink); font-family: var(--ui); line-height: 1.5; }
.wrap { max-width: 44rem; margin: 0 auto; padding: 2rem 1.25rem 4rem; }
h1 { font-family: var(--read); font-weight: 600; font-size: 1.7rem; line-height: 1.2; margin: 0 0 1.25rem; }
ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: .6rem; }
li a { display: flex; flex-direction: column; gap: .3rem; padding: .85rem 1rem; background: var(--surface); border: 1px solid var(--rule);
  border-left: 3px solid var(--accent); border-radius: 0 6px 6px 0; color: inherit; text-decoration: none; }
li a:hover { background: var(--accent-wash); }
li a:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
li.stalled a { border-left-color: var(--figure); }
.name { font-family: var(--read); font-size: 1.15rem; font-weight: 600; line-height: 1.3; text-wrap: balance; }
.detail { font-size: .88rem; color: var(--muted); font-variant-numeric: tabular-nums; }
li.stalled .detail { color: var(--figure); }
.bar { height: 6px; background: var(--rule); border-radius: 3px; overflow: hidden; }
.bar span { display: block; height: 100%; background: var(--accent); }
li.stalled .bar span { background: var(--figure); }
li.empty { color: var(--muted); }
</style>
</head>
<body>
<div class="wrap">
  <h1>Narrated articles</h1>
  <ul>__ITEMS__</ul>
</div>
</body>
</html>
"""


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".m4b": "audio/mp4"}

    def do_GET(self):
        if self.path.split("?")[0] == "/":
            return self.listing()
        super().do_GET()

    def listing(self):
        items = []
        for page in sorted(ROOT.glob("*/site/index.html")):
            slug = page.parent.parent.name
            title, detail, state = slug, "", "done"
            try:
                status = json.loads((page.parent / "status.json").read_text())
                title = status.get("title") or slug
                parts = status["parts"]
                ready = [p for p in parts if p["ready"]]
                seconds = int(sum(p["duration"] for p in ready))
                length = f"{seconds // 3600} h {seconds % 3600 // 60:02d} min" if seconds >= 3600 else f"{seconds // 60} min"
                if status["state"] == "running" and time.time() - status["updated"] < 900:
                    state, detail = "running", f"Converting now: {len(ready)} of {len(parts)} parts ready, {length} so far"
                elif status["state"] != "done":
                    state, detail = "stalled", f"Unfinished: {len(ready)} of {len(parts)} parts ready, {length} so far"
                else:
                    detail = f"{length} of audio"
                share = 100 * status["done"] / max(1, status["total"])
            except (OSError, ValueError, KeyError):
                share = 100
            bar = "" if state == "done" else f'<div class="bar"><span style="width:{share:.1f}%"></span></div>'
            items.append(
                f'<li class="{state}"><a href="/{html.escape(slug)}/site/"><span class="name">{html.escape(title)}</span>'
                f'<span class="detail">{html.escape(detail)}</span>{bar}</a></li>'
            )
        body = LISTING.replace("__ITEMS__", "".join(items) or '<li class="empty">Nothing here yet.</li>').encode()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_head(self):
        """Answer byte-range requests so the browser can seek within the audio."""
        match = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        path = Path(self.translate_path(self.path))
        if not match or not path.is_file() or not any(match.groups()):
            return super().send_head()
        size = path.stat().st_size
        first, last = match.groups()
        if first:
            start, end = int(first), min(int(last), size - 1) if last else size - 1
        else:
            start, end = max(0, size - int(last)), size - 1
        if start > end or start >= size:
            self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
            return None
        handle = path.open("rb")
        handle.seek(start)
        self.range_left = end - start + 1
        self.send_response(HTTPStatus.PARTIAL_CONTENT)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(self.range_left))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        return handle

    def copyfile(self, source, outputfile):
        left = getattr(self, "range_left", None)
        if left is None:
            return super().copyfile(source, outputfile)
        self.range_left = None
        while left > 0:
            chunk = source.read(min(65536, left))
            if not chunk:
                break
            outputfile.write(chunk)
            left -= len(chunk)

    def log_request(self, code="-", size="-"):
        """Open player pages poll every few seconds, so only errors are logged."""

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


def ours(port: int) -> bool | None:
    """True if this server answers on the port, False if something else does, None if nothing does."""
    try:
        # No proxy: a proxy from the environment would be asked to fetch its own localhost.
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with direct.open(f"http://127.0.0.1:{port}/", timeout=3) as reply:
            return reply.headers.get("Server", "").startswith(SERVER_NAME)
    except urllib.error.HTTPError:
        return False
    except OSError:
        with socket.socket() as probe:
            probe.settimeout(1)
            return False if probe.connect_ex(("127.0.0.1", port)) == 0 else None


def lan_address() -> str | None:
    """The address other machines reach this one on. Connecting a UDP socket sends nothing."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
    except OSError:
        return None


def addresses(port: int) -> str:
    hosts = ["localhost"] + ([lan_address()] if lan_address() else [])
    return "\n".join(f"  http://{host}:{port}/" for host in hosts)


def start(port: int, bind: str):
    state = ours(port)
    if state is False:
        sys.exit(f"port {port} is in use by another program; pass a different port")
    if state is None:
        with LOG_FILE.open("ab") as log:
            child = subprocess.Popen(
                [sys.executable, __file__, "run", str(port), bind],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True,
            )
        for _ in range(50):
            if ours(port):
                break
            if child.poll() is not None:
                sys.exit(f"server exited at once; see {LOG_FILE}")
            time.sleep(0.1)
        else:
            sys.exit(f"server did not answer on port {port}; see {LOG_FILE}")
        PID_FILE.write_text(f"{child.pid} {port}\n")
        print(f"started, serving {ROOT}")
    else:
        print(f"already running, serving {ROOT}")
    print(addresses(port))


def stop():
    try:
        pid, port = map(int, PID_FILE.read_text().split())
    except (OSError, ValueError):
        sys.exit("no background server recorded")
    PID_FILE.unlink()
    if not ours(port):
        sys.exit("it was not running")
    os.kill(pid, signal.SIGTERM)
    print("stopped")


def run(port: int, bind: str):
    os.chdir(ROOT)
    Handler.server_version = SERVER_NAME
    server = ThreadingHTTPServer((bind, port), partial(Handler, directory=str(ROOT)))
    print(f"serving {ROOT} on http://{bind}:{port}/", flush=True)
    server.serve_forever()


def main():
    args = sys.argv[1:]
    command = args.pop(0) if args and not args[0].isdigit() else "start"
    port = int(args[0]) if args else 8765
    bind = args[1] if len(args) > 1 else "0.0.0.0"
    ROOT.mkdir(parents=True, exist_ok=True)
    if command == "start":
        start(port, bind)
    elif command == "run":
        run(port, bind)
    elif command == "stop":
        stop()
    elif command == "status":
        if ours(port):
            print(f"running, serving {ROOT}\n{addresses(port)}")
        else:
            sys.exit("not running")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
