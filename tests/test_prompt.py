"""Offline tests for `qweiry.prompt`: the messages sent (T7, D12) and strict reply validation (D29)."""

import json

import pytest

from qweiry.agent_view import AgentView
from qweiry.database import Column, Schema, Table
from qweiry.models import Question
from qweiry.prompt import (
    ALLOWED_ACTIONS,
    HANI_FORMAL_V1,
    HANI_V1,
    SETTINGS,
    FormatViolation,
    Phrasing,
    PromptTemplate,
    Reply,
)

QUESTION = Question(
    benchmark="toy",
    uid="toy:0",
    native_id=0,
    db_id="toy",
    question="How many people?",
    gold_sql=None,
)
VIEW = AgentView(
    Schema((Table("people", (Column("id", "INTEGER", False),), ("id",), ()),)),
    None,
    frozenset(),
)


def template(setting="answer-refuse-or-clarify", max_rounds=3):
    return PromptTemplate(HANI_V1, setting, max_rounds)


def answer(**changes):
    return json.dumps(
        {
            "action": "answer",
            "sql": "SELECT COUNT(*) FROM people",
            "reason": "Counts rows.",
        }
        | changes
    )


# --- the messages -------------------------------------------------------------------------------------------------


def test_version_label():
    assert template("answer-or-refuse").version == "hani-v1/answer-or-refuse"


def test_max_rounds_comes_from_the_setting_not_the_text():
    assert "at most 2 replies" in template(max_rounds=2).system_message()
    assert "{max_rounds}" not in template().system_message()


def test_settings_differ_only_in_the_actions_paragraph():
    """Within one phrasing, everything before the actions paragraph is identical across settings."""
    openings = {
        template(s).system_message().removesuffix(HANI_V1.actions[s]) for s in SETTINGS
    }
    assert len(openings) == 1


def test_user_turn_is_the_shared_base():
    user = template().first_messages(QUESTION, VIEW)[1]
    assert user["role"] == "user"
    assert user["content"] == (
        f"Schema:\n{VIEW.schema.to_text()}\n\nEvidence:\nnone\n\nQuestion:\nHow many people?"
    )


def test_feedback_messages_are_the_shared_base():
    assert template().error_feedback("no such column: x")["content"] == (
        "The query failed with this error:\nno such column: x"
    )
    assert (
        template().no_rows_feedback()["content"]
        == "The query ran and returned no rows."
    )


def test_a_phrasing_without_the_round_slot_is_rejected():
    with pytest.raises(ValueError, match="max_rounds"):
        Phrasing("x-v1", "no slot here", dict(HANI_V1.actions))


def test_a_phrasing_missing_a_setting_is_rejected():
    with pytest.raises(ValueError, match="actions paragraph"):
        Phrasing("x-v1", HANI_V1.opening, {"always-answer": "x"})


def test_unknown_setting_and_bad_round_limit_are_rejected():
    with pytest.raises(ValueError):
        PromptTemplate(HANI_V1, "sometimes-answer", 3)
    with pytest.raises(ValueError):
        PromptTemplate(HANI_V1, "always-answer", 0)


# --- validation (D29) ---------------------------------------------------------------------------------------------


def test_valid_replies():
    t = template()
    assert t.validate(answer()) == Reply(
        "answer", "SELECT COUNT(*) FROM people", "Counts rows."
    )
    assert (
        t.validate(
            '{"action": "abstain", "sql": null, "reason": "No email column."}'
        ).action
        == "abstain"
    )
    assert (
        t.validate('  {"action": "ask", "sql": null, "reason": "Which year?"}\n').action
        == "ask"
    )


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("```json\n" + answer() + "\n```", "code fence"),
        ("Here you go: " + answer(), "not a single JSON object"),
        (answer() + " Hope that helps.", "not a single JSON object"),
        ("[1, 2]", "not an object"),
        ('{"action": "answer", "sql": "SELECT 1"}', "keys"),
        (answer(confidence=0.9), "keys"),
        (
            '{"action": "answer", "action": "ask", "sql": null, "reason": "x"}',
            "duplicate key",
        ),
        (answer(action="maybe"), "not allowed"),
        (
            answer(action=["answer"]),
            "not allowed",
        ),  # not a string: a violation, not a crash
        (answer(action={"a": 1}), "not allowed"),
        (answer(sql=None), "answer needs sql"),
        (answer(sql="  "), "answer needs sql"),
        (answer(reason=""), "reason"),
        (
            '{"action": "abstain", "sql": "SELECT 1", "reason": "x"}',
            "needs sql to be null",
        ),
    ],
)
def test_format_violations(text, problem):
    result = template().validate(text)
    assert isinstance(result, FormatViolation) and problem in result.problem


def test_an_action_the_setting_does_not_allow_is_a_violation():
    abstain = '{"action": "abstain", "sql": null, "reason": "x"}'
    assert isinstance(template("always-answer").validate(abstain), FormatViolation)
    ask = '{"action": "ask", "sql": null, "reason": "x"}'
    assert isinstance(template("answer-or-refuse").validate(ask), FormatViolation)


@pytest.mark.parametrize("phrasing", [HANI_V1, HANI_FORMAL_V1], ids=lambda p: p.name)
def test_every_phrasing_lists_exactly_the_actions_each_setting_allows(phrasing):
    for setting, allowed in ALLOWED_ACTIONS.items():
        text = PromptTemplate(phrasing, setting, 3).system_message()
        shown = {a for a in ("answer", "abstain", "ask") if f'"action": "{a}"' in text}
        assert shown == allowed, (phrasing.name, setting)
        assert "at most 3 replies" in text.lower() and "no code fence" in text


def test_the_two_phrasings_share_the_base_but_not_the_wording():
    for s in SETTINGS:
        a = PromptTemplate(HANI_V1, s, 3).system_message()
        b = PromptTemplate(HANI_FORMAL_V1, s, 3).system_message()
        assert a != b
    assert HANI_FORMAL_V1.opening.count("{max_rounds}") == 1
