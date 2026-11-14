"""One benchmark database: its schema, and read-only execution of a query.

`Database` wraps one `.sqlite` file. `get_schema()` reads the schema from the file itself, never from a benchmark's
shipped metadata (D24), and returns plain data: `Schema`, `Table`, `Column`, `ForeignKey`. `Schema.to_text()` turns
that data into the CREATE TABLE text the prompt shows.

Keeping the schema as data, not text, is deliberate: `apply_variant` (T10) removes a column or a foreign key by editing
data, which is easier to test and to explain than editing text (D32).
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

from qweiry.models import Dataset

__all__ = [
    "Column",
    "Database",
    "ForeignKey",
    "QueryResult",
    "Schema",
    "Table",
    "quote_ident",
]


def quote_ident(name: str) -> str:
    """Quote an SQL identifier so names with spaces, brackets or quotes stay valid (defect 3).

    Every identifier is quoted, not only the unusual ones: one rule with no exceptions is easier to check. A double
    quote inside the name is doubled, which is how SQL escapes it.
    """
    return '"' + name.replace('"', '""') + '"'


@dataclass(frozen=True)
class Column:
    name: str
    type: str  # as declared; "" when the column has no declared type
    not_null: bool
    # From the benchmark's own description files, not the .sqlite file (D5). Only BIRD ships them, so None is normal.
    description: str | None = None


@dataclass(frozen=True)
class ForeignKey:
    """One declared foreign key. Composite keys have more than one column on each side."""

    columns: tuple[str, ...]
    to_table: str
    # An implicit target (`REFERENCES parent` with no column) is resolved to the parent's PRIMARY KEY, which is what
    # SQLite does. Empty only when the parent has no primary key, so the declaration names no column at all.
    to_columns: tuple[str, ...]


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple[Column, ...]
    primary_key: tuple[str, ...]  # in key order; empty when the table declares none
    foreign_keys: tuple[ForeignKey, ...]


@dataclass(frozen=True)
class Schema:
    tables: tuple[
        Table, ...
    ]  # in name order, so the prompt text is the same on every machine

    def to_text(self) -> str:
        """CREATE TABLE text for the prompt: names, types, declared keys and descriptions (D5), identifiers quoted.

        A description is written as an SQL comment after its column, so the text stays valid SQL (defect 3).
        """
        return "\n\n".join(_table_text(t) for t in self.tables)

    def key_columns(self) -> set[tuple[str, str]]:
        """Lower-cased `(table, column)` pairs in a primary key or on either side of a foreign key.

        Such a column is never dropped: the schema text would show a key over a column that is gone. The variant
        builder (which never picks one) and `apply_variant` (which refuses one) both use this, so they agree.
        """
        keys: set[tuple[str, str]] = set()
        for t in self.tables:
            keys |= {(t.name.lower(), c.lower()) for c in t.primary_key}
            for fk in t.foreign_keys:
                keys |= {(t.name.lower(), c.lower()) for c in fk.columns}
                keys |= {(fk.to_table.lower(), c.lower()) for c in fk.to_columns}
        return keys

    def with_descriptions(
        self, descriptions: Mapping[str, Mapping[str, str]]
    ) -> Schema:
        """This schema with column descriptions added, from one database's `table -> column -> text` map.

        `get_schema()` reads only the .sqlite file (D24); descriptions come from the benchmark's own files, loaded by
        the data layer, and are joined here. Names match case-insensitively, as SQLite treats them. A description for
        a table or column the file does not have raises, so a mismatch is reported instead of silently dropped.
        """
        tables = {t.name.lower(): t for t in self.tables}
        updated = dict(tables)
        for table_name, by_column in descriptions.items():
            table = tables.get(table_name.lower())
            if table is None:
                raise KeyError(f"description for unknown table {table_name!r}")
            columns = {c.name.lower(): c for c in table.columns}
            for column_name in by_column:
                if column_name.lower() not in columns:
                    raise KeyError(
                        f"description for unknown column {table_name!r}.{column_name!r}"
                    )
            texts = {k.lower(): v for k, v in by_column.items()}
            updated[table.name.lower()] = replace(
                table,
                columns=tuple(
                    replace(c, description=texts.get(c.name.lower(), c.description))
                    for c in table.columns
                ),
            )
        return Schema(tuple(updated[t.name.lower()] for t in self.tables))


def _table_text(table: Table) -> str:
    # Each entry is (definition, description). Commas go between definitions and a description comment after the
    # comma, so a comment can never swallow the comma that the next line needs.
    entries: list[tuple[str, str | None]] = []
    for c in table.columns:
        # Names and types only (D5): NOT NULL is kept in `Column` but not shown to the model.
        entries.append(
            (quote_ident(c.name) + (f" {c.type}" if c.type else ""), c.description)
        )
    if table.primary_key:
        entries.append((f"PRIMARY KEY ({_ident_list(table.primary_key)})", None))
    for fk in table.foreign_keys:
        target = f" ({_ident_list(fk.to_columns)})" if fk.to_columns else ""
        entries.append(
            (
                f"FOREIGN KEY ({_ident_list(fk.columns)}) REFERENCES {quote_ident(fk.to_table)}{target}",
                None,
            )
        )
    lines = []
    for i, (definition, description) in enumerate(entries):
        comma = "," if i < len(entries) - 1 else ""
        comment = (
            f" -- {' '.join(description.split())}" if description else ""
        )  # one line, so the comment ends here
        lines.append(f"  {definition}{comma}{comment}")
    return f"CREATE TABLE {quote_ident(table.name)} (\n" + "\n".join(lines) + "\n);"


def _ident_list(names: tuple[str, ...]) -> str:
    return ", ".join(quote_ident(n) for n in names)


@dataclass(frozen=True)
class QueryResult:
    """What one `run_sql` call returns. Exactly one of `rows` and `error` is set."""

    rows: list[tuple] | None  # every row, no cap (D26); None when the query failed
    columns: list[
        str
    ]  # output column names as SQLite reports them; empty when the query failed
    error: (
        str | None
    )  # SQLite's own message, unchanged, so the agent sees what a real database would say
    timed_out: (
        bool  # its own field, so a timeout is never guessed from message text (D26)
    )
    reads: frozenset[
        tuple[str, str]
    ]  # (table, column) pairs the query read, lower-cased


# Statement kinds a query may use. Anything else (writes, ATTACH, PRAGMA, ...) is refused: SELECT only.
_ALLOWED = {
    sqlite3.SQLITE_SELECT,
    sqlite3.SQLITE_READ,
    sqlite3.SQLITE_FUNCTION,
    sqlite3.SQLITE_RECURSIVE,
}
# SQLite's own schema tables. Reading them would show the agent the real schema, hidden columns included (D26).
_SCHEMA_TABLES = {
    "sqlite_master",
    "sqlite_schema",
    "sqlite_temp_master",
    "sqlite_temp_schema",
}
# How often (in SQLite virtual-machine steps) the timeout is checked.
_PROGRESS_STEPS = 10_000


class Database:
    """One benchmark `.sqlite` file. The file is only ever opened read-only."""

    def __init__(self, db_id: str, path: Path) -> None:
        self.db_id = db_id
        self.path = Path(path)

    @classmethod
    def from_dataset(cls, ds: Dataset, db_id: str) -> Database:
        """The database a question names, from the loader's `db_id -> path` map."""
        try:
            return cls(db_id, ds.databases[db_id])
        except KeyError:
            raise KeyError(f"{ds.benchmark} has no database {db_id!r}") from None

    def _connect(self) -> sqlite3.Connection:
        """A read-only connection.

        `Path.as_uri()` builds a proper `file:///...` URI: on Windows a plain `file:C:\\...` string can be misread, and
        characters such as `#` or `?` in a folder name would otherwise end the path early.
        """
        if not self.path.is_file():
            raise FileNotFoundError(f"{self.db_id}: no database file at {self.path}")
        return sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True)

    def get_schema(self) -> Schema:
        """Tables, columns, types and declared primary and foreign keys, read from the file (T3, D24)."""
        con = self._connect()
        try:
            names = [
                r[0]
                for r in con.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                )
            ]
            return Schema(tuple(_read_table(con, n) for n in names))
        finally:
            con.close()

    def run_sql(
        self,
        sql: str,
        *,
        timeout_s: float,
        hidden_columns: frozenset[tuple[str, str]] = frozenset(),
    ) -> QueryResult:
        """Run one query read-only and return every row, or the error (T4, D26).

        `hidden_columns` are `(table, column)` pairs that a `drop_column` variant removes. Each table that loses a
        column is shadowed by a temporary view without it. SQLite looks up an unqualified table name in `temp` before
        `main`, so a query that guesses a hidden column fails with SQLite's own "no such column", exactly as it would
        on a database that never had it.

        The authorizer then denies only reads of a hidden column itself in `main` (D26). That closes the one way
        around the view, writing `main."table"` explicitly, without refusing harmless queries such as `COUNT(*)` or a
        join on the key, which the probe's broader rule wrongly refused (defect 2).

        `timeout_s` has no default, so every caller states it (30 s for the pilot, D26). A fresh connection per call
        means the temporary views end with the call and never leak into the next query.
        """
        hidden = {(t.lower(), c.lower()) for t, c in hidden_columns}
        reads: set[tuple[str, str]] = set()
        timed_out = False
        con = self._connect()
        try:
            self._shadow_hidden_columns(con, hidden)

            def authorize(action, arg1, arg2, db_name, _source):
                if action not in _ALLOWED:
                    return sqlite3.SQLITE_DENY
                if action == sqlite3.SQLITE_READ and arg1:
                    table = arg1.lower()
                    if table in _SCHEMA_TABLES:
                        return sqlite3.SQLITE_DENY
                    if db_name == "main" and (table, (arg2 or "").lower()) in hidden:
                        return sqlite3.SQLITE_DENY
                    if arg2:
                        reads.add((table, arg2.lower()))
                return sqlite3.SQLITE_OK

            deadline = time.monotonic() + timeout_s

            def past_deadline() -> int:
                nonlocal timed_out
                timed_out = time.monotonic() > deadline
                return int(timed_out)  # non-zero interrupts the query

            con.set_authorizer(authorize)
            con.set_progress_handler(past_deadline, _PROGRESS_STEPS)
            try:
                cur = con.execute(sql)
                rows = cur.fetchall()
                columns = [d[0] for d in cur.description or []]
                return QueryResult(rows, columns, None, False, frozenset(reads))
            except sqlite3.Error as e:
                return QueryResult(None, [], str(e), timed_out, frozenset(reads))
        finally:
            con.close()

    def _shadow_hidden_columns(
        self, con: sqlite3.Connection, hidden: set[tuple[str, str]]
    ) -> None:
        """Create one temporary view per table that loses a column. Runs before the authorizer is set.

        A hidden table or column that does not exist is a bug in the variant, so it raises instead of being ignored.
        """
        by_table: dict[str, set[str]] = {}
        for table, column in hidden:
            by_table.setdefault(table, set()).add(column)
        for table, columns in sorted(by_table.items()):
            names = [
                r[1]
                for r in con.execute(f"PRAGMA main.table_info({quote_ident(table)})")
            ]
            if not names:
                raise ValueError(
                    f"{self.db_id}: cannot hide a column of {table!r}, no such table"
                )
            missing = columns - {n.lower() for n in names}
            if missing:
                raise ValueError(
                    f"{self.db_id}: cannot hide {sorted(missing)} in {table!r}, no such column"
                )
            keep = [n for n in names if n.lower() not in columns]
            if not keep:
                raise ValueError(
                    f"{self.db_id}: hiding {sorted(columns)} would leave {table!r} with no columns"
                )
            con.execute(
                f"CREATE TEMP VIEW {quote_ident(table)} AS "
                f"SELECT {', '.join(quote_ident(n) for n in keep)} FROM main.{quote_ident(table)}"
            )


