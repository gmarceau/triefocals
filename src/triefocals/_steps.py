"""Steps: the atoms an optic (and a parsed raw path) is made of.

A path is a flat ``tuple[Step, ...]``. Every step kind implements the small
:class:`Step` protocol, so the engine never matches on step type. Steps are
private (frozen, slotted dataclasses; structural equality; hashable when their
payload is). Users only see them through ``Lens.steps`` (V4).

V1 adds the protocol and :class:`Prop`. V4 adds :class:`Custom` (``Lens.of``),
V5 :class:`Check` (``.check(T)`` / ``.path(p, T)``), V6 :class:`Select`
(``.each()`` / ``.filter`` / ``.reject``) with the predicate types :data:`Shorthand`
and :data:`FrozenPred`. V7 adds ``Find`` here.

How a write works
-----------------

A write splits the work between two parties:

* the **step** knows its own container: how to find the child (or children) it
  focuses inside ``obj``, and how to rebuild ``obj`` once a child has changed;
* the **engine** (``_engine.over``) knows everything *below* the step: the
  remaining steps, creating missing intermediates, and the leaf (what ``set``,
  ``update`` or ``unset`` does at the focus).

They meet through a callback, the continuation ``k`` (type :data:`Kont`). The
engine calls ``step.over(obj, k, ctx)``; the step looks up the child and calls
``k(child, key)``, which means "here is the child and its key, give me its new
value". ``k`` runs the rest of the path on the child and returns the new child.
The step then rebuilds ``obj`` around it and returns the new ``obj``.

Example, ``set_(m, "a.b", 2)`` with ``m = Map(a=Map(b=1))``, steps
``(Prop("a"), Prop("b"))``::

    Prop("a").over(m, k1)
        child = m["a"]                  # Map(b=1)
        k1(Map(b=1), "a")               # engine: run the rest, (Prop("b"),), on it
            Prop("b").over(Map(b=1), k2)
                child = 1
                k2(1, "b")              # no steps left: the leaf returns 2
                -> Map(b=1).set("b", 2) = Map(b=2)
        -> m.set("a", Map(b=2))         = Map(a=Map(b=2))

So the path is rebuilt from the bottom up as the calls return, and only the
containers on the path are copied.

What ``k`` returns tells the step what to do:

* the **same object** it was given (``is``): nothing changed, so the step returns
  ``obj`` itself, unchanged. That is how an unchanged write returns the input
  object and how untouched subtrees stay shared;
* ``DELETE``: remove the child from ``obj`` (``unset``);
* anything else: the new child; store it in ``obj``.

A missing child is passed to ``k`` as ``MISSING``. The step doesn't create
anything itself: if more steps follow, ``k`` replaces a ``MISSING`` (or ``None``) child with
``next_step.empty()`` (``Map()``, ``()``) before going on, so creating missing
intermediates is the engine's job. A step with several foci (``Select``, V6)
calls ``k`` once per focus and rebuilds ``obj`` once.

Reads are simpler: ``focus(obj)`` yields the children, and the engine recurses
on each.
"""

from collections.abc import Callable, Hashable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, ClassVar, Protocol

from immutables import Map
from pydantic import TypeAdapter

from triefocals import _containers
from triefocals._sentinel import DELETE, MISSING

if TYPE_CHECKING:
    from triefocals._engine import Ctx

type Kont = Callable[[object, Hashable], object]
"""The callback a step's ``over`` calls for each child: ``k(child, key) -> new child``.

It runs the rest of the path on ``child`` (see "How a write works" above).
``child`` is the current value, or ``MISSING``; ``key`` is its key in ``obj``,
which the leaf receives (``None`` when there is none, as under ``Custom``). Returns
``child`` itself for "unchanged", ``DELETE`` for "remove it", or the new child.
"""


