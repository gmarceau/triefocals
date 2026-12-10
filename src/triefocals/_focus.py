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
    """A lens with its value already attached.

    `at(v)` starts a `Focus` on the value `v`, and the steps of a
    [`Lens`][triefocals.Lens] narrow it: `/`, `//`, `.key`, `.index`, `.field`. Then a
    read returns the focus, and a write returns the new `v`, the whole value and not a
    new `Focus`. Use it to update one value right where it lives; build a lens with
    `at[T]` when you want a path to keep and reuse.

    A `Focus` keeps the value it was built from. After a write it still reads the old
    value: start a new one from the value the write returned.

    Each method is the method of the same name on the lens, applied to `obj`:
    `focus.set(x)` is `focus.lens.set(focus.obj, x)`.

    Guide: [Updating a value where it lives: `at(v)`](guide/04-focus.md).

    Example:
        ```python
        from immutables import Map

        from triefocals import at

        trips: Map[str, Map[str, int]] = Map(Leyton=Map(Waterloo=2))

        leg = at(trips) / "Leyton" / "Waterloo"  # a Focus
        assert leg.get() == 2

        trips = leg.update(lambda n: n + 1)  # the new trips, not a Focus
        assert trips == Map(Leyton=Map(Waterloo=3))
        assert leg.get() == 2  # leg still holds the old value
        ```
    """

    obj: S
    """The whole value the `Focus` was built from. A write does not change it."""

    lens: Lens[S, A]
    """The same spot as a lens, with no value attached, to keep and reuse."""

    # ---- reads

    @overload
    def get(self) -> A: ...
    @overload
    def get[D](self, *, default: D) -> A | D: ...
    def get(self, *, default: object = NO_DEFAULT) -> object:
        """Read the focus.

        See [`Lens.get`][triefocals.Lens.get].

        Args:
            default: What to return when the focus is missing. It covers the whole path,
                not only its last step. `None` is a real default.

        Returns:
            The focus, an `A`; or `A | D` when you pass a default of type `D`.

        Raises:
            KeyError: The focus is missing and no `default` was given. The message is
                the lens, so it names the path.
        """
        return self.lens.get(self.obj, default=default)

    def has(self) -> bool:
        """Tell whether the focus exists.

        See [`Lens.has`][triefocals.Lens.has].

        Returns:
            `True` when [`get`][triefocals.Focus.get] would find the focus. A `None`
            there counts as present.
        """
        return self.lens.has(self.obj)

    # ---- writes: each returns the new root

    def set(self, v: A) -> S:
        """Build the new whole value, with the focus replaced.

        Missing levels on the way are created, as [`Lens.set`][triefocals.Lens.set]
        creates them. `at(v)` knows only `type(v)`; when a write has to create a level
        that `type(v)` does not describe, start from `at[T](v)`.

        Args:
            v: The new focus. mypy checks that it is an `A`.

        Returns:
            The new whole value, an `S`; `obj` itself when `v` is already there.

        Raises:
            KeyError: A missing level cannot be created.
            TypeError: The write is refused, as in [`Lens.set`][triefocals.Lens.set].
            IndexError: An `.index(i)` step points past the end of its tuple.
        """
        return self.lens.set(self.obj, v)

    @overload
    def update(self, f: Callable[[A], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, f: Callable[[A, Hashable | None], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, f: Callable[[A, Hashable | None, object], A], *, default: A = ...) -> S: ...
    def update(self, f: Callable[..., Any], *, default: Any = NO_DEFAULT) -> S:
        """Build the new whole value, with the focus replaced by the result of a function.

        See [`Lens.update`][triefocals.Lens.update].

        Args:
            f: Called as `f(value)`, `f(value, key)`, or `f(value, key, parent)`, by the
                number of parameters it takes. mypy checks that it takes an `A` and
                returns one.
            default: Passed to `f` in place of the focus when the focus is missing. It
                must be an `A`.

        Returns:
            The new whole value, an `S`.

        Raises:
            KeyError: The focus is missing and no `default` was given.
            TypeError: `f` is not callable.

        Example:
            ```python
            from immutables import Map

            from triefocals import at

            counts: Map[str, int] = Map()
            counts = (at(counts) / "apples").update(lambda n: n + 1, default=0)
            assert counts == Map(apples=1)
            ```
        """
        return self.lens.update(self.obj, f, default=default)

    def unset(self) -> S:
        """Build the new whole value, without the focus.

        The removal rule of [`unset`][triefocals.unset] applies. `at(v)` declares no
        type, so a plain `dict` or `tuple` refuses, as it does for a raw path;
        `at[T](v)` declares `T`.

        Returns:
            The new whole value, an `S`; `obj` itself when the focus is missing.

        Raises:
            TypeError: The focus sits where an entry cannot vanish, or the `Focus` has
                no steps: `obj` itself cannot be removed.
        """
        return self.lens.unset(self.obj)

    @overload
    def pop(self) -> tuple[A, S]: ...
    @overload
    def pop[D](self, *, default: D) -> tuple[A | D, S]: ...
    def pop(self, *, default: object = NO_DEFAULT) -> tuple[Any, S]:
        """Remove the focus, and return it with the new whole value.

        See [`Lens.pop`][triefocals.Lens.pop].

        Args:
            default: What to return as the focus when it is missing. `None` is a real
                default.

        Returns:
            The pair `(focus, new_value)`. When the focus is missing and `default` is
            given, the pair is `(default, obj)`, with `obj` itself.

        Raises:
            KeyError: The focus is missing and no `default` was given.
            TypeError: [`unset`][triefocals.Focus.unset] refuses this removal, with or
                without `default`.

        Example:
            ```python
            from immutables import Map

            from triefocals import at

            jobs: Map[int, str] = Map({1: "print", 2: "scan"})
            job, jobs = (at(jobs) / 1).pop()
            assert job == "print"
            assert jobs == Map({2: "scan"})
            ```
        """
        return self.lens.pop(self.obj, default=default)

    def merge(self, *sources: A) -> S:
        """Deep-merge sources into the focus, and return the new whole value.

        This is [`merge`][triefocals.merge], aimed at a spot inside the value, so that
        you do not wrap the source in every level above it. The rules of `merge` apply
        at the focus as they do at any key: a focus that is present is merged with the
        sources, and a focus that is missing or `None` takes the first source as it is.

        Guide: [Merging at a focus](guide/05-merge-omit.md#merging-at-a-focus).

        Args:
            *sources: Merged in order, left to right. mypy checks that each is an `A`,
                so a source for a `Map` focus is written as a `Map`, with as few keys as
                you like.

        Returns:
            The new whole value, an `S`; `obj` itself when there are no sources or
            nothing changed.

        Raises:
            TypeError: A source cannot be merged into the focus, as in
                [`merge`][triefocals.merge]; or the write is refused, as in
                [`Lens.set`][triefocals.Lens.set].

        Example:
            ```python
            from immutables import Map

            from triefocals import at

            state: Map[str, Map[str, Map[str, bool]]] = Map(rosa=Map(follows=Map(aisha=True)))
            state = (at(state) / "rosa" / "follows").merge(Map(omar=True))
            assert state == Map(rosa=Map(follows=Map(aisha=True, omar=True)))
            ```
        """
        # Through key steps (see merge_with) this is exactly tf.merge(obj, *wrapped), each
        # source wrapped in a Map for every key above the focus (triefocals-4az.69). A
        # missing or None level above the focus takes the wrapped rest of the path.
        _engine.check_writable(self.lens.steps)
        keys = self._wrapped_keys()
        if keys is None:
            return self._merge_at_focus(sources, merge)
        # The wrapped sources are Maps, not S; the result has the type of obj (each
        # source is an A placed at the focus).
        return cast("S", merge(self.obj, *(_wrap(s, keys) for s in sources)))

    def merge_with(self, *sources: A, combine: Combine) -> S:
        """Deep-merge sources into the focus, with your own rule for collisions.

        This is [`merge_with`][triefocals.merge_with], aimed at a spot inside the value,
        as [`merge`][triefocals.Focus.merge] is `merge`. `combine` sees what it would
        see at a key: a focus that holds `None` gives `combine(None, first_source)`.

        Guide: [Merging at a focus](guide/05-merge-omit.md#merging-at-a-focus).

        Args:
            *sources: Merged in order, left to right. mypy checks that each is an `A`.
            combine: Called as `combine(dest_value, src_value)` where both sides hold a
                value and the two would not deep-merge. Its result is stored.

        Returns:
            The new whole value, an `S`.

        Raises:
            TypeError: As in [`merge`][triefocals.Focus.merge].
        """
        # combine is trusted to agree with its static type: it is only called with two
        # values of the static type at its position, and its result is written there. A
        # None level above the focus gives combine(None, <Map of the remaining levels>).
        #
        # Key steps are / k, .key, .field and raw-path tokens other than an index, through
        # mappings and records (which a wrapping Map merges into key by key) or missing /
        # None levels, except that a wrapping Map stands for a missing / None level only
        # where set would create a Map() there: never under an attribute step (attribute
        # access in .field) or where the declared type is not a Map. Any other lens
        # (.index, Lens.of, .check, a key step into a tuple, or such a level) is merged at
        # the focus instead, by the same at-a-key rules (the focus value in a one-key Map),
        # and missing or None levels above it are created as for set (so a missing record
        # parent is created from its declared type, or raises KeyError, as set does).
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
        """`focus / k` steps into one exact item; `focus / lens` continues along a lens.

        The same operator as [`Lens.__truediv__`][triefocals.Lens.__truediv__], with the
        value kept attached.

        Args:
            other: A key, taken as it is and never parsed; or a lens.

        Returns:
            A `Focus` one step further in, on the same value.
        """
        # A Traversal on the right is a bound traversal (FocusEach), which arrives with
        # V6: NotImplementedError until then.
        if isinstance(other, Traversal):
            raise NotImplementedError("a Focus / Traversal (FocusEach) arrives with V6")
        lens: Any = self.lens  # the runtime split is Lens.__truediv__'s: optic composes, else key
        return Focus(self.obj, lens / other)

    def __floordiv__(self, p: PathLike) -> Focus[Any, Any]:
        """`focus // p` appends the raw path `p`; what follows is untyped.

        The same operator as [`Lens.__floordiv__`][triefocals.Lens.__floordiv__], with
        the value kept attached.

        Args:
            p: A raw path, such as `"a.b[0]"` or `["a", "b", 0]`.

        Returns:
            A `Focus[Any, Any]` on the same value.

        Raises:
            TypeError: `p` is not a `str`, an `int`, or a `list`.
        """
        if isinstance(p, str | int | list):
            return Focus(self.obj, self.lens.path(p))
        raise TypeError(
            f"focus // needs a raw path (str/int/list); got {p!r}; a lens or a key goes through /"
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
        """Step into one exact item: `/ k` as a method.

        See [`Lens.getitem`][triefocals.Lens.getitem].

        Args:
            k: A key of a `Map` focus, or an `int` index into a `tuple` focus.

        Returns:
            A `Focus` on that item, on the same value.
        """
        lens: Any = self.lens
        return Focus(self.obj, lens.getitem(k))

    def key[K, V](self: Focus[S, Map[K, V]], k: K) -> Focus[S, V]:
        """Step into the value at one key of a `Map`.

        See [`Lens.key`][triefocals.Lens.key].

        Args:
            k: The key, taken as it is and never parsed.

        Returns:
            A `Focus` on the value at `k`, on the same value.
        """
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
        """Step into one element of a `tuple[T, ...]`.

        See [`Lens.index`][triefocals.Lens.index].

        Args:
            i: The index.

        Returns:
            A `Focus` on element `i`, on the same value.
        """
        lens: Any = self.lens
        return Focus(self.obj, lens.index(i))

    def field[B](self, f: Callable[[A], B]) -> Focus[S, B]:
        """Step into what a function reads: attributes and subscripts.

        See [`Lens.field`][triefocals.Lens.field].

        Args:
            f: A function that only reads, such as `lambda u: u.address.city`.

        Returns:
            A `Focus[S, B]`, where `B` is the return type of `f`.

        Raises:
            FieldRecordError: `f` does more than read.
        """
        lens = self.lens.field(f)
        # No step recorded (lambda u: u): the same Focus.
        return cast("Focus[S, B]", self) if lens is self.lens else Focus(self.obj, lens)

    def attr(self, name: str) -> Focus[S, Any]:
        """Step into an attribute by name, for reading only.

        See [`Lens.attr`][triefocals.Lens.attr].

        Args:
            name: The attribute name.

        Returns:
            A `Focus[S, Any]` that reads the attribute. Its writes raise `TypeError`.
        """
        return Focus(self.obj, self.lens.attr(name))

    def path(self, p: PathLike, /) -> Focus[Any, Any]:
        """Step in along a raw path: `// p` as a method.

        See [`Lens.path`][triefocals.Lens.path].

        Args:
            p: A raw path, such as `"a.b[0]"` or `["a", "b", 0]`.

        Returns:
            A `Focus[Any, Any]` on the same value.
        """
        return Focus(self.obj, self.lens.path(p))

    @overload
    def then[B](self, other: Lens[Never, B]) -> Focus[Any, B]: ...
    @overload
    def then[B](self, other: Lens[A, B]) -> Focus[S, B]: ...
    def then(self, other: Lens[Any, Any]) -> Focus[Any, Any]:
        """Continue along a lens: `/ lens` as a method.

        See [`Lens.then`][triefocals.Lens.then].

        Args:
            other: A lens whose source type is the focus type of this `Focus`.

        Returns:
            A `Focus[S, B]` on the same value, where `B` is the focus type of `other`.
        """
        return Focus(self.obj, self.lens.then(other))

    def __repr__(self) -> str:
        """The code that builds this `Focus`: `at(<value>)`, then its steps.

        The value is printed on one line, and cut short with `...` when it is large.

        Guide: [How a `Focus` prints, and what a `KeyError`
        says](guide/06-debugging.md#how-a-focus-prints-and-what-a-keyerror-says).

        Returns:
            A string such as `at(Map({'A': Map({'B': 1})})).path('A.B')`.
        """
        return render_focus(self)


def _wrap(src: object, keys: list[Hashable]) -> object:
    """``src`` wrapped in a ``Map`` for every key, outermost first."""
    for k in reversed(keys):
        src = Map({k: src})
    return src


def focus_root[S](v: S) -> Focus[S, S]:
    """``at(v)``: the identity location on ``v`` (``root`` kept for symmetry with ``at[T]``)."""
    return Focus(v, cast("Lens[S, S]", Lens((), root=type(v))))
