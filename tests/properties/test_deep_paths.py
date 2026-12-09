"""Deep-path properties for the explicit-stack engine (PT-R1, triefocals-5l3.7).

``tests/test_api.py`` pins depth 400 and 1000 on a ``Map``-only chain (4az.22). Here
the chain is generated: a short pattern of level kinds repeated down to a depth drawn
from ``{0, 1, 2, 300, 1000, 2000}`` or small integers, past the default recursion
limit. Each level holds the child on the spine plus a sibling of its own (a distinct
small ``Map`` per level) that no op on the spine may touch:

* ``map`` / ``dict``: ``{"k": child, "z": sibling}``, token ``"k"``;
* ``tuple`` / ``list``: ``(sibling, child)``, token ``1``;
* ``frozen`` / ``mut`` / ``nt``: ``FrozenRec`` / ``MutRec`` / ``NTRec(a=child,
  b=sibling)``, token ``"a"`` (``.attr("a")`` in the lens);
* ``of``: a ``Map`` like ``map``, stepped by a ``Lens.of`` key lens in the lens
  spelling (``test_pop_custom_lens.key_of``) and by ``"k"`` in the token spelling.

Laws, for a generated sequence of leaf ops (``set_``, ``update`` with and without
``default=``, ``unset``) through the lens or the raw token list:

* every op and every read (``get`` / ``has`` at the leaf, at a random spine prefix,
  and one key past the leaf) agrees with a loop-based model of the leaf, and none
  raises ``RecursionError``;
* the result's spine is the model's, checked level by level without recursion
  (``==`` on 2000-deep values would recurse), with every sibling the input's own
  object; a no-op write returns the root itself; the input is never mutated;
* ``tf.merge`` / ``tf.merge_with`` of a source chain that follows the same spine
  to a new leaf: the leaf is replaced, every sibling shared; ``merge_with`` calls
  ``combine`` once, at the first sequence level or the leaf.

Generated values are multi-MB when repr'd: Hypothesis only sees the small drawn
parameters, ``note`` prints a summary, and assertion messages never repr a value.
"""

from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import HealthCheck, event, given, note, settings
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf
from strategies.data import FrozenRec, MutRec, NTRec
from test_pop_custom_lens import key_of
from triefocals import Lens, at

KINDS = ("map", "dict", "tuple", "list", "frozen", "mut", "nt", "of")
RECORDS: dict[str, type] = {"frozen": FrozenRec, "mut": MutRec, "nt": NTRec}
SEQUENCES = ("tuple", "list")
TOKEN: dict[str, str | int] = {
    "map": "k",
    "dict": "k",
    "of": "k",
    "tuple": 1,
    "list": 1,
    "frozen": "a",
    "mut": "a",
    "nt": "a",
}

DEFAULT = object()
_ABSENT = object()

# 5 ops at depth 2000 is ~20 ms per example; the deep profile still gets 10x.
MAX_EXAMPLES = 500 if settings.get_current_profile_name() == "deep" else 50
deep_settings = settings(max_examples=MAX_EXAMPLES, suppress_health_check=[HealthCheck.too_slow])


def check(cond: bool, msg: str) -> None:
    """``assert`` without pytest's operand repr (a deep value reprs to megabytes)."""
    if not cond:
        raise AssertionError(msg)


# ---- the chain


def depths() -> st.SearchStrategy[int]:
    return st.one_of(st.sampled_from([300, 1000, 2000]), st.sampled_from([0, 1, 2]), st.integers(0, 40))


def levels_of(pattern: list[str], depth: int) -> list[str]:
    return [pattern[i % len(pattern)] for i in range(depth)]


def wrap(kind: str, child: Any, sib: Any) -> Any:
    """One level holding ``child`` on the spine (``_ABSENT``: the slot is missing)."""
    if kind in ("map", "of"):
        return Map({"z": sib}) if child is _ABSENT else Map({"k": child, "z": sib})
    if kind == "dict":
        return {"z": sib} if child is _ABSENT else {"k": child, "z": sib}
    if kind in SEQUENCES:
        items = [sib] if child is _ABSENT else [sib, child]
        return tuple(items) if kind == "tuple" else items
    assert child is not _ABSENT, "a record field is never removed"
    return RECORDS[kind](a=child, b=sib)


def build(levels: list[str], sibs: list[Any], leaf: Any) -> Any:
    """The nested value, bottom up, iteratively."""
    node = leaf
    for i in range(len(levels) - 1, -1, -1):
        node = wrap(levels[i], node, sibs[i])
    return node


