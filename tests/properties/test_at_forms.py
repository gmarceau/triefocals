"""The ``at`` forms: ``at[T]``, ``at()``, ``at(T)``, ``at(v)`` (PT-A1, triefocals-5l3.11).

* ``at(T)`` with a *type form* is a hard ``TypeError`` (triefocals-4az.54), and
  ``at[T]`` on the same form is the identity lens with ``root`` ``T``. Checked over
  generated forms built from the DECIDED set only: classes, ``Any``, generic aliases,
  ``X | Y``, ``Optional``, ``Literal``, ``Annotated``, PEP 695 aliases (plain, generic,
  parametrized) and ``type(None)``. ``TypeVar``, ``NewType``, ``Never``, ``NoReturn``,
  ``LiteralString``, ``Self``, ``ForwardRef``, bare ``Union`` and bare ``ClassVar``
  (any object of a ``typing`` type) also raise (triefocals-4az.78), pinned in
  ``tests/test_focus.py``; they are not generated here.
* ``at(v)`` rejects path-likes (``str``, ``int`` incl. ``bool``, ``list``) with
  ``TypeError`` and is ``Focus(v, identity)`` for every other value; ``at[p]`` rejects
  the same path-likes.
* ``Focus // p`` is the lens ``// p`` on the same root, so every op (``pop`` included)
  equals the raw-path free function; ``//`` takes only ``str``/``int``/``list``.
* ``Focus / k`` on Map foci (``str`` and ``int`` Map keys) is ``.getitem(k)`` (both
  un-hinted: an int ``k`` through a missing parent raises ``KeyError``): every op,
  ``pop`` and ``merge``/``merge_with`` equal the lens method, the free function, and
  ``tf.merge``/``tf.merge_with`` on the wrapped source. ``/`` is generated only where
  the focus is a Map (or ``None``/missing): ``/`` on tuple or record foci is undecided
  (triefocals-4az.51).
* A ``Focus`` over a ``Lens.of`` lens (composed with ``/``) equals the lens ops; a
  ``Lens.of`` step that mimics a key step merges exactly as the key step does.

``get``/``has``/``set``/``update``/``unset`` of ``/``-built foci over generated data
are ``test_focus_agreement``'s; ``check_laws`` on ``at``-built lenses is PT-C3's.
"""

from collections.abc import Callable, Mapping
from typing import Annotated, Any, Literal, Optional, Union

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf
from strategies.data import FrozenRec, NTRec, values
from strategies.paths import lens_for, spellings
from test_focus_agreement import bound_focus, focus_op, root
from test_lens_path_equivalence import (
    DEFAULT,
    OPS,
    RAW_SPELLINGS,
    Outcome,
    cases,
    lens_free_op,
    lens_method_op,
    outcome,
    raw_op,
)
from triefocals import Focus, Lens, at, path, pop

type Plain = Map[str, int]
type Generic[T] = Map[str, T]

# ---- at(T) / at[T] over generated type forms (the decided set only)

CLASSES: tuple[object, ...] = (int, str, float, bytes, bool, type(None), Map, dict, tuple, list, FrozenRec, NTRec, Any)
LITERAL_VALUES = st.one_of(st.integers(-3, 3), st.text(alphabet="ab", max_size=2), st.booleans(), st.none())


def union(a: Any, b: Any) -> Any:
    """``a | b``, or ``Union[a, b]`` for the few operand pairs without ``__or__``."""
    try:
        return a | b
    except TypeError:
        return param(Union, a, b)


def param(origin: Any, *args: Any) -> Any:
    """``origin[args]``, built at runtime (mypy can't take a variable as a type)."""
    return origin[args if len(args) > 1 else args[0]]


def _forms(kids: st.SearchStrategy[Any]) -> st.SearchStrategy[Any]:
    pairs = st.tuples(kids, kids)
    return st.one_of(
        kids.map(lambda t: param(list, t)),
        kids.map(lambda t: param(tuple, t, ...)),
        pairs.map(lambda kv: param(Map, *kv)),
        pairs.map(lambda kv: param(dict, *kv)),
        pairs.map(lambda ab: union(*ab)),
        kids.map(lambda t: param(Optional, t)),
        kids.map(lambda t: param(Annotated, t, "meta")),
        kids.map(lambda t: param(Generic, t)),
    )


TYPE_FORMS: st.SearchStrategy[Any] = st.recursive(
    st.one_of(
        st.sampled_from([*CLASSES, Plain, Generic, Generic[int]]),
        st.lists(LITERAL_VALUES, min_size=1, max_size=3).map(lambda vs: param(Literal, *vs)),
    ),
    _forms,
    max_leaves=6,
)


@given(TYPE_FORMS)
def test_at_call_with_a_type_form_raises(tp: Any) -> None:
    with pytest.raises(TypeError):
        at(tp)


@given(TYPE_FORMS)
def test_at_brackets_with_a_type_form_is_the_identity_lens(tp: Any) -> None:
    lens = at[tp]
    assert type(lens) is Lens
    assert lens.steps == ()
    assert lens.root is tp


