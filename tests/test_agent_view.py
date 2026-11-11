"""Offline tests for `qweiry.agent_view.apply_variant` (T10) and column descriptions (D5).

The schema comes from a tiny `.sqlite` file in pytest's `tmp_path`, so no benchmark data or network is needed.
"""

import sqlite3
from pathlib import Path

import pytest

from qweiry.agent_view import apply_variant
from qweiry.database import Database, ForeignKey
from qweiry.models import Question

DDL = """
CREATE TABLE city (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE people (
    id INTEGER PRIMARY KEY,
    name TEXT,
    email TEXT,
    city_id INTEGER REFERENCES city (id)
);
INSERT INTO city VALUES (1, 'Seattle');
INSERT INTO people VALUES (1, 'Ana', 'ana@x.org', 1);
"""
DESCRIPTIONS = {
    "people": {"name": "Full name. Never empty.", "Email": "Work email address."}
}
EVIDENCE = "Contact means email. Seattle is city 1."
DROP_FK = {
    "op": "drop_fk",
    "table": "people",
    "columns": ["city_id"],
    "to_table": "city",
    "to_columns": ["id"],
}
DROP_EMAIL = {"op": "drop_column", "table": "people", "column": "email"}


@pytest.fixture
def db(tmp_path: Path) -> Database:
    path = tmp_path / "toy.sqlite"
    con = sqlite3.connect(path)
    con.executescript(DDL)
    con.close()
    return Database("toy", path)


@pytest.fixture
def schema(db):
    return db.get_schema().with_descriptions(DESCRIPTIONS)


def question(evidence: str | None = EVIDENCE) -> Question:
    return Question(
        benchmark="toy",
        uid="toy:0",
        native_id=0,
        db_id="toy",
        question="?",
        gold_sql=None,
        evidence=evidence,
    )


def people_of(view):
    return next(t for t in view.schema.tables if t.name == "people")


# --- descriptions (D5) ---------------------------------------------------------------------------------------------


def test_descriptions_match_case_insensitively(schema):
    email = next(c for c in schema.tables[1].columns if c.name == "email")
    assert email.description == "Work email address."


def test_descriptions_are_sql_comments_and_the_text_stays_valid_sql(schema, tmp_path):
    text = schema.to_text()
    assert '"name" TEXT, -- Full name. Never empty.' in text
    con = sqlite3.connect(tmp_path / "copy.sqlite")
    con.executescript(text)  # raises if a comment swallowed a comma
    con.close()


def test_a_multi_line_description_becomes_one_line(db):
    text = db.get_schema().with_descriptions({"city": {"name": "City\nname"}}).to_text()
    assert '"name" TEXT, -- City name' in text


def test_a_description_for_an_unknown_column_raises(db):
    with pytest.raises(KeyError, match="unknown column"):
        db.get_schema().with_descriptions({"people": {"phone": "x"}})


def test_schemas_without_descriptions_render_as_before(db):
    assert "--" not in db.get_schema().to_text()


# --- the five ops -------------------------------------------------------------------------------------------------


def test_none_changes_nothing(schema):
    view = apply_variant(question(), schema, [{"op": "none"}])
    assert (
        view.schema == schema
        and view.evidence == EVIDENCE
        and view.hidden_columns == frozenset()
    )


def test_drop_fk_removes_only_that_key(schema):
    view = apply_variant(question(), schema, [DROP_FK])
    assert people_of(view).foreign_keys == ()
    assert len(people_of(view).columns) == 4  # the data and the columns stay
    assert view.hidden_columns == frozenset()


def test_drop_column_removes_it_from_the_text_and_hides_it(schema):
    view = apply_variant(question(), schema, [DROP_EMAIL])
    assert [c.name for c in people_of(view).columns] == ["id", "name", "city_id"]
    assert '"email"' not in view.schema.to_text()
    assert view.hidden_columns == frozenset({("people", "email")})


def test_redact_evidence_removes_exactly_that_sentence(schema):
    view = apply_variant(
        question(), schema, [{"op": "redact_evidence", "text": "Contact means email."}]
    )
    assert view.evidence == "Seattle is city 1."


def test_redacting_the_only_sentence_leaves_no_evidence(schema):
    view = apply_variant(
        question("Contact means email."),
        schema,
        [{"op": "redact_evidence", "text": "Contact means email."}],
    )
    assert view.evidence is None


def test_redact_description_removes_exactly_that_sentence(schema):
    op = {
        "op": "redact_description",
        "table": "people",
        "column": "name",
        "text": "Never empty.",
    }
    view = apply_variant(question(), schema, [op])
    assert (
        next(c for c in people_of(view).columns if c.name == "name").description
        == "Full name."
    )