def split(kind: str, node: Any, i: int) -> tuple[Any, Any]:
    """``(child, sibling)`` of a level of kind ``kind``, checking its shape."""
    if kind in ("map", "of", "dict"):
        check(type(node) is (dict if kind == "dict" else Map), f"level {i}: not a {kind}")
        check(set(node.keys()) <= {"k", "z"} and "z" in node, f"level {i}: keys {sorted(node.keys())}")
        return node.get("k", _ABSENT), node["z"]
    if kind in SEQUENCES:
        check(type(node) is (tuple if kind == "tuple" else list), f"level {i}: not a {kind}")
        check(len(node) in (1, 2), f"level {i}: length {len(node)}")
        return (node[1] if len(node) == 2 else _ABSENT), node[0]
    check(type(node) is RECORDS[kind], f"level {i}: not a {kind}")
    return node.a, node.b


def spine(root: Any, levels: list[str], upto: int) -> Any:
    """The node at spine prefix ``upto`` (the root for 0), walked without the library."""
    node = root
    for i in range(upto):
        node, _ = split(levels[i], node, i)
    return node


def check_spine(root: Any, levels: list[str], sibs: list[Any], leaf: Any, upto: int | None = None) -> None:
    """``root`` has the model's shape down to ``upto`` (default: the whole chain).

    Every sibling is the input's own object; the node at ``upto`` is ``leaf``
    (``==`` for an int leaf, ``is`` for an object, ``_ABSENT``: missing slot).
    """
    n = len(levels) if upto is None else upto
    node = root
    for i in range(n):
        node, sib = split(levels[i], node, i)
        check(sib is sibs[i], f"level {i} ({levels[i]}): sibling not shared")
        if i < n - 1:
            check(node is not _ABSENT, f"level {i} ({levels[i]}): spine slot missing")
    if leaf is _ABSENT or not isinstance(leaf, int):
        check(node is leaf, f"depth {n}: wrong leaf object")
    else:
        check(type(node) is int and node == leaf, f"depth {n}: leaf {node!r:.40} != {leaf!r}")


def lens_for_levels(levels: list[str], custom: bool = True) -> Lens[Any, Any]:
    """The builder chain: ``.key`` / ``.index`` / ``.attr`` / ``Lens.of`` per level.

    ``custom=False``: ``.key("k")`` on ``of`` levels too, an all-``Prop`` lens.
    """
    lens: Lens[Any, Any] = at()
    for kind in levels:
        if kind in ("map", "dict") or (kind == "of" and not custom):
            lens = lens.key("k")
        elif kind in SEQUENCES:
            lens = lens.index(1)
        elif kind == "of":
            lens = lens.then(key_of("k"))
        else:
            lens = lens.attr("a")
    return lens


def summary(depth: int, pattern: list[str], spelling: str) -> str:
    event(f"depth {'>500' if depth > 500 else '>40' if depth > 40 else '<=40'}")
    return f"depth={depth} pattern={pattern} spelling={spelling}"


# ---- set_ / update / unset / get / has against a leaf model

SPELLINGS = ("tokens", "props", "lens")
"""``tokens``: the raw token list; ``props``: the builder lens with ``.key`` on ``of``
levels (all ``Prop`` steps, the iterative engine); ``lens``: with ``Lens.of`` steps."""


def spell(levels: list[str], spelling: str) -> Lens[Any, Any] | list[str | int]:
    if spelling == "tokens":
        return [TOKEN[k] for k in levels]
    return lens_for_levels(levels, custom=spelling == "lens")

Op = tuple[str, int]


def ops() -> st.SearchStrategy[list[Op]]:
    op = st.tuples(st.sampled_from(["set", "update", "update_default", "unset"]), st.integers(0, 3))
    return st.lists(op, min_size=1, max_size=5)


def outcome(f: Callable[[], Any]) -> tuple[str, Any]:
    try:
        return ("ok", f())
    except RecursionError as e:  # pragma: no cover - the property's point
        raise AssertionError("RecursionError on a deep path") from e
    except (KeyError, TypeError) as e:
        return ("raise", type(e).__name__)


