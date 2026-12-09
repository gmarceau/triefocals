"""pydash parity on plain dict/list data (PT-D1).

triefocals' ``get`` / ``has`` / ``set_`` / ``update`` / ``unset`` must match
``pydash.get`` / ``has`` / ``set_`` / ``update`` / ``unset`` (8.1.0) on record-free
dict/list data, except where the PT-F4 classifier
(:func:`strategies.divergence.classify`) flags a documented divergence
(``docs/differences-from-pydash.md``). Each property:

- draws plain data (``plain_containers``) and a path that exists, nearly exists
  (an existing prefix plus 0-2 absent segments) or is arbitrary;
- labels the case with ``hypothesis.event`` - one event per divergence class
  the classifier names, ``parity`` for a clean case - so
  ``pytest --hypothesis-show-statistics`` shows what was exercised;
- skips flagged cases (``hypothesis.assume``) and compares the rest.

Comparison rules:

- Each side gets its own deep copy. pydash mutates dicts/lists in place on
  writes, so its *returned* object (``set_``, ``update``) or its post-state
  (``unset``, which returns a bool) is compared against triefocals' return value.
- Equal means strictly equal: the same types all the way down, so a created
  ``Map``/``tuple`` never passes for a ``dict``/``list`` (the classifier flags
  ``container-creation`` for that).
- Both raising counts as agreement; exception types aren't compared (they
  aren't a documented divergence, and pydash's are incidental: ``TypeError``
  from ``hasattr(None, 0)``, ``IndexError`` from list writes...).

``unset-return`` is flagged on every unset; it's labelled, not skipped. Instead
of comparing return values, the post-states are compared, and pydash's bool
must say whether triefocals changed anything (``unset`` returns ``obj``
*itself* for a no-op).

Paths are passed to both libraries in the same spelling, drawn from the ones
both accept: the token ``list``, the ``dotted`` and ``bracket`` strings (so
pydash's own string parser is exercised against ours) and a bare ``int`` (see
``strategies.paths`` for why some spellings are partial). The lens spellings
are triefocals-only and covered by PT-L5/PT-L6.

The removal rule (triefocals-4az.86.20) refuses every ``unset`` whose last
container is a raw dict (``removal-refused``, skipped here like any flagged case),
so the unset parity is on list removals and absent containers.

Coverage: on record-free dict/list data, ``immutable-write`` and
``unset-field`` cannot arise (no tuple, namedtuple or frozen dataclass to write
into; no record field to remove); PT-D2/PT-D3 cover them.
:func:`test_every_plain_divergence_class_is_exercised` checks that every other
class is hit by the case strategy.
"""

import copy
from collections import Counter
from typing import Any

import pydash
import pytest
from hypothesis import assume, event, example, given, settings
from hypothesis import strategies as st

import triefocals as tf
from strategies.data import plain_containers
from strategies.divergence import (
    DIVERGENCES,
    IMMUTABLE_WRITE,
    UNSET_FIELD,
    UNSET_RETURN,
    Op,
    classify,
    reads_via_int_fallback,
)
from strategies.paths import (
    Token,
    any_path,
    existing_paths,
    has_existing_path,
    near_paths,
    spellings,
    tokens,
)

PLAIN_DIVERGENCES: frozenset[str] = DIVERGENCES - {IMMUTABLE_WRITE, UNSET_FIELD}
"""The divergence classes reachable on record-free dict/list data."""

PYDASH_SPELLINGS: tuple[str, ...] = ("list", "dotted", "bracket", "int")
"""The spellings both libraries parse (lens forms are triefocals-only)."""

VALUE = "V"
DEFAULT = "D"


def _upd(x: Any) -> Any:
    return ("U", x)


