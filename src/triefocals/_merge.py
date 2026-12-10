"""``merge``/``merge_with``: pydash-style deep merge, pure and iterative.

Kept apart from the path engine: ``merge`` takes no path, it walks the sources.
``merge_with`` is the same walk with a callable taking over the collisions
:func:`merge` would resolve by replacing.
It reuses the container primitives of :mod:`triefocals._containers` but looks keys
up *exactly* (no pydash ``int(key)`` fallback): merge keys come from a source
container, not from a parsed path, so ``'0'`` and ``0`` are different keys.

Families (the container-equivalence principle: merging ``Map``/``tuple`` data gives
the same result as merging the thawed ``dict``/``list`` data, frozen back):

* mapping: ``immutables.Map``, ``dict`` (and subclasses);
* sequence: ``list``, plain ``tuple`` (and non-namedtuple subclasses);
* record (destination only): namedtuple, dataclass, anything with ``__replace__``;
* everything else (``str``/``bytes``, scalars, ``None``, other objects): a leaf.
"""

import copy
from collections.abc import Callable, Hashable, Iterator, Mapping
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, cast, overload

import immutables

from triefocals._containers import (
    _TEXT,
    _field_name,
    _is_namedtuple,
    _rebuild_tuple,
    _exact_get,
    _replaceable,
    _set_index,
)
from triefocals._sentinel import MISSING, Missing

__all__ = ["merge", "merge_with"]

type Combine = Callable[[Any, Any], Any]
"""The ``merge_with`` collision rule: ``combine(dest_value, src_value) -> new value``.

Called for every source key whose destination value is present but does not
deep-merge with it (see :func:`merge_with`). Values are ``Any`` because the merge
domain is dynamically typed (``merge`` takes ``object`` sources); return the
destination value itself to mean "unchanged" (identity is preserved by
:func:`merge_with`, it does not need ``is`` equality of results)."""


class _Kind(Enum):
    MAPPING = auto()
    SEQUENCE = auto()
    RECORD = auto()


def _kind(obj: object) -> _Kind | None:
    if isinstance(obj, (immutables.Map, dict)):
        return _Kind.MAPPING
    if isinstance(obj, _TEXT):
        return None
    if isinstance(obj, list) or (isinstance(obj, tuple) and not _is_namedtuple(obj)):
        return _Kind.SEQUENCE
    if _replaceable(obj):
        return _Kind.RECORD
    return None


def _mergeable(dest: object, src: object) -> bool:
    """True when ``src`` is merged into ``dest`` key by key (else ``src`` replaces it).

    Same family (mapping + mapping, sequence + sequence), or a record destination
    with a mapping source (field-wise). A record *source* is a value: it replaces.
    """
    dk, sk = _kind(dest), _kind(src)
    if sk is None or sk is _Kind.RECORD or dk is None:
        return False
    return dk is sk or (dk is _Kind.RECORD and sk is _Kind.MAPPING)


def _entries(dest: object, src: object) -> Iterator[tuple[Hashable, object]]:
    """``src``'s entries, keyed as ``dest`` stores them (see :func:`_field_key`).

    Into a record, keys naming one field (a namedtuple position and its name)
    collapse to one entry, the last one in ``src`` order winning, as a ``dict``
    built from the field-named pairs would.
    """
    if isinstance(src, Mapping):
        pairs = iter(cast("Mapping[Hashable, object]", src).items())
    else:
        pairs = iter(enumerate(cast("list[object] | tuple[object, ...]", src)))
    if _kind(dest) is not _Kind.RECORD:
        return pairs
    return iter({_field_key(dest, k): v for k, v in pairs}.items())


def _field_key(dest: object, key: Hashable) -> str:
    """The field of record ``dest`` that ``key`` names (a field name, or a
    namedtuple position), looked up exactly (no ``int(key)`` fallback, whatever
    :func:`int_key_fallback` says); ``TypeError`` if there is none."""
    try:
        name: str | None = _field_name(dest, key)
    except (TypeError, IndexError):
        name = None
    if name is None or _exact_get(dest, name) is MISSING:
        raise TypeError(f"cannot merge key {key!r} into {type(dest).__name__}: no such field")
    return name


