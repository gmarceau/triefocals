"""Per-container persistent read/write primitives.

The only module that knows concrete container types. Nothing here mutates its
input: persistent containers are rebuilt, plain ``dict``/``list`` are shallow-copied
(copy-on-write, subclass type preserved).

| container                         | write                                   | delete                 |
|-----------------------------------|-----------------------------------------|------------------------|
| ``immutables.Map``                | ``Map.set``                             | ``Map.delete``         |
| ``dict`` (and subclasses)         | ``copy.copy`` then ``c[k] = v``         | copy then ``del``      |
| ``list``                          | copy, pad with ``None`` past the end    | copy then ``del``      |
| plain ``tuple``                   | rebuild, pad with ``None`` past the end | rebuild without it     |
| namedtuple                        | ``_replace``                            | ``TypeError``          |
| dataclass / has ``__replace__``   | ``copy.replace``                        | ``TypeError``          |
| ``str`` / ``bytes`` / other       | ``TypeError``                           | ``TypeError``          |
"""

import copy
from collections.abc import Callable, Hashable, Iterable, Iterator, Mapping, Sequence
from typing import Any, cast

import immutables
from pydash.helpers import base_get

from triefocals._sentinel import DELETE, MISSING, Missing

_TEXT = (str, bytes, bytearray)

_base_get: Callable[..., object] = base_get  # pydash is untyped


def _is_namedtuple(obj: object) -> bool:
    return isinstance(obj, tuple) and hasattr(obj, "_fields")


def _replaceable(obj: object) -> bool:
    """A fixed-shape record: namedtuple, dataclass, or anything with ``__replace__``."""
    return hasattr(type(obj), "__replace__")


def _field_name(obj: object, key: Hashable) -> str:
    """The field ``key`` names on a record (int keys index a namedtuple's fields)."""
    if _is_namedtuple(obj) and isinstance(key, int) and not isinstance(key, bool):
        fields: tuple[str, ...] = getattr(obj, "_fields")
        return fields[key]
    if not isinstance(key, str):
        raise TypeError(f"cannot write key {key!r} on {type(obj).__name__}: not a field name")
    return key


def _cant_write(obj: object, key: Hashable) -> TypeError:
    return TypeError(f"cannot write key {key!r} into {type(obj).__name__}")


def _rebuild_tuple(obj: tuple[Any, ...], items: list[Any]) -> tuple[Any, ...]:
    return tuple(items) if type(obj) is tuple else type(obj)(items)


def lookup(obj: object, key: Hashable) -> object | Missing:
    """The value at ``key`` in ``obj``, or ``MISSING``.

    ``pydash.helpers.base_get(obj, key, default=MISSING)``, guarded so that a
    ``MISSING`` or ``None`` ``obj`` returns ``MISSING`` (instead of ``getattr`` on the
    sentinel). Inherits pydash's rules: ``int(key)`` fallback for string keys on
    sequences and dicts, ``getattr`` for namedtuples and plain objects, restricted
    dunder keys (``KeyError``). An index out of range either way, negative included,
    is ``MISSING``.
    """
    if obj is MISSING or obj is None:
        return MISSING
    return _base_get(obj, key, default=MISSING)


def resolve_key(obj: object, key: Hashable) -> Hashable:
    """The key that :func:`lookup` actually hit, so writes (``set_``, ``update`` and
    ``unset`` alike) go to the same slot. This diverges from pydash, which writes
    a second key ``'0'`` next to ``0`` and whose ``unset`` does nothing.

    ``base_get`` doesn't report it: ``"0"`` reads index/key ``0`` via the ``int``
    fallback. Returns ``int(key)`` when only the fallback hits, else ``key``
    (including when nothing hits: a new key is written as given).
    """
    if isinstance(key, int) or obj is MISSING or obj is None:
        return key
    if lookup(obj, key) is MISSING:
        return key
    try:
        ikey = int(cast(Any, key))
    except (TypeError, ValueError):
        return key
    if isinstance(obj, Mapping):
        return key if key in obj else ikey
    if isinstance(obj, Sequence):
        try:
            obj[cast(Any, key)]
        except Exception:
            return ikey
    return key


def store(obj: object, key: Hashable, value: object) -> object:
    """A copy of ``obj`` with ``key`` set to ``value`` (see the module table).

    ``list``/``tuple``: ``int(key)`` past the end pads with ``None`` (pydash
    ``base_set`` rule); a negative index past the start -> ``IndexError``. ``obj``
    ``MISSING`` -> ``KeyError`` (a parent that could not be created).
    ``str``/``bytes``/unsupported -> ``TypeError``. Never mutates ``obj``.
    """
    if obj is MISSING:
        raise KeyError(key)
    if isinstance(obj, immutables.Map):
        return obj.set(key, value)
    if isinstance(obj, dict):
        d = copy.copy(obj)
        d[key] = value
        return d
    if isinstance(obj, _TEXT):
        raise _cant_write(obj, key)
    if isinstance(obj, list):
        new = copy.copy(obj)
        _set_index(new, key, value)
        return new
    if isinstance(obj, tuple) and not _is_namedtuple(obj):
        items = list(obj)
        _set_index(items, key, value)
        return _rebuild_tuple(obj, items)
    if _replaceable(obj):
        return copy.replace(cast(Any, obj), **{_field_name(obj, key): value})
    raise _cant_write(obj, key)


