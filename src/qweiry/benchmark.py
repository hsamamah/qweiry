"""What a benchmark must provide, and the rules every loader shares."""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from qweiry.download import MissingDatabase
from qweiry.models import Dataset, Question
from qweiry.paths import data_dir


class Benchmark(ABC):
    """One benchmark: how to fetch it (`download`) and how to read it (`load`).

    `load` is a template. It owns what must hold for every benchmark: the uid is
    `f"{name}:{native_id}"`, no uid repeats, and every `db_id` a question names has a
    `.sqlite` file. A subclass supplies only what differs, in three hooks:

    - `_records`: the benchmark's own ids and raw records, in file order.
    - `_fields`: one raw record to `Question` fields. Gold SQL and evidence are passed on as
      shipped, never repaired.
    - `_databases`: where the `.sqlite` files are.

    The root defaults to `<data_dir>/<dirname>`, and `dirname` defaults to `name`.
    """

    name: str
    dirname: str | None = None

    def root(self, root: Path | None = None) -> Path:
        return (
            Path(root) if root is not None else data_dir() / (self.dirname or self.name)
        )

    @abstractmethod
    def download(self, dest: Path | None = None) -> Path:
        """Fetch, verify and extract. Idempotent; returns the benchmark root."""

    @abstractmethod
    def _records(self, root: Path) -> Iterable[tuple[int | str, Any]]:
        """Yield `(native_id, raw_record)` in file order."""

    @abstractmethod
    def _fields(self, native_id: int | str, raw: Any, root: Path) -> dict[str, Any]:
        """Return `Question` fields except `benchmark`, `uid` and `native_id`.

        `db_id`, `question` and `gold_sql` are required; `evidence` and `difficulty` default
        to None.
        """

    @abstractmethod
    def _databases(self, root: Path, questions: list[Question]) -> dict[str, Path]:
        """Map `db_id` to its `.sqlite` path. Return what exists; `load` reports what is missing."""

    def load(self, root: Path | None = None) -> Dataset:
        """Read the extracted benchmark. No network.

        Raises `ValueError` on a repeated uid and `MissingDatabase`, naming every database
        without a `.sqlite` file, if any question's database is absent.
        """
        root = self.root(root)
        questions: list[Question] = []
        seen: set[str] = set()
        for native_id, raw in self._records(root):
            uid = f"{self.name}:{native_id}"
            if uid in seen:
                raise ValueError(f"duplicate uid {uid}")
            seen.add(uid)
            questions.append(
                Question(
                    benchmark=self.name,
                    uid=uid,
                    native_id=native_id,
                    **self._fields(native_id, raw, root),
                )
            )
        databases = self._databases(root, questions)
        missing = sorted({q.db_id for q in questions} - databases.keys())
        if missing:
            raise MissingDatabase(f"db_id without a .sqlite file: {missing}")
        return Dataset(benchmark=self.name, questions=questions, databases=databases)
