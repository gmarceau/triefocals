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
    """Remove several paths at once and return the new object.

    `omit` is one [`unset`][triefocals.unset] per path, in the order given, so each path
    follows the rules of `unset`: a path that is missing is skipped, and a container
    that cannot lose an entry raises `TypeError`. Because the paths are removed one
    after another, an element removed from a sequence shifts the later ones down before
    the next path is read.

    When `obj` itself is a `list` or a `tuple` and every path has one step, the result
    is a `Map` from each remaining index to its value, where pydash returns a `dict`.

    Guide: [`omit` and `omit_by`](guide/05-merge-omit.md#omit-and-omit_by).

    Args:
        obj: The value to remove from.
        *paths: Raw paths or lenses. A `list` or a `tuple` here is several paths, as in
            pydash: `omit(m, ["a", "c"])` removes `a` and `c`. For one path written as a
            list of keys, nest it: `omit(m, [["a", "b"]])`.

    Returns:
        The new object, with the type of `obj`; `obj` itself when nothing was removed.
        For a `list` or a `tuple`, see above: the result is typed `Any`.

    Raises:
        TypeError: [`unset`][triefocals.unset] refuses one of the removals.

    Example:
        ```python
        from immutables import Map

        from triefocals import omit

        user = Map(name="leila", password="hunter2", address=Map(city="Paris", zip="75001"))
        assert omit(user, "password", "address.zip") == Map(name="leila", address=Map(city="Paris"))

        assert omit(("a", "b", "c", "d"), 0, 3) == Map({1: "b", 2: "c"})
        ```
    """
    # A left fold of unset over the flattened paths, as pydash does on its copy. So
    # omit(Map(a=(1, 2, 3, 4)), "a.0", "a.3") == Map(a=(2, 3, 4)), a duplicate index
    # removes two elements, and a parent and its child together remove the parent.
    # The top-level sequence case returns a Map even when nothing is removed; with a
    # deeper path the sequence stays a sequence, hence the Any return type. A
    # namedtuple is a record, not a sequence: it follows unset (a field can't be
    # removed), where pydash gives a dict of its indices.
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
def omit_by(obj: object, predicate: Callable[..., object]) -> object:
    """Remove the top-level entries that a function flags, and return the new object.

    Guide: [`omit` and `omit_by`](guide/05-merge-omit.md#omit-and-omit_by).

    Args:
        obj: A `Map`, a `list`, or a `tuple`.
        predicate: Called as `predicate(value)`, or as `predicate(value, key)` when it
            takes two parameters. An entry is removed when the result is truthy.

    Returns:
        For a `Map`, a `Map` without the flagged entries; `obj` itself when none is
        flagged. For a `list` or a `tuple`, a `Map` from each remaining index to its
        value.

    Raises:
        TypeError: `obj` is something else: a `dict`, a record, a `str`, or `None`. Also
            raised when `predicate` is not callable: to remove paths, use
            [`omit`][triefocals.omit].

    Example:
        ```python
        from immutables import Map

        from triefocals import omit_by

        stock = Map(apples=3, pears=0, plums=7)
        assert omit_by(stock, lambda n: n == 0) == Map(apples=3, plums=7)
        assert omit_by(stock, lambda n, name: name.startswith("p")) == Map(apples=3)
        ```
    """
    # pydash omit_by, value first. A dict or TypedDict is refused because triefocals
    # values are persistent; a record has no entries to drop. pydash returns a dict in
    # each of those cases, and accepts a non-callable predicate.
    if not callable(predicate):
        raise TypeError(f"omit_by needs a callable predicate, got {predicate!r}; use omit for paths")
    if not isinstance(obj, immutables.Map) and not _plain_sequence(obj):
        raise TypeError(f"omit_by needs a Map, a list or a tuple, got {type(obj).__name__}")
    argcount = _getargcount(predicate, maxargs=2)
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
