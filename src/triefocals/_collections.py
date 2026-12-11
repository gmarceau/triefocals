"""pydash's collection functions, with ``immutables.Map`` results.

``group_by_with`` is the engine: it sorts a collection's values into groups by key and
folds each group with ``combine``. ``group_by`` and ``key_by`` are built on it;
``count_by`` and ``partition`` forward to pydash; ``invert`` is its own short pass.
``invert_by``, ``map_keys``, ``map_values``, ``uniq_by``, ``min_by`` and ``max_by``
forward to pydash, with a ``dict`` result upgraded to a ``Map``. So do
``from_pairs``, ``to_pairs``, ``zip_object`` and ``pluck``; ``pick`` (keys, not paths),
``zip_object_deep`` (built on ``set_``), ``nest`` (on ``group_by``), ``sort_by`` and
``order_by`` (values first on a mapping) are triefocals' own, and so is ``pick_by``
(literal keys: pydash 8.1 reads a ``"a.b"`` key as a path).

Every callback follows pydash's ``iteriteratee`` contract: ``iteratee(value)``,
``iteratee(value, key)`` or ``iteratee(value, key, collection)`` by the number of
parameters it takes, or a pydash shorthand (a property name, a ``[path, value]`` pair,
a dict to match), or ``None`` for the value itself. On a mapping the values are
grouped, never the keys.

Typing follows pydash's overloads, with ``dict`` swapped for ``Map``: a callable or
``None`` iteratee gives precise key and value types, a shorthand gives ``Any`` keys.
A three-parameter *lambda* also lands on ``Any``: mypy cannot pick among the overloads
for it (a ``def`` with annotations is precise). As with ``functools.reduce``, an empty
``initial`` (``[]``, ``()``, ``None``) needs the result annotated for mypy to infer the
accumulator type.
"""

from collections.abc import Callable, Hashable, Iterable, Iterator, Mapping, Sequence, Set
from typing import TYPE_CHECKING, Any, cast, overload

import immutables
import pydash
from pydash import helpers as _pydash_helpers
from pydash.types import IterateeObjT

from triefocals._api import set_
from triefocals._paths import PathLike
from triefocals._sentinel import NO_DEFAULT

if TYPE_CHECKING:
    from _typeshed import SupportsRichComparison

__all__ = [
    "count_by",
    "from_pairs",
    "group_by",
    "group_by_with",
    "invert",
    "invert_by",
    "key_by",
    "map_keys",
    "map_values",
    "max_by",
    "min_by",
    "nest",
    "order_by",
    "partition",
    "pick",
    "pick_by",
    "pluck",
    "sort_by",
    "to_pairs",
    "uniq_by",
    "zip_object",
    "zip_object_deep",
]

type Shorthand = IterateeObjT
"""A pydash iteratee shorthand: a property name or index, a ``[path, value]`` pair,
or a dict of properties to match."""

type Elements[V] = Sequence[V] | Set[V] | Iterator[V]
"""A non-mapping collection, as the overloads see it. Not ``Iterable[V]``: a ``Map[K, V]``
is also an ``Iterable[K]``, and a lambda that fits both readings would make mypy answer
``Any``. At runtime any iterable is accepted."""

_iteriteratee = cast(
    "Callable[[object, object], Iterable[tuple[Any, Any, Any, Any]]]", _pydash_helpers.iteriteratee
)
"""pydash ``iteriteratee`` (untyped upstream): yields ``(result, value, key, collection)``."""

_iterator = cast("Callable[[object], Iterable[tuple[Any, Any]]]", _pydash_helpers.iterator)
"""pydash ``iterator`` (untyped upstream): ``(key, value)`` pairs, indexes for a sequence."""


def _to_map[K, V](d: dict[K, V]) -> immutables.Map[K, V]:
    """Upgrade a ``dict`` result (pydash's, or one built here) to a ``Map``: every
    function here returns through it."""
    return immutables.Map(d)


def _group(
    collection: object,
    iteratee: object,
    start: Callable[[Any], Any],
    combine: Callable[[Any, Any], Any],
) -> dict[Any, Any]:
    """The fold behind ``group_by_with``: ``start(value)`` opens a key's group,
    ``combine(acc, value)`` extends it. A ``dict``, so the caller can check it before
    it becomes a ``Map``."""
    groups: dict[Any, Any] = {}
    for key, value, _, _ in _iteriteratee(collection, iteratee):
        groups[key] = combine(groups[key], value) if key in groups else start(value)
    return groups


def _append(acc: list[Any], value: object) -> list[Any]:
    """``group_by``'s combine. Each group's list is private to the fold, so it grows in
    place: ``O(n)``, where a fresh list per value would be ``O(n^2)``."""
    acc.append(value)
    return acc


def _refuse_duplicates(fn: str, what: str, groups: dict[Any, list[Any]], hint: str) -> None:
    """Raise ``ValueError`` naming every key with more than one entry (in iteration
    order, so a ``Map`` input lists them in hash order)."""
    dups = [k for k, vs in groups.items() if len(vs) > 1]
    if dups:
        raise ValueError(
            f"{fn}: duplicate {what} {', '.join(map(repr, dups))}; "
            f"pydash would keep the last, triefocals refuses ({hint})"
        )


# ---- group_by_with


