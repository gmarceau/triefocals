"""Typing limits of at(v) (value-bound-focus.md, question 6). Green under mypy --strict."""

from __future__ import annotations

from typing import Any, Never, assert_type

from immutables import Map

from triefocals import Lens

from focus_model import Focus, at

type Tweets = tuple[tuple[int, int], ...]
type Following = Map[int, bool]
type User = Map[str, Tweets | Following]
type State = Map[int, User]


def _static(anything: Any, state: State, obj: object) -> None:
    """Type-checked, never run."""
    # -- L1: at(x) with x: Any matches two overloads (type[T] and S) with different
    # results, so mypy infers plain Any: untyped all the way down, any key accepted.
    assert_type(at(anything), Any)
    assert_type(at(anything) / "a" / 3, Any)

    # -- L2: a PEP 695 alias root is FULLY typed: S comes from the value's declared
    # type, so the alias is never passed as a type (contrast at[State]: untyped).
    assert_type(at[State], Lens[Any, Any])
    assert_type(at(state) / 7, Focus[State, User])
    assert_type(at(state) / 7 / "tweets", Focus[State, Tweets | Following])

    # -- L3: a union in the Map value type: the read is the union; / past it is rejected
    tweets = at(state) / 7 / "tweets"
    assert_type(tweets.get(()), Tweets | Following)
    tweets / 0  # type: ignore[operator]
    tweets.set(((1, 2),))  # any union member is accepted at any key (as with Lens)
    tweets.set(Map({3: True}))  # ... including the wrong one
    assert_type(tweets.check(Map[int, bool]) / 3, Focus[State, bool])  # narrowed by check()

    # -- L4: object is not Any: nothing is addressable
    at(obj) / "a"  # type: ignore[operator]

    # -- L5: a bare Map() literal infers Map[Never, Never]: every key is rejected
    assert_type(at(Map()), Focus[Map[Never, Never], Map[Never, Never]])
    at(Map()) / "a"  # type: ignore[operator]


def _unannotated_literal() -> None:
    m = Map({"a": Map({"b": 1})})  # inferred from the literal: fine
    assert_type(at(m) / "a" / "b", Focus[Map[str, Map[str, int]], int])


class Holder:
    def __init__(self) -> None:
        self.trips: Map[str, Map[str, int]] = Map()  # the declared type wins over Map()

    def bump(self, s: str, e: str) -> None:
        f = at(self.trips) / s / e
        assert_type(f, Focus[Map[str, Map[str, int]], int])
        self.trips = f.update(lambda n: n + 1, default=0)


if __name__ == "__main__":
    h = Holder()
    h.bump("a", "b")
    h.bump("a", "b")
    assert h.trips == Map(a=Map(b=2))

    # A focus is bound to the value it was built from: after a write it is stale.
    f = at(h.trips) / "a" / "b"
    h.trips = f.set(10)
    assert f.get() == 2 and (at(h.trips) / "a" / "b").get() == 10
    print("probe_limits: runtime ok")