def run_leaf_ops(
    depth: int, pattern: list[str], spelling: str, leaf0: int, op_seq: list[Op], data: st.DataObject
) -> None:
    note(summary(depth, pattern, spelling))
    levels = levels_of(pattern, depth)
    sibs = [Map({"sib": i}) for i in range(depth)]
    root0 = build(levels, sibs, leaf0)
    path = spell(levels, spelling)
    last = levels[-1] if levels else None
    # unset of a present leaf: removes the slot, writes None (a record field: all typed
    # Any here), or raises (Lens.of last step in the lens spelling, the empty path). The
    # removal rule (triefocals-4az.86.20) refuses a dict or a tuple as the last container
    # with no declared type, present leaf or not.
    unremovable = last is None or (last == "of" and spelling == "lens")
    refused = last in ("dict", "tuple")

    cur: Any = root0
    present: bool = True
    val: int = leaf0  # meaningless while the leaf is absent
    want_val: int
    for name, arg in op_seq:
        if name == "set":
            got = outcome(lambda: tf.set_(cur, path, arg))
            want_present, want_val = True, arg
            noop = present and val == arg
        elif name in ("update", "update_default"):
            kw = {"default": 10} if name == "update_default" else {}
            got = outcome(lambda: tf.update(cur, path, lambda x: x + arg, **kw))
            if not present and not kw:
                check(got[0] == "raise" and got[1] == "KeyError", f"{name} of a missing leaf: {got[0]}")
                continue
            want_present, want_val = True, (val if present else 10) + arg
            noop = present and arg == 0
        else:
            got = outcome(lambda: tf.unset(cur, path))
            if last in RECORDS and not (present and unremovable):
                # a record field never vanishes; typed Any, it gets None (triefocals-4az.86.30).
                # Checked here and dropped: the loop model below holds ints only.
                check(got[0] == "ok" and tf.get(got[1], path) is None, f"unset of a record field: {got[0]}")
                check(tf.unset(got[1], path) is got[1], "unset of a None record field returns the root itself")
                continue
            if refused or (present and unremovable):
                check(got[0] == "raise" and got[1] == "TypeError", f"unset of an unremovable leaf: {got[0]}")
                continue
            want_present, want_val = False, 0
            noop = not present
        check(got[0] == "ok", f"{name}({arg}) raised {got[1] if got[0] == 'raise' else ''}")
        new = got[1]
        if noop:
            check(new is cur, f"{name}({arg}): a no-op write must return the root itself")
        if depth == 0:
            check(want_present and new == want_val, f"{name} at depth 0")
        else:
            check_spine(new, levels, sibs, want_val if want_present else _ABSENT)
        cur, present, val = new, want_present, want_val

        # reads after every op
        check(tf.has(cur, path) is present, "has at the leaf")
        check(outcome(lambda: tf.get(cur, path, default=DEFAULT)) == ("ok", val if present else DEFAULT), "get at the leaf")
        if not present:
            check(outcome(lambda: tf.get(cur, path)) == ("raise", "KeyError"), "get of a missing leaf")
        j = data.draw(st.integers(0, depth), label="prefix")
        prefix = spell(levels[:j], spelling)
        if j < depth or present:
            node = spine(cur, levels, j)
            got_prefix = tf.get(cur, prefix)
            check(got_prefix is node or (isinstance(node, int) and got_prefix == node), f"get at prefix {j}")
            check(tf.has(cur, prefix), f"has at prefix {j}")
        past: Any = path.key("x") if isinstance(path, Lens) else [*path, "x"]
        check(tf.get(cur, past, default=DEFAULT) is DEFAULT, "get one key past the leaf")
        check(not tf.has(cur, past), "has one key past the leaf")

    # persistence: the input is untouched
    if depth == 0:
        check(root0 == leaf0, "depth-0 root changed")
    else:
        check_spine(root0, levels, sibs, leaf0)


patterns = st.lists(st.sampled_from(KINDS), min_size=1, max_size=5)


@deep_settings
@given(depths(), patterns, st.sampled_from(["tokens", "props"]), st.integers(0, 3), ops(), st.data())
def test_deep_leaf_ops_agree_with_loop_model(
    depth: int, pattern: list[str], spelling: str, leaf0: int, op_seq: list[Op], data: st.DataObject
) -> None:
    run_leaf_ops(depth, pattern, spelling, leaf0, op_seq, data)


@deep_settings
@given(
    st.one_of(st.sampled_from([0, 1, 2, 100]), st.integers(0, 40)), patterns, st.integers(0, 3), ops(), st.data()
)
def test_lens_of_chains_agree_with_loop_model(
    depth: int, pattern: list[str], leaf0: int, op_seq: list[Op], data: st.DataObject
) -> None:
    """``Lens.of`` steps in the chain, at small and moderate depths."""
    run_leaf_ops(depth, pattern, "lens", leaf0, op_seq, data)


@deep_settings
@given(
    st.sampled_from([400, 1000, 2000]),
    patterns.map(lambda p: [*p, "of"]),
    st.integers(0, 3),
    ops(),
    st.data(),
)
def test_deep_leaf_ops_with_lens_of_past_recursion_limit(
    depth: int, pattern: list[str], leaf0: int, op_seq: list[Op], data: st.DataObject
) -> None:
    """``Lens.of`` steps write iteratively, past the recursion limit (triefocals-5l3.16)."""
    run_leaf_ops(depth, pattern, "lens", leaf0, op_seq, data)


