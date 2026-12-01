"""Public pydash-style free functions.

V1 accepts raw paths only (``str``, ``int`` or ``list``, see :data:`PathLike`).
Later verticals add overloads to these same functions: typed ``Lens``/``Traversal``
arguments (V4/V6) and ``set_with``/``update_with`` (V8); ``at``/``path`` live here
from V4.

Semantics shared by every write (``set_``, ``update``, ``unset``):

* Never mutate. ``immutables.Map``/``tuple`` are rebuilt; plain ``dict``/``list``
  along the path are shallow-copied, type preserved; namedtuples use ``_replace``,
  dataclasses and other objects with ``__replace__`` use ``copy.replace``.
  Untouched subtrees are shared, and a write that changes nothing returns ``obj``
  itself.
* Missing intermediates are created with persistent types: a key token creates
  ``Map()``, an index token (``[i]``) creates a ``tuple`` padded with ``None`` up to
  ``i``. Writing past the end of an existing list/tuple also pads with ``None``.
* An existing ``None`` intermediate is treated as missing and replaced
  (``set_(Map(a=None), "a.b", 1) == Map(a=Map(b=1))``). This differs from pydash,
  which leaves ``{'a': None}`` unchanged. A ``None`` *leaf* is a real value.
* Writes go to the slot the read hit. ``"a.0"`` reads an existing int key ``0``
  through pydash's ``int(key)`` fallback, and ``set_``/``update``/``unset`` change
  or remove that same key: ``set_(Map(a=Map({0: 'x'})), "a.0", 1) ==
  Map(a=Map({0: 1}))``. This differs from pydash, which writes a second key
  ``'0'`` next to ``0`` and whose ``unset`` does nothing there. A key that isn't
  there is written as parsed.
* Integer Map keys can't be spelled in a raw path (``[3]`` and list element ``3``
  are indexes), so a missing parent created via one becomes a tuple. Reads are fine.
* Writing into ``str``/``bytes`` raises ``TypeError``.
"""

from collections.abc import Callable, Hashable
from typing import Any, cast

from pydash import helpers as _pydash_helpers

from triefocals._engine import Ctx, collect, over
from triefocals._paths import PathLike, parse
from triefocals._sentinel import DELETE, MISSING

_callit = cast("Callable[..., object]", _pydash_helpers.callit)
"""pydash ``callit`` (untyped upstream): call by arity, passing only the args it takes."""

__all__ = ["PathLike", "get", "has", "has_all", "set_", "unset", "update"]


def get(obj: object, path: PathLike, default: Any = None) -> Any:
    """The value at ``path`` in ``obj``, or ``default`` if any segment is missing.

    pydash ``get``: a missing key, an index past the end, or a missing/``None``
    intermediate all return ``default``. A ``None`` leaf returns ``None`` (not
    ``default``). Returns ``Any`` with a raw path.

    >>> get(Map(a=Map(b=(1, 2))), "a.b[1]")
    2
    """
    return next(iter(collect(parse(path), obj)), default)


def has(obj: object, path: PathLike) -> bool:
    """True when ``path`` resolves to a value in ``obj`` (a ``None`` leaf counts).

    pydash ``has``. A missing segment anywhere on the path -> False.
    """
    return next(iter(collect(parse(path), obj)), MISSING) is not MISSING


def has_all(obj: object, path: PathLike) -> bool:
    """True when *every* focus of ``path`` exists in ``obj``.

    A raw path has exactly one focus, so this equals :func:`has`; the distinction
    matters for traversals (V6), where an empty collection is vacuously True and a
    missing collection is False.
    """
    return has(obj, path)


def set_[S](obj: S, path: PathLike, value: Any) -> S:
    """A copy of ``obj`` with ``value`` at ``path``, creating missing intermediates.

    Keeps ``obj``'s static type. Setting the value already there returns ``obj``
    itself (``is``). An empty list path ``[]`` addresses ``obj`` itself, so
    ``set_(obj, [], v)`` returns ``v`` (pydash instead writes a ``None`` key).

    >>> set_(Map(), "a.b[1].c", 1)
    immutables.Map({'a': immutables.Map({'b': (None, immutables.Map({'c': 1}))})})
    """
    return cast("S", over(parse(path), obj, lambda old, key, parent: value, Ctx()))


def update[S](obj: S, path: PathLike, updater: object) -> S:
    """A copy of ``obj`` with the value at ``path`` replaced by ``updater(old)``.

    ``updater`` is called by arity like pydash callbacks (``pydash.helpers.callit``):
    ``f(value)``, ``f(value, key)`` or ``f(value, key, parent)``, where ``key`` is the
    last path key and ``parent`` the container holding the value. On a missing
    leaf it receives ``None`` (pydash). A non-callable ``updater`` is a constant:
    ``update(obj, p, 5)`` is ``set_(obj, p, 5)``. Missing intermediates are created
    as for :func:`set_`. Keeps ``obj``'s static type.

    >>> update(Map(), "count", lambda n: (n or 0) + 1)
    immutables.Map({'count': 1})
    """
    if callable(updater):
        f = updater

        def leaf(old: object, key: Hashable | None, parent: object) -> object:
            return _callit(f, None if old is MISSING else old, key, parent)

        return cast("S", over(parse(path), obj, leaf, Ctx()))
    return set_(obj, path, updater)


def unset[S](obj: S, path: PathLike) -> S:
    """A copy of ``obj`` without the value at ``path``.

    Returns the new object, not pydash's ``bool``. A missing path (including a
    missing/``None`` intermediate) returns ``obj`` itself unchanged; nothing is
    created. Removing a sequence element shifts later elements down. A field of a
    dataclass, namedtuple or other fixed-shape object can't be removed ->
    ``TypeError``. Keeps ``obj``'s static type.
    """
    new = over(parse(path), obj, lambda old, key, parent: DELETE, Ctx(create=False))
    return obj if new is DELETE else cast("S", new)
