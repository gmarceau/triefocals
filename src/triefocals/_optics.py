"""First-class optics: the ``Lens`` class (V4) and its shared base ``_Optic``.

Data model
----------

An optic is a frozen, slotted dataclass holding a flat ``steps: tuple[Step, ...]``
and a ``root`` (the ``T`` of ``at(T)``, used only by repr, excluded from equality
and hashing). Builders return new optics with one more step appended
(:meth:`_Optic._extend`); :meth:`Lens.then` concatenates the two step tuples. So a
lens built from many steps is one object holding one tuple, ``then`` is
associative by construction, and two optics are equal when their steps are
(``at(Inventory).path("a") == at().path("a")``). An optic is hashable when every
step payload is.

``Lens[S, A]`` focuses *exactly one* value of type ``A`` inside an ``S``. Both type
parameters are phantom (the runtime never looks at them) and invariant (``get``
returns ``A`` and ``set`` takes ``A``; ``set`` takes and returns ``S``). Invariance is
why the typed builders are written for ``Map``/``tuple`` foci only, not
``Mapping``/``Sequence``. A ``Lens`` never holds a multi-focus step (``Select``,
added with ``Traversal`` in V6).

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
* ``.attr`` and ``.path`` are untyped: their focus is ``Any``.
* ``.check(T)`` and ``.path(p, T)`` (V5) narrow any focus to ``T`` and back that up
  at runtime with a strict pydantic check (a ``Check`` step). ``T`` is a
  ``type[T]``, or a ``TypeAdapter[T]`` for forms mypy can't take as ``type[T]``
  (unions, ``Literal``, ``Annotated``...): ``.check(TypeAdapter(int | None))`` is a
  ``Lens[S, int | None]``.
* Inside the class body ``set`` names the method, so annotations that need the
  builtin must spell ``builtins.set[...]``.

Later verticals extend this module in place: ``Traversal`` with ``.each``/``.filter``/``.reject`` and the ``then`` overloads
returning it (V6), ``.find``/``.find_last`` (V7), ``customizer=`` on
``set``/``update`` (V8), the builder-chain repr (V9).
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Hashable
from typing import Any, cast, overload

from immutables import Map
from pydantic import TypeAdapter
from pydash import helpers as _pydash_helpers

from triefocals._engine import Ctx, collect, over
from triefocals._paths import PathLike, parse
from triefocals._sentinel import DELETE, MISSING, NO_DEFAULT
from triefocals._record import record
from triefocals._steps import Check, Custom, Prop, Step

__all__ = ["Lens"]

_callit = cast("Callable[..., object]", _pydash_helpers.callit)
"""pydash ``callit`` (untyped upstream): call by arity, passing only the args it takes."""
_getargcount = cast("Callable[[Callable[..., object], int], int]", _pydash_helpers.getargcount)
"""pydash ``getargcount``: computed once per op and passed to ``callit``."""


@dataclasses.dataclass(frozen=True, slots=True)
class _Optic:
    """Shared base of ``Lens`` (and ``Traversal``, V6): the steps and the root.

    Builder logic lives once in :meth:`_extend`; each subclass declares its own
    typed builders to adjust the types.
    """

    steps: tuple[Step, ...]
    """The path, in order. Steps are private types; this is the only place users
    see them (e.g. to inspect or compare optics)."""

    root: object = dataclasses.field(default=None, compare=False)
    """The ``T`` passed to ``at(T)``; ``None`` for ``at()``/``path(...)``. Used only by
    repr (``at(Inventory).path('counts')`` vs ``at().path('counts')``). Kept by
    builders and by ``then`` (the left operand's root wins)."""

    def _extend(self, *steps: Step) -> Any:
        """A new optic of the same class with ``steps`` appended and the same root.

        Typed ``Any``: each public builder stub states its precise result type.
        """
        return type(self)(self.steps + steps, self.root)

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

        apples = at(Inventory).field(lambda i: i.counts).key("apples")  # Lens[Inventory, int]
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
    def get[D](self, s: S, default: D) -> A | D: ...
    # The runtime implementation behind the overloads above (mypy checks callers
    # against those). NO_DEFAULT marks "no default passed", so None is a real default.
    def get(self, s: S, default: object = NO_DEFAULT) -> object:
        """The focus in ``s``.

        Missing focus (absent key, index past the end, missing or ``None``
        intermediate, or a ``Lens.of`` getter that raises ``KeyError``): returns
        ``default`` if given, else raises ``KeyError``. A ``None`` *leaf* is a real
        value and is returned. The default is opt-in, so ``get(s) -> A`` is exact.
        Same as ``triefocals.get(s, lens)``.

        A ``.check`` on the path whose value fails validation raises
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

        Missing and ``None`` intermediates are created (``Map()`` for a key step,
        a ``None``-padded ``tuple`` for an index step). A ``Lens.of`` step can't
        create its source: if the value under it is missing -> ``KeyError``.
        Writing ``v`` that ``is`` the current value returns ``s`` itself
        (``l.set(s, l.get(s)) is s``). ``str``/``bytes`` in the way -> ``TypeError``.
        ``customizer=`` arrives in V8.

        Checks (V5): ``v`` is validated by every trailing ``.check`` (strict;
        ``ValidationError``, nothing written). The old value is not validated, so
        ``set`` can overwrite bad data, and mid-chain checks don't re-validate the
        rebuilt subtree. A ``Check`` can't create a missing intermediate itself; the
        next structural step after it decides (``at().path("a").check(T).key("b")``
        creates ``a`` as ``Map()``).
        """
        return cast("S", over(self.steps, s, lambda old, key, parent: v, Ctx()))

    @overload
    def update(self, s: S, f: Callable[[A], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, s: S, f: Callable[[A, Any], A], *, default: A = ...) -> S: ...
    @overload
    def update(self, s: S, f: Callable[[A, Any, Any], A], *, default: A = ...) -> S: ...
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

        Checks (V5): every ``.check`` on the path validates the old value at its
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

        return cast("S", over(self.steps, s, leaf, Ctx()))

    def has(self, s: S) -> bool:
        """True when the focus exists in ``s`` (a ``None`` leaf counts).

        A missing segment anywhere on the path, or a ``Lens.of`` getter raising
        ``KeyError``, -> False. A ``.check`` whose value fails validation also counts
        as missing -> False, never an exception: the read catches ``ValueError``
        (``pydantic.ValidationError`` is one), as pydash ``has`` does. So
        ``at().path("a", int).has(Map(a="x"))`` is False while ``.get`` raises.
        """
        return next(iter(collect(self.steps, s)), MISSING) is not MISSING

    def has_all(self, s: S) -> bool:
        """Every focus exists. A lens has exactly one focus, so this equals
        :meth:`has` (a failed ``.check`` included); it exists so code can treat lenses
        and traversals (V6) alike."""
        return self.has(s)

    def unset(self, s: S) -> S:
        """A copy of ``s`` without the focus.

        Missing focus (or missing/``None`` intermediate) -> ``s`` itself; nothing is
        created. Removing a sequence element shifts later ones down. A focus that
        can't be removed -> ``TypeError``: a dataclass/namedtuple/record field
        (``.attr``/``.field`` on a record), or a ``Lens.of`` focus.

        Checks don't validate anything on unset; a trailing ``.check`` is see-through
        (``at().path("a", int).unset(s)`` removes ``a`` whatever its value).
        """
        if not self.steps:
            raise TypeError("cannot unset the identity lens: nothing to remove the source from")
        new = over(self.steps, s, lambda old, key, parent: DELETE, Ctx(create=False))
        return cast("S", new)

    # ---- composition

    def then[B](self, other: Lens[A, B]) -> Lens[S, B]:
        """``self`` followed by ``other``: steps are concatenated, ``self.root`` kept.

        Associative; ``at()`` / ``at(T)`` (no steps) is the identity. V6 adds an
        overload ``then(Traversal[A, B]) -> Traversal[S, B]``.
        """
        return cast("Lens[S, B]", self._extend(*other.steps))

    def __truediv__[B](self, other: Lens[A, B]) -> Lens[S, B]:
        """``lens / other`` is ``lens.then(other)`` (joins like ``plumbum.local.path``)."""
        return self.then(other)

    def __floordiv__(self, p: PathLike) -> Lens[S, Any]:
        """``lens // "a.b[0]"`` is ``lens.path("a.b[0]")`` (untyped focus)."""
        return self.path(p)

    # ---- typed builders (self-typed: only on Map / tuple foci)

    def key[K, V](self: Lens[S, Map[K, V]], k: K) -> Lens[S, V]:
        """Focus the value at key ``k`` of a ``Map[K, V]`` focus.

        One ``Prop(k)`` step (the same step a raw-path key token makes, so repr
        merges it into ``.path('...')``). Any hashable ``k``, including an ``int``:
        ``.key(3)`` is how to spell an int Map key, which raw paths can't. A missing
        parent is created as ``Map()``. At runtime it reads/writes whatever container
        is there, dispatching like ``pydash.get``.
        """
        return cast("Lens[S, V]", self._extend(Prop(k)))

    def index[T](self: Lens[S, tuple[T, ...]], i: int) -> Lens[S, T]:
        """Focus element ``i`` of a ``tuple[T, ...]`` focus.

        One ``Prop(i, seq=True)`` step: a missing parent is created as a tuple,
        writing past the end pads with ``None``. Negative ``i`` reads from the end;
        a negative index past the start is missing on reads and ``IndexError`` on
        writes.
        """
        return cast("Lens[S, T]", self._extend(Prop(i, seq=True)))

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
        """
        return cast("Lens[S, B]", self._extend(*record(f)))

    # ---- untyped builders

    def attr(self, name: str) -> Lens[S, Any]:
        """Focus attribute ``name`` (untyped: the focus is ``Any``).

        One ``Prop(name)`` step: reads dispatch like ``pydash.get`` (item first on
        mappings/sequences, ``getattr`` on objects); writes on records go through
        ``copy.replace``. Prefer :meth:`field` on typed records.
        """
        return cast("Lens[S, Any]", self._extend(Prop(name)))

    @overload
    def path(self, p: PathLike, /) -> Lens[S, Any]: ...
    @overload
    def path[T](self, p: PathLike, t: TypeAdapter[T], /) -> Lens[S, T]: ...
    @overload
    def path[T](self, p: PathLike, t: type[T], /) -> Lens[S, T]: ...
    # MISSING marks "no type passed" (None is a valid type form: NoneType).
    def path(self, p: PathLike, t: Any = MISSING, /) -> Lens[S, Any]:
        """Focus a raw pydash path below the current focus.

        ``p`` is parsed exactly like the pydash-style functions' paths (``"a.b[0]"``,
        ``["a", 0]``, ``3``; see ``triefocals.PathLike``) into ``Prop`` steps. An
        empty list path adds no steps.

        ``path(p)`` is untyped: the focus is ``Any``. ``path(p, T)`` (V5) is
        ``path(p).check(T)``: the focus is ``T``, checked at runtime with strict
        pydantic validation; see :meth:`check`. Steps: the ``Prop`` steps of ``p``,
        then one ``Check``.
        """
        if t is MISSING:
            return cast("Lens[S, Any]", self._extend(*parse(p)))
        raise NotImplementedError

    # ---- runtime checks (V5)

    @overload
    def check[T](self, t: TypeAdapter[T], /) -> Lens[S, T]: ...
    @overload
    def check[T](self, t: type[T], /) -> Lens[S, T]: ...
    def check(self, t: Any, /) -> Lens[S, Any]:
        """Narrow the focus to ``T`` and enforce it at runtime: one ``Check`` step.

        Works on any focus (typically ``Any`` from ``.path``/``.attr``/``at()``).
        ``t`` is a type form (``int``, ``Map[str, int]``, a pydantic model, a
        dataclass) or, for forms mypy can't take as ``type[T]`` (``int | None``,
        ``Literal[...]``, ``Annotated[...]``), a ``TypeAdapter[T]``. The adapter is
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
        lambda u, n: replace(u, age=n))``. ``name`` is used by repr (V9; defaults to
        the getter's qualname). A ``Lens.of`` step can't create a missing source
        (``KeyError``) and can't be unset (``TypeError``); the updater's ``key``
        under it is ``None``. Compose it with ``then`` or builders like any lens.
        """
        step = Custom(
            cast("Callable[[object], object]", get),
            cast("Callable[[object, object], object]", set),
            name,
        )
        return cls((step,))
