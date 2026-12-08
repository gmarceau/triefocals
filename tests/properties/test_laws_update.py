"""V1 laws for ``update``, ``has`` and the ``default=`` semantics (PT-L2).

Every law runs over every spelling of the path (``strategies.paths.spellings``),
so a raw path and the matching first-class lens are held to the same contract.

- update = set_ after get: ``update(s, p, f) == set_(s, p, f(get(s, p)))`` for an
  existing ``p``; ``f`` is drawn from transforms that fit the focus (int
  increment, str reverse, a constant, identity).
- An identity update changes nothing and returns ``s`` itself (``is``).
- ``has`` agrees with ``get``: ``has(s, p)`` is False exactly when ``get(s, p)``
  raises ``KeyError``, and exactly when ``get(s, p, D)`` returns a fresh sentinel
  ``D``. (The bead text states the first half inverted; this is the intended law.)
- Missing focus (the ``_api.update`` docstring): without ``default=``, ``KeyError``;
  with ``default=D``, the updater receives ``D`` and missing intermediates are
  created as for ``set_``, so ``update(s, p, f, default=D) == set_(s, p, f(D))``.
  On an existing focus ``default=`` is ignored.
- A non-callable updater raises ``TypeError`` (existing or missing focus alike).
"""

from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from strategies.data import containers, is_record, leaves
from strategies.paths import (
    Spelling,
    Token,
    _absent_first,
    any_path,
    existing_paths,
    has_existing_path,
    near_paths,
    spellings,
    typed_pads,
    walk,
)
from triefocals import Lens, get, has, set_, update

type Updater = Callable[[Any], Any]


def inc(x: Any) -> Any:
    return x + 1


def reverse(x: Any) -> Any:
    return x[::-1]


def identity(x: Any) -> Any:
    return x


def const(c: Any) -> Updater:
    def f(_: Any) -> Any:
        return c

    f.__qualname__ = f"const({c!r})"
    return f


def transforms(value: Any) -> st.SearchStrategy[Updater]:
    """Updaters that fit ``value``: inc for ints, reverse for strs, const and identity always."""
    fitting: list[st.SearchStrategy[Updater]] = [st.just(identity), leaves().map(const)]
    if isinstance(value, int):  # bools included: True + 1 == 2
        fitting.append(st.just(inc))
    if isinstance(value, str):
        fitting.append(st.just(reverse))
    return st.one_of(fitting)


def spelled(draw: st.DrawFn, toks: list[Token], s: object) -> Spelling:
    sp = spellings(toks, s)
    return sp[draw(st.sampled_from(sorted(sp)))]


@st.composite
def existing_case(draw: st.DrawFn) -> tuple[Any, Spelling, Updater]:
    s = draw(containers())
    assume(has_existing_path(s))
    toks = draw(existing_paths(s))
    p = spelled(draw, toks, s)
    return s, p, draw(transforms(get(s, p)))


@st.composite
def missing_case(draw: st.DrawFn) -> tuple[Any, Spelling]:
    s = draw(containers())
    assume(has_existing_path(s))
    toks, n_absent = draw(near_paths(s))
    if n_absent == 0:
        # near_paths drew no absent segment: add one under the (non-record) focus.
        node = walk(s, toks)
        assume(not is_record(node))
        absent = _absent_first(node)
        assume(absent)
        toks = [*toks, draw(st.sampled_from(absent))]
    p = spelled(draw, toks, s)
    # a typed index past the end never pads (triefocals-4az.76; tests/test_creation.py)
    assume(not (isinstance(p, Lens) and typed_pads(p, s)))
    return s, p


@st.composite
def any_case(draw: st.DrawFn) -> tuple[Any, Spelling]:
    s = draw(containers())
    return s, spelled(draw, draw(any_path()), s)


# ---- existing focus


@given(existing_case())
def test_update_is_set_after_get(case: tuple[Any, Spelling, Updater]) -> None:
    s, p, f = case
    assert update(s, p, f) == set_(s, p, f(get(s, p)))


@given(existing_case())
def test_update_ignores_default_on_existing_focus(case: tuple[Any, Spelling, Updater]) -> None:
    s, p, f = case
    assert update(s, p, f, default=object()) == update(s, p, f)


@given(existing_case())
def test_identity_update_returns_s_itself(case: tuple[Any, Spelling, Updater]) -> None:
    s, p, _ = case
    assert update(s, p, identity) is s


# ---- has vs get


@given(any_case())
def test_has_false_exactly_when_get_raises(case: tuple[Any, Spelling]) -> None:
    s, p = case
    try:
        get(s, p)
    except KeyError:
        raised = True
    else:
        raised = False
    assert has(s, p) is (not raised)


@given(any_case())
def test_has_false_exactly_when_get_returns_default(case: tuple[Any, Spelling]) -> None:
    s, p = case
    sentinel = object()
    assert has(s, p) is (get(s, p, default=sentinel) is not sentinel)


@given(existing_case())
def test_has_on_existing_paths(case: tuple[Any, Spelling, Updater]) -> None:
    s, p, _ = case
    assert has(s, p)


@given(missing_case())
def test_not_has_on_missing_paths(case: tuple[Any, Spelling]) -> None:
    s, p = case
    assert not has(s, p)


# ---- missing focus


@given(missing_case())
def test_update_missing_without_default_raises_keyerror(case: tuple[Any, Spelling]) -> None:
    s, p = case
    with pytest.raises(KeyError):
        update(s, p, identity)


@given(missing_case(), leaves(), st.sampled_from([identity, inc, reverse]))
def test_update_missing_with_default_is_set_of_f_default(
    case: tuple[Any, Spelling], d: Any, f: Updater
) -> None:
    s, p = case
    try:
        expected = set_(s, p, f(d))
    except TypeError:  # f doesn't fit d (inc on a str, reverse on an int)
        assume(False)
    assert update(s, p, f, default=d) == expected


@given(missing_case())
def test_update_missing_passes_default_to_updater(case: tuple[Any, Spelling]) -> None:
    s, p = case
    sentinel = object()
    seen: list[Any] = []

    def spy(x: Any) -> Any:
        seen.append(x)
        return x

    out = update(s, p, spy, default=sentinel)
    assert seen == [sentinel]
    assert get(out, p) is sentinel


# ---- non-callable updater


@given(st.one_of(existing_case().map(lambda c: c[:2]), missing_case()), leaves())
def test_non_callable_updater_raises_typeerror(case: tuple[Any, Spelling], v: Any) -> None:
    s, p = case
    with pytest.raises(TypeError):
        update(s, p, v)
    with pytest.raises(TypeError):
        update(s, p, v, default=0)
