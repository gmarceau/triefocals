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
  Through key steps they *are* ``tf.merge``/``tf.merge_with`` on the root with the
  source wrapped in every level above the focus (triefocals-4az.69).

Not here yet: bound traversals ``FocusEach`` (V6, triefocals-4az.59), ``.check`` (V5).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Hashable
from typing import Any, Never, cast, overload

from immutables import Map

from triefocals._containers import lookup, resolve_key
from triefocals import _engine
from triefocals._engine import declared_forms
from triefocals._forms import create
from triefocals._merge import Combine, _mergeable, merge, merge_with
from triefocals._optics import Lens, Traversal, UseFieldForAFixedTuple, _OnlyAny
from triefocals._paths import PathLike
from triefocals._repr import render_focus
from triefocals._sentinel import MISSING, NO_DEFAULT
from triefocals._steps import Prop

__all__ = ["Focus"]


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
    ``state: State``), as is ``at[State](state)``.
    """

    obj: S
    """The root value the focus was built from (never changed by writes)."""

    lens: Lens[S, A]
    """The location, as a reusable unbound lens."""

    # ---- reads

    @overload
    def get(self) -> A: ...
    @overload
    def get[D](self, *, default: D) -> A | D: ...
    def get(self, *, default: object = NO_DEFAULT) -> object:
        """The focus: :meth:`Lens.get` on ``obj`` (``KeyError`` when missing and no
        ``default`` is given; ``None`` is a real default). The default covers any
        missing segment, not only the leaf; for a default on the leaf only,
        ``.get()`` the prefix focus first, so that a missing prefix raises."""
        return self.lens.get(self.obj, default=default)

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
    def update(self, f: Callable[[A, Hashable | None], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, f: Callable[[A, Hashable | None, object], A], *, default: A = ...) -> S: ...
    def update(self, f: Callable[..., Any], *, default: Any = NO_DEFAULT) -> S:
        """The new root with the focus replaced by ``f(old)``: :meth:`Lens.update`
        (``f`` called by arity; a missing leaf needs ``default=``, else ``KeyError``)."""
        return self.lens.update(self.obj, f, default=default)

    def unset(self) -> S:
        """The new root without the focus: :meth:`Lens.unset` (missing -> ``obj``
        itself; the root itself can't be unset -> ``TypeError``). The removal rule
        uses the focus's form: ``at[T](v)`` declares ``T``, while ``at(v)``'s bare
        ``type(v)`` doesn't, so a ``dict``/``tuple`` root refuses (``TypeError``)."""
        return self.lens.unset(self.obj)

    @overload
    def pop(self) -> tuple[A, S]: ...
    @overload
    def pop[D](self, *, default: D) -> tuple[A | D, S]: ...
    def pop(self, *, default: object = NO_DEFAULT) -> tuple[Any, S]:
        """``(value, new_root)``: :meth:`Lens.pop` on ``obj``, one walk.

        ``entry, self.m = (at(self.m) / id).pop()``. Missing -> ``KeyError`` unless
        ``default`` is given, then ``(default, obj)`` with ``obj`` itself. What
        :meth:`unset` refuses raises ``TypeError``, ``default`` or not."""
        return self.lens.pop(self.obj, default=default)

    def merge(self, *sources: A) -> S:
        """The new root with ``sources`` deep-merged into the focus, left to right.

        Through key steps (see :meth:`merge_with`) this is exactly
        ``tf.merge(obj, *wrapped)``, each source wrapped in a ``Map`` for every key
        above the focus, so every :func:`~triefocals.merge` rule applies at the focus
        as at any key: a present focus is merged with the sources (or replaced by a
        source it can't merge with), a missing or ``None`` focus takes the first
        source as is and folds the rest into it, and a missing or ``None`` level
        above the focus takes the wrapped rest of the path. No sources: ``obj``
        itself, as is a merge that changes nothing.

        Sources are typed ``A``, so a ``dict`` literal into a ``Map`` focus is a
        type error: spell partial sources as the focus type (fewer keys)::

            follows = (at(state) / uid / "follows").merge(Map({other: True}))

        Through ``.attr`` (or a ``.field`` function that calls something) it raises
        ``TypeError``, as every write there does.
        """
        _engine.check_writable(self.lens.steps)
        keys = self._wrapped_keys()
        if keys is None:
            return self._merge_at_focus(sources, merge)
        # The wrapped sources are Maps, not S; the result has the type of obj (each
        # source is an A placed at the focus).
        return cast("S", merge(self.obj, *(_wrap(s, keys) for s in sources)))

    def merge_with(self, *sources: A, combine: Combine) -> S:
        """:meth:`merge` under :func:`~triefocals.merge_with`'s collision rule
        ``combine(dest_value, src_value)``.

        Through key steps this is exactly ``tf.merge_with(obj, *wrapped,
        combine=combine)``, so ``combine`` sees what it would see at a key: a
        ``None`` focus gives ``combine(None, first_source)``, and a ``None`` level
        above the focus gives ``combine(None, <Map of the remaining levels>)``.
        ``combine`` is trusted to agree with its static type: it is only called
        with two values of the static type at its position, and its result is
        written there.

        Key steps are ``/ k``, ``.key``, ``.field`` and raw-path tokens
        other than an index, through mappings and records (which a wrapping
        ``Map`` merges into key by key) or missing / ``None`` levels, except that
        a wrapping ``Map`` stands for a missing / ``None`` level only where
        :meth:`set` would create a ``Map()`` there: never under an attribute step
        (attribute access in ``.field``) or where the declared type is
        not a ``Map``. Any other lens (``.index``, ``Lens.of``, ``.check``, a key
        step into a tuple, or such a level) is merged at the focus instead, by the
        same at-a-key rules (the focus value in a one-key ``Map``), and missing or
        ``None`` levels above it are created as for :meth:`set` (so a missing
        record parent is created from its declared type, or raises ``KeyError``,
        as :meth:`set` does)."""
        _engine.check_writable(self.lens.steps)
        keys = self._wrapped_keys()
        if keys is None:
            return self._merge_at_focus(sources, lambda obj, *srcs: merge_with(obj, *srcs, combine=combine))
        return cast("S", merge_with(self.obj, *(_wrap(s, keys) for s in sources), combine=combine))

    def _wrapped_keys(self) -> list[Hashable] | None:
        """The keys a source is wrapped in, or ``None`` when the lens is not made of
        key steps through levels a ``Map`` merges into (see :meth:`merge_with`).

        Keys are resolved against ``obj`` the way the lens resolves them (``"0"``
        hits an existing int key ``0``), so the merge lands where ``get`` reads."""
        keys: list[Hashable] = []
        node: object = self.obj
        steps = self.lens.steps
        forms = declared_forms(self.lens.root, steps)
        for i, step in enumerate(steps):
            if not isinstance(step, Prop) or step.seq:
                return None
            if node is MISSING or node is None:
                # A wrapping Map stands for this level only where set would create a
                # Map() too; otherwise merge at the focus, where set creates the
                # declared value (a record) or refuses the same way.
                try:
                    made = create(self.lens.root if i == 0 else forms[i - 1], step, None)
                except (KeyError, TypeError):
                    return None
                if not isinstance(made, Map):
                    return None
            elif not _mergeable(node, Map()):
                return None
            keys.append(resolve_key(node, step.key))
            node = lookup(node, step.key)
        return keys

    def _merge_at_focus(self, sources: tuple[A, ...], merger: Callable[..., Map[int, Any]]) -> S:
        """The merge for lenses that are not all key steps: ``merger`` (``tf.merge``
        or ``tf.merge_with``) at key ``0`` of a one-key ``Map`` holding the focus (an
        empty one when the focus is missing), so the focus follows the at-a-key
        rules as through key steps, then :meth:`Lens.set` writes it back."""
        if not sources:
            return self.obj
        cur: object = self.lens.get(self.obj, default=MISSING)
        slot: Map[int, Any] = Map() if cur is MISSING else Map({0: cur})
        return self.lens.set(self.obj, merger(slot, *(Map({0: s}) for s in sources))[0])

    # ---- operators (the Lens operators, rebound)

    @overload
    def __truediv__[B](self, other: Lens[Never, B]) -> Focus[Any, B]: ...
    @overload
    def __truediv__[B](self, other: Lens[A, B]) -> Focus[S, B]: ...
    @overload
    def __truediv__[K, V](self: Focus[S, Map[K, V]], other: K) -> Focus[S, V]: ...
    @overload
    def __truediv__[T1, T2](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2]], other: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3]], other: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4]], other: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4, T5](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4, T5]], other: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4, T5, T6](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4, T5, T6]], other: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4, T5, T6, T7](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4, T5, T6, T7]], other: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4, T5, T6, T7, T8](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4, T5, T6, T7, T8]], other: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[E](self: Focus[S, tuple[E, ...]], other: int) -> Focus[S, E]: ...
    def __truediv__(self, other: object) -> Focus[S, Any] | UseFieldForAFixedTuple:
        """``f / lens`` composes (``lens.then``); ``f / k`` steps into one exact item
        (``lens.getitem(k)``, never parsed), typed on a ``Map[K, V]`` or
        ``tuple[E, ...]`` focus. Un-hinted: see :meth:`Lens.__truediv__`.

        A ``Traversal`` on the right is a bound traversal (``FocusEach``), which
        arrives with V6: ``NotImplementedError`` until then.
        """
        if isinstance(other, Traversal):
            raise NotImplementedError("a Focus / Traversal (FocusEach) arrives with V6")
        lens: Any = self.lens  # the runtime split is Lens.__truediv__'s: optic composes, else key
        return Focus(self.obj, lens / other)

    def __floordiv__(self, p: PathLike) -> Focus[Any, Any]:
        """``f // "a.b[0]"`` appends a raw pydash path (untyped: ``Focus[Any, Any]``);
        anything but ``str``/``int``/``list`` -> ``TypeError``."""
        if isinstance(p, str | int | list):
            return Focus(self.obj, self.lens.path(p))
        raise TypeError(
            f"focus // needs a raw path (str/int/list); got {p!r}; an optic or key goes through /"
        )

    # ---- builders (the Lens builders, rebound)

    @overload
    def getitem[K, V](self: Focus[S, Map[K, V]], k: K) -> Focus[S, V]: ...
    @overload
    def getitem[T1, T2](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4, T5](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4, T5]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4, T5, T6](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4, T5, T6]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4, T5, T6, T7](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4, T5, T6, T7]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4, T5, T6, T7, T8](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4, T5, T6, T7, T8]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[E](self: Focus[S, tuple[E, ...]], k: int) -> Focus[S, E]: ...
    def getitem(self, k: Hashable) -> Focus[S, Any] | UseFieldForAFixedTuple:
        """:meth:`Lens.getitem`: one item of a Map or tuple focus, same as ``/ k``."""
        lens: Any = self.lens
        return Focus(self.obj, lens.getitem(k))

    def key[K, V](self: Focus[S, Map[K, V]], k: K) -> Focus[S, V]:
        """:meth:`Lens.key`: one exact key (also for a key that is itself an optic)."""
        return Focus(self.obj, self.lens.key(k))

    @overload
    def index(self: Focus[S, _OnlyAny], i: int) -> Focus[S, Any]: ...
    @overload
    def index[T1](self: Focus[S, tuple[T1]], i: int) -> Focus[S, T1]: ...
    @overload
    def index[T1, T2](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4, T5](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4, T5]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4, T5, T6](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4, T5, T6]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4, T5, T6, T7](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4, T5, T6, T7]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4, T5, T6, T7, T8](  # type: ignore[overload-overlap]
        self: Focus[S, tuple[T1, T2, T3, T4, T5, T6, T7, T8]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T](self: Focus[S, tuple[T, ...]], i: int) -> Focus[S, T]: ...
    def index(self, i: int) -> Focus[S, Any] | UseFieldForAFixedTuple:
        """:meth:`Lens.index`: element ``i`` of a tuple focus."""
        lens: Any = self.lens
        return Focus(self.obj, lens.index(i))

    def field[B](self, f: Callable[[A], B]) -> Focus[S, B]:
        """:meth:`Lens.field`: what ``f`` reads, recorded at build time."""
        return Focus(self.obj, self.lens.field(f))

    def attr(self, name: str) -> Focus[S, Any]:
        """:meth:`Lens.attr`: attribute ``name``, read-only (focus ``Any``; writes
        raise ``TypeError``)."""
        return Focus(self.obj, self.lens.attr(name))

    def path(self, p: PathLike, /) -> Focus[Any, Any]:
        """:meth:`Lens.path`: a raw pydash path (untyped), same as ``//``."""
        return Focus(self.obj, self.lens.path(p))

    @overload
    def then[B](self, other: Lens[Never, B]) -> Focus[Any, B]: ...
    @overload
    def then[B](self, other: Lens[A, B]) -> Focus[S, B]: ...
    def then(self, other: Lens[Any, Any]) -> Focus[Any, Any]:
        """:meth:`Lens.then`: compose an unbound lens, same as ``/``."""
        return Focus(self.obj, self.lens.then(other))

    def __repr__(self) -> str:
        """``at(<value>)`` plus the lens's segments (``_repr.render_focus``):
        ``at(Map({'A': Map({'B': 1})})).path('A.B')``; the value on one line, elided
        with ``...`` when large. Never raises."""
        return render_focus(self)


def _wrap(src: object, keys: list[Hashable]) -> object:
    """``src`` wrapped in a ``Map`` for every key, outermost first."""
    for k in reversed(keys):
        src = Map({k: src})
    return src


def focus_root[S](v: S) -> Focus[S, S]:
    """``at(v)``: the identity location on ``v`` (``root`` kept for symmetry with ``at[T]``)."""
    return Focus(v, cast("Lens[S, S]", Lens((), root=type(v))))
