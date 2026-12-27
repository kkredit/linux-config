"""Where narrated articles are kept."""

import os
from pathlib import Path


def home() -> Path:
    if os.environ.get("NARRATE_HOME"):
        return Path(os.environ["NARRATE_HOME"]).expanduser()
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "narrate"


def article_dir(name: str) -> Path:
    """A bare name is an article under home(); anything with a slash is used as a path."""
    return Path(name).expanduser() if "/" in name or name.startswith(".") else home() / name
