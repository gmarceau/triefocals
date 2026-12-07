"""``tf.merge`` / ``tf.merge_with`` laws over generated trees (PT-M1, triefocals-5l3.5).

Data: ``containers()`` destinations (Map / dict / tuple / list / record roots) and
``merge_sources(dest)`` sources. Independent container pairs mostly share no keys and
raise ``TypeError`` at the top level, so ``merge_sources`` builds a source of the
destination's top-level family that reuses its keys and subtrees (shared as is, deep-
merged again, or replaced by a fresh leaf / value) plus some fresh keys, so collisions
of every kind occur (``event`` labels in ``label_collisions``).

Laws:

* identity: no source, ``None`` sources, an empty source, ``merge(s, s)`` -> ``s``
  itself; ``merge(None, ...)`` -> ``None``; a record source at the top raises;
* exactness: ``merge`` / ``merge_with`` equal a recursive reference model with exact
  keys, in both int-key-fallback modes (``'0'`` is never ``0``);
* idempotence, variadic = left fold (true associativity is FALSE: one example
  documents it);
* purity and structural sharing of untouched subtrees; a no-op merge returns ``s``;
* ``merge_with``: ``combine`` is called exactly on the model's collisions, in walk
  order; ``combine=second`` equals ``merge`` when no nested sequence pair collides;
  ``combine=first`` applied twice returns the first result itself;
* pydash oracle on the thawed (dict/list) data, when no key ``int()``-collides.

Records are keyed by field name; namedtuple positional keys alias field names (bug
triefocals-5l3.15) and are pinned by a strict xfail.
"""

import copy
from collections.abc import Callable, Hashable, Iterator
from typing import Any

import pydash
import pytest
from hypothesis import event, example, given
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf
from strategies.data import (
    FIELD_NAMES,
    KEY_ALPHABET,
    NTRec,
    containers,
    is_record,
    leaves,
    record_free_containers,
    thaw,
    values,
)

# --- families (independent of src/triefocals/_merge.py) ------------------------------


def is_mapping(x: object) -> bool:
    return isinstance(x, (Map, dict))


def is_sequence(x: object) -> bool:
    return isinstance(x, (list, tuple)) and not is_record(x)


def mergeable(d: object, s: object) -> bool:
    """``s`` merges into ``d`` key by key: same family, or a mapping into a record."""
    if is_mapping(s):
        return is_mapping(d) or is_record(d)
    if is_sequence(s):
        return is_sequence(d)
    return False


def deep(d: object, s: object, with_combine: bool) -> bool:
    """A collision the walk recurses into (``merge_with`` only recurses into mappings)."""
    return mergeable(d, s) and (not with_combine or is_mapping(s))


_MISSING: Any = object()


def entries(s: Any) -> Iterator[tuple[Hashable, Any]]:
    """A source's ``(key, value)`` pairs: mapping items or sequence positions."""
    if is_mapping(s):
        return iter(list(s.items()))
    return iter(enumerate(s))


def get_exact(d: Any, k: Hashable) -> Any:
    """``d``'s value at ``k`` (exact key; a record field by name) or ``_MISSING``."""
    if is_mapping(d):
        return d.get(k, _MISSING)
    if is_record(d):
        assert isinstance(k, str) and k in FIELD_NAMES
        return getattr(d, k)
    assert isinstance(k, int)
    return d[k] if k < len(d) else _MISSING


# --- the reference model --------------------------------------------------------------

Combine = Callable[[Any, Any], Any]


def model(d: Any, s: Any, combine: Combine | None = None) -> Any:
    """``s`` merged into ``d`` (assumes ``mergeable(d, s)``), recursively, exact keys."""

    def step(dv: Any, sv: Any) -> Any:
        if dv is _MISSING:
            return sv
        if deep(dv, sv, combine is not None):
            return model(dv, sv, combine)
        return sv if combine is None else combine(dv, sv)

    if is_mapping(d):
        out = dict(d)
        for k, sv in entries(s):
            out[k] = step(out.get(k, _MISSING), sv)
        return Map(out) if isinstance(d, Map) else out
    if is_record(d):
        return copy.replace(d, **{str(k): step(get_exact(d, k), sv) for k, sv in entries(s)})
    items = list(d)
    for i, sv in entries(s):
        assert isinstance(i, int)
        if i < len(items):
            items[i] = step(items[i], sv)
        else:
            items.append(sv)
    return tuple(items) if isinstance(d, tuple) else items


def model_merge(d: Any, *sources: Any, combine: Combine | None = None) -> Any:
    if d is None:
        return None
    for s in sources:
        if s is not None:
            d = model(d, s, combine)
    return d


