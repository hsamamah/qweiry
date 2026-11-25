"""Automatic hints for the destructive-variant review (D9): can the hidden column be rebuilt from what the agent still
sees?

The first review (2026-11-21) rejected 19 of 39 destructive variants, through five kinds of leak: the same fact in
another column, a value derivable from a code, a precomputed rate, a stored total, and wrong or insensitive gold. The
checks here look for the ones a query can find, inside the hidden column's own table (measured 2026-11-23 on that
review: they flag 13 of its 19 rejects, two of them for a different route than the one the reviewer found, and none of
its 20 verified variants):

* **contained in another column**: the hidden text appears inside another column of the same row, as a name does in
  a URL or an e-mail address;
* **determined by another column**: each value of another column (or of its first 1-5 characters) goes with exactly one
  value of the hidden column, as a county goes with the first digits of a school code (only for a hidden column with
  few values);
* **arithmetic of two columns**: the hidden column equals `a + b`, `a - b`, `a * b`, `a / b` or `100 * a / b` for two
  other numeric columns, as a stored rate does.

Text copies in other tables are the review sheet's *columns holding the same values* line. A hint is a lead for the
reviewer, not a verdict: a match can be chance, and no match does not rule out another route. Read-only; each check
looks at the table's first `SAMPLE_ROWS` rows.
"""

from __future__ import annotations

import sqlite3
from itertools import permutations
from pathlib import Path

from qweiry.database import quote_ident

SAMPLE_ROWS = 5000
MIN_ROWS = 10  # fewer matching rows than this proves nothing
# "Determined by" is checked only for a hidden column with few values (a county, a category, a flag). With many values
# (a name) a column that determines it is an id lookup the agent cannot use; every such hint in a 100-question preview
# (2026-11-23) was noise, while the first review's real leaks had 2 to 19 values.
MAX_DETERMINED_VALUES = 50
MIN_OPERAND_VALUES = (
    3  # a 0/1 flag as an operand only copies or blanks the other column
)
PREFIXES = (1, 2, 3, 4, 5)
# name shown on the sheet -> (SQL for a and b, symmetric so (b, a) is skipped)
OPERATIONS = {
    "{a} + {b}": ("{a} + {b}", True),
    "{a} - {b}": ("{a} - {b}", False),
    "{a} * {b}": ("{a} * {b}", True),
    "{a} / {b}": ("{a} * 1.0 / {b}", False),
    "100 * {a} / {b}": ("100.0 * {a} / {b}", False),
}


def leak_hints(db_path: Path, table: str, column: str) -> list[str]:
    """Every way found to rebuild `table.column` from the other columns of its table, one readable line each."""
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        t = quote_ident(table)
        con.execute(f"CREATE TEMP TABLE s AS SELECT * FROM {t} LIMIT {SAMPLE_ROWS}")
        columns = [r[1] for r in con.execute("PRAGMA temp.table_info(s)")]
        if column not in columns:
            return []
        others = [c for c in columns if c != column]
        return (
            _contained_in(con, column, others)
            + _determined_by(con, column, others)
            + _arithmetic(con, column, others)
        )
    finally:
        con.close()


def _contained_in(con: sqlite3.Connection, column: str, others: list[str]) -> list[str]:
    """Other text columns whose value contains the hidden value in the same row, ignoring case and reading `_` as a
    space, on at least 80% of rows: a name inside a URL or an e-mail address."""
    h = quote_ident(column)
    rows = con.execute(
        f"SELECT count(*) FROM s WHERE typeof({h}) = 'text' AND length({h}) >= 3"
    ).fetchone()[0]
    if rows < MIN_ROWS:
        return []
    found = []
    for other in others:
        o = quote_ident(other)
        hits = con.execute(
            f"SELECT count(*) FROM s WHERE typeof({h}) = 'text' AND length({h}) >= 3 AND typeof({o}) = 'text' "
            f"AND {o} <> {h} AND instr(lower(replace({o}, '_', ' ')), lower({h})) > 0"
        ).fetchone()[0]
        if hits >= 0.8 * rows:
            found.append(
                f"contained in `{other}` on {hits} of {rows} rows (e.g. a name inside a URL or address)"
            )
    return found


