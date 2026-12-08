"""First-class lens = raw pydash-style path (PT-L6).

A ``.key``/``.index``/``.attr`` chain built from a token list behaves exactly like
the raw path spelling the same tokens, for every op (``get`` with and without a
default, ``has``, ``set_``, ``update`` with and without ``default=``, ``unset``),
called both as ``Lens`` methods and through the free functions (which accept
``PathLike | Lens``). Outcomes are compared exactly: the returned value with its
container types (``Map`` vs ``dict``, ``tuple`` vs ``list``), or the exception
type (messages quote the path argument as given, so they differ by design).

Why it holds: ``lens_for`` (``strategies.paths``) builds ``.key(k)``/``.attr(k)``
for ``str`` tokens and ``.index(i)`` for ``int`` tokens, which are the very
``Prop`` steps ``_paths.parse`` makes from the raw path, except that ``.attr``
marks its step ``record=True`` (it can't create its parent, triefocals-4az.75);
there is one engine. ``lens_for`` uses ``.attr`` only below a present record, so
that flag never comes into play here. ``test_lens_for_has_the_raw_steps`` pins
that structural fact.

The documented differences (``_paths.py`` docstrings, README "Differences from
pydash" item 9, ``docs/differences-from-pydash.md`` section 9), asserted as
documented rather than skipped:

- ``int-key-creates-map``: a raw path can't spell an int *Map key*: ``[3]`` and an
  ``int`` list element are always index tokens (``Prop(3, seq=True)``), while
  ``.key(3)`` is a key token (``Prop(3, seq=False)``). Reads, ``has``, ``unset`` and
  writes into existing containers dispatch on the runtime container and agree;
  only a *missing* (or ``None``) parent created below an ``int`` token differs: a
  ``Map`` with the lens, a ``None``-padded ``tuple`` with the raw path.
  ``test_key_int_lens_vs_raw`` asserts the exact shape of both created subtrees
  and that everything outside them is equal.
- ``bare-int``: a bare ``int`` path ``5`` parses as a *key* token (pydash
  ``default_factory`` is dict), so it is ``at().key(5)``, step for step; it also
  behaves like ``at().index(5)`` because a one-segment path has no parent to
  create (``test_bare_int_is_key_lens``).
- Tuple keys: a ``tuple`` element of a list path is one key, ``.key(t)``
  (``test_tuple_key``); a tuple is never itself a path.
- Partial string spellings (dotted strings can't spell ``int`` tokens, no string
  spells ``[]``) are spelling limits, not lens/raw differences: each raw spelling
  that can render the tokens is compared, the others are absent
  (``strategies.paths.spellings``).

The empty path (triefocals-4az.29, the ``empty-path`` divergence of
``docs/differences-from-pydash.md`` section 7) is part of the property now:
``unset`` of the whole object raises ``TypeError`` under every spelling, so the
lens == raw property holds there like everywhere else.
``test_empty_path_unset_lens_equals_raw`` pins it.

The pydash divergences (PT-F4 ``classify``) apply to lens and raw path alike, so
they are not skipped here; they are only labelled with ``hypothesis.event`` so
the statistics show each class was exercised through both spellings, and so is
each lens/raw difference class above.
"""

import dataclasses
from collections.abc import Callable
from typing import Any, cast

from hypothesis import event, example, given
from hypothesis import strategies as st
from immutables import Map

from strategies.data import containers, frozen_containers, leaves, plain_containers
from strategies.divergence import MISSING, classify, read_step
from strategies.paths import (
    Token,
    any_path,
    existing_paths,
    has_existing_path,
    lens_for,
    near_paths,
    spellings,
    typed_pads,
)
from triefocals import Lens, PathLike, at, get, has, path, set_, unset, update
from triefocals._steps import Prop

RAW_SPELLINGS = ("list", "dotted", "bracket", "int")
INT_KEY_CREATES_MAP = "int-key-creates-map"

type Outcome = tuple[str, Any]

DEFAULT = ("default",)
VALUE = ("value",)


