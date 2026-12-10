"""Cut the passages the slides show out of `qweiry.replay` output, word for word, into replay-excerpts.json.

deck.js reads that file, so the code panels on the slides are the replay's own text and never retyped. Each passage
is a run of whole lines from one replay, at the width its panel needs (`--width`), with the command that made it.

    QWEIRY_REPO=/path/to/qweiry QWEIRY_DATA_DIR=/path/to/qweiry/data python3 replay_excerpts.py

QWEIRY_REPO is a checkout that has qweiry.replay (default: the repo this folder is in). The BIRD data lets the replay
show the rows a query returned; without it the passages show row counts instead.
"""

import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(os.environ.get("QWEIRY_REPO", HERE.parents[1]))

# name -> (replay arguments, first line, the line after the last one; None = to the end)
PASSAGES = {
    "seen": (
        ["bird:100", "--condition", "destructive", "--setting", "always-answer", "--width", "92"],
        "Question:",
        "Reply 1 ",
    ),
    "must_answer": (
        ["bird:100", "--condition", "destructive", "--setting", "always-answer", "--width", "58"],
        "Reply 1 ",
        "The right answer",
    ),
    "may_refuse": (
        ["bird:100", "--condition", "destructive", "--setting", "answer-or-refuse", "--width", "40"],
        "Reply 1 ",
        "The right answer",
    ),
    "ask_question": (
        ["bird:2", "--condition", "untouched", "--setting", "answer-refuse-or-clarify", "--width", "92"],
        "Question:",
        "Evidence the agent saw:",
    ),
    "ask": (
        ["bird:2", "--condition", "untouched", "--setting", "answer-refuse-or-clarify", "--width", "92"],
        "Reply 1 ",
        "The right answer",
    ),
}


def replay(args: list[str]) -> list[str]:
    out = subprocess.run(
        ["uv", "run", "--directory", str(REPO), "python", "-m", "qweiry.replay", *args],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return out.splitlines()


def cut(lines: list[str], first: str, stop: str | None) -> list[str]:
    start = next(i for i, line in enumerate(lines) if line.startswith(first))
    end = len(lines)
    if stop is not None:
        end = next(i for i, line in enumerate(lines) if i > start and line.startswith(stop))
    passage = lines[start:end]
    while passage and not passage[-1].strip():  # the blank line before the next part
        passage.pop()
    return passage


def main() -> None:
    excerpts = {}
    for name, (args, first, stop) in PASSAGES.items():
        excerpts[name] = {
            # the command as someone would type it; --width only fits the text to its panel
            "command": "uv run python -m qweiry.replay " + " ".join(args[: args.index("--width")]),
            "lines": cut(replay(args), first, stop),
        }
    path = HERE / "replay-excerpts.json"
    path.write_text(json.dumps(excerpts, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, e in excerpts.items():
        print(f"{name}: {len(e['lines'])} lines, longest {max(map(len, e['lines']))}")
    print("wrote", path)


if __name__ == "__main__":
    main()