def _set_index(items: list[Any], key: Hashable, value: object) -> None:
    """``items[int(key)] = value`` in place, padding with ``None`` past the end."""
    i = int(cast(Any, key))
    if i >= len(items):
        items.extend([None] * (i - len(items)))
        items.append(value)
    else:
        items[i] = value


def _index_in(items: Sequence[object], key: Hashable) -> int | None:
    """``int(key)`` normalized to ``0 <= i < len``, or ``None`` if out of range."""
    try:
        i = int(cast(Any, key))
    except (TypeError, ValueError):
        return None
    if i < 0:
        i += len(items)
    return i if 0 <= i < len(items) else None


def delete(obj: object, key: Hashable) -> object:
    """A copy of ``obj`` without ``key``; ``obj`` itself when ``key`` is absent.

    Sequences drop the element (later elements shift down). Fields of a dataclass,
    namedtuple or other fixed-shape object can't be removed -> ``TypeError``.
    """
    if obj is MISSING or obj is None:
        return obj
    if isinstance(obj, immutables.Map):
        return obj.delete(key) if key in obj else obj
    if isinstance(obj, dict):
        if key not in obj:
            return obj
        d = copy.copy(obj)
        del d[key]
        return d
    if isinstance(obj, _TEXT):
        raise TypeError(f"cannot delete from {type(obj).__name__}")
    if isinstance(obj, list):
        i = _index_in(obj, key)
        if i is None:
            return obj
        new = copy.copy(obj)
        del new[i]
        return new
    if isinstance(obj, tuple) and not _is_namedtuple(obj):
        i = _index_in(obj, key)
        if i is None:
            return obj
        return _rebuild_tuple(obj, [*obj[:i], *obj[i + 1 :]])
    if lookup(obj, key) is MISSING:
        return obj
    raise TypeError(f"cannot remove field {key!r} from {type(obj).__name__}")


def entries(obj: object) -> Iterator[tuple[Hashable, object]]:
    """``(key, value)`` pairs of a collection, in order (``pydash.helpers.iterator``).

    Used by the traversal steps (V6). Mappings yield their items, sequences
    (namedtuples included) ``enumerate``. ``str``/``bytes`` -> ``TypeError`` (pydash
    would iterate the characters); arbitrary objects -> ``TypeError`` (no
    ``__dict__`` fallback).
    """
    if isinstance(obj, Mapping):
        return iter(obj.items())
    if isinstance(obj, Sequence) and not isinstance(obj, _TEXT):
        return iter(enumerate(obj))
    raise TypeError(f"cannot iterate the entries of {type(obj).__name__}")


def rebuild(obj: object, updates: Iterable[tuple[Hashable, object]]) -> object:
    """``obj`` with many keys replaced at once; ``DELETE`` values drop the entry.

    One rebuild for N updates (``Map.mutate()``/``finish()``, one dict/list copy,
    one tuple rebuild). Returns ``obj`` itself when every new value ``is`` the old
    one and nothing is deleted. Used by the traversal steps (V6). Sequence keys
    refer to positions in ``obj`` (deletes don't shift later updates).
    """
    def effective(k: Hashable, v: object) -> bool:
        old = lookup(obj, k)
        return old is not MISSING if v is DELETE else v is not old

    changed = [(k, v) for k, v in updates if effective(k, v)]
    if not changed:
        return obj
    if isinstance(obj, immutables.Map):
        with obj.mutate() as mm:
            for k, v in changed:
                if v is DELETE:
                    del mm[k]
                else:
                    mm[k] = v
            return mm.finish()
    if isinstance(obj, dict):
        d = copy.copy(obj)
        for k, v in changed:
            if v is DELETE:
                del d[k]
            else:
                d[k] = v
        return d
    if isinstance(obj, _TEXT):
        raise _cant_write(obj, changed[0][0])
    if isinstance(obj, list) or (isinstance(obj, tuple) and not _is_namedtuple(obj)):
        items = list(obj)
        drop: set[int] = set()
        for k, v in changed:
            if v is DELETE:
                i = _index_in(obj, k)
                assert i is not None  # filtered above: present
                drop.add(i)
            else:
                _set_index(items, k, v)
        items = [x for i, x in enumerate(items) if i not in drop]
        if isinstance(obj, list):
            new = copy.copy(obj)
            new[:] = items
            return new
        return _rebuild_tuple(obj, items)
    if _replaceable(obj):
        for k, v in changed:
            if v is DELETE:
                raise TypeError(f"cannot remove field {k!r} from {type(obj).__name__}")
        return copy.replace(cast(Any, obj), **{_field_name(obj, k): v for k, v in changed})
    raise _cant_write(obj, changed[0][0])


def empty(seq: bool) -> object:
    """The container to create for a missing/``None`` intermediate:
    ``()`` when the next token is an index (``seq``), else ``immutables.Map()``."""
    return () if seq else immutables.Map()