def _distinct(con: sqlite3.Connection, expr: str) -> int:
    return con.execute(
        f"SELECT count(DISTINCT {expr}) FROM s WHERE {expr} IS NOT NULL"
    ).fetchone()[0]


def _determined_by(
    con: sqlite3.Connection, column: str, others: list[str]
) -> list[str]:
    """Other columns (or their prefixes) whose every value goes with one hidden value. A column that is unique in the
    sample determines everything and says nothing, so it is skipped; its prefixes are still checked."""
    h = quote_ident(column)
    hidden_values = _distinct(con, h)
    if not 2 <= hidden_values <= MAX_DETERMINED_VALUES:
        return []
    rows = con.execute(f"SELECT count(*) FROM s WHERE {h} IS NOT NULL").fetchone()[0]
    found = []
    for other in others:
        o = quote_ident(other)
        candidates = [(o, f"`{other}`")]
        is_text = con.execute(
            f"SELECT count(*) FROM s WHERE typeof({o}) = 'text'"
        ).fetchone()[0]
        if is_text:
            candidates += [
                (f"substr({o}, 1, {k})", f"the first {k} characters of `{other}`")
                for k in PREFIXES
            ]
        for expr, label in candidates:
            keys = _distinct(con, expr)
            # Constant, or nearly unique (an id): a near-unique column "determines" anything and says nothing.
            if keys < 2 or 2 * keys > rows:
                continue
            clashes = con.execute(
                f"SELECT count(*) FROM (SELECT {expr} AS k FROM s WHERE {h} IS NOT NULL AND {expr} IS NOT NULL "
                f"GROUP BY k HAVING count(DISTINCT {h}) > 1)"
            ).fetchone()[0]
            covered = con.execute(
                f"SELECT count(*) FROM s WHERE {h} IS NOT NULL AND {expr} IS NOT NULL"
            ).fetchone()[0]
            if clashes == 0 and covered >= MIN_ROWS and 2 * covered >= rows:
                found.append(
                    f"determined by {label}: each of its {keys} values goes with one of the hidden column's "
                    f"{hidden_values} values ({covered} rows)"
                )
                break  # the shortest prefix that works is enough
    return found


def _is_numeric(con: sqlite3.Connection, column: str) -> bool:
    c = quote_ident(column)
    numeric, present = con.execute(
        f"SELECT sum(typeof({c}) IN ('integer', 'real')), count({c}) FROM s"
    ).fetchone()
    return bool(present) and (numeric or 0) >= 0.9 * present


def _arithmetic(con: sqlite3.Connection, column: str, others: list[str]) -> list[str]:
    """Pairs of other numeric columns that give the hidden column with one operation, on every row where all three
    have a value (relative tolerance 1e-4, since stored rates are often rounded)."""
    if not _is_numeric(con, column):
        return []
    h = quote_ident(column)
    numeric = [
        c
        for c in others
        if _is_numeric(con, c) and _distinct(con, quote_ident(c)) >= MIN_OPERAND_VALUES
    ]
    found = []
    for a, b in permutations(numeric, 2):
        for shown, (sql, symmetric) in OPERATIONS.items():
            if symmetric and a > b:
                continue  # the same as (b, a)
            expr = sql.format(a=quote_ident(a), b=quote_ident(b))
            matched, wrong, values = con.execute(
                f"SELECT count(*), sum(abs({h} - ({expr})) > 1e-4 * max(1.0, abs({h}))), count(DISTINCT {h}) "
                f"FROM s WHERE {h} IS NOT NULL AND ({expr}) IS NOT NULL"
            ).fetchone()
            if matched >= MIN_ROWS and not wrong and values >= 3:
                label = shown.format(a=f"`{a}`", b=f"`{b}`")
                found.append(
                    f"equals {label} on all {matched} rows where both have a value"
                )
    return found