@overload
def group_by_with[V, A](
    collection: Mapping[Any, V], iteratee: None = None, *, combine: Callable[[A, V], A], initial: A
) -> immutables.Map[V, A]: ...
@overload
def group_by_with[K, V, R, A](
    collection: Mapping[K, V], iteratee: Callable[[V], R], *, combine: Callable[[A, V], A], initial: A
) -> immutables.Map[R, A]: ...
@overload
def group_by_with[K, V, R, A](
    collection: Mapping[K, V], iteratee: Callable[[V, K], R], *, combine: Callable[[A, V], A], initial: A
) -> immutables.Map[R, A]: ...
@overload
def group_by_with[K, V, R, A](
    collection: Mapping[K, V],
    iteratee: Callable[[V, K, Mapping[K, V]], R],
    *,
    combine: Callable[[A, V], A],
    initial: A,
) -> immutables.Map[R, A]: ...
@overload
def group_by_with[V, A](
    collection: Mapping[Any, V], iteratee: Shorthand, *, combine: Callable[[A, V], A], initial: A
) -> immutables.Map[Any, A]: ...
@overload
def group_by_with[V](
    collection: Mapping[Any, V], iteratee: None = None, *, combine: Callable[[V, V], V]
) -> immutables.Map[V, V]: ...
@overload
def group_by_with[K, V, R](
    collection: Mapping[K, V], iteratee: Callable[[V], R], *, combine: Callable[[V, V], V]
) -> immutables.Map[R, V]: ...
@overload
def group_by_with[K, V, R](
    collection: Mapping[K, V], iteratee: Callable[[V, K], R], *, combine: Callable[[V, V], V]
) -> immutables.Map[R, V]: ...
@overload
def group_by_with[K, V, R](
    collection: Mapping[K, V], iteratee: Callable[[V, K, Mapping[K, V]], R], *, combine: Callable[[V, V], V]
) -> immutables.Map[R, V]: ...
@overload
def group_by_with[V](
    collection: Mapping[Any, V], iteratee: Shorthand, *, combine: Callable[[V, V], V]
) -> immutables.Map[Any, V]: ...
@overload
def group_by_with[V, A](
    collection: Elements[V], iteratee: None = None, *, combine: Callable[[A, V], A], initial: A
) -> immutables.Map[V, A]: ...
@overload
def group_by_with[V, R, A](
    collection: Elements[V], iteratee: Callable[[V], R], *, combine: Callable[[A, V], A], initial: A
) -> immutables.Map[R, A]: ...
@overload
def group_by_with[V, R, A](
    collection: Elements[V], iteratee: Callable[[V, int], R], *, combine: Callable[[A, V], A], initial: A
) -> immutables.Map[R, A]: ...
@overload
def group_by_with[V, R, A](
    collection: Elements[V],
    iteratee: Callable[[V, int, Iterable[V]], R],
    *,
    combine: Callable[[A, V], A],
    initial: A,
) -> immutables.Map[R, A]: ...
@overload
def group_by_with[V, A](
    collection: Elements[V], iteratee: Shorthand, *, combine: Callable[[A, V], A], initial: A
) -> immutables.Map[Any, A]: ...
@overload
def group_by_with[V](
    collection: Elements[V], iteratee: None = None, *, combine: Callable[[V, V], V]
) -> immutables.Map[V, V]: ...
@overload
def group_by_with[V, R](
    collection: Elements[V], iteratee: Callable[[V], R], *, combine: Callable[[V, V], V]
) -> immutables.Map[R, V]: ...
@overload
def group_by_with[V, R](
    collection: Elements[V], iteratee: Callable[[V, int], R], *, combine: Callable[[V, V], V]
) -> immutables.Map[R, V]: ...
@overload
def group_by_with[V, R](
    collection: Elements[V], iteratee: Callable[[V, int, Iterable[V]], R], *, combine: Callable[[V, V], V]
) -> immutables.Map[R, V]: ...
@overload
def group_by_with[V](
    collection: Elements[V], iteratee: Shorthand, *, combine: Callable[[V, V], V]
) -> immutables.Map[Any, V]: ...
def group_by_with(
    collection: object,
    iteratee: object = None,
    *,
    combine: Callable[[Any, Any], Any],
    initial: object = NO_DEFAULT,
) -> immutables.Map[Any, Any]:
    """Group a collection's values by key and fold each group into one value.

    Each value's key is `iteratee`'s result for it. A key's first value opens its
    group; each later value with the same key is folded in with
    `acc = combine(acc, value)`, in the collection's order. The result maps each key
    to its final `acc`. pydash has no such function: it is the engine of
    [`group_by`][triefocals.group_by] and [`key_by`][triefocals.key_by].

    How a group starts:

    - With `initial`, every group starts from it: the first value gives
      `combine(initial, value)`. The same `initial` object is shared by all the groups,
      so `combine` must return a new value rather than change `acc` in place.
    - Without it, a key's first value is its `acc` as it is, and `combine` runs from
      the second value on. A key seen once never reaches `combine`.

    On a mapping the values are grouped, as in [`group_by`][triefocals.group_by]. The
    collection is not changed. The keys of the returned `Map` come back in an
    unspecified order: a `Map` iterates in hash order, not in insertion order.

    Args:
        collection: A mapping, a sequence, or any iterable.
        iteratee: Gives each value's key. Called as `iteratee(value)`,
            `iteratee(value, key)` or `iteratee(value, key, collection)` by the number
            of parameters it takes; for a sequence, `key` is the index. Or a pydash
            shorthand: a property name, a `[path, value]` pair, or a dict to match.
            `None`, the default, uses the value itself.
        combine: Called as `combine(acc, value)`; its result is the group's new `acc`.
        initial: The `acc` every group starts from. Leave it out to start each group
            from its first value.

    Returns:
        A new `Map` from each key to its group's `acc`.

    Raises:
        TypeError: A key is not hashable.

    Example:
        ```python
        from immutables import Map

        from triefocals import group_by_with

        orders = [
            Map(city="Paris", qty=3),
            Map(city="Lyon", qty=2),
            Map(city="Paris", qty=4),
        ]
        assert group_by_with(orders, "city", combine=lambda n, o: n + o["qty"], initial=0) == Map(
            Paris=7, Lyon=2
        )

        prices = Map(apple=3, pear=5, plum=2)
        cheapest = group_by_with(prices, lambda p: p >= 3, combine=min)
        assert cheapest == Map({True: 3, False: 2})
        ```
    """
    if initial is NO_DEFAULT:
        return _to_map(_group(collection, iteratee, lambda v: v, combine))
    return _to_map(_group(collection, iteratee, lambda v: combine(initial, v), combine))


# ---- group_by


@overload
def group_by[V](collection: Mapping[Any, V], iteratee: None = None) -> immutables.Map[V, list[V]]: ...
@overload
def group_by[K, V, R](collection: Mapping[K, V], iteratee: Callable[[V], R]) -> immutables.Map[R, list[V]]: ...
@overload
def group_by[K, V, R](
    collection: Mapping[K, V], iteratee: Callable[[V, K], R]
) -> immutables.Map[R, list[V]]: ...
@overload
def group_by[K, V, R](
    collection: Mapping[K, V], iteratee: Callable[[V, K, Mapping[K, V]], R]
) -> immutables.Map[R, list[V]]: ...
@overload
def group_by[V](collection: Mapping[Any, V], iteratee: Shorthand) -> immutables.Map[Any, list[V]]: ...
@overload
def group_by[V](collection: Elements[V], iteratee: None = None) -> immutables.Map[V, list[V]]: ...
@overload
def group_by[V, R](collection: Elements[V], iteratee: Callable[[V], R]) -> immutables.Map[R, list[V]]: ...
@overload
def group_by[V, R](collection: Elements[V], iteratee: Callable[[V, int], R]) -> immutables.Map[R, list[V]]: ...
@overload
def group_by[V, R](
    collection: Elements[V], iteratee: Callable[[V, int, Iterable[V]], R]
) -> immutables.Map[R, list[V]]: ...
@overload
def group_by[V](collection: Elements[V], iteratee: Shorthand) -> immutables.Map[Any, list[V]]: ...
def group_by(collection: object, iteratee: object = None) -> immutables.Map[Any, list[Any]]:
    """Group a collection's values in lists, by key.

    Each value's key is `iteratee`'s result for it. Within a list, the values keep the
    collection's order. The keys of the returned `Map` come back in an unspecified
    order (hash order).

    On a mapping the values are grouped, as lodash does. pydash's `group_by` groups a
    `dict`'s *keys* instead, because it iterates the mapping directly; on a sequence the
    two agree.

    Args:
        collection: A mapping, a sequence, or any iterable.
        iteratee: Gives each value's key, as in
            [`group_by_with`][triefocals.group_by_with]. `None`, the default, uses the
            value itself.

    Returns:
        A new `Map` from each key to the `list` of values with that key.

    Raises:
        TypeError: A key is not hashable.

    Example:
        ```python
        import math

        from immutables import Map

        from triefocals import group_by

        assert group_by([4.2, 6.1, 6.4], math.floor) == Map({4: [4.2], 6: [6.1, 6.4]})
        assert group_by(Map(a=1, b=2, c=1)) == Map({1: [1, 1], 2: [2]})
        ```
    """
    return _to_map(_group(collection, iteratee, lambda v: [v], _append))


# ---- count_by


