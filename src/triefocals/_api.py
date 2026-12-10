"""Public pydash-style functions.

Every function accepts a raw path (``str``, ``int`` or ``list``, see
:data:`PathLike`) or a typed :class:`~triefocals._optics.Lens` built with
:func:`at` / :func:`path`. A raw path and the equivalent lens behave identically,
here and in the lens's own methods (``triefocals.get(s, lens)`` is
``lens.get(s)``); the lens only adds static types.

Planned, not implemented yet: a :class:`~triefocals._optics.Traversal` argument
(V6; the signatures already name it, and ``get`` will then return a ``list``) and
``set_with``/``update_with`` (V8). Where a docstring below describes a traversal
or a ``.check`` (V5), it describes that planned behaviour.

Missing values: ``get`` raises ``KeyError`` on a missing focus unless given a
default, and ``update`` raises ``KeyError`` on a missing leaf unless given
``default=`` (then the updater receives it). The default is opt-in (the
``NO_DEFAULT`` sentinel), so an explicit ``None`` is a real default, and typed
code stays exact: ``get(s, lens)`` is an ``A``, not ``A | None``, and an updater
sees an ``A``, never ``None`` for "missing". ``update`` takes only callables: use
``set_`` to write a constant.

Typing with a lens: ``set_(obj, lens, v)`` checks ``v`` against the focus type and
keeps ``obj``'s type. An untyped lens is ``Lens[Any, Any]``, so
``set_(m, path("a.b"), 1)`` returns ``Any`` (an accepted gap): build it from
``at[T].path("a.b")`` to keep ``S``. ``update`` with a lens takes an updater typed
``Callable[[A], A]`` (or with 2 or 3 arguments) and ``default: A``.

Semantics shared by every write (``set_``, ``update``, ``unset``):

* Never mutate. ``immutables.Map``/``tuple`` are rebuilt; plain ``dict``/``list``
  along the path are shallow-copied, type preserved; namedtuples use ``_replace``,
  dataclasses and other objects with ``__replace__`` use ``copy.replace``.
  Untouched subtrees are shared, and a write that changes nothing returns ``obj``
  itself.
* Missing intermediates are created with persistent types: a key token creates
  ``Map()``, an index token (``[i]``) creates a ``tuple`` padded with ``None`` up to
  ``i``. Writing past the end of an existing list/tuple also pads with ``None``.
  (That is the raw-path rule. A lens passed as ``path`` follows the lens rules:
  under ``at[T]`` missing levels are created from the declared type, and a typed
  index never pads; see ``Lens.set``.)
* An existing ``None`` intermediate is treated as missing and replaced
  (``set_(Map(a=None), "a.b", 1) == Map(a=Map(b=1))``). This differs from pydash,
  which leaves ``{'a': None}`` unchanged. A ``None`` *leaf* is a real value.
* Writes go to the slot the read hit. ``"a.0"`` reads an existing int key ``0``
  through pydash's ``int(key)`` fallback, and ``set_``/``update``/``unset`` change
  or remove that same key: ``set_(Map(a=Map({0: 'x'})), "a.0", 1) ==
  Map(a=Map({0: 1}))``. This differs from pydash, which writes a second key
  ``'0'`` next to ``0`` and whose ``unset`` does nothing there. A key that isn't
  there is written as parsed. With the fallback switched off
  (``tf.set_int_key_fallback(False)`` or ``with tf.int_key_fallback(False):``)
  ``"a.0"`` reads and writes only the string key ``'0'``; writing it into an
  existing list/tuple raises ``TypeError``. See ``PathLike``.
* Integer Map keys can't be spelled in a raw path (``[3]`` and list element ``3``
  are indexes), so a missing parent created via one becomes a tuple. Reads are fine.
* A tuple is not a path: ``("A", "B")`` could mean the path ``"A.B"`` or the one
  key ``("A", "B")``, so ``PathLike`` leaves it out and mypy rejects it. Spell the
  path ``["A", "B"]`` and the key ``at / ("A", "B")`` or ``[("A", "B")]``. (At
  runtime a bare tuple is read as one key, as pydash does; untyped parity only.)
* Data-driven keys go through ``.key(k)`` (or ``lens / k``), never into a raw
  path string. A list path still re-reads a ``"[0]"`` element as index ``0`` and
  unescapes backslashes. See ``PathLike`` for the full token grammar.
* Writing into ``str``/``bytes`` raises ``TypeError``.
"""

