"""Self-tests for the divergence classifier (PT-F4).

1. Every documented example (``docs/differences-from-pydash.md``, the
   ``_paths.py`` docstring, the epic's verified pydash facts) is classified as
   the docs imply, plus no-divergence negatives.
2. The classifier module imports neither triefocals nor pydash.
3. Oracle: running both libraries agrees with the classifier. No divergence
   predicted <=> the same outcome: both raise (exception types aside: they are
   not a documented divergence), or both give strictly equal results.
"""

import ast
import copy
import dataclasses
from pathlib import Path
from typing import Any

import pydash
import pytest
from hypothesis import example, given
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf
from strategies import divergence
from strategies.data import FrozenRec, MutRec, NTRec, containers, plain_containers
from strategies.divergence import (
    CONTAINER_CREATION,
    DIVERGENCES,
    EMPTY_PATH,
    IMMUTABLE_WRITE,
    LEAF_WRITE,
    MISSING_KEYERROR,
    NONE_INTERMEDIATE,
    OPS,
    SLOT_DIFFERENCE,
    REMOVAL_REFUSED,
    UNSET_FIELD,
    UNSET_RETURN,
    Op,
    classify,
    reads_via_int_fallback,
)
from strategies.paths import Token, any_path, existing_paths, has_existing_path, near_paths

CC, IW, LW, NI, SD, UR, EP, MK = (
    CONTAINER_CREATION,
    IMMUTABLE_WRITE,
    LEAF_WRITE,
    NONE_INTERMEDIATE,
    SLOT_DIFFERENCE,
    UNSET_RETURN,
    EMPTY_PATH,
    MISSING_KEYERROR,
)