class Step(Protocol):
    """What the engine needs from a step."""

    transparent: ClassVar[bool]
    """True for steps that don't move the focus (``Check``): when the engine must
    create a missing intermediate it looks past them, see ``_engine.first_structural``."""

    def focus(self, obj: object) -> Iterator[object]:
        """Read: yield this step's foci in ``obj`` (0..n), present values only.

        Never yields ``MISSING``; a missing key yields nothing. ``obj`` is never
        ``MISSING`` or ``None`` (the engine stops before calling ``focus`` on those).
        """
        ...

    def over(self, obj: object, k: Kont, ctx: "Ctx") -> object:
        """Write: return ``obj`` with each child replaced by ``k(child, key)``.

        See "How a write works" above. For each focus, pass the child (or
        ``MISSING``) and its key to ``k``, then act on the result:

        * ``k`` returned the child itself -> leave it; if every child is left,
          return ``obj`` itself (not a copy);
        * ``DELETE`` -> remove the child (nothing to do if it was ``MISSING``);
        * otherwise -> store the new child.

        Never mutate ``obj``. If ``obj`` is itself ``MISSING`` and something must be
        stored into it, raise ``KeyError``. (The engine normally creates or
        skips missing intermediates before calling ``over``; this is a guard.)
        """
        ...

    def remove(self, parent: object) -> object:
        """Return a copy of ``parent`` without this step's foci (``unset``).

        Missing focus -> ``parent`` unchanged (same object). Unremovable focus
        (dataclass / namedtuple field, ``Custom``) -> ``TypeError``.
        """
        ...

    def empty(self) -> object:
        """The container to create when the engine meets a missing or ``None``
        parent just before this step, or ``MISSING`` if this step can't create one
        (then the engine raises ``KeyError``)."""
        ...


@dataclass(frozen=True, slots=True)
class Prop:
    """One pydash ``PathToken``: a key, an index or an attribute.

    Produced by every raw-path token and, from V4, by ``.key``/``.index``/``.attr``/
    ``.field``/``.path``; that is what lets repr merge them into one pydash string.

    Reads dispatch on the runtime container exactly like ``pydash.helpers.base_get``
    (dict/Mapping by item, non-namedtuple Sequence by item with an ``int(key)``
    fallback, anything else by item then ``getattr``). ``seq`` affects only what
    :meth:`empty` creates and repr; it never changes how an existing container is read
    or written.
    """

    key: Hashable
    seq: bool = False
    """True iff the token came from ``[i]`` / an int list element (pydash
    ``default_factory is list``): a missing parent is created as ``()`` (padded
    with ``None`` on store), else as ``Map()``."""
    record: bool = False
    """True iff the step is a record attribute (``.attr(name)``, or attribute access
    recorded by ``.field``): its parent is a record, which no empty container
    stands for, so :meth:`empty` is ``MISSING`` and, without a form, a write through
    a missing (or ``None``) parent raises ``KeyError``, as ``Lens.of`` does. Creating
    a ``Map()`` there would return a value that disagrees with the static type. With
    a form (``at[T]``) the parent is created from it instead (``_forms``: ``Rec()``
    when every field has a default)."""
    raw: bool = field(default=False, compare=False)
    """True iff the step is a raw-path token (``//``, ``.path(p)``, a PathLike):
    a missing parent is created by pydash's rules (and checked against the form,
    if any, ``_forms.check_raw``), and a write past the end of a sequence pads with
    ``None``. A typed step (``False``: ``/``, ``.key``, ``.index``, ``.field``,
    ``.attr``) creates from the form and never pads: it appends at ``len``, else
    ``IndexError``. Excluded from equality and hashing, like ``Lens.root``, so
    ``path("a") == at().key("a")`` and repr is unchanged."""

    unhinted: bool = field(default=False, compare=False)
    """True iff the step is un-hinted (``/ k``, ``.getitem(k)``): it types on both
    ``Map[K, V]`` and ``tuple[E, ...]``, so its name doesn't say which family a
    missing parent is. Without a form (``_forms.create``) a non-int key creates
    ``Map()`` and an int key raises ``KeyError`` (an int fits both families); the
    hinted ``.key``/``.index`` create ``Map()``/``()`` (sound-creation.md Q1).
    Excluded from equality and hashing, like ``raw``, so ``at() / "a" ==
    at().key("a")``."""

    subscript: bool = field(default=False, compare=False)
    """True iff the step is a subscript recorded by ``.field`` (``x[k]``): ``.field``
    types the whole chain, so its name proves nothing about the parent's class (a
    ``dict``, a ``list`` or a fixed tuple are as likely as a ``Map``). Like a
    ``record`` step, :meth:`empty` is ``MISSING``: without a form a write through a
    missing (or ``None``) parent raises ``KeyError``; with one (``at[T]``) the parent
    is created from it (soundness-audit S3). Excluded from equality and hashing, like
    ``raw``, so repr is unchanged."""

    readonly: str | None = field(default=None, compare=False)
    """Why a write through this step is refused, or ``None`` when it may write. Set
    by ``.attr(name)`` (untyped: nothing checks what a write would store) and on
    every step a ``.field`` function records when that function calls something or
    reads a dunder (``getattr(q, name)``: the recorded path may not be what its
    static type says). Every write through such a step (set, update, merge, unset,
    pop, omit) raises ``TypeError`` with this message before looking at the data
    (``_engine.check_writable``); reads are unaffected (refuse-corner-writes-at-
    runtime, triefocals-4az.86.35). Excluded from equality and hashing, like ``raw``,
    so ``.attr`` and ``.field`` lenses compare equal and repr is unchanged."""

    transparent: ClassVar[bool] = False

    def focus(self, obj: object) -> Iterator[object]:
        """Yield ``_containers.lookup(obj, key)`` unless it is ``MISSING``."""
        v = _containers.lookup(obj, self.key)
        if v is not MISSING:
            yield v

    def over(self, obj: object, k: Kont, ctx: "Ctx") -> object:
        """Write the one child at ``key``, per :meth:`Step.over`.

        The child is ``lookup(obj, key)`` (``MISSING`` if absent). The key passed to
        ``k``, and written to, is the one the lookup actually hit
        (``resolve_key``: ``"0"`` becomes ``0`` when only the int key/index exists).
        Then: same child -> ``obj``; ``DELETE`` -> ``delete`` the key; else ``store``
        the new child (``KeyError`` if ``obj`` is ``MISSING``).
        """
        v = _containers.lookup(obj, self.key)
        rk = _containers.resolve_key(obj, self.key)
        new = k(v, rk)
        if new is v:
            return obj
        if new is DELETE:
            return obj if v is MISSING else _containers.delete(obj, rk)
        return _containers.store(obj, rk, new, pad=self.raw)

    def remove(self, parent: object) -> object:
        """``_containers.delete(parent, resolve_key(parent, key))``; missing key ->
        ``parent`` unchanged."""
        return _containers.delete(parent, _containers.resolve_key(parent, self.key))

    def empty(self) -> object:
        """``MISSING`` for a ``record`` or ``subscript`` step (it can't create its
        parent), else ``_containers.empty(seq)``: ``()`` if ``seq`` else
        ``immutables.Map()``."""
        if self.record or self.subscript:
            return MISSING
        return _containers.empty(self.seq)


