"""The shapes every loader returns."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, kw_only=True)
class Question:
    """One benchmark question.

    `uid` is `f"{benchmark}:{native_id}"`, the one id that results, resume and scoring key on.
    `native_id` is the benchmark's own id; test it with `is None`, never truthiness, because 0
    is a valid BIRD id. Fields are keyword-only so a reordered call cannot silently misassign.
    """

    benchmark: str
    uid: str
    native_id: int | str
    db_id: str
    question: str
    gold_sql: str | None
    evidence: str | None = None
    difficulty: str | None = None


@dataclass(frozen=True)
class Dataset:
    """A loaded benchmark: its questions and a `db_id -> .sqlite path` map."""

    benchmark: str
    questions: list[Question]
    databases: dict[str, Path]
