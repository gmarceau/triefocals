"""PT-C2: ``check_laws`` catches planted broken lenses.

Each property builds a deliberately broken lens with the public constructor
``Lens.of(get, set)`` and asserts that ``triefocals.testing.check_laws`` raises an
``AssertionError`` whose message names the law that broke. The planted bugs:

1. getter/setter disagree: the setter writes a different key (or an off-by-one
   value) than the getter reads -> ``set-get``;
2. a setter that mutates ``s`` (returning ``s`` itself or a copy) -> ``mutated``;
3. a setter that drops the sibling keys of the focus -> ``set-set (restore)``;
4. a setter that returns the wrong root:
   - ignores the write and returns ``s`` -> ``set-get``;
   - returns a stale root (the focus written into a captured baseline, so the
     rest of ``s`` is lost) -> ``set-set (restore)``, as 3;
   - returns the inner node instead of the root -> ``set-get``: the post-set
     read cannot run, and ``check_laws`` reports that as an ``AssertionError``
     naming set-get, keeping the lens's exception as the cause instead of
     leaking it (finding triefocals-5l3.3; fixed in testing.py, unmarked below).

Why 3 and the stale root need the restore round-trip: the engine's identity
short-circuit (``Custom.over`` returns ``obj`` when the written value *is* the
one read) means ``set(s, get(s))`` never calls the broken setter, so get-set
holds; and set-get / set-set only compare foci or two outputs of the same broken
setter, which agree. ``check_laws`` therefore also runs the restore round-trip,
``set(set(s, v), get(s)) == s`` with ``v`` = ``a`` then ``b`` (derived from
set-set + get-set; finding triefocals-5l3.2, fixed in testing.py): only a setter
that keeps the whole source can put it back together.

Sources are a dict or a Map holding the focus under ``"k"`` (outside the PT-F2
key alphabet, so siblings never collide with it) plus at least one sibling.
Write values ``a``/``b`` are distinct ints from 100 up, so they differ from each
other and from every PT-F2 value (leaves are -9..9, bools, short strings, None).
"""

from collections.abc import Mapping
from typing import Any

from hypothesis import example, given
from hypothesis import strategies as st
from immutables import Map

from strategies.data import keys, values
from triefocals import Lens
from triefocals.testing import check_laws

FOCUS = "k"
OTHER = "k2"


# ---- data


def _assoc(s: Any, k: Any, v: Any) -> Any:
    """``s`` with ``s[k] = v``, same mapping type, ``s`` untouched."""
    if isinstance(s, Map):
        return s.set(k, v)
    return {**s, k: v}


def _drop(s: Any, k: Any) -> Any:
    if isinstance(s, Map):
        return s.delete(k)
    return {kk: vv for kk, vv in s.items() if kk != k}


@st.composite
def sources(draw: st.DrawFn, *, kind: type | None = None) -> Any:
    """A dict or Map with ``FOCUS`` plus 1-3 siblings from the PT-F2 alphabet."""
    sib = draw(st.dictionaries(keys(), values(max_leaves=6), min_size=1, max_size=3))
    focus = draw(values(max_leaves=6))
    d = {**sib, FOCUS: focus}
    t = kind if kind is not None else draw(st.sampled_from([dict, Map]))
    return Map(d) if t is Map else d


writes = st.lists(st.integers(100, 199), min_size=2, max_size=2, unique=True)


def _expect_caught(lens: Lens[Any, Any], s: Any, a: Any, b: Any, law: str) -> None:
    """``check_laws`` must raise an ``AssertionError`` whose message names ``law``."""
    try:
        check_laws(lens, s, a, b)
    except AssertionError as e:
        assert law in str(e), f"check_laws raised, but not naming {law!r}: {e}"
    else:
        raise AssertionError(f"check_laws did not catch the planted bug (expected {law!r})")


def _get_k(s: Mapping[Any, Any]) -> Any:
    return s[FOCUS]


# ---- 1. getter/setter disagree


@given(sources(), writes)
def test_setter_writes_other_key(s: Any, ab: list[int]) -> None:
    lens = Lens[Any, Any].of(_get_k, lambda s, v: _assoc(s, OTHER, v))
    _expect_caught(lens, s, ab[0], ab[1], "set-get")


@given(sources(), writes)
def test_setter_off_by_one(s: Any, ab: list[int]) -> None:
    lens = Lens[Any, Any].of(_get_k, lambda s, v: _assoc(s, FOCUS, v + 1))
    _expect_caught(lens, s, ab[0], ab[1], "set-get")