def tag(x: Any) -> Any:
    """``x`` with its container types made explicit, so ``Map`` != ``dict`` and ``tuple`` != ``list``."""
    if isinstance(x, Map):
        return ("Map", frozenset((k, tag(v)) for k, v in x.items()))
    if isinstance(x, dict):
        return ("dict", frozenset((k, tag(v)) for k, v in x.items()))
    if isinstance(x, list):
        return ("list", tuple(tag(v) for v in x))
    if type(x) is tuple:
        return ("tuple", tuple(tag(v) for v in x))
    if isinstance(x, (str, int, float, type(None))):
        return (type(x).__name__, x)
    return (type(x).__name__, repr(x))  # records: type plus repr (fields are tagged by repr)


def outcome(f: Callable[[], Any]) -> Outcome:
    try:
        return ("ok", tag(f()))
    except Exception as e:
        return ("raise", type(e).__name__)  # messages quote the path as given, so types only


def mark(x: Any) -> Any:
    return ("u", x)


# ---- every op, through the raw path, the lens method and the free function on the lens

OPS: tuple[str, ...] = ("get", "get_default", "has", "set", "update", "update_default", "unset")


def raw_op(op: str, s: Any, p: PathLike) -> Outcome:
    match op:
        case "get":
            return outcome(lambda: get(s, p))
        case "get_default":
            return outcome(lambda: get(s, p, default=DEFAULT))
        case "has":
            return outcome(lambda: has(s, p))
        case "set":
            return outcome(lambda: set_(s, p, VALUE))
        case "update":
            return outcome(lambda: update(s, p, mark))
        case "update_default":
            return outcome(lambda: update(s, p, mark, default=DEFAULT))
        case "unset":
            return outcome(lambda: unset(s, p))
    raise AssertionError(op)


def lens_method_op(op: str, s: Any, lens: Lens[Any, Any]) -> Outcome:
    match op:
        case "get":
            return outcome(lambda: lens.get(s))
        case "get_default":
            return outcome(lambda: lens.get(s, default=DEFAULT))
        case "has":
            return outcome(lambda: lens.has(s))
        case "set":
            return outcome(lambda: lens.set(s, VALUE))
        case "update":
            return outcome(lambda: lens.update(s, mark))
        case "update_default":
            return outcome(lambda: lens.update(s, mark, default=DEFAULT))
        case "unset":
            return outcome(lambda: lens.unset(s))
    raise AssertionError(op)


def lens_free_op(op: str, s: Any, lens: Lens[Any, Any]) -> Outcome:
    match op:
        case "get":
            return outcome(lambda: get(s, lens))
        case "get_default":
            return outcome(lambda: get(s, lens, default=DEFAULT))
        case "has":
            return outcome(lambda: has(s, lens))
        case "set":
            return outcome(lambda: set_(s, lens, VALUE))
        case "update":
            return outcome(lambda: update(s, lens, mark))
        case "update_default":
            return outcome(lambda: update(s, lens, mark, default=DEFAULT))
        case "unset":
            return outcome(lambda: unset(s, lens))
    raise AssertionError(op)


def classifier_op(op: str) -> Any:
    """The PT-F4 op name; ``get`` with a default never raises, so no divergence, like ``has``."""
    return "has" if op == "get_default" else op


# ---- cases


@st.composite
def cases(draw: st.DrawFn) -> tuple[Any, list[Token]]:
    """Data from both container families (and the record-bearing mix) plus a path into it."""
    family, data_st = draw(
        st.sampled_from(
            [
                ("Map/tuple", frozen_containers()),
                ("dict/list", plain_containers()),
                ("mixed+records", containers()),
            ]
        )
    )
    s = draw(data_st)
    event(f"family: {family}")
    kinds = ["any"]
    if has_existing_path(s):
        kinds += ["existing", "near"]
    kind = draw(st.sampled_from(kinds))
    event(f"path: {kind}")
    if kind == "existing":
        toks = draw(existing_paths(s))
    elif kind == "near":
        toks = draw(near_paths(s))[0]
    else:
        toks = draw(any_path())
    return s, toks