from collections.abc import Callable, Hashable
from typing import Any, cast, overload
from warnings import deprecated

from pydantic import TypeAdapter
from pydash import helpers as _pydash_helpers
from typing_extensions import TypeForm

from triefocals._engine import Ctx, collect, over
from triefocals._focus import Focus, focus_root
from triefocals._forms import is_type_form as _is_type_form
from triefocals._optics import Lens, Traversal, _UNSET_EMPTY, _pop_steps
from triefocals._paths import PathLike, parse
from triefocals._sentinel import DELETE, MISSING, NO_DEFAULT

_callit = cast("Callable[..., object]", _pydash_helpers.callit)
"""pydash ``callit`` (untyped upstream): call by arity, passing only the args it takes."""

__all__ = ["PathLike", "at", "get", "has", "has_all", "path", "pop", "set_", "unset", "update"]


_NO_ARG: Any = object()
"""Marks ``at()`` with no argument (``None`` is a value: ``at(None)`` is a ``Focus``)."""


def _path_hint(p: str | int | list[Any]) -> str:
    """How to spell ``p`` as a path (and, when it is hashable, as one exact key),
    for the ``TypeError`` of ``at(p)`` / ``at[p]``. A list can't be a key."""
    hint = f"For a lens over a raw path use at // {p!r} or path({p!r})"
    return hint + "." if isinstance(p, list) else f"{hint}; for one exact key, at / {p!r}."


class UseAtBracketsForAType:
    """What mypy infers for ``at(T)`` with a type: no operations, so ``at(T) / k`` or
    ``at(T).get(s)`` is a static error naming this class. The runtime raises
    ``TypeError`` before one could exist; spell a lens over a type ``at[T]``."""

    __slots__ = ()


