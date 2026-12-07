"""``omit``/``omit_by``: pydash-style batch delete, pure.

``omit(obj, *paths)`` is the persistent counterpart of ``pydash.omit`` (lodash
``_.omit``): ``obj`` without every given path, in one call. Like pydash it is
one ``unset`` after another, in argument order. ``omit_by(obj, pred)`` is
``pydash.omit_by``: ``obj`` without the top-level entries ``pred`` flags.
"""

from collections.abc import Callable
from functools import reduce
from typing import Any, TypeIs, cast, overload

import immutables
from pydash import helpers as _pydash_helpers

from triefocals import _containers
from triefocals._api import unset
from triefocals._containers import _is_namedtuple
from triefocals._optics import Lens, Traversal
from triefocals._paths import PathLike, parse
from triefocals._sentinel import DELETE

__all__ = ["omit", "omit_by"]

_callit = cast("Callable[..., object]", _pydash_helpers.callit)
_getargcount = cast("Callable[..., int]", _pydash_helpers.getargcount)

type OmitArg = PathLike | tuple[Any, ...] | Lens[Any, Any] | Traversal[Any, Any]
"""One positional argument of :func:`omit`: a path, a lens or traversal, or a
``list``/``tuple`` of them (several paths, flattened one level like pydash)."""


def _plain_sequence(obj: object) -> TypeIs[list[Any] | tuple[Any, ...]]:
    """A ``list``/``tuple`` that isn't a namedtuple record."""
    return isinstance(obj, (list, tuple)) and not _is_namedtuple(obj)


def _one_token(p: object) -> bool:
    if isinstance(p, (Lens, Traversal)):
        return len(p.steps) == 1
    return len(parse(cast("PathLike", p))) == 1


@overload
def omit[T](obj: list[T] | tuple[T, ...], *paths: OmitArg) -> Any: ...
@overload
def omit[S](obj: S, *paths: PathLike | tuple[Any, ...] | Lens[S, Any] | Traversal[S, Any]) -> S: ...
def omit(obj: object, *paths: OmitArg) -> object:
    """A copy of ``obj`` without the given paths (pydash ``omit``).

    A left fold of :func:`~triefocals.unset` over the paths, in argument order,
    as pydash does on its copy. Each path is anything ``unset`` takes (raw path,
    lens, or a traversal once V6 lands) and follows its rules: a missing path is a no-op, writes go
    to the slot the read hit, a record field can't be removed and the empty path
    raises (``TypeError``). Untouched subtrees are shared, and the result is
    ``obj`` itself when nothing was removed. As in pydash, a ``list``/``tuple``
    *argument* is several paths, flattened one level: ``omit(m, ["a", "c"])``
    removes ``a`` and ``c``; spell a token path inside it, ``omit(m, [["a", "b"]])``.

    Following from the fold: a removed sequence element shifts the later ones
    down before the next path is read, so ``omit(Map(a=(1, 2, 3, 4)), "a.0",
    "a.3") == Map(a=(2, 3, 4))`` and a duplicate index removes two elements; a
    parent and its child together remove the parent.

    When ``obj`` itself is a ``list``/``tuple`` and every path is one token,
    pydash returns a dict of the remaining indices; triefocals returns the
    persistent analogue, an ``immutables.Map`` (``omit([1, 2, 3, 4], 0, 3) ==
    Map({1: 2, 2: 3})``), even when nothing is removed. With a deeper path the
    sequence stays a sequence, hence the ``Any`` return type for a sequence
    ``obj``; ``obj``'s own type otherwise. A namedtuple is a record, not a
    sequence: it follows ``unset`` (a field can't be removed), where pydash
    gives a dict of its indices.

    >>> omit(Map(a=Map(b=1, c=2), d=3), "a.b", "d")
    immutables.Map({'a': immutables.Map({'c': 2})})
    """
    flat = [q for p in paths for q in (p if isinstance(p, (list, tuple)) else (p,))]
    if _plain_sequence(obj) and all(_one_token(p) for p in flat):
        obj = immutables.Map(enumerate(obj))
    return reduce(lambda acc, p: unset(acc, cast("Any", p)), flat, obj)


@overload
def omit_by[T](obj: list[T] | tuple[T, ...], predicate: Callable[[T], object]) -> immutables.Map[int, T]: ...
@overload
def omit_by[T](
    obj: list[T] | tuple[T, ...], predicate: Callable[[T, int], object]
) -> immutables.Map[int, T]: ...
@overload
def omit_by[K, V](obj: immutables.Map[K, V], predicate: Callable[[V], object]) -> immutables.Map[K, V]: ...
@overload
def omit_by[K, V](
    obj: immutables.Map[K, V], predicate: Callable[[V, K], object]
) -> immutables.Map[K, V]: ...
@overload
def omit_by[K, V](obj: dict[K, V], predicate: Callable[[V], object]) -> dict[K, V]: ...
@overload
def omit_by[K, V](obj: dict[K, V], predicate: Callable[[V, K], object]) -> dict[K, V]: ...
@overload
def omit_by[S](obj: S, predicate: Callable[..., object]) -> S: ...
def omit_by(obj: object, predicate: Callable[..., object]) -> object:
    """A copy of ``obj`` without the top-level entries where ``predicate`` is truthy.

    pydash ``omit_by``. ``predicate`` is called by arity, ``predicate(value)`` or
    ``predicate(value, key)`` (pydash order: value first). A ``Map`` gives a
    ``Map`` and a ``dict`` a ``dict`` (its type kept), rebuilt once, and ``obj``
    itself when nothing is dropped. A ``list``/``tuple`` gives, like pydash's dict
    of the remaining indices, an ``immutables.Map`` of them (``omit_by([1, "x",
    3], is_int) == Map({1: "x"})``). A record (namedtuple, dataclass) has no
    removable fields: ``TypeError``, as for any value with no entries (``None``,
    a ``str``), where pydash returns a dict (``{}``, or a namedtuple's or a
    ``str``'s remaining indices). Unlike pydash, ``predicate`` must be callable
    (``TypeError`` otherwise): pass paths to :func:`omit`.

    >>> omit_by(Map(a=1, b="2", c=3), lambda v: isinstance(v, int))
    immutables.Map({'b': '2'})
    """
    if not callable(predicate):
        raise TypeError(f"omit_by needs a callable predicate, got {predicate!r}; use omit for paths")
    argcount = _getargcount(predicate, maxargs=2)
    if _is_namedtuple(obj):
        raise TypeError(f"omit_by can't remove fields from a {type(obj).__name__} record")
    if _plain_sequence(obj):
        return immutables.Map(
            (i, v) for i, v in enumerate(obj) if not _callit(predicate, v, i, argcount=argcount)
        )
    drop = [
        (k, DELETE)
        for k, v in _containers.entries(obj)
        if _callit(predicate, v, k, argcount=argcount)
    ]
    return _containers.rebuild(obj, drop)
