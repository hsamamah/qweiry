import hashlib
import shutil
import urllib.request
import zipfile
from pathlib import Path


class ChecksumMismatch(ValueError):
    """A downloaded or existing archive does not hash to its pinned sha256."""


class MissingDatabase(FileNotFoundError):
    """A question names a database that has no .sqlite file on disk."""


def sha256_of(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def verify_sha256(path: Path, expected: str) -> None:
    """Raise if path does not hash to expected. A size check would pass a corrupted
    or substituted file of the same length, so the hash is the whole test."""
    digest = sha256_of(path)
    if digest != expected:
        raise ChecksumMismatch(
            f"sha256 mismatch for {path}: got {digest}, pinned {expected}. "
            "Delete the file and refetch; nothing was extracted."
        )


def download(url: str, dest: Path) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url) as resp, tmp.open("wb") as out:
        shutil.copyfileobj(resp, out, length=1 << 20)
    tmp.replace(dest)


def is_macos_cruft(name: str) -> bool:
    """True for AppleDouble sidecars and macOS metadata, which are binary, not text.

    The release was zipped on a Mac, so it carries a `__MACOSX/` metadata mirror,
    `._*` AppleDouble sidecars and `.DS_Store` files. Both a `._*.csv` and a
    `.DS_Store` land *inside* a real `database_description/` directory, so a later
    glob of those directories would pick them up and die on UnicodeDecodeError
    when it decoded them as CSV. Filter at extraction time so the tree on disk is
    already clean for everything downstream.
    """
    if "__MACOSX" in Path(name).parts:
        return True
    base = Path(name).name
    return base.startswith("._") or base == ".DS_Store"


def extract_all(zip_file: Path, dest: Path) -> list[str]:
    """Extract to dest, skipping macOS cruft. Returns the skipped member names."""
    with zipfile.ZipFile(zip_file) as zf:
        skipped = [n for n in zf.namelist() if is_macos_cruft(n)]
        zf.extractall(dest, members=[n for n in zf.namelist() if not is_macos_cruft(n)])
    return skipped
