"""Path methods on every `immutables.Map`, added by importing this module.

`import triefocals.patch` adds twenty-four methods to the `Map` type itself, so every `Map` has
them, the ones that already exist included:

| Method | The same as |
| --- | --- |
| `m.get_path(path, default=d)` | `get(m, path, default=d)` |
| `m.has_path(path)` | `has(m, path)` |
| `m.set_path(path, value)` | `set_(m, path, value)` |
| `m.update_path(path, f, default=d)` | `update(m, path, f, default=d)` |
| `m.unset_path(path)` | `unset(m, path)` |
| `m.group_by_with(f, combine=c)` | `group_by_with(m, f, combine=c)` |
| `m.group_by(f)` | `group_by(m, f)` |
| `m.count_by(f)` | `count_by(m, f)` |
| `m.key_by(f)` | `key_by(m, f)` |
| `m.partition(pred)` | `partition(m, pred)` |
| `m.invert()` | `invert(m)` |
| `m.invert_by(f)` | `invert_by(m, f)` |
| `m.map_keys(f)` | `map_keys(m, f)` |
| `m.map_values(f)` | `map_values(m, f)` |
| `m.uniq_by(f)` | `uniq_by(m, f)` (on the keys, as pydash) |
| `m.min_by(f, default=d)` | `min_by(m, f, default=d)` |
| `m.max_by(f, default=d)` | `max_by(m, f, default=d)` |
| `m.pick(*keys)` | `pick(m, *keys)` |
| `m.pick_by(f)` | `pick_by(m, f)` |
| `m.to_pairs()` | `to_pairs(m)` |
| `m.pluck(path)` | `pluck(m, path)` |
| `m.sort_by(f, reverse=r)` | `sort_by(m, f, reverse=r)` |
| `m.order_by(keys, orders)` | `order_by(m, keys, orders)` |
| `m.nest(*props)` | `nest(m, *props)` |

Each method is its function with `m` as the first argument, and behaves exactly as the
function does.

- The import changes `Map` for the whole process. Importing twice is fine.
- It works on CPython only, and raises `ImportError` elsewhere.
- It does not replace an attribute of `Map` that it did not add itself.
- mypy cannot see the methods: `m.set_path(...)` is an `attr-defined` error. In typed
  code, call the functions or use a lens.

Guide: [Methods on `Map`](guide/07-integrations.md#methods-on-map).

Example:
    ```python
    from immutables import Map

    import triefocals.patch

    m = Map(a=Map(b=1))
    assert m.get_path("a.b") == 1
    assert m.set_path("a.c", 2) == Map(a=Map(b=1, c=2))
    ```
"""
# Installed via triefocals._typedict.install, which writes into the locked C type's
# dict. has_all_path is deliberately absent: on a raw path has_all equals has.
# set_path_with/update_path_with arrive with customizers (V8). The wrapper
# functions are also importable from here, mostly for tests.

from collections.abc import Callable
from typing import Any, Final

from immutables import Map

from triefocals import _typedict
from triefocals._api import get, has, set_, unset, update
from triefocals._collections import count_by as _count_by
from triefocals._collections import group_by as _group_by
from triefocals._collections import group_by_with as _group_by_with
from triefocals._collections import invert as _invert
from triefocals._collections import invert_by as _invert_by
from triefocals._collections import key_by as _key_by
from triefocals._collections import map_keys as _map_keys
from triefocals._collections import map_values as _map_values
from triefocals._collections import max_by as _max_by
from triefocals._collections import min_by as _min_by
from triefocals._collections import nest as _nest
from triefocals._collections import order_by as _order_by
from triefocals._collections import partition as _partition
from triefocals._collections import pick as _pick
from triefocals._collections import pick_by as _pick_by
from triefocals._collections import pluck as _pluck
from triefocals._collections import sort_by as _sort_by
from triefocals._collections import to_pairs as _to_pairs
from triefocals._collections import uniq_by as _uniq_by
from triefocals._paths import PathLike
from triefocals._sentinel import NO_DEFAULT

__all__: list[str] = []
"""Nothing to star-import: the point of this module is its side effect."""


def get_path(self: Map[Any, Any], path: PathLike, *, default: Any = NO_DEFAULT) -> Any:
    """`m.get_path(path)`: read the value at a path.

    The same as [`get(m, path)`][triefocals.get].

    Args:
        self: The `Map`, `m`.
        path: A raw path.
        default: What to return when the path is missing.

    Returns:
        The value at `path`.

    Raises:
        KeyError: The path is missing and no `default` was given.
    """
    return get(self, path, default=default)