# (source, data, tokens, op, expected divergences)
DOCUMENTED: list[tuple[str, Any, list[Token], Op, set[str]]] = [
    # 1. nothing is mutated: not a classified divergence
    ("doc1", {"a": {"b": 1}, "xs": [1]}, ["a", "b"], "set", set()),
    ("doc1", Map(a=Map(b=1, c=2)), ["a", "b"], "update", set()),
    ("doc1", Map(a=Map(b=1, c=2)), ["a", "b"], "unset", {UR}),
    # 2. created intermediates are persistent
    ("doc2", Map(), ["x", "y", 1], "set", {CC}),
    ("doc2", {}, ["a", 2], "set", {CC}),
    # 3. immutable containers on the path are writable; str raises
    ("doc3", Map(a=(1, 2)), ["a", "0"], "set", {IW}),
    ("doc3", Map(a=NTRec(1, 2)), ["a", "a"], "set", {IW}),
    ("doc3", Map(a=FrozenRec(1, 2)), ["a", "a"], "set", {IW}),
    # "str and bytes are values, not containers, and raise TypeError": pydash
    # raises too (AttributeError), and both raising is agreement
    ("doc3", Map(a="xy"), ["a", "0"], "set", set()),
    ("doc3", Map(a="xy"), ["a", 0], "unset", {UR, LW}),  # pydash returns False
    ("doc3", Map(a="xy"), ["a", 5], "unset", {UR, LW}),  # absent too (doc 6, the removal rule)
    ("doc3", Map(a=MutRec(1, 2)), ["a", "x"], "set", {LW}),  # pydash adds an attribute
    # 4. an existing None intermediate is written through
    ("doc4", Map(a=None), ["a", "b"], "set", {NI}),
    ("doc4", Map(a=None), ["a", "b"], "update_default", {NI}),
    ("doc4", Map(a=None), ["a", "b"], "update", {MK}),  # no default: KeyError
    # an index token below the None: pydash raises TypeError (hasattr(None, 0))
    # instead of no-opping; still doc 4, not doc 3 (triefocals-5l3.1)
    ("doc4", {"0": -9, 1: None, "a": "0b", "b": -3}, [1, 0, 0], "update_default", {NI}),
    ("doc4", {"0": -9, 1: None, "a": "0b", "b": -3}, [1, 0, 0], "set", {NI}),
    ("doc4", Map(a=None), ["a", 0, "b"], "set", {NI}),
    ("doc4", Map(a=None), ["a", "b", 1, "c"], "update_default", {NI}),
    ("doc4", Map(a=None), ["a", 0, "b"], "update", set()),  # both raise
    ("doc4", Map(a=None), ["a", "b", 0], "set", {NI}),  # int leaf: pydash no-ops
    # 5. writes go to the slot the read hit
    ("doc5", Map(a=Map({0: "x"})), ["a", "0"], "get", set()),
    ("doc5", Map(a=Map({0: "x"})), ["a", "0"], "set", {SD}),
    ("doc5", Map(a=Map({0: "x"})), ["a", "0"], "unset", {SD, UR}),
    # 6. unset returns the new object; a record field raises
    ("doc6", Map(a=Map(b=1, c=2)), ["a", "b"], "unset", {UR}),
    ("doc6", Map(a=Map(b=1, c=2)), ["a", "zzz"], "unset", {UR}),
    ("doc6", Map(a=FrozenRec(1, 2)), ["a", "a"], "unset", {UR, UNSET_FIELD}),
    ("doc6", Map(a=FrozenRec(1, 2)), ["a", "zzz"], "unset", {UR, UNSET_FIELD}),  # absent too
    # 6. the removal rule: no declared type, so only a Map or a list loses an entry
    ("doc6", {"a": 1, "b": 2}, ["a"], "unset", {UR, REMOVAL_REFUSED}),
    ("doc6", {"a": 1}, ["zzz"], "unset", {UR, REMOVAL_REFUSED}),  # absent too
    ("doc6", Map(xs=(1, 2)), ["xs", 0], "unset", {UR, REMOVAL_REFUSED}),
    ("doc6", Map(a=1), ["a", "b"], "unset", {UR, REMOVAL_REFUSED}),  # a scalar
    ("doc6", Map(xs=[1, 2]), ["xs", 0], "unset", {UR}),
    ("doc6", Map(a=None), ["a", "b"], "unset", {UR}),  # absent container: no-op    # 7. the empty path is the whole object
    ("doc7", Map(a=1), [], "set", {EP}),
    ("doc7", Map(a=1), [], "update", {EP}),
    ("doc7", Map(a=1), [], "get", set()),
    ("doc7", Map(a=1), [], "has", set()),
    ("doc7", Map(a=1), [], "unset", {EP, UR}),  # present but unremovable: TypeError
    # 8. missing values raise, unless you pass a default
    ("doc8", Map(), ["a"], "get", {MK}),
    ("doc8", Map(), ["n"], "update", {MK}),
    ("doc8", Map(), ["n"], "update_default", {MK}),
    ("doc8", Map(n=1), ["n"], "update", set()),
    ("doc8", Map(), ["a"], "has", set()),
    # 9. [3] is always an index
    ("doc9", Map(), ["a", 3], "set", {CC}),
    # _paths.py docstring
    ("_paths", {"a": {"0": "s", 0: "i"}}, ["a", "0"], "get", set()),
    ("_paths", {"a": {"0": "s", 0: "i"}}, ["a", "0"], "set", set()),
    ("_paths", {"a": {"0": "s"}}, ["a", 0], "get", {MK}),
    ("_paths", {"a": {"0": "s"}}, ["a", 0], "has", set()),
    ("_paths", {"a": [1, 2]}, ["a", "0"], "set", set()),  # list: same slot
    ("_paths", Map(), ["a", "0"], "set", {CC}),
    ("_paths", Map(), ["a", 0], "set", {CC}),
    ("_paths", [0, 1, 2, 3, 4, 5], [5], "set", set()),
    # epic: verified pydash facts
    ("epic", {"a": {}}, ["a", 3], "set", set()),
    ("epic", {"a": {0: "x"}}, ["a", "0"], "set", {SD}),
    ("epic", {"a": {0: "x"}}, ["a", "0"], "update", {SD}),
    ("epic", {"a": {0: "x"}}, ["a", "0"], "unset", {REMOVAL_REFUSED, UR}),  # a raw dict
    ("epic", {"a": {0: {"b": 1}}}, ["a", "0", "b"], "set", {SD}),  # intermediate too
    # negatives
    ("neg", {"a": {"b": 1}}, ["a", "b"], "get", set()),
    ("neg", {"a": {"b": 1}}, ["a", "b"], "has", set()),
    ("neg", {"a": {"b": 1}}, ["a", "c"], "set", set()),
    ("neg", {"a": [1]}, ["a", 1], "set", set()),
    ("neg", {"a": None}, ["a"], "set", set()),  # a None leaf is a real value
    ("neg", {"a": None}, ["a"], "update", set()),
    ("neg", {"a": None}, ["a", "b"], "has", set()),
    ("neg", {"a": [1]}, ["a", "b"], "set", set()),  # both raise ValueError
    ("neg", Map(a=MutRec(1, 2)), ["a", "a"], "set", set()),
    ("neg", Map(a=FrozenRec({"x": 1}, 2)), ["a", "a", "x"], "set", set()),  # pydash steps through
]