def test_at_no_arg_is_the_untyped_identity_lens() -> None:
    assert type(at()) is Lens and at().steps == () and at() == at[Any]


# ---- at(v) / at[p]: path-likes rejected, every other value is a Focus

PATH_LIKES = st.one_of(
    st.integers(), st.booleans(), st.text(max_size=4), st.lists(st.one_of(st.integers(0, 3), st.text("ab", max_size=2)))
)
NON_PATH_VALUES = st.one_of(
    values(),
    st.floats(allow_nan=False),
    st.binary(max_size=4),
    st.none(),
    st.tuples(st.integers()),
    st.dictionaries(st.text("ab", max_size=2), st.integers(), max_size=3),
)


@given(st.one_of(PATH_LIKES, NON_PATH_VALUES))
def test_at_value_is_a_focus_unless_path_like(v: Any) -> None:
    if isinstance(v, str | int | list):
        with pytest.raises(TypeError):
            at(v)
        return
    f = at(v)
    assert type(f) is Focus
    assert f.obj is v
    assert f.lens == at() and f.lens.steps == ()
    assert f.get() is v


@given(PATH_LIKES)
def test_at_brackets_with_a_path_like_raises(p: Any) -> None:
    with pytest.raises(TypeError):
        at[p]


# ---- Focus // p == the raw path, for every op and pop

def pops(do_pop: Callable[..., Any]) -> list[Outcome]:
    """``pop`` without and with a default."""
    return [outcome(lambda: do_pop()), outcome(lambda: do_pop(default=DEFAULT))]


def focus_ops(f: Focus[Any, Any]) -> list[Outcome]:
    return [focus_op(op, f) for op in OPS] + pops(f.pop)


def raw_ops(s: Any, p: Any) -> list[Outcome]:
    return [raw_op(op, s, p) for op in OPS] + pops(lambda **d: pop(s, p, **d))


def lens_ops(s: Any, lens: Lens[Any, Any]) -> list[Outcome]:
    """Every op through the lens method and through the free function: they must agree."""
    by_method = [lens_method_op(op, s, lens) for op in OPS] + pops(lambda **d: lens.pop(s, **d))
    by_free = [lens_free_op(op, s, lens) for op in OPS] + pops(lambda **d: pop(s, lens, **d))
    assert by_method == by_free
    return by_method


@given(st.data())
def test_focus_floordiv_is_the_raw_path(data: st.DataObject) -> None:
    s, toks = data.draw(cases())
    sp = spellings(toks, s)
    for name in RAW_SPELLINGS:
        if name not in sp:
            continue
        raw: Any = sp[name]
        f = root(s) // raw
        assert f.obj is s, name
        assert f.lens == path(raw), name
        assert focus_ops(f) == raw_ops(s, raw), name


@given(st.data(), st.booleans())
def test_focus_floordiv_after_a_prefix_is_the_lens_floordiv(data: st.DataObject, slash: bool) -> None:
    s, toks = data.draw(cases())
    i = data.draw(st.integers(0, len(toks)))
    f = bound_focus(s, toks[:i], slash) // list(toks[i:])
    lens = lens_for(toks[:i], s) // list(toks[i:])
    assert f.lens == lens
    assert focus_ops(f) == lens_ops(s, lens)


@given(st.data(), st.sampled_from([(0,), 1.5, None, b"a", at(), at() / "a"]))
def test_focus_floordiv_takes_only_raw_paths(data: st.DataObject, p: Any) -> None:
    s, _ = data.draw(cases())
    with pytest.raises(TypeError):
        root(s) // p


# ---- Map trees with str and int keys: / on Map foci, Lens.of steps

type Key = str | int

KEYS: st.SearchStrategy[Key] = st.sampled_from(["a", "b", 0, 1])  # no "0": a Lens.of getter has no "0" -> 0 fallback
LEAVES = st.one_of(st.integers(0, 3), st.none())
TREES: st.SearchStrategy[Any] = st.recursive(
    LEAVES, lambda kids: st.dictionaries(KEYS, kids, max_size=3).map(Map), max_leaves=12
)
MAPS = st.dictionaries(KEYS, TREES, max_size=3).map(Map)
SOURCES = st.lists(MAPS, max_size=3)


@st.composite
def map_paths(draw: st.DrawFn, s: Any) -> list[Key]:
    """A key path from ``s`` cut before any step out of a present non-``None``,
    non-Map node: ``/ k`` only ever steps from a Map (or ``None``/missing) focus."""
    keys = draw(st.lists(KEYS, max_size=4))
    node: object = s
    out: list[Key] = []
    for k in keys:
        if node is not None and not isinstance(node, Map):
            break
        out.append(k)
        node = node.get(k) if isinstance(node, Map) else None
    return out


def node_at(s: Any, keys: list[Key]) -> object:
    """The node at ``keys`` (``None`` for missing or below ``None``)."""
    node: object = s
    for k in keys:
        node = node.get(k) if isinstance(node, Map) else None
    return node


