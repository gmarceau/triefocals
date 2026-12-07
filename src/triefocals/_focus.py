"""``Focus[S, A]``: one value and one location in it, the result of ``at(v)``.

Design: ``proposals/value-bound-focus.md`` (triefocals-4az.52). A ``Focus`` is a thin
frozen wrapper ``(obj, lens)``, not a zipper: every op delegates to the
:class:`~triefocals.Lens` with ``obj`` as the value argument, so it inherits every
semantic of the lens (missing values, ``None`` intermediates, the identity
short-circuit, ``.check`` validation) and walks from the root each time.

* Reads return the focus: ``(at(trips) / s / e).get()`` is ``lens.get(trips)``.
* **Writes return the new root ``S``**, never a new ``Focus``:
  ``self.trips = (at(self.trips) / s / e).update(add, default=Totals(0, 0))``.
* A ``Focus`` is one-shot: it keeps the value it was built from, so after a write
  it still reads the old value (build a new one from the new root).
* ``/`` and ``//`` are the ``Lens`` operators, rebound: ``/`` composes a lens or
  steps into one exact Map key (typed, never parsed), ``//`` appends a raw pydash
  path (untyped focus, ``S`` kept).

* ``merge``/``merge_with`` deep-merge sources (typed ``A``) at the focus
  (triefocals-4az.55): a nested merge without wrapping the source in every level.

Not here yet: bound traversals ``FocusEach`` (V6, triefocals-4az.59), ``.check`` (V5).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Mapping, Sized
from typing import Any, cast, overload

from immutables import Map

from triefocals._merge import Combine, merge, merge_with
from triefocals._optics import Lens, Traversal
from triefocals._paths import PathLike
from triefocals._sentinel import MISSING, NO_DEFAULT
from triefocals._steps import Prop

__all__ = ["Focus"]


def _root_repr(obj: object) -> str:
    """The root elided to its type and size: ``<Map, 2 keys>``, ``<tuple, 3 items>``."""
    name = type(obj).__name__
    if isinstance(obj, Mapping):
        n = len(obj)
        return f"<{name}, {n} key{'' if n == 1 else 's'}>"
    if isinstance(obj, Sized) and not isinstance(obj, str | bytes):
        n = len(obj)
        return f"<{name}, {n} item{'' if n == 1 else 's'}>"
    return f"<{name}>"


@dataclasses.dataclass(frozen=True, slots=True)
class Focus[S, A]:
    """A value ``obj`` (the root, of type ``S``) and a location ``lens`` in it.

    Made by ``at(v)`` (a ``Focus[S, S]`` on ``v``) and narrowed with the same
    operators and builders as a :class:`~triefocals.Lens`::

        leg = at(trips) / "Leyton" / "Waterloo"     # Focus[Trips, Totals]
        leg.get()                                   # KeyError if missing
        trips = leg.update(lambda t: t + trip, default=Totals(0, 0))   # new root

    Each op is the lens op on ``obj``: ``f.get()`` is ``f.lens.get(f.obj)``,
    ``f.set(v)`` is ``f.lens.set(f.obj, v)``, and so on. ``S`` comes from the
    value's declared type, so a PEP 695 alias root is typed (``at(state) / uid`` on
    ``state: State``), unlike ``at[State]``.
    """

    obj: S
    """The root value the focus was built from (never changed by writes)."""

    lens: Lens[S, A]
    """The location, as a reusable unbound lens."""

    # ---- reads

    @overload
    def get(self) -> A: ...
    @overload
    def get[D](self, default: D) -> A | D: ...
    def get(self, default: object = NO_DEFAULT) -> object:
        """The focus: :meth:`Lens.get` on ``obj`` (``KeyError`` when missing and no
        ``default`` is given; ``None`` is a real default)."""
        return self.lens.get(self.obj, default)

    def has(self) -> bool:
        """True when the focus exists in ``obj``: :meth:`Lens.has`."""
        return self.lens.has(self.obj)

    # ---- writes: each returns the new root

    def set(self, v: A) -> S:
        """The new root with the focus replaced by ``v``: :meth:`Lens.set`.

        Returns ``obj`` itself when ``v`` is the current value."""
        return self.lens.set(self.obj, v)

    @overload
    def update(self, f: Callable[[A], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, f: Callable[[A, Any], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, f: Callable[[A, Any, Any], A], *, default: A = ...) -> S: ...
    def update(self, f: Callable[..., Any], *, default: Any = NO_DEFAULT) -> S:
        """The new root with the focus replaced by ``f(old)``: :meth:`Lens.update`
        (``f`` called by arity; a missing leaf needs ``default=``, else ``KeyError``)."""
        return self.lens.update(self.obj, f, default=default)

    def unset(self) -> S:
        """The new root without the focus: :meth:`Lens.unset` (missing -> ``obj``
        itself; the root itself can't be unset -> ``TypeError``)."""
        return self.lens.unset(self.obj)

    @overload
    def pop(self) -> tuple[A, S]: ...
    @overload
    def pop[D](self, default: D) -> tuple[A | D, S]: ...
    def pop(self, default: object = NO_DEFAULT) -> tuple[Any, S]:
        """``(value, new_root)``: :meth:`Lens.pop` on ``obj``, one walk.

        ``entry, self.m = (at(self.m) / id).pop()``. Missing -> ``KeyError`` unless
        ``default`` is given, then ``(default, obj)`` with ``obj`` itself."""
        return self.lens.pop(self.obj, default)

    def merge(self, *sources: A) -> S:
        """The new root with ``sources`` deep-merged into the focus, left to right.

        Present focus: :func:`~triefocals.merge` of the focus value with the sources
        (same rules: families, identity, ``TypeError`` for a source that can't be
        merged into the focus as a whole). Missing (or ``None``) focus: the sources
        are folded left to right, the first one placed as is (what ``tf.merge`` does
        for a missing or ``None`` key), and missing intermediates are created as for
        :meth:`set`.
        No sources: ``obj`` itself.

        Sources are typed ``A``, so a ``dict`` literal into a ``Map`` focus is a
        type error: spell partial sources as the focus type (fewer keys).
        Same as ``tf.merge(obj, src)`` with ``src`` wrapped in every level above
        the focus, without the wrapping::

            follows = (at(state) / uid / "follows").merge(Map({other: True}))
        """
        return self._merge(sources, lambda cur, rest: merge(cur, *rest), none_is_missing=True)

    def merge_with(self, *sources: A, combine: Combine) -> S:
        """:meth:`merge` under :func:`~triefocals.merge_with`'s collision rule
        ``combine(dest_value, src_value)``; a missing focus folds the sources with it.

        A ``None`` focus is a value, as a ``None`` at a key is for ``tf.merge_with``:
        ``combine(None, first_source)`` is called, then the rest are folded in the
        same way they would be at that key."""

        def fold(cur: A, rest: tuple[A, ...]) -> A:
            if cur is None:  # fold as tf.merge_with does at a key holding None
                slot: Map[int, A | None] = Map({0: None})
                return cast("A", merge_with(slot, *(Map({0: s}) for s in rest), combine=combine)[0])
            return merge_with(cur, *rest, combine=combine)

        return self._merge(sources, fold, none_is_missing=False)

    def _merge(
        self, sources: tuple[A, ...], fold: Callable[[A, tuple[A, ...]], A], *, none_is_missing: bool
    ) -> S:
        if not sources:
            return self.obj
        cur: object = self.lens.get(self.obj, MISSING)
        if cur is MISSING or (none_is_missing and cur is None):  # tf.merge replaces a None
            new = fold(sources[0], sources[1:])
        else:
            new = fold(cast("A", cur), sources)
        return self.lens.set(self.obj, new)

    # ---- operators (the Lens operators, rebound)

    @overload
    def __truediv__[B](self, other: Lens[A, B]) -> Focus[S, B]: ...
    @overload
    def __truediv__[K, V](self: Focus[S, Map[K, V]], other: K) -> Focus[S, V]: ...
    def __truediv__(self, other: object) -> Focus[S, Any]:
        """``f / lens`` composes (``lens.then``); ``f / k`` steps into one exact Map
        key (``lens.key(k)``, never parsed), typed on a ``Map[K, V]`` focus.

        A ``Traversal`` on the right is a bound traversal (``FocusEach``), which
        arrives with V6: ``NotImplementedError`` until then.
        """
        if isinstance(other, Traversal):
            raise NotImplementedError("a Focus / Traversal (FocusEach) arrives with V6")
        lens: Any = self.lens  # the runtime split is Lens.__truediv__'s: optic composes, else key
        return Focus(self.obj, lens / other)

    def __floordiv__(self, p: PathLike) -> Focus[S, Any]:
        """``f // "a.b[0]"`` appends a raw pydash path (untyped focus, ``S`` kept);
        anything but ``str``/``int``/``list`` -> ``TypeError``."""
        if isinstance(p, str | int | list):
            return Focus(self.obj, self.lens.path(p))
        raise TypeError(
            f"focus // needs a raw path (str/int/list); got {p!r}; an optic or key goes through /"
        )

    # ---- builders (the Lens builders, rebound)

    def key[K, V](self: Focus[S, Map[K, V]], k: K) -> Focus[S, V]:
        """:meth:`Lens.key`: one exact key (also for a key that is itself an optic)."""
        return Focus(self.obj, self.lens.key(k))

    def index[T](self: Focus[S, tuple[T, ...]], i: int) -> Focus[S, T]:
        """:meth:`Lens.index`: element ``i`` of a tuple focus."""
        return Focus(self.obj, self.lens.index(i))

    def field[B](self, f: Callable[[A], B]) -> Focus[S, B]:
        """:meth:`Lens.field`: what ``f`` reads, recorded at build time."""
        return Focus(self.obj, self.lens.field(f))

    def attr(self, name: str) -> Focus[S, Any]:
        """:meth:`Lens.attr`: attribute ``name`` (untyped)."""
        return Focus(self.obj, self.lens.attr(name))

    def path(self, p: PathLike, /) -> Focus[S, Any]:
        """:meth:`Lens.path`: a raw pydash path (untyped), same as ``//``."""
        return Focus(self.obj, self.lens.path(p))

    def then[B](self, other: Lens[A, B]) -> Focus[S, B]:
        """:meth:`Lens.then`: compose an unbound lens, same as ``/``."""
        return Focus(self.obj, self.lens.then(other))

    def __repr__(self) -> str:
        """``at(<Map, 2 keys>) / 'A' / 'B'``: the root elided to its type and size."""
        parts = [f"at({_root_repr(self.obj)})"]
        for step in self.lens.steps:
            if isinstance(step, Prop):
                parts.append(f".index({step.key!r})" if step.seq else f" / {step.key!r}")
            else:
                parts.append(f" / {step!r}")
        return "".join(parts)


def focus_root[S](v: S) -> Focus[S, S]:
    """``at(v)``: the identity location on ``v`` (``root`` kept for symmetry with ``at[T]``)."""
    return Focus(v, cast("Lens[S, S]", Lens((), root=type(v))))
