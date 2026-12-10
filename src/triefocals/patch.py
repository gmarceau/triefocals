"""Path methods on every `immutables.Map`, added by importing this module.

`import triefocals.patch` adds five methods to the `Map` type itself, so every `Map` has
them, the ones that already exist included:

| Method | The same as |
| --- | --- |
| `m.get_path(path, default=d)` | `get(m, path, default=d)` |
| `m.has_path(path)` | `has(m, path)` |
| `m.set_path(path, value)` | `set_(m, path, value)` |
| `m.update_path(path, f, default=d)` | `update(m, path, f, default=d)` |
| `m.unset_path(path)` | `unset(m, path)` |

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


METHODS: Final = {
    "get_path": get_path,
    "has_path": has_path,
    "set_path": set_path,
    "update_path": update_path,
    "unset_path": unset_path,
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
