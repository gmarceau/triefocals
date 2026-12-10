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

import contextlib
import contextvars
import copy
import dataclasses
from collections.abc import Callable, Hashable, Iterable, Iterator, Mapping, Sequence
from typing import Any, cast

import immutables
from pydantic import BaseModel
from pydash.helpers import _raise_if_restricted_key, base_get

from triefocals._sentinel import DELETE, MISSING, Missing

_TEXT = (str, bytes, bytearray)

_base_get: Callable[..., object] = base_get  # pydash is untyped
_check_restricted: Callable[..., None] = _raise_if_restricted_key

_fallback_default = True
"""The process-wide int-key fallback setting (:func:`set_int_key_fallback`)."""

_fallback_override: contextvars.ContextVar[bool | None] = contextvars.ContextVar(
    "triefocals_int_key_fallback", default=None
)
"""The scoped override (:func:`int_key_fallback`); ``None`` defers to the default.
A ContextVar, so an override is local to its thread / asyncio task: a new thread
starts with no override and sees the process-wide default."""


def int_key_fallback_enabled() -> bool:
    """Whether string keys fall back to ``int(key)`` here and now: the innermost
    :func:`int_key_fallback` override, else the :func:`set_int_key_fallback` default."""
    override = _fallback_override.get()
    return _fallback_default if override is None else override


def set_int_key_fallback(enabled: bool) -> None:
    """Turn the int-key fallback on or off, for the whole process.

    The fallback is pydash's, and it is on at first. With it, a string segment that is
    not found as a string key is tried again as an `int`: `"a.0"` and `["a", "0"]` reach
    an existing int key `0`, or element `0` of a sequence, and a write goes to that same
    slot.

    Turned off, a string segment looks up that string key and nothing else. `"a.0"` no
    longer reaches element `0`: write `"a[0]"`. A write goes to the key as written, and
    writing a string key into a `list` or a `tuple` raises `TypeError`.

    Guide: [A string segment that falls back to an int
    key](guide/02-paths.md#a-string-segment-that-falls-back-to-an-int-key).

    Args:
        enabled: `True` for pydash's behavior, `False` for exact keys only.
    """
    # An int_key_fallback block overrides this default inside it.
    global _fallback_default
    _fallback_default = bool(enabled)


@contextlib.contextmanager
def int_key_fallback(enabled: bool) -> Iterator[None]:
    """Turn the int-key fallback on or off inside a `with` block.

    The same switch as [`set_int_key_fallback`][triefocals.set_int_key_fallback], which
    describes the two settings, for the length of a block. Blocks nest, and leaving a
    block restores the setting that was there before. The setting belongs to the current
    thread or asyncio task.

    Every operation that follows a path obeys it: the functions, a lens, a `Focus`, and
    the `Map` methods of `triefocals.patch`. [`merge`][triefocals.merge] and
    [`merge_with`][triefocals.merge_with] always match keys exactly.

    Guide: [A string segment that falls back to an int
    key](guide/02-paths.md#a-string-segment-that-falls-back-to-an-int-key).

    Args:
        enabled: `True` for pydash's behavior, `False` for exact keys only.

    Example:
        ```python
        from immutables import Map

        from triefocals import get, int_key_fallback

        m = Map({7: "x"})
        assert get(m, "7") == "x"  # "7" falls back to the int key 7

        with int_key_fallback(False):
            assert get(m, "7", default=None) is None
        ```
    """
    # The override lives in a ContextVar; the previous setting is restored on exit,
    # exception or not.
    token = _fallback_override.set(bool(enabled))
    try:
        yield
    finally:
        _fallback_override.reset(token)


def _exact_get(obj: object, key: Hashable) -> object | Missing:
    """``base_get`` without the ``int(key)`` fallback: same dispatch (dict by
    ``.get``, other Mapping/Sequence by item, namedtuples and plain objects by item
    then ``getattr``, restricted dunder keys -> ``KeyError``)."""
    if isinstance(obj, dict):
        return cast("dict[Hashable, object]", obj).get(key, MISSING)
    try:
        return cast(Any, obj)[key]  # type: ignore[no-any-return]
    except Exception:
        pass
    if isinstance(obj, (Mapping, Sequence)) and not _is_namedtuple(obj):
        return MISSING
    _check_restricted(key)
    try:
        return cast(object, getattr(obj, cast(str, key)))
    except Exception:
        return MISSING


def _str_index(obj: object, key: Hashable) -> bool:
    """A non-int key into a list/tuple with the fallback off: it never hits."""
    return (
        isinstance(obj, (list, tuple))
        and not _is_namedtuple(obj)
        and not isinstance(key, int)
        and not int_key_fallback_enabled()
    )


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


