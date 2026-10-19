import hashlib
import shutil
import tarfile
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


def stream(url: str, dest: Path, *, timeout: float | None = None) -> None:
    """Copy `url` into `dest` as is. The caller owns atomicity; see `fetch`."""
    kwargs = {} if timeout is None else {"timeout": timeout}
    with urllib.request.urlopen(url, **kwargs) as resp, dest.open("wb") as out:
        shutil.copyfileobj(resp, out, length=1 << 20)


def fetch(url: str, dest: Path, *, timeout: float | None = None) -> None:
    """Stream `url` to `dest` through `<dest>.part`, so a failed or killed fetch never leaves
    a partial file under the final name."""
    tmp = dest.with_name(dest.name + ".part")
    try:
        stream(url, tmp, timeout=timeout)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    tmp.replace(dest)


def drive_url(file_id: str) -> str:
    """Public Google Drive file. `confirm=t` skips the virus-scan interstitial for big files."""
    return (
        f"https://drive.usercontent.google.com/download?id={file_id}"
        "&export=download&confirm=t"
    )


def swap_in(staged: Path, dest: Path) -> None:
    """Replace `dest` with the finished tree `staged`. Extract to a sibling first and call this
    last, so a killed run never leaves a half-written `dest` and an old tree is removed only
    once its successor is complete."""
    shutil.rmtree(dest, ignore_errors=True)
    staged.replace(dest)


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


def extract_all(archive: Path, dest: Path) -> list[str]:
    """Extract a .zip or .tar.gz to dest, skipping macOS cruft. Returns the skipped names."""
    if archive.name.endswith(".tar.gz"):
        with tarfile.open(archive) as tf:
            members = tf.getmembers()
            skipped = [m.name for m in members if is_macos_cruft(m.name)]
            keep = [m for m in members if not is_macos_cruft(m.name)]
            tf.extractall(dest, members=keep, filter="data")
        return skipped
    with zipfile.ZipFile(archive) as zf:
        skipped = [n for n in zf.namelist() if is_macos_cruft(n)]
        zf.extractall(dest, members=[n for n in zf.namelist() if not is_macos_cruft(n)])
    return skipped
