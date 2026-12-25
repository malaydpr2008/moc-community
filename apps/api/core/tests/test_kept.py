"""One answer for many phones is made anew by one request only."""

from typing import NoReturn

import pytest
from django.core.cache import cache

from core.kept import kept


@pytest.fixture(autouse=True)
def _empty_cache():
    cache.clear()
    yield
    cache.clear()


def _nobody() -> NoReturn:
    raise AssertionError("made although there is an answer")


def test_an_answer_is_made_once_and_given_to_all():
    assert kept("k", 60, lambda: ["new"]) == ["new"]
    assert kept("k", 60, _nobody) == ["new"]
    cache.delete("k")  # A save throws it away: the next one is new.
    assert kept("k", 60, lambda: ["newer"]) == ["newer"]


def test_while_one_makes_the_new_answer_the_others_get_the_old_one():
    kept("k", 0, lambda: "old")  # Kept for no time at all, so it is old at once.
    meanwhile = []

    def make() -> str:
        meanwhile.append(kept("k", 0, _nobody))
        return "new"

    assert kept("k", 60, make) == "new"
    assert meanwhile == ["old"]
    assert kept("k", 60, _nobody) == "new"


def test_after_a_failure_the_next_one_tries_again():
    kept("k", 0, lambda: "old")

    def fails() -> NoReturn:
        raise ValueError

    with pytest.raises(ValueError):
        kept("k", 60, fails)
    assert kept("k", 60, lambda: "new") == "new"
