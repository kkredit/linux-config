# Claude Code skills

Write your own [Claude Code skills](https://docs.claude.com/en/docs/claude-code/skills)
here. Each skill is a subdirectory containing a `SKILL.md` file (plus any
supporting scripts/assets), e.g.:

```
skills/
  my-skill/
    SKILL.md
    helper.sh
```

`file-install.sh` symlinks every immediate subdirectory of `skills/` into the
system-wide skill location, `~/.claude/skills/`. Because they are symlinks,
edits you make here take effect immediately — no reinstall needed.

## Skills

- `babysit-stack/`: iteratively drive a Graphite (`gt`) stack of PRs to green:
  fetch CI + reviewer/AI feedback, surface it as one-keystroke choices, fix /
  reply, resubmit, repeat. Built for low-typing, hands-off operation.
- `resolve/`: finish an in-progress gt restack, git rebase, or merge: detect
  which is underway, resolve the conflicts (asking when unclear), and run the
  matching continue command until done.
- `narrate/`: turn a web page into narrated audio (edge-tts voices, spoken
  descriptions of figures and tables) and play it through a local web player.
  `/narrate URL` converts a page; `/narrate` or `/narrate serve` only starts the
  player server on port 8765. Recordings are kept in `~/.local/share/narrate`.
  Needs `uv` and `ffmpeg`.