@pytest.mark.parametrize(
    ("source", "data", "toks", "op", "expected"),
    DOCUMENTED,
    ids=[f"{s}-{op}-{t}" for s, _, t, op, _ in DOCUMENTED],
)
def test_documented_examples(source: str, data: Any, toks: list[Token], op: Op, expected: set[str]) -> None:
    assert classify(data, toks, op) == expected


def test_reads_via_int_fallback() -> None:
    assert reads_via_int_fallback({"a": {0: "x"}}, ["a", "0"])
    assert reads_via_int_fallback({"a": ["x"]}, ["a", "0"])
    assert not reads_via_int_fallback({"a": {"0": "s", 0: "i"}}, ["a", "0"])
    assert not reads_via_int_fallback({"a": {"0": "s"}}, ["a", 0])
    assert not reads_via_int_fallback({"a": {}}, ["a", "0"])


def test_classifier_imports_no_ops() -> None:
    tree = ast.parse(Path(divergence.__file__).read_text())
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ""]
        for n in names:
            assert n.split(".")[0] not in {"triefocals", "pydash"}, n


@given(st.sampled_from(OPS), any_path())
def test_classify_returns_known_names(op: Op, toks: list[Token]) -> None:
    assert classify({"a": {0: [None]}}, toks, op) <= DIVERGENCES


# ---- oracle: run both libraries


def _unmap(x: Any) -> Any:
    """Map -> dict, recursively (into records too); tuples and records stay."""
    if isinstance(x, Map | dict):
        return {k: _unmap(v) for k, v in x.items()}
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return type(x)(**{f.name: _unmap(getattr(x, f.name)) for f in dataclasses.fields(x)})
    if isinstance(x, tuple) and hasattr(x, "_fields"):
        return type(x)(*(_unmap(v) for v in x))
    if isinstance(x, list | tuple):
        return type(x)(_unmap(v) for v in x)
    return x


