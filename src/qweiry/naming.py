"""Does a piece of text name a column? One rule, used wherever the project asks that question.

The evidence scrub (D6) asks it of each sentence of a question's evidence, to remove the sentence that names a hidden
column. The strict abstention check (D15) asks it of an abstention's reason. Both import `mentions` from here, so the
rule lives in one place (D32).

The rule, in plain terms: split the column name and the text into lower-case words, then look for the column's words, in
order and next to each other, in the text. Two words match when they are equal, or when both are at least 5 letters long
and differ by one letter (an insertion, a deletion or a substitution). That second part is deliberate. BIRD's databases
contain misspelt names (the column `CreaionDate` while the evidence says "CreationDate") and spelling variants ("colour"
for "color"), and run 2's exact whole-word match missed both (notebook 06, defect 1). Words under 5 letters must match
exactly, so "id" does not match "is", except that a plural made by adding "s" or "es" also matches, for words of any
length: "birth dates" names `birth_date` (a refusal in the 2026-11-21 timing run said exactly that, and the strict
check missed it).

What the rule does not do: tell a column's name apart from the same word used as plain English. A column called `name`
matches every sentence that contains the word "name". That errs towards removing too much, never too little, and the
scrub records the sentence it removed, so a reader can see it.
"""

from __future__ import annotations

import operator
import re

__all__ = ["mentions", "remove_sentence", "sentences", "words"]

# A word is a run of capitals not followed by a lower-case letter (`CDS` in `CDSCode`), a capital or lower-case run
# (`Code`, `free`), or digits (`12` in `K-12`).
_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
# Evidence is split where a reader would pause: after a full stop that ends a sentence, at `;`, and at a new line.
# A full stop inside a number (`0.5`) is not followed by a space, so it does not split.
_SENTENCE_END = re.compile(r"(?<=\.)\s+|\s*;\s*|\n+")
_MIN_FUZZY = 5


def words(text: str) -> list[str]:
    """Lower-case words of `text`: `Free Meal Count (K-12)` gives free, meal, count, k, 12."""
    return [w.lower() for w in _WORD.findall(text)]


def sentences(text: str) -> list[str]:
    """The pieces of `text` split at sentence ends, each exactly as written (no stripping inside a piece)."""
    return [s for s in (p.strip() for p in _SENTENCE_END.split(text)) if s]


def mentions(text: str, name: str, *, fuzzy: bool = True) -> bool:
    """True when `text` contains the words of `name` in order, allowing one letter of difference per long word and a
    plural ("s" or "es") of any word.

    With `fuzzy=False` every word must be equal, with no plurals either: the whole name, spelt as the database spells it. The description
    scrub uses that (D5), because descriptions are long and a near-match there removes text that merely sounds alike.
    """
    want, have = words(name), words(text)
    if not want:
        return False
    close = _close if fuzzy else operator.eq
    return any(
        all(close(w, have[i + j]) for j, w in enumerate(want))
        for i in range(len(have) - len(want) + 1)
    )


def remove_sentence(text: str, sentence: str, *, where: str = "the text") -> str:
    """`text` without `sentence`, and without the separator that joined it to its neighbour.

    `sentence` must occur exactly once, so a variant record says unambiguously what was cut; anything else is a bug in
    whoever built the variant, so it raises. `where` names the text in that error. `apply_variant` uses this for both
    the evidence and the descriptions, so there is one rule for removing a sentence (D32).
    """
    count = text.count(sentence)
    if count != 1:
        raise ValueError(
            f"{where}: the sentence to remove occurs {count} times, expected exactly once: {sentence!r}"
        )
    start = text.find(sentence)
    before, after = text[:start], text[start + len(sentence) :]
    # Remove one separator, from the right side if there is one, otherwise from the left.
    stripped_after = re.sub(r"^\s*;?\s*", "", after)
    if stripped_after != after:
        after = stripped_after
    else:
        before = re.sub(r"\s*;?\s*$", "", before)
    return (before + after).strip()


def _close(a: str, b: str) -> bool:
    if a == b or _plural(a, b) or _plural(b, a):
        return True
    return len(a) >= _MIN_FUZZY and len(b) >= _MIN_FUZZY and _one_edit(a, b)


def _plural(singular: str, other: str) -> bool:
    """`other` is `singular` with "s" or "es" added: "dates" for `date`, "ids" for `id`."""
    return other in (singular + "s", singular + "es")


def _one_edit(a: str, b: str) -> bool:
    """Equal except for one inserted, deleted or substituted letter."""
    if abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    if len(a) == len(b):
        return a[i + 1 :] == b[i + 1 :]
    if len(a) > len(b):
        a, b = b, a
    return a[i:] == b[i + 1 :]
