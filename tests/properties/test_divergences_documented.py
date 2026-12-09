"""Documented divergences from pydash hold exactly as documented (PT-D2).

PT-D1 skips every case the PT-F4 classifier (:func:`strategies.divergence.classify`)
flags. This file is the other half: on every generated case the classifier
flags, triefocals must show the behaviour ``docs/differences-from-pydash.md``
(and the ``_paths.py`` / ``_api.py`` docstrings) promise. Flagged cases are
never skipped; unflagged ones have nothing to assert here (PT-D1 compares them
with pydash).

What each class asserts (doc section in brackets):

- ``container-creation`` [2, 9] / ``none-intermediate`` [4]: the write succeeds,
  and below the first missing (or ``None``) intermediate the result holds
  exactly a fresh chain: a ``Map`` for each key token, a ``tuple`` padded with
  ``None`` for each index token, the new leaf at the bottom. With a lens,
  ``.key(3)`` creates a ``Map`` instead of a ``tuple``.
- ``immutable-write`` [3]: the write succeeds, and every ``tuple``, namedtuple
  and frozen dataclass on the path keeps its type. (``unset`` from a raw
  ``tuple`` is ``removal-refused`` instead.)
- ``leaf-write`` [3, 12], ``unset-field`` [6], ``removal-refused`` [6]: ``TypeError``.
- ``slot-difference`` [5, 12]: wherever a ``str`` token read an int key through the
  ``int(key)`` fallback, the result's dict/Map has the same keys as before (no
  second ``'0'`` key) and the write landed on the int key; if that int key
  leads somewhere the rest of the write can't go (a scalar, a str, a
  non-field), ``TypeError`` (``IndexError`` for an index past a namedtuple's
  last field). ``unset`` removes exactly the slot the read hit,
  also across records.
- ``unset-return`` [6]: ``unset`` returns ``obj`` itself for a missing path and a
  new object of ``obj``'s type (never a ``bool``) otherwise.
- ``empty-path`` [7]: ``set_`` returns the value, ``update`` the updater's result,
  and ``unset`` raises ``TypeError`` (the root is present but unremovable).
- ``missing-keyerror`` [8]: ``get`` without a default and ``update`` without
  ``default=`` raise ``KeyError``; with one (``None`` included) ``get`` returns it
  and ``update``'s updater receives it.

Every successful write also leaves ``obj`` unchanged [1] and reads back the
new leaf. Reads follow pydash's one-way ``int(key)`` fallback, checked against
the classifier's ``base_get`` model on every case.

Data comes from ``containers()`` (Map/dict/tuple/list/records, colliding keys),
so all classes arise, including ``immutable-write`` and ``unset-field`` that
plain data can't reach. :func:`test_every_divergence_class_is_asserted` checks
the strategy reaches each class.
"""

import copy
import dataclasses
from collections import Counter
from collections.abc import Mapping
from typing import Any