def collisions(d: Any, s: Any) -> list[tuple[Any, Any]]:
    """The ``(dest, src)`` pairs ``merge_with`` hands to ``combine``, in walk order."""
    out: list[tuple[Any, Any]] = []

    def walk(d: Any, s: Any) -> None:
        for k, sv in entries(s):
            dv = get_exact(d, k)
            if dv is _MISSING:
                continue
            if deep(dv, sv, True):
                walk(dv, sv)
            else:
                out.append((dv, sv))

    walk(d, s)
    return out


def nested_sequence_pair(d: Any, s: Any) -> bool:
    """A sequence-into-sequence collision below the top level on ``merge_with``'s walk."""
    for k, sv in entries(s):
        dv = get_exact(d, k)
        if dv is _MISSING:
            continue
        if is_sequence(dv) and is_sequence(sv):
            return True
        if deep(dv, sv, True) and nested_sequence_pair(dv, sv):
            return True
    return False


def label_collisions(d: Any, s: Any, top: bool = True) -> int:
    """``event`` the collision kinds of merging ``s`` into ``d``; returns their count."""
    n = 0
    for k, sv in entries(s):
        dv = get_exact(d, k)
        if dv is _MISSING:
            event("key: placed (dest missing)")
            continue
        n += 1
        if mergeable(dv, sv):
            kind = "record" if is_record(dv) else ("mapping" if is_mapping(dv) else "sequence")
            event(f"collision: deep merge into a {kind}")
            n += label_collisions(dv, sv, top=False)
        elif dv is sv:
            event("collision: shared value")
        else:
            event("collision: replace")
    if top:
        event(f"collisions: {'none' if n == 0 else '1-3' if n <= 3 else '4+'}")
    return n


# --- generators ------------------------------------------------------------------------


def contains_record(x: Any) -> bool:
    if is_record(x):
        return True
    if is_mapping(x) or is_sequence(x):
        return any(contains_record(v) for _, v in entries(x))
    return False


def fresh_values() -> st.SearchStrategy[Any]:
    return values(max_leaves=6)


def mapping_of(pairs: list[tuple[Hashable, Any]], as_map: bool) -> Any:
    return Map(pairs) if as_map else dict(pairs)


@st.composite
def merge_sources(draw: st.DrawFn, dest: Any, nt_positions: bool = False) -> Any:
    """A source of ``dest``'s top-level family (a mapping for a record) reusing its keys
    and subtrees, plus fresh keys for a mapping. Records take field names (and, with
    ``nt_positions``, a namedtuple's positions too: bug triefocals-5l3.15)."""

    def value_for(dv: Any) -> Any:
        if dv is _MISSING:
            return draw(fresh_values())
        how = draw(st.integers(0, 4))
        if how == 0:
            return dv  # shared as is
        if how == 1 and (is_mapping(dv) or is_sequence(dv) or is_record(dv)):
            return draw(merge_sources(dv, nt_positions))  # merged again, deeper
        if how == 2:
            return None
        if how == 3:
            return draw(leaves())
        v = draw(fresh_values())
        if mergeable(dv, v) and contains_record(dv):
            # a fresh mapping would deep-merge non-field keys into a record: TypeError
            return draw(leaves())
        return v

    if is_mapping(dest) or is_record(dest):
        # at least one key the destination has (a collision), plus fresh keys
        own: list[Hashable] = list(dest.keys()) if is_mapping(dest) else list(FIELD_NAMES)
        if nt_positions and isinstance(dest, NTRec):
            own += [0, 1]
        fresh = [k for k in KEY_ALPHABET if k not in own] if is_mapping(dest) else []
        ks: list[Hashable] = []
        if own:
            ks += draw(st.lists(st.sampled_from(own), min_size=1, max_size=4, unique=True))
        if fresh:
            ks += draw(st.lists(st.sampled_from(fresh), max_size=2, unique=True))
        # a namedtuple position reads the field at that position
        pairs = [(k, value_for(dest[k] if is_record(dest) and isinstance(k, int) else get_exact(dest, k))) for k in ks]
        return mapping_of(pairs, draw(st.booleans()))
    n = draw(st.integers(min(1, len(dest)), len(dest) + 2))
    items = [value_for(dest[i] if i < len(dest) else _MISSING) for i in range(n)]
    return tuple(items) if draw(st.booleans()) else items


def with_source(dests: st.SearchStrategy[Any]) -> st.SearchStrategy[tuple[Any, Any]]:
    return dests.flatmap(lambda d: st.tuples(st.just(d), merge_sources(d)))


def with_two_sources(dests: st.SearchStrategy[Any]) -> st.SearchStrategy[tuple[Any, Any, Any]]:
    """``(s, a, b)`` with ``b`` drawn against ``s`` merged with ``a`` (by the model), the
    destination it is folded into."""
    return with_source(dests).flatmap(
        lambda da: st.tuples(st.just(da[0]), st.just(da[1]), merge_sources(model(da[0], da[1])))
    )