def strict_eq(a: Any, b: Any) -> bool:
    """Deep equality that also requires the same types (``tuple != list``, ``0 != '0'`` keys)."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        if len(a) != len(b):
            return False
        bkeys = {(type(k), k): k for k in b}
        return all(
            (type(k), k) in bkeys and strict_eq(v, b[bkeys[(type(k), k)]]) for k, v in a.items()
        )
    if isinstance(a, list | tuple):
        return len(a) == len(b) and all(strict_eq(x, y) for x, y in zip(a, b, strict=True))
    return bool(a == b)


def _run(fn: Any) -> tuple[str, Any]:
    try:
        return ("ok", fn())
    except Exception as e:
        return ("raise", type(e).__name__)


def assert_same(ours: tuple[str, Any], theirs: tuple[str, Any]) -> None:
    """Both raise (any exception types), or both return strictly equal results."""
    agree = ours[0] == theirs[0] and (ours[0] == "raise" or strict_eq(ours[1], theirs[1]))
    assert agree, f"triefocals {ours!r} != pydash {theirs!r}"


# ---- cases


def _twinned(data: Any, toks: list[Token]) -> list[Token]:
    """``toks`` with every int token that addresses an int dict key respelled as its str twin.

    ``0`` -> ``'0'`` reads the same int key through the one-way ``int(key)``
    fallback (unless ``'0'`` is present too), the setup of ``slot-difference``.
    """
    out: list[Token] = []
    node = data
    for t in toks:
        out.append(str(t) if isinstance(t, int) and isinstance(node, dict) else t)
        node = node[t]
    return out


@st.composite
def paths_for(draw: st.DrawFn, data: Any) -> list[Token]:
    """An existing / near / arbitrary path, or one of two targeted kinds.

    - ``twin``: an existing path with int dict keys addressed by their str twins
      (reaches ``slot-difference``).
    - ``past``: an existing path plus 1-2 tokens below its focus, often a leaf
      (reaches ``none-intermediate`` through ``None`` leaves, and ``leaf-write``
      through ``str`` leaves).
    """
    kind = draw(st.sampled_from(["existing", "near", "any", "twin", "past"]))
    if kind == "any" or not has_existing_path(data):
        return draw(any_path())
    if kind == "near":
        return draw(near_paths(data))[0]
    toks = draw(existing_paths(data))
    if kind == "twin":
        return _twinned(data, toks)
    if kind == "past":
        below: st.SearchStrategy[Token] = st.one_of(st.sampled_from([0, 1, "0"]), tokens())  # char indexes of a str leaf
        return toks + draw(st.lists(below, min_size=1, max_size=2))
    return toks


@st.composite
def cases(draw: st.DrawFn) -> tuple[Any, list[Token], Any]:
    """``(data, tokens, spelled)``: plain data, a token list, and one shared spelling of it."""
    data = draw(plain_containers())
    toks = draw(paths_for(data))
    sp = spellings(toks)
    name = draw(st.sampled_from([n for n in PYDASH_SPELLINGS if n in sp]))
    event(f"spelling: {name}")
    return data, toks, sp[name]


def label(data: Any, toks: list[Token], op: Op, *, ignore: frozenset[str] = frozenset()) -> None:
    """Record the case's divergence classes as events; skip it if any isn't ignored."""
    labels = classify(data, toks, op)
    for name in sorted(labels):
        event(f"divergence: {name}")
    if reads_via_int_fallback(data, toks):
        event("coverage: int(key) read fallback")
    flagged = labels - ignore
    if not flagged:
        event("parity")
    assume(not flagged)


# ---- the properties


@given(cases())
@example(({"a": {0: "x"}}, ["a", "0"], "a.0"))  # one-way fallback: '0' reads 0
@example(({"a": {"0": "s"}}, ["a", 0], "a[0]"))  # ...but 0 never reads '0': both missing
def test_get_parity(case: tuple[Any, list[Token], Any]) -> None:
    data, toks, p = case
    label(data, toks, "get")
    assert_same(
        _run(lambda: tf.get(copy.deepcopy(data), p)),
        _run(lambda: pydash.get(copy.deepcopy(data), p)),
    )


@given(cases())
@example(({"a": None}, ["a", "b"], "a.b"))  # a None intermediate: the default
@example(({"a": None}, ["a"], "a"))  # a None leaf is a value, not missing
def test_get_with_default_parity(case: tuple[Any, list[Token], Any]) -> None:
    """With a default, a missing path agrees too: ``missing-keyerror`` is only about no default."""
    data, toks, p = case
    label(data, toks, "get", ignore=frozenset({"missing-keyerror"}))
    assert_same(
        _run(lambda: tf.get(copy.deepcopy(data), p, default=DEFAULT)),
        _run(lambda: pydash.get(copy.deepcopy(data), p, DEFAULT)),
    )


@given(cases())
@example(({"a": {0: "x"}}, ["a", "0"], "a.0"))
@example(({"a": {"0": "s"}}, ["a", 0], "a[0]"))
@example(({"a": None}, ["a", "b"], "a.b"))
def test_has_parity(case: tuple[Any, list[Token], Any]) -> None:
    data, toks, p = case
    label(data, toks, "has")
    assert_same(
        _run(lambda: tf.has(copy.deepcopy(data), p)),
        _run(lambda: pydash.has(copy.deepcopy(data), p)),
    )


@given(cases())
@example(({"a": [1, 2]}, ["a", 4], "a[4]"))  # past the end pads with None
@example(({"a": 5}, ["a", "b"], "a.b"))  # through a leaf int: both raise
def test_set_parity(case: tuple[Any, list[Token], Any]) -> None:
    data, toks, p = case
    label(data, toks, "set")
    assert_same(
        _run(lambda: tf.set_(copy.deepcopy(data), p, VALUE)),
        _run(lambda: pydash.set_(copy.deepcopy(data), p, VALUE)),
    )


@given(cases())
@example(({"a": {"b": None}}, ["a", "b"], "a.b"))  # a None leaf is passed as is
@example(({"a": [1, 2]}, ["a", 1], "a[1]"))
def test_update_parity(case: tuple[Any, list[Token], Any]) -> None:
    data, toks, p = case
    label(data, toks, "update")
    assert_same(
        _run(lambda: tf.update(copy.deepcopy(data), p, _upd)),
        _run(lambda: pydash.update(copy.deepcopy(data), p, _upd)),
    )


@given(cases())
@example(({"a": None}, ["a", "b"], "a.b"))  # pydash no-ops at a None intermediate
def test_update_default_parity(case: tuple[Any, list[Token], Any]) -> None:
    """``update(default=)`` vs pydash ``update``, which has no default (its updater sees None)."""
    data, toks, p = case
    label(data, toks, "update_default")
    assert_same(
        _run(lambda: tf.update(copy.deepcopy(data), p, _upd, default=DEFAULT)),
        _run(lambda: pydash.update(copy.deepcopy(data), p, _upd)),
    )


def _pydash_unset(data: Any, p: Any) -> tuple[bool, Any]:
    d = copy.deepcopy(data)
    return pydash.unset(d, p), d


@given(cases())
@example(({"a": [1, 2, 3]}, ["a", 0], "a[0]"))  # later elements shift down
@example(({"a": [1]}, ["a", 3], "a[3]"))  # missing: no-op, False
@example(({"a": None}, ["a", "b"], "a.b"))  # None intermediate: no-op, False
def test_unset_parity(case: tuple[Any, list[Token], Any]) -> None:
    """Same post-state; pydash's bool says whether triefocals returned a new object."""
    data, toks, p = case
    label(data, toks, "unset", ignore=frozenset({UNSET_RETURN}))
    mine = copy.deepcopy(data)
    ours = _run(lambda: tf.unset(mine, p))
    theirs = _run(lambda: _pydash_unset(data, p))
    assert_same(ours, (theirs[0], theirs[1][1] if theirs[0] == "ok" else theirs[1]))
    if ours[0] == "ok":
        removed, _ = theirs[1]
        assert removed == (ours[1] is not mine), (removed, ours[1], mine)


