"""V1 immutability laws (PT-L4): no mutation, container-type preservation, structural sharing.

- **No mutation**: ``get`` / ``has`` / ``set_`` / ``update`` / ``unset`` leave their
  input equal to a deep snapshot taken before the call, *and* with the same object
  graph (every container on the input is the same object, holding the same child
  objects): dicts, lists and mutable dataclasses are literally untouched. This holds
  even when the op raises.
- **Container-type preservation**: after ``set_`` / ``update`` along an existing
  path, every container on the path (root to the focus's parent) keeps its exact
  type in the output (Map, tuple, dict, list, each record class).
- **Structural sharing**: after ``set_`` / ``update`` on an existing path, every
  child off the path is the very same object (``is``) in input and output.
- **Light persistence**: in a chain of random writes, every intermediate result
  stays equal to (and keeps the object graph of) the snapshot taken when it was
  produced. The full stateful version is PT-S2.

Paths come in every spelling from :func:`strategies.paths.spellings`, so the laws
cover raw paths and the first-class ``.key``/``.index``/``.attr`` lens alike.
"""

import copy
from collections.abc import Callable
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf
from strategies.data import FIELD_NAMES, children_of, containers, is_container, is_record, leaves, values
from strategies.paths import Spelling, Token, any_path, existing_paths, near_paths, spellings, step_choices, walk

OP_ERRORS = (KeyError, TypeError, ValueError, IndexError)
"""What an op may legitimately raise on an arbitrary path (writing through a leaf,
a missing leaf for ``update``, removing a record field...). Raising is fine; mutating
is not."""

MARKER = ("marker",)
"""A fresh leaf no generated data contains, so a write always changes the focus."""


# ---- helpers


def skeleton(x: object) -> Any:
    """The object graph of ``x``: ids and exact types of every node, recursively.

    Two equal skeletons mean no container was replaced or re-filled in place.
    Map/dict keys are included so a re-keyed dict is caught too.
    """
    if not is_container(x):
        return (id(x), type(x))
    keys: tuple[Any, ...] = ()
    if isinstance(x, (Map, dict)):
        keys = tuple((type(k), k) for k in x)
    return (id(x), type(x), keys, tuple(skeleton(c) for c in children_of(x)))


class Snapshot:
    """A deep copy plus the object graph of a value, checked later against it."""

    def __init__(self, x: object) -> None:
        self.x = x
        self.copy = copy.deepcopy(x)
        self.graph = skeleton(x)

    def check(self) -> None:
        assert self.x == self.copy, f"mutated: {self.x!r} != snapshot {self.copy!r}"
        assert skeleton(self.x) == self.graph, f"object graph changed in place: {self.x!r}"


def any_toks(data: st.DataObject, s: object) -> list[Token]:
    """A token list for ``s``: existing, near (prefix + absent tail) or arbitrary."""
    kind = data.draw(st.sampled_from(["existing", "near", "any"]))
    if kind == "existing" and step_choices(s):
        return data.draw(existing_paths(s))
    if kind == "near" and step_choices(s):
        return data.draw(near_paths(s))[0]
    return data.draw(any_path())


def spelled(data: st.DataObject, toks: list[Token], s: object) -> Spelling:
    sp = spellings(toks, s)
    return sp[data.draw(st.sampled_from(sorted(sp)), label="spelling")]


def run_op(op: str, s: object, p: Spelling, value: object) -> object:
    """One op; a raise is an allowed outcome (returned as the exception)."""
    try:
        if op == "get":
            return tf.get(s, p, default=None)
        if op == "get_strict":
            return tf.get(s, p)
        if op == "has":
            return tf.has(s, p)
        if op == "set_":
            return tf.set_(s, p, value)
        if op == "update":
            return tf.update(s, p, lambda _old: value)
        if op == "update_default":
            return tf.update(s, p, lambda _old: value, default=0)
        assert op == "unset"
        return tf.unset(s, p)
    except OP_ERRORS as e:
        return e


OPS = ("get", "get_strict", "has", "set_", "update", "update_default", "unset")
WRITES = ("set_", "update", "update_default", "unset")


def aliases(node: object, tok: Token) -> set[Token]:
    """Tokens that address the same slot as ``tok`` in ``node`` (namedtuple field = index)."""
    out: set[Token] = {tok}
    if is_record(node) and isinstance(node, tuple):
        if isinstance(tok, str) and tok in FIELD_NAMES:
            out.add(FIELD_NAMES.index(tok))
        elif isinstance(tok, int) and 0 <= tok < len(FIELD_NAMES):
            out.add(FIELD_NAMES[tok])
    return out