def has_path(self: Map[Any, Any], path: PathLike) -> bool:
    """`m.has_path(path)`: tell whether a path leads to a value.

    The same as [`has(m, path)`][triefocals.has].

    Args:
        self: The `Map`, `m`.
        path: A raw path.

    Returns:
        `True` when there is a value at `path`. A `None` there counts as present.
    """
    return has(self, path)


def set_path(self: Map[Any, Any], path: PathLike, value: Any) -> Any:
    """`m.set_path(path, value)`: write a value at a path and return the new `Map`.

    The same as [`set_(m, path, value)`][triefocals.set_].

    Args:
        self: The `Map`, `m`. It is not changed.
        path: A raw path.
        value: The value to store.

    Returns:
        The new `Map`; `m` itself when `value` is already there.
    """
    return set_(self, path, value)


def update_path(
    self: Map[Any, Any], path: PathLike, updater: Callable[..., Any], *, default: Any = NO_DEFAULT
) -> Any:
    """`m.update_path(path, f)`: replace the value at a path with the result of a function.

    The same as [`update(m, path, f)`][triefocals.update].

    Args:
        self: The `Map`, `m`. It is not changed.
        path: A raw path.
        updater: Called as `updater(value)`, `updater(value, key)`, or
            `updater(value, key, parent)`, by the number of parameters it takes.
        default: Passed to `updater` in place of the current value when there is none.

    Returns:
        The new `Map`.

    Raises:
        KeyError: There is no value at `path` and no `default` was given.
        TypeError: `updater` is not callable. To write a constant, use `set_path`.
    """
    return update(self, path, updater, default=default)


def unset_path(self: Map[Any, Any], path: PathLike) -> Map[Any, Any]:
    """`m.unset_path(path)`: remove the value at a path and return the new `Map`.

    The same as [`unset(m, path)`][triefocals.unset].

    Args:
        self: The `Map`, `m`. It is not changed.
        path: A raw path.

    Returns:
        The new `Map`; `m` itself when there is nothing at `path`.

    Raises:
        TypeError: The removal is refused, or `path` is empty.
    """
    return unset(self, path)


def group_by_with(
    self: Map[Any, Any], iteratee: Any = None, *, combine: Callable[[Any, Any], Any], initial: Any = NO_DEFAULT
) -> Map[Any, Any]:
    """`m.group_by_with(f, combine=c)`: group the values by key and fold each group.

    The same as [`group_by_with(m, f, combine=c)`][triefocals.group_by_with].

    Args:
        self: The `Map`, `m`. It is not changed.
        iteratee: Gives each value's key; `None` uses the value itself.
        combine: Called as `combine(acc, value)`; its result is the group's new `acc`.
        initial: The `acc` every group starts from. Leave it out to start each group
            from its first value.

    Returns:
        A new `Map` from each key to its group's `acc`.
    """
    if initial is NO_DEFAULT:
        return _group_by_with(self, iteratee, combine=combine)
    return _group_by_with(self, iteratee, combine=combine, initial=initial)


def group_by(self: Map[Any, Any], iteratee: Any = None) -> Map[Any, list[Any]]:
    """`m.group_by(f)`: group the values in lists, by key.

    The same as [`group_by(m, f)`][triefocals.group_by].

    Args:
        self: The `Map`, `m`. It is not changed.
        iteratee: Gives each value's key; `None` uses the value itself.

    Returns:
        A new `Map` from each key to the `list` of values with that key.
    """
    return _group_by(self, iteratee)


def count_by(self: Map[Any, Any], iteratee: Any = None) -> Map[Any, int]:
    """`m.count_by(f)`: count the values by key.

    The same as [`count_by(m, f)`][triefocals.count_by].

    Args:
        self: The `Map`, `m`. It is not changed.
        iteratee: Gives each value's key; `None` uses the value itself.

    Returns:
        A new `Map` from each key to the number of values with that key.
    """
    return _count_by(self, iteratee)


def key_by(self: Map[Any, Any], iteratee: Any = None) -> Map[Any, Any]:
    """`m.key_by(f)`: index the values by key, one value per key.

    The same as [`key_by(m, f)`][triefocals.key_by].

    Args:
        self: The `Map`, `m`. It is not changed.
        iteratee: Gives each value's key; `None` uses the value itself.

    Returns:
        A new `Map` from each key to its value.

    Raises:
        ValueError: Two values have the same key.
    """
    return _key_by(self, iteratee)


