"""Tests for `qweiry.rows`: BIRD's set comparison, and a digest that agrees with it."""

import random

import pytest

from qweiry.rows import rows_digest, rows_match


def test_order_and_duplicates_do_not_matter():
    a = [(1, "x"), (2, "y")]
    b = [(2, "y"), (1, "x"), (1, "x")]
    assert rows_match(a, b)
    assert rows_digest(a) == rows_digest(b)


def test_a_missing_row_or_a_different_value_does_not_match():
    a = [(1, "x"), (2, "y")]
    for b in ([(1, "x")], [(1, "x"), (2, "Y")], [(1, "x"), (2, "y"), (3, "z")]):
        assert not rows_match(a, b)
        assert rows_digest(a) != rows_digest(b)


def test_column_order_inside_a_row_matters():
    assert not rows_match([(1, "x")], [("x", 1)])
    assert rows_digest([(1, "x")]) != rows_digest([("x", 1)])


@pytest.mark.parametrize(
    ("a", "b"),
    [(1, 1.0), (0, -0.0), (1, True), (10**20, 1e20), (-3, -3.0)],
)
def test_numbers_python_calls_equal_get_one_digest(a, b):
    assert rows_match([(a,)], [(b,)])
    assert rows_digest([(a,)]) == rows_digest([(b,)])


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (1, "1"),
        ("a", b"a"),
        (None, 0),
        (None, ""),
        (0.1 + 0.2, 0.3),
        (2**53 + 1, float(2**53 + 1)),
    ],
)
def test_values_python_calls_different_get_different_digests(a, b):
    assert not rows_match([(a,)], [(b,)])
    assert rows_digest([(a,)]) != rows_digest([(b,)])


def test_an_empty_result_matches_only_an_empty_result():
    assert rows_match([], [])
    assert rows_digest([]) == rows_digest([])
    assert rows_digest([]) != rows_digest([(None,)])


def test_something_that_is_not_a_sqlite_value_raises():
    with pytest.raises(TypeError):
        rows_digest([(object(),)])


def test_the_digest_agrees_with_set_equality_on_random_results():
    rng = random.Random(0)
    pool = [
        None,
        0,
        1,
        -1,
        2,
        1.0,
        0.5,
        -0.0,
        2.5,
        10**18,
        "a",
        "b",
        "1",
        "",
        b"a",
        b"",
        "é",
    ]

    def result():
        width = rng.choice([1, 2])
        return [
            tuple(rng.choice(pool) for _ in range(width))
            for _ in range(rng.randint(0, 4))
        ]

    for _ in range(5000):
        a, b = result(), result()
        assert (rows_digest(a) == rows_digest(b)) == rows_match(a, b), (a, b)