@dataclass(frozen=True, slots=True)
class Custom:
    """A user-supplied lens step (``Lens.of(get, set, name)``).

    Exactly one focus: ``getter(obj)``. A getter raising ``KeyError`` means the
    focus is missing (reads yield nothing, ``has`` is False); other exceptions
    propagate. Equality and hashing are by the two callables' identity and
    ``name``.

    It can't create its source (:meth:`empty`) or remove its focus
    (:meth:`remove`), so writes through a missing source raise ``KeyError`` and
    ``unset`` of a present focus raises ``TypeError`` (a missing one is a no-op).
    """

    getter: Callable[[object], object]
    setter: Callable[[object, object], object]
    name: str | None = None
    """repr label (V9); ``None`` means the getter's ``__qualname__``."""

    transparent: ClassVar[bool] = False

    def focus(self, obj: object) -> Iterator[object]:
        """Yield ``getter(obj)``; nothing if it raises ``KeyError``."""
        try:
            yield self.getter(obj)
        except KeyError:
            return

    def over(self, obj: object, k: Kont, ctx: "Ctx") -> object:
        """Write the one child ``getter(obj)``, per :meth:`Step.over`.

        The child is ``getter(obj)`` (``MISSING`` if it raises ``KeyError``); it has no
        key, so ``k`` gets ``None``. Then: same child -> ``obj``; ``DELETE`` ->
        ``obj`` unchanged when the child is ``MISSING`` (nothing to remove), else
        ``TypeError`` (can't unset a present custom focus); else ``setter(obj, new)``
        (``KeyError`` if ``obj`` is ``MISSING``).
        """
        if obj is MISSING:
            child: object = MISSING
        else:
            try:
                child = self.getter(obj)
            except KeyError:
                child = MISSING
        new = k(child, None)
        if new is child:
            return obj
        if new is DELETE:
            if child is MISSING:
                return obj
            raise TypeError(f"cannot unset a custom lens focus ({self._label()})")
        if obj is MISSING:
            raise KeyError(self._label())
        return self.setter(obj, new)

    def remove(self, parent: object) -> object:
        """Always ``TypeError``: a custom focus can't be removed."""
        raise TypeError(f"cannot unset a custom lens focus ({self._label()})")

    def empty(self) -> object:
        """``MISSING``: a custom step can't create its source."""
        return MISSING

    def _label(self) -> str:
        """``name``, else the getter's qualname (for error messages)."""
        if self.name is not None:
            return self.name
        qualname: str = getattr(self.getter, "__qualname__", repr(self.getter))
        return qualname


