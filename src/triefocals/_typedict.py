"""Install attributes on locked C types (``immutables.Map``), CPython only.

``immutables.Map`` is a static C type: ``setattr(Map, ...)`` raises ``TypeError``
and it can't be subclassed. :func:`install` writes straight into the real ``dict``
behind ``Map.__dict__`` (the mappingproxy's only referent,
``gc.get_referents(tp.__dict__)[0]``) and then calls
``ctypes.pythonapi.PyType_Modified`` so CPython drops its per-type method cache.
Attributes installed this way are visible on instances that already exist.

Used by ``triefocals.patch`` (the ``*_path`` methods, V2) and by ``_pydantic``
(``__get_pydantic_core_schema__`` on ``Map`` at ``import triefocals``, V3).

Ownership is tracked with a marker attribute (:data:`MARKER`) set on the
installed object (on ``__func__`` for a ``classmethod``/``staticmethod``), so a
later :func:`install` can tell "ours, replace freely" from "someone else's,
refuse".
"""

import ctypes
import gc
import sys
from typing import Final

__all__ = ["MARKER", "install", "is_ours"]

MARKER: Final = "__triefocals__"
"""Attribute set to ``True`` on every object :func:`install` puts on a type."""


def is_ours(obj: object) -> bool:
    """True when ``obj`` carries :data:`MARKER` (directly, or on ``obj.__func__``).

    ``classmethod``/``staticmethod`` objects are checked through ``__func__``
    because the marker can't be set on the descriptor itself reliably.
    """
    if getattr(obj, MARKER, False) is True:
        return True
    if isinstance(obj, (classmethod, staticmethod)):
        return getattr(obj.__func__, MARKER, False) is True
    return False


def _real_dict(tp: type) -> dict[str, object]:
    """The writable ``dict`` behind ``tp.__dict__`` (a read-only mappingproxy)."""
    referents = [r for r in gc.get_referents(tp.__dict__) if isinstance(r, dict)]
    if len(referents) != 1:  # pragma: no cover - CPython layout changed
        raise RuntimeError(f"cannot locate the dict behind {tp.__qualname__}.__dict__")
    d: dict[str, object] = referents[0]
    return d


def install(tp: type, name: str, obj: object) -> None:
    """Set ``tp.<name> = obj`` on a type that refuses ``setattr`` (CPython only).

    * CPython-only: on any other implementation raises ``ImportError`` (so
      ``import triefocals.patch`` fails cleanly there), before touching anything.
    * Marks ``obj`` with :data:`MARKER` (on ``obj.__func__`` for a
      ``classmethod``/``staticmethod``), writes it into the type's real dict,
      then calls ``PyType_Modified(tp)``.
    * Idempotent: if ``name`` already holds an object that :func:`is_ours`, it is
      replaced (a no-op when it is ``obj`` itself), so importing
      ``triefocals.patch`` twice, or reloading it, is fine.
    * Never clobbers: if ``name`` resolves anywhere on ``tp``'s MRO (checked
      statically, without triggering descriptors) to an attribute that isn't
      ours — e.g. ``Map.get`` or ``object.__repr__`` — raises ``RuntimeError``
      and leaves ``tp`` unchanged.
    """
    if sys.implementation.name != "cpython":
        raise ImportError(f"triefocals can only install attributes on C types under CPython, not {sys.implementation.name}")
    for klass in tp.__mro__:
        if name in klass.__dict__:
            current = klass.__dict__[name]
            if not is_ours(current):
                raise RuntimeError(f"{tp.__qualname__}.{name} is already defined (on {klass.__qualname__}); refusing to clobber it")
            if klass is tp and current is obj:
                return
            break
    setattr(obj.__func__ if isinstance(obj, (classmethod, staticmethod)) else obj, MARKER, True)
    _real_dict(tp)[name] = obj
    ctypes.pythonapi.PyType_Modified(ctypes.py_object(tp))
