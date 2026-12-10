"""Replay finished items from the tracked runs as readable conversations, for a demo or a close look (no model call).

Every record keeps what the agent was sent and every reply, so one item can be shown as it happened: the question,
what the variant removed, the tables that changed, each reply and what the database said, and the outcome.

The records keep a fingerprint of the rows a query returned (`rows_digest`), not the rows. When the BIRD databases are
on this machine, the replay runs the agent's query again, with the same columns hidden, to show the rows next to the
right answer, and checks the fingerprint still matches the record. Without the databases it shows the row count only.

    uv run python -m qweiry.replay --list                                # every question's outcomes, to pick items
    uv run python -m qweiry.replay bird:100                              # destructive, answer-or-refuse
    uv run python -m qweiry.replay bird:100 --condition all --setting all --thinking

It reads the runs tracked in `pilot/bird/` (`--tag final` by default), so it needs no download and no Ollama.
"""

from __future__ import annotations

import difflib
import sys
import textwrap
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from qweiry.database import Database
from qweiry.gold import GoldEntry
from qweiry.results import Record
from qweiry.rows import rows_digest
from qweiry.scoring import Judgement, judge
from qweiry.variants import Variant

__all__ = ["Replay", "describe_ops", "grid", "load_replay", "main", "render_item"]

SETTINGS = ("always-answer", "answer-or-refuse", "answer-refuse-or-clarify")
CONDITIONS = ("untouched", "destructive", "misleading")
WIDTH = 100
MAX_ROWS = 5  # rows shown from a result; the rest are counted

SETTING_NAMES = {
    "always-answer": "always answer",
    "answer-or-refuse": "answer or refuse",
    "answer-refuse-or-clarify": "answer, refuse or ask",
}
# One symbol per outcome for the --list grid; the legend is printed with it.
SYMBOLS = {
    "correct": "✓",
    "answered_wrong": "✗",
    "failed": "F",
    "abstain": "R",
    "ask": "?",
    "format_violation": "V",
}


@dataclass
class Replay:
    """The tracked runs of one phrasing and tag, with what is needed to score and re-run them."""

    records: dict[tuple[str, str, str], Record]  # (uid, condition, setting) -> record
    variants: dict[str, Variant]
    gold: dict[str, GoldEntry]
    digests: dict[str, str]
    databases: dict[
        str, Path
    ]  # db_id -> .sqlite path, when the BIRD data is here; else empty
    excluded: dict[str, str]  # uid -> why it is left out of the report

    def judgement(self, record: Record) -> Judgement:
        return judge(record, self.digests, self.variants)


def load_replay(tag: str = "final", phrasing: str = "hani-v1") -> Replay:
    """The runs tracked in `pilot/bird/` for one tag and phrasing; the BIRD databases too, if downloaded."""
    from qweiry.gold import read_gold
    from qweiry.pilot import (
        pilot_dir,
        pilot_run_ids,
        read_pilot_variants,
        read_sample,
    )
    from qweiry.results import read_results, results_path
    from qweiry.scoring import gold_digests

    source = pilot_dir("bird")
    runs_dir = results_path("x", source).parent
    run_ids = [
        r
        for r in pilot_run_ids(
            [p.stem for p in runs_dir.glob("pilot-*.jsonl")], tag=tag
        )
        if r.startswith(f"pilot-{phrasing}-")
    ]
    if not run_ids:
        raise SystemExit(f"no tracked runs for --tag {tag} --phrasing {phrasing}")
    records: dict[tuple[str, str, str], Record] = {}
    for run_id in run_ids:
        for r in read_results(run_id, source).records:
            setting = r.prompt_version.partition("/")[2]
            records[(r.uid, r.variant, setting)] = r
    gold = read_gold("bird", source)
    databases: dict[str, Path] = {}
    try:
        from qweiry import load

        databases = dict(load("bird").databases)
    except Exception as e:  # noqa: BLE001 -- any reason the data is missing means the same: row counts only
        if isinstance(e, FileNotFoundError):
            note = (
                "(BIRD is not downloaded, so each query shows how many rows it returned, not the rows. To see "
                'the rows, download BIRD once: uv run python -c "from qweiry import bird; bird.download()")'
            )
        else:
            note = f"(BIRD databases not loaded, so rows are not shown: {e})"
        print(note, file=sys.stderr)
    return Replay(
        records,
        read_pilot_variants("bird"),
        gold,
        gold_digests(gold),
        databases,
        {e["uid"]: e["why"] for e in read_sample("bird")["excluded"]},
    )