CASES = with_source(containers())


def first(d: Any, s: Any) -> Any:
    return d


def second(d: Any, s: Any) -> Any:
    return s


def tagged(d: Any, s: Any) -> Any:
    return ("combined", d, s)


# --- identity ---------------------------------------------------------------------------


@given(containers(), st.lists(values(max_leaves=6), max_size=3))
def test_identity(s: Any, xs: list[Any]) -> None:
    assert tf.merge(s) is s
    assert tf.merge(None, *xs) is None
    assert tf.merge(s, None) is s
    assert tf.merge(s, None, None) is s
    assert tf.merge_with(s, combine=tagged) is s
    assert tf.merge_with(None, *xs, combine=tagged) is None
    assert tf.merge_with(s, None, combine=tagged) is s
    if is_mapping(s) or is_record(s):
        assert tf.merge(s, Map()) is s
        assert tf.merge(s, {}) is s
    else:
        assert tf.merge(s, ()) is s
        assert tf.merge(s, []) is s
    if is_record(s):
        with pytest.raises(TypeError):  # a record source is a value
            tf.merge(s, s)
        with pytest.raises(TypeError):
            tf.merge_with(s, s, combine=tagged)
    else:
        assert tf.merge(s, s) is s
        assert tf.merge_with(s, s, combine=first) is s


# --- exactness against the model, both int-key-fallback modes ---------------------------


@pytest.mark.parametrize("fallback", [True, False])
@given(case=CASES)
def test_merge_is_the_exact_model(fallback: bool, case: tuple[Any, Any]) -> None:
    s, x = case
    label_collisions(s, x)
    with tf.int_key_fallback(fallback):
        assert tf.merge(s, x) == model(s, x)
        assert tf.merge_with(s, x, combine=tagged) == model(s, x, tagged)


@pytest.mark.parametrize("fallback", [True, False])
@given(st.dictionaries(st.sampled_from(KEY_ALPHABET), leaves(), max_size=4).map(Map),
       st.dictionaries(st.sampled_from(KEY_ALPHABET), leaves(), max_size=4))
def test_map_dest_never_aliases_str_and_int_keys(fallback: bool, d: Any, s: dict[Any, Any]) -> None:
    for k in s:
        if str(k) in map(str, d) and k not in d:
            event("str/int sibling key in source")
    with tf.int_key_fallback(fallback):
        out = tf.merge(d, s)
    assert set(out) == set(d) | set(s)
    for k in out:
        assert out[k] is (s[k] if k in s else d[k])


# --- idempotence, left fold -------------------------------------------------------------


@given(CASES)
def test_merge_is_idempotent(case: tuple[Any, Any]) -> None:
    s, x = case
    once = tf.merge(s, x)
    assert tf.merge(once, x) == once
    # and the second merge changes nothing at all: it returns its input itself
    assert tf.merge(once, x) is once


@pytest.mark.xfail(strict=True, reason="triefocals-5l3.15")
@example(case=(NTRec(a=Map(), b=Map()), Map({0: None, "a": 0})))
@given(case=containers().flatmap(lambda d: st.tuples(st.just(d), merge_sources(d, nt_positions=True))))
def test_merge_is_idempotent_with_namedtuple_positions(case: tuple[Any, Any]) -> None:
    s, x = case
    once = tf.merge(s, x)
    assert tf.merge(once, x) == once


@given(with_two_sources(containers()))
def test_variadic_is_a_left_fold(case: tuple[Any, Any, Any]) -> None:
    s, a, b = case
    assert tf.merge(s, a, b) == tf.merge(tf.merge(s, a), b)
    assert tf.merge(s, a, None, b) == model_merge(s, a, b)
    assert tf.merge_with(s, a, b, combine=tagged) == tf.merge_with(
        tf.merge_with(s, a, combine=tagged), b, combine=tagged
    )


def test_associativity_is_not_a_law() -> None:
    """Documenting why only the left fold is tested."""
    s, a, b = Map(k=(1, 2, 3)), Map(k=5), Map(k=(9,))
    assert tf.merge(tf.merge(s, a), b) == Map(k=(9,))
    assert tf.merge(s, tf.merge(a, b)) == Map(k=(9, 2, 3))


# --- purity, sharing --------------------------------------------------------------------


