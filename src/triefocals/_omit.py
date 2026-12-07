"""``omit``/``omit_by``: pydash-style batch delete, pure.

``omit(obj, *paths)`` is the persistent counterpart of ``pydash.omit`` (lodash
``_.omit``): ``obj`` without every given path, in one call. ``omit_by(obj, pred)`` is
``pydash.omit_by``: ``obj`` without the top-level entries ``pred`` flags.

Engine: the raw paths and all-``Prop`` lenses of one call are grouped by key,
like a trie, and walked once, so every container on a shared prefix is rebuilt
once. In a mapping or record the group of one key holds the rest of every path
through it, and a path *ending* at the key removes it whatever the others say
(removing a parent wins over its children). In a sequence the paths run in
argument order, each index resolved after the previous removals shifted the
elements down, exactly as pydash's one-``unset``-after-another does. Other optics
(a ``Check``/``Custom`` step, a traversal) are applied with their own ``unset`` at
their place in the argument order.
"""

import copy
from collections.abc import Callable, Hashable, Sized
from typing import Any, cast, overload

import immutables
from pydash import helpers as _pydash_helpers

from triefocals import _containers
from triefocals._containers import _index_in, _is_namedtuple, _rebuild_tuple
from triefocals._engine import Ctx, over
from triefocals._optics import _UNSET_EMPTY, Lens, Traversal
from triefocals._paths import PathLike, parse
from triefocals._sentinel import DELETE, MISSING
from triefocals._steps import Prop

__all__ = ["omit", "omit_by"]

_callit = cast("Callable[..., object]", _pydash_helpers.callit)
_getargcount = cast("Callable[..., int]", _pydash_helpers.getargcount)

type _Props = tuple[Prop, ...]
type _Optic = Lens[Any, Any] | Traversal[Any, Any]
type OmitArg = PathLike | tuple[Any, ...] | Lens[Any, Any] | Traversal[Any, Any]
"""One positional argument of :func:`omit`: a path, a lens or traversal, or a
``list``/``tuple`` of them (several paths, flattened one level like pydash)."""


def _flatten(args: tuple[object, ...]) -> list[object]:
    """pydash ``flatten(properties)``: a ``list``/``tuple`` argument is several paths."""
    out: list[object] = []
    for a in args:
        if isinstance(a, (list, tuple)):
            out.extend(a)
        else:
            out.append(a)
    return out


def _compile(p: object) -> _Props | _Optic:
    """A path's steps when it is all ``Prop`` (trie-able), else the optic itself."""
    if isinstance(p, (Lens, Traversal)):
        steps = p.steps
        if not all(type(s) is Prop for s in steps):
            return p
        props = cast("_Props", steps)
    else:
        props = parse(cast("PathLike", p))
    if not props:
        raise TypeError(_UNSET_EMPTY)
    return props


@overload
def omit[T](obj: list[T] | tuple[T, ...], *paths: OmitArg) -> Any: ...
@overload
def omit[S](obj: S, *paths: PathLike | tuple[Any, ...] | Lens[S, Any] | Traversal[S, Any]) -> S: ...
def omit(obj: object, *paths: OmitArg) -> object:
    """A copy of ``obj`` without the given paths, in one call (pydash ``omit``).

    Each path is anything :func:`~triefocals.unset` takes: a raw path (``str``,
    ``int``, token ``list``), a :class:`~triefocals.Lens` or a traversal. Like
    pydash, a ``list``/``tuple`` *argument* is several paths, flattened one level:
    ``omit(m, ["a", "c"])`` removes ``a`` and ``c``; spell a token path inside it,
    ``omit(m, [["a", "b"]])``. Deep paths are removed (``omit(m, "a.b", "d")``).

    The rules of :func:`~triefocals.unset` apply to each path: a missing path is a
    no-op, writes go to the slot the read hit, a record field can't be removed
    (``TypeError``), and the empty path is a ``TypeError``. Untouched subtrees are
    shared, and the result is ``obj`` itself when nothing was removed. A parent
    and its child together remove the parent, and a duplicate key path removes
    once. Each container is rebuilt once, however many paths go through it, and
    any depth works (no recursion).

    Sequences, as pydash: removing an element shifts the later ones down, and
    several indexes into one sequence apply in argument order, each after the
    previous shift: ``omit(Map(a=(1, 2, 3, 4)), "a.0", "a.3") == Map(a=(2, 3, 4))``
    (so a duplicate index removes two elements).
    When ``obj`` itself is a ``list``/``tuple`` and every path is one token,
    pydash returns a dict of the remaining indices; triefocals returns the
    persistent analogue, an ``immutables.Map`` (``omit([1, 2, 3, 4], 0, 3) ==
    Map({1: 2, 2: 3})``), even when nothing is removed. With a deeper path the
    sequence stays a sequence. That is why the static return type is ``Any`` for
    a sequence ``obj``; ``obj``'s own type otherwise.

    >>> omit(Map(a=Map(b=1, c=2), d=3), "a.b", "d")
    immutables.Map({'a': immutables.Map({'c': 2})})
    """
    compiled = [_compile(p) for p in _flatten(paths)]
    if isinstance(obj, (list, tuple)) and all(
        not isinstance(c, (Lens, Traversal)) and len(c) == 1 for c in compiled
    ):
        obj = immutables.Map(enumerate(obj))
    run: list[_Props] = []
    for c in compiled:
        if isinstance(c, (Lens, Traversal)):
            obj = _omit_run(obj, run)
            run = []
            obj = c.unset(obj)
        else:
            run.append(c)
    return _omit_run(obj, run)


