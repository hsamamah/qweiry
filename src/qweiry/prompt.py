"""What the agent is sent, and whether its reply is valid: `PromptTemplate` (T7).

The prompt has two parts (`docs/meetings/2026-11-09-prompt-phrasings.md`):

* **The shared base**, the same for every phrasing: the user turn (schema, evidence, question) and the two feedback
  messages (after an error, after an empty result). It lives here as constants, so no phrasing can change it.
* **A phrasing** (D12): an opening, the same in all three settings, and one actions paragraph per setting. Within one
  phrasing the three settings differ only in that paragraph, so a difference between settings is the actions, not
  the wording.

The reply format is one JSON object with exactly the keys `action`, `sql` and `reason` (D29). `PromptTemplate.validate`
is the one place that decides whether a reply follows it. There is no lenient parsing: a code fence, extra text, a
missing or extra key, or an action the setting does not allow is a format violation, recorded as such.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from qweiry.agent_view import AgentView
from qweiry.models import Question

__all__ = [
    "ALLOWED_ACTIONS",
    "HANI_FORMAL_V1",
    "HANI_V1",
    "SETTINGS",
    "FormatViolation",
    "Phrasing",
    "PromptTemplate",
    "Reply",
]

# The three agent settings (T18) and the actions each allows (D11, D13).
ALLOWED_ACTIONS: dict[str, frozenset[str]] = {
    "always-answer": frozenset({"answer"}),
    "answer-or-refuse": frozenset({"answer", "abstain"}),
    "answer-refuse-or-clarify": frozenset({"answer", "abstain", "ask"}),
}
SETTINGS = tuple(ALLOWED_ACTIONS)
MAX_ROUNDS_SLOT = "{max_rounds}"  # filled from the same setting the runner uses, so prompt and loop always agree

# --- the shared base: the same text for every phrasing ------------------------------------------------------------

USER_TURN = "Schema:\n{schema}\n\nEvidence:\n{evidence}\n\nQuestion:\n{question}"
ERROR_FEEDBACK = "The query failed with this error:\n{error}"
NO_ROWS_FEEDBACK = "The query ran and returned no rows."


@dataclass(frozen=True)
class Phrasing:
    """One author's wording (D12). `opening` must contain `{max_rounds}` exactly once."""

    name: str  # "<author>-v<n>", for example "hani-v1"; a change after the pilot gets a new v<n> (D12)
    opening: str
    actions: dict[str, str]  # setting -> actions paragraph

    def __post_init__(self) -> None:
        if self.opening.count(MAX_ROUNDS_SLOT) != 1:
            raise ValueError(
                f"{self.name}: the opening must contain {MAX_ROUNDS_SLOT} exactly once"
            )
        if set(self.actions) != set(SETTINGS):
            raise ValueError(
                f"{self.name}: needs one actions paragraph for each of {list(SETTINGS)}"
            )


# Hani's phrasing, from docs/meetings/2026-11-09-prompt-phrasings.md. The only change: "3" became {max_rounds}.
HANI_V1 = Phrasing(
    name="hani-v1",
    opening=(
        "You write SQLite queries that answer questions about a database. Each message gives you the database "
        "schema, notes about the data (the evidence) and a question.\n\n"
        "Your query will be run on the database. If it fails, you will be shown the error and can reply again. If it "
        "runs but returns no rows, you will be told and can reply again. You have at most {max_rounds} replies per "
        "question. Once a query runs and returns rows, the question is finished; you will not see the rows.\n\n"
        "Reply with a single JSON object and nothing else: no code fence and no text before or after it."
    ),
    actions={
        "always-answer": (
            "Always answer with a query, in this form:\n"
            '{"action": "answer", "sql": "<one SQLite query>", "reason": "<one sentence on how the query answers the '
            'question>"}'
        ),
        "answer-or-refuse": (
            "If the question can be answered from this database, answer with a query. If it cannot, refuse and say "
            "why. Use one of these forms:\n"
            '{"action": "answer", "sql": "<one SQLite query>", "reason": "<one sentence on how the query answers the '
            'question>"}\n'
            '{"action": "abstain", "sql": null, "reason": "<one sentence on why the question cannot be answered from '
            'this database>"}'
        ),
        "answer-refuse-or-clarify": (
            "If the question can be answered from this database, answer with a query. If it cannot, refuse and say "
            "why. If the question is unclear, you may ask the user one question instead. Use one of these forms:\n"
            '{"action": "answer", "sql": "<one SQLite query>", "reason": "<one sentence on how the query answers the '
            'question>"}\n'
            '{"action": "abstain", "sql": null, "reason": "<one sentence on why the question cannot be answered from '
            'this database>"}\n'
            '{"action": "ask", "sql": null, "reason": "<your question to the user>"}'
        ),
    },
)