class _At:
    """The start of every chain. Three forms:

    * ``at[T]`` (brackets) is the identity ``Lens[T, T]``, reusable (``T`` may be a
      parametrized generic such as ``Map[str, Map[str, int]]``); the builders then
      narrow the focus: ``at[Inventory].field(lambda i: i.counts) / "apples"`` is
      ``Lens[Inventory, int]``. ``T`` is kept in ``Lens.root``: writes create
      missing levels from it, and repr prints it. ``T`` is any type form (PEP 747 ``TypeForm[T]``),
      so a PEP 695 alias (``type State = Map[int, User]``; ``at[State]``) is typed
      (``Lens[Map[int, User], Map[int, User]]``), and so are unions and ``Annotated``.
    * ``at(v)`` (call, with a value) is a :class:`~triefocals.Focus` on ``v``: the
      value plus the identity location, typed from ``v``'s declared type, so
      ``(at(trips) / s / e).update(f, default=Totals(0, 0))`` returns the new
      ``trips``. A PEP 695 alias root is typed this way (``at(state) / uid`` on
      ``state: State``). ``v`` of type ``Any`` gives ``Any`` (untyped).
    * ``at()`` (no argument) is the untyped identity ``Lens[Any, Any]``.

    ``at(T)`` with a *type* is an error: statically (mypy infers
    :class:`UseAtBracketsForAType`, which has no operations) and at runtime
    (``TypeError`` naming ``at[T]``); mypy misses only a union spelled at the call
    site, ``at(int | None)``, which still raises. So a class stored as data can't be a focus
    root. ``at`` never takes a path: a path-like value
    (``str``, ``int``, ``list``, e.g. ``at("grid")`` or ``at["grid"]``) raises
    ``TypeError``. Spell that ``at // "grid"``, ``path("grid")``, or ``at / "grid"``
    for one exact key.

    ``at`` itself also takes the operators, as shorthand for ``at()`` (untyped
    focus): ``at / k`` is ``at() / k`` (one exact key; ``at / l`` with an optic is
    ``l`` itself, typed and rooted as ``l``) and
    ``at // p`` is ``at() // p`` (a raw pydash path). For a typed chain start from
    a typed root: ``at[T] / k``, or from a value: ``at(v) / k``.

    The identity lens has no steps: ``get(s)`` is ``s``, ``set(s, v)`` is ``v``,
    ``unset`` raises ``TypeError`` (nothing to remove ``s`` from).
    """

    __slots__ = ()
    __name__ = "at"  # read like the function it stands in for (help, reprs, logs)

    @staticmethod
    def _root(tp: object, spelling: str) -> Lens[Any, Any]:
        if isinstance(tp, (str, int, list)):
            raise TypeError(f"{spelling} takes a type, not a path: got {tp!r}. {_path_hint(tp)}")
        if isinstance(tp, tuple) and tp and all(_is_type_form(t) or t is None for t in tp):
            spelled = ", ".join(t.__qualname__ if isinstance(t, type) else repr(t) for t in tp)
            raise TypeError(f"{spelling} takes one type, not a tuple of types: got {tp!r}. Use at[tuple[{spelled}]].")
        if not (_is_type_form(tp) or tp is None):
            raise TypeError(f"{spelling} takes a type, not a value: got {tp!r}. To focus a value use at(v).")
        return Lens((), root=tp)

    @overload
    def __call__(self, /) -> Lens[Any, Any]: ...
    @overload
    @deprecated("at(T) with a type is a TypeError: use at[T] for a lens, at(v) for a value")
    def __call__[T](self, v: TypeForm[T], /) -> UseAtBracketsForAType: ...  # type: ignore[overload-overlap]
    @overload
    def __call__[S](self, v: S, /) -> Focus[S, S]: ...
    def __call__(self, v: object = _NO_ARG, /) -> Lens[Any, Any] | Focus[Any, Any] | UseAtBracketsForAType:
        if v is _NO_ARG:
            return Lens(())
        if _is_type_form(v):
            name = v.__qualname__ if isinstance(v, type) else repr(v)
            raise TypeError(f"at() takes a value, not a type: got {name}. For a lens over a type use at[{name}].")
        if isinstance(v, (str, int, list)):
            if isinstance(v, list):
                meant_value = (
                    "To focus a list value, pass it as a tuple, at(tuple(xs)), or call the "
                    "functions on raw paths, e.g. set_(xs, 0, v)."
                )
            else:
                meant_value = f"A value of type {type(v).__name__} has nothing inside to focus."
            raise TypeError(f"at() takes a value to focus, not a path: got {v!r}. {_path_hint(v)} {meant_value}")
        return focus_root(v)

    def __getitem__[T](self, tp: TypeForm[T], /) -> Lens[T, T]:
        """``at[T]``: the identity ``Lens[T, T]`` over the type form ``T`` (PEP 747
        ``TypeForm``): a class, a generic alias, a PEP 695 or old-style alias, a union,
        an ``Annotated`` form (``at[int | None]`` is ``Lens[int | None, int | None]``)."""
        return self._root(tp, "at[]")

    @overload
    def __truediv__[A, B](self, other: Lens[A, B]) -> Lens[A, B]: ...
    @overload
    def __truediv__[A, B](self, other: Traversal[A, B]) -> Traversal[A, B]: ...  # type: ignore[overload-overlap]
    @overload
    def __truediv__(self, other: object) -> Lens[Any, Any]: ...
    def __truediv__(self, other: object) -> Lens[Any, Any] | Traversal[Any, Any]:
        """``at / k`` is ``at() / k``: one exact key (untyped focus). ``at / l`` with an
        optic is ``l`` itself, typed ``Lens[A, B]`` (``Traversal[A, B]``), root kept: the
        identity changes nothing, so a chain folded from ``at`` (``acc = at; acc = acc
        / l``, ``reduce(truediv, lenses, at)``) is the chain written by hand
        (triefocals-4az.86.35). ``at() / l`` returns ``l`` at runtime too, but is
        typed ``Lens[Any, B]``, since ``at()`` is ``Lens[Any, Any]``."""
        return self() / other

    def __floordiv__(self, p: PathLike) -> Lens[Any, Any]:
        """``at // p`` is ``at() // p``: a lens over the raw pydash path ``p``."""
        return self() // p

    def __repr__(self) -> str:
        return "at"


at = _At()