def wrap(src: object, keys: list[Key]) -> object:
    for k in reversed(keys):
        src = Map({k: src})
    return src


def mergeable_focus(s: Any, keys: list[Key]) -> bool:
    """The focus is a Map, ``None`` or missing: a Map source is in contract."""
    return isinstance(node_at(s, keys), Map | None)


def none_above(s: Any, keys: list[Key]) -> bool:
    """A ``None`` level strictly above the focus (below the root)."""
    node: object = s
    for k in keys[:-1]:
        if not isinstance(node, Map) or k not in node:
            return False
        node = node[k]
        if node is None:
            return True
    return False


def creates_under_int(s: Any, keys: list[Key]) -> bool:
    """A write along ``keys`` creates a missing (or ``None``) level that an ``int``
    key steps into: un-hinted ``/`` refuses that without a form (Q1), while
    ``tf.merge`` on the wrapped source creates a ``Map``."""
    node: object = s
    for i, k in enumerate(keys[:-1]):
        node = node[k] if isinstance(node, Map) and k in node else None
        if node is None:
            return any(isinstance(k2, int) for k2 in keys[i + 1 :])
    return False


def combine(d: object, s: object) -> object:
    return ("c", d, s)


def merges(f: Focus[Any, Any], sources: list[Any]) -> tuple[Outcome, Outcome]:
    return outcome(lambda: f.merge(*sources)), outcome(lambda: f.merge_with(*sources, combine=combine))


@given(st.data())
def test_focus_slash_on_map_foci_is_getitem(data: st.DataObject) -> None:
    """``Focus / k`` is ``Lens.getitem(k)``: the same un-hinted step (sound-creation
    Q1: an int ``k`` through a missing parent raises ``KeyError`` for both)."""
    s = data.draw(MAPS)
    keys = data.draw(map_paths(s))
    f: Focus[Any, Any] = at(s)
    lens = at()
    for k in keys:
        f = f / k
        lens = lens.getitem(k)
    assert f.lens == lens
    assert focus_ops(f) == lens_ops(s, lens)
    if mergeable_focus(s, keys) and not creates_under_int(s, keys):
        sources = data.draw(SOURCES)
        wrapped = [wrap(src, keys) for src in sources]
        assert merges(f, sources) == (
            outcome(lambda: tf.merge(s, *wrapped)),
            outcome(lambda: tf.merge_with(s, *wrapped, combine=combine)),
        )


def of_key(k: Key) -> Lens[Any, Any]:
    """A ``Lens.of`` step that mimics ``.key(k)`` on Maps: ``KeyError`` when missing
    (including from a non-Map node), ``Map.set`` to write."""

    def get(m: Any) -> Any:
        if isinstance(m, Mapping) and k in m:
            return m[k]
        raise KeyError(k)

    def set_(m: Any, a: Any) -> Any:
        if not isinstance(m, Map):
            raise TypeError(f"of_key({k!r}) writes only into a Map")
        return m.set(k, a)

    return Lens.of(get, set_, name=f"of_key({k!r})")


@given(st.data())
def test_focus_over_lens_of_is_the_lens(data: st.DataObject) -> None:
    s = data.draw(MAPS)
    keys = data.draw(map_paths(s))
    assume(keys)
    i = data.draw(st.integers(0, len(keys) - 1))
    of = of_key(keys[i])
    f: Focus[Any, Any] = at(s)
    for k in keys[:i]:
        f = f / k
    f = f / of
    for k in keys[i + 1 :]:
        f = f / k
    lens = at()
    for k in keys[:i]:
        lens = lens.getitem(k)
    lens = lens.then(of)
    for k in keys[i + 1 :]:
        lens = lens.getitem(k)
    assert f.lens == lens
    assert focus_ops(f) == lens_ops(s, lens)


@given(st.data())
def test_focus_merge_through_lens_of_is_the_key_merge(data: st.DataObject) -> None:
    """A first ``Lens.of`` step mimicking ``.key(k0)`` merges at the focus (not by
    wrapping) and lands the same root as the all-key-steps focus. ``merge_with``
    differs by design under a ``None`` level above the focus (``combine(None,
    <wrapped rest>)`` vs a level created as by ``set``), so it is compared only
    without one."""
    s = data.draw(MAPS)
    keys = data.draw(map_paths(s))
    assume(keys and mergeable_focus(s, keys))
    sources = data.draw(SOURCES)
    by_of: Focus[Any, Any] = at(s) / of_key(keys[0])
    by_key: Focus[Any, Any] = at(s) / keys[0]
    for k in keys[1:]:
        by_of, by_key = by_of / k, by_key / k
    of_merge, of_merge_with = merges(by_of, sources)
    key_merge, key_merge_with = merges(by_key, sources)
    assert of_merge == key_merge
    if not none_above(s, keys):
        assert of_merge_with == key_merge_with