@overload
def count_by[V](collection: Mapping[Any, V], iteratee: None = None) -> immutables.Map[V, int]: ...
@overload
def count_by[K, V, R](collection: Mapping[K, V], iteratee: Callable[[V], R]) -> immutables.Map[R, int]: ...
@overload
def count_by[K, V, R](collection: Mapping[K, V], iteratee: Callable[[V, K], R]) -> immutables.Map[R, int]: ...
@overload
def count_by[K, V, R](
    collection: Mapping[K, V], iteratee: Callable[[V, K, Mapping[K, V]], R]
) -> immutables.Map[R, int]: ...
@overload
def count_by(collection: Mapping[Any, Any], iteratee: Shorthand) -> immutables.Map[Any, int]: ...
@overload
def count_by[V](collection: Elements[V], iteratee: None = None) -> immutables.Map[V, int]: ...
@overload
def count_by[V, R](collection: Elements[V], iteratee: Callable[[V], R]) -> immutables.Map[R, int]: ...
@overload
def count_by[V, R](collection: Elements[V], iteratee: Callable[[V, int], R]) -> immutables.Map[R, int]: ...
@overload
def count_by[V, R](
    collection: Elements[V], iteratee: Callable[[V, int, Iterable[V]], R]
) -> immutables.Map[R, int]: ...
@overload
def count_by(collection: Elements[Any], iteratee: Shorthand) -> immutables.Map[Any, int]: ...
def count_by(collection: object, iteratee: object = None) -> immutables.Map[Any, int]:
    """Count a collection's values by key.

    `pydash.count_by`, returning a `Map`. The keys come back in an unspecified order
    (hash order).

    Args:
        collection: A mapping, a sequence, or any iterable. On a mapping the values are
            counted.
        iteratee: Gives each value's key, as in
            [`group_by_with`][triefocals.group_by_with]. `None`, the default, uses the
            value itself.

    Returns:
        A new `Map` from each key to the number of values with that key.

    Raises:
        TypeError: A key is not hashable.

    Example:
        ```python
        from immutables import Map

        from triefocals import count_by

        assert count_by(["a", "A", "B", "b", "c"], str.lower) == Map(a=2, b=2, c=1)
        assert count_by(Map(x=1, y=1, z=3)) == Map({1: 2, 3: 1})
        ```
    """
    counts: dict[Any, int] = pydash.count_by(cast("Any", collection), cast("Any", iteratee))
    return _to_map(counts)


# ---- key_by


@overload
def key_by[V](collection: Mapping[Any, V], iteratee: None = None) -> immutables.Map[V, V]: ...
@overload
def key_by[K, V, R](collection: Mapping[K, V], iteratee: Callable[[V], R]) -> immutables.Map[R, V]: ...
@overload
def key_by[K, V, R](collection: Mapping[K, V], iteratee: Callable[[V, K], R]) -> immutables.Map[R, V]: ...
@overload
def key_by[K, V, R](
    collection: Mapping[K, V], iteratee: Callable[[V, K, Mapping[K, V]], R]
) -> immutables.Map[R, V]: ...
@overload
def key_by[V](collection: Mapping[Any, V], iteratee: Shorthand) -> immutables.Map[Any, V]: ...
@overload
def key_by[V](collection: Elements[V], iteratee: None = None) -> immutables.Map[V, V]: ...
@overload
def key_by[V, R](collection: Elements[V], iteratee: Callable[[V], R]) -> immutables.Map[R, V]: ...
@overload
def key_by[V, R](collection: Elements[V], iteratee: Callable[[V, int], R]) -> immutables.Map[R, V]: ...
@overload
def key_by[V, R](
    collection: Elements[V], iteratee: Callable[[V, int, Iterable[V]], R]
) -> immutables.Map[R, V]: ...
@overload
def key_by[V](collection: Elements[V], iteratee: Shorthand) -> immutables.Map[Any, V]: ...
def key_by(collection: object, iteratee: object = None) -> immutables.Map[Any, Any]:
    """Index a collection's values by key, one value per key.

    Each value's key is `iteratee`'s result for it. Two values with the same key raise
    `ValueError`, where pydash silently keeps the last one: to keep every value, use
    [`group_by`][triefocals.group_by]. On a mapping the values are indexed, as lodash
    does (pydash indexes a `dict`'s keys). The keys of the returned `Map` come back in an
    unspecified order (hash order).

    Args:
        collection: A mapping, a sequence, or any iterable.
        iteratee: Gives each value's key, as in
            [`group_by_with`][triefocals.group_by_with]. `None`, the default, uses the
            value itself.

    Returns:
        A new `Map` from each key to its value.

    Raises:
        ValueError: Two values have the same key. The message names every such key.
        TypeError: A key is not hashable.

    Example:
        ```python
        import pytest
        from immutables import Map

        from triefocals import key_by

        users = [Map(id=7, name="ana"), Map(id=9, name="bo")]
        assert key_by(users, "id") == Map({7: users[0], 9: users[1]})

        with pytest.raises(ValueError, match="duplicate keys 7"):
            key_by([*users, Map(id=7, name="cy")], "id")
        ```
    """
    groups = _group(collection, iteratee, lambda v: [v], _append)
    _refuse_duplicates("key_by", "keys", groups, "group_by keeps them all")
    return _to_map({k: vs[0] for k, vs in groups.items()})


# ---- partition


@overload
def partition[V](collection: Mapping[Any, V], predicate: None = None) -> tuple[list[V], list[V]]: ...
@overload
def partition[K, V](
    collection: Mapping[K, V], predicate: Callable[[V], object]
) -> tuple[list[V], list[V]]: ...
@overload
def partition[K, V](
    collection: Mapping[K, V], predicate: Callable[[V, K], object]
) -> tuple[list[V], list[V]]: ...
@overload
def partition[K, V](
    collection: Mapping[K, V], predicate: Callable[[V, K, Mapping[K, V]], object]
) -> tuple[list[V], list[V]]: ...
@overload
def partition[V](collection: Mapping[Any, V], predicate: Shorthand) -> tuple[list[V], list[V]]: ...
@overload
def partition[V](collection: Elements[V], predicate: None = None) -> tuple[list[V], list[V]]: ...
@overload
def partition[V](collection: Elements[V], predicate: Callable[[V], object]) -> tuple[list[V], list[V]]: ...
@overload
def partition[V](
    collection: Elements[V], predicate: Callable[[V, int], object]
) -> tuple[list[V], list[V]]: ...
@overload
def partition[V](
    collection: Elements[V], predicate: Callable[[V, int, Iterable[V]], object]
) -> tuple[list[V], list[V]]: ...
@overload
def partition[V](collection: Elements[V], predicate: Shorthand) -> tuple[list[V], list[V]]: ...
def partition(collection: object, predicate: object = None) -> tuple[list[Any], list[Any]]:
    """Split a collection's values in two: those a predicate accepts, and the rest.

    `pydash.partition`, except that the result is a tuple, `(accepted, rejected)`, where
    pydash returns a list of the same two lists. Both lists keep the collection's order.

    Args:
        collection: A mapping, a sequence, or any iterable. On a mapping the values are
            split.
        predicate: Called as `predicate(value)`, `predicate(value, key)` or
            `predicate(value, key, collection)` by the number of parameters it takes, or
            a pydash shorthand, as in [`group_by_with`][triefocals.group_by_with]. A
            value is accepted when the result is truthy. `None`, the default, tests the
            value itself.

    Returns:
        A new pair of lists, `(accepted, rejected)`.

    Example:
        ```python
        from immutables import Map

        from triefocals import partition

        big, small = partition([1, 2, 3, 4], lambda x: x >= 3)
        assert (big, small) == ([3, 4], [1, 2])

        active, idle = partition([Map(n="ana", on=True), Map(n="bo", on=False)], "on")
        assert [u["n"] for u in active] == ["ana"]
        ```
    """
    trues, falses = pydash.partition(cast("Any", collection), cast("Any", predicate))
    return trues, falses