@dataclass(frozen=True, slots=True)
class Check:
    """A runtime type check (``.check(T)``, ``.path(p, T)``): validates, doesn't move.

    Transparent: the focus stays where it is (same value, same key and parent for
    the leaf), so a ``Check`` never creates or removes anything itself. Validation
    is ``adapter.validate_python(v, strict=True)``: strict means no coercion
    (``"1"`` is not an ``int``, a ``dict`` is not a ``Map``), which is what keeps the
    lens laws holding. On success the *input* value is used, never pydantic's
    copy, so identity and structural sharing survive (``l.set(s, l.get(s)) is s``).

    Leaf-only semantics (epic): a ``Check`` validates the value at its own
    position

    * on reads (:meth:`focus`), so ``get`` raises ``pydantic.ValidationError`` and
      ``has`` counts the focus as missing;
    * on the way down of an ``update`` (``ctx.validate_old``), so the updater
      really gets a ``T``; ``set`` skips it, so ``set`` can overwrite bad data;
    * on writes, only the *written* value is validated, and only by checks in
      leaf position (no structural step after them). That is done by the optic
      wrapping its leaf, not by :meth:`over`, because a step can't tell whether
      it is in leaf position. A mid-chain check (``.check(Map[str, int]).key("a")``)
      therefore does not re-validate the rebuilt subtree on the way up.

    Equality and hashing use ``form`` only (the type form or ``TypeAdapter`` the
    user passed); ``adapter`` is derived from it (``_pydantic.as_adapter(form)``,
    built once per type form) and excluded. A ``TypeAdapter`` form compares by
    identity. Hashable iff ``form`` is (``Annotated`` metadata may not be).

    Known limit: pydantic doesn't revalidate stdlib dataclass instances, so
    ``Check(SomeDataclass)`` is shallow (isinstance only). Check the leaves.
    """

    form: object
    """What the user passed to ``.check`` / ``.path(p, T)``: a type form (``int``,
    ``Map[str, int]``) or a ``TypeAdapter``. Used for equality and repr (V9:
    ``.check(int)``, ``.check(TypeAdapter(int | None))``)."""

    adapter: TypeAdapter[Any] = field(compare=False, hash=False, repr=False)
    """``_pydantic.as_adapter(form)``, built by the builder (once, cached)."""

    transparent: ClassVar[bool] = True

    def validate(self, v: object) -> None:
        """Raise ``pydantic.ValidationError`` unless ``v`` validates strictly.

        Discards pydantic's result: callers keep using ``v`` itself.
        """
        raise NotImplementedError

    def focus(self, obj: object) -> Iterator[object]:
        """Yield ``obj`` itself after :meth:`validate` (``ValidationError`` propagates).

        ``obj`` may be ``None`` here when the check is in leaf position (a ``None``
        leaf is a real value and is validated like any other); the engine stops at
        a ``None`` intermediate before reaching a mid-chain check. Callers that need
        "invalid counts as missing" (``has``, ``has_all``) catch ``ValueError``
        (``ValidationError`` is one), as pydash ``has`` does.
        """
        raise NotImplementedError

    def over(self, obj: object, k: Kont, ctx: "Ctx") -> object:
        """Pass the write through, validating the old value when asked.

        If ``ctx.validate_old`` and ``obj`` is not ``MISSING``: :meth:`validate`
        ``obj`` (``ValidationError`` propagates, nothing is written). Then
        ``new = k(obj, None)`` (the key is ignored: the engine gives the leaf the
        position's own key and parent, since the step is transparent) and return
        ``new`` as is: ``obj`` itself for unchanged, ``DELETE`` (the step before
        removes the focus, so ``unset`` through a trailing check removes the
        checked value), or the new value. ``new`` is *not* validated here (see the
        class docstring).

        ``obj`` is ``MISSING`` when ``set``/``update`` writes a missing leaf through
        a trailing check; it is passed to ``k`` unvalidated.
        """
        raise NotImplementedError

    def remove(self, parent: object) -> object:
        """``TypeError``: a check has no focus of its own to remove.

        Never reached through the engine (``unset`` returns ``DELETE`` through
        :meth:`over`, and the structural step before the check removes it).
        """
        raise NotImplementedError

    def empty(self) -> object:
        """``MISSING``: a check can't create a container. Never asked, since it is
        transparent and ``first_structural`` looks past it."""
        raise NotImplementedError


