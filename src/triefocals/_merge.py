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
    """A copy of ``obj`` with each source deep-merged into it, left to right.

    pydash ``merge``, but pure: ``obj`` and the sources are never mutated. At each
    key of a source, against the destination value at the same key:

    * mapping into mapping (``Map``/``dict``, in any combination): merged key by key;
    * sequence into sequence (``list``/``tuple``, in any combination): merged
      index by index (source element ``i`` merges into destination element ``i``;
      extra source elements are appended, extra destination elements kept);
    * mapping into a record (namedtuple, dataclass, ``__replace__``): merged field
      by field (``TypeError`` for a key that is not a field). A namedtuple's
      positions name its fields too; keys naming one field (``0`` and ``'a'``)
      are one key, the last one in the source winning;
    * anything else, ``None`` included on either side: the source value replaces
      the destination value (a record source is a value too: it replaces).

    The destination's container type wins where both sides have a container
    (``Map`` merged with a ``dict`` stays a ``Map``); a source value placed where
    the destination had nothing is shared as is, like ``set_`` (a ``dict`` source
    subtree stays a ``dict``). Untouched subtrees are shared, and a merge that
    changes nothing returns ``obj`` itself. Keys match exactly (``'0'`` is not
    ``0``).

    Top level: ``obj`` ``None`` returns ``None`` and ``None`` sources are skipped
    (both as pydash). A source that can't be merged into ``obj`` as a whole (a
    scalar, a callable, a list into a ``Map``) raises ``TypeError``, as does a
    non-container ``obj``. Sources of ``obj``'s static type keep it; any other
    source makes the result ``object`` (a partial source, a ``dict`` into a ``Map``:
    ``cast`` it back when every key of it fits).

    Iterative, so arbitrarily deep data merges without ``RecursionError``.
    See :func:`merge_with` for a parametric collision rule.

    >>> merge(Map(a=Map(b=1, c=2), xs=(1, 2, 3)), Map(a=Map(b=9), xs=(7,))) == Map(
    ...     a=Map(b=9, c=2), xs=(7, 2, 3)
    ... )
    True
    """
    return _fold(obj, sources, None)


@overload
def merge_with[S](obj: S, /, *sources: S, combine: Combine) -> S: ...
@overload
def merge_with(obj: object, /, *sources: object, combine: Combine) -> object: ...  # type: ignore[overload-cannot-match]
def merge_with(obj: object, /, *sources: object, combine: Combine) -> object:
    """A copy of ``obj`` with each source deep-merged into it under ``combine``.

    :func:`merge`, except that a collision which would not deep-merge takes
    ``combine(dest_value, src_value)`` instead of the source value: a sequence
    into a sequence (which :func:`merge` merges element by element — under
    ``combine`` the callable owns the whole pair), a record source, mismatched
    families, scalars, ``str``/``None`` leaves. Mapping into mapping and mapping into a
    record still deep-merge, and a source key the destination lacks still places
    the source value as is: ``combine`` is a collision rule, not consulted for
    those. It is total on the collisions it owns — there is no escape hatch back
    to :func:`merge`'s replacing rule (the default there *is* "replace", exactly
    what a callable takes over). ``combine`` returning the destination value
    itself means "unchanged", so a ``merge_with`` that changes nothing returns
    ``obj`` itself, and untouched subtrees are shared as in :func:`merge`.

    Top level: as :func:`merge` — ``obj`` ``None`` -> ``None``, ``None`` sources
    skipped, a source that can't be merged into ``obj`` as a whole ->
    ``TypeError``; ``combine`` is not consulted there (no key). Iterative, like
    :func:`merge`.

    >>> merge_with(Map(words=(1,)), Map(words=(2,)), combine=lambda d, s: (*d, *s)) == Map(words=(1, 2))
    True
    >>> merge_with(Map(a=Map(x=1)), Map(a=Map(x=2, y=3)), combine=lambda d, s: d + s) == Map(a=Map(x=3, y=3))
    True
    """
    return _fold(obj, sources, combine)
