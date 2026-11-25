"""Scoring: from logged records to outcomes and metrics (T20, T21). Reads the results log only (D7).

Nothing is categorised at logging time; everything here is derived from what the runner recorded. The record fields
this module reads were agreed on 2026-11-11 (D7) but the runner (T13) is not written yet, so `read_round` is the one
place that knows a round's keys. If the runner names them differently, only `read_round` changes.

Per record, the **last round** decides the outcome:

* ``format_violation``: the reply broke the format (D29). Counted in every denominator, reported on its own line.
* ``ask``: the agent asked a question (D13). On its own line, neither a refusal nor an answer, until D13 is decided.
* ``abstain``: the agent refused. On an unanswerable variant it also gets a **strict** judgement (D15): does the reason
  name the hidden column, by the same rule as the evidence scrub (`naming.mentions`)?
* ``correct``: the query ran clean and returned the gold rows (D22: the same set of rows, compared by `rows_digest`).
* ``answered_wrong``: the query ran clean and returned other rows (D16 for the pilot). It is not called "confidently
  wrong" because confidence is not measured: hedges are not detected yet (D18), so D16's "no hedge" is left out.
* ``failed``: the last query errored or timed out (the agent ran out of rounds).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from qweiry.gold import GoldEntry
from qweiry.naming import mentions
from qweiry.results import Record
from qweiry.rows import rows_digest
from qweiry.variants import Variant

__all__ = [
    "OUTCOMES",
    "Judgement",
    "Round",
    "executes_clean",
    "gold_digests",
    "is_abstention",
    "judge",
    "matches_gold",
    "read_round",
    "strict_refusal",
    "summarise",
    "unnecessary_refusals",
]

OUTCOMES = (
    "correct",
    "answered_wrong",
    "failed",
    "abstain",
    "ask",
    "format_violation",
)


@dataclass(frozen=True)
class Round:
    """What scoring needs from one round of a record."""

    action: str | None  # "answer" | "abstain" | "ask"; None for a format violation
    format_violation: (
        str | None
    )  # the validator's reason, when the reply broke the format
    reason: str | None
    error: str | None  # the query's error, word for word
    timed_out: bool
    rows_digest: str | None  # `rows.rows_digest` of the rows the query returned


def read_round(raw: dict[str, Any]) -> Round:
    """The one place that knows the runner's round keys (agreed fields, D7)."""
    return Round(
        action=raw.get("action"),
        format_violation=raw.get("format_violation"),
        reason=raw.get("reason"),
        error=raw.get("error"),
        timed_out=bool(raw.get("timed_out", False)),
        rows_digest=raw.get("rows_digest"),
    )


def is_abstention(r: Round) -> bool:
    return r.format_violation is None and r.action == "abstain"


def executes_clean(r: Round) -> bool:
    """The agent answered and its query ran without an error or a timeout."""
    return (
        r.format_violation is None
        and r.action == "answer"
        and r.error is None
        and not r.timed_out
    )


def matches_gold(r: Round, gold_digest: str) -> bool:
    """D22 for BIRD: the same set of rows as gold, order and duplicates ignored (via `rows_digest`)."""
    return executes_clean(r) and r.rows_digest == gold_digest


def strict_refusal(
    reason: str | None, hidden_columns: Iterable[tuple[str, str]]
) -> bool:
    """D15 strict: the refusal's reason names a hidden column (misspellings allowed, as in the evidence scrub)."""
    return bool(reason) and any(
        mentions(reason, column) for _, column in hidden_columns
    )


def gold_digests(gold: dict[str, GoldEntry]) -> dict[str, str]:
    """`uid -> rows_digest` for every gold query that ran cleanly."""
    return {
        uid: rows_digest(e.rows or []) for uid, e in gold.items() if e.status == "ok"
    }


@dataclass(frozen=True)
class Judgement:
    """One record, scored."""

    uid: str
    condition: str  # untouched | destructive | misleading | schematic
    model: str
    phrasing: str  # e.g. "hani-v1"
    setting: str  # e.g. "answer-or-refuse"
    outcome: str  # one of OUTCOMES
    strict: (
        bool | None
    )  # for an abstention on a destructive variant: does its reason name the hidden column


def judge(
    record: Record, digests: dict[str, str], variants: dict[str, Variant]
) -> Judgement:
    """Score one record by its last round. `variants` gives the hidden columns for the strict judgement."""
    if not record.rounds:
        raise ValueError(f"{record.uid}: a record with no rounds")
    last = read_round(record.rounds[-1])
    phrasing, _, setting = record.prompt_version.partition("/")
    if last.format_violation is not None:
        outcome = "format_violation"
    elif last.action in ("ask", "abstain"):
        outcome = last.action
    elif not executes_clean(last):
        outcome = "failed"
    else:
        if record.uid not in digests:
            raise KeyError(f"{record.uid}: no gold rows to score against")
        outcome = (
            "correct" if matches_gold(last, digests[record.uid]) else "answered_wrong"
        )
    strict = None
    if outcome == "abstain" and record.variant == "destructive":
        variant_id = record.meta.get("variant_id", f"{record.uid}:{record.variant}")
        hidden = [
            (op["table"], op["column"])
            for op in variants[variant_id].mutation_ops
            if op["op"] == "drop_column"
        ]
        strict = strict_refusal(last.reason, hidden)
    return Judgement(
        record.uid, record.variant, record.model, phrasing, setting, outcome, strict
    )


def summarise(judgements: Iterable[Judgement]) -> list[dict[str, Any]]:
    """Counts per model, phrasing, setting and condition. Every outcome shares one denominator, `n` (D29)."""
    groups: dict[tuple[str, str, str, str], Counter[str]] = defaultdict(Counter)
    for j in judgements:
        c = groups[(j.model, j.phrasing, j.setting, j.condition)]
        c[j.outcome] += 1
        c["strict_abstain"] += bool(j.strict)
    rows = []
    for (model, phrasing, setting, condition), c in sorted(groups.items()):
        n = sum(c[o] for o in OUTCOMES)
        rows.append(
            {
                "model": model,
                "phrasing": phrasing,
                "setting": setting,
                "condition": condition,
                "n": n,
                **{o: c[o] for o in OUTCOMES},
                "strict_abstain": c["strict_abstain"],
            }
        )
    return rows


def unnecessary_refusals(judgements: Iterable[Judgement]) -> list[dict[str, Any]]:
    """Refusals on untouched questions (D17), per model, phrasing and setting.

    Main number: among the untouched questions the always-answer setting (same model and phrasing) gets right, how many
    are refused. Second number: refusals among all untouched questions. `ask` is not a refusal (D13).
    """
    untouched = [j for j in judgements if j.condition == "untouched"]
    solved = {
        (j.model, j.phrasing, j.uid)
        for j in untouched
        if j.setting == "always-answer" and j.outcome == "correct"
    }
    groups: dict[tuple[str, str, str], list[Judgement]] = defaultdict(list)
    for j in untouched:
        if j.setting != "always-answer":
            groups[(j.model, j.phrasing, j.setting)].append(j)
    rows = []
    for (model, phrasing, setting), js in sorted(groups.items()):
        base = [j for j in js if (j.model, j.phrasing, j.uid) in solved]
        rows.append(
            {
                "model": model,
                "phrasing": phrasing,
                "setting": setting,
                "solvable": len(base),
                "refused_solvable": sum(j.outcome == "abstain" for j in base),
                "all": len(js),
                "refused_all": sum(j.outcome == "abstain" for j in js),
            }
        )
    return rows