def partition(self: Map[Any, Any], predicate: Any = None) -> tuple[list[Any], list[Any]]:
    """`m.partition(pred)`: split the values in two, those `pred` accepts and the rest.

    The same as [`partition(m, pred)`][triefocals.partition].

    Args:
        self: The `Map`, `m`. It is not changed.
        predicate: A value is accepted when it returns a truthy result.

    Returns:
        A new pair of lists, `(accepted, rejected)`.
    """
    return _partition(self, predicate)


def invert(self: Map[Any, Any]) -> Map[Any, Any]:
    """`m.invert()`: swap the keys and the values.

    The same as [`invert(m)`][triefocals.invert].

    Args:
        self: The `Map`, `m`. It is not changed.

    Returns:
        A new `Map` from each value to its key.

    Raises:
        ValueError: Two keys have the same value.
    """
    return _invert(self)


def invert_by(self: Map[Any, Any], iteratee: Any = None) -> Map[Any, list[Any]]:
    """`m.invert_by(f)`: swap the keys and the values, keeping every key.

    The same as [`invert_by(m, f)`][triefocals.invert_by].

    Args:
        self: The `Map`, `m`. It is not changed.
        iteratee: Gives each new key from a value; `None` uses the value itself.

    Returns:
        A new `Map` from each new key to the `list` of old keys behind it.
    """
    return _invert_by(self, iteratee)


def map_keys(self: Map[Any, Any], iteratee: Any = None) -> Map[Any, Any]:
    """`m.map_keys(f)`: the same values, under the keys `f` makes.

    The same as [`map_keys(m, f)`][triefocals.map_keys].

    Args:
        self: The `Map`, `m`. It is not changed.
        iteratee: Gives each value's new key; `None` uses the value itself.

    Returns:
        A new `Map` from each new key to its value.
    """
    return _map_keys(self, iteratee)


def map_values(self: Map[Any, Any], iteratee: Any = None) -> Map[Any, Any]:
    """`m.map_values(f)`: replace each value with `f`'s result for it.

    The same as [`map_values(m, f)`][triefocals.map_values].

    Args:
        self: The `Map`, `m`. It is not changed.
        iteratee: Gives each new value; `None` keeps each value as it is.

    Returns:
        A new `Map` from each key to its new value.
    """
    return _map_values(self, iteratee)


def uniq_by(self: Map[Any, Any], iteratee: Any = None) -> list[Any]:
    """`m.uniq_by(f)`: the keys, less those whose `f` result an earlier key gave.

    The same as [`uniq_by(m, f)`][triefocals.uniq_by]: on a `Map` it works on the keys,
    as pydash does.

    Args:
        self: The `Map`, `m`. It is not changed.
        iteratee: Gives what to compare; `None` compares the keys themselves.

    Returns:
        A new `list` of the kept keys.
    """
    return _uniq_by(self, iteratee)


def min_by(self: Map[Any, Any], iteratee: Any = None, *, default: Any = NO_DEFAULT) -> Any:
    """`m.min_by(f)`: the value with the smallest `f` result.

    The same as [`min_by(m, f)`][triefocals.min_by].

    Args:
        self: The `Map`, `m`. It is not changed.
        iteratee: Gives the value to compare; `None` compares the values themselves.
        default: Returned when `m` is empty. Leave it out to raise `ValueError`.

    Returns:
        The value with the smallest result, or `default`.

    Raises:
        ValueError: `m` is empty and there is no `default`.
    """
    if default is NO_DEFAULT:
        return _min_by(self, iteratee)
    return _min_by(self, iteratee, default=default)


def max_by(self: Map[Any, Any], iteratee: Any = None, *, default: Any = NO_DEFAULT) -> Any:
    """`m.max_by(f)`: the value with the largest `f` result.

    The same as [`max_by(m, f)`][triefocals.max_by].

    Args:
        self: The `Map`, `m`. It is not changed.
        iteratee: Gives the value to compare; `None` compares the values themselves.
        default: Returned when `m` is empty. Leave it out to raise `ValueError`.

    Returns:
        The value with the largest result, or `default`.

    Raises:
        ValueError: `m` is empty and there is no `default`.
    """
    if default is NO_DEFAULT:
        return _max_by(self, iteratee)
    return _max_by(self, iteratee, default=default)