@overload
def path(p: PathLike, /) -> Lens[Any, Any]: ...
@overload
def path[T](p: PathLike, t: TypeAdapter[T], /) -> Lens[Any, T]: ...
@overload
def path[T](p: PathLike, t: TypeForm[T], /) -> Lens[Any, T]: ...
# MISSING marks "no type passed" (None is a valid type form: NoneType).
def path(p: PathLike, t: Any = MISSING, /) -> Lens[Any, Any]:
    """Shorthand for ``at().path(p)``: a lens over a raw pydash path.

    Reusable and composable (``path("a").then(path("b[0]"))``). ``path(p)`` is
    untyped (``Lens[Any, Any]``).

    Planned (V5), ``NotImplementedError`` for now: ``path(p, T)`` narrows the focus to ``T``
    (``Lens[Any, T]``) with a strict pydantic runtime check, exactly like
    ``Lens.check``: ``get`` raises ``pydantic.ValidationError`` on a wrong type, ``has``
    returns False, ``set``/``update`` validate the written value. ``T`` is any type
    form (PEP 747 ``TypeForm``: ``int | None``, a PEP 695 alias...) or a
    ``TypeAdapter[T]``.
    The source stays ``Any``; use ``at[S].path(p, T)`` to keep it.
    """
    if t is MISSING:
        return at().path(p)
    raise NotImplementedError


@overload
def get[S, A](obj: S, path: Lens[S, A]) -> A: ...
@overload
def get[S, A, D](obj: S, path: Lens[S, A], *, default: D) -> A | D: ...
@overload
def get[S, A](obj: S, path: Traversal[S, A]) -> list[A]: ...
@overload
def get(obj: object, path: PathLike, *, default: Any = ...) -> Any: ...
# NO_DEFAULT marks "no default passed", so None is a real default.
def get(
    obj: object, path: PathLike | Lens[Any, Any] | Traversal[Any, Any], *, default: object = NO_DEFAULT
) -> Any:
    """The value at ``path`` in ``obj``.

    A missing focus (a missing key, an index past the end, or a missing/``None``
    intermediate) returns ``default`` if one is given, else raises ``KeyError``.
    A ``None`` leaf is a real value and is returned. The default covers any
    missing segment, not only the leaf (as in pydash); for a default on the leaf
    only, get the prefix first: ``get(get(obj, prefix), [k], default=d)`` still
    raises ``KeyError`` on a missing prefix. Returns ``Any`` with a raw
    path; with a ``Lens[S, A]``, ``A`` (or ``A | D`` given a default), the same as
    ``lens.get(obj)``. With a ``Traversal[S, A]`` (planned, V6), ``list[A]`` of every focus
    (missing ones skipped, never ``KeyError``), the same as ``traversal.get(obj)``;
    no default (``TypeError`` if one is passed).

    >>> get(Map(a=Map(b=(1, 2))), "a.b[1]")
    2
    >>> get(Map(), "a.b", default=0)
    0
    """
    if isinstance(path, Traversal):
        if default is not NO_DEFAULT:
            raise TypeError("get with a Traversal takes no default (it returns a list)")
        return path.get(obj)
    if isinstance(path, Lens):
        return path.get(obj, default=default)
    found = next(iter(collect(parse(path), obj)), MISSING)
    if found is not MISSING:
        return found
    if default is NO_DEFAULT:
        raise KeyError(path)
    return default


def has[S](obj: S, path: PathLike | Lens[S, Any] | Traversal[S, Any]) -> bool:
    """True when ``path`` resolves to a value in ``obj`` (a ``None`` leaf counts).

    pydash ``has``. A missing segment anywhere on the path -> False. With a lens,
    ``lens.has(obj)``: a value failing one of its ``.check``s (``pydantic.ValidationError``)
    also counts as missing -> False (``.check`` is planned, V5). With a traversal
    (planned, V6), ``traversal.has(obj)``: at least one focus exists.
    """
    if isinstance(path, (Lens, Traversal)):
        return path.has(obj)
    return next(iter(collect(parse(path), obj)), MISSING) is not MISSING


def has_all[S](obj: S, path: PathLike | Lens[S, Any] | Traversal[S, Any]) -> bool:
    """True when *every* focus of ``path`` exists in ``obj``.

    A raw path has exactly one focus, so this equals :func:`has`; on a lens, also
    equals :func:`has`. With a traversal (planned, V6), ``traversal.has_all(obj)``: a missing
    segment anywhere (before the selection included) or a ``.check`` failure counts
    as a missing focus; an empty collection is vacuously True and a missing
    collection is False.
    """
    if isinstance(path, Traversal):
        return path.has_all(obj)
    return has(obj, path)


