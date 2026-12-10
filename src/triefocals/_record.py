"""``.field(lambda u: u.addr.city)``: record attribute/item access into ``Prop`` steps.

:func:`record` calls the user's function once, at build time, on a recording
proxy (:class:`_Recorder`). The proxy only supports attribute access
(``x.name``) and subscripting (``x[k]``); each access returns a new proxy with
one more step:

* ``x.name`` -> ``Prop("name", record=True)`` (written via ``copy.replace`` on
  records, see ``_containers.store``; a missing parent can't be created, so a
  write through it raises ``KeyError``);
* ``x[k]`` with an ``int`` ``k`` (not ``bool``) -> ``Prop(k, seq=True,
  subscript=True)``: an index, so repr prints ``[k]``;
* ``x[k]`` with any other hashable ``k`` -> ``Prop(k, subscript=True)``; an
  unhashable ``k`` or a slice -> :class:`FieldRecordError`.

A subscript doesn't say whether its parent is a ``Map``, a ``dict``, a ``list`` or
a fixed tuple, so, like an attribute, a missing (or ``None``) parent is created only
from a type form (``at[T]``) and is a ``KeyError`` without one (soundness-audit S3);
``/ k``, ``.key`` and ``.index`` create it as before.

Every other protocol raises :class:`FieldRecordError` at build time: calls,
arithmetic and bitwise operators (normal, reflected and in-place), comparisons,
``bool`` (so ``a or b`` / ``x if c else y`` can't silently pick a branch),
``len``, ``iter`` (also blocks the legacy ``__getitem__`` iteration protocol),
``in``, ``hash``, ``int``/``float``/``index``, ``str``/``format``/``bytes``,
``setattr``/``delattr``/``setitem``/``delitem``. Dunder attribute lookups raise
``AttributeError`` (so ``copy``/``pickle``/``inspect`` probes fail normally rather
than being recorded). Returning anything that isn't a proxy (``lambda u: 3``)
also raises.

The untouched root proxy (``lambda u: u``) records zero steps: :func:`record` returns
``()`` and ``Lens.field`` gives back the lens it was called on (triefocals-4az.88).

Known limits: an attribute literally named like the proxy's own slot can't be
recorded; side effects in the function run once, against the proxy.

Read-only recordings (triefocals-4az.86.35). The proxy can't tell ``getattr(q, name)``
from ``q.x``: both reach it as one attribute access, but ``getattr`` returns ``Any``,
so the lens would be typed ``Lens[S, Any]`` and a write could store anything. So
:func:`record` also scans ``fn``'s bytecode once: if it calls anything (an opcode
starting with ``CALL``) or loads a dunder attribute, or ``fn`` has no bytecode (a
builtin such as ``operator.attrgetter("x")``), every recorded step gets
``Prop.readonly``: reads work, writes raise ``TypeError``. (``q.__dict__`` and
``vars(q)`` already fail here, at build time: the proxy has no ``__dict__``.)

With zero steps there is nothing to mark: a function that returns its argument
untouched gives back the lens ``.field`` was called on, whatever else it calls.
"""

import dataclasses
import dis
import types
from collections.abc import Callable, Hashable
from typing import Any

from triefocals._steps import Prop

__all__ = ["FieldRecordError", "record"]


class FieldRecordError(TypeError):
    """Raised by `.field` when its function does more than read.

    `.field(f)` calls `f` once, when the lens is built, on a *proxy*: a stand-in object
    that notes each attribute and each subscript that `f` reads. A function that
    compares, computes, loops, calls a method of the value, or returns something other
    than what it read cannot be turned into a path, and `.field` raises this error at
    once, with what it found in the message.

    It is a `TypeError`. See [`Lens.field`][triefocals.Lens.field].

    Guide: [What `.field` refuses](guide/02-paths.md#what-field-refuses).

    Example:
        ```python
        import pytest

        from triefocals import FieldRecordError, at

        with pytest.raises(FieldRecordError):
            at[tuple[int, ...]].field(lambda t: t[0] + 1)
        ```
    """


_ALLOWED = "x.attr and x[key]"


def _describe(steps: tuple[Prop, ...]) -> str:
    """The recorded access chain as source-like text, e.g. ``x.users['yusuf'].tags[0]``."""
    out = "x"
    for p in steps:
        if isinstance(p.key, str) and not p.seq and p.key.isidentifier():
            out += f".{p.key}"
        else:
            out += f"[{p.key!r}]"
    return out


