"""``import triefocals.patch``: pydash-style ``*_path`` methods on ``immutables.Map``.

Side-effect module. Importing it installs, on the ``immutables.Map`` type itself,
these methods (all instances, including existing ones, see them)::

    m.get_path(path[, default=d])               # triefocals.get(m, path[, default=d])
    m.has_path(path)                            # triefocals.has(m, path)
    m.set_path(path, value)                     # triefocals.set_(m, path, value)
    m.update_path(path, updater[, default=d])   # triefocals.update(m, path, updater[, default=d])
    m.unset_path(path)                          # triefocals.unset(m, path)

Each is a thin wrapper with exactly the semantics of the pydash-style function it names
(see ``triefocals._api``): never mutates, returns a new ``Map`` (or ``m`` itself
when nothing changed), creates missing intermediates as ``Map()``/``tuple``,
treats ``None`` intermediates as missing on writes, ``unset_path`` returns the
new ``Map`` rather than pydash's ``bool``.

* Idempotent: importing (or reloading) twice is fine.
* CPython-only (installed via ``triefocals._typedict.install``, which writes into
  the locked C type's dict); raises ``ImportError`` elsewhere. Refuses to
  overwrite any ``Map`` attribute it didn't put there.
* mypy can't see patched methods: ``m.set_path(...)`` is an ``attr-defined``
  error under type checking. Typed code should call the module-level functions
  (``triefocals.set_(m, ...)``) or use lenses.
* ``has_all_path`` is deliberately absent: on a raw path ``has_all`` equals
  ``has``. ``set_path_with``/``update_path_with`` arrive with customizers (V8).

The wrapper functions are also importable from here, mostly for tests.
"""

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
    """``m.get_path(path[, default=d])`` = ``triefocals.get(m, path[, default=d])``.

    The value at ``path``. A missing segment returns ``default`` if given, else
    raises ``KeyError``; a ``None`` leaf returns ``None``.
    """
    return get(self, path, default=default)


def has_path(self: Map[Any, Any], path: PathLike) -> bool:
    """``m.has_path(path)`` = ``triefocals.has(m, path)``; a ``None`` leaf counts."""
    return has(self, path)


def set_path(self: Map[Any, Any], path: PathLike, value: Any) -> Map[Any, Any]:
    """``m.set_path(path, value)`` = ``triefocals.set_(m, path, value)``.

    A new ``Map`` with ``value`` at ``path``; ``m`` itself if it was already there.
    """
    return set_(self, path, value)


def update_path(
    self: Map[Any, Any], path: PathLike, updater: Callable[..., Any], *, default: Any = NO_DEFAULT
) -> Map[Any, Any]:
    """``m.update_path(path, f, default=d)`` = ``triefocals.update(m, path, f, default=d)``.

    ``updater`` is called by arity (``f(value)``, ``f(value, key)``,
    ``f(value, key, parent)``). A missing leaf calls ``f(default)`` if ``default=``
    is given, else raises ``KeyError``. A non-callable ``updater`` ->
    ``TypeError`` (use ``set_path``).
    """
    return update(self, path, updater, default=default)


def unset_path(self: Map[Any, Any], path: PathLike) -> Map[Any, Any]:
    """``m.unset_path(path)`` = ``triefocals.unset(m, path)``.

    The new ``Map`` without the value at ``path``; ``m`` itself if the path is
    missing. The empty path can't be removed: ``TypeError``, exactly like every
    other spelling of it.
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