@deep_settings
@given(st.data())
def test_deep_set_through_a_trailing_lens_of(data: st.DataObject) -> None:
    """The bead's shrunk repro, pinned. (An ``@example`` can't pass ``st.data()``.)"""
    run_leaf_ops(400, ["map", "of"], "lens", 0, [("set", 1)], data)


# ---- tf.merge / merge_with at depth


def source_level(kind: str, child: Any, sib: Any, as_dict: bool) -> Any:
    """A source level following the destination spine: the same family, keyed alike.

    A sequence source repeats the destination's sibling (``merge(s, s)`` is ``s``);
    a record destination gets a mapping on field ``"a"``.
    """
    if kind in SEQUENCES:
        return (sib, child) if kind == "tuple" else [sib, child]
    key = "a" if kind in RECORDS else "k"
    return {key: child} if as_dict else Map({key: child})


@deep_settings
@given(
    st.one_of(st.sampled_from([300, 1000, 2000]), st.sampled_from([1, 2]), st.integers(1, 40)),
    patterns,
    st.integers(0, 3),
    st.integers(0, 3),
    st.booleans(),
)
def test_deep_merge_replaces_the_leaf_and_shares_siblings(
    depth: int, pattern: list[str], leaf0: int, leaf1: int, as_dict: bool
) -> None:
    note(summary(depth, pattern, "merge"))
    levels = levels_of(pattern, depth)
    sibs = [Map({"sib": i}) for i in range(depth)]
    dest = build(levels, sibs, leaf0)
    src: Any = leaf1
    for i in range(depth - 1, -1, -1):
        src = source_level(levels[i], src, sibs[i], as_dict)

    got = outcome(lambda: tf.merge(dest, src))
    check(got[0] == "ok", f"merge raised {got[1] if got[0] == 'raise' else ''}")
    check_spine(got[1], levels, sibs, leaf1)
    if leaf0 == leaf1:
        check(got[1] is dest, "a no-op merge returns the destination itself")
    check_spine(dest, levels, sibs, leaf0)  # pure

    # merge_with: a sequence pair below the root is combined whole, so combine owns
    # the first sequence level after the root, or else the leaf. combine returns its
    # first argument for an identical pair (a sequence root's sibling is merged with
    # itself, key by key: "unchanged") and a marker otherwise; the source leaf is a
    # fresh object, so exactly one call, the owned collision, is not identical.
    c = next((i for i, k in enumerate(levels) if k in SEQUENCES and i > 0), depth)
    src_obj: Any = object()
    for i in range(depth - 1, -1, -1):
        src_obj = source_level(levels[i], src_obj, sibs[i], as_dict)
    calls: list[tuple[Any, Any]] = []
    marker = object()

    def combine(a: Any, b: Any) -> Any:
        if a is b:
            return a
        calls.append((a, b))
        return marker

    got = outcome(lambda: tf.merge_with(dest, src_obj, combine=combine))
    check(got[0] == "ok", f"merge_with raised {got[1] if got[0] == 'raise' else ''}")
    check(len(calls) == 1, f"combine changed {len(calls)} collisions, want 1")
    a, b = calls[0]
    check(a is spine(dest, levels, c), "combine's first argument is the destination node")
    check(b is spine_src(src_obj, levels, c), "combine's second argument is the source node")
    check_spine(got[1], levels[:c], sibs[:c], marker)
    check_spine(dest, levels, sibs, leaf0)


def spine_src(src: Any, levels: list[str], upto: int) -> Any:
    node = src
    for kind in levels[:upto]:
        node = node[1] if kind in SEQUENCES else node["a" if kind in RECORDS else "k"]
    return node


# ---- the oracle itself


@pytest.mark.parametrize("kind", KINDS)
def test_check_spine_rejects_an_unshared_sibling(kind: str) -> None:
    levels = [kind, kind]
    sibs = [Map({"sib": 0}), Map({"sib": 1})]
    fresh = [sibs[0], Map({"sib": 1})]  # equal, not the same object
    check_spine(build(levels, sibs, 1), levels, sibs, 1)
    with pytest.raises(AssertionError, match="sibling not shared"):
        check_spine(build(levels, fresh, 1), levels, sibs, 1)
    with pytest.raises(AssertionError, match="leaf"):
        check_spine(build(levels, sibs, 1), levels, sibs, 2)
