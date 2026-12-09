"""Shared data strategies for the property suite (PT-F2).

Every later property bead generates its data from here:

- ``leaves()``: small ints, short ``'ab01'`` strings, ``None``, bools.
- ``keys()``: ``'a', 'b', '0', '1', 0, 1`` - deliberate str/int collisions
  (``'0'`` vs ``0``). No bool keys: ``True == 1`` with an equal hash, so dict
  and Map collapse them into one key (PT-D4 covers that collision directly).
- ``containers()``: recursive Map / tuple / dict / list / record structures,
  capped at ``max_leaves`` leaves in total (``st.recursive``), always a
  container at the top. Map and dict pairs are deduped by key equality.
- ``record_free_containers()``: the same without records; the domain of
  ``freeze`` and of the container-family equivalence beads.
- ``frozen_containers()`` / ``plain_containers()``: record-free data made of
  Map/tuple only, resp. dict/list only (the two sides of a round trip).
- ``thaw`` / ``freeze``: Map <-> dict and tuple <-> list, recursively; ``thaw``
  also turns records into dicts of their fields. ``freeze`` is only defined
  on record-free data. ``freeze(thaw(x)) == x`` holds exactly when ``x`` is
  frozen (a record-free x mixing in dicts/lists gives ``freeze(x)`` instead,
  since ``Map() != {}``); ``thaw(freeze(x)) == thaw(x)`` holds for all of it.

Records are three module-level types sharing the field alphabet ``a``/``b``
(which also collide with the ``'a'``/``'b'`` keys): ``FrozenRec`` (frozen
dataclass), ``MutRec`` (mutable dataclass) and ``NTRec`` (namedtuple).
"""

import dataclasses
from collections.abc import Callable
from typing import Any, NamedTuple

from hypothesis import strategies as st
from immutables import Map

LEAF_CAP = 40
"""Default total-leaf cap. st.recursive skews small: over 2000 random draws the
median container has ~5-6 leaves, mean ~8, max near the cap."""

KEY_ALPHABET: tuple[str | int, ...] = ("a", "b", "0", "1", 0, 1)
FIELD_NAMES: tuple[str, ...] = ("a", "b")


@dataclasses.dataclass(frozen=True)
class FrozenRec:
    a: Any
    b: Any


@dataclasses.dataclass
class MutRec:
    a: Any
    b: Any


class NTRec(NamedTuple):
    a: Any
    b: Any


RECORD_TYPES: tuple[type, ...] = (FrozenRec, MutRec, NTRec)


def is_record(x: object) -> bool:
    """A generated record: a dataclass instance or a namedtuple."""
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return True
    return isinstance(x, tuple) and hasattr(x, "_fields")


def is_container(x: object) -> bool:
    return isinstance(x, (Map, dict, list, tuple)) or is_record(x)


def leaves() -> st.SearchStrategy[Any]:
    return st.one_of(
        st.integers(-9, 9),
        st.text(alphabet="ab01", max_size=4),
        st.none(),
        st.booleans(),
    )


def keys() -> st.SearchStrategy[str | int]:
    return st.sampled_from(KEY_ALPHABET)


def _pairs(children: st.SearchStrategy[Any]) -> st.SearchStrategy[list[tuple[str | int, Any]]]:
    # Deduped by key equality when built: dict(pairs) / Map(pairs) keep the last
    # value per key. (unique_by= would make Hypothesis repr the huge recursive
    # strategy on every rejected draw.)
    return st.lists(st.tuples(keys(), children), max_size=6)


def _extend(records: bool, removable: bool = False) -> Callable[[st.SearchStrategy[Any]], st.SearchStrategy[Any]]:
    def extend(children: st.SearchStrategy[Any]) -> st.SearchStrategy[Any]:
        items = st.lists(children, max_size=6)
        pairs = _pairs(children)
        options: list[st.SearchStrategy[Any]] = (
            [pairs.map(Map), items]
            if removable
            else [pairs.map(Map), pairs.map(dict), items.map(tuple), items]
        )
        if records and not removable:
            options += [st.builds(t, a=children, b=children) for t in RECORD_TYPES]
        return st.one_of(options)

    return extend


def values(max_leaves: int = LEAF_CAP, *, records: bool = True, removable: bool = False) -> st.SearchStrategy[Any]:
    """A leaf or a container: the raw ``st.recursive`` output. ``removable``: Map and
    list containers only (no records), the ones a raw path may remove from without
    a declared type (the removal rule, triefocals-4az.86.20)."""
    return st.recursive(leaves(), _extend(records, removable), max_leaves=max_leaves)


def containers(max_leaves: int = LEAF_CAP, *, removable: bool = False) -> st.SearchStrategy[Any]:
    """A container (Map/dict/tuple/list/record) at the top, at most ``max_leaves`` leaves;
    ``removable``: Map/list only (see :func:`values`)."""
    return values(max_leaves, removable=removable).filter(is_container)


def removal_allowed(parent: object) -> bool:
    """A raw path may remove an entry from ``parent``: a Map or a list (the removal
    rule with no declared type, triefocals-4az.86.20)."""
    return isinstance(parent, (Map, list))


def record_free_containers(max_leaves: int = LEAF_CAP) -> st.SearchStrategy[Any]:
    """Like ``containers`` without records: the domain of ``freeze``."""
    return values(max_leaves, records=False).filter(is_container)


def frozen_containers(max_leaves: int = LEAF_CAP) -> st.SearchStrategy[Any]:
    """Record-free containers built only from Map and tuple: ``freeze(thaw(x)) == x``."""
    return record_free_containers(max_leaves).map(freeze)


def plain_containers(max_leaves: int = LEAF_CAP) -> st.SearchStrategy[Any]:
    """Containers built only from dict and list (pydash's home turf): ``thaw(freeze(x)) == x``."""
    return record_free_containers(max_leaves).map(thaw)


def children_of(x: object) -> list[Any]:
    """The direct child values of a container (empty for a leaf)."""
    if isinstance(x, (Map, dict)):
        return list(x.values())
    if is_record(x):
        return [getattr(x, f) for f in FIELD_NAMES]
    if isinstance(x, (list, tuple)):
        return list(x)
    return []


def count_leaves(x: object) -> int:
    if not is_container(x):
        return 1
    return sum(count_leaves(c) for c in children_of(x))


def thaw(x: Any) -> Any:
    """Map -> dict, tuple -> list, record -> dict of its fields; recursive."""
    if isinstance(x, (Map, dict)):
        return {k: thaw(v) for k, v in x.items()}
    if is_record(x):
        return {f: thaw(getattr(x, f)) for f in FIELD_NAMES}
    if isinstance(x, (list, tuple)):
        return [thaw(v) for v in x]
    return x


def removable(x: Any) -> Any:
    """dict -> Map, tuple -> list; recursive, record-free: the families a raw path
    may remove from (the removal rule, triefocals-4az.86.20). ``thaw(removable(x)) ==
    thaw(x)``."""
    if is_record(x):
        raise TypeError(f"removable is not defined on records: {x!r}")
    if isinstance(x, (Map, dict)):
        return Map({k: removable(v) for k, v in x.items()})
    if isinstance(x, (list, tuple)):
        return [removable(v) for v in x]
    return x


def freeze(x: Any) -> Any:
    """dict -> Map, list -> tuple; recursive. Defined on record-free data only."""
    if is_record(x):
        raise TypeError(f"freeze is not defined on records: {x!r}")
    if isinstance(x, (Map, dict)):
        return Map({k: freeze(v) for k, v in x.items()})
    if isinstance(x, (list, tuple)):
        return tuple(freeze(v) for v in x)
    return x
