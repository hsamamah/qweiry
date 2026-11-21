"""Offline tests for `qweiry.naming`: the one rule for "does this text name that column?" (D6, D15)."""

import pytest

from qweiry.naming import mentions, remove_sentence, sentences, words


def test_words_split_case_punctuation_and_digits():
    assert words("Free Meal Count (K-12)") == ["free", "meal", "count", "k", "12"]
    assert words("CDSCode") == ["cds", "code"]
    assert words("CreaionDate") == ["creaion", "date"]
    assert words("home_team_api_id") == ["home", "team", "api", "id"]


def test_exact_and_case_insensitive_matches():
    assert mentions("the Phone number of the school", "Phone")
    assert mentions("PHONE is listed", "phone")
    assert mentions(
        "rate = `Free Meal Count (K-12)` / `Enrollment (K-12)`",
        "Free Meal Count (K-12)",
    )


def test_a_misspelt_column_still_matches_the_correct_spelling():
    # The database has "CreaionDate"; the evidence says "CreationDate" (notebook 06, defect 1).
    assert mentions("CreationDate is when the account was made", "CreaionDate")


def test_a_spelling_variant_matches():
    assert mentions("the color of the car", "colour")
    assert mentions("the colour of the car", "color")


def test_words_must_be_next_to_each_other_and_in_order():
    assert not mentions("meal is free; the count is high", "Free Meal Count")
    assert not mentions("count meal free", "free meal count")


def test_short_words_must_match_exactly():
    assert not mentions("this is a list", "id")
    assert mentions("the id of the row", "id")


def test_two_letters_of_difference_do_not_match():
    assert not mentions("a photo of the school", "phone")


def test_a_name_with_no_words_matches_nothing():
    assert not mentions("anything at all", "___")


def test_sentences_split_at_semicolons_full_stops_and_newlines():
    text = "rate = a / b; b means total.\nNote the unit is 0.5 kg. Done"
    assert sentences(text) == [
        "rate = a / b",
        "b means total.",
        "Note the unit is 0.5 kg.",
        "Done",
    ]


def test_every_sentence_is_a_substring_of_the_text():
    text = "x = 1; y means total. z"
    assert all(s in text for s in sentences(text))


@pytest.mark.parametrize(
    ("text", "sentence", "expected"),
    [
        ("x; y; z", "y", "x; z"),
        ("x; y; z", "z", "x; y"),
        ("x; y; z", "x", "y; z"),
        ("only one", "only one", ""),
        ("First. Second. Third.", "Second.", "First. Third."),
    ],
)
def test_remove_sentence_takes_its_separator_with_it(text, sentence, expected):
    assert remove_sentence(text, sentence) == expected


def test_removing_a_sentence_that_is_not_there_raises():
    with pytest.raises(ValueError, match="0 times"):
        remove_sentence("x; y", "q")


def test_removing_a_sentence_that_occurs_twice_raises():
    with pytest.raises(
        ValueError, match="evidence: the sentence to remove occurs 2 times"
    ):
        remove_sentence("A. A.", "A.", where="evidence")


def test_without_fuzzy_only_the_exact_words_match():
    assert not mentions("CreationDate is when", "CreaionDate", fuzzy=False)
    assert not mentions("the colour of the car", "color", fuzzy=False)
    assert mentions("the Color of the car", "color", fuzzy=False)
    assert mentions("Free Meal Count here", "FreeMealCount", fuzzy=False)


def test_a_plural_matches_for_words_of_any_length():
    # A real refusal from the 2026-11-21 timing run, on a variant hiding `birth_date`.
    assert mentions("no information about clients' birth dates", "birth_date")
    assert mentions("the ids of the rows", "id")
    assert mentions("the note column", "Notes")  # the column can be the plural one
    assert mentions("all the boxes", "box")
    assert not mentions("this is a list", "id")  # "is" is not "id" plus s
    assert not mentions(
        "the birth dates", "birth_date", fuzzy=False
    )  # exact mode stays exact