def _get(dest: object, key: Hashable) -> object | Missing:
    """The value at ``key`` in ``dest``, exact key match, or ``MISSING``.

    A record's ``key`` is a field name already checked by :func:`_field_key`."""
    if isinstance(dest, (immutables.Map, dict)):
        return cast("Mapping[Hashable, object]", dest).get(key, MISSING)
    if isinstance(dest, (list, tuple)) and not _is_namedtuple(dest):
        i = cast(int, key)
        return dest[i] if i < len(dest) else MISSING
    return _exact_get(dest, key)


def _rebuild(dest: object, updates: list[tuple[Hashable, object]]) -> object:
    """``dest`` with ``updates`` written, exact keys; ``dest`` itself if nothing changed."""
    changed = [(k, v) for k, v in updates if _get(dest, k) is not v]
    if not changed:
        return dest
    if isinstance(dest, immutables.Map):
        with dest.mutate() as mm:
            for k, v in changed:
                mm[k] = v
            return mm.finish()
    if isinstance(dest, dict):
        d = copy.copy(dest)
        for k, v in changed:
            d[k] = v
        return d
    if isinstance(dest, (list, tuple)) and not _is_namedtuple(dest):
        items = list(dest)
        for k, v in changed:
            _set_index(items, k, v)
        if isinstance(dest, list):
            new = copy.copy(dest)
            new[:] = items
            return new
        return _rebuild_tuple(dest, items)
    return copy.replace(cast(Any, dest), **{cast(str, k): v for k, v in changed})


@dataclass
class _Frame:
    dest: object
    entries: Iterator[tuple[Hashable, object]]
    key: Hashable  # where the result goes in the parent frame
    updates: list[tuple[Hashable, object]] = field(default_factory=list[tuple[Hashable, object]])


def _merge2(dest: object, src: object, combine: Combine | None = None) -> object:
    """``src`` deep-merged into ``dest`` (assumes ``_mergeable(dest, src)``).

    Iterative (an explicit stack, not recursion), so depth is bounded by memory,
    not by the interpreter recursion limit.

    With ``combine`` (``merge_with``): a source key whose destination value is
    present but is not deep-merged with it takes ``combine(dv, sv)`` instead of
    ``sv``. Only mapping-into-mapping and mapping-into-record still deep-merge;
    a sequence pair, which :func:`merge` would merge index by index, goes to
    ``combine`` instead. A missing destination key always takes the source value.
    """
    stack = [_Frame(dest, _entries(dest, src), None)]
    while True:
        top = stack[-1]
        for k, sv in top.entries:
            dv = _get(top.dest, k)
            # Deep walk: a collision merge's rules recurse into. With combine,
            # only mappings (into a mapping or a record) qualify; everything
            # else the callable decides.
            deep = dv is not MISSING and _mergeable(dv, sv) and (
                combine is None or _kind(sv) is _Kind.MAPPING
            )
            if deep:
                stack.append(_Frame(dv, _entries(dv, sv), k))
                break
            if dv is MISSING or combine is None:
                top.updates.append((k, sv))
            else:
                top.updates.append((k, combine(dv, sv)))
        else:
            stack.pop()
            new = _rebuild(top.dest, top.updates)
            if not stack:
                return new
            stack[-1].updates.append((top.key, new))


def _fold(obj: object, sources: tuple[object, ...], combine: Combine | None) -> object:
    """The shared ``merge``/``merge_with`` driver: fold the sources left to right."""
    if obj is None:
        return obj
    out: object = obj
    for src in sources:
        if src is None:
            continue
        if not _mergeable(out, src):
            raise TypeError(f"cannot merge {type(src).__name__} into {type(out).__name__}")
        out = _merge2(out, src, combine)
    return out