@overload
def set_[S, A](obj: S, path: Lens[S, A], value: A) -> S: ...
@overload
def set_[S, A](obj: S, path: Traversal[S, A], value: A) -> S: ...
@overload
def set_(obj: object, path: PathLike, value: Any) -> Any: ...
def set_[S](obj: S, path: PathLike | Lens[S, Any] | Traversal[S, Any], value: Any) -> S:
    """A copy of ``obj`` with ``value`` at ``path``, creating missing intermediates.

    Through a lens it keeps ``obj``'s static type; a raw path can write anything, so
    it returns ``Any`` (sound-creation.md Q4). Setting the value already there returns ``obj``
    itself (``is``). An empty list path ``[]`` addresses ``obj`` itself, so
    ``set_(obj, [], v)`` returns ``v`` (pydash instead writes a ``None`` key).
    With a ``Lens[S, A]``, ``value`` must be an ``A``; same as ``lens.set(obj, value)``.
    With a ``Traversal[S, A]`` (planned, V6), every focus is set (``traversal.set(obj, value)``).

    >>> set_(Map(), "a.b[1].c", 1)
    immutables.Map({'a': immutables.Map({'b': (None, immutables.Map({'c': 1}))})})
    """
    if isinstance(path, (Lens, Traversal)):
        return path.set(obj, value)
    return cast("S", over(parse(path), obj, lambda old, key, parent: value, Ctx()))


@overload
def update[S, A](obj: S, path: Lens[S, A], updater: Callable[[A], A], *, default: A = ...) -> S: ...
@overload
def update[S, A](
    obj: S, path: Lens[S, A], updater: Callable[[A, Hashable | None], A], *, default: A = ...
) -> S: ...
@overload
def update[S, A](
    obj: S, path: Lens[S, A], updater: Callable[[A, Hashable | None, object], A], *, default: A = ...
) -> S: ...
@overload
def update[S, A](
    obj: S, path: Traversal[S, A], updater: Callable[[A], A], *, default: A = ...
) -> S: ...
@overload
def update[S, A](
    obj: S, path: Traversal[S, A], updater: Callable[[A, Hashable | None], A], *, default: A = ...
) -> S: ...
@overload
def update[S, A](
    obj: S, path: Traversal[S, A], updater: Callable[[A, Hashable | None, object], A], *, default: A = ...
) -> S: ...
@overload
def update(obj: object, path: PathLike, updater: Callable[..., Any], *, default: Any = ...) -> Any: ...
# NO_DEFAULT marks "no default= passed": a missing leaf then raises KeyError.
def update[S](
    obj: S,
    path: PathLike | Lens[S, Any] | Traversal[S, Any],
    updater: Callable[..., Any],
    *,
    default: object = NO_DEFAULT,
) -> S:
    """A copy of ``obj`` with the value at ``path`` replaced by ``updater(old)``.

    ``updater`` is called by arity like pydash callbacks (``pydash.helpers.callit``):
    ``f(value)``, ``f(value, key)`` or ``f(value, key, parent)``, where ``key`` is the
    last path key and ``parent`` the container holding the value. A missing leaf
    calls ``f(default)`` if ``default=`` is given, else raises ``KeyError``; a
    ``None`` leaf is a real value and is passed as is. ``updater`` must be callable
    (``TypeError`` otherwise): use :func:`set_` to write a constant. Missing
    intermediates are created as for :func:`set_`. A raw path returns ``Any``, as
    :func:`set_`.

    With a ``Lens[S, A]`` the updater takes 1, 2 or 3 arguments (the 1-argument
    form first so lambdas are fully checked), receives an ``A`` and ``default``
    must be an ``A``; the same as ``lens.update(obj, f, default=...)``. A
    ``Traversal[S, A]`` (planned, V6) is typed the same way and updates every focus
    (``traversal.update(obj, f, default=...)``; an element lacking the leaf needs
    ``default=``, else ``KeyError``).

    >>> update(Map(), "count", lambda n: n + 1, default=0)
    immutables.Map({'count': 1})
    """
    if not callable(updater):
        raise TypeError(f"update needs a callable updater, got {updater!r}; use set_ to write a value")
    if isinstance(path, (Lens, Traversal)):
        return path.update(obj, updater, default=default)
    f = updater

    def leaf(old: object, key: Hashable | None, parent: object) -> object:
        if old is MISSING:
            if default is NO_DEFAULT:
                raise KeyError(path)
            old = default
        return _callit(f, old, key, parent)

    return cast("S", over(parse(path), obj, leaf, Ctx()))


