"""Container-family equivalence: the Map/tuple side = the dict/list side (PT-D3).

For record-free data, ``s`` is the dict/list side (``plain_containers``) and
``freeze(s)`` is the Map/tuple side. For every op and every path, these must hold:

    thaw(op(freeze(s), path)) == thaw(op(s, path))

where ``==`` is :func:`strict_eq`: the same types all the way down, so a str key
``'0'`` never passes for the int key ``0``, and a leaf ``True`` never passes for
``1``.

``thaw`` is applied to the plain side's result too. A write that creates a
missing parent makes a ``Map`` (for a key) or a ``tuple`` (for an index) on
*both* sides (docs/differences-from-pydash.md section 2), so the plain side's
result can hold Map/tuple parts. ``thaw`` makes the two results comparable. The
plain side of :func:`test_set_creation_is_persistent_on_both_sides` checks that
creation really does give Map/tuple there.

- ``get`` compares values (thawed) and exception behavior: both sides raise the
  same exception type or both return. Run with and without a default.
- ``has`` compares the booleans.
- ``set_`` writes ``v`` on the plain side and ``freeze(v)`` on the frozen side
  (a leaf or a small container), so the written value is part of the comparison.
- ``update`` updaters see each side's own value: ``("U", thaw(old))``. Run with
  and without ``default=``.
- ``unset`` compares the post-state and the no-op identity: both sides return
  ``obj`` itself, or neither does.

Paths come in every spelling the library accepts (``strategies.paths.spellings``:
the token list, dotted / bracket strings, a bare int, ``path()``,
``at().path()``, ``at() // p``, and the ``.key``/``.index`` chain), and both sides
get the same spelled path. The tokens are existing, near (an existing prefix
plus 0-2 absent segments), arbitrary, or ``past`` (an existing path plus 1-2
tokens below its focus, often a leaf or ``None``).
"""

from collections.abc import Callable
from typing import Any

from hypothesis import event, example, given
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf
from strategies.data import freeze, leaves, plain_containers, thaw, values
from strategies.paths import (
    Spelling,
    Token,
    any_path,
    existing_paths,
    has_existing_path,
    near_paths,
    spellings,
    tokens,
)

DEFAULT = "D"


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


def _run(fn: Callable[[], Any]) -> tuple[str, Any]:
    try:
        return ("ok", fn())
    except Exception as e:
        return ("raise", type(e).__name__)


def assert_equivalent(frozen: tuple[str, Any], plain: tuple[str, Any]) -> None:
    """Same exception type, or strictly equal results once both are thawed."""
    event(f"outcome: {plain[0]}")
    if frozen[0] == "raise" or plain[0] == "raise":
        assert frozen == plain, f"Map/tuple side {frozen!r} != dict/list side {plain!r}"
        return
    a, b = thaw(frozen[1]), thaw(plain[1])
    assert strict_eq(a, b), f"Map/tuple side {a!r} != dict/list side {b!r}"


_ABSENT = object()


def _refused(obj: Any, toks: list[Token]) -> bool:
    """The removal rule with no declared type: the last step's container, when present
    (not missing, not ``None``), refuses unless it is a Map or a list."""
    if not toks:
        return True  # the empty path: nothing stores the root
    parent = tf.get(obj, toks[:-1], default=_ABSENT) if toks[:-1] else obj
    return parent is not _ABSENT and parent is not None and not isinstance(parent, (Map, list))


def _upd(x: Any) -> Any:
    return ("U", thaw(x))


# ---- cases


@st.composite
def paths_for(draw: st.DrawFn, data: Any) -> list[Token]:
    """An existing / near / arbitrary path, or an existing path plus 1-2 tokens below it."""
    kind = draw(st.sampled_from(["existing", "near", "any", "past"]))
    if kind == "any" or not has_existing_path(data):
        event("path: any")
        return draw(any_path())
    event(f"path: {kind}")
    if kind == "near":
        return draw(near_paths(data))[0]
    toks = draw(existing_paths(data))
    if kind == "past":
        return toks + draw(st.lists(tokens(), min_size=1, max_size=2))
    return toks


@st.composite
def cases(draw: st.DrawFn) -> tuple[Any, list[Token], Spelling]:
    """``(s, tokens, spelled)``: dict/list data, a token list, and one spelling of it."""
    s = draw(plain_containers())
    toks = draw(paths_for(s))
    sp = spellings(toks)
    name = draw(st.sampled_from(sorted(sp)))
    event(f"spelling: {name}")
    return s, toks, sp[name]


def written_values() -> st.SearchStrategy[Any]:
    """A value to write: a leaf or a small dict/list container (plain side)."""
    return st.one_of(leaves(), values(max_leaves=4, records=False).map(thaw))


# ---- the properties


@given(cases())
@example(({"a": {0: "x"}}, ["a", "0"], "a.0"))  # one-way int(key) fallback, both sides
@example(({"a": {"0": "s"}}, ["a", 0], "a[0]"))  # 0 never reads '0': KeyError both sides
@example(({"a": None}, ["a", "b"], "a.b"))  # None intermediate: missing
@example(([[1]], ["0", 0], ["0", 0]))  # a str token on a sequence
def test_get(case: tuple[Any, list[Token], Spelling]) -> None:
    s, _, p = case
    assert_equivalent(_run(lambda: tf.get(freeze(s), p)), _run(lambda: tf.get(s, p)))