# ---- invert


@overload
def invert[K, V](obj: Mapping[K, V]) -> immutables.Map[V, K]: ...
@overload
def invert[V](obj: Elements[V]) -> immutables.Map[V, int]: ...
def invert(obj: object) -> immutables.Map[Any, Any]:
    """Swap the keys and the values: each value becomes a key, mapped to its old key.

    `pydash.invert`, returning a `Map`, with one difference: two keys with the same
    value raise `ValueError`, where pydash silently keeps the last one (lodash's
    `invertBy`, pydash's `invert_by`, keeps them all). On a sequence the old keys are the
    indexes. The keys of the returned `Map` come back in an unspecified order (hash
    order).

    Args:
        obj: A mapping, a sequence, or any iterable. Its values must be hashable.

    Returns:
        A new `Map` from each value to its key.

    Raises:
        ValueError: Two keys have the same value. The message names every such value.
        TypeError: A value is not hashable.

    Example:
        ```python
        from immutables import Map

        from triefocals import invert

        assert invert(Map(a=1, b=2)) == Map({1: "a", 2: "b"})
        assert invert(["x", "y"]) == Map(x=0, y=1)
        ```
    """
    groups: dict[Hashable, list[Any]] = {}
    for key, value in _iterator(obj):
        groups.setdefault(value, []).append(key)
    _refuse_duplicates("invert", "values", groups, "make the values unique first")
    return _to_map({v: ks[0] for v, ks in groups.items()})


# ---- invert_by


@overload
def invert_by[K, V](obj: Mapping[K, V], iteratee: None = None) -> immutables.Map[V, list[K]]: ...
@overload
def invert_by[K, V, R](obj: Mapping[K, V], iteratee: Callable[[V], R]) -> immutables.Map[R, list[K]]: ...
@overload
def invert_by[K](obj: Mapping[K, Any], iteratee: Shorthand) -> immutables.Map[Any, list[K]]: ...
@overload
def invert_by[V](obj: Elements[V], iteratee: None = None) -> immutables.Map[V, list[int]]: ...
@overload
def invert_by[V, R](obj: Elements[V], iteratee: Callable[[V], R]) -> immutables.Map[R, list[int]]: ...
@overload
def invert_by(obj: Elements[Any], iteratee: Shorthand) -> immutables.Map[Any, list[int]]: ...
def invert_by(obj: object, iteratee: object = None) -> immutables.Map[Any, list[Any]]:
    """Swap the keys and the values, keeping every key: each value's key maps to a list.

    `pydash.invert_by`, returning a `Map`. Each new key is `iteratee`'s result for a
    value, mapped to the `list` of old keys whose values gave it, in the collection's
    order. Where [`invert`][triefocals.invert] refuses two keys with the same value,
    `invert_by` keeps them both. On a sequence the old keys are the indexes. The keys of
    the returned `Map` come back in an unspecified order (hash order).

    Args:
        obj: A mapping, a sequence, or any iterable.
        iteratee: Gives each new key from a value. Called as `iteratee(value)` only, as
            pydash does: unlike [`group_by`][triefocals.group_by], it never gets the key.
            Or a pydash shorthand: a property name, a `[path, value]` pair, or a dict to
            match. `None`, the default, uses the value itself.

    Returns:
        A new `Map` from each new key to the `list` of old keys behind it.

    Raises:
        TypeError: A new key is not hashable.

    Example:
        ```python
        from immutables import Map

        from triefocals import invert_by

        assert invert_by(["x", "y", "x"], str.upper) == Map(X=[0, 2], Y=[1])

        by_parity = invert_by(Map(a=1, b=2, c=3), lambda v: v % 2)
        assert sorted(by_parity[1]) == ["a", "c"]  # in the Map's (hash) order
        ```
    """
    groups: dict[Any, list[Any]] = pydash.invert_by(cast("Any", obj), cast("Any", iteratee))
    return _to_map(groups)


# ---- map_keys


@overload
def map_keys[K, V](obj: Mapping[K, V], iteratee: None = None) -> immutables.Map[V, V]: ...
@overload
def map_keys[K, V, R](obj: Mapping[K, V], iteratee: Callable[[V], R]) -> immutables.Map[R, V]: ...
@overload
def map_keys[K, V, R](obj: Mapping[K, V], iteratee: Callable[[V, K], R]) -> immutables.Map[R, V]: ...
@overload
def map_keys[K, V, R](
    obj: Mapping[K, V], iteratee: Callable[[V, K, Mapping[K, V]], R]
) -> immutables.Map[R, V]: ...
@overload
def map_keys[V](obj: Mapping[Any, V], iteratee: Shorthand) -> immutables.Map[Any, V]: ...
@overload
def map_keys[V](obj: Elements[V], iteratee: None = None) -> immutables.Map[V, V]: ...
@overload
def map_keys[V, R](obj: Elements[V], iteratee: Callable[[V], R]) -> immutables.Map[R, V]: ...
@overload
def map_keys[V, R](obj: Elements[V], iteratee: Callable[[V, int], R]) -> immutables.Map[R, V]: ...
@overload
def map_keys[V, R](obj: Elements[V], iteratee: Callable[[V, int, Iterable[V]], R]) -> immutables.Map[R, V]: ...
@overload
def map_keys[V](obj: Elements[V], iteratee: Shorthand) -> immutables.Map[Any, V]: ...
def map_keys(obj: object, iteratee: object = None) -> immutables.Map[Any, Any]:
    """Give each value a new key: the same values, under the keys `iteratee` makes.

    `pydash.map_keys`, returning a `Map`. Two values whose new keys are equal keep only
    one of them, the later in the collection's order, as pydash does: unlike
    [`key_by`][triefocals.key_by], `map_keys` does not refuse them. On a `Map` the
    "later" one depends on its hash order. On a sequence the old keys are the indexes.

    Args:
        obj: A mapping, a sequence, or any iterable.
        iteratee: Gives each value's new key, as in
            [`group_by_with`][triefocals.group_by_with]: `iteratee(value)`,
            `iteratee(value, key)` or `iteratee(value, key, obj)`, or a pydash
            shorthand. `None`, the default, uses the value itself.

    Returns:
        A new `Map` from each new key to its value.

    Raises:
        TypeError: A new key is not hashable.

    Example:
        ```python
        from immutables import Map

        from triefocals import map_keys

        assert map_keys(Map(a=1, b=2), lambda v, k: k * 2) == Map(aa=1, bb=2)
        assert map_keys(["x", "y"], lambda v, i: i + 10) == Map({10: "x", 11: "y"})
        ```
    """
    result: dict[Any, Any] = pydash.map_keys(cast("Any", obj), cast("Any", iteratee))
    return _to_map(result)


# ---- map_values


