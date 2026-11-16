"""BIRD column descriptions: one CSV per table under `<db>/database_description/` (D5).

Measured on all 11 dev databases (2026-11-08): 75 CSVs, 798 rows for 798 columns, every row's
`original_column_name` equals a real column exactly, no duplicates. 71 files are UTF-8 (with a
BOM) and 4 are cp1252, so each file is decoded as UTF-8 first and cp1252 if that fails.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from qweiry.bird import DATABASES_REL
from qweiry.paths import data_dir

__all__ = [
    "Description",
    "load_descriptions",
    "read_descriptions",
    "schema_descriptions",
]

_FOLDER = "database_description"


@dataclass(frozen=True)
class Description:
    """What BIRD says about one column, as shipped. Empty strings stay empty."""

    table: str
    column: str  # the real column name (`original_column_name`)
    readable_name: str  # `column_name`
    description: str  # `column_description`
    data_format: str
    value_description: str

    def text(self) -> str:
        """The one description text for this column: the description, then the value notes, on separate lines (D5).

        Agreed 2026-11-11 (Hani and Amanpreet): the readable name is left out, because in 111 of BIRD's 798 columns it
        repeats the description word for word, so a sentence would occur twice and could not be removed exactly once.
        The schema text (`Schema.with_descriptions`) and the description scrub (`variants`) both use this, so the
        sentence a variant removes is always one the model would have seen.
        """
        return "\n".join(t for t in (self.description, self.value_description) if t)


def schema_descriptions(
    descriptions: dict[tuple[str, str], Description],
) -> dict[str, dict[str, str]]:
    """One database's descriptions as `{table: {column: text}}`, the shape `Schema.with_descriptions` takes.

    Columns whose text is empty are left out, so they show no comment.
    """
    out: dict[str, dict[str, str]] = {}
    for (table, column), d in descriptions.items():
        if d.text():
            out.setdefault(table, {})[column] = d.text()
    return out


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252")


def read_descriptions(db_dir: Path) -> dict[tuple[str, str], Description]:
    """Every description for one database, keyed by (table, column). A database without the folder
    gives an empty dict. The table is the CSV's file name, which equals the table name."""
    out: dict[tuple[str, str], Description] = {}
    for path in sorted((db_dir / _FOLDER).glob("*.csv")):
        table = path.stem
        text = _decode(path.read_bytes())
        for row in csv.DictReader(io.StringIO(text, newline="")):
            column = (row["original_column_name"] or "").strip()
            if not column:
                continue
            key = (table, column)
            if key in out:
                raise ValueError(f"{path}: duplicate description for {column!r}")
            out[key] = Description(
                table=table,
                column=column,
                readable_name=(row["column_name"] or "").strip(),
                description=(row["column_description"] or "").strip(),
                data_format=(row["data_format"] or "").strip(),
                value_description=(row["value_description"] or "").strip(),
            )
    return out


def load_descriptions(
    root: Path | None = None,
) -> dict[str, dict[tuple[str, str], Description]]:
    """All BIRD databases: {db_id: {(table, column): Description}}. `root` defaults to
    `<data_dir>/bird`."""
    root = Path(root) if root is not None else data_dir() / "bird"
    base = root / DATABASES_REL
    return {p.name: read_descriptions(p) for p in sorted(base.iterdir()) if p.is_dir()}