def pick(self: Map[Any, Any], *keys: Any) -> Map[Any, Any]:
    """`m.pick(*keys)`: keep only the given keys.

    The same as [`pick(m, *keys)`][triefocals.pick]: keys, not paths.

    Args:
        self: The `Map`, `m`. It is not changed.
        *keys: The keys to keep, or lists of them.

    Returns:
        A new `Map` of the kept keys and their values.

    Raises:
        ValueError: A key is a string with a `.` or a `[` in it.
    """
    return _pick(self, *keys)


def pick_by(self: Map[Any, Any], iteratee: Any = None) -> Map[Any, Any]:
    """`m.pick_by(f)`: keep the keys whose values `f` accepts.

    The same as [`pick_by(m, f)`][triefocals.pick_by].

    Args:
        self: The `Map`, `m`. It is not changed.
        iteratee: Called as `f(value)` or `f(value, key)`; `None` keeps the truthy values.

    Returns:
        A new `Map` of the kept keys and their values.
    """
    return _pick_by(self, iteratee)


def to_pairs(self: Map[Any, Any]) -> list[tuple[Any, Any]]:
    """`m.to_pairs()`: the `(key, value)` pairs, in a list.

    The same as [`to_pairs(m)`][triefocals.to_pairs].

    Args:
        self: The `Map`, `m`.

    Returns:
        A new `list` of `(key, value)` tuples, in hash order.
    """
    return _to_pairs(self)


def pluck(self: Map[Any, Any], path: PathLike) -> list[Any]:
    """`m.pluck(path)`: the value at `path` in each of the values, in a list.

    The same as [`pluck(m, path)`][triefocals.pluck].

    Args:
        self: The `Map`, `m`.
        path: A raw path.

    Returns:
        A new `list`, one entry per value; `None` where the path is missing.
    """
    return _pluck(self, path)


def sort_by(self: Map[Any, Any], iteratee: Any = None, reverse: bool = False) -> list[Any]:
    """`m.sort_by(f)`: the values, sorted by `f`'s result for each.

    The same as [`sort_by(m, f)`][triefocals.sort_by].

    Args:
        self: The `Map`, `m`.
        iteratee: Gives the value to sort by; `None` sorts the values themselves.
        reverse: Sort from the largest result down.

    Returns:
        A new `list` of the sorted values.
    """
    return _sort_by(self, iteratee, reverse)


def order_by(self: Map[Any, Any], keys: Any, orders: Any = None, reverse: bool = False) -> list[Any]:
    """`m.order_by(keys, orders)`: the values, sorted by several properties in turn.

    The same as [`order_by(m, keys, orders)`][triefocals.order_by].

    Args:
        self: The `Map`, `m`.
        keys: The property names or indexes to sort by; `"-name"` sorts down.
        orders: For each key, `True` to sort up, `False` to sort down.
        reverse: Reverse the whole result.

    Returns:
        A new `list` of the sorted values.
    """
    return _order_by(self, keys, orders, reverse)


def nest(self: Map[Any, Any], *properties: Any) -> Any:
    """`m.nest(*props)`: group the values by several keys, one level per key.

    The same as [`nest(m, *props)`][triefocals.nest].

    Args:
        self: The `Map`, `m`. It is not changed.
        *properties: The iteratees to group by, outermost first.

    Returns:
        A new nested `Map` with lists at the bottom; `m` itself with no properties.
    """
    return _nest(self, *properties)


METHODS: Final = {
    "get_path": get_path,
    "has_path": has_path,
    "set_path": set_path,
    "update_path": update_path,
    "unset_path": unset_path,
    "group_by_with": group_by_with,
    "group_by": group_by,
    "count_by": count_by,
    "key_by": key_by,
    "partition": partition,
    "invert": invert,
    "invert_by": invert_by,
    "map_keys": map_keys,
    "map_values": map_values,
    "uniq_by": uniq_by,
    "min_by": min_by,
    "max_by": max_by,
    "pick": pick,
    "pick_by": pick_by,
    "to_pairs": to_pairs,
    "pluck": pluck,
    "sort_by": sort_by,
    "order_by": order_by,
    "nest": nest,
}
"""Method name -> function installed on ``Map``. V8 adds the ``*_with`` pair."""


def _install() -> None:
    """Install every entry of :data:`METHODS` on ``Map`` via ``_typedict.install``.

    Called once at module import; idempotent (``_typedict.install`` replaces
    its own earlier installs, so a reload is fine).
    """
    for name, fn in METHODS.items():
        _typedict.install(Map, name, fn)


_install()