class _Recorder:
    """The proxy passed to ``.field`` functions. Holds the steps recorded so far.

    See the module docstring for the protocol.
    """

    __slots__ = ("_tf_steps",)

    _tf_steps: tuple[Prop, ...]

    def __init__(self, steps: tuple[Prop, ...] = ()) -> None:
        object.__setattr__(self, "_tf_steps", steps)

    def __getattr__(self, name: str) -> "_Recorder":
        # Dunders: let copy/pickle/inspect probes fail normally. ``_tf_steps``: only
        # reached while the slot is unset (e.g. ``copy`` building a blank instance).
        if (name.startswith("__") and name.endswith("__")) or name == "_tf_steps":
            raise AttributeError(name)
        return _Recorder(self._tf_steps + (Prop(name, record=True),))

    def __getitem__(self, key: Hashable) -> "_Recorder":
        if isinstance(key, slice):
            raise FieldRecordError(
                f".field() functions may only use {_ALLOWED}; got a slice on "
                f"{_describe(self._tf_steps)}"
            )
        try:
            hash(key)
        except TypeError:
            raise FieldRecordError(
                f".field() keys must be hashable; got {key!r} on {_describe(self._tf_steps)}"
            ) from None
        seq = isinstance(key, int) and not isinstance(key, bool)
        return _Recorder(self._tf_steps + (Prop(key, seq=seq, subscript=True),))

    def __repr__(self) -> str:
        return f"<.field recorder {_describe(self._tf_steps)}>"


def _refuser(op: str) -> Callable[..., Any]:
    def refuse(self: _Recorder, *args: object, **kwargs: object) -> Any:
        raise FieldRecordError(
            f".field() functions may only use {_ALLOWED}; {_describe(self._tf_steps)} "
            f"was used with {op}"
        )

    refuse.__name__ = op
    return refuse


_REFUSED = (
    # calls, truthiness, containers, hashing, conversions, formatting
    "__call__ __bool__ __len__ __length_hint__ __iter__ __reversed__ __contains__ __hash__ "
    "__index__ __int__ __float__ __complex__ __round__ __trunc__ __floor__ __ceil__ "
    "__str__ __bytes__ __format__ "
    # comparisons
    "__eq__ __ne__ __lt__ __le__ __gt__ __ge__ "
    # unary operators
    "__neg__ __pos__ __abs__ __invert__ "
    # mutation
    "__setattr__ __delattr__ __setitem__ __delitem__ "
    # context managers and async
    "__enter__ __exit__ __aenter__ __aexit__ __await__ __aiter__ __anext__"
).split()
_BINARY = "add sub mul matmul truediv floordiv mod divmod pow lshift rshift and xor or".split()

for _op in _REFUSED + [
    f"__{p}{b}__" for b in _BINARY for p in ("", "r", "i") if not (p == "i" and b == "divmod")
]:
    setattr(_Recorder, _op, _refuser(_op))
del _op


def record(fn: Callable[[Any], object]) -> tuple[Prop, ...]:
    """The ``Prop`` steps ``fn`` reads, recorded by calling it on a proxy.

    >>> record(lambda u: u.users["yusuf"].tags[0])
    (Prop(key='users', seq=False), Prop(key='yusuf', seq=False), Prop(key='tags', seq=False), Prop(key=0, seq=True))

    ``()`` when ``fn`` returns its argument untouched (``lambda u: u``).

    Raises :class:`FieldRecordError` for anything but attribute/item access and for a
    non-proxy return value.
    """
    r = fn(_Recorder())
    if type(r) is not _Recorder:
        raise FieldRecordError(
            f".field() functions must return the accessed value (using only {_ALLOWED}); "
            f"got {type(r).__name__} {r!r}"
        )
    if not r._tf_steps or not _untrusted(fn):
        return r._tf_steps
    name = getattr(fn, "__qualname__", None) or type(fn).__name__
    msg = (
        f"cannot write through .field({name}): its function calls something (getattr, vars, "
        f"...) or reads a dunder, so the recorded path may not be what its type says; "
        f"spell it q.x or q[k]"
    )
    return tuple(dataclasses.replace(p, readonly=msg) for p in r._tf_steps)


def _untrusted(fn: object) -> bool:
    """True when ``fn``'s recording can't be trusted for writes: it has no bytecode,
    or its bytecode (nested code objects included) calls something or loads a dunder
    attribute."""
    code = getattr(fn, "__code__", None)
    return not isinstance(code, types.CodeType) or _calls_or_dunders(code)


def _calls_or_dunders(code: types.CodeType) -> bool:
    for ins in dis.get_instructions(code):
        if ins.opname.startswith("CALL"):
            return True
        if ins.opname in ("LOAD_ATTR", "LOAD_SUPER_ATTR", "LOAD_METHOD") and _is_dunder(ins.argval):
            return True
    return any(isinstance(c, types.CodeType) and _calls_or_dunders(c) for c in code.co_consts)


def _is_dunder(name: object) -> bool:
    return isinstance(name, str) and name.startswith("__") and name.endswith("__")