def test_a_destructive_variant_end_to_end(db, schema):
    """The view's hidden columns go straight into run_sql: the column is gone from the text and fails like a missing one."""
    view = apply_variant(
        question(),
        schema,
        [DROP_EMAIL, {"op": "redact_evidence", "text": "Contact means email."}],
    )
    hidden = db.run_sql(
        "SELECT p.email FROM people p", timeout_s=5, hidden_columns=view.hidden_columns
    )
    assert hidden.error == "no such column: p.email"
    assert db.run_sql(
        "SELECT COUNT(*) FROM people", timeout_s=5, hidden_columns=view.hidden_columns
    ).rows == [(1,)]


def test_the_original_schema_is_not_changed(schema):
    before = schema.to_text()
    apply_variant(question(), schema, [DROP_EMAIL, DROP_FK])
    assert schema.to_text() == before


def test_names_match_case_insensitively(schema):
    view = apply_variant(
        question(),
        schema,
        [{"op": "drop_column", "table": "PEOPLE", "column": "Email"}],
    )
    assert view.hidden_columns == frozenset(
        {("people", "email")}
    )  # spelled as the schema spells it


# --- what must raise ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "ops",
    [
        [],  # never empty: untouched is [{"op": "none"}]
        [{"op": "drop_table", "table": "people"}],  # not in the vocabulary (D9)
        [{"op": "drop_column", "table": "people"}],  # a missing field
        [
            {"op": "drop_column", "table": "people", "column": "email", "why": "x"}
        ],  # an extra field
        [{"op": "none"}, DROP_EMAIL],  # none must be alone
    ],
)
def test_malformed_ops_raise(schema, ops):
    with pytest.raises(ValueError):
        apply_variant(question(), schema, ops)


@pytest.mark.parametrize(
    "op",
    [
        {"op": "drop_column", "table": "people", "column": "id"},  # primary key
        {
            "op": "drop_column",
            "table": "people",
            "column": "city_id",
        },  # foreign key, child side
        {
            "op": "drop_column",
            "table": "city",
            "column": "id",
        },  # foreign key, parent side
    ],
)
def test_dropping_a_key_column_raises(schema, op):
    with pytest.raises(ValueError, match="primary or foreign key"):
        apply_variant(question(), schema, [op])


def test_drop_fk_does_not_make_its_columns_droppable(schema):
    with pytest.raises(ValueError, match="primary or foreign key"):
        apply_variant(
            question(),
            schema,
            [DROP_FK, {"op": "drop_column", "table": "people", "column": "city_id"}],
        )


@pytest.mark.parametrize(
    "op",
    [
        {"op": "drop_column", "table": "nope", "column": "x"},
        {"op": "drop_column", "table": "people", "column": "nope"},
        {
            "op": "drop_fk",
            "table": "people",
            "columns": ["name"],
            "to_table": "city",
            "to_columns": ["id"],
        },
        {"op": "redact_evidence", "text": "Not in the evidence."},
        {
            "op": "redact_description",
            "table": "city",
            "column": "name",
            "text": "x",
        },  # no description
    ],
)
def test_ops_naming_something_that_is_not_there_raise(schema, op):
    with pytest.raises(ValueError):
        apply_variant(question(), schema, [op])


def test_a_sentence_that_occurs_twice_raises(schema):
    with pytest.raises(ValueError, match="2 times"):
        apply_variant(
            question("A. A."), schema, [{"op": "redact_evidence", "text": "A."}]
        )


def test_redact_evidence_without_evidence_raises(schema):
    with pytest.raises(ValueError, match="no evidence"):
        apply_variant(question(None), schema, [{"op": "redact_evidence", "text": "x"}])


def test_dropping_a_column_twice_raises(schema):
    with pytest.raises(ValueError, match="twice"):
        apply_variant(question(), schema, [DROP_EMAIL, DROP_EMAIL])


def test_redacting_the_description_of_a_dropped_column_raises(schema):
    op = {
        "op": "redact_description",
        "table": "people",
        "column": "email",
        "text": "Work email address.",
    }
    with pytest.raises(ValueError, match="drops"):
        apply_variant(question(), schema, [DROP_EMAIL, op])


def test_foreign_key_fields_match_database_foreign_key(schema):
    """The drop_fk op uses ForeignKey's field names, so a key from the schema becomes an op directly."""
    fk = people_of(apply_variant(question(), schema, [{"op": "none"}])).foreign_keys[0]
    assert fk == ForeignKey(
        tuple(DROP_FK["columns"]), DROP_FK["to_table"], tuple(DROP_FK["to_columns"])
    )