@given(cases())
def test_get_with_default(case: tuple[Any, list[Token], Spelling]) -> None:
    s, _, p = case
    assert_equivalent(
        _run(lambda: tf.get(freeze(s), p, default=DEFAULT)), _run(lambda: tf.get(s, p, default=DEFAULT))
    )


@given(cases())
@example(({"a": {0: "x"}}, ["a", "0"], "a.0"))
@example(({"a": {"0": "s"}}, ["a", 0], "a[0]"))
@example(({"a": None}, ["a", "b"], "a.b"))
def test_has(case: tuple[Any, list[Token], Spelling]) -> None:
    s, _, p = case
    frozen, plain = _run(lambda: tf.has(freeze(s), p)), _run(lambda: tf.has(s, p))
    assert frozen == plain, (frozen, plain)
    if plain[0] == "ok":
        assert type(frozen[1]) is bool and type(plain[1]) is bool
        event(f"has: {plain[1]}")


@given(cases(), written_values())
@example(({"a": [1]}, ["a", 3], "a[3]"), "V")  # pads with None, both sides
@example(({"a": {}}, ["a", "b", 1, "c"], "a.b[1].c"), "V")  # creates Map / tuple parents
@example(({"a": {0: "x"}}, ["a", "0"], "a.0"), "V")  # writes the slot the read hit
@example(({"a": 5}, ["a", "b"], "a.b"), "V")  # through an int leaf: both raise
@example(({"a": 1}, ["a"], ["a"]), {"b": [1]})  # a container value is frozen on one side
def test_set(case: tuple[Any, list[Token], Spelling], v: Any) -> None:
    s, _, p = case
    assert_equivalent(
        _run(lambda: tf.set_(freeze(s), p, freeze(v))), _run(lambda: tf.set_(s, p, v))
    )


@given(cases())
@example(({"a": {"b": None}}, ["a", "b"], "a.b"))  # a None leaf is passed as is
@example(({"a": {"b": [1, {"c": 2}]}}, ["a", "b"], "a.b"))  # the updater sees each side's value
@example(({"a": {}}, ["a", "b"], "a.b"))  # missing leaf, no default: KeyError both sides
def test_update(case: tuple[Any, list[Token], Spelling]) -> None:
    s, _, p = case
    assert_equivalent(
        _run(lambda: tf.update(freeze(s), p, _upd)), _run(lambda: tf.update(s, p, _upd))
    )


@given(cases())
@example(({"a": {}}, ["a", "b", 0], "a.b[0]"))  # creates parents, calls the updater with D
def test_update_with_default(case: tuple[Any, list[Token], Spelling]) -> None:
    s, _, p = case
    assert_equivalent(
        _run(lambda: tf.update(freeze(s), p, _upd, default=DEFAULT)),
        _run(lambda: tf.update(s, p, _upd, default=DEFAULT)),
    )


@given(cases())
@example(({"a": [1, 2, 3]}, ["a", 0], "a[0]"))  # later elements shift down
@example(({"a": {"0": 1, 0: 2}}, ["a", "0"], "a.0"))  # the str key, not the fallback
@example(({"a": {"b": 1}}, ["a", "c"], "a.c"))  # missing: no-op on both sides
@example(({"a": None}, ["a", "b"], "a.b"))  # None intermediate: no-op on both sides
def test_unset(case: tuple[Any, list[Token], Spelling]) -> None:
    s, toks, p = case
    f = freeze(s)
    frozen, plain = _run(lambda: tf.unset(f, p)), _run(lambda: tf.unset(s, p))
    # The removal rule (triefocals-4az.86.20) tells the families apart: with no declared
    # type a Map and a list lose an entry, a dict and a tuple refuse (TypeError), even
    # for an absent key. Each side follows it; where both succeed they agree.
    for side, obj in ((frozen, f), (plain, s)):
        assert (side == ("raise", "TypeError")) == _refused(obj, toks), (side, toks)
    if frozen[0] == "raise" or plain[0] == "raise":
        return
    assert_equivalent(frozen, plain)
    if plain[0] == "ok":
        noop = plain[1] is s
        event(f"unset: {'no-op' if noop else 'removed'}")
        assert (frozen[1] is f) == noop, (frozen[1], f, plain[1], s)


# ---- creation, on the plain side too


@given(st.sampled_from([dict, Map]), st.sampled_from(["a.b[1].c", ["a", "b", 1, "c"]]))
def test_set_creation_is_persistent_on_both_sides(top: type, p: Any) -> None:
    """A created parent is a Map for a key and a tuple for an index, whatever the root family."""
    root: Any = top()
    out = tf.set_(root, p, "V")
    assert strict_eq(out["a"], Map(b=(None, Map(c="V"))))
    assert type(out["a"]) is Map and type(out["a"]["b"]) is tuple
    assert strict_eq(thaw(out), {"a": {"b": [None, {"c": "V"}]}})
    assert type(out) is top  # last: mypy narrows out to object after it
