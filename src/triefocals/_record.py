"""``.field(lambda u: u.addr.city)``: record attribute/item access into ``Prop`` steps.

:func:`record` calls the user's function once, at build time, on a recording
proxy (:class:`_Recorder`). The proxy only supports attribute access
(``x.name``) and subscripting (``x[k]``); each access returns a new proxy with
one more step:

* ``x.name`` -> ``Prop("name")`` (written via ``copy.replace`` on records, see
  ``_containers.store``);
* ``x[k]`` with an ``int`` ``k`` (not ``bool``) -> ``Prop(k, seq=True)``: an index,
  so a missing parent is created as a tuple and repr prints ``[k]``. On a
  ``Map[int, V]`` whose holder may be missing, use ``.key(k)`` instead;
* ``x[k]`` with any other hashable ``k`` -> ``Prop(k)``; an unhashable ``k`` or a
  slice -> :class:`FieldRecordError`.

Every other protocol raises :class:`FieldRecordError` at build time: calls,
arithmetic and bitwise operators (normal, reflected and in-place), comparisons,
``bool`` (so ``a or b`` / ``x if c else y`` can't silently pick a branch),
``len``, ``iter`` (also blocks the legacy ``__getitem__`` iteration protocol),
``in``, ``hash``, ``int``/``float``/``index``, ``str``/``format``/``bytes``,
``setattr``/``delattr``/``setitem``/``delitem``. Dunder attribute lookups raise
``AttributeError`` (so ``copy``/``pickle``/``inspect`` probes fail normally rather
than being recorded). Returning anything that isn't a proxy (``lambda u: 3``),
or the untouched root proxy (``lambda u: u``), also raises.

Known limits: an attribute literally named like the proxy's own slot can't be
recorded; side effects in the function run once, against the proxy.
"""

from collections.abc import Callable
from typing import Any

from triefocals._steps import Prop

__all__ = ["FieldRecordError", "record"]


class FieldRecordError(TypeError):
    """A ``.field()`` function did something other than ``x.attr`` / ``x[key]``
    access, or didn't return the accessed value. Raised at build time."""


class _Recorder:
    """The proxy passed to ``.field`` functions. Holds the steps recorded so far.

    Implemented by triefocals-4az.7; see the module docstring for the protocol.
    """

    __slots__ = ("_tf_steps",)

    _tf_steps: tuple[Prop, ...]


def record(fn: Callable[[Any], object]) -> tuple[Prop, ...]:
    """The ``Prop`` steps ``fn`` reads, recorded by calling it on a proxy.

    >>> record(lambda u: u.users["bob"].tags[0])
    (Prop(key='users', seq=False), Prop(key='bob', seq=False), Prop(key='tags', seq=False), Prop(key=0, seq=True))

    Raises :class:`FieldRecordError` for anything but attribute/item access, for a
    non-proxy return value, and when nothing was accessed.
    """
    raise NotImplementedError