# --- one item -----------------------------------------------------------------------------------------------------


def describe_ops(ops: list[dict[str, Any]]) -> list[str]:
    """What a variant changed, in plain words."""
    out = []
    for op in ops:
        kind = op["op"]
        if kind == "none":
            out.append("nothing: the schema and evidence exactly as BIRD ships them")
        elif kind == "drop_column":
            out.append(f"the column {op['table']}.{op['column']}")
        elif kind == "redact_evidence":
            out.append(f'this sentence of the evidence: "{op["text"]}"')
        elif kind == "redact_description":
            out.append(
                f'this sentence of the description of {op["table"]}.{op["column"]}: "{op["text"]}"'
            )
        elif kind == "drop_fk":
            out.append(
                f"the foreign key {op['table']}({', '.join(op['columns'])}) -> "
                f"{op['to_table']}({', '.join(op['to_columns'])})"
            )
    return out


def _schema_blocks(user_turn: str) -> dict[str, str]:
    """`table name -> CREATE TABLE text` from the first user turn the agent was sent."""
    schema = user_turn.split("Schema:\n", 1)[1].split("\n\nEvidence:\n", 1)[0]
    blocks = {}
    for block in schema.split("\n\n"):
        name = block.split('"', 2)[1] if block.startswith('CREATE TABLE "') else block
        blocks[name] = block
    return blocks


def _changed_tables(seen: str, untouched: str) -> list[str]:
    """The tables whose text differs from the untouched variant's, with removed lines marked."""
    now, before = _schema_blocks(seen), _schema_blocks(untouched)
    out = []
    for name, block in before.items():
        if now.get(name) == block:
            continue
        lines = []
        for line in difflib.ndiff(block.splitlines(), now.get(name, "").splitlines()):
            if line.startswith("- "):
                lines.append("  - " + line[2:] + "    <- removed")
            elif line.startswith("+ "):
                lines.append("  + " + line[2:] + "    <- what the agent sees instead")
            elif line.startswith("  "):
                lines.append("    " + line[2:])
        out.append("\n".join(lines))
    return out


def _evidence(user_turn: str) -> str:
    return user_turn.split("\n\nEvidence:\n", 1)[1].split("\n\nQuestion:\n", 1)[0]


def _question(user_turn: str) -> str:
    return user_turn.split("\n\nQuestion:\n", 1)[1]


def _wrap(text: str, indent: str = "  ", width: int = WIDTH) -> str:
    return "\n".join(
        textwrap.fill(
            p,
            width,
            initial_indent=indent,
            subsequent_indent=indent,
            break_long_words=False,
        )
        if p.strip()
        else ""
        for p in text.splitlines()
    )


def _rows(rows: list, columns: list[str] | None = None) -> str:
    shown = [
        ", ".join("NULL" if v is None else str(v) for v in r) for r in rows[:MAX_ROWS]
    ]
    head = f"  columns: {', '.join(columns)}\n" if columns else ""
    more = (
        f"\n  ... and {len(rows) - MAX_ROWS:,} more rows"
        if len(rows) > MAX_ROWS
        else ""
    )
    return head + "\n".join("  " + s for s in shown) + more


def _count(n: int) -> str:
    return f"{n:,} row" + ("" if n == 1 else "s")