# ---- coverage: the case strategy reaches every applicable divergence class


OPS_BY_TEST: tuple[Op, ...] = ("get", "has", "set", "update", "update_default", "unset")


def test_every_plain_divergence_class_is_exercised() -> None:
    """Every class in ``PLAIN_DIVERGENCES`` is flagged on some generated case.

    This makes the event statistics' claim checkable in ``task check``: the
    skips above are not hiding a class the strategy never reaches.
    """
    seen: Counter[str] = Counter()

    @settings(max_examples=600, derandomize=True, database=None)
    @given(cases())
    def collect(case: tuple[Any, list[Token], Any]) -> None:
        data, toks, _ = case
        for op in OPS_BY_TEST:
            seen.update(classify(data, toks, op))

    collect()
    missing = PLAIN_DIVERGENCES - seen.keys()
    assert not missing, f"never exercised: {sorted(missing)} (seen {dict(seen)})"
    # Records and tuples never occur in plain data, so neither can these. A None
    # intermediate followed by an int token is none-intermediate, not
    # immutable-write (triefocals-5l3.1).
    assert IMMUTABLE_WRITE not in seen, dict(seen)
    assert UNSET_FIELD not in seen, dict(seen)


# ---- example-based: clean cases (no divergence), checked against pydash too


CLEAN: list[tuple[Op, Any, Any, Any]] = [
    # (op, data, path, expected) - expected is pydash's result too
    ("get", {"a": {"b": [10, 20]}}, "a.b[1]", 20),
    ("get", {"a": {"b": [10, 20]}}, ["a", "b", 0], 10),
    ("get", {"a": {0: "x"}}, "a.0", "x"),  # one-way int(key) fallback
    ("get", {"a": None}, "a", None),  # a None leaf is a value
    ("get", [[1, [2, 3]]], "[0][1][1]", 3),
    ("get", {"0": "s", 0: "i"}, 0, "i"),  # bare int: the int key
    ("get", {"0": "s", 0: "i"}, "0", "s"),  # str: the str key first
    ("has", {"a": {"b": None}}, "a.b", True),
    ("has", {"a": None}, "a.b", False),
    ("has", {"a": [1]}, "a[1]", False),
    ("has", {"a": {"0": "s"}}, "a[0]", False),  # int never falls back to '0'
    ("has", {"a": {0: "x"}}, "a.0", True),
    ("set", {"a": {"b": 1}}, "a.b", {"a": {"b": "V"}}),
    ("set", {"a": {}}, "a.c", {"a": {"c": "V"}}),
    ("set", {"a": [1]}, "a[3]", {"a": [1, None, None, "V"]}),  # padding
    ("set", {"a": [1, 2]}, "a[2]", {"a": [1, 2, "V"]}),  # append
    ("set", {"a": {"0": 1, 0: 2}}, "a.0", {"a": {"0": "V", 0: 2}}),
    ("set", [{"a": 1}], "[0].a", [{"a": "V"}]),
    ("update", {"a": {"b": 1}}, "a.b", {"a": {"b": ("U", 1)}}),
    ("update", {"a": [1, 2]}, ["a", 0], {"a": [("U", 1), 2]}),
    ("update", {"a": {0: 1}}, ["a", 0], {"a": {0: ("U", 1)}}),
    # unset: a raw dict refuses removal (removal-refused, triefocals-4az.86.20), so the
    # clean cases remove from a list or cross an absent container
    ("unset", {"a": [1, 2, 3]}, "a[1]", {"a": [1, 3]}),
    ("unset", [[1, 2], 3], "[0][0]", [[2], 3]),
    ("unset", {"a": [1]}, "a[5]", {"a": [1]}),  # missing: unchanged
    ("unset", {"a": None}, "a.b", {"a": None}),  # None intermediate: unchanged
]