@overload
def map_values[K, V](obj: Mapping[K, V], iteratee: None = None) -> immutables.Map[K, V]: ...
@overload
def map_values[K, V, R](obj: Mapping[K, V], iteratee: Callable[[V], R]) -> immutables.Map[K, R]: ...
@overload
def map_values[K, V, R](obj: Mapping[K, V], iteratee: Callable[[V, K], R]) -> immutables.Map[K, R]: ...
@overload
def map_values[K, V, R](
    obj: Mapping[K, V], iteratee: Callable[[V, K, Mapping[K, V]], R]
) -> immutables.Map[K, R]: ...
@overload
def map_values[K](obj: Mapping[K, Any], iteratee: Shorthand) -> immutables.Map[K, Any]: ...
@overload
def map_values[V](obj: Elements[V], iteratee: None = None) -> immutables.Map[int, V]: ...
@overload
def map_values[V, R](obj: Elements[V], iteratee: Callable[[V], R]) -> immutables.Map[int, R]: ...
@overload
def map_values[V, R](obj: Elements[V], iteratee: Callable[[V, int], R]) -> immutables.Map[int, R]: ...
@overload
def map_values[V, R](
    obj: Elements[V], iteratee: Callable[[V, int, Iterable[V]], R]
) -> immutables.Map[int, R]: ...
@overload
def map_values(obj: Elements[Any], iteratee: Shorthand) -> immutables.Map[int, Any]: ...
def map_values(obj: object, iteratee: object = None) -> immutables.Map[Any, Any]:
    """Replace each value with `iteratee`'s result for it, under the same key.

    `pydash.map_values`, returning a `Map`. On a sequence the keys are the indexes, so
    the result is a `Map` from each index to its new value.

    Args:
        obj: A mapping, a sequence, or any iterable.
        iteratee: Gives each new value, as in
            [`group_by_with`][triefocals.group_by_with]: `iteratee(value)`,
            `iteratee(value, key)` or `iteratee(value, key, obj)`, or a pydash
            shorthand (a property name gives that property of each value). `None`, the
            default, keeps each value as it is.

    Returns:
        A new `Map` from each key to its new value.

    Example:
        ```python
        from immutables import Map

        from triefocals import map_values

        assert map_values(Map(a=1, b=2), lambda v: v * 3) == Map(a=3, b=6)
        users = Map(fred=Map(age=40), pebbles=Map(age=1))
        assert map_values(users, "age") == Map(fred=40, pebbles=1)
        ```
    """
    result: dict[Any, Any] = pydash.map_values(cast("Any", obj), cast("Any", iteratee))
    return _to_map(result)


# ---- uniq_by


def uniq_by[V](collection: Iterable[V], iteratee: Callable[[V], object] | Shorthand | None = None) -> list[V]:
    """Drop the values whose `iteratee` result an earlier value already gave.

    `pydash.uniq_by`. The first value for each result is kept, and the kept values stay
    in the collection's order. Results are compared with `==`; they need not be
    hashable.

    On a mapping it works on the *keys*, as pydash does, since it iterates the
    collection directly: `uniq_by(m, f)` keeps the first key for each `f(key)`, in the
    mapping's order (hash order for a `Map`). Pass `m.values()` to work on the values.

    Args:
        collection: A sequence or any iterable; a mapping gives its keys.
        iteratee: Called as `iteratee(value)`, or a pydash shorthand: a property name,
            a `[path, value]` pair, or a dict to match. `None`, the default, compares
            the values themselves.

    Returns:
        A new `list` of the kept values.

    Example:
        ```python
        from immutables import Map

        from triefocals import uniq_by

        assert uniq_by(["A", "b", "C", "a", "B"], str.lower) == ["A", "b", "C"]
        rows = [Map(x=1, y=1), Map(x=2, y=1), Map(x=1, y=2)]
        assert uniq_by(rows, "x") == rows[:2]
        ```
    """
    return pydash.uniq_by(collection, cast("Any", iteratee))


# ---- min_by / max_by


@overload
def min_by[C: SupportsRichComparison](collection: Mapping[Any, C], iteratee: None = None) -> C: ...
@overload
def min_by[C: SupportsRichComparison, D](
    collection: Mapping[Any, C], iteratee: None = None, *, default: D
) -> C | D: ...
@overload
def min_by[V](collection: Mapping[Any, V], iteratee: Callable[[V], "SupportsRichComparison"]) -> V: ...
@overload
def min_by[V, D](
    collection: Mapping[Any, V], iteratee: Callable[[V], "SupportsRichComparison"], *, default: D
) -> V | D: ...
@overload
def min_by[V](collection: Mapping[Any, V], iteratee: Shorthand) -> V: ...
@overload
def min_by[V, D](collection: Mapping[Any, V], iteratee: Shorthand, *, default: D) -> V | D: ...
@overload
def min_by[C: SupportsRichComparison](collection: Elements[C], iteratee: None = None) -> C: ...
@overload
def min_by[C: SupportsRichComparison, D](
    collection: Elements[C], iteratee: None = None, *, default: D
) -> C | D: ...
@overload
def min_by[V](collection: Elements[V], iteratee: Callable[[V], "SupportsRichComparison"]) -> V: ...
@overload
def min_by[V, D](
    collection: Elements[V], iteratee: Callable[[V], "SupportsRichComparison"], *, default: D
) -> V | D: ...
@overload
def min_by[V](collection: Elements[V], iteratee: Shorthand) -> V: ...
@overload
def min_by[V, D](collection: Elements[V], iteratee: Shorthand, *, default: D) -> V | D: ...
def min_by(collection: object, iteratee: object = None, *, default: object = NO_DEFAULT) -> Any:
    """The value with the smallest `iteratee` result.

    `pydash.min_by`: Python's `min` with `key=iteratee`. On a tie, the first such value
    in the collection's order wins. On a mapping the values are compared, as pydash
    does for a `dict`. (pydash 8.1 tests for `dict`, not `Mapping`, and would compare a
    `Map`'s keys; triefocals passes any mapping's values.)

    Args:
        collection: A mapping, a sequence, or any iterable.
        iteratee: Gives the value to compare. Called as `iteratee(value)` only, or a
            pydash shorthand: a property name, a `[path, value]` pair, or a dict to
            match. `None`, the default, compares the values themselves.
        default: Returned when the collection is empty. Leave it out to raise
            `ValueError` instead.

    Returns:
        The value with the smallest result, or `default`.

    Raises:
        ValueError: The collection is empty and there is no `default`.

    Example:
        ```python
        from immutables import Map

        from triefocals import min_by

        assert min_by(["anaconda", "bison", "cat"], len) == "cat"
        assert min_by(Map(a=3, b=1)) == 1
        assert min_by([], default=None) is None
        ```
    """
    values = collection.values() if isinstance(collection, Mapping) else collection
    if default is NO_DEFAULT:
        return pydash.min_by(cast("Any", values), cast("Any", iteratee))
    return pydash.min_by(cast("Any", values), cast("Any", iteratee), default)


