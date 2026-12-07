"""The at[T] / at(v) / at() split (value-bound-focus.md, section 2). Green under mypy --strict."""

from __future__ import annotations

from typing import Any, assert_type

from immutables import Map

from triefocals import Lens

from focus_model import Focus, UseAtBracketsForAType, at

type State = Map[int, Map[str, int]]
Trips = Map[str, Map[str, int]]


def _static(trips: Trips, state: State, cls: type[Map[str, int]]) -> None:
    """Type-checked, never run."""
    # brackets: a reusable lens over any T (parametrized generics, variables, aliases)
    assert_type(at[Trips], Lens[Trips, Trips])
    # (.key: the final typed / is not in src yet; at[T] / k will read the same)
    assert_type(at[Map[str, Map[str, int]]].key("a").key("b"), Lens[Map[str, Map[str, int]], int])
    assert_type(at[cls], Lens[Map[str, int], Map[str, int]])
    assert_type(at[State], Lens[Any, Any])  # a PEP 695 alias as a TYPE stays untyped
    # parens: a Focus on this value
    assert_type(at(trips), Focus[Trips, Trips])
    assert_type(at(state) / 1 / "x", Focus[State, int])  # ... while the same alias via a VALUE is typed
    # no argument: the untyped identity lens
    assert_type(at(), Lens[Any, Any])
    # a type in parens: any use is a static error, and it raises at runtime
    assert_type(at(Trips), UseAtBracketsForAType)
    at(Trips) / "a"  # type: ignore[operator]
    at(Trips).get()  # type: ignore[attr-defined]


if __name__ == "__main__":
    for bad in (Map[str, int], Map, int, "grid", 3, ["a"]):
        try:
            at(bad)
        except TypeError as e:
            print("at(%r) -> TypeError: %s" % (bad, e))
        else:
            raise AssertionError(bad)
    assert at[Trips] == at() and at[Trips].root is Trips
    print("probe_at: runtime ok")
