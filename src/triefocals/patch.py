"""``import triefocals.patch``: pydash-style ``*_path`` methods on ``immutables.Map``.

Side-effect module. Importing it installs, on the ``immutables.Map`` type itself,
these methods (all instances, including existing ones, see them)::

    m.get_path(path, default=None)    # triefocals.get(m, path, default)
    m.has_path(path)                  # triefocals.has(m, path)
    m.set_path(path, value)           # triefocals.set_(m, path, value)
    m.update_path(path, updater)      # triefocals.update(m, path, updater)
    m.unset_path(path)                # triefocals.unset(m, path)

Each is a thin wrapper with exactly the semantics of the free function it names
(see ``triefocals._api``): never mutates, returns a new ``Map`` (or ``m`` itself
when nothing changed), creates missing intermediates as ``Map()``/``tuple``,
treats ``None`` intermediates as missing on writes, ``unset_path`` returns the
new ``Map`` rather than pydash's ``bool``.

* Idempotent: importing (or reloading) twice is fine.
* CPython-only (installed via ``triefocals._typedict.install``, which writes into
  the locked C type's dict); raises ``ImportError`` elsewhere. Refuses to
  overwrite any ``Map`` attribute it didn't put there.
* mypy can't see patched methods: ``m.set_path(...)`` is an ``attr-defined``
  error under type checking. Typed code should call the free functions
  (``triefocals.set_(m, ...)``) or use lenses.
* ``has_all_path`` is deliberately absent: on a raw path ``has_all`` equals
  ``has``. ``set_path_with``/``update_path_with`` arrive with customizers (V8).

The wrapper functions are also importable from here, mostly for tests.
"""

from typing import Any, Final

from immutables import Map

from triefocals._paths import PathLike

__all__: list[str] = []
"""Nothing to star-import: the point of this module is its side effect."""


def get_path(self: Map[Any, Any], path: PathLike, default: Any = None) -> Any:
    """``m.get_path(path, default=None)`` = ``triefocals.get(m, path, default)``.

    The value at ``path``, or ``default`` when any segment is missing; a ``None``
    leaf returns ``None``.
    """
    raise NotImplementedError


def has_path(self: Map[Any, Any], path: PathLike) -> bool:
    """``m.has_path(path)`` = ``triefocals.has(m, path)``; a ``None`` leaf counts."""
    raise NotImplementedError


def set_path(self: Map[Any, Any], path: PathLike, value: Any) -> Map[Any, Any]:
    """``m.set_path(path, value)`` = ``triefocals.set_(m, path, value)``.

    A new ``Map`` with ``value`` at ``path``; ``m`` itself if it was already there.
    """
    raise NotImplementedError


def update_path(self: Map[Any, Any], path: PathLike, updater: object) -> Map[Any, Any]:
    """``m.update_path(path, updater)`` = ``triefocals.update(m, path, updater)``.

    ``updater`` is called by arity (``f(value)``, ``f(value, key)``,
    ``f(value, key, parent)``) and gets ``None`` on a missing leaf; a
    non-callable ``updater`` is a constant.
    """
    raise NotImplementedError


def unset_path(self: Map[Any, Any], path: PathLike) -> Map[Any, Any]:
    """``m.unset_path(path)`` = ``triefocals.unset(m, path)``.

    The new ``Map`` without the value at ``path``; ``m`` itself if the path is
    missing.
    """
    raise NotImplementedError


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

    Called once at module import by the capstone (not yet in the skeleton).
    """
    raise NotImplementedError
