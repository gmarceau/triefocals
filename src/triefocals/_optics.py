"""First-class optics: ``Lens``, ``Traversal`` and their shared base ``_Optic``.

Implemented: ``Lens`` with ``at``, the builders ``.key``/``.index``/``.field``/
``.attr``/``.path(p)``, ``then``, ``/`` and ``//``, and ``Lens.of``. Planned, and
``NotImplementedError`` for now: ``Traversal`` and its builders
``.each``/``.filter``/``.reject`` (V6), ``.check(T)`` and ``.path(p, T)`` (V5).
The design notes below describe both, so the planned parts read as a spec.

Data model
----------

An optic is a frozen, slotted dataclass holding a flat ``steps: tuple[Step, ...]``
and a ``root`` (the ``T`` of ``at[T]``, used by repr and by typed creation;
excluded from equality and hashing). Builders return new optics with one more step appended
(:meth:`_Optic._extend`); :meth:`Lens.then` concatenates the two step tuples. So a
lens built from many steps is one object holding one tuple, ``then`` is
associative by construction, and two optics are equal when their steps are
(``at[Inventory].path("a") == at().path("a")``). An optic is hashable when every
step payload is.

``Lens[S, A]`` focuses *exactly one* value of type ``A`` inside an ``S``. Both type
parameters are phantom (the runtime never looks at them) and invariant (``get``
returns ``A`` and ``set`` takes ``A``; ``set`` takes and returns ``S``). Invariance is
why the typed builders are written for ``Map``/``tuple`` foci only, not
``Mapping``/``Sequence``. A ``Lens`` never holds a multi-focus step (``Select``).

``Traversal[S, A]`` focuses *zero or more* values of type ``A`` (V6, planned). Same data
model, same phantom invariant parameters; it is what ``.each()``/``.filter``/
``.reject`` return, and every builder on a traversal returns a traversal. The
class is the invariant: a ``Lens``'s steps hold no ``Select``; a ``Traversal``'s
hold at least one (only the V6 builders and ``then`` construct one).

Every op runs through ``_engine.collect`` (reads) and ``_engine.over`` (writes),
exactly like the pydash-style functions on raw paths; the lens only chooses the policy
(a ``Ctx`` and a leaf callback). Writes follow the module docstring of
``triefocals._api``: never mutate, create missing (and ``None``) intermediates as
``Map()``/``tuple``, write to the slot the read hit, return ``s`` itself when
nothing changed.

Typing
------

* ``.key``/``.index`` (and ``.field``) are precisely typed through self-typed
  methods: ``.key(k)`` only on a focus that is exactly ``Map[K, V]``, ``.index(i)``
  only on exactly ``tuple[T, ...]``. An ``Any`` focus matches them with ``V = Any``.
  Never add a catch-all overload to these builders (it makes lambda arguments
  ambiguous elsewhere and degrades results to ``Any``).
* ``.path`` is untyped (``Lens[Any, Any]``). ``.attr`` keeps the source and
  focuses ``Any``; writes through it raise ``TypeError`` (triefocals-4az.86.35).
* Operators: ``/`` is the typed one. ``lens / optic`` is ``lens.then(optic)`` and
  ``lens / k`` (any non-optic) is ``lens.key(k)``, typed like ``.key`` (self-typed on
  a ``Map[K, V]`` focus), one exact key that is never parsed. ``//`` is the untyped
  one: ``lens // p`` is ``lens.path(p)`` for a raw pydash path. A key that is itself
  an optic can't go through ``/`` (it composes); use ``.key`` for that.
* ``.check(T)`` and ``.path(p, T)`` (V5, planned) narrow any focus to ``T`` and back that up
  at runtime with a strict pydantic check (a ``Check`` step). ``T`` is any type
  form (PEP 747 ``TypeForm[T]``: classes, unions, ``Literal``, ``Annotated``, PEP 695
  aliases): ``.check(int | None)`` is a ``Lens[S, int | None]``. A ``TypeAdapter[T]``
  is accepted too.
* ``.each()``/``.filter(pred)``/``.reject(pred)`` (V6, planned) are self-typed like
  ``.key``/``.index``: on a ``Map[K, V]`` or ``tuple[V, ...]`` focus they return
  ``Traversal[S, V]``. ``filter``/``reject`` have two overloads per receiver:
  ``Callable[[V], object]`` first (so ``lambda v: v.nope`` is an error), then
  ``_steps.Shorthand`` (pydash shorthands and 2/3-argument callables). No
  catch-all; plain ``dict``/``list`` foci aren't typed (runtime still works).
* Inside the class body ``set`` and ``filter`` name methods, so annotations that
  need the builtins must spell ``builtins.set[...]``.

Later verticals extend this module in place: ``.find``/``.find_last`` (V7),
``customizer=`` on ``set``/``update`` (V8). The repr is the builder chain (V9:
``_Optic.__repr__`` is ``_repr.render_optic``).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Hashable
from typing import TYPE_CHECKING, Any, Final, Never, cast, final, overload

from immutables import Map
from pydantic import TypeAdapter
from pydash import helpers as _pydash_helpers
from typing_extensions import TypeForm

from triefocals._engine import Ctx, collect, over
from triefocals._forms import check_root, is_type_form
from triefocals._paths import PathLike, parse
from triefocals._sentinel import DELETE, MISSING, NO_DEFAULT
from triefocals._record import record
from triefocals._repr import render_optic
from triefocals._steps import Check, Custom, Prop, Shorthand, Step

if TYPE_CHECKING:
    from triefocals._focus import Focus

__all__ = ["Lens", "Traversal"]


@final
class _OnlyAny:
    """No value has this type, so only an ``Any`` focus matches an overload whose
    self-type focuses it: the first ``.index`` overload, which keeps
    ``at().index(-1)`` a ``Lens[Any, Any]`` ahead of the fixed-tuple markers."""


@final
class UseFieldForAFixedTuple:
    """What ``.index(i)``, ``/ i`` and ``.getitem(i)`` return on a fixed tuple focus
    (``tuple[int, str]``, lengths 2..8): use ``.field(lambda t: t[i])``.

    It has no operations, so ``.get``/``.set`` on it is a static error. mypy types
    those steps on a fixed tuple as the join (``object``) while the root keeps its
    exact type, so a write would be unchecked (soundness-audit S1); ``.field`` types
    the slot exactly. ``tuple[T, ...]`` and ``tuple[T]`` keep their typed steps.

    Residuals: a fixed tuple longer than 8 keeps the static hole; a write through
    such a step raises ``TypeError`` whenever the tuple's declared type is known
    (``at[T]``, a record field), but not under ``at(v)`` on the tuple itself (its
    form is the bare ``tuple``)."""

_UNSET_EMPTY: Final = (
    "cannot unset the empty path: it is the whole object, not a value stored under "
    "anything, so there is nothing to remove"
)
"""The ``TypeError`` for ``unset`` of the root, shared by every spelling so they all
agree: ``Lens.unset`` on the identity lens, and ``triefocals.unset`` on a raw ``[]``
(which parses to the same empty steps, ``path([])`` / ``at().path([])`` / ``at() // []``
included)."""

def _attr_readonly(name: str) -> str:
    """The ``TypeError`` message for a write through ``.attr(name)`` (``Prop.readonly``)."""
    lam = f"lambda r: r.{name}" if name.isidentifier() else f"lambda r: r[{name!r}]"
    return (
        f"cannot write through .attr({name!r}): .attr is untyped, so nothing checks what it "
        f"stores; write with .field({lam})"
    )


_POP: Final = Ctx(create=False, validate_old=True)
"""Policy of ``pop``: ``unset``'s (create nothing) plus ``get``'s validation of the
value read (a ``.check`` on the path validates what ``pop`` returns)."""


def _pop_steps(
    steps: tuple[Step, ...], s: object, default: object, where: object, form: object = None
) -> tuple[Any, Any]:
    """``pop`` over ``steps``: ``(get, unset)`` in one engine walk, shared by
    :meth:`Lens.pop`, :meth:`triefocals.Focus.pop` and :func:`triefocals.pop`.

    The leaf records the old value and returns ``DELETE``; a missing leaf returns
    ``MISSING`` unchanged, so nothing is written (the root comes back itself) and a
    ``Lens.of`` focus that is absent reads as missing, as for ``get``. Missing focus:
    ``KeyError(where)`` without a default, else ``(default, s)`` with ``s`` itself.
    Zero steps -> ``TypeError`` (as ``unset``); an unremovable present focus
    (a record field that doesn't admit ``None``, ``Lens.of``) -> ``TypeError`` from
    the engine; one that admits ``None`` gives ``(old, s with None there)``.
    """
    if not steps:
        raise TypeError(_UNSET_EMPTY)
    seen: list[object] = []

    def leaf(old: object, key: Hashable | None, parent: object) -> object:
        if old is MISSING:
            return old
        seen.append(old)
        return DELETE

    new = over(steps, s, leaf, _POP, form)
    if not seen:
        if default is NO_DEFAULT:
            raise KeyError(where)
        return default, s
    return seen[0], new


_callit = cast("Callable[..., object]", _pydash_helpers.callit)
"""pydash ``callit`` (untyped upstream): call by arity, passing only the args it takes."""
_getargcount = cast("Callable[[Callable[..., object], int], int]", _pydash_helpers.getargcount)
"""pydash ``getargcount``: computed once per op and passed to ``callit``."""


@dataclasses.dataclass(frozen=True, slots=True)
class _Optic:
    """Shared base of ``Lens`` and ``Traversal``: the steps and the root.

    Builder logic lives once in :meth:`_extend`; each subclass declares its own
    typed builders to adjust the types.
    """

    steps: tuple[Step, ...]
    """The path, in order. Steps are private types; this is the only place users
    see them (e.g. to inspect or compare optics)."""

    root: object = dataclasses.field(default=None, compare=False)
    """The ``T`` passed to ``at[T]`` (``type(v)`` for ``at(v)``); ``None`` for
    ``at()``/``path(...)``. The declared type writes create missing levels from
    (``_engine.declared_forms``, ``_forms``), and repr's root
    (``at[Inventory].path('counts')`` vs ``at().path('counts')``). Kept by builders
    and by ``then`` (the left operand's root wins). Excluded from equality."""

    def __repr__(self) -> str:
        """The builder chain that rebuilds this optic (``_repr.render_optic``):
        ``at[Inventory].attr('counts').key('apples')``. Never raises."""
        return render_optic(self)

    def _extend(self, *steps: Step) -> Any:
        """A new optic of the same class with ``steps`` appended and the same root.

        Typed ``Any``: each public builder stub states its precise result type.
        """
        return type(self)(self.steps + steps, self.root)

    def _promote(self, *steps: Step) -> Any:
        """A new ``Traversal`` with ``steps`` appended and the same root.

        Used by the multi-focus builders (``.each``/``.filter``/``.reject``) and by
        ``Lens.then(Traversal)``; on a ``Traversal`` it is :meth:`_extend`.
        """
        raise NotImplementedError

    def _select(self, pred: object, negate: bool) -> Any:
        """The optic for ``.filter(pred)`` (``negate=False``) / ``.reject(pred)``.

        ``_promote(Select(freeze(pred), negate))``: the predicate is frozen once,
        here (``TypeError`` for ``None`` or an unsupported kind, see
        ``_steps.freeze``). Shared by both classes' typed stubs.
        """
        raise NotImplementedError

    def _leaf_checks(self) -> tuple[Check, ...]:
        """The ``Check`` steps in leaf position: those after the last structural step.

        ``set``/``update`` (and, from V6, the traversal ops) validate the value their
        leaf writes with each of these, in order, before the engine stores it
        (``ValidationError`` propagates, nothing is written). ``DELETE`` and an
        unchanged value (``new is old``) are not validated. Mid-chain checks are not
        in this tuple, so a rebuilt subtree is never re-validated on the way up.
        ``at().path("a").check(int).check(TypeAdapter(int | None))`` -> both checks;
        ``at().check(Map[str, int]).key("a")`` -> ``()``.
        """
        raise NotImplementedError


class Lens[S, A](_Optic):
    """An optic with exactly one focus of type ``A`` inside an ``S``.

    Build one with :func:`triefocals.at` and the builder methods, or with
    :meth:`Lens.of` for a computed focus::

        apples = at[Inventory].field(lambda i: i.counts).key("apples")  # Lens[Inventory, int]
        apples.get(inv)                         # KeyError if missing
        apples.set(inv, 3)                      # new Inventory
        apples.update(inv, lambda n: n + 1)

    The pydash-style functions also accept a ``Lens`` and agree with its methods:
    ``triefocals.get(s, lens)`` is ``lens.get(s)``, ``triefocals.update(s, lens, f)``
    is ``lens.update(s, f)``, and so on, missing-value handling included.
    """

    __slots__ = ()

    # ---- ops

    @overload
    def get(self, s: S) -> A: ...
    @overload
    def get[D](self, s: S, *, default: D) -> A | D: ...
    # The runtime implementation behind the overloads above (mypy checks callers
    # against those). NO_DEFAULT marks "no default passed", so None is a real default.
    def get(self, s: S, *, default: object = NO_DEFAULT) -> object:
        """The focus in ``s``.

        Missing focus (absent key, index past the end, missing or ``None``
        intermediate, or a ``Lens.of`` getter that raises ``KeyError``): returns
        ``default`` if given, else raises ``KeyError``. A ``None`` *leaf* is a real
        value and is returned. The default is opt-in, so ``get(s) -> A`` is exact.
        It covers any missing segment, not only the leaf (as in pydash); for a
        default on the leaf only, get the prefix first (``prefix.get(s)``, then
        the rest with ``default``), so that a missing prefix still raises.
        Same as ``triefocals.get(s, lens)``.

        A ``.check`` (V5, planned) on the path whose value fails validation raises
        ``pydantic.ValidationError``, even when ``default`` is given: invalid data is
        an error, not an absence (unlike :meth:`has`). A mid-chain check validates
        the intermediate value at its position; a trailing one validates the result.
        """
        found = next(iter(collect(self.steps, s)), MISSING)
        if found is not MISSING:
            return found
        if default is NO_DEFAULT:
            raise KeyError(self)
        return default

    def set(self, s: S, v: A) -> S:
        """A copy of ``s`` with the focus replaced by ``v``.

        Missing and ``None`` intermediates are created. Under ``at[T]`` each is the
        empty value of its declared type (``Map()``, ``()``, ``Rec()`` for a record
        whose fields all have defaults; ``KeyError`` when it has none, ``TypeError``
        when a raw-path token would create something else: ``_forms``). Without a
        declared type: ``Map()`` for a key step, a ``tuple`` for an index step, and
        ``KeyError`` under an attribute step or a ``Lens.of`` step. A typed index
        appends at ``len`` and raises ``IndexError`` further; raw-path tokens pad
        with ``None``.
        Writing ``v`` that ``is`` the current value returns ``s`` itself
        (``l.set(s, l.get(s)) is s``). ``str``/``bytes`` in the way -> ``TypeError``.
        ``customizer=`` arrives in V8.

        Checks (V5, planned): ``v`` is validated by every trailing ``.check`` (strict;
        ``ValidationError``, nothing written). The old value is not validated, so
        ``set`` can overwrite bad data, and mid-chain checks don't re-validate the
        rebuilt subtree. A ``Check`` can't create a missing intermediate itself; the
        next structural step after it decides (``at().path("a").check(T).key("b")``
        creates ``a`` as ``Map()``).
        """
        return cast("S", over(self.steps, s, lambda old, key, parent: v, Ctx(), self.root))

    @overload
    def update(self, s: S, f: Callable[[A], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, s: S, f: Callable[[A, Hashable | None], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, s: S, f: Callable[[A, Hashable | None, object], A], *, default: A = ...) -> S: ...
    # The runtime implementation behind the overloads above. NO_DEFAULT marks
    # "no default= passed": a missing leaf then raises KeyError.
    def update(self, s: S, f: Callable[..., Any], *, default: object = NO_DEFAULT) -> S:
        """A copy of ``s`` with the focus replaced by ``f(old)``.

        ``f`` is called by arity like a pydash callback (``pydash.helpers.callit``,
        arg count computed once per call): ``f(value)``, ``f(value, key)`` or
        ``f(value, key, parent)``, where ``key`` is the key that addresses the focus
        in ``parent`` (``None`` under a ``Lens.of`` step or for the identity lens).
        The 1-argument overload comes first so plain lambdas are fully checked.

        ``f`` must be callable: no constants (use :meth:`set`) and no iteratee
        shorthands (a ``"name"`` pluck would change the type). Missing leaf:
        ``f(default)`` if ``default=`` is given, else ``KeyError`` (``f`` never sees
        ``None`` for "missing"). Same as ``triefocals.update(s, lens, f)``.
        Intermediates are created as for :meth:`set`. Returns ``s`` itself when
        ``f`` returns the old value.

        Checks (V5, planned): every ``.check`` on the path validates the old value at its
        position on the way down (``Ctx(validate_old=True)``), so ``f`` really
        receives an ``A``; a missing leaf's ``default`` is not validated going in.
        ``f``'s result is validated by the trailing checks, as for :meth:`set`.
        ``ValidationError`` in either case, nothing written.
        """
        if not callable(f):
            raise TypeError(f"update needs a callable updater, got {f!r}; use set to write a value")
        argcount = _getargcount(f, 3)

        def leaf(old: object, key: Hashable | None, parent: object) -> object:
            if old is MISSING:
                if default is NO_DEFAULT:
                    raise KeyError(self)
                old = default
            return _callit(f, old, key, parent, argcount=argcount)

        return cast("S", over(self.steps, s, leaf, Ctx(), self.root))

    def has(self, s: S) -> bool:
        """True when the focus exists in ``s`` (a ``None`` leaf counts).

        A missing segment anywhere on the path, or a ``Lens.of`` getter raising
        ``KeyError``, -> False. A ``.check`` (V5, planned) whose value fails validation also counts
        as missing -> False, never an exception: the read catches ``ValueError``
        (``pydantic.ValidationError`` is one), as pydash ``has`` does. So
        ``at().path("a", int).has(Map(a="x"))`` is False while ``.get`` raises.
        """
        return next(iter(collect(self.steps, s)), MISSING) is not MISSING

    def has_all(self, s: S) -> bool:
        """Every focus exists. A lens has exactly one focus, so this equals
        :meth:`has` (a failed ``.check`` included); it exists so code can treat lenses
        and traversals alike."""
        return self.has(s)

    def unset(self, s: S) -> S:
        """A copy of ``s`` without the focus.

        Missing focus (or missing/``None`` intermediate) -> ``s`` itself; nothing is
        created. Removing a sequence element shifts later ones down. The removal rule
        of :func:`triefocals.unset` applies, with this lens's ``root`` as the declared
        type: a ``dict``/``tuple`` only loses an entry when ``at[T]`` declares it a
        non-TypedDict mapping or a variadic sequence (``at(v)``'s bare ``type(v)``
        doesn't count). A focus that can't be removed -> ``TypeError``, decided by type
        before data: a TypedDict key, a fixed-tuple slot or a record field
        (``.field`` on a record) whose type doesn't admit ``None`` (one
        that does gets ``None``), a present ``Lens.of`` focus, or this identity lens —
        zero steps focus the whole object, which nothing stores, so the root raises
        the same ``TypeError`` as every other spelling of the empty path
        (``unset(s, [])``, docs section 7).

        Checks (V5, planned) don't validate anything on unset; a trailing ``.check`` is see-through
        (``at().path("a", int).unset(s)`` removes ``a`` whatever its value).
        """
        if not self.steps:
            raise TypeError(_UNSET_EMPTY)
        new = over(self.steps, s, lambda old, key, parent: DELETE, Ctx(create=False), self.root)
        return cast("S", new)

    # Typing convention for ops returning ``(value, root)``: on a method ``A`` is fixed
    # by the receiver, so the default overload returns ``tuple[A | D, S]``; the generic
    # free function must return ``tuple[A, S] | tuple[D, S]`` instead, or unpacking its
    # result makes mypy re-solve ``A`` as ``A | D`` and reject the invariant
    # ``Lens[S, A]`` argument (proposals/pop.md section 5).
    @overload
    def pop(self, s: S) -> tuple[A, S]: ...
    @overload
    def pop[D](self, s: S, *, default: D) -> tuple[A | D, S]: ...
    def pop(self, s: S, *, default: object = NO_DEFAULT) -> tuple[Any, S]:
        """``(value, new_s)``: the focus and ``s`` without it, in one walk.

        ``get`` and :meth:`unset` combined: ``l.pop(s) == (l.get(s), l.unset(s))``.
        Missing focus: ``KeyError`` unless ``default`` is given, then
        ``(default, s)`` with ``s`` itself (nothing is created). A ``None`` leaf is a
        value. The identity lens and whatever :meth:`unset` refuses -> ``TypeError``
        (even with ``default``: the removal rule is decided by type, before the read). A ``.check`` (V5, planned) on the path validates the
        returned value, as :meth:`get`. Same as ``triefocals.pop(s, lens)``; the
        persistent, path-generalized ``pydash.pop``.
        """
        return _pop_steps(self.steps, s, default, self, self.root)

    # ---- composition

    @overload
    def then[B](self, other: Lens[Never, B]) -> Lens[Any, B]: ...
    @overload
    def then[B](self, other: Lens[A, B]) -> Lens[S, B]: ...
    @overload
    def then[B](self, other: Traversal[A, B]) -> Traversal[S, B]: ...
    def then(self, other: Lens[Any, Any] | Traversal[A, Any]) -> Lens[Any, Any] | Traversal[S, Any]:
        """``self`` followed by ``other``: steps are concatenated, ``self.root`` kept.

        Associative; ``at()`` / ``at[T]`` (no steps) is the identity. An identity
        without a declared root (``at()``, and ``at`` itself) composed with ``other``
        returns ``other`` itself, root included, so a chain folded from the identity
        (``reduce(truediv, lenses, at)``) creates what the hand-written chain
        creates (triefocals-4az.86.35). A lens then a lens is a ``Lens``; a lens
        then a traversal will be a ``Traversal`` (V6, planned:
        ``NotImplementedError`` for now).
        """
        if not self.steps and self.root is None:
            return cast("Lens[Any, Any]", other)
        if isinstance(other, Traversal):
            raise NotImplementedError
        return cast("Lens[S, Any]", self._extend(*other.steps))

    def __call__(self, v: S) -> Focus[S, A]:
        """This lens bound to the value ``v``: a :class:`~triefocals.Focus` on ``v``.

        ``at[T](v)`` is a ``Focus[T, T]`` whose form is ``T`` (not ``type(v)``, as
        for ``at(v)``), so writes through missing levels create the empty values
        ``T`` declares (sound-creation.md Q2). Any lens binds the same way, its
        ``root`` kept as the form::

            leg = at[Trips] / s / e
            leg(trips).update(add, default=T0)     # == leg.update(trips, add, default=T0)

        mypy checks ``v: S``, which is what makes ``root`` a sound form for ``v``.
        The runtime checks only what is O(1) (sound-creation.md Q2c): ``v`` is not a
        type (``TypeError``, as for ``at(v)``), and ``v`` is an instance of the class
        ``root`` stands for (aliases, ``Annotated``, ``NewType`` unwrapped; unions,
        TypeVars and ``Any`` skipped). What ``v`` holds inside is not validated.
        """
        from triefocals._focus import Focus  # _focus imports this module

        if is_type_form(v):
            name = v.__qualname__ if isinstance(v, type) else repr(v)
            raise TypeError(f"a lens binds a value, not a type: got {name}. Compose lenses with / or .then().")
        if self.root is not None:
            check_root(self.root, v)

        return Focus(v, self)

    @overload
    def __truediv__[B](self, other: Lens[Never, B]) -> Lens[Any, B]: ...
    @overload
    def __truediv__[B](self, other: Lens[A, B]) -> Lens[S, B]: ...
    @overload
    def __truediv__[B](self, other: Traversal[A, B]) -> Traversal[S, B]: ...  # type: ignore[overload-overlap]
    @overload
    def __truediv__[K, V](self: Lens[S, Map[K, V]], k: K) -> Lens[S, V]: ...
    @overload
    def __truediv__[T1, T2](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4, T5](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4, T5]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4, T5, T6](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4, T5, T6]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4, T5, T6, T7](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4, T5, T6, T7]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4, T5, T6, T7, T8](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4, T5, T6, T7, T8]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[E](self: Lens[S, tuple[E, ...]], i: int) -> Lens[S, E]: ...
    def __truediv__(self, other: object) -> Lens[S, Any] | Traversal[S, Any] | UseFieldForAFixedTuple:
        """``/`` is the typed operator: it composes an optic or steps into one key.

        * ``lens / other`` for a ``Lens`` or ``Traversal`` is ``lens.then(other)``,
          keeping its focus types.
        * ``lens / k`` for anything else is ``lens.getitem(k)``: one exact item
          step, never parsed, so ``lens / "a.b"``, ``lens / "[0]"``,
          ``lens / ("A", "B")`` and ``lens / "St. Pancras"`` are each a single
          literal key. This is the spelling for data-driven keys. Typed on a
          ``Map[K, V]`` focus (``k`` must be a ``K``; the focus becomes ``V``) and
          on a ``tuple[E, ...]`` focus (``k`` an ``int``; the focus becomes ``E``);
          an ``Any`` focus takes any key.

        ``/`` is un-hinted: its name doesn't say which family it steps into, so a
        write through a missing parent with no type form creates ``Map()`` for a
        non-int key and raises ``KeyError`` for an int key (it fits both a
        ``Map[int, V]`` and a tuple). ``.key``/``.index`` say which, and create it;
        ``at[T]`` forms decide whatever the name (sound-creation.md Q1).

        A key that is itself a ``Lens`` or ``Traversal`` is not supported: an optic
        on the right of ``/`` always composes. A raw pydash path appends with ``//``.

        ``/`` takes no attribute names and no lambdas: Python typing has no
        ``keyof`` to check a name against a record, and a lambda overload would
        make callable ``Map`` keys ambiguous at runtime. The typed record spelling
        is ``.field(lambda r: r.x)``. Untyped, ``at() / "x"`` still reads and
        writes a record attribute at runtime.
        """
        if isinstance(other, Lens | Traversal):
            return self.then(other)
        return self._getitem(other)

    def __floordiv__(self, p: PathLike) -> Lens[Any, Any]:
        """``lens // "a.b[0]"`` is ``lens.path("a.b[0]")``: the untyped operator.

        ``//`` appends a raw pydash path only (``str``/``int``/``list``, parsed) and
        focuses ``Any``. An optic or a single exact key goes through ``/``. Anything
        else raises ``TypeError``, including a tuple: the free functions take a bare
        tuple as one key (``get(m, ("A", "B"))``), and in a chain that key is spelled
        ``lens / ("A", "B")``.
        """
        if isinstance(p, str | int | list):  # PathLike
            return self.path(p)
        raise TypeError(
            f"lens // needs a raw path (str/int/list); got {p!r}; an optic or key goes through /"
        )

    # ---- typed builders (self-typed: only on Map / tuple foci)

    @overload
    def getitem[K, V](self: Lens[S, Map[K, V]], k: K) -> Lens[S, V]: ...
    @overload
    def getitem[T1, T2](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4, T5](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4, T5]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4, T5, T6](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4, T5, T6]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4, T5, T6, T7](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4, T5, T6, T7]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4, T5, T6, T7, T8](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4, T5, T6, T7, T8]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[E](self: Lens[S, tuple[E, ...]], k: int) -> Lens[S, E]: ...
    def getitem(self, k: Hashable) -> Lens[S, Any] | UseFieldForAFixedTuple:
        """Focus item ``k`` of a ``Map[K, V]`` (``k`` a ``K``) or ``tuple[E, ...]``
        (``k`` an ``int``) focus: Python's one ``obj[k]``. The same step as ``/ k``.

        Un-hinted, like ``/``: a write through a missing parent with no type form
        creates ``Map()`` for a non-int ``k`` and raises ``KeyError`` for an int
        ``k``. Use ``.key(k)`` (creates ``Map()``) or ``.index(k)`` (creates ``()``)
        to say which, or ``at[T]``, whose form always decides. Reads and writes of
        an existing container are the same as ``.key``/``.index``.
        """
        return self._getitem(k)

    def _getitem(self, k: object) -> Lens[S, Any]:
        return cast("Lens[S, Any]", self._extend(Prop(k, unhinted=True)))

    def key[K, V](self: Lens[S, Map[K, V]], k: K) -> Lens[S, V]:
        """Focus the value at key ``k`` of a ``Map[K, V]`` focus.

        One ``Prop(k)`` step (the same step a raw-path key token makes, so repr
        merges it into ``.path('...')``). Any hashable ``k``, including an ``int``:
        ``.key(3)`` is how to spell an int Map key, which raw paths can't. Typed on
        a ``Map`` focus only (a hint: ``.index`` is the tuple spelling, ``/`` and
        ``.getitem`` take both), so a missing parent with no type form is created
        as ``Map()``. At runtime it reads/writes whatever container is there,
        dispatching like ``pydash.get``. Under ``at[T]`` the missing parent is
        created as its declared type instead.
        """
        return cast("Lens[S, V]", self._extend(Prop(k)))

    @overload
    def index(self: Lens[S, _OnlyAny], i: int) -> Lens[S, Any]: ...
    @overload
    def index[T1](self: Lens[S, tuple[T1]], i: int) -> Lens[S, T1]: ...
    @overload
    def index[T1, T2](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4, T5](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4, T5]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4, T5, T6](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4, T5, T6]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4, T5, T6, T7](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4, T5, T6, T7]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4, T5, T6, T7, T8](  # type: ignore[overload-overlap]
        self: Lens[S, tuple[T1, T2, T3, T4, T5, T6, T7, T8]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T](self: Lens[S, tuple[T, ...]], i: int) -> Lens[S, T]: ...
    def index(self, i: int) -> Lens[S, Any] | UseFieldForAFixedTuple:
        """Focus element ``i`` of a ``tuple[T, ...]`` focus.

        One ``Prop(i, seq=True)`` step, typed on a tuple focus only (a hint, like
        ``.key`` for ``Map``): a missing parent is created as its declared type
        under ``at[T]``, else as a tuple. A write never pads: it replaces at
        ``i < len``, appends at ``i == len`` and raises ``IndexError`` further (raw
        paths pad with ``None``, as pydash). Negative ``i`` reads from the end; a
        negative index past the start is missing on reads and ``IndexError`` on
        writes.
        """
        return cast("Lens[S, Any]", self._extend(Prop(i, seq=True)))

    def field[B](self, f: Callable[[A], B]) -> Lens[S, B]:
        """Focus what ``f`` reads, recorded from attribute and item access.

        ``f`` is called once, at build time, on a recording proxy
        (``_record.record``): ``lambda u: u.addr.city`` records two attribute steps,
        ``lambda i: i.users["bob"].tags[0]`` a mix of attribute, key and index
        steps. Attribute steps write via ``copy.replace`` (dataclasses, namedtuples,
        anything with ``__replace__``); an ``int`` subscript records an index step
        (a missing parent becomes a tuple, so use ``.key(0)`` for ``Map[int, V]``),
        any other subscript a key step. Anything else in ``f`` (calls, operators,
        comparisons, ``bool``/``len``/``iter``/``str``, returning a non-path, or
        accessing nothing) raises ``FieldRecordError`` here, at build time.
        The result type ``B`` comes from ``f``'s static return type.

        If ``f`` calls something (``getattr(q, name)``, which reaches the proxy as
        ``q.x`` but is typed ``Any``) or reads a dunder, the lens reads but every
        write through it raises ``TypeError`` (its bytecode is scanned once, here;
        triefocals-4az.86.35): spell the access ``q.x`` or ``q[k]``.
        """
        return cast("Lens[S, B]", self._extend(*record(f)))

    # ---- traversal builders (V6, planned; self-typed: only on Map / tuple foci)

    @overload
    def each[V](self: Lens[S, Map[Any, V]]) -> Traversal[S, V]: ...
    @overload
    def each[V](self: Lens[S, tuple[V, ...]]) -> Traversal[S, V]: ...
    def each(self) -> Traversal[S, Any]:
        """Focus every value of a ``Map[K, V]`` or ``tuple[V, ...]`` focus: a ``Traversal``.

        Planned (V6): ``NotImplementedError`` for now.

        One ``Select(None)`` step. Map values in iteration order, tuple elements in
        index order; an empty collection has zero foci. At runtime also works on a
        plain ``dict``/``list`` (copy-on-write) and a namedtuple; ``str``/``bytes``
        or a non-collection -> ``TypeError`` when an op reaches it. A missing (or
        ``None``) collection has zero foci: ``get`` -> ``[]``, ``set``/``update`` leave
        ``s`` unchanged (a ``Select`` can't create its collection), ``has_all`` -> False.
        """
        raise NotImplementedError

    @overload
    def filter[V](self: Lens[S, Map[Any, V]], pred: Callable[[V], object]) -> Traversal[S, V]: ...
    @overload
    def filter[V](self: Lens[S, Map[Any, V]], pred: Shorthand) -> Traversal[S, V]: ...
    @overload
    def filter[V](self: Lens[S, tuple[V, ...]], pred: Callable[[V], object]) -> Traversal[S, V]: ...
    @overload
    def filter[V](self: Lens[S, tuple[V, ...]], pred: Shorthand) -> Traversal[S, V]: ...
    def filter(self, pred: object) -> Traversal[S, Any]:
        """Focus the values of the collection for which ``pred`` is truthy.

        Planned (V6): ``NotImplementedError`` for now.

        Like :meth:`each`, restricted by ``pred``: one ``Select(freeze(pred))`` step.
        ``pred`` is any pydash predicate (``_steps.Shorthand``): a callable called by
        arity ``(value, key, collection)``, ``"path"`` (property truthiness),
        ``{"k": v}`` (``matches``), ``["path", value]`` (``matches_property``).
        ``dict``/``list`` shorthands are frozen at build time (``Map``/tuple), so the
        optic stays hashable; mutating the dict afterwards has no effect.

        The predicate sees the values before the write, once per op: after
        ``t.set(s, v)`` a focus whose new value no longer matches is not a focus of
        ``t`` any more, so ``t.get(t.set(s, v)) == [v, ...]`` only when ``v``
        satisfies ``pred`` (see ``testing.check_traversal_laws``).
        """
        raise NotImplementedError

    @overload
    def reject[V](self: Lens[S, Map[Any, V]], pred: Callable[[V], object]) -> Traversal[S, V]: ...
    @overload
    def reject[V](self: Lens[S, Map[Any, V]], pred: Shorthand) -> Traversal[S, V]: ...
    @overload
    def reject[V](self: Lens[S, tuple[V, ...]], pred: Callable[[V], object]) -> Traversal[S, V]: ...
    @overload
    def reject[V](self: Lens[S, tuple[V, ...]], pred: Shorthand) -> Traversal[S, V]: ...
    def reject(self, pred: object) -> Traversal[S, Any]:
        """The complement of :meth:`filter`: focus values for which ``pred`` is falsy.

        Planned (V6): ``NotImplementedError`` for now.

        One ``Select(freeze(pred), negate=True)`` step; same predicate forms.
        """
        raise NotImplementedError

    # ---- untyped builders

    def attr(self, name: str) -> Lens[S, Any]:
        """Focus attribute ``name``, read-only: the source stays ``S``, the focus is ``Any``.

        One ``Prop(name)`` step: reads dispatch like ``pydash.get`` (item first on
        mappings/sequences, ``getattr`` on objects). Nothing could check what a
        write stores there (``copy.replace`` checks a field's name, never its
        value), so every write through it (``set``, ``update``, ``merge``,
        ``unset``, ``pop``, ``omit``) raises ``TypeError``, before looking at the
        data: write with :meth:`field` (``.field(lambda r: r.x)``) instead
        (refuse-corner-writes-at-runtime, triefocals-4az.86.35).
        """
        return cast("Lens[S, Any]", self._extend(Prop(name, record=True, readonly=_attr_readonly(name))))

    @overload
    def path(self, p: PathLike, /) -> Lens[Any, Any]: ...
    @overload
    def path[T](self, p: PathLike, t: TypeAdapter[T], /) -> Lens[S, T]: ...
    @overload
    def path[T](self, p: PathLike, t: TypeForm[T], /) -> Lens[S, T]: ...
    # MISSING marks "no type passed" (None is a valid type form: NoneType).
    def path(self, p: PathLike, t: Any = MISSING, /) -> Lens[Any, Any]:
        """Focus a raw pydash path below the current focus.

        ``p`` is parsed exactly like the pydash-style functions' paths (``"a.b[0]"``,
        ``["a", 0]``, ``3``; see ``triefocals.PathLike``) into ``Prop`` steps. An
        empty list path adds no steps.

        ``path(p)`` is untyped: the focus is ``Any``. ``path(p, T)`` (V5, planned:
        ``NotImplementedError`` for now) is
        ``path(p).check(T)``: the focus is ``T``, checked at runtime with strict
        pydantic validation; see :meth:`check`. Steps: the ``Prop`` steps of ``p``,
        then one ``Check``.
        """
        if t is MISSING:
            return cast("Lens[Any, Any]", self._extend(*parse(p)))
        raise NotImplementedError

    # ---- runtime checks (V5, planned: NotImplementedError for now)

    @overload
    def check[T](self, t: TypeAdapter[T], /) -> Lens[S, T]: ...
    @overload
    def check[T](self, t: TypeForm[T], /) -> Lens[S, T]: ...
    def check(self, t: Any, /) -> Lens[S, Any]:
        """Narrow the focus to ``T`` and enforce it at runtime: one ``Check`` step.

        Planned (V5): ``NotImplementedError`` for now.

        Works on any focus (typically ``Any`` from ``.path``/``.attr``/``at()``).
        ``t`` is a type form (PEP 747 ``TypeForm[T]``: ``int``, ``Map[str, int]``, a
        pydantic model, a dataclass, ``int | None``, ``Literal[...]``,
        ``Annotated[...]``, a PEP 695 alias) or a ``TypeAdapter[T]``. The adapter is
        built once per type form (``_pydantic.as_adapter``, LRU-cached), not per op.

        Validation is ``adapter.validate_python(v, strict=True)``: no coercion,
        so the lens laws hold. ``Map[K, V]`` validates keys and values (triefocals
        installs a strict pydantic schema for ``Map`` at import); a ``dict`` is not a
        ``Map``. Leaf-only semantics:

        * reads (``get``) validate the value at the check's position:
          ``pydantic.ValidationError`` on failure; ``has``/``has_all`` return False
          instead (invalid counts as missing);
        * ``update`` validates the old value on the way down, and ``f``'s result;
        * ``set`` validates only the written value, not the old one, so it can
          overwrite bad data;
        * a mid-chain check (more structural steps after it) validates only on the
          way down; it doesn't re-validate the rebuilt subtree after a write.

        The value stored and returned is always the input, never pydantic's copy,
        so ``l.set(s, l.get(s)) is s`` still holds. A check doesn't move the focus:
        an updater's ``key``/``parent`` are those of the position it checks.

        Known limit: pydantic doesn't revalidate stdlib dataclass instances, so
        ``.check(SomeDataclass)`` only checks the instance type; check its leaves.
        """
        raise NotImplementedError

    # ---- custom lenses

    @classmethod
    def of(
        cls, get: Callable[[S], A], set: Callable[[S, A], S], name: str | None = None
    ) -> Lens[S, A]:
        """A lens from a getter and a setter: one ``Custom`` step.

        ``get(s)`` returns the focus (raising ``KeyError`` means missing);
        ``set(s, a)`` returns a new ``s``. Write the type explicitly, since unannotated
        lambdas can't infer it: ``Lens[User, int].of(lambda u: u.age,
        lambda u, n: replace(u, age=n))``. ``name`` is shown by repr
        (``Lens.of(get_age, set_age, 'age')``). A ``Lens.of`` step can't create a missing source
        (``KeyError``) and can't be unset (``TypeError``); the updater's ``key``
        under it is ``None``. Compose it with ``then`` or builders like any lens.
        """
        step = Custom(
            cast("Callable[[object], object]", get),
            cast("Callable[[object, object], object]", set),
            name,
        )
        return cls((step,))


class Traversal[S, A](_Optic):
    """An optic with zero or more foci of type ``A`` inside an ``S`` (V6).

    Planned: nothing builds one yet, and its methods raise ``NotImplementedError``.

    Made by ``.each()``/``.filter(pred)``/``.reject(pred)`` on a lens or traversal,
    or by ``Lens.then(Traversal)``; every builder on a traversal returns a
    traversal::

        emails = at().path("users").filter({"active": True}).path("email")
        emails.get(s)                           # ['a@x', 'b@x']: missing leaves skipped
        emails.set(s, "redacted")               # every active user's email
        emails.update(s, str.lower)             # KeyError if an active user has none...
        emails.update(s, str.lower, default="") # ...unless default= is given
        emails.unset(s)                         # remove every focus

    The ops have the same names and write semantics as :class:`Lens` (never
    mutate, create missing intermediates *below* the selection, write to the
    slot the read hit, return ``s`` itself when nothing changed, ``.check``
    validation as for lenses), applied at every focus, with the collection
    rebuilt once per selection. What a selection can't do is create its own
    collection: a missing (or ``None``) collection is zero foci, so writes leave
    ``s`` unchanged there. The pydash-style functions accept a ``Traversal`` and
    agree with its methods (``triefocals.get(s, t)`` is ``t.get(s)``, a ``list``).
    """

    __slots__ = ()

    # ---- ops

    def get(self, s: S) -> list[A]:
        """Every focus in ``s``, in order, as a new ``list``.

        Missing leaves (an element lacking the key below the selection), missing or
        ``None`` intermediates and a missing collection are skipped, so the list
        may be empty; never ``KeyError``. A ``None`` leaf is a real value and is
        included. No ``default`` (an empty list already says "nothing there").
        A failing ``.check`` raises ``pydantic.ValidationError``, as for lenses.
        """
        raise NotImplementedError

    def set(self, s: S, v: A) -> S:
        """A copy of ``s`` with every focus replaced by ``v``.

        Below the selection, missing and ``None`` intermediates and missing leaves
        are created in *every* selected element (``at().path("users").each()
        .path("email").set(s, "x")`` gives each user an ``email``). The selection
        itself is computed on the values before the write. A missing collection,
        or one with nothing selected, leaves ``s`` itself unchanged. ``v`` is
        validated by trailing ``.check``s as for :meth:`Lens.set`. Returns ``s``
        itself when every focus already ``is`` ``v``.
        """
        raise NotImplementedError

    @overload
    def update(self, s: S, f: Callable[[A], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, s: S, f: Callable[[A, Hashable | None], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, s: S, f: Callable[[A, Hashable | None, object], A], *, default: A = ...) -> S: ...
    def update(self, s: S, f: Callable[..., Any], *, default: object = NO_DEFAULT) -> S:
        """A copy of ``s`` with every focus replaced by ``f(old)``.

        ``f`` is called by arity per focus, like :meth:`Lens.update`
        (``f(value)``, ``f(value, key)``, ``f(value, key, parent)``; ``key``/``parent``
        address that focus), callable-only. A selected element lacking the leaf:
        ``f(default)`` if ``default=`` is given, else ``KeyError`` (nothing written:
        the op is all-or-nothing because it builds a new ``s``). Intermediates are
        created as for :meth:`set`; ``.check`` validation as for
        :meth:`Lens.update`, per focus.
        """
        raise NotImplementedError

    def has(self, s: S) -> bool:
        """True when at least one focus exists in ``s`` (``any(_engine.probe)``).

        A ``None`` leaf counts. A ``.check`` failure counts as missing (never raises).
        An empty or missing collection -> False.
        """
        raise NotImplementedError

    def has_all(self, s: S) -> bool:
        """True when every focus exists in ``s`` (``all(_engine.probe)``).

        A missing segment anywhere on the path, before the selection included,
        counts as one missing focus, and so does a ``.check`` failure. An empty
        collection is vacuously True; a missing (or ``None``) collection is False.
        """
        raise NotImplementedError

    def unset(self, s: S) -> S:
        """A copy of ``s`` without any of the foci.

        ``.each()``/``.filter()`` as the last structural step removes the selected
        entries from the collection (sequence elements shift down, one rebuild);
        with steps after the selection, the leaf is removed from every selected
        element. Missing foci are skipped, nothing is created; ``s`` itself when
        nothing was removed. Unremovable present foci (record fields, ``Lens.of``) ->
        ``TypeError``.
        """
        raise NotImplementedError

    # ---- composition

    @overload
    def then[B](self, other: Lens[Never, B]) -> Traversal[Any, B]: ...
    @overload
    def then[B](self, other: Lens[A, B]) -> Traversal[S, B]: ...
    @overload
    def then[B](self, other: Traversal[A, B]) -> Traversal[S, B]: ...
    def then(self, other: Lens[Any, Any] | Traversal[A, Any]) -> Traversal[Any, Any]:
        """``self`` followed by ``other`` (a lens or a traversal): always a traversal.

        Steps concatenated, ``self.root`` kept, associative.
        """
        raise NotImplementedError

    @overload
    def __truediv__[B](self, other: Lens[Never, B]) -> Traversal[Any, B]: ...
    @overload
    def __truediv__[B](self, other: Lens[A, B]) -> Traversal[S, B]: ...
    @overload
    def __truediv__[B](self, other: Traversal[A, B]) -> Traversal[S, B]: ...
    @overload
    def __truediv__[K, V](self: Traversal[S, Map[K, V]], k: K) -> Traversal[S, V]: ...
    @overload
    def __truediv__[T1, T2](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4, T5](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4, T5]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4, T5, T6](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4, T5, T6]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4, T5, T6, T7](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4, T5, T6, T7]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[T1, T2, T3, T4, T5, T6, T7, T8](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4, T5, T6, T7, T8]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def __truediv__[E](self: Traversal[S, tuple[E, ...]], i: int) -> Traversal[S, E]: ...
    def __truediv__(self, other: object) -> Traversal[S, Any] | UseFieldForAFixedTuple:
        """``t / other`` composes an optic (``t.then(other)``) or steps into one
        item below every focus (``t.getitem(k)``), like :meth:`Lens.__truediv__`
        (V6 stub). A key that is itself an optic is not supported: it composes.
        No attribute names or lambdas either: record fields use ``.field``."""
        raise NotImplementedError

    def __floordiv__(self, p: PathLike) -> Traversal[Any, Any]:
        """``t // "a.b[0]"`` is ``t.path("a.b[0]")`` (untyped focus), like
        :meth:`Lens.__floordiv__` (V6 stub)."""
        raise NotImplementedError

    # ---- typed builders (self-typed: only on Map / tuple foci), as on Lens

    @overload
    def getitem[K, V](self: Traversal[S, Map[K, V]], k: K) -> Traversal[S, V]: ...
    @overload
    def getitem[T1, T2](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4, T5](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4, T5]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4, T5, T6](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4, T5, T6]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4, T5, T6, T7](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4, T5, T6, T7]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[T1, T2, T3, T4, T5, T6, T7, T8](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4, T5, T6, T7, T8]], k: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def getitem[E](self: Traversal[S, tuple[E, ...]], k: int) -> Traversal[S, E]: ...
    def getitem(self, k: Hashable) -> Traversal[S, Any] | UseFieldForAFixedTuple:
        """:meth:`Lens.getitem` below every focus."""
        raise NotImplementedError

    def key[K, V](self: Traversal[S, Map[K, V]], k: K) -> Traversal[S, V]:
        """:meth:`Lens.key` below every focus. A focus lacking ``k`` is a missing leaf."""
        raise NotImplementedError

    @overload
    def index(self: Traversal[S, _OnlyAny], i: int) -> Traversal[S, Any]: ...
    @overload
    def index[T1](self: Traversal[S, tuple[T1]], i: int) -> Traversal[S, T1]: ...
    @overload
    def index[T1, T2](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4, T5](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4, T5]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4, T5, T6](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4, T5, T6]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4, T5, T6, T7](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4, T5, T6, T7]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T1, T2, T3, T4, T5, T6, T7, T8](  # type: ignore[overload-overlap]
        self: Traversal[S, tuple[T1, T2, T3, T4, T5, T6, T7, T8]], i: int
    ) -> UseFieldForAFixedTuple: ...
    @overload
    def index[T](self: Traversal[S, tuple[T, ...]], i: int) -> Traversal[S, T]: ...
    def index(self, i: int) -> Traversal[S, Any] | UseFieldForAFixedTuple:
        """:meth:`Lens.index` below every focus."""
        raise NotImplementedError

    def field[B](self, f: Callable[[A], B]) -> Traversal[S, B]:
        """:meth:`Lens.field` below every focus (``f`` recorded once, at build time)."""
        raise NotImplementedError

    @overload
    def each[V](self: Traversal[S, Map[Any, V]]) -> Traversal[S, V]: ...
    @overload
    def each[V](self: Traversal[S, tuple[V, ...]]) -> Traversal[S, V]: ...
    def each(self) -> Traversal[S, Any]:
        """:meth:`Lens.each` inside every focus (nested collections flatten in order)."""
        raise NotImplementedError

    @overload
    def filter[V](
        self: Traversal[S, Map[Any, V]], pred: Callable[[V], object]
    ) -> Traversal[S, V]: ...
    @overload
    def filter[V](self: Traversal[S, Map[Any, V]], pred: Shorthand) -> Traversal[S, V]: ...
    @overload
    def filter[V](
        self: Traversal[S, tuple[V, ...]], pred: Callable[[V], object]
    ) -> Traversal[S, V]: ...
    @overload
    def filter[V](self: Traversal[S, tuple[V, ...]], pred: Shorthand) -> Traversal[S, V]: ...
    def filter(self, pred: object) -> Traversal[S, Any]:
        """:meth:`Lens.filter` inside every focus."""
        raise NotImplementedError

    @overload
    def reject[V](
        self: Traversal[S, Map[Any, V]], pred: Callable[[V], object]
    ) -> Traversal[S, V]: ...
    @overload
    def reject[V](self: Traversal[S, Map[Any, V]], pred: Shorthand) -> Traversal[S, V]: ...
    @overload
    def reject[V](
        self: Traversal[S, tuple[V, ...]], pred: Callable[[V], object]
    ) -> Traversal[S, V]: ...
    @overload
    def reject[V](self: Traversal[S, tuple[V, ...]], pred: Shorthand) -> Traversal[S, V]: ...
    def reject(self, pred: object) -> Traversal[S, Any]:
        """:meth:`Lens.reject` inside every focus."""
        raise NotImplementedError

    # ---- untyped builders

    def attr(self, name: str) -> Traversal[S, Any]:
        """:meth:`Lens.attr` below every focus (read-only, focus ``Any``)."""
        raise NotImplementedError

    @overload
    def path(self, p: PathLike, /) -> Traversal[Any, Any]: ...
    @overload
    def path[T](self, p: PathLike, t: TypeAdapter[T], /) -> Traversal[S, T]: ...
    @overload
    def path[T](self, p: PathLike, t: TypeForm[T], /) -> Traversal[S, T]: ...
    def path(self, p: PathLike, t: Any = MISSING, /) -> Traversal[Any, Any]:
        """:meth:`Lens.path` below every focus; ``path(p, T)`` adds a ``Check``."""
        raise NotImplementedError

    # ---- runtime checks

    @overload
    def check[T](self, t: TypeAdapter[T], /) -> Traversal[S, T]: ...
    @overload
    def check[T](self, t: TypeForm[T], /) -> Traversal[S, T]: ...
    def check(self, t: Any, /) -> Traversal[S, Any]:
        """:meth:`Lens.check` on every focus: ``get`` raises on the first invalid
        focus; ``has`` counts invalid foci as missing; writes validate per focus."""
        raise NotImplementedError