@overload
def max_by[C: SupportsRichComparison](collection: Mapping[Any, C], iteratee: None = None) -> C: ...
@overload
def max_by[C: SupportsRichComparison, D](
    collection: Mapping[Any, C], iteratee: None = None, *, default: D
) -> C | D: ...
@overload
def max_by[V](collection: Mapping[Any, V], iteratee: Callable[[V], "SupportsRichComparison"]) -> V: ...
@overload
def max_by[V, D](
    collection: Mapping[Any, V], iteratee: Callable[[V], "SupportsRichComparison"], *, default: D
) -> V | D: ...
@overload
def max_by[V](collection: Mapping[Any, V], iteratee: Shorthand) -> V: ...
@overload
def max_by[V, D](collection: Mapping[Any, V], iteratee: Shorthand, *, default: D) -> V | D: ...
@overload
def max_by[C: SupportsRichComparison](collection: Elements[C], iteratee: None = None) -> C: ...
@overload
def max_by[C: SupportsRichComparison, D](
    collection: Elements[C], iteratee: None = None, *, default: D
) -> C | D: ...
@overload
def max_by[V](collection: Elements[V], iteratee: Callable[[V], "SupportsRichComparison"]) -> V: ...
@overload
def max_by[V, D](
    collection: Elements[V], iteratee: Callable[[V], "SupportsRichComparison"], *, default: D
) -> V | D: ...
@overload
def max_by[V](collection: Elements[V], iteratee: Shorthand) -> V: ...
@overload
def max_by[V, D](collection: Elements[V], iteratee: Shorthand, *, default: D) -> V | D: ...
def max_by(collection: object, iteratee: object = None, *, default: object = NO_DEFAULT) -> Any:
    """The value with the largest `iteratee` result.

    `pydash.max_by`: Python's `max` with `key=iteratee`. On a tie, the first such value
    in the collection's order wins. On a mapping the values are compared, as pydash
    does for a `dict`. (pydash 8.1 tests for `dict`, not `Mapping`, and would compare a
    `Map`'s keys; triefocals passes any mapping's values.)

    Args:
        collection: A mapping, a sequence, or any iterable.
        iteratee: Gives the value to compare. Called as `iteratee(value)` only, or a
            pydash shorthand: a property name, a `[path, value]` pair, or a dict to
            match. `None`, the default, compares the values themselves.
        default: Returned when the collection is empty. Leave it out to raise
            `ValueError` instead.

    Returns:
        The value with the largest result, or `default`.

    Raises:
        ValueError: The collection is empty and there is no `default`.

    Example:
        ```python
        from immutables import Map

        from triefocals import max_by

        users = [Map(name="barney", age=36), Map(name="fred", age=40)]
        assert max_by(users, "age") == users[1]
        assert max_by(Map(a=3, b=1)) == 3
        assert max_by([], default=-1) == -1
        ```
    """
    values = collection.values() if isinstance(collection, Mapping) else collection
    if default is NO_DEFAULT:
        return pydash.max_by(cast("Any", values), cast("Any", iteratee))
    return pydash.max_by(cast("Any", values), cast("Any", iteratee), default)


# ---- pick


def _flatten_keys(keys: tuple[object, ...]) -> list[Any]:
    """Splice each ``list`` argument into the others, one level, as pydash flattens
    ``pick(obj, ["a", "b"])``. A ``list`` cannot be a ``Map`` key, so this is never
    ambiguous; a ``tuple`` stays one key."""
    return [k for key in keys for k in (key if isinstance(key, list) else [key])]


@overload
def pick[K, V](obj: Mapping[K, V], *keys: K | list[K]) -> immutables.Map[K, V]: ...
@overload
def pick[V](obj: Elements[V], *keys: int | list[int]) -> immutables.Map[int, V]: ...
def pick(obj: object, *keys: object) -> immutables.Map[Any, Any]:
    """Keep only the given keys: a new `Map` of those keys and their values.

    `pydash.pick`, returning a `Map`, with one difference: the arguments are *keys*, not
    paths. pydash reads `"a.b"` as the path `a` then `b` and builds a nested result;
    triefocals refuses any string key with a `.` or a `[` in it, even when the mapping
    holds that literal key, since the two readings would silently differ. To pick such
    a key, use [`pick_by`][triefocals.pick_by]: `pick_by(m, lambda v, k: k in {"a.b"})`.

    A key that is not there is skipped. A `list` argument is spread into its keys, as
    pydash does: `pick(m, ["a", "b"])` is `pick(m, "a", "b")`. On a sequence the keys
    are the indexes.

    Args:
        obj: A mapping, a sequence, or any iterable.
        *keys: The keys to keep, or lists of them.

    Returns:
        A new `Map` of the kept keys and their values.

    Raises:
        ValueError: A key is a string with a `.` or a `[` in it. The message names every
            such key.

    Example:
        ```python
        import pytest
        from immutables import Map

        from triefocals import pick

        assert pick(Map(a=1, b=2, c=3), "a", "c", "z") == Map(a=1, c=3)
        assert pick(["x", "y", "z"], 0, 2) == Map({0: "x", 2: "z"})

        with pytest.raises(ValueError, match="'a.b'"):
            pick(Map(a=Map(b=1)), "a.b")
        ```
    """
    wanted = _flatten_keys(keys)
    paths = [k for k in wanted if isinstance(k, str) and ("." in k or "[" in k)]
    if paths:
        raise ValueError(
            f"pick: {', '.join(map(repr, paths))} would be read as a path by pydash; "
            "triefocals' pick takes keys only (for such a literal key, use "
            "pick_by(obj, lambda v, k: k in {...}))"
        )
    source: Mapping[Any, Any] = obj if isinstance(obj, Mapping) else dict(_iterator(obj))
    return _to_map({k: source[k] for k in wanted if k in source})


# ---- pick_by


@overload
def pick_by[K, V](obj: Mapping[K, V], iteratee: None = None) -> immutables.Map[K, V]: ...
@overload
def pick_by[K, V](obj: Mapping[K, V], iteratee: Callable[[V], object]) -> immutables.Map[K, V]: ...
@overload
def pick_by[K, V](obj: Mapping[K, V], iteratee: Callable[[V, K], object]) -> immutables.Map[K, V]: ...
@overload
def pick_by[K, V](
    obj: Mapping[K, V], iteratee: Callable[[V, K, Mapping[K, V]], object]
) -> immutables.Map[K, V]: ...
@overload
def pick_by[V](obj: Elements[V], iteratee: None = None) -> immutables.Map[int, V]: ...
@overload
def pick_by[V](obj: Elements[V], iteratee: Callable[[V], object]) -> immutables.Map[int, V]: ...
@overload
def pick_by[V](obj: Elements[V], iteratee: Callable[[V, int], object]) -> immutables.Map[int, V]: ...
@overload
def pick_by[V](
    obj: Elements[V], iteratee: Callable[[V, int, Iterable[V]], object]
) -> immutables.Map[int, V]: ...
def pick_by(obj: object, iteratee: object = None) -> immutables.Map[Any, Any]:
    """Keep the keys whose values a predicate accepts.

    `pydash.pick_by`, returning a `Map`. The predicate is called as `iteratee(value)`,
    `iteratee(value, key)` or `iteratee(value, key, obj)`, by the number of parameters
    it takes. On a sequence the keys are the indexes.

    The keys are always literal keys, so a key like `"a.b"` is picked as it is (pydash
    8.1 reads it as a path and returns `{"a": {"b": None}}`). For the same reason the
    iteratee must be a callable or `None`: pydash also takes a list of deep paths there,
    which triefocals refuses, as in [`pick`][triefocals.pick].

    Args:
        obj: A mapping, a sequence, or any iterable.
        iteratee: A key is kept when its result is truthy. `None`, the default, keeps
            the truthy values.

    Returns:
        A new `Map` of the kept keys and their values.

    Raises:
        TypeError: `iteratee` is neither callable nor `None`.

    Example:
        ```python
        from immutables import Map

        from triefocals import pick_by

        assert pick_by(Map(a=1, b="2", c=3), lambda v: isinstance(v, int)) == Map(a=1, c=3)
        assert pick_by(Map({"a.b": 1, "c": 2}), lambda v, k: k == "a.b") == Map({"a.b": 1})
        ```
    """
    if iteratee is not None and not callable(iteratee):
        raise TypeError(
            f"pick_by: iteratee must be a callable or None, not {type(iteratee).__name__}; "
            "pydash's list of paths is not supported (to keep given keys, use pick)"
        )
    return _to_map({key: value for keep, value, key, _ in _iteriteratee(obj, iteratee) if keep})


