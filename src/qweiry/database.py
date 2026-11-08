"""One benchmark database: its schema, and (next PR step) read-only execution of a query.

`Database` wraps one `.sqlite` file. `get_schema()` reads the schema from the file itself, never from a benchmark's
shipped metadata (D24), and returns plain data: `Schema`, `Table`, `Column`, `ForeignKey`. `Schema.to_text()` turns
that data into the CREATE TABLE text the prompt shows.

Keeping the schema as data, not text, is deliberate: `apply_variant` (T10) removes a column or a foreign key by editing
data, which is easier to test and to explain than editing text (D32).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

from qweiry.models import Dataset

__all__ = ["Column", "Database", "ForeignKey", "Schema", "Table", "quote_ident"]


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
        """CREATE TABLE text for the prompt: names, types and declared keys (D5), every identifier quoted (defect 3)."""
        return "\n\n".join(_table_text(t) for t in self.tables)


def _table_text(table: Table) -> str:
    lines = []
    for c in table.columns:
        parts = [quote_ident(c.name)]
        if c.type:
            parts.append(c.type)
        # Names and types only (D5): NOT NULL is kept in `Column` but not shown to the model.
        lines.append("  " + " ".join(parts))
    if table.primary_key:
        lines.append(f"  PRIMARY KEY ({_ident_list(table.primary_key)})")
    for fk in table.foreign_keys:
        target = f" ({_ident_list(fk.to_columns)})" if fk.to_columns else ""
        lines.append(
            f"  FOREIGN KEY ({_ident_list(fk.columns)}) REFERENCES {quote_ident(fk.to_table)}{target}"
        )
    return f"CREATE TABLE {quote_ident(table.name)} (\n" + ",\n".join(lines) + "\n);"


def _ident_list(names: tuple[str, ...]) -> str:
    return ", ".join(quote_ident(n) for n in names)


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