def assert_untouched_shared(d: Any, s: Any, out: Any, with_combine: bool) -> None:
    """Every destination child the source does not reach is ``out``'s child itself."""
    if is_mapping(d):
        touched = set(s.keys())
        for k in d:
            if k not in touched:
                assert out[k] is d[k]
    elif is_record(d):
        for f in FIELD_NAMES:
            if f not in s:
                assert getattr(out, f) is getattr(d, f)
    else:
        for i in range(len(s), len(d)):
            assert out[i] is d[i]
    for k, sv in entries(s):
        dv = get_exact(d, k)
        if dv is not _MISSING and deep(dv, sv, with_combine):
            assert_untouched_shared(dv, sv, get_exact(out, k), with_combine)
        elif dv is _MISSING:
            assert get_exact(out, k) is sv  # placed as is


@given(CASES)
def test_purity_and_structural_sharing(case: tuple[Any, Any]) -> None:
    s, x = case
    s_copy, x_copy = copy.deepcopy(s), copy.deepcopy(x)
    out = tf.merge(s, x)
    out_mw = tf.merge_with(s, x, combine=tagged)
    assert s == s_copy
    assert x == x_copy
    assert_untouched_shared(s, x, out, with_combine=False)
    assert_untouched_shared(s, x, out_mw, with_combine=True)


# --- merge_with -------------------------------------------------------------------------


@given(CASES)
def test_combine_is_called_exactly_on_the_collisions(case: tuple[Any, Any]) -> None:
    s, x = case
    calls: list[tuple[Any, Any]] = []

    def record_call(d: Any, v: Any) -> Any:
        calls.append((d, v))
        return v

    tf.merge_with(s, x, combine=record_call)
    expected = collisions(s, x)
    event(f"combine calls: {'0' if not expected else '1-3' if len(expected) <= 3 else '4+'}")
    assert len(calls) == len(expected)
    for (cd, cs), (ed, es) in zip(calls, expected, strict=True):
        assert cd is ed and cs is es


@given(CASES)
def test_combine_second_is_merge_without_nested_sequence_pairs(case: tuple[Any, Any]) -> None:
    s, x = case
    if nested_sequence_pair(s, x):
        event("nested sequence pair: merge_with hands it to combine")
        return
    event("no nested sequence pair")
    assert tf.merge_with(s, x, combine=second) == tf.merge(s, x)


def test_top_level_sequence_pair_still_merges_index_by_index() -> None:
    top: Any = (1, 2, 3)
    assert tf.merge_with(top, (9,), combine=tagged) == (("combined", 1, 9), 2, 3)
    assert tf.merge_with(Map(k=(1, 2, 3)), Map(k=(9,)), combine=second) == Map(k=(9,))


@given(CASES)
def test_combine_first_twice_returns_the_first_result(case: tuple[Any, Any]) -> None:
    s, x = case
    once = tf.merge_with(s, x, combine=first)
    assert tf.merge_with(once, x, combine=first) is once


# --- pydash oracle ----------------------------------------------------------------------


def int_collision(d: Any, s: Any) -> bool:
    """Two different keys with the same ``str`` (``'1'`` vs ``1``) that pydash merges
    one into the other: a source key against a dest key at a mapping node on the merge
    walk, or two keys of one source mapping anywhere in it (the first placed, the
    second merged into it)."""
    if is_mapping(d) and is_mapping(s):
        dkeys = {str(k): k for k in d}
        if any(str(k) in dkeys and dkeys[str(k)] != k for k in s):
            return True
    for k, sv in entries(s):
        dv = get_exact(d, k)
        if dv is not _MISSING and mergeable(dv, sv) and int_collision(dv, sv):
            return True
    return self_collision(s)


def self_collision(s: Any) -> bool:
    if is_mapping(s) and len({str(k) for k in s}) < len(s):
        return True
    return (is_mapping(s) or is_sequence(s)) and any(self_collision(v) for _, v in entries(s))


@given(with_source(record_free_containers()))
def test_pydash_oracle_on_plain_data(case: tuple[Any, Any]) -> None:
    d, s = thaw(case[0]), thaw(case[1])
    if int_collision(d, s):
        event("pydash: int()-colliding key (documented divergence)")
        return
    event("pydash: exact keys only")
    assert tf.merge(d, s) == pydash.merge(copy.deepcopy(d), copy.deepcopy(s))


def test_divergence_merge_keys_are_exact() -> None:
    """docs section 11: pydash merges a ``'1'`` source container into ``dest[1]`` (and
    writes the result under ``'1'``); triefocals keeps ``'1'`` as its own key."""
    d: dict[Any, Any] = {1: {"a": 1}}
    s: dict[Any, Any] = {"1": {"b": 2}}
    assert tf.merge(d, s) == {1: {"a": 1}, "1": {"b": 2}}
    assert pydash.merge(copy.deepcopy(d), copy.deepcopy(s)) == {1: {"a": 1, "b": 2}, "1": {"a": 1, "b": 2}}