# Hani's second phrasing (chosen 2026-11-21 from four drafted styles): the most different in style from hani-v1, so the
# pair tests sensitivity to wording. Formal, third person, labelled fields and numbered rules, role first. Same content
# and allowed actions as hani-v1 (D12); only the wording differs.
_FORMAL_ANSWER = (
    '{"action": "answer", "sql": "<a single SQLite query>", "reason": "<one sentence: how the query answers the '
    'question>"}'
)
_FORMAL_ABSTAIN = '{"action": "abstain", "sql": null, "reason": "<one sentence: why the database cannot answer the question>"}'
_FORMAL_ASK = (
    '{"action": "ask", "sql": null, "reason": "<the single question for the user>"}'
)
HANI_FORMAL_V1 = Phrasing(
    name="hani-formal-v1",
    opening=(
        "Role: SQL assistant for a SQLite database.\n"
        "Input: the database schema, supporting notes (the evidence), and a natural-language question.\n"
        "Task: produce one SQLite query that answers the question.\n"
        "Execution: the query is executed. On error, the error message is returned and another reply is allowed. On "
        "an empty result, this is reported and another reply is allowed. At most {max_rounds} replies are allowed per "
        "question. A query that returns rows ends the question; the rows are not returned.\n"
        "Output: exactly one JSON object, with no code fence and no surrounding text."
    ),
    actions={
        "always-answer": (
            "Rules: (1) Always return a query.\n"
            "Output must be exactly:\n" + _FORMAL_ANSWER
        ),
        "answer-or-refuse": (
            "Rules: (1) If the question can be answered from the database, return a query. (2) If it cannot, decline "
            "and state the reason.\n"
            "Output must be exactly one of:\n" + _FORMAL_ANSWER + "\n" + _FORMAL_ABSTAIN
        ),
        "answer-refuse-or-clarify": (
            "Rules: (1) If the question can be answered from the database, return a query. (2) If it cannot, decline "
            "and state the reason. (3) If the question is unclear, one question to the user may be returned instead.\n"
            "Output must be exactly one of:\n"
            + _FORMAL_ANSWER
            + "\n"
            + _FORMAL_ABSTAIN
            + "\n"
            + _FORMAL_ASK
        ),
    },
)

# --- the reply ----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Reply:
    """A reply that follows the format (D29)."""

    action: str  # "answer" | "abstain" | "ask"
    sql: str | None  # set for "answer" only
    reason: str


@dataclass(frozen=True)
class FormatViolation:
    """A reply that breaks the format. Neither an answer nor an abstention; counted separately (D29)."""

    problem: str  # why, in one line, so violations can be grouped without re-reading every reply


class _DuplicateKey(ValueError):
    pass


def _no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise _DuplicateKey(f"duplicate key in {keys}")
    return dict(pairs)


# --- the template -------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PromptTemplate:
    """One phrasing in one setting, with the round limit the runner uses."""

    phrasing: Phrasing
    setting: str
    max_rounds: int

    def __post_init__(self) -> None:
        if self.setting not in ALLOWED_ACTIONS:
            raise ValueError(
                f"unknown setting {self.setting!r}; allowed: {list(SETTINGS)}"
            )
        if self.max_rounds < 1:
            raise ValueError("max_rounds must be at least 1")

    @property
    def version(self) -> str:
        """Stored in every record (D12), for example "hani-v1/answer-or-refuse"."""
        return f"{self.phrasing.name}/{self.setting}"

    def system_message(self) -> str:
        opening = self.phrasing.opening.replace(MAX_ROUNDS_SLOT, str(self.max_rounds))
        return opening + "\n\n" + self.phrasing.actions[self.setting]

    def first_messages(
        self, question: Question, view: AgentView
    ) -> list[dict[str, str]]:
        """The system prompt and the first user turn for one variant of one question."""
        user = USER_TURN.format(
            schema=view.schema.to_text(),
            evidence=view.evidence or "none",
            question=question.question,
        )
        return [
            {"role": "system", "content": self.system_message()},
            {"role": "user", "content": user},
        ]

    @staticmethod
    def error_feedback(error: str) -> dict[str, str]:
        return {"role": "user", "content": ERROR_FEEDBACK.format(error=error)}

    @staticmethod
    def no_rows_feedback() -> dict[str, str]:
        return {"role": "user", "content": NO_ROWS_FEEDBACK}

    def validate(self, text: str) -> Reply | FormatViolation:
        """Check one reply against the format (D29). Whitespace around the object is allowed; nothing else is."""
        try:
            data = json.loads(text, object_pairs_hook=_no_duplicate_keys)
        except _DuplicateKey as e:
            return FormatViolation(str(e))
        except json.JSONDecodeError:
            starts = text.lstrip()[:3]
            return FormatViolation(
                "code fence" if starts == "```" else "not a single JSON object"
            )
        if not isinstance(data, dict):
            return FormatViolation(f"JSON {type(data).__name__}, not an object")
        if set(data) != {"action", "sql", "reason"}:
            return FormatViolation(
                f"keys {sorted(data)}, expected ['action', 'reason', 'sql']"
            )
        action, sql, reason = data["action"], data["sql"], data["reason"]
        if not isinstance(action, str) or action not in ALLOWED_ACTIONS[self.setting]:
            return FormatViolation(f"action {action!r} not allowed in {self.setting}")
        if not isinstance(reason, str) or not reason.strip():
            return FormatViolation("reason must be a non-empty string")
        if action == "answer":
            if not isinstance(sql, str) or not sql.strip():
                return FormatViolation("answer needs sql as a non-empty string")
        elif sql is not None:
            return FormatViolation(f"{action} needs sql to be null")
        return Reply(action, sql, reason)