def _read_table(con: sqlite3.Connection, name: str) -> Table:
    # PRAGMA table_info rows: (cid, name, type, notnull, default, pk). `pk` is the column's position in the key, 0 if
    # it is not part of it.
    info = con.execute(f"PRAGMA table_info({quote_ident(name)})").fetchall()
    columns = tuple(
        Column(name=r[1], type=r[2] or "", not_null=bool(r[3])) for r in info
    )
    return Table(name, columns, _primary_key(info), _read_foreign_keys(con, name))


def _read_foreign_keys(con: sqlite3.Connection, table: str) -> tuple[ForeignKey, ...]:
    # PRAGMA foreign_key_list rows: (id, seq, table, from, to, on_update, on_delete, match). Rows sharing an `id` are
    # one composite key, in `seq` order.
    rows = con.execute(f"PRAGMA foreign_key_list({quote_ident(table)})").fetchall()
    by_id: dict[int, list[tuple]] = {}
    for r in sorted(rows, key=lambda r: (r[0], r[1])):
        by_id.setdefault(r[0], []).append(r)
    keys = []
    for group in by_id.values():
        to_table = group[0][2]
        to_columns = tuple(r[4] for r in group)
        if any(c is None for c in to_columns):
            to_columns = _primary_key(
                con.execute(f"PRAGMA table_info({quote_ident(to_table)})").fetchall()
            )
        keys.append(ForeignKey(tuple(r[3] for r in group), to_table, to_columns))
    return tuple(keys)


def _primary_key(info: list[tuple]) -> tuple[str, ...]:
    """Primary key column names, in key order, from PRAGMA table_info rows."""
    return tuple(r[1] for r in sorted((r for r in info if r[5]), key=lambda r: r[5]))