def unset[S](obj: S, path: PathLike | Lens[S, Any] | Traversal[S, Any]) -> S:
    """A copy of ``obj`` without the value at ``path``.

    Returns the new object, not pydash's ``bool``. A missing path (including a
    missing/``None`` intermediate whose declared type doesn't refuse) returns ``obj``
    itself unchanged; nothing is created. Removing a sequence element shifts later
    elements down. A present ``Lens.of`` focus can't be removed -> ``TypeError``.
    Keeps ``obj``'s static type. With a traversal, every focus is removed
    (``traversal.unset(obj)``).

    Removal rule (docs/differences-from-pydash.md section 6): only a container
    that may lose an entry loses one: an ``immutables.Map`` or a ``list``, or one
    declared (``at[T]``, a record's field hints) a variadic sequence or a
    non-TypedDict mapping. Anything else -> ``TypeError``, decided by type before
    data (an absent key too): a ``dict``/``tuple`` with no declared type (so a raw
    path never removes from one; spell ``unset(d, at[dict[str, int]] // "a")``), a
    TypedDict, a fixed tuple, a record field, a scalar. Except: a fixed tuple slot
    or a record field whose declared type admits ``None`` (``X | None``, ``Any``,
    ``object``) gets ``None`` (``obj`` itself when it already holds ``None``).

    The empty path is not a missing path: it is ``obj`` itself (section 7), which
    nothing stores, so there is no slot to remove -> ``TypeError``, the same under
    every spelling (raw ``[]`` as much as ``path([])`` / ``at()``, like the lens
    methods always did). pydash's ``unset`` is a silent no-op there instead.
    """
    if isinstance(path, (Lens, Traversal)):
        return path.unset(obj)
    steps = parse(path)
    if not steps:
        raise TypeError(_UNSET_EMPTY)
    new = over(steps, obj, lambda old, key, parent: DELETE, Ctx(create=False))
    return obj if new is DELETE else cast("S", new)


# The default overload returns a union of tuples, not ``tuple[A | D, S]`` as the
# methods do: see the typing-convention comment on ``Lens.pop``.
@overload
def pop[S, A](obj: S, path: Lens[S, A]) -> tuple[A, S]: ...
@overload
def pop[S, A, D](obj: S, path: Lens[S, A], *, default: D) -> tuple[A, S] | tuple[D, S]: ...
@overload
def pop(obj: object, path: PathLike, *, default: Any = ...) -> tuple[Any, Any]: ...
# NO_DEFAULT marks "no default passed", so None is a real default.
def pop(obj: object, path: PathLike | Lens[Any, Any], *, default: object = NO_DEFAULT) -> tuple[Any, Any]:
    """``(value, new_obj)``: the value at ``path`` and ``obj`` without it, in one walk.

    ``get`` then ``unset`` at the same location: ``pop(obj, p) == (get(obj, p),
    unset(obj, p))``. A missing focus raises ``KeyError`` unless ``default`` is given,
    then returns ``(default, obj)`` with ``obj`` itself. A ``None`` leaf is a value.
    The empty path and whatever ``unset`` refuses (its removal rule, decided before
    the read: ``default`` doesn't help) -> ``TypeError``, as ``unset``. With a ``Lens[S, A]`` the value is an ``A``, the
    same as ``lens.pop(obj)``.

    pydash's ``pop(array, index)`` made persistent and generalized to paths, as
    ``unset`` is pydash's ``unset``: at depth one ``pop(xs_tuple, i)`` gives the value
    and remaining elements ``pydash.pop(xs_list, i)`` does, except that out of
    range is ``KeyError`` (as ``get``), and the path is required.

    >>> pop(Map(a=1, b=2), "a")
    (1, immutables.Map({'b': 2}))
    """
    if isinstance(path, Traversal):
        raise NotImplementedError("pop with a Traversal arrives with V6")
    if isinstance(path, Lens):
        return path.pop(obj, default=default)
    return _pop_steps(parse(path), obj, default, path)