def label_divergences(s: Any, toks: list[Token], op: str) -> None:
    for name in sorted(classify(s, toks, classifier_op(op))):
        event(f"pydash divergence (both spellings): {name}")


# ---- properties


@given(st.data())
def test_lens_for_has_the_raw_steps(data: st.DataObject) -> None:
    """``lens_for(toks)`` is the lens ``path(toks)`` parses to: same steps up to the
    ``record`` flag of ``.attr`` steps (so equal and same hash without ``s``, where
    ``lens_for`` makes no ``.attr``)."""
    s, toks = data.draw(cases())
    lens = lens_for(toks, s)
    raw = path(list(toks))
    assert raw == at() // list(toks)
    assert tuple(dataclasses.replace(cast(Prop, p), record=False) for p in lens.steps) == raw.steps
    assert lens_for(toks) == raw
    assert hash(lens_for(toks)) == hash(raw)


@given(st.data(), st.sampled_from(OPS))
def test_lens_equals_raw_path(data: st.DataObject, op: str) -> None:
    """For every op, the lens (method and free function) = every raw spelling of the same tokens."""
    s, toks = data.draw(cases())
    sp = spellings(toks, s)
    lens = sp["lens"]
    assert isinstance(lens, Lens)
    label_divergences(s, toks, op)
    via_method = lens_method_op(op, s, lens)
    via_free = lens_free_op(op, s, lens)
    assert via_method == via_free
    if typed_pads(lens, s) and op.startswith(("set", "update")):
        # a typed index never pads (triefocals-4az.76); the raw spellings still do
        event("typed index past the end: the lens refuses")
        assert via_method in (("raise", "IndexError"), ("raise", "KeyError"))
        return
    for name in RAW_SPELLINGS:
        if name in sp:
            raw = sp[name]
            assert not isinstance(raw, Lens)
            event(f"raw spelling: {name}")
            assert raw_op(op, s, raw) == via_method, name


# ---- .key(int): the one lens spelling raw paths lack


def key_lens_for(toks: list[Token]) -> Lens[Any, Any]:
    """Like ``lens_for`` but an ``int`` token becomes ``.key(i)`` (an int Map key), not ``.index(i)``."""
    lens: Lens[Any, Any] = at()
    for t in toks:
        lens = lens.key(t)
    return lens


def creation_point(s: Any, toks: list[Token]) -> int | None:
    """The index ``j`` of the first intermediate token whose read is missing or ``None``.

    A write along ``toks`` creates the subtree at ``toks[: j + 1]`` from
    ``toks[j + 1 :]``. Reads follow pydash ``base_get`` (``strategies.divergence``).
    """
    node = s
    for j, t in enumerate(toks[:-1]):
        node, _ = read_step(node, t)
        if node is MISSING or node is None:
            return j
    return None


def created(rest: list[Token], v: Any, *, int_as_key: bool) -> Any:
    """The subtree a write creates for the tokens ``rest`` with the leaf value ``v``.

    A key token makes ``Map({t: ...})``; an index token ``i`` makes a tuple padded
    with ``None`` to ``i``. With ``int_as_key`` every token is a key token (``.key``).
    """
    for t in reversed(rest):
        if isinstance(t, int) and not int_as_key:
            v = (None,) * t + (v,)
        else:
            v = Map({t: v})
    return v