def strict_eq(a: Any, b: Any) -> bool:
    """Deep equality that also requires the same types (``Map != dict``, ``tuple != list``)."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict | Map):
        return a.keys() == b.keys() and all(
            type(k1) is type(k2) and strict_eq(a[k1], b[k1])
            for k1, k2 in zip(sorted(a, key=repr), sorted(b, key=repr), strict=True)
        )
    if isinstance(a, list | tuple):
        return len(a) == len(b) and all(strict_eq(x, y) for x, y in zip(a, b, strict=True))
    if dataclasses.is_dataclass(a):
        return all(strict_eq(getattr(a, f.name), getattr(b, f.name)) for f in dataclasses.fields(a))
    return bool(a == b)


def _upd(x: Any) -> Any:
    return ("U", x)


def _outcome(fn: Any) -> tuple[str, Any]:
    try:
        return ("ok", fn())
    except Exception as e:
        return ("raise", type(e).__name__)


def pydash_outcome(data: Any, path: list[Token], op: Op) -> tuple[str, Any]:
    d = copy.deepcopy(data)
    toks: Any = path  # pydash's stubs want list[Hashable]
    if op == "get":
        return _outcome(lambda: pydash.get(d, toks))
    if op == "has":
        return _outcome(lambda: pydash.has(d, toks))
    if op == "set":
        return _outcome(lambda: pydash.set_(d, toks, "V"))
    if op in ("update", "update_default"):
        return _outcome(lambda: pydash.update(d, toks, _upd))
    return _outcome(lambda: (pydash.unset(d, toks), d)[1])  # post-state, not the bool


def triefocals_outcome(data: Any, toks: list[Token], op: Op) -> tuple[str, Any]:
    d = copy.deepcopy(data)
    if op == "get":
        return _outcome(lambda: tf.get(d, toks))
    if op == "has":
        return _outcome(lambda: tf.has(d, toks))
    if op == "set":
        return _outcome(lambda: tf.set_(d, toks, "V"))
    if op == "update":
        return _outcome(lambda: tf.update(d, toks, _upd))
    if op == "update_default":
        return _outcome(lambda: tf.update(d, toks, _upd, default=0))
    return _outcome(lambda: tf.unset(d, toks))


def same_outcome(a: tuple[str, Any], b: tuple[str, Any]) -> bool:
    """Both raise (any exception types), or both return strictly equal results."""
    return a[0] == b[0] and (a[0] == "raise" or strict_eq(a[1], b[1]))


@st.composite
def cases(draw: st.DrawFn, data_strategy: st.SearchStrategy[Any]) -> tuple[Any, list[Token], Op]:
    data = draw(data_strategy)
    kind = draw(st.sampled_from(["existing", "near", "any"]))
    if kind == "existing" and has_existing_path(data):
        toks = draw(existing_paths(data))
    elif kind == "near" and has_existing_path(data):
        toks = draw(near_paths(data))[0]
    else:
        toks = draw(any_path())
    return data, toks, draw(st.sampled_from(OPS))


def _check_oracle(data: Any, toks: list[Token], op: Op) -> None:
    labels = classify(data, toks, op) - {UNSET_RETURN}  # unset compares post-states
    ours, theirs = triefocals_outcome(data, toks, op), pydash_outcome(data, toks, op)
    agree = same_outcome(ours, theirs)
    assert agree == (not labels), (labels, ours, theirs)


@given(cases(plain_containers()))
@example(({"a": {0: {"b": 1}}}, ["a", "0", "b"], "set"))
@example(({"a": {0: "x"}}, ["a", "0"], "unset"))
@example(({"a": None}, ["a", "b"], "update"))
@example(({"a": "xy"}, ["a", 0], "unset"))
@example(({"a": 5}, ["a", "b"], "set"))
@example(([None], ["0", 0, "a"], "update"))
@example(([None], ["0", 0, "a"], "set"))
@example(({"b": None}, ["b", "a", 0, "a"], "update"))
def test_oracle_plain(case: tuple[Any, list[Token], Op]) -> None:
    """On dict/list data (pydash's home turf), labels <=> the libraries disagree."""
    _check_oracle(*case)


@given(cases(containers().map(_unmap)))
@example(({"a": FrozenRec({"x": 1}, 2)}, ["a", "a", "x"], "set"))
@example(({"a": NTRec({"x": 1}, 2)}, ["a", "a", "x"], "unset"))
@example(({"a": (1, 2)}, ["a", 0], "unset"))
@example(({"a": MutRec(1, 2)}, ["a", "0"], "set"))
def test_oracle_records_and_tuples(case: tuple[Any, list[Token], Op]) -> None:
    """With tuples and records on the path too (Maps turned into dicts)."""
    _check_oracle(*case)