def _both(op: Op, data: Any, p: Any) -> tuple[Any, Any]:
    if op == "get":
        return tf.get(copy.deepcopy(data), p), pydash.get(copy.deepcopy(data), p)
    if op == "has":
        return tf.has(copy.deepcopy(data), p), pydash.has(copy.deepcopy(data), p)
    if op == "set":
        return tf.set_(copy.deepcopy(data), p, VALUE), pydash.set_(copy.deepcopy(data), p, VALUE)
    if op == "update":
        return tf.update(copy.deepcopy(data), p, _upd), pydash.update(copy.deepcopy(data), p, _upd)
    assert op == "unset"
    return tf.unset(copy.deepcopy(data), p), _pydash_unset(data, p)[1]


@pytest.mark.parametrize(("op", "data", "path", "expected"), CLEAN)
def test_clean_examples(op: Op, data: Any, path: Any, expected: Any) -> None:
    ours, theirs = _both(op, data, path)
    assert strict_eq(ours, expected), ours
    assert strict_eq(theirs, expected), theirs


@pytest.mark.parametrize(("op", "data", "path", "expected"), CLEAN)
def test_clean_examples_are_unflagged(op: Op, data: Any, path: Any, expected: Any) -> None:
    """The hand-picked clean cases really are clean by the classifier."""
    toks = tf_tokens(path)
    labels = classify(data, toks, op) - ({UNSET_RETURN} if op == "unset" else set())
    assert not labels, labels


def tf_tokens(p: Any) -> list[Token]:
    """The token list a string / int / list path parses to (through the strategies' spellings)."""
    if isinstance(p, list):
        return p
    if isinstance(p, int):
        return [p]
    toks: list[Token] = []
    for part in p.replace("[", ".[").split("."):
        if not part:
            continue
        toks.append(int(part[1:-1]) if part.startswith("[") else part)
    return toks


def test_unset_bool_examples() -> None:
    """pydash's bool vs triefocals' identity on no-op (doc 6)."""
    d = {"a": [1]}
    assert pydash.unset(copy.deepcopy(d), "a[0]") is True
    assert tf.unset(d, "a[0]") is not d
    assert pydash.unset(copy.deepcopy(d), "a[3]") is False
    assert tf.unset(d, "a[3]") is d