@given(st.data(), st.sampled_from(OPS))
def test_key_int_lens_vs_raw(data: st.DataObject, op: str) -> None:
    """``.key(i)`` = raw ``[i]`` except where a write creates a parent below an int token.

    There (``int-key-creates-map``) the lens creates a ``Map``, the raw path a
    padded ``tuple``; both reach the written value, and the results are equal
    outside the created subtree.
    """
    s, toks = data.draw(cases())
    raw: PathLike = list(toks)
    lens = key_lens_for(toks)
    has_int = any(isinstance(t, int) for t in toks)
    event(f"has int token: {has_int}")
    via_raw = raw_op(op, s, raw)
    via_method = lens_method_op(op, s, lens)
    assert lens_free_op(op, s, lens) == via_method
    if typed_pads(lens, s) and op.startswith(("set", "update")):
        event("typed key past the end of a sequence: the lens refuses")  # triefocals-4az.76
        assert via_method in (("raise", "IndexError"), ("raise", "KeyError"))
        return

    j = creation_point(s, toks)
    rest = toks[j + 1 :] if j is not None else []
    differs = (
        op in ("set", "update_default")
        and j is not None
        and any(isinstance(t, int) for t in rest)
        and via_raw[0] == "ok"
    )
    if not differs:
        if has_int:
            event("key(int): agrees with raw")
        assert via_method == via_raw
        return

    event(f"documented difference: {INT_KEY_CREATES_MAP}")
    assert j is not None
    leaf = VALUE if op == "set" else mark(DEFAULT)
    r_raw = set_(s, raw, VALUE) if op == "set" else update(s, raw, mark, default=DEFAULT)
    r_lens = lens.set(s, VALUE) if op == "set" else lens.update(s, mark, default=DEFAULT)
    prefix = list(toks[: j + 1])
    # the created subtrees: padded tuples with the raw path, Maps with .key(i)
    assert tag(get(r_raw, prefix)) == tag(created(rest, leaf, int_as_key=False))
    assert tag(key_lens_for(prefix).get(r_lens)) == tag(created(rest, leaf, int_as_key=True))
    # both reach the written value through their own spelling
    assert get(r_raw, raw) == leaf == lens.get(r_lens)
    # and agree everywhere else
    stub = ("stub",)
    assert tag(set_(r_raw, prefix, stub)) == tag(key_lens_for(prefix).set(r_lens, stub))


@given(
    st.integers(-2, 4),
    st.sampled_from(["Map/tuple", "dict/list"]),
    st.sampled_from(OPS),
    st.data(),
)
def test_bare_int_is_key_lens(i: int, family: str, op: str, data: st.DataObject) -> None:
    """A bare int path ``i`` is ``at().key(i)`` step for step, and behaves like ``.index(i)`` too."""
    assert path(i) == at().key(i) != at().index(i)
    s = data.draw(frozen_containers() if family == "Map/tuple" else plain_containers())
    event(f"bare-int on {type(s).__name__}")
    via_raw = raw_op(op, s, i)
    assert lens_method_op(op, s, at().key(i)) == via_raw
    assert lens_free_op(op, s, at().key(i)) == via_raw
    assert lens_method_op(op, s, at().index(i)) == via_raw


TUPLE_KEY = ("x", 1)


@given(leaves(), st.sampled_from(["Map", "dict"]), st.booleans(), st.sampled_from(OPS))
def test_tuple_key(v: Any, family: str, present: bool, op: str) -> None:
    """A tuple element of a list path is one key: ``[t]`` = ``at().key(t)``."""
    pairs: dict[Any, Any] = {"a": 0}
    if present:
        pairs[TUPLE_KEY] = v
    s: Any = Map(pairs) if family == "Map" else dict(pairs)
    assert path([TUPLE_KEY]) == at().key(TUPLE_KEY)
    via_raw = raw_op(op, s, [TUPLE_KEY])
    assert lens_method_op(op, s, at().key(TUPLE_KEY)) == via_raw
    assert lens_free_op(op, s, at().key(TUPLE_KEY)) == via_raw


# triefocals-4az.29, settled: unset of the empty path raises TypeError under every
# spelling (docs/differences-from-pydash.md section 7) - raw [] as much as the
# identity lens (lens_for([], s), key_lens_for([]) = at()).
@example(s=Map())
@given(st.one_of(frozen_containers(), plain_containers(), containers()))
def test_empty_path_unset_lens_equals_raw(s: Any) -> None:
    via_raw = raw_op("unset", s, [])
    assert lens_method_op("unset", s, lens_for([], s)) == via_raw
    assert lens_free_op("unset", s, lens_for([], s)) == via_raw
