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
    """A path stored as a typeful value.

    A `Lens[S, A]` points at one spot of type `A`, its *focus*, inside a value of type
    `S`. It reads the focus with `get`, and it builds a new `S` with the focus changed
    with `set`, `update`, `unset`, and `pop`. Nothing is changed in place: every write
    returns a new value. mypy checks each read and each write against `S` and `A`.

    You do not call `Lens(...)` yourself. Start from [`at`][triefocals._api._At], and
    step in with `/`, `//`, `.key`, `.index`, and `.field`; or build one from a getter
    and a setter with [`Lens.of`][triefocals.Lens.of]. Each step returns a new lens.

    A lens is a plain value. Two lenses with the same steps are equal, a lens prints as
    the code that builds it, and the functions [`get`][triefocals.get],
    [`set_`][triefocals.set_], [`update`][triefocals.update],
    [`unset`][triefocals.unset], and [`pop`][triefocals.pop] take a lens wherever they
    take a raw path, with the same results as the methods here.

    Guide: [Lenses](guide/03-lenses.md).

    Example:
        ```python
        from dataclasses import dataclass

        from immutables import Map

        from triefocals import at


        @dataclass(frozen=True)
        class Inventory:
            counts: Map[str, int]


        apples = at[Inventory].field(lambda i: i.counts) / "apples"  # Lens[Inventory, int]

        inv = Inventory(Map(apples=3))
        assert apples.get(inv) == 3
        assert apples.set(inv, 5) == Inventory(Map(apples=5))
        assert apples.update(inv, lambda n: n + 1) == Inventory(Map(apples=4))
        assert inv == Inventory(Map(apples=3))  # unchanged
        ```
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
        """Read the focus in a value.

        A missing focus raises `KeyError`, unless you pass `default`. A level on the way
        that is missing or `None` makes the focus missing. A `None` at the focus is a
        value like any other, and you get it back.

        Guide: [Reading and
        writing](guide/03-lenses.md#reading-and-writing-get-set-update-has-and-unset).

        Args:
            s: The value to read from.
            default: What to return when the focus is missing. It covers the whole path,
                not only its last step. `None` is a real default.

        Returns:
            The focus, an `A`; or `A | D` when you pass a default of type `D`.

        Raises:
            KeyError: The focus is missing and no `default` was given. The message is
                the lens, so it names the path.
        """
        # For a default on the last step only, get the prefix first (prefix.get(s), then
        # the rest with default), so that a missing prefix still raises. A Lens.of getter
        # that raises KeyError reads as missing.
        # Checks (V5, planned): a .check on the path whose value fails validation raises
        # pydantic.ValidationError, even when default is given: invalid data is an error,
        # not an absence (unlike has). A mid-chain check validates the intermediate value
        # at its position; a trailing one validates the result.
        found = next(iter(collect(self.steps, s)), MISSING)
        if found is not MISSING:
            return found
        if default is NO_DEFAULT:
            raise KeyError(self)
        return default

    def set(self, s: S, v: A) -> S:
        """Build a new value with the focus replaced.

        `s` is not changed, and a write of the value that is already there returns `s`
        itself.

        Missing levels on the way are created, and a level that holds `None` counts as
        missing. Under `at[T]`, each one is the empty value of its declared type:
        `Map()`, `()`, or a record whose fields all have defaults. With no declared
        type, a `.key` step creates a `Map()` and an `.index` step creates a `tuple`. An
        `.index(i)` step does not pad: it replaces below the length, appends at the
        length, and raises `IndexError` past it.

        Guide: [What a write creates](guide/03-lenses.md#what-a-write-creates).

        Args:
            s: The value to write into.
            v: The new focus. mypy checks that it is an `A`.

        Returns:
            The new value, an `S`.

        Raises:
            KeyError: A missing level cannot be created: a record with a field that has
                no default; a level under `/ k` with an int key, an attribute, or a
                [`Lens.of`][triefocals.Lens.of] step, when nothing declares its type.
            TypeError: A `str` or a `bytes` is on the way; the lens has an `.attr` step,
                which is read-only; or a raw-path step would create something other than
                the declared type.
            IndexError: An `.index(i)` step points past the end of its tuple.
        """
        # The creation rules are _forms.create; raw-path tokens pad with None, as pydash.
        # customizer= arrives in V8.
        # Checks (V5, planned): v is validated by every trailing .check (strict;
        # ValidationError, nothing written). The old value is not validated, so set can
        # overwrite bad data, and mid-chain checks don't re-validate the rebuilt subtree. A
        # Check can't create a missing intermediate itself; the next structural step after
        # it decides (at().path("a").check(T).key("b") creates a as Map()).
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
        """Build a new value with the focus replaced by the result of a function.

        The function receives the current focus and returns the new one. `s` is not
        changed, missing levels on the way are created as [`set`][triefocals.Lens.set]
        creates them, and when the function returns the value it was given, you get `s`
        itself back.

        Guide: [Reading and
        writing](guide/03-lenses.md#reading-and-writing-get-set-update-has-and-unset).

        Args:
            s: The value to write into.
            f: Called as `f(value)`. A function of two or three parameters is called as
                `f(value, key)` or `f(value, key, parent)`, where `key` addresses the
                focus inside `parent`. mypy checks that it takes an `A` and returns one.
            default: Passed to `f` in place of the focus when the focus is missing. It
                must be an `A`.

        Returns:
            The new value, an `S`.

        Raises:
            KeyError: The focus is missing and no `default` was given.
            TypeError: `f` is not callable. To write a constant, use
                [`set`][triefocals.Lens.set]. Also raised where `set` raises it.
        """
        # f is called by arity like a pydash callback (pydash.helpers.callit, arg count
        # computed once per call); key is None under a Lens.of step or for the identity
        # lens. The 1-argument overload comes first so plain lambdas are fully checked. No
        # iteratee shorthands: a "name" pluck would change the type. f never sees None for
        # "missing".
        # Checks (V5, planned): every .check on the path validates the old value at its
        # position on the way down (Ctx(validate_old=True)), so f really receives an A; a
        # missing leaf's default is not validated going in. f's result is validated by the
        # trailing checks, as for set. ValidationError in either case, nothing written.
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
        """Tell whether the focus exists in a value.

        A `None` at the focus counts as present. A level on the way that is missing or
        `None` makes the answer `False`; `has` does not raise for a missing focus.

        Args:
            s: The value to look in.

        Returns:
            `True` when [`get`][triefocals.Lens.get] would find the focus.
        """
        # A Lens.of getter raising KeyError reads as missing. A .check (V5, planned) whose
        # value fails validation also counts as missing, never an exception: the read
        # catches ValueError (pydantic.ValidationError is one), as pydash has does. So
        # at().path("a", int).has(Map(a="x")) is False while .get raises.
        return next(iter(collect(self.steps, s)), MISSING) is not MISSING

    def has_all(self, s: S) -> bool:
        """Tell whether every focus exists in a value.

        A lens has exactly one focus, so this is [`has`][triefocals.Lens.has]. It is
        here so that code can treat a lens and a traversal alike, once traversals
        arrive.

        Args:
            s: The value to look in.

        Returns:
            `True` when the focus exists in `s`.
        """
        return self.has(s)

    def unset(self, s: S) -> S:
        """Build a new value without the focus.

        `s` is not changed. When the focus is missing, you get `s` itself back, and
        nothing is created. Removing an element of a sequence shifts the later elements
        down.

        The removal rule of [`unset`][triefocals.unset] applies, and the declared type
        comes from the lens: under `at[dict[str, int]]` a key of the `dict` can be
        removed, and under `at()` it cannot. A slot of a fixed tuple or a field of a
        record is set to `None` when its declared type admits `None`, and refused
        otherwise.

        Guide: [Why a removal can be
        refused](guide/02-paths.md#why-a-removal-can-be-refused) and [Where the type
        comes from](guide/02-paths.md#where-the-type-comes-from).

        Args:
            s: The value to remove from.

        Returns:
            The new value, an `S`.

        Raises:
            TypeError: The focus sits where an entry cannot vanish; the lens has an
                `.attr` step or a [`Lens.of`][triefocals.Lens.of] step whose focus is
                present; or the lens has no steps: its focus is `s` itself, and there is
                nothing to remove it from.
        """
        # The refusal is decided by type before data. at(v)'s bare type(v) doesn't count as
        # a declaration. The root raises the same TypeError as every other spelling of the
        # empty path (unset(s, []), docs/differences-from-pydash.md section 7).
        # Checks (V5, planned) don't validate anything on unset; a trailing .check is
        # see-through (at().path("a", int).unset(s) removes a whatever its value).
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
        """Remove the focus, and return it with the new value.

        `lens.pop(s)` is `(lens.get(s), lens.unset(s))` in one walk.

        Args:
            s: The value to remove from.
            default: What to return as the focus when it is missing. `None` is a real
                default.

        Returns:
            The pair `(focus, new_s)`. When the focus is missing and `default` is given,
            the pair is `(default, s)`, with `s` itself.

        Raises:
            KeyError: The focus is missing and no `default` was given.
            TypeError: [`unset`][triefocals.Lens.unset] refuses this removal. `default`
                does not help: the refusal is decided by type, before the read.
        """
        # A None leaf is a value. A .check (V5, planned) on the path validates the returned
        # value, as get. The persistent, path-generalized pydash.pop.
        return _pop_steps(self.steps, s, default, self, self.root)

    # ---- composition

    @overload
    def then[B](self, other: Lens[Never, B]) -> Lens[Any, B]: ...
    @overload
    def then[B](self, other: Lens[A, B]) -> Lens[S, B]: ...
    @overload
    def then[B](self, other: Traversal[A, B]) -> Traversal[S, B]: ...
    def then(self, other: Lens[Any, Any] | Traversal[A, Any]) -> Lens[Any, Any] | Traversal[S, Any]:
        """Compose two lenses: this one, then another from where it ends.

        Where this lens focuses a part, `other` continues from that part. `a.then(b)` is
        also written `a / b`.

        Guide: [Composing lenses: `then`](guide/03-lenses.md#composing-lenses-then).

        Args:
            other: A lens whose source type is the focus type of this one.

        Returns:
            A `Lens[S, B]`, where `B` is the focus type of `other`. It keeps the
            declared type of this lens.

        Example:
            ```python
            from immutables import Map

            from triefocals import at

            type User = Map[str, Map[str, str]]

            address = at[User] / "address"
            city = at[Map[str, str]] / "city"

            user_city = address.then(city)  # Lens[User, str]
            assert user_city.get(Map(address=Map(city="Paris"))) == "Paris"
            assert user_city == address / city
            ```
        """
        # Steps are concatenated, self.root kept; associative. An identity without a
        # declared root (at(), and at itself) composed with other returns other itself,
        # root included, so a chain folded from the identity (reduce(truediv, lenses, at))
        # creates what the hand-written chain creates (triefocals-4az.86.35). A lens then
        # a traversal will be a Traversal (V6, planned: NotImplementedError for now).
        if not self.steps and self.root is None:
            return cast("Lens[Any, Any]", other)
        if isinstance(other, Traversal):
            raise NotImplementedError
        return cast("Lens[S, Any]", self._extend(*other.steps))

    def __call__(self, v: S) -> Focus[S, A]:
        """`lens(v)` attaches the value `v`: a `Focus` at this lens's spot in `v`.

        `at[T](v)` is the common case: a [`Focus`][triefocals.Focus] on `v` that knows
        the full type `T`, so that a write creates missing levels as `T` declares them.
        `at(v)` knows only `type(v)`.

        Guide: [Giving the full type:
        `at[T](v)`](guide/04-focus.md#giving-the-full-type-attv).

        Args:
            v: The value to attach. mypy checks that it is an `S`.

        Returns:
            A `Focus[S, A]` on `v`. `lens(v).get()` is `lens.get(v)`, and the same holds
            for every method.

        Raises:
            TypeError: `v` is a type: compose lenses with `/` or `.then`. Also raised
                when `v` is not an instance of the class this lens declares.

        Example:
            ```python
            from immutables import Map

            from triefocals import at

            type Trips = Map[str, Map[str, int]]

            leg = at[Trips] / "Leyton" / "Waterloo"
            trips: Trips = Map()
            assert leg(trips).set(3) == Map(Leyton=Map(Waterloo=3))
            assert leg(trips).set(3) == leg.set(trips, 3)
            ```
        """
        # The root is kept as the focus's form (sound-creation.md Q2). The runtime checks
        # only what is O(1) (sound-creation.md Q2c): v is not a type, and v is an instance
        # of the class root stands for (aliases, Annotated, NewType unwrapped; unions,
        # TypeVars and Any skipped). What v holds inside is not validated.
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
        """`lens / k` steps into one exact item; `lens / other_lens` composes.

        - With a key on the right, `/` is [`getitem`][triefocals.Lens.getitem]. The key
          is taken as it is and never parsed, so `lens / "a.b"`, `lens / "[0]"`, and
          `lens / ("A", "B")` are each one key. This is the spelling for a key that
          comes from your data.
        - With a lens on the right, `/` is [`then`][triefocals.Lens.then].

        `/` is typed. On a `Map[K, V]` focus the key must be a `K`, and the new focus is
        a `V`. On a `tuple[E, ...]` focus the key is an `int`, and the new focus is an
        `E`. For a field of a record, use `.field(lambda r: r.x)`; for a raw path, use
        `//`.

        Guide: [Inline paths: `/` and `//`](guide/03-lenses.md#inline-paths--and-) and
        [When to write `.key(k)` instead of
        `/ k`](guide/03-lenses.md#when-to-write-keyk-instead-of--k).

        Args:
            other: A key, or a lens.

        Returns:
            The lens one step further in.

        Example:
            ```python
            from immutables import Map

            from triefocals import at

            visits = at[Map[str, int]]
            station = "St. Pancras"  # a key from your data, with a dot in it
            assert (visits / station).set(Map(), 1) == Map({"St. Pancras": 1})
            ```
        """
        # / is un-hinted: its name doesn't say which kind of container it steps into, so a
        # write through a missing level with no declared type creates Map() for a non-int
        # key and raises KeyError for an int key (it fits both a Map[int, V] and a tuple).
        # .key/.index say which, and create it; at[T] decides whatever the name
        # (sound-creation.md Q1).
        # A key that is itself a Lens or Traversal is not supported through /: a lens on
        # the right always composes (use .key). / takes no attribute names and no lambdas:
        # Python typing has no keyof to check a name against a record, and a lambda
        # overload would make callable Map keys ambiguous at runtime. Untyped, at() / "x"
        # still reads a record attribute at runtime.
        if isinstance(other, Lens | Traversal):
            return self.then(other)
        return self._getitem(other)

    def __floordiv__(self, p: PathLike) -> Lens[Any, Any]:
        """`lens // p` appends the raw path `p`; what follows is untyped.

        `//` is [`path`][triefocals.Lens.path] as an operator. The path is parsed as
        pydash parses it, and the result is a `Lens[Any, Any]`: a raw path is a string,
        so mypy cannot know what it points to.

        Guide: [Inline paths: `/` and `//`](guide/03-lenses.md#inline-paths--and-).

        Args:
            p: A raw path, such as `"a.b[0]"` or `["a", "b", 0]`.

        Returns:
            A `Lens[Any, Any]` that continues along `p`.

        Raises:
            TypeError: `p` is not a `str`, an `int`, or a `list`. A tuple is one key,
                and a key or a lens goes through `/`.
        """
        if isinstance(p, str | int | list):  # PathLike
            return self.path(p)
        raise TypeError(
            f"lens // needs a raw path (str/int/list); got {p!r}; a lens or a key goes through /"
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
        """Step into one exact item: a key of a `Map`, or an index of a `tuple`.

        This is `/ k` as a method, with the same types. Like `/`, it does not say
        whether a missing level is a `Map` or a `tuple`; [`key`][triefocals.Lens.key]
        and [`index`][triefocals.Lens.index] do.

        Guide: [The builders](guide/03-lenses.md#the-builders).

        Args:
            k: A key of a `Map[K, V]` focus, taken as it is; or an `int` index into a
                `tuple[E, ...]` focus.

        Returns:
            A lens on that item, a `Lens[S, V]` or a `Lens[S, E]`. On a fixed tuple such
            as `tuple[int, str]`, mypy gives a type with no methods: use
            `.field(lambda t: t[0])` there.
        """
        # Un-hinted, like /: a write through a missing level with no declared type creates
        # Map() for a non-int k and raises KeyError for an int k. at[T] always decides.
        # Reads and writes of an existing container are the same as .key/.index.
        return self._getitem(k)

    def _getitem(self, k: object) -> Lens[S, Any]:
        return cast("Lens[S, Any]", self._extend(Prop(k, unhinted=True)))

    def key[K, V](self: Lens[S, Map[K, V]], k: K) -> Lens[S, V]:
        """Step into the value at one key of a `Map`.

        The key is taken as it is and never parsed, and it may be any hashable value, an
        `int` included. `.key(k)` reads as `/ k` does, and it also says that a missing
        level is a `Map`: with no declared type, a write creates a `Map()` there.

        Guide: [When to write `.key(k)` instead of
        `/ k`](guide/03-lenses.md#when-to-write-keyk-instead-of--k).

        Args:
            k: The key. On a `Map[K, V]` focus, mypy checks that it is a `K`.

        Returns:
            A `Lens[S, V]` on the value at `k`.

        Example:
            ```python
            from immutables import Map

            from triefocals import at

            slot = at().key("stack").key(3)
            assert slot.set(Map(), "x") == Map(stack=Map({3: "x"}))  # an int key, in a Map
            ```
        """
        # One Prop(k) step (the same step a raw-path key token makes, so repr merges it
        # into .path('...')). Typed on a Map focus only (a hint: .index is the tuple
        # spelling, / and .getitem take both). At runtime it reads/writes whatever
        # container is there, dispatching like pydash.get. Under at[T] the missing level
        # is created as its declared type instead.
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
        """Step into one element of a `tuple[T, ...]`.

        `.index(i)` reads as `/ i` does, and it also says that a missing level is a
        `tuple`. A write does not pad: it replaces below the length, appends at the
        length, and raises `IndexError` past it. A negative `i` counts from the end.

        For a fixed tuple such as `tuple[int, str]`, step in with
        `.field(lambda t: t[0])`, which gives each slot its own type.

        Guide: [Stepping into a fixed
        tuple](guide/03-lenses.md#stepping-into-a-fixed-tuple).

        Args:
            i: The index.

        Returns:
            A `Lens[S, T]` on element `i`. On a fixed tuple of two to eight slots, mypy
            gives a type with no methods instead, so that the `.get` or `.set` after it
            is flagged.

        Example:
            ```python
            from triefocals import at

            second = at[tuple[int, ...]].index(1)
            assert second.get((10, 20, 30)) == 20
            assert second.set((10, 20, 30), 0) == (10, 0, 30)
            assert second.set((10,), 20) == (10, 20)  # appends at the end
            ```
        """
        # One Prop(i, seq=True) step, typed on a tuple focus only (a hint, like .key for
        # Map): a missing level is created as its declared type under at[T], else as a
        # tuple. Raw paths pad with None, as pydash. A negative index past the start is
        # missing on reads and IndexError on writes.
        return cast("Lens[S, Any]", self._extend(Prop(i, seq=True)))

    def field[B](self, f: Callable[[A], B]) -> Lens[S, B]:
        """Step into what a function reads: attributes and subscripts.

        Pass a function that reads the spot you mean, such as
        `lambda u: u.address.city`. `.field` calls it once, when the lens is built, on a
        *proxy*: a stand-in object that notes each attribute and each subscript the
        function reads. That chain of steps is the lens. mypy checks the function like
        any other code, so a misspelled attribute is an error, and the focus type is the
        function's return type. A function that returns its argument, `lambda c: c`,
        reads nothing, and `.field` returns the lens it was called on.

        This is the step for a *record*, a value with named fields: a dataclass, a
        namedtuple, a pydantic model. A write replaces the field with `copy.replace`.

        Guide: [A path written as code:
        `.field`](guide/02-paths.md#a-path-written-as-code-field) and [What `.field`
        refuses](guide/02-paths.md#what-field-refuses).

        Args:
            f: A function that only reads: attributes and subscripts of its argument,
                and it returns what it read.

        Returns:
            A `Lens[S, B]`, where `B` is the return type of `f`.

        Raises:
            FieldRecordError: `f` does more than read: an operator, a comparison, `len`,
                a loop, a call on the value, or a return of something else.

        Example:
            ```python
            from dataclasses import dataclass

            from triefocals import at


            @dataclass(frozen=True)
            class Item:
                name: str
                price: float


            @dataclass(frozen=True)
            class Cart:
                items: tuple[Item, ...]


            first_price = at[Cart].field(lambda c: c.items[0].price)  # Lens[Cart, float]

            cart = Cart((Item("jazz club", 38.0),))
            assert first_price.get(cart) == 38.0
            assert first_price.set(cart, 30.0) == Cart((Item("jazz club", 30.0),))
            ```
        """
        # An int subscript is noted as an index step (a missing level becomes a tuple, so
        # use .key(0) for Map[int, V]), any other subscript as a key step.
        # If f calls something (getattr(q, name), which reaches the proxy as q.x but is
        # typed Any) or reads a dunder, the lens reads but every write through it raises
        # TypeError (its bytecode is scanned once, here; triefocals-4az.86.35): spell the
        # access q.x or q[k].
        # No step recorded (lambda c: c): the same lens, as at / lens is lens.
        steps = record(f)
        return cast("Lens[S, B]", self._extend(*steps) if steps else self)

    # ---- traversal builders (V6, planned; self-typed: only on Map / tuple foci)

    @overload
    def each[V](self: Lens[S, Map[Any, V]]) -> Traversal[S, V]: ...
    @overload
    def each[V](self: Lens[S, tuple[V, ...]]) -> Traversal[S, V]: ...
    def each(self) -> Traversal[S, Any]:
        """Focus every item of a collection. Planned.

        This method raises `NotImplementedError` for now. See
        [Planned](reference.md#planned).

        Returns:
            A traversal, which is a lens with many focuses.

        Raises:
            NotImplementedError: Always, for now.
        """
        # Spec (V6). Focus every value of a Map[K, V] or tuple[V, ...] focus: a Traversal.
        # One Select(None) step. Map values in iteration order, tuple elements in index
        # order; an empty collection has zero foci. At runtime also works on a plain
        # dict/list (copy-on-write) and a namedtuple; str/bytes or a non-collection ->
        # TypeError when an op reaches it. A missing (or None) collection has zero foci:
        # get -> [], set/update leave s unchanged (a Select can't create its collection),
        # has_all -> False.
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
        """Focus the items of a collection that pass a test. Planned.

        This method raises `NotImplementedError` for now. See
        [Planned](reference.md#planned).

        Args:
            pred: The test.

        Returns:
            A traversal, which is a lens with many focuses.

        Raises:
            NotImplementedError: Always, for now.
        """
        # Spec (V6). Like each, restricted by pred: one Select(freeze(pred)) step. pred is
        # any pydash predicate (_steps.Shorthand): a callable called by arity (value, key,
        # collection), "path" (property truthiness), {"k": v} (matches), ["path", value]
        # (matches_property). dict/list shorthands are frozen at build time (Map/tuple),
        # so the optic stays hashable; mutating the dict afterwards has no effect.
        # The predicate sees the values before the write, once per op: after t.set(s, v) a
        # focus whose new value no longer matches is not a focus of t any more, so
        # t.get(t.set(s, v)) == [v, ...] only when v satisfies pred (see
        # testing.check_traversal_laws).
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
        """Focus the items of a collection that fail a test. Planned.

        This method raises `NotImplementedError` for now. See
        [Planned](reference.md#planned).

        Args:
            pred: The test.

        Returns:
            A traversal, which is a lens with many focuses.

        Raises:
            NotImplementedError: Always, for now.
        """
        # Spec (V6). The complement of filter: one Select(freeze(pred), negate=True) step;
        # same predicate forms.
        raise NotImplementedError

    # ---- untyped builders

    def attr(self, name: str) -> Lens[S, Any]:
        """Step into an attribute by name, for reading only.

        Use it when the name is not known until the program runs. The source type is
        kept and the focus is `Any`, so nothing could check what a write stores there,
        and every write through the lens raises `TypeError`. To write a field, step in
        with [`field`][triefocals.Lens.field].

        Guide: [The builders](guide/03-lenses.md#the-builders).

        Args:
            name: The attribute name.

        Returns:
            A `Lens[S, Any]` that reads the attribute. Its `set`, `update`, `unset`, and
            `pop` raise `TypeError`.

        Example:
            ```python
            from dataclasses import dataclass

            import pytest

            from triefocals import at


            @dataclass(frozen=True)
            class Item:
                name: str
                price: float


            price = at[Item].attr("price")
            assert price.get(Item("karaoke room", 40.0)) == 40.0

            with pytest.raises(TypeError):
                price.set(Item("karaoke room", 40.0), 35.0)
            ```
        """
        # One Prop(name) step: reads dispatch like pydash.get (item first on
        # mappings/sequences, getattr on objects). copy.replace checks a field's name,
        # never its value, hence the refusal, raised before looking at the data
        # (refuse-corner-writes-at-runtime, triefocals-4az.86.35). merge and omit through
        # it are refused too.
        return cast("Lens[S, Any]", self._extend(Prop(name, record=True, readonly=_attr_readonly(name))))

    @overload
    def path(self, p: PathLike, /) -> Lens[Any, Any]: ...
    @overload
    def path[T](self, p: PathLike, t: TypeAdapter[T], /) -> Lens[S, T]: ...
    @overload
    def path[T](self, p: PathLike, t: TypeForm[T], /) -> Lens[S, T]: ...
    # MISSING marks "no type passed" (None is a valid type form: NoneType).
    def path(self, p: PathLike, t: Any = MISSING, /) -> Lens[Any, Any]:
        """Step in along a raw path; what follows is untyped.

        This is `// p` as a method. The path is parsed as pydash parses it, and the
        result is a `Lens[Any, Any]`: a raw path is a string, so mypy cannot know what
        it points to.

        Guide: [The builders](guide/03-lenses.md#the-builders).

        Args:
            p: A raw path, such as `"a.b[0]"` or `["a", "b", 0]`. An empty list adds no
                step.
            t: Planned: a type to check the focus against at runtime. Passing one raises
                `NotImplementedError` for now.

        Returns:
            A `Lens[Any, Any]` that continues along `p`.

        Raises:
            NotImplementedError: `t` was given.

        Example:
            ```python
            from immutables import Map

            from triefocals import at

            city = at[Map[str, object]].path("address.city")
            assert city.get(Map(address=Map(city="Paris"))) == "Paris"
            ```
        """
        # p is parsed into Prop steps (see triefocals.PathLike). path(p, T) (V5, planned)
        # is path(p).check(T): the focus is T, checked at runtime with strict pydantic
        # validation; see check. Steps: the Prop steps of p, then one Check.
        if t is MISSING:
            return cast("Lens[Any, Any]", self._extend(*parse(p)))
        raise NotImplementedError

    # ---- runtime checks (V5, planned: NotImplementedError for now)

    @overload
    def check[T](self, t: TypeAdapter[T], /) -> Lens[S, T]: ...
    @overload
    def check[T](self, t: TypeForm[T], /) -> Lens[S, T]: ...
    def check(self, t: Any, /) -> Lens[S, Any]:
        """Narrow the focus to a type, checked when the program runs. Planned.

        This method raises `NotImplementedError` for now. See
        [Planned](reference.md#planned).

        Args:
            t: The type to check the focus against.

        Returns:
            A `Lens[S, T]`.

        Raises:
            NotImplementedError: Always, for now.
        """
        # Spec (V5). Narrow the focus to T and enforce it at runtime: one Check step.
        # Works on any focus (typically Any from .path/.attr/at()). t is a type form (PEP
        # 747 TypeForm[T]: int, Map[str, int], a pydantic model, a dataclass, int | None,
        # Literal[...], Annotated[...], a PEP 695 alias) or a TypeAdapter[T]. The adapter
        # is built once per type form (_pydantic.as_adapter, LRU-cached), not per op.
        #
        # Validation is adapter.validate_python(v, strict=True): no coercion, so the lens
        # laws hold. Map[K, V] validates keys and values (triefocals installs a strict
        # pydantic schema for Map at import); a dict is not a Map. Leaf-only semantics:
        #
        # * reads (get) validate the value at the check's position:
        #   pydantic.ValidationError on failure; has/has_all return False instead (invalid
        #   counts as missing);
        # * update validates the old value on the way down, and f's result;
        # * set validates only the written value, not the old one, so it can overwrite bad
        #   data;
        # * a mid-chain check (more structural steps after it) validates only on the way
        #   down; it doesn't re-validate the rebuilt subtree after a write.
        #
        # The value stored and returned is always the input, never pydantic's copy, so
        # l.set(s, l.get(s)) is s still holds. A check doesn't move the focus: an
        # updater's key/parent are those of the position it checks.
        #
        # Known limit: pydantic doesn't revalidate stdlib dataclass instances, so
        # .check(SomeDataclass) only checks the instance type; check its leaves.
        raise NotImplementedError

    # ---- custom lenses

    @classmethod
    def of(
        cls, get: Callable[[S], A], set: Callable[[S, A], S], name: str | None = None
    ) -> Lens[S, A]:
        """Build a lens from a getter and a setter.

        This is for a spot that the steps cannot reach: a computed view, or a value kept
        in a form of your own. Write the two types in brackets, since mypy cannot infer
        them from two lambdas: `Lens[User, int].of(...)`.

        The lens laws say what a getter and a setter owe each other, and
        [`check_laws`][triefocals.testing.check_laws] asserts them in a test. A lens
        built here composes like any other, but it cannot create its own source when
        that is missing, and its focus cannot be removed.

        Guide: [`Lens.of`: a lens from a getter and a
        setter](guide/08-custom-lenses.md#lensof-a-lens-from-a-getter-and-a-setter).

        Args:
            get: Called as `get(s)`; returns the focus. It raises `KeyError` to say that
                the focus is missing.
            set: Called as `set(s, a)`; returns a new `s` with the focus replaced by
                `a`, and leaves `s` unchanged.
            name: A name for the lens to print: `Lens.of(get, set, 'age')`.

        Returns:
            A `Lens[S, A]`.

        Example:
            ```python
            from dataclasses import dataclass, replace

            from triefocals import Lens


            @dataclass(frozen=True)
            class Thermostat:
                celsius: float


            fahrenheit = Lens[Thermostat, float].of(
                lambda t: t.celsius * 9 / 5 + 32,
                lambda t, f: replace(t, celsius=(f - 32) * 5 / 9),
                "fahrenheit",
            )

            assert fahrenheit.get(Thermostat(100.0)) == 212.0
            assert fahrenheit.set(Thermostat(100.0), 32.0) == Thermostat(0.0)
            ```
        """
        # One Custom step. Under it, a missing source is KeyError on a write, unset of a
        # present focus is TypeError, and an updater's key is None.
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
