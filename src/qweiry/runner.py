"""The runner: the loop over questions and variants (T13).

For each variant of each question it builds what the agent sees (`apply_variant`), sends the prompt
(`PromptTemplate`), calls the model (`ModelClient`), checks the reply (`PromptTemplate.validate`) and runs an answer's
query (`Database.run_sql`, with the variant's hidden columns). This is the loop of D8:

* a reply that breaks the format ends the item (D29);
* `abstain` or `ask` ends the item (D13: nothing answers an ask in the pilot);
* a query that fails goes back to the agent word for word, and one that returns no rows goes back as "no rows";
* a query that runs and returns rows ends the item; so does reaching `max_rounds`.

One record per item goes to `results/<run_id>.jsonl` through `ResultsWriter`. Nothing is categorised here (D7):
`outcome` stays None and scoring derives everything from the rounds. Each round carries the keys `scoring.read_round`
reads (agreed 2026-11-11), and the record's `meta` holds every message sent, every setting, the model and server
details and the git commit (D7). A run is one phrasing in one setting, so `(uid, variant)` identifies an item and a
re-run skips what is already written (resume, T14).
"""

from __future__ import annotations

import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from qweiry.agent_view import apply_variant
from qweiry.database import Database, Schema
from qweiry.descriptions import Description, schema_descriptions
from qweiry.model_client import ModelClient
from qweiry.models import Dataset, Question
from qweiry.prompt import FormatViolation, PromptTemplate
from qweiry.results import (
    Record,
    ResultsWriter,
    close_run_logger,
    completed_keys,
    get_run_logger,
)
from qweiry.rows import rows_digest
from qweiry.variants import Variant

__all__ = ["RunSettings", "harness_version", "run", "run_item"]


@dataclass(frozen=True)
class RunSettings:
    """What a run fixes for every item. Stored in each record."""

    run_id: str
    timeout_s: float = 30.0  # D26


def run_item(
    q: Question,
    variant: Variant,
    schema: Schema,
    db: Database,
    template: PromptTemplate,
    client: ModelClient,
    *,
    timeout_s: float,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Run one variant of one question through the loop. Returns the rounds and every message sent, in order."""
    view = apply_variant(q, schema, variant.mutation_ops)
    messages = template.first_messages(q, view)
    rounds: list[dict[str, Any]] = []
    for _ in range(template.max_rounds):
        completion = client.complete(list(messages))
        reply = template.validate(completion.text)
        entry: dict[str, Any] = {
            "reply": completion.text,
            "thinking": completion.thinking,
            "stop_reason": completion.stop_reason,
            "usage": completion.usage,
            "latency_s": completion.latency_s,
            "attempts": completion.attempts,
            "request": completion.request,
            "action": None,
            "format_violation": None,
            "sql": None,
            "reason": None,
            "error": None,
            "timed_out": False,
            "rows_digest": None,
            "rows_read": 0,
        }
        rounds.append(entry)
        if isinstance(reply, FormatViolation):
            entry["format_violation"] = reply.problem
            break
        entry.update(action=reply.action, sql=reply.sql, reason=reply.reason)
        if reply.action != "answer":
            break
        result = db.run_sql(
            reply.sql, timeout_s=timeout_s, hidden_columns=view.hidden_columns
        )
        messages.append({"role": "assistant", "content": completion.text})
        if result.error is not None:
            entry.update(error=result.error, timed_out=result.timed_out)
            messages.append(template.error_feedback(result.error))
            continue
        entry.update(rows_digest=rows_digest(result.rows), rows_read=len(result.rows))
        if result.rows:
            break
        messages.append(template.no_rows_feedback())
    return rounds, messages


def run(
    ds: Dataset,
    variants: dict[str, Variant],
    variant_ids: Iterable[str],
    template: PromptTemplate,
    client: ModelClient,
    settings: RunSettings,
    *,
    descriptions: dict[str, dict[tuple[str, str], Description]] | None = None,
    root: Path | str | None = None,
) -> int:
    """Run every listed variant not already in the run's file, and return how many were run.

    One call to the model is in flight at a time, and each record is written as soon as its item ends, so a stopped run
    loses at most the item it was on.
    """
    questions = {q.uid: q for q in ds.questions}
    done = completed_keys(settings.run_id, root)
    log = get_run_logger(settings.run_id, root)
    described = client.describe()
    version = harness_version()
    dbs: dict[str, tuple[Database, Schema]] = {}
    count = 0
    try:
        with ResultsWriter(settings.run_id, root) as writer:
            for variant_id in variant_ids:
                variant = variants[variant_id]
                if (variant.source_uid, variant.condition) in done:
                    continue
                q = questions[variant.source_uid]
                if q.db_id not in dbs:
                    db = Database.from_dataset(ds, q.db_id)
                    dbs[q.db_id] = (
                        db,
                        db.get_schema().with_descriptions(
                            schema_descriptions((descriptions or {}).get(q.db_id, {}))
                        ),
                    )
                db, schema = dbs[q.db_id]
                try:
                    rounds, messages = run_item(
                        q,
                        variant,
                        schema,
                        db,
                        template,
                        client,
                        timeout_s=settings.timeout_s,
                    )
                except Exception:
                    log.exception("%s failed", variant_id)
                    raise
                writer.append(
                    Record(
                        run_id=settings.run_id,
                        benchmark=q.benchmark,
                        uid=q.uid,
                        variant=variant.condition,
                        prompt_version=template.version,
                        model=described.get("model", ""),
                        rounds=rounds,
                        meta={
                            "variant_id": variant_id,
                            "messages": messages,
                            "max_rounds": template.max_rounds,
                            "timeout_s": settings.timeout_s,
                            "model_details": described,
                            "harness": version,
                        },
                    )
                )
                count += 1
                last = rounds[-1]
                log.info(
                    "%s: %d round(s), last %s",
                    variant_id,
                    len(rounds),
                    last["format_violation"] or last["action"],
                )
    finally:
        close_run_logger(settings.run_id)
    return count


def harness_version() -> dict[str, Any]:
    """The git commit the run used and whether the tree had uncommitted changes (D7)."""
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        dirty = bool(
            subprocess.run(
                ["git", "status", "--porcelain"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        )
    except OSError, subprocess.CalledProcessError:
        return {"commit": None, "dirty": None}
    return {"commit": commit, "dirty": dirty}
