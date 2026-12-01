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

from typing import Final

__all__ = ["MARKER", "install", "is_ours"]

MARKER: Final = "__triefocals__"
"""Attribute set to ``True`` on every object :func:`install` puts on a type."""


def is_ours(obj: object) -> bool:
    """True when ``obj`` carries :data:`MARKER` (directly, or on ``obj.__func__``).

    ``classmethod``/``staticmethod`` objects are checked through ``__func__``
    because the marker can't be set on the descriptor itself reliably.
    """
    raise NotImplementedError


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
    raise NotImplementedError