def _writable_field(obj: object, key: Hashable) -> str:
    """:func:`_field_name`, checked against the record's fields before
    ``copy.replace``/``_replace``, so the stdlib's own message for an unknown or
    ``init=False`` field never leaks. A pydantic model knows its field names
    (not aliases), and any name when ``extra="allow"`` (it lands in
    ``__pydantic_extra__``). Other records (only ``__replace__``) are not
    checked."""
    name = _field_name(obj, key)
    if _is_namedtuple(obj):
        known = name in getattr(obj, "_fields")
    elif dataclasses.is_dataclass(obj):
        by_name = {f.name: f for f in dataclasses.fields(obj)}
        if name in by_name and not by_name[name].init:
            raise TypeError(
                f"cannot write key {key!r} into {type(obj).__name__}:"
                " the field is declared with init=False and can't be replaced"
            )
        known = name in by_name
    elif isinstance(obj, BaseModel):
        known = name in type(obj).model_fields or obj.model_config.get("extra") == "allow"
    else:
        known = True
    if not known:
        raise TypeError(f"cannot write key {key!r} into {type(obj).__name__}: no such field")
    return name


def _cant_write(obj: object, key: Hashable) -> TypeError:
    return TypeError(f"cannot write key {key!r} into {type(obj).__name__}")


def _rebuild_tuple(obj: tuple[Any, ...], items: list[Any]) -> tuple[Any, ...]:
    return tuple(items) if type(obj) is tuple else type(obj)(items)


def lookup(obj: object, key: Hashable) -> object | Missing:
    """The value at ``key`` in ``obj``, or ``MISSING``.

    ``pydash.helpers.base_get(obj, key, default=MISSING)``, guarded so that a
    ``MISSING`` or ``None`` ``obj`` returns ``MISSING`` (instead of ``getattr`` on the
    sentinel). Inherits pydash's rules: ``int(key)`` fallback for string keys on
    sequences and dicts (only while :func:`int_key_fallback_enabled`), ``getattr``
    for namedtuples and plain objects, restricted dunder keys (``KeyError``). An
    index out of range either way, negative included, is ``MISSING``.
    """
    if obj is MISSING or obj is None:
        return MISSING
    if not int_key_fallback_enabled():
        return _exact_get(obj, key)
    return _base_get(obj, key, default=MISSING)


def resolve_key(obj: object, key: Hashable) -> Hashable:
    """The key that :func:`lookup` actually hit, so writes (``set_``, ``update`` and
    ``unset`` alike) go to the same slot. This diverges from pydash, which writes
    a second key ``'0'`` next to ``0`` and whose ``unset`` does nothing.

    ``base_get`` doesn't report it: ``"0"`` reads index/key ``0`` via the ``int``
    fallback. Returns ``int(key)`` when only the fallback hits, else ``key``
    (including when nothing hits: a new key is written as given). With the
    fallback off, always ``key``.
    """
    if isinstance(key, int) or obj is MISSING or obj is None or not int_key_fallback_enabled():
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


def store(obj: object, key: Hashable, value: object, *, pad: bool = True) -> object:
    """A copy of ``obj`` with ``key`` set to ``value`` (see the module table).

    ``list``/``tuple``: a non-int key with the int-key fallback off ->
    ``TypeError``; ``int(key)`` past the end pads with ``None`` (pydash
    ``base_set`` rule; raw paths) when ``pad``, else only ``int(key) == len``
    appends and anything further -> ``IndexError`` (typed steps); a negative index
    past the start -> ``IndexError``. ``obj``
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
    if _str_index(obj, key):
        raise TypeError(
            f"cannot write key {key!r} into {type(obj).__name__}: not an int index"
            " (the int-key fallback is off)"
        )
    if isinstance(obj, list):
        new = copy.copy(obj)
        _set_index(new, key, value, pad)
        return new
    if isinstance(obj, tuple) and not _is_namedtuple(obj):
        items = list(obj)
        _set_index(items, key, value, pad)
        return _rebuild_tuple(obj, items)
    if _replaceable(obj):
        return copy.replace(cast(Any, obj), **{_writable_field(obj, key): value})
    raise _cant_write(obj, key)


def _set_index(items: list[Any], key: Hashable, value: object, pad: bool = True) -> None:
    """``items[int(key)] = value`` in place, padding with ``None`` past the end
    (without ``pad``: appending at ``len`` only, ``IndexError`` further)."""
    i = int(cast(Any, key))
    if i > len(items) and not pad:
        raise IndexError(
            f"index {i} is past the end of a sequence of length {len(items)}: a typed"
            " write appends at len only (no None padding; raw paths pad)"
        )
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
        raise TypeError(f"cannot delete key {key!r} from {type(obj).__name__}")
    if _str_index(obj, key):
        return obj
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
        return copy.replace(cast(Any, obj), **{_writable_field(obj, k): v for k, v in changed})
    raise _cant_write(obj, changed[0][0])


def empty(seq: bool) -> object:
    """The container to create for a missing/``None`` intermediate:
    ``()`` when the next token is an index (``seq``), else ``immutables.Map()``."""
    return () if seq else immutables.Map()