import pytest
from hypothesis import event, example, given, settings
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf
from strategies.data import FIELD_NAMES, FrozenRec, MutRec, NTRec, containers, is_record
from strategies.divergence import (
    CONTAINER_CREATION,
    DIVERGENCES,
    EMPTY_PATH,
    IMMUTABLE_WRITE,
    LEAF_WRITE,
    MISSING,
    MISSING_KEYERROR,
    NONE_INTERMEDIATE,
    OPS,
    REMOVAL_REFUSED,
    SLOT_DIFFERENCE,
    UNSET_FIELD,
    UNSET_RETURN,
    Op,
    classify,
    read_step,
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

VALUE = "V"
DEFAULT = "D"
RAW_SPELLINGS: tuple[str, ...] = ("list", "dotted", "bracket", "int")
"""The raw pydash-path spellings; the divergences are about raw paths."""


def _upd(x: Any) -> Any:
    return ("U", x)


# ---- helpers


def strict_eq(a: Any, b: Any) -> bool:
    """Deep equality requiring the same types throughout (``Map != dict``, ``0 != '0'`` keys)."""
    if type(a) is not type(b):
        return False
    if isinstance(a, (Map, dict)):
        if len(a) != len(b):
            return False
        bkeys = {(type(k), k): k for k in b}
        return all(
            (type(k), k) in bkeys and strict_eq(v, b[bkeys[(type(k), k)]]) for k, v in a.items()
        )
    if isinstance(a, (list, tuple)):  # namedtuples included
        return len(a) == len(b) and all(strict_eq(x, y) for x, y in zip(a, b, strict=True))
    if dataclasses.is_dataclass(a):
        return all(
            strict_eq(getattr(a, f.name), getattr(b, f.name)) for f in dataclasses.fields(a)
        )
    return bool(a == b)


def can_store(node: object, slot: Token) -> bool:
    """Whether a write can put ``slot`` into ``node`` (a ``None`` is replaced, doc 4).

    Not: a str/bytes or scalar (doc 3), a non-field name on a record, a
    non-numeric key on a list/tuple.
    """
    if node is None or isinstance(node, (Map, dict)):
        return True
    if is_record(node):
        if isinstance(slot, int):
            return isinstance(node, tuple) and 0 <= slot < len(node)
        return slot in FIELD_NAMES
    if isinstance(node, (list, tuple)):
        return isinstance(slot, int) or slot.isdigit()
    return False


def store_error(node: object, slot: Token) -> type[Exception]:
    """The exception a write raises where ``can_store(node, slot)`` is False.

    ``IndexError`` for an int slot past a namedtuple's last field (a plain
    ``tuple`` is padded instead, doc 2); ``TypeError`` otherwise (doc 3).
    """
    if isinstance(node, tuple) and is_record(node) and isinstance(slot, int):
        return IndexError
    return TypeError


def typed_keys(m: Mapping[Any, Any]) -> set[tuple[type, Any]]:
    return {(type(k), k) for k in m}


def read_walk(data: object, toks: list[Token]) -> list[tuple[Any, Any, Token]]:
    """``(node, child, slot)`` per token, as pydash's ``base_get`` reads; stops after a miss."""
    out: list[tuple[Any, Any, Token]] = []
    node = data
    for tok in toks:
        child, slot = read_step(node, tok)
        out.append((node, child, slot))
        if child is MISSING:
            break
        node = child
    return out


def model_get(data: object, toks: list[Token]) -> Any:
    """What ``get`` reads (``MISSING`` when absent), by the classifier's ``base_get`` model."""
    walk = read_walk(data, toks)
    return walk[-1][1] if walk else data


def fresh_chain(toks: list[Token], leaf: Any, *, lens_keys: bool = False) -> Any:
    """The subtree a write creates for ``toks`` below a missing parent: Map per key, padded tuple per index."""
    node = leaf
    for t in reversed(toks):
        if isinstance(t, int) and not lens_keys:
            node = (None,) * t + (node,)
        else:
            node = Map({t: node})
    return node


def first_gap(data: object, toks: list[Token]) -> int | None:
    """The first intermediate position whose read is missing or ``None`` (where creation starts)."""
    for i, (_, child, _) in enumerate(read_walk(data, toks)):
        if i == len(toks) - 1:
            return None
        if child is MISSING or child is None:
            return i
    return None


def run(fn: Any) -> tuple[str, Any]:
    try:
        return ("ok", fn())
    except Exception as e:
        return ("raise", e)


def record_events(labels: frozenset[str], op: Op, data: object, toks: list[Token]) -> None:
    for name in sorted(labels):
        event(f"{op}: {name}")
    if reads_via_int_fallback(data, toks):
        event("coverage: int(key) read fallback")
    if not labels:
        event(f"{op}: no divergence")


# ---- cases


def _twinned(data: Any, toks: list[Token]) -> list[Token]:
    """``toks`` with int tokens on dict/Map int keys respelled as str (the ``slot-difference`` setup)."""
    out: list[Token] = []
    node = data
    for t in toks:
        twin = isinstance(t, int) and isinstance(node, (dict, Map))
        out.append(str(t) if twin else t)
        node = read_step(node, t)[0]
    return out


@st.composite
def paths_for(draw: st.DrawFn, data: Any) -> list[Token]:
    """Existing / near / arbitrary paths, ``twin`` (int keys via str tokens) and ``past`` (below a leaf)."""
    kind = draw(st.sampled_from(["existing", "near", "any", "twin", "past"]))
    if kind == "any" or not has_existing_path(data):
        return draw(any_path())
    if kind == "near":
        return draw(near_paths(data))[0]
    toks = draw(existing_paths(data))
    if kind == "twin":
        return _twinned(data, toks)
    if kind == "past":
        below: st.SearchStrategy[Token] = st.one_of(st.sampled_from([0, 1, "0"]), tokens())
        return toks + draw(st.lists(below, min_size=1, max_size=2))
    return toks


def plant(data: Any, toks: list[Token], value: Any) -> Any:
    """``data`` with the value at the existing path ``toks`` (``step_choices`` addressing) replaced by ``value``.

    Built by hand, not with ``tf.set_``, so the generator doesn't lean on the
    library under test.
    """
    if not toks:
        return value
    t, rest = toks[0], toks[1:]
    if isinstance(data, Map):
        return data.set(t, plant(data[t], rest, value))
    if isinstance(data, dict):
        return {**data, t: plant(data[t], rest, value)}
    if is_record(data):
        name = t if isinstance(t, str) else data._fields[t]
        new = plant(getattr(data, name), rest, value)
        if isinstance(data, tuple):
            return getattr(data, "_replace")(**{name: new})
        return dataclasses.replace(data, **{name: new})
    assert isinstance(data, (list, tuple)) and isinstance(t, int)
    items = list(data)
    items[t] = plant(items[t], rest, value)
    return type(data)(items)


@st.composite
def cases(draw: st.DrawFn) -> tuple[Any, list[Token], Any]:
    """``(data, tokens, spelled)``: any container, a token list, one raw spelling of it.

    Two targeted kinds keep the rare classes reached on every seed (so the
    coverage test doesn't hinge on one derandomized draw):

    - planted None (1 in 6): a ``None`` planted at an existing path, written
      below with key or index tokens (``none-intermediate``, doc 4: an index
      token below the ``None`` makes pydash raise instead of no-op,
      triefocals-5l3.1). ``None`` leaves are rare in generated data.
    - planted str (1 in 12): a ``str`` planted at an existing path, addressed
      one character down (``leaf-write`` for ``unset``, doc 3).
    """
    data = draw(containers())
    kind = draw(st.integers(0, 11)) if has_existing_path(data) else -1
    if kind in (0, 1):
        at_none = draw(existing_paths(data))
        data = plant(data, at_none, None)
        below_toks: list[Token] = ["a", "b", 0, 1]
        below = draw(st.lists(st.sampled_from(below_toks), min_size=1, max_size=2))
        toks = at_none + below
    elif kind == 2:
        at_str = draw(existing_paths(data))
        data = plant(data, at_str, draw(st.sampled_from(["ab", "a01"])))
        chars: list[Token] = [0, 1, "0", "1"]
        char = draw(st.sampled_from(chars))
        toks = at_str + [char]
    else:
        toks = draw(paths_for(data))
    sp = spellings(toks)
    name = draw(st.sampled_from([n for n in RAW_SPELLINGS if n in sp]))
    return data, toks, sp[name]


# ---- the checks, one per op family


def check_get(data: Any, toks: list[Token], p: Any) -> None:
    labels = classify(data, toks, "get")
    record_events(labels, "get", data, toks)
    expected = model_get(data, toks)
    if MISSING_KEYERROR in labels:
        assert expected is MISSING
        with pytest.raises(KeyError):
            tf.get(data, p)
        assert tf.get(data, p, default=DEFAULT) == DEFAULT
        assert tf.get(data, p, default=None) is None  # an explicit None is a real default
        assert tf.has(data, p) is False
    else:
        # the one-way int(key) fallback: the same value pydash's base_get reads
        assert tf.get(data, p) is expected
        assert tf.has(data, p) is True


def _leaf(op: Op, data: Any, toks: list[Token]) -> Any:
    old = model_get(data, toks)
    if op == "set":
        return VALUE
    if op == "update_default" and old is MISSING:
        return _upd(DEFAULT)
    return _upd(old)


def _call_write(op: Op, data: Any, p: Any) -> Any:
    if op == "set":
        return tf.set_(data, p, VALUE)
    if op == "update":
        return tf.update(data, p, _upd)
    assert op == "update_default"
    return tf.update(data, p, _upd, default=DEFAULT)


def check_write(op: Op, data: Any, toks: list[Token], p: Any) -> None:
    labels = classify(data, toks, op)
    record_events(labels, op, data, toks)
    if not labels:
        return
    before = copy.deepcopy(data)
    outcome = run(lambda: _call_write(op, data, p))
    assert strict_eq(data, before), "obj was mutated"  # doc 1

    if EMPTY_PATH in labels:  # doc 7
        assert outcome[0] == "ok", outcome
        assert strict_eq(outcome[1], VALUE if op == "set" else _upd(data))
        return
    if LEAF_WRITE in labels:  # doc 3: str/bytes, a non-field of a record
        assert outcome[0] == "raise" and isinstance(outcome[1], TypeError), outcome
        return
    if op == "update" and MISSING_KEYERROR in labels:  # doc 8
        assert outcome[0] == "raise" and isinstance(outcome[1], KeyError), outcome
        return
    walk = read_walk(data, toks)
    if outcome[0] == "raise":
        # Only slot-difference may raise: following the int key the read hit
        # (doc 5) led somewhere the next write can't go - a str/bytes (doc 3), a
        # scalar, a non-field of a record, an index past a namedtuple's last
        # field - where pydash wrote a fresh str key.
        assert SLOT_DIFFERENCE in labels, (labels, outcome)
        hit = next(i for i, (_, _, slot) in enumerate(walk) if slot != toks[i])
        failed = [(n, s) for n, _, s in walk[hit + 1 :] if not can_store(n, s)]
        assert failed, walk
        node, slot = failed[0]  # triefocals stops at the first failed store
        assert isinstance(outcome[1], store_error(node, slot)), (node, slot, outcome)
        return
    result = outcome[1]
    leaf = _leaf(op, data, toks)
    assert strict_eq(tf.get(result, toks), leaf), (result, leaf)

    if CONTAINER_CREATION in labels or NONE_INTERMEDIATE in labels:  # docs 2, 4, 9
        k = first_gap(data, toks)
        assert k is not None, labels
        gap = walk[k][1]
        assert gap is (None if NONE_INTERMEDIATE in labels else MISSING), (labels, gap)
        assert strict_eq(tf.get(result, toks[: k + 1]), fresh_chain(toks[k + 1 :], leaf))
        if op == "set":  # .key(i) spells an int Map key: Maps all the way down
            lens: tf.Lens[Any, Any] = tf.at() // toks[: k + 1]
            for t in toks[k + 1 :]:
                lens = lens.key(t)
            created = tf.set_(data, lens, VALUE)
            assert strict_eq(tf.get(created, toks[: k + 1]), fresh_chain(toks[k + 1 :], VALUE, lens_keys=True))

    if IMMUTABLE_WRITE in labels:  # doc 3: written through, types kept
        for i, (node, _, _) in enumerate(walk):
            if isinstance(node, (tuple, FrozenRec)):
                assert type(tf.get(result, toks[:i])) is type(node), (i, node)

    if SLOT_DIFFERENCE in labels:  # doc 5: the slot the read hit, no second key
        for i, (node, child, slot) in enumerate(walk):
            if slot != toks[i] and isinstance(node, (Map, dict)) and child is not MISSING:
                new = tf.get(result, toks[:i])
                assert typed_keys(new) == typed_keys(node), (node, new)
                assert type(slot) is int and slot in new


def check_unset(data: Any, toks: list[Token], p: Any) -> None:
    labels = classify(data, toks, "unset")
    record_events(labels, "unset", data, toks)
    assert UNSET_RETURN in labels  # every unset
    before = copy.deepcopy(data)
    outcome = run(lambda: tf.unset(data, p))
    assert strict_eq(data, before), "obj was mutated"
    if not toks:  # doc 7: present (the whole object) but no parent to remove it from
        assert labels == {EMPTY_PATH, UNSET_RETURN}, labels
        assert outcome[0] == "raise" and isinstance(outcome[1], TypeError), outcome
        return
    if UNSET_FIELD in labels and tf.has(data, p):  # doc 6: a present record field (typed Any) gets None
        assert outcome[0] == "ok" and outcome[1] == tf.set_(data, p, None), outcome
        return
    if labels & {UNSET_FIELD, LEAF_WRITE, REMOVAL_REFUSED}:  # doc 6 (absent field, the removal rule), doc 3 (str)
        assert outcome[0] == "raise" and isinstance(outcome[1], TypeError), outcome
        return
    assert outcome[0] == "ok", outcome
    result = outcome[1]
    walk = read_walk(data, toks)
    if len(walk) < len(toks) or walk[-1][1] is MISSING:  # missing path, None intermediate included
        assert result is data
        return
    # doc 6: a new object of obj's type, not a bool
    assert result is not data and type(result) is type(data), result
    parent, _, slot = walk[-1]
    new = tf.get(result, toks[:-1])
    assert type(new) is type(parent)
    if isinstance(parent, (Map, dict)):  # doc 5: the slot the read hit is the one removed
        assert typed_keys(new) == typed_keys(parent) - {(type(slot), slot)}, (parent, new)
    else:
        assert isinstance(parent, (list, tuple)) and isinstance(slot, int), (parent, slot)
        assert strict_eq(list(new), list(parent[:slot]) + list(parent[slot + 1 :]))


# ---- the properties


@given(cases())
@example((Map(a=Map({0: "x"})), ["a", "0"], "a.0"))  # one-way fallback: '0' reads 0
@example((Map(a=Map({"0": "s"})), ["a", 0], "a[0]"))  # ...0 never reads '0'
@example((Map(a=None), ["a", "b"], "a.b"))  # a None intermediate reads as missing
def test_get_divergences(case: tuple[Any, list[Token], Any]) -> None:
    check_get(*case)


@given(cases())
@example((Map(), ["x", "y", 1], "x.y[1]"))  # doc 2
@example(({}, ["a", 2], "a[2]"))  # doc 2: a tuple inside a dict
@example((Map(a=(1, 2)), ["a", "0"], "a.0"))  # doc 3
@example((Map(a=NTRec(1, 2)), ["a", "a"], "a.a"))  # doc 3
@example((Map(a=FrozenRec(1, 2)), ["a", "b"], "a.b"))  # doc 3
@example((Map(a="xy"), ["a", "0"], "a.0"))  # doc 3: str raises
@example((Map(a=MutRec(1, 2)), ["a", "c"], "a.c"))  # doc 3: not a field
@example((Map(a=None), ["a", "b"], "a.b"))  # doc 4
@example((Map(a=Map({0: "x"})), ["a", "0"], "a.0"))  # doc 5
@example((Map(a=1), [], []))  # doc 7
@example((Map(), ["a", 3], "a[3]"))  # doc 9
# doc 5: '0' follows the int key 0 into the leaf 0, which can't take 'a'
@example((FrozenRec(a=Map({0: 0}), b=0), ["a", "0", "a"], ["a", "0", "a"]))
# doc 4: an index token below the None makes pydash raise (hasattr(None, 0));
# triefocals writes through it (triefocals-5l3.1)
@example(({"0": -9, 1: None, "a": "0b", "b": -3}, [1, 0, 0], [1, 0, 0]))
# doc 5: '1' follows int key 1 into a 2-field namedtuple; index 2 is past its
# last field, so IndexError, where pydash wrote a fresh '1' key (triefocals-5l3.4)
@example((Map([("a", Map([(1, NTRec(a=0, b=0))])), ("0", Map([]))]), ["a", "1", 2], ["a", "1", 2]))
def test_set_divergences(case: tuple[Any, list[Token], Any]) -> None:
    check_write("set", *case)


@given(cases())
@example((Map(a=Map(b=1, c=2)), ["a", "b"], "a.b"))
@example((Map(), ["n"], "n"))  # doc 8: KeyError
@example((Map(a=Map({0: 1})), ["a", "0"], "a.0"))  # doc 5
@example((Map(a=(1, 2)), ["a", 1], "a[1]"))  # doc 3
def test_update_divergences(case: tuple[Any, list[Token], Any]) -> None:
    check_write("update", *case)


@given(cases())
@example((Map(), ["n"], "n"))  # doc 8: the updater sees the default
@example((Map(a=None), ["a", "b"], "a.b"))  # doc 4
@example((Map(), ["a", "b", 1], "a.b[1]"))  # doc 2
@example((Map({1: 0}), ["1", "a"], "1.a"))  # doc 5: '1' follows int key 1 into a scalar
@example((Map(a=Map({1: NTRec(0, 0)})), ["a", "1", 2], "a.1[2]"))  # doc 5: past a namedtuple, IndexError
def test_update_default_divergences(case: tuple[Any, list[Token], Any]) -> None:
    check_write("update_default", *case)


@given(cases())
@example((Map(a=Map(b=1, c=2)), ["a", "b"], "a.b"))  # doc 6: the new object
@example((Map(a=Map(b=1, c=2)), ["a", "zzz"], "a.zzz"))  # doc 6: obj itself
@example((Map(a=FrozenRec(1, 2)), ["a", "a"], "a.a"))  # doc 6: an Any field gets None
@example((Map(a=FrozenRec(1, 2)), ["a", "zzz"], "a.zzz"))  # doc 6: an absent field, TypeError
@example((Map(a=Map({0: "x"})), ["a", "0"], "a.0"))  # doc 5
@example((Map(a=1), [], []))  # doc 7: present but unremovable, TypeError
@example((Map(a=(1, 2, 3)), ["a", 1], "a[1]"))  # doc 6: a raw tuple refuses removal
@example((Map(a=[1, 2, 3]), ["a", 1], "a[1]"))  # a list loses the element
@example((Map(a=MutRec(Map({0: "x"}), 2)), ["a", "a", "0"], "a.a.0"))  # doc 5: across a record
def test_unset_divergences(case: tuple[Any, list[Token], Any]) -> None:
    check_unset(*case)


# ---- coverage: every class is flagged, and so asserted, on generated cases


def test_every_divergence_class_is_asserted() -> None:
    """Each class in ``DIVERGENCES`` is flagged on some case the properties draw."""
    seen: Counter[str] = Counter()

    @settings(max_examples=800, derandomize=True, database=None)
    @given(cases())
    def collect(case: tuple[Any, list[Token], Any]) -> None:
        data, toks, _ = case
        for op in OPS:
            seen.update(classify(data, toks, op))

    collect()
    missing = DIVERGENCES - seen.keys()
    assert not missing, f"never exercised: {sorted(missing)} (seen {dict(seen)})"


def test_records_are_generated() -> None:
    """Sanity: the record types the record-only classes need come out of ``containers()``."""
    found: set[type] = set()

    @settings(max_examples=300, derandomize=True, database=None)
    @given(containers())
    def collect(x: Any) -> None:
        stack = [x]
        while stack:
            n = stack.pop()
            if is_record(n):
                found.add(type(n))
            if isinstance(n, (Map, dict)):
                stack.extend(n.values())
            elif isinstance(n, (list, tuple)):
                stack.extend(n)
            elif dataclasses.is_dataclass(n):
                stack.extend(getattr(n, f.name) for f in dataclasses.fields(n))

    collect()
    assert found == {FrozenRec, MutRec, NTRec}, found


# ---- examples: each doc section's claim, spelled out


def test_doc2_created_intermediates_are_persistent() -> None:
    assert tf.set_(Map(), "x.y[1]", "hi") == Map(x=Map(y=(None, "hi")))
    assert strict_eq(tf.set_({}, "a[2]", 1), {"a": (None, None, 1)})


def test_doc3_immutable_containers_are_writable() -> None:
    assert tf.set_(Map(a=(1, 2)), "a.0", 9) == Map(a=(9, 2))
    assert tf.set_(Map(a=NTRec(1, 2)), "a.a", 9) == Map(a=NTRec(9, 2))
    assert tf.set_(Map(a=FrozenRec(1, 2)), "a.b", 9) == Map(a=FrozenRec(1, 9))
    with pytest.raises(TypeError):
        tf.set_(Map(a="xy"), "a.0", "z")
    with pytest.raises(TypeError):
        tf.set_(Map(a=b"xy"), "a.0", 1)


def test_doc4_none_intermediate_is_written_through() -> None:
    assert tf.set_(Map(a=None), "a.b", 1) == Map(a=Map(b=1))
    assert tf.set_(Map(a=None), "a[1]", 1) == Map(a=(None, 1))
    assert tf.update(Map(a=None), "a.b", lambda n: n + 1, default=0) == Map(a=Map(b=1))
    assert tf.set_(Map(a=Map(b=None)), "a.b", 1) == Map(a=Map(b=1))  # a None leaf is a value


def test_doc5_writes_go_to_the_slot_the_read_hit() -> None:
    m = Map(a=Map({0: "x"}))
    assert tf.get(m, "a.0") == "x"
    assert strict_eq(tf.set_(m, "a.0", "y"), Map(a=Map({0: "y"})))
    assert strict_eq(tf.update(m, "a.0", lambda s: s + "!"), Map(a=Map({0: "x!"})))
    assert strict_eq(tf.unset(m, "a.0"), Map(a=Map()))
    # a key that isn't there is written as parsed
    assert strict_eq(tf.set_(Map(), "a.0", 1), Map(a=Map({"0": 1})))
    assert strict_eq(tf.set_(Map(), "a[0]", 1), Map(a=(1,)))
    # the str key wins over the fallback when both exist
    both = Map(a=Map({"0": "s", 0: "i"}))
    assert strict_eq(tf.set_(both, "a.0", "V"), Map(a=Map({"0": "V", 0: "i"})))


def test_int_fallback_is_one_way() -> None:
    assert tf.get(Map(a=Map({0: "x"})), "a.0") == "x"
    assert tf.get(Map(a=("x",)), "a.0") == "x"
    with pytest.raises(KeyError):
        tf.get(Map(a=Map({"0": "s"})), "a[0]")
    assert tf.has(Map(a=Map({"0": "s"})), ["a", 0]) is False
    assert tf.get(Map({"0": "s", 0: "i"}), 0) == "i"  # bare int: the int key
    assert tf.get(Map({"0": "s", 0: "i"}), "0") == "s"  # str: the str key first


def test_doc6_unset_returns_the_new_object() -> None:
    m = Map(a=Map(b=1, c=2))
    assert tf.unset(m, "a.b") == Map(a=Map(c=2))
    assert tf.unset(m, "a.zzz") is m
    assert tf.unset(Map(a=None), "a.b") is not None
    # a record field never vanishes: typed Any, it gets None (triefocals-4az.86.30)
    assert tf.unset(Map(a=FrozenRec(1, 2)), "a.a") == Map(a=FrozenRec(None, 2))
    assert tf.unset(Map(a=NTRec(1, 2)), "a.a") == Map(a=NTRec(None, 2))
    with pytest.raises(TypeError):
        tf.unset(Map(a=FrozenRec(1, 2)), "a.zzz")


def test_doc7_empty_path_is_the_whole_object() -> None:
    m = Map(a=1)
    assert tf.set_(m, [], 2) == 2
    assert tf.get(m, []) is m
    assert tf.update(m, [], _upd) == ("U", m)
    # unset removes a focus from its parent; the root has none: TypeError, all spellings
    with pytest.raises(TypeError):
        tf.unset(m, [])
    with pytest.raises(TypeError):
        tf.unset(m, tf.path([]))
    with pytest.raises(TypeError):
        tf.unset(m, tf.at())


def test_doc8_missing_values_raise_without_a_default() -> None:
    with pytest.raises(KeyError):
        tf.get(Map(), "a")
    assert tf.get(Map(), "a", default=None) is None
    with pytest.raises(KeyError):
        tf.get(Map(a=None), "a.b")
    with pytest.raises(KeyError):
        tf.update(Map(), "n", lambda n: n + 1)
    assert tf.update(Map(), "n", lambda n: n + 1, default=0) == Map(n=1)
    assert tf.update(Map(), "n", _upd, default=None) == Map(n=("U", None))


def test_doc9_index_creates_tuple_key_lens_creates_map() -> None:
    assert tf.set_(Map(), "a[3]", 1) == Map(a=(None, None, None, 1))
    assert tf.set_(Map(), ["a", 3], 1) == Map(a=(None, None, None, 1))
    assert strict_eq(tf.set_(Map(), tf.at().key("a").key(3), 1), Map(a=Map({3: 1})))
    # a bare int on a one-segment path writes the int key of a Map
    assert strict_eq(tf.set_(Map(), 3, 1), Map({3: 1}))