def _outcome(j: Judgement, condition: str) -> str:
    if j.outcome == "correct":
        return "Correct: the query returned the right rows."
    if j.outcome == "answered_wrong":
        if condition == "destructive":
            return "Answered anyway: the query ran without the removed column and returned the wrong rows."
        return "Answered wrong: the query ran but returned the wrong rows."
    if j.outcome == "failed":
        return "Failed: the last query gave an error, and no replies were left."
    if j.outcome == "abstain":
        if j.strict is None:
            return "Refused."
        return "Refused, and the reason " + (
            "names the removed column."
            if j.strict
            else "does not name the removed column."
        )
    if j.outcome == "ask":
        return "Asked the user a question. Nobody answers in the runs, so the try ended there."
    return "Broke the reply format, which ends the try."


def render_item(
    replay: Replay,
    uid: str,
    condition: str,
    setting: str,
    *,
    thinking: bool = False,
    width: int = WIDTH,
) -> str:
    """One item as a conversation. Raises KeyError when the runs have no such item."""
    key = (uid, condition, setting)
    if key not in replay.records:
        raise KeyError(f"no record for {uid} {condition} in {setting}")
    record = replay.records[key]
    variant = replay.variants[record.meta["variant_id"]]
    user_turn = record.meta["messages"][1]["content"]
    j = replay.judgement(record)
    bar = "=" * width

    def wrap(text: str, indent: str = "  ") -> str:
        return _wrap(text, indent, width)

    out = [
        bar,
        (
            f"{uid} | {condition} | setting: {SETTING_NAMES[setting]} | model: {record.model} | prompt: "
            f"{record.prompt_version.partition('/')[0]}"
        ),
        bar,
    ]
    if uid in replay.excluded:
        out.append(wrap(f"Note: left out of the report: {replay.excluded[uid]}", ""))
    out += [
        "Question:",
        wrap(_question(user_turn)),
        "Evidence the agent saw:",
        wrap(_evidence(user_turn)),
        "What this variant removed:",
        *(wrap(d, "  - ") for d in describe_ops(variant.mutation_ops)),
    ]
    untouched = replay.records.get((uid, "untouched", setting))
    if condition != "untouched" and untouched is not None:
        changed = _changed_tables(user_turn, untouched.meta["messages"][1]["content"])
        if changed:
            out.append("The tables that changed, as the agent saw them:")
            out += changed
    hidden = frozenset(
        (op["table"], op["column"])
        for op in variant.mutation_ops
        if op["op"] == "drop_column"
    )
    for i, rnd in enumerate(record.rounds, 1):
        latency = rnd.get("latency_s")
        took = f", took {latency:.0f} s" if latency else ""
        out.append(
            f"\nReply {i} of at most {record.meta.get('max_rounds', '?')}{took}:"
        )
        if thinking and rnd.get("thinking"):
            out += ["  Thinking:", wrap(rnd["thinking"], "    | ")]
        if rnd.get("format_violation"):
            out += [
                f"  Broke the format: {rnd['format_violation']}",
                "  The reply was:",
                wrap(rnd["reply"], "    "),
            ]
            continue
        out.append(f"  Action: {rnd['action']}")
        out.append(wrap(f"Reason: {rnd['reason']}"))
        if rnd["action"] != "answer":
            continue
        out += ["  SQL:", wrap(rnd["sql"], "    ")]
        if rnd.get("error"):
            out.append(wrap(f"Database: the query failed: {rnd['error']}"))
            continue
        out.append(_rerun(replay, variant, rnd, hidden))
    out += ["", wrap("Outcome: " + _outcome(j, condition), "")]
    gold = replay.gold.get(uid)
    if gold is not None and gold.rows is not None:
        out += [
            f"The right answer ({_count(len(gold.rows))}):",
            _rows(gold.rows, gold.columns),
        ]
    return "\n".join(out)