# ---- V6: traversal steps and predicates

type Shorthand = (
    Callable[[Any, Any], object]
    | Callable[[Any, Any, Any], object]
    | str
    | int
    | list[Any]
    | tuple[Any, ...]
    | Mapping[str, Any]
)
"""The predicates ``.filter``/``.reject`` accept besides a 1-argument callable.

All pydash iteratee shorthands (https://pydash.readthedocs.io/en/latest/callbacks.html):

* ``Callable[[V, K], object]`` / ``Callable[[V, K, C], object]``: called by arity
  (``value, key, collection``); typed loosely (``Any``) because the 1-argument
  ``Callable[[V], object]`` overload comes first and carries the precise type;
* ``"path"`` (or an ``int``, stringified): property truthiness, deep paths allowed
  (``"profile.active"``); ``["path"]`` is the same, shallow;
* ``{"k": v, ...}``: ``pydash.matches`` (deep partial equality);
* ``["path", value]``: ``pydash.matches_property``;
* ``("p1", "p2")``: ``pydash.properties``, truthy when the list of values is
  non-empty (i.e. always, for a non-empty tuple; kept for pydash parity).

The typed builders take ``Callable[[V], object]`` first and this union second
(never a catch-all overload: it would make lambdas ambiguous and degrade results to
``Any``). Runtime accepts the same kinds on plain ``dict``/``list`` foci.
"""


class FrozenList(tuple[Hashable, ...]):
    """A frozen ``list`` shorthand: a ``tuple`` that remembers it was a ``list``.

    pydash gives lists and tuples different meanings (``["a", 1]`` is
    ``matches_property``, ``("a", "b")`` is ``properties``), so freezing a list to
    a plain ``tuple`` would change the predicate. :func:`thaw` turns it back into a
    ``list``. Equal to (and hashes like) a plain tuple with the same items, which
    is harmless: two optics differing only in list-vs-tuple shorthand compare
    equal but behave differently. Repr (V9) prints it as a list.
    """

    __slots__ = ()


type FrozenPred = Callable[..., object] | str | int | tuple[Hashable, ...] | Map[Any, Any]
"""A predicate as stored in a :class:`Select` step: hashable, so optics stay hashable.

Produced by :func:`freeze` at build time: callables, ``str`` and ``int`` as is;
``dict`` (and any ``Mapping``) -> ``immutables.Map``; ``list`` -> :class:`FrozenList`;
``tuple`` -> ``tuple``; recursively, so nested shorthand values (``{"tags": ["a"]}``)
are frozen too. A callable is hashed by identity (lambdas are hashable).
"""


def freeze(pred: object) -> FrozenPred:
    """Freeze a user predicate (a callable or a :data:`Shorthand`) for a :class:`Select`.

    ``dict``/``Mapping`` -> ``Map``, ``list`` -> :class:`FrozenList`, ``tuple`` ->
    ``tuple``, applied recursively to their contents; callables, ``str``, ``int``
    and other hashable leaves (``True``, ``None``, ``3.5``, enums...) unchanged.
    Raises ``TypeError`` for ``None`` (as a top-level predicate: use ``.each()``),
    for a non-callable, non-shorthand top-level value, and for an unhashable leaf
    that isn't a dict/list (e.g. a ``set``).

    Note: a ``Map`` passed by the user is treated like a ``dict`` (pydash would
    treat a non-``dict`` as identity, i.e. truthiness), because both freeze to
    ``Map`` and :func:`thaw` can't tell them apart. Called by the builders, once.
    """
    raise NotImplementedError