# Typed overload first: sources of ``obj``'s type keep ``S``. Otherwise ``object``,
# not ``Any``: an ``Any`` fallback would silently accept a mismatched source under an
# assignment context (sound-creation.md F3).
@overload
def merge[S](obj: S, /, *sources: S) -> S: ...
@overload
def merge(obj: object, /, *sources: object) -> object: ...  # type: ignore[overload-cannot-match]
def merge(obj: object, /, *sources: object) -> object:
    """Deep-merge sources into an object and return the new object.

    The sources are merged one after another, left to right. Neither `obj` nor a source
    is changed, and a merge that changes nothing returns `obj` itself. At each key of a
    source, what happens depends on the two values that meet:

    - A mapping into a mapping is merged key by key. A `Map` and a `dict` both count, in
      any mix.
    - A sequence into a sequence is merged index by index. A `list` and a `tuple` both
      count. Source elements past the end are appended, and destination elements past
      the end of the source are kept.
    - A mapping into a *record* (a dataclass, a namedtuple, or anything with
      `__replace__`) is merged field by field.
    - Anything else replaces the destination value, and so does `None` on either side.

    Where both sides hold a container, the destination's kind of container is kept: a
    `Map` merged with a `dict` stays a `Map`. A source value placed where the
    destination had nothing is placed as it is, so a `dict` source can leave a plain
    `dict` inside a `Map`. Keys match exactly: `"0"` is not `0`.

    Guide: [`merge`](guide/05-merge-omit.md#merge).

    Args:
        obj: The destination. `None` gives `None`.
        *sources: What to merge in. A `None` source is skipped. When every source has
            the type of `obj`, mypy keeps that type for the result; otherwise the result
            is typed `object`.

    Returns:
        The new object.

    Raises:
        TypeError: A source cannot be merged into `obj` as a whole, such as a number or
            a `list` into a `Map`; `obj` is not a container; or a source key names no
            field of the record it meets.

    Example:
        ```python
        from immutables import Map

        from triefocals import merge

        defaults = Map(theme=Map(color="blue", size=12), tags=("a", "b", "c"))
        mine = Map(theme=Map(color="red"), tags=("z",))
        assert merge(defaults, mine) == Map(theme=Map(color="red", size=12), tags=("z", "b", "c"))
        ```
    """
    # A namedtuple's positions name its fields too; keys naming one field (0 and 'a')
    # are one key, the last one in the source winning. A record source is a value: it
    # replaces. Top-level None handling is pydash's. Iterative, so arbitrarily deep
    # data merges without RecursionError.
    return _fold(obj, sources, None)


@overload
def merge_with[S](obj: S, /, *sources: S, combine: Combine) -> S: ...
@overload
def merge_with(obj: object, /, *sources: object, combine: Combine) -> object: ...  # type: ignore[overload-cannot-match]
def merge_with(obj: object, /, *sources: object, combine: Combine) -> object:
    """Deep-merge sources into an object, with your own rule for collisions.

    This is [`merge`][triefocals.merge], except where a source value meets a destination
    value and the two would not deep-merge. There `merge` lets the source win, and
    `merge_with` stores `combine(dest_value, src_value)`.

    `combine` decides for two plain values, for two values of different kinds, and for
    two sequences, which `merge` would merge index by index. It is not asked about a
    mapping into a mapping or a mapping into a record, which still deep-merge, nor about
    a key that the destination lacks, which takes the source value as it is.

    Guide: [`merge_with`: say what a collision
    does](guide/05-merge-omit.md#merge_with-say-what-a-collision-does).

    Args:
        obj: The destination. `None` gives `None`.
        *sources: What to merge in, left to right. A `None` source is skipped.
        combine: Called as `combine(dest_value, src_value)`; its result is stored.
            Return the destination value itself to say that nothing changes.

    Returns:
        The new object; `obj` itself when nothing changed.

    Raises:
        TypeError: A source cannot be merged into `obj` as a whole, as in
            [`merge`][triefocals.merge].

    Example:
        ```python
        from immutables import Map

        from triefocals import merge_with

        totals = Map(apples=3, tags=("fruit",))
        more = Map(apples=2, pears=1, tags=("fresh",))
        assert merge_with(totals, more, combine=lambda d, s: d + s) == Map(
            apples=5, pears=1, tags=("fruit", "fresh")
        )
        ```
    """
    # combine is total on the collisions it owns: there is no escape hatch back to
    # merge's replacing rule (the default there *is* "replace", exactly what a callable
    # takes over). At the top level combine is not consulted (no key). Iterative, like
    # merge.
    return _fold(obj, sources, combine)