def on_path_nodes(s: object, toks: list[Token]) -> list[tuple[object, Token]]:
    """``(container, token taken from it)`` for every container from the root to the focus's parent."""
    return [(walk(s, toks[:i]), t) for i, t in enumerate(toks)]


ExistingWrite = Callable[[object, Spelling, object], object]
EXISTING_WRITES: dict[str, ExistingWrite] = {
    "set_": lambda s, p, v: tf.set_(s, p, v),
    "update": lambda s, p, v: tf.update(s, p, lambda _old: v),
}


@st.composite
def existing_case(draw: st.DrawFn) -> tuple[object, list[Token], str, Spelling, object]:
    s = draw(containers().filter(lambda c: bool(step_choices(c))), label="s")
    toks = draw(existing_paths(s), label="toks")
    sp = spellings(toks, s)
    name = draw(st.sampled_from(sorted(sp)), label="spelling")
    value = draw(st.one_of(st.just(MARKER), leaves(), values(max_leaves=6)), label="value")
    return s, toks, name, sp[name], value


# ---- no mutation


@given(s=containers(), op=st.sampled_from(OPS), value=st.one_of(leaves(), values(max_leaves=6)), data=st.data())
def test_no_op_mutates_its_input(s: object, op: str, value: object, data: st.DataObject) -> None:
    toks = any_toks(data, s)
    p = spelled(data, toks, s)
    snap = Snapshot(s)
    vsnap = Snapshot(value)
    run_op(op, s, p, value)
    snap.check()
    vsnap.check()


# ---- container-type preservation


@pytest.mark.parametrize("op", sorted(EXISTING_WRITES))
@given(case=existing_case())
def test_write_on_existing_path_keeps_every_container_type(
    op: str, case: tuple[object, list[Token], str, Spelling, object]
) -> None:
    s, toks, _name, p, value = case
    out = EXISTING_WRITES[op](s, p, value)
    assert type(out) is type(s)
    for i in range(len(toks)):
        before, after = walk(s, toks[:i]), walk(out, toks[:i])
        assert type(after) is type(before), f"at {toks[:i]!r}: {type(before)} became {type(after)}"
    assert walk(out, toks) == value


# ---- structural sharing


@pytest.mark.parametrize("op", sorted(EXISTING_WRITES))
@given(case=existing_case())
def test_write_on_existing_path_shares_everything_off_the_path(
    op: str, case: tuple[object, list[Token], str, Spelling, object]
) -> None:
    s, toks, _name, p, value = case
    out = EXISTING_WRITES[op](s, p, value)
    for i, (node, tok) in enumerate(on_path_nodes(s, toks)):
        out_node = walk(out, toks[:i])
        on_path = aliases(node, tok)
        for t, child in step_choices(node):
            if t in on_path:
                continue
            out_child = dict(step_choices(out_node))[t]
            assert out_child is child, f"off-path child {toks[:i] + [t]!r} was copied"


@pytest.mark.parametrize("op", sorted(EXISTING_WRITES))
@given(case=existing_case())
def test_write_of_the_value_already_there_returns_the_input(
    op: str, case: tuple[object, list[Token], str, Spelling, object]
) -> None:
    """Writing the focus's own object back changes nothing, so everything is shared."""
    s, toks, _name, p, _value = case
    out = EXISTING_WRITES[op](s, p, walk(s, toks))
    assert out is s


# ---- light persistence


@given(s=containers(), n=st.integers(1, 8), data=st.data())
def test_every_version_in_a_write_chain_stays_unchanged(s: object, n: int, data: st.DataObject) -> None:
    versions = [Snapshot(s)]
    cur = s
    for _ in range(n):
        op = data.draw(st.sampled_from(WRITES), label="op")
        toks = any_toks(data, cur) if is_container(cur) else data.draw(any_path())
        p = spelled(data, toks, cur)
        value = data.draw(st.one_of(leaves(), values(max_leaves=6)), label="value")
        out = run_op(op, cur, p, value)
        if isinstance(out, BaseException):
            continue
        cur = out
        versions.append(Snapshot(cur))
        for v in versions:
            v.check()