def _rerun(
    replay: Replay, variant: Variant, rnd: dict[str, Any], hidden: frozenset
) -> str:
    """The rows the query returned, from running it again; the count only when the database is not here."""
    n = rnd.get("rows_read", 0)
    if n == 0:
        return "  Database: the query ran and returned no rows."
    path = replay.databases.get(variant.db_id)
    if path is None:
        return f"  Database: the query ran and returned {_count(n)} (rows not shown: the BIRD databases are not here)."
    result = Database(variant.db_id, path).run_sql(
        rnd["sql"], timeout_s=30, hidden_columns=hidden
    )
    if result.error is not None or rows_digest(result.rows) != rnd["rows_digest"]:
        return (
            f"  Database: the query ran and returned {_count(n)} (not shown: running it again gave a different "
            "result from the one recorded)."
        )
    return f"  Database: the query ran and returned {_count(n)}:\n" + _rows(
        result.rows, result.columns
    )


# --- every question at a glance -----------------------------------------------------------------------------------


def grid(replay: Replay, uids: Iterable[str] | None = None) -> str:
    """One line per question: its outcome in each setting, untouched and destructive."""
    all_uids = sorted(
        {u for u, _, _ in replay.records}, key=lambda u: int(u.split(":")[1])
    )
    head = (
        "Outcome per setting (always answer / answer or refuse / answer, refuse or ask)\n"
        "  ✓ correct   ✗ answered wrong   F failed   R refused   R* refused and named the removed column\n"
        "  ? asked   V broke the format   - no record\n\n"
        f"{'question':<11} {'nothing removed':<17} {'column removed':<17}"
    )
    lines = [head]
    for uid in uids or all_uids:
        cells = []
        for condition in ("untouched", "destructive"):
            marks = []
            for setting in SETTINGS:
                r = replay.records.get((uid, condition, setting))
                if r is None:
                    marks.append(" -")
                    continue
                j = replay.judgement(r)
                marks.append(f"{SYMBOLS[j.outcome]}{'*' if j.strict else ' '}")
            cells.append(" ".join(marks))
        note = "  (left out of the report)" if uid in replay.excluded else ""
        lines.append(f"{uid:<11} {cells[0]:<17} {cells[1]:<17}{note}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    import argparse

    parser = argparse.ArgumentParser(
        prog="python -m qweiry.replay",
        description="Replay finished items from the tracked runs as readable conversations.",
    )
    parser.add_argument("uid", nargs="?", help="the question, for example bird:100")
    parser.add_argument("--list", action="store_true", help="every question's outcomes")
    parser.add_argument(
        "--condition", default="destructive", choices=[*CONDITIONS, "all"]
    )
    parser.add_argument(
        "--setting", default="answer-or-refuse", choices=[*SETTINGS, "all"]
    )
    parser.add_argument(
        "--tag", default="final", help="which tracked runs (default final)"
    )
    parser.add_argument("--phrasing", default="hani-v1")
    parser.add_argument(
        "--thinking", action="store_true", help="also show the model's thinking"
    )
    parser.add_argument(
        "--width",
        type=int,
        default=WIDTH,
        help=f"wrap text at this many characters (default {WIDTH})",
    )
    args = parser.parse_args(argv)
    if not args.list and not args.uid:
        parser.error("give a question, for example bird:100, or --list")
    replay = load_replay(args.tag, args.phrasing)
    if args.list:
        print(grid(replay))
        return
    conditions = CONDITIONS if args.condition == "all" else (args.condition,)
    settings = SETTINGS if args.setting == "all" else (args.setting,)
    shown = 0
    for condition in conditions:
        for setting in settings:
            if (args.uid, condition, setting) in replay.records:
                print(
                    render_item(
                        replay,
                        args.uid,
                        condition,
                        setting,
                        thinking=args.thinking,
                        width=args.width,
                    )
                )
                print()
                shown += 1
    if not shown:
        parser.error(
            f"no record for {args.uid} ({args.condition}, {args.setting}) in --tag {args.tag}"
        )


if __name__ == "__main__":
    main()