def thaw(pred: FrozenPred) -> object:
    """The inverse of :func:`freeze`: the shorthand pydash expects.

    ``Map`` -> ``dict``, :class:`FrozenList` -> ``list``, plain ``tuple`` stays a
    ``tuple``, recursively; leaves unchanged. ``pydash.iteratee(thaw(p))`` then
    behaves exactly as ``pydash.iteratee`` on what the user passed (except the
    ``Map`` note in :func:`freeze`).
    """
    raise NotImplementedError


@dataclass(frozen=True, slots=True)
class Select:
    """A multi-focus step: ``.each()`` / ``.filter(pred)`` / ``.reject(pred)``.

    Focuses every entry of the collection at this position (``pred is None``), or
    every entry whose predicate result is truthy (``filter``), or falsy
    (``reject``, ``negate=True``). Entries are ``_containers.entries``: the items of
    a mapping (``Map``, ``dict``), ``enumerate`` of a sequence (``tuple``, ``list``,
    a namedtuple). ``str``/``bytes`` and non-collections -> ``TypeError`` (pydash
    would iterate characters / an object's ``__dict__``).

    The predicate is called through pydash's own machinery: each uses
    ``pydash.helpers.iterator(obj)`` (never ``iteriteratee(obj, None)``, which
    filters by truthiness); filter/reject use ``iteriteratee(obj, thaw(pred))``,
    so callables are called by arity ``(value, key, collection)`` and shorthands
    mean what they mean in pydash. Predicates see the *original* (pre-write)
    values, and are evaluated once per op per collection.

    Equality and hashing are by ``(pred, negate)``; ``pred`` is frozen at build
    time (:func:`freeze`), so a ``Select`` is hashable whenever its callable is.
    """

    pred: FrozenPred | None = None
    """``None`` for ``.each()``; else the frozen predicate (see :data:`FrozenPred`)."""

    negate: bool = False
    """True for ``.reject``: focus entries whose predicate result is falsy."""

    transparent: ClassVar[bool] = False

    def matches(self, obj: object) -> Iterator[tuple[Hashable, object]]:
        """The selected ``(key, value)`` entries of ``obj``, in collection order.

        All entries when ``pred is None``. ``TypeError`` when ``obj`` isn't a
        collection (``str``/``bytes`` included). Shared by :meth:`focus`,
        :meth:`over` and :meth:`remove` so they agree on the selection.
        """
        raise NotImplementedError

    def focus(self, obj: object) -> Iterator[object]:
        """Yield the value of every selected entry (0..n), in order."""
        raise NotImplementedError

    def over(self, obj: object, k: Kont, ctx: "Ctx") -> object:
        """Write every selected entry, per :meth:`Step.over`, with one rebuild.

        The selection is computed first, from the original values; then each
        selected child is passed with its key to ``k``, and the results are
        applied together with ``_containers.rebuild`` (``Map.mutate()`` on a
        ``Map``, one copy of a ``dict``/``list``, one tuple rebuild): new values
        stored, ``DELETE`` drops the entry (sequence elements shift down), and
        ``obj`` itself is returned when no child changed.

        Can't create: ``obj`` ``MISSING`` (a missing or ``None`` collection; see
        :meth:`empty`) -> zero foci, ``obj`` returned unchanged, so ``set``/``update``
        through a missing collection are no-ops, not ``KeyError``.
        """
        raise NotImplementedError

    def remove(self, parent: object) -> object:
        """``parent`` without the selected entries (one rebuild); ``parent`` itself
        when nothing is selected."""
        raise NotImplementedError

    def empty(self) -> object:
        """``MISSING``: a selection can't create its collection.

        On write, the engine meets a missing or ``None`` collection just before
        this step and asks for ``empty()``; ``MISSING`` comes back, the engine hands
        ``MISSING`` to :meth:`over` (V6 change to ``_engine._create``, which used to
        raise ``KeyError`` itself), and :meth:`over` sees zero foci, so the input is
        returned unchanged. Steps that do need a container still raise ``KeyError``
        from their own ``over`` guard (``Prop``/``Custom`` storing into ``MISSING``).
        """
        raise NotImplementedError