def _omit_run(obj: object, paths: list[_Props]) -> object:
    if not paths:
        return obj
    if len(paths) == 1:  # one path: the iterative unset engine (any depth)
        new = over(paths[0], obj, lambda old, key, parent: DELETE, Ctx(create=False))
        return obj if new is DELETE else new
    return _omit(obj, paths)


type _Plan = tuple[list[Hashable], list[tuple[Hashable, object, list[_Props]]]]
"""``(removed slots, descents)``: each descent is ``(slot, child, rests)``."""


def _is_seq(node: object) -> bool:
    return isinstance(node, (list, tuple)) and not _is_namedtuple(node)


def _plan(node: object, paths: list[_Props]) -> _Plan:
    """What ``paths`` (each non-empty) do at ``node``: slots to remove, children to enter.

    Mapping or record: group by the slot each first token hits in ``node``; a
    path ending at a slot removes it and drops the descents into it. Sequence:
    the paths run in argument order, each index read after the previous removals
    shifted the elements; a slot is an element's *original* position, so the
    descents into one element group together whatever was removed in between.
    """
    removed: dict[Hashable, None] = {}  # ordered set
    descents: dict[Hashable, list[_Props]] = {}
    if _is_seq(node):
        alive = list(range(len(cast("Sized", node))))  # original positions still there
        for p in paths:
            i = _index_in(alive, p[0].key)
            if i is None:
                continue
            if len(p) == 1:
                removed[alive.pop(i)] = None
            else:
                descents.setdefault(alive[i], []).append(p[1:])
    else:
        for p in paths:
            k = _containers.resolve_key(node, p[0].key)
            if len(p) == 1:
                removed[k] = None
            else:
                descents.setdefault(k, []).append(p[1:])
    tasks: list[tuple[Hashable, object, list[_Props]]] = []
    for k, rests in descents.items():
        if k in removed:
            continue
        child = _containers.lookup(node, k)
        if child is not MISSING and child is not None:
            tasks.append((k, child, rests))
    return list(removed), tasks


def _build(node: object, removed: list[Hashable], results: dict[Hashable, object]) -> object:
    """``node`` with ``removed`` slots dropped and ``results`` stored, rebuilt once."""
    if not _is_seq(node):
        return _containers.rebuild(node, [*((k, DELETE) for k in removed), *results.items()])
    seq = cast("list[Any] | tuple[Any, ...]", node)
    if not removed and all(v is seq[cast(int, i)] for i, v in results.items()):
        return node
    gone = set(removed)
    items = [results.get(i, x) for i, x in enumerate(seq) if i not in gone]
    if isinstance(seq, list):
        new = copy.copy(seq)
        new[:] = items
        return new
    return _rebuild_tuple(seq, items)


def _omit(root: object, paths: list[_Props]) -> object:
    """``root`` without ``paths``: a post-order walk on an explicit stack (any depth)."""
    # frame: (node, removed, tasks, results); results[slot] is the new child
    removed, tasks = _plan(root, paths)
    stack: list[tuple[object, list[Hashable], list[tuple[Hashable, object, list[_Props]]], dict[Hashable, object]]]
    stack = [(root, removed, tasks, {})]
    while True:
        node, removed, tasks, results = stack[-1]
        if len(results) < len(tasks):
            _slot, child, rests = tasks[len(results)]
            stack.append((child, *_plan(child, rests), {}))
            continue
        stack.pop()
        new = _build(node, removed, results)
        if not stack:
            return new
        parent_tasks, parent_results = stack[-1][2], stack[-1][3]
        parent_results[parent_tasks[len(parent_results)][0]] = new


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
    3], is_int) == Map({1: "x"})``). Unlike pydash, ``predicate`` must be callable
    (``TypeError`` otherwise): pass paths to :func:`omit`.

    >>> omit_by(Map(a=1, b="2", c=3), lambda v: isinstance(v, int))
    immutables.Map({'b': '2'})
    """
    if not callable(predicate):
        raise TypeError(f"omit_by needs a callable predicate, got {predicate!r}; use omit for paths")
    argcount = _getargcount(predicate, maxargs=2)
    if isinstance(obj, (list, tuple)):
        return immutables.Map(
            (i, v) for i, v in enumerate(obj) if not _callit(predicate, v, i, argcount=argcount)
        )
    drop = [
        (k, DELETE)
        for k, v in _containers.entries(obj)
        if _callit(predicate, v, k, argcount=argcount)
    ]
    return _containers.rebuild(obj, drop)
