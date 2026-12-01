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

from collections.abc import Hashable, Iterable, Iterator

from triefocals._sentinel import Missing


def lookup(obj: object, key: Hashable) -> object | Missing:
    """The value at ``key`` in ``obj``, or ``MISSING``.

    ``pydash.helpers.base_get(obj, key, default=MISSING)``, guarded so that a
    ``MISSING`` or ``None`` ``obj`` returns ``MISSING`` (instead of ``getattr`` on the
    sentinel). Inherits pydash's rules: ``int(key)`` fallback for string keys on
    sequences and dicts, ``getattr`` for namedtuples and plain objects, restricted
    dunder keys. A negative index past the start raises ``IndexError`` as in pydash.
    """
    raise NotImplementedError


def resolve_key(obj: object, key: Hashable) -> Hashable:
    """The key that :func:`lookup` actually hit, so writes (``set_``, ``update`` and
    ``unset`` alike) go to the same slot. This diverges from pydash, which writes
    a second key ``'0'`` next to ``0`` and whose ``unset`` does nothing.

    ``base_get`` doesn't report it: ``"0"`` reads index/key ``0`` via the ``int``
    fallback. Returns ``int(key)`` when only the fallback hits, else ``key``
    (including when nothing hits: a new key is written as given).
    """
    raise NotImplementedError


def store(obj: object, key: Hashable, value: object) -> object:
    """A copy of ``obj`` with ``key`` set to ``value`` (see the module table).

    ``list``/``tuple``: ``int(key)`` past the end pads with ``None`` (pydash
    ``base_set`` rule). ``obj`` ``MISSING`` -> ``KeyError`` (a parent that could not be
    created). ``str``/``bytes``/unsupported -> ``TypeError``. Never mutates ``obj``.
    """
    raise NotImplementedError


def delete(obj: object, key: Hashable) -> object:
    """A copy of ``obj`` without ``key``; ``obj`` itself when ``key`` is absent.

    Sequences drop the element (later elements shift down). Fields of a dataclass,
    namedtuple or other fixed-shape object can't be removed -> ``TypeError``.
    """
    raise NotImplementedError


def entries(obj: object) -> Iterator[tuple[Hashable, object]]:
    """``(key, value)`` pairs of a collection, in order (``pydash.helpers.iterator``).

    Used by the traversal steps (V6). ``str``/``bytes`` -> ``TypeError`` (pydash
    would iterate the characters); arbitrary objects -> ``TypeError`` (no
    ``__dict__`` fallback).
    """
    raise NotImplementedError


def rebuild(obj: object, updates: Iterable[tuple[Hashable, object]]) -> object:
    """``obj`` with many keys replaced at once; ``DELETE`` values drop the entry.

    One rebuild for N updates (``Map.mutate()``/``finish()``, one dict/list copy,
    one tuple rebuild). Returns ``obj`` itself when every new value ``is`` the old
    one and nothing is deleted. Used by the traversal steps (V6).
    """
    raise NotImplementedError


def empty(seq: bool) -> object:
    """The container to create for a missing/``None`` intermediate:
    ``()`` when the next token is an index (``seq``), else ``immutables.Map()``."""
    raise NotImplementedError