# ---- from_pairs / to_pairs


@overload
def from_pairs[K, V](pairs: Iterable[tuple[K, V]]) -> immutables.Map[K, V]: ...
@overload
def from_pairs[T](pairs: Iterable[list[T]]) -> immutables.Map[T, T]: ...
def from_pairs(pairs: Iterable[Any]) -> immutables.Map[Any, Any]:
    """A `Map` from a collection of `(key, value)` pairs.

    `pydash.from_pairs`, returning a `Map`. A pair may be a tuple or a two-element list.
    On a repeated key the last pair wins, as in `dict(pairs)`.

    Args:
        pairs: The `(key, value)` pairs.

    Returns:
        A new `Map` from each key to its value.

    Raises:
        TypeError: A key is not hashable.

    Example:
        ```python
        from immutables import Map

        from triefocals import from_pairs

        assert from_pairs([("a", 1), ("b", 2)]) == Map(a=1, b=2)
        assert from_pairs([["a", 1], ["b", 2]]) == Map(a=1, b=2)
        ```
    """
    result: dict[Any, Any] = pydash.from_pairs(pairs)
    return _to_map(result)


@overload
def to_pairs[K, V](obj: Mapping[K, V]) -> list[tuple[K, V]]: ...
@overload
def to_pairs[V](obj: Elements[V]) -> list[tuple[int, V]]: ...
def to_pairs(obj: object) -> list[tuple[Any, Any]]:
    """The `(key, value)` pairs of a collection, in a list.

    `pydash.to_pairs`. On a sequence the keys are the indexes. A `Map`'s pairs come in
    its iteration order (hash order). [`from_pairs`][triefocals.from_pairs] turns them
    back into a `Map`.

    Args:
        obj: A mapping, a sequence, or any iterable.

    Returns:
        A new `list` of `(key, value)` tuples.

    Example:
        ```python
        from immutables import Map

        from triefocals import to_pairs

        assert to_pairs(["x", "y"]) == [(0, "x"), (1, "y")]
        assert sorted(to_pairs(Map(a=1, b=2))) == [("a", 1), ("b", 2)]
        ```
    """
    pairs: list[tuple[Any, Any]] = pydash.to_pairs(obj)
    return pairs


# ---- zip_object / zip_object_deep


@overload
def zip_object[K, V](keys: Iterable[tuple[K, V]], values: None = None) -> immutables.Map[K, V]: ...
@overload
def zip_object[T](keys: Iterable[list[T]], values: None = None) -> immutables.Map[T, T]: ...
@overload
def zip_object[K, V](keys: Iterable[K], values: Iterable[V]) -> immutables.Map[K, V]: ...
def zip_object(keys: Iterable[Any], values: Iterable[Any] | None = None) -> immutables.Map[Any, Any]:
    """A `Map` from a collection of keys and a collection of values, paired in order.

    `pydash.zip_object`, returning a `Map`. Pairing stops at the shorter of the two, as
    `zip` does. Without `values`, `keys` holds `(key, value)` pairs, as in
    [`from_pairs`][triefocals.from_pairs].

    Args:
        keys: The keys; or, without `values`, the `(key, value)` pairs.
        values: The values, in the order of the keys.

    Returns:
        A new `Map` from each key to its value.

    Raises:
        TypeError: A key is not hashable.

    Example:
        ```python
        from immutables import Map

        from triefocals import zip_object

        assert zip_object(["moe", "larry"], [30, 40]) == Map(moe=30, larry=40)
        assert zip_object([("moe", 30)]) == Map(moe=30)
        ```
    """
    result: dict[Any, Any] = pydash.zip_object(keys, cast("Any", values))
    return _to_map(result)


def zip_object_deep(
    keys: Iterable[PathLike] | Iterable[tuple[PathLike, object]], values: Iterable[object] | None = None
) -> immutables.Map[Any, Any]:
    """A nested `Map` from a collection of paths and a collection of values.

    Like [`zip_object`][triefocals.zip_object], but each key is a raw path, written
    with [`set_`][triefocals.set_]: the paths `"a.b"` and `"a.c"` give
    `Map(a=Map(b=..., c=...))`. Without `values`, `keys` holds `(path, value)` pairs. A
    path with no value left gets `None`, as in pydash; extra values are ignored.

    This is triefocals' own: `pydash.zip_object_deep` builds `dict`s with pydash's
    `set_`. Here every level `set_` creates is a `Map`, and an index in a path makes a
    `tuple`, so `"a.b[0]"` gives `Map(a=Map(b=(value,)))` where pydash gives a `list`.
    The path spellings are the same.

    Args:
        keys: The raw paths; or, without `values`, the `(path, value)` pairs.
        values: The values, in the order of the paths.

    Returns:
        A new `Map`, nested as the paths say.

    Example:
        ```python
        from immutables import Map

        from triefocals import zip_object_deep

        assert zip_object_deep(["a.b.c", "a.b.d"], [1, 2]) == Map(a=Map(b=Map(c=1, d=2)))
        assert zip_object_deep([("a.x", 1), ("y", 2)]) == Map(a=Map(x=1), y=2)
        assert zip_object_deep(["a", "b"], [1]) == Map(a=1, b=None)
        ```
    """
    if values is None:
        pairs = [(path, value) for path, value in cast("Iterable[tuple[PathLike, object]]", keys)]
    else:
        given = list(values)
        paths = cast("Iterable[PathLike]", keys)
        pairs = [(path, given[i] if i < len(given) else None) for i, path in enumerate(paths)]
    result: immutables.Map[Any, Any] = immutables.Map()
    for path, value in pairs:
        result = set_(result, path, value)
    return result


# ---- nest


def nest(collection: Iterable[Any], *properties: object) -> Any:
    """Group a collection's values by several keys at once, one level per key.

    `nest(coll, f, g)` is [`group_by(coll, f)`][triefocals.group_by] with each group's
    list grouped again by `g`, and so on: the result is a `Map` of `Map`s, with lists
    at the bottom. Each property is any `group_by` iteratee, most often a property name.
    A `list` argument is spread into its properties, as pydash does. With no properties
    the collection comes back unchanged.

    On a mapping the values are grouped, as in `group_by`. pydash's `nest` groups a
    mapping's keys at the top level instead, so on a `Map` it gives a `{None: [...]}`
    of keys; on a sequence the two agree, except that every level here is a `Map`.

    Args:
        collection: A mapping, a sequence, or any iterable.
        *properties: The iteratees to group by, outermost first.

    Returns:
        A new nested `Map`, with a `list` of values under each innermost key; or
        `collection` itself when there are no properties. Typed `Any`, as in pydash:
        the depth depends on the number of properties.

    Raises:
        TypeError: A key is not hashable.

    Example:
        ```python
        from immutables import Map

        from triefocals import nest

        red_sq = Map(shape="square", color="red", qty=5)
        blue_sq = Map(shape="square", color="blue", qty=10)
        pink_ci = Map(shape="circle", color="pink", qty=10)
        assert nest([red_sq, blue_sq, pink_ci], "shape", "qty") == Map(
            square=Map({5: [red_sq], 10: [blue_sq]}),
            circle=Map({10: [pink_ci]}),
        )
        ```
    """
    flat = _flatten_keys(properties)
    if not flat:
        return collection
    first, *rest = flat
    groups = _group(collection, first, lambda v: [v], _append)
    return _to_map({k: nest(vs, *rest) for k, vs in groups.items()})