@given(sources(), writes)
def test_getter_reads_other_key(s: Any, ab: list[int]) -> None:
    # The getter reads a sibling slot the setter never touches.
    sib = next(k for k in s if k != FOCUS)
    lens = Lens[Any, Any].of(lambda s: s[sib], lambda s, v: _assoc(s, FOCUS, v))
    _expect_caught(lens, s, ab[0], ab[1], "set-get")


# ---- 2. setter mutates s


@given(sources(kind=dict), writes)
def test_setter_mutates_and_returns_s(s: dict[Any, Any], ab: list[int]) -> None:
    def bad_set(d: dict[Any, Any], v: Any) -> dict[Any, Any]:
        d[FOCUS] = v
        return d

    _expect_caught(Lens[Any, Any].of(_get_k, bad_set), s, ab[0], ab[1], "mutated")


@given(sources(kind=dict), writes)
def test_setter_mutates_and_returns_copy(s: dict[Any, Any], ab: list[int]) -> None:
    def bad_set(d: dict[Any, Any], v: Any) -> dict[Any, Any]:
        d[FOCUS] = v
        return dict(d)

    _expect_caught(Lens[Any, Any].of(_get_k, bad_set), s, ab[0], ab[1], "mutated")


@given(sources(kind=dict), writes)
def test_setter_mutates_a_sibling(s: dict[Any, Any], ab: list[int]) -> None:
    # Writes the focus correctly into a copy, but scribbles on s on the way.
    sib = next(k for k in s if k != FOCUS)

    def bad_set(d: dict[Any, Any], v: Any) -> dict[Any, Any]:
        d.pop(sib, None)
        return {**d, FOCUS: v}

    _expect_caught(Lens[Any, Any].of(_get_k, bad_set), s, ab[0], ab[1], "mutated")


# ---- 3. setter drops sibling keys


# Finding triefocals-5l3.2, fixed in testing.py: the restore round-trip
# (set(set(s, v), get(s)) == s) runs last, after the primary laws and the
# mutation check, so a sibling-dropping setter is named set-set (restore).
@example({"a": 0, FOCUS: 0}, [100, 101])
@given(sources(), writes)
def test_setter_drops_siblings(s: Any, ab: list[int]) -> None:
    lens = Lens[Any, Any].of(_get_k, lambda s, v: type(s)({FOCUS: v}))
    _expect_caught(lens, s, ab[0], ab[1], "set-set (restore)")


# ---- 4. setter returns the wrong root


@given(sources(), writes)
def test_setter_ignores_write(s: Any, ab: list[int]) -> None:
    lens = Lens[Any, Any].of(_get_k, lambda s, v: s)
    _expect_caught(lens, s, ab[0], ab[1], "set-get")


# Finding triefocals-5l3.2 (same gap as dropped siblings), fixed in testing.py:
# a setter writing into a stale baseline instead of s loses the rest of s,
# which only the restore round-trip sees.
@example({"a": 0, FOCUS: 0}, [100, 101])
@given(sources(), writes)
def test_setter_returns_stale_root(s: Any, ab: list[int]) -> None:
    baseline = _drop(s, next(k for k in s if k != FOCUS))
    lens = Lens[Any, Any].of(_get_k, lambda _s, v: _assoc(baseline, FOCUS, v))
    _expect_caught(lens, s, ab[0], ab[1], "set-set (restore)")


def _nested(s: Any) -> Any:
    """Move ``s`` one level down under ``"in"``, with a sibling ``"out"`` beside it."""
    return type(s)({"in": s, "out": 0})


def _set_inner_returns_inner(s: Any, v: Any) -> Any:
    return _assoc(s["in"], FOCUS, v)  # BUG: the inner node, not the root


# triefocals-5l3.3, fixed in testing.py: on the returned inner node the focus is
# missing, which used to leak the lens's KeyError instead of naming set-get;
# check_laws now reports the unreadable post-set source as a set-get failure
# (cause kept as __cause__, never leaked).
@example({"a": 0, FOCUS: 0}, [100, 101])
@given(sources(), writes)
def test_setter_returns_inner_node(s: Any, ab: list[int]) -> None:
    lens = Lens[Any, Any].of(lambda s: s["in"][FOCUS], _set_inner_returns_inner)
    _expect_caught(lens, _nested(s), ab[0], ab[1], "set-get")