# ---- pluck


def pluck(collection: Iterable[Any], path: PathLike) -> list[Any]:
    """The value at a path in each of a collection's values, in a list.

    `pydash.pluck`. A value with nothing at the path gives `None`. On a mapping the
    values are plucked, in the mapping's order (hash order for a `Map`).

    Args:
        collection: A mapping, a sequence, or any iterable, of nested values.
        path: A raw path, as in [`get`][triefocals.get].

    Returns:
        A new `list`, one entry per value. Typed `list[Any]`, as in pydash: the type at
        a raw path is not known.

    Example:
        ```python
        from immutables import Map

        from triefocals import pluck

        rows = [Map(a=Map(b=1)), Map(a=Map(b=2)), Map()]
        assert pluck(rows, "a.b") == [1, 2, None]
        ```
    """
    return pydash.pluck(collection, path)


# ---- sort_by / order_by


@overload
def sort_by[V](collection: Mapping[Any, V], iteratee: None = None, reverse: bool = False) -> list[V]: ...
@overload
def sort_by[K, V](collection: Mapping[K, V], iteratee: Callable[[V], object], reverse: bool = False) -> list[V]: ...
@overload
def sort_by[K, V](
    collection: Mapping[K, V], iteratee: Callable[[V, K], object], reverse: bool = False
) -> list[V]: ...
@overload
def sort_by[K, V](
    collection: Mapping[K, V], iteratee: Callable[[V, K, Mapping[K, V]], object], reverse: bool = False
) -> list[V]: ...
@overload
def sort_by[V](collection: Mapping[Any, V], iteratee: Shorthand, reverse: bool = False) -> list[V]: ...
@overload
def sort_by[V](collection: Elements[V], iteratee: None = None, reverse: bool = False) -> list[V]: ...
@overload
def sort_by[V](collection: Elements[V], iteratee: Callable[[V], object], reverse: bool = False) -> list[V]: ...
@overload
def sort_by[V](collection: Elements[V], iteratee: Callable[[V, int], object], reverse: bool = False) -> list[V]: ...
@overload
def sort_by[V](
    collection: Elements[V], iteratee: Callable[[V, int, Iterable[V]], object], reverse: bool = False
) -> list[V]: ...
@overload
def sort_by[V](collection: Elements[V], iteratee: Shorthand, reverse: bool = False) -> list[V]: ...
def sort_by(collection: object, iteratee: object = None, reverse: bool = False) -> list[Any]:
    """A collection's values, sorted by `iteratee`'s result for each.

    `pydash.sort_by`: Python's `sorted` with `key=iteratee`. The sort is stable, also
    with `reverse=True`: values with equal results keep the collection's order.

    On a mapping the values are sorted. pydash 8.1 tests for `dict`, not `Mapping`, and
    would sort a `Map`'s keys. The iteratee may also take the key, as in
    [`group_by`][triefocals.group_by], where pydash passes the value only.

    Args:
        collection: A mapping, a sequence, or any iterable.
        iteratee: Gives the value to sort by. Called as `iteratee(value)`,
            `iteratee(value, key)` or `iteratee(value, key, collection)` by the number
            of parameters it takes, or a pydash shorthand. `None`, the default, sorts
            the values themselves.
        reverse: Sort from the largest result down.

    Returns:
        A new `list` of the sorted values.

    Example:
        ```python
        from immutables import Map

        from triefocals import sort_by

        assert sort_by(Map(a=2, b=3, c=1)) == [1, 2, 3]
        users = [Map(name="fred", age=40), Map(name="barney", age=36)]
        assert sort_by(users, "age") == users[::-1]
        assert sort_by(Map(b=1, a=2), lambda v, k: k) == [2, 1]
        ```
    """
    keyed = [(result, value) for result, value, _, _ in _iteriteratee(collection, iteratee)]
    keyed.sort(key=lambda pair: pair[0], reverse=reverse)
    return [value for _, value in keyed]


@overload
def order_by[V](
    collection: Mapping[Any, V],
    keys: Iterable[str | int],
    orders: Iterable[bool] | bool | None = None,
    reverse: bool = False,
) -> list[V]: ...
@overload
def order_by[V](
    collection: Elements[V],
    keys: Iterable[str | int],
    orders: Iterable[bool] | bool | None = None,
    reverse: bool = False,
) -> list[V]: ...
def order_by(
    collection: object,
    keys: Iterable[str | int],
    orders: Iterable[bool] | bool | None = None,
    reverse: bool = False,
) -> list[Any]:
    """A collection's values, sorted by several properties in turn, each up or down.

    `pydash.order_by`. Values are compared on the first property, ties on the second,
    and so on; values equal on all of them keep the collection's order. A property is
    sorted up unless its name starts with `"-"`, or unless `orders` gives `False` at its
    position. `orders=True` or `False` alone is the same as `reverse`.

    On a mapping the values are sorted (pydash 8.1 would sort a `Map`'s keys). `orders`
    may be any iterable, and `keys` may mix names and indexes: pydash 8.1 ignores a
    generator `orders` and fails on an `int` key without `orders`. As in pydash, a
    value missing a property, or holding `None` there, sorts before the others.

    Args:
        collection: A mapping, a sequence, or any iterable.
        keys: The property names or indexes to sort by, in turn. `"-name"` sorts on
            `name` from the largest down.
        orders: For each key in turn, `True` to sort up, `False` to sort down; a key
            past the end of `orders` sorts up.
        reverse: Reverse the whole result.

    Returns:
        A new `list` of the sorted values.

    Example:
        ```python
        from immutables import Map

        from triefocals import order_by

        items = [Map(a=2, b=1), Map(a=3, b=2), Map(a=1, b=3)]
        assert order_by(items, ["-a", "b"]) == [items[1], items[0], items[2]]
        assert order_by(items, ["a"], [False]) == [items[1], items[0], items[2]]
        assert order_by(Map(x=[3], y=[1]), [0]) == [[1], [3]]
        ```
    """
    values = list(collection.values() if isinstance(collection, Mapping) else cast("Iterable[Any]", collection))
    if isinstance(orders, bool):
        reverse, orders = orders, None
    ups = list(orders) if orders is not None else []
    specs: list[tuple[str | int, bool]] = []
    for i, key in enumerate(keys):
        if ups:
            specs.append((key, ups[i] if i < len(ups) else True))
        elif isinstance(key, str) and key.startswith("-"):
            specs.append((key[1:], False))
        else:
            specs.append((key, True))
    # One stable sort per key, the last key first, leaves the first key deciding.
    for key, up in reversed(specs):
        prop = pydash.property_(key)
        # pydash's cmp puts None (a missing property) before any value.
        values.sort(key=lambda v: (prop(v) is not None, prop(v)), reverse=up == reverse)
    return values
