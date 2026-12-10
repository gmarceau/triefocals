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
    """Start a lens or a `Focus`.

    A *lens* is a path stored as a typeful value: it reads one spot inside a bigger
    value, and builds a new value with that spot changed. The *focus* of a lens is the
    spot it points at. A `Focus` is a lens with its value already attached. `at` starts
    both, in three forms:

    - `at[T]` is a lens over a whole `T`, with nothing stepped into yet: a `Lens[T, T]`.
      Narrow it with `/`, `//`, and the builders of [`Lens`][triefocals.Lens]. `T` is
      anything you can write as an annotation: a class, `Map[str, int]`, a union, a
      `type` alias. The lens keeps `T`, and a write creates missing levels from it.
    - `at(v)` is a [`Focus`][triefocals.Focus] on the value `v`, typed from the declared
      type of `v`. Its reads return the focus, and its writes return the new `v`.
    - `at()` is the untyped lens, a `Lens[Any, Any]`. `at / k` and `at // p` are short
      for `at() / k` and `at() // p`.

    `at` takes a type in brackets and a value in parentheses, and it never takes a path.
    `at(T)` with a type raises `TypeError`, and mypy flags it. `at("grid")` and
    `at["grid"]` raise `TypeError` too: write `at // "grid"` for a raw path, or
    `at / "grid"` for one exact key.

    Guide: [Typed lenses](guide/03-lenses.md#typed-lenses), [Updating a value where it
    lives](guide/04-focus.md), and [What `at(v)`
    refuses](guide/04-focus.md#what-atv-refuses).

    Example:
        ```python
        from immutables import Map

        from triefocals import at

        apples = at[Map[str, int]] / "apples"  # Lens[Map[str, int], int]
        assert apples.get(Map(apples=3)) == 3
        assert apples.set(Map(), 5) == Map(apples=5)

        stock = Map(apples=3)
        assert (at(stock) / "apples").update(lambda n: n + 1) == Map(apples=4)
        assert stock == Map(apples=3)  # unchanged
        ```
    """
    # For maintainers: mypy infers UseAtBracketsForAType for at(T), which has no
    # operations, so at(T) / k is a static error. It misses only a union spelled at
    # the call site, at(int | None), which still raises at runtime. The identity lens
    # has no steps: get(s) is s, set(s, v) is v, and unset raises TypeError.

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
        """`at(v)` is a `Focus` on the value `v`; `at()` is the untyped lens.

        Args:
            v: The value to focus. Leave it out for the untyped lens.

        Returns:
            A `Focus[S, S]` on `v`, where `S` is the declared type of `v`. With no
            argument, a `Lens[Any, Any]`.

        Raises:
            TypeError: `v` is a type, which goes in brackets as `at[T]`; or `v` is a
                `str`, an `int`, or a `list`, which reads as a path: write `at // p`, or
                `at / k` for one exact key.
        """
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
        """`at[T]` is a typed lens over a whole `T`, with no steps yet.

        Args:
            tp: The declared type: a class, a generic such as `Map[str, int]`, a union,
                an `Annotated` type, or a `type` alias.

        Returns:
            A `Lens[T, T]`. It keeps `T`, so a write creates missing levels from it, and
            the lens prints as `at[T]`.

        Raises:
            TypeError: `tp` is not a type: a path such as `"grid"`, a tuple of types, or
                any other value.
        """
        return self._root(tp, "at[]")

    @overload
    def __truediv__[A, B](self, other: Lens[A, B]) -> Lens[A, B]: ...
    @overload
    def __truediv__[A, B](self, other: Traversal[A, B]) -> Traversal[A, B]: ...  # type: ignore[overload-overlap]
    @overload
    def __truediv__(self, other: object) -> Lens[Any, Any]: ...
    def __truediv__(self, other: object) -> Lens[Any, Any] | Traversal[Any, Any]:
        """`at / k` is an untyped lens on one exact key, short for `at() / k`.

        With a lens on the right, `at / lens` is that lens itself, with its types. So a
        chain folded from `at`, such as `reduce(truediv, lenses, at)`, is the chain
        written by hand.

        Args:
            other: A key, taken as it is and never parsed; or a lens.

        Returns:
            A `Lens[Any, Any]` on the key `other`; or `other` itself when it is a lens.
        """
        # at() / l returns l at runtime too, but is typed Lens[Any, B], since at() is
        # Lens[Any, Any] (triefocals-4az.86.35).
        return self() / other

    def __floordiv__(self, p: PathLike) -> Lens[Any, Any]:
        """`at // p` is an untyped lens over the raw path `p`, short for `at() // p`.

        Args:
            p: A raw path, such as `"a.b[0]"` or `["a", "b", 0]`.

        Returns:
            A `Lens[Any, Any]` over `p`.

        Raises:
            TypeError: `p` is not a `str`, an `int`, or a `list`.
        """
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
    """Build an untyped lens from a raw path.

    `path(p)` is `at // p`: the raw path, as a lens you can store, pass around, and
    compose. Its two types are `Any`; for a typed lens, start from `at[T]`.

    Guide: [Composing lenses: `then`](guide/03-lenses.md#composing-lenses-then).

    Args:
        p: A raw path, such as `"a.b[0]"` or `["a", "b", 0]`.
        t: Planned: a type to check the focus against at runtime. Passing one raises
            `NotImplementedError` for now.

    Returns:
        A `Lens[Any, Any]` over `p`.

    Raises:
        NotImplementedError: `t` was given.

    Example:
        ```python
        from immutables import Map

        from triefocals import path

        city = path("address.city")
        amara = Map(address=Map(city="Paris"))
        assert city.get(amara) == "Paris"
        assert city.set(amara, "Lyon") == Map(address=Map(city="Lyon"))
        ```
    """
    # Planned (V5): path(p, T) narrows the focus to T (Lens[Any, T]) with a strict
    # pydantic runtime check, exactly like Lens.check: get raises
    # pydantic.ValidationError on a wrong type, has returns False, set/update validate
    # the written value. T is any type form (PEP 747 TypeForm) or a TypeAdapter[T].
    # The source stays Any; at[S].path(p, T) keeps it.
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
    """Read the value at a path.

    A missing path raises `KeyError`, unless you pass `default`. A level on the way that
    is missing or `None` makes the path missing. A `None` stored at the end of the path
    is a value like any other, and you get it back.

    Guide: [Reading: `get`, `has`, and
    `has_all`](guide/02-paths.md#reading-get-has-and-has_all).

    Args:
        obj: The value to read from.
        path: A raw path such as `"a.b[0]"`, or a lens.
        default: What to return when the path is missing. It covers the whole path, not
            only its last step. `None` is a real default.

    Returns:
        The value at `path`. With a raw path its type is `Any`. With a `Lens[S, A]` it
        is an `A`, or `A | D` when you pass a default of type `D`.

    Raises:
        KeyError: The path is missing and no `default` was given.

    Example:
        ```python
        import pytest
        from immutables import Map

        from triefocals import get

        cart = Map(items=(Map(name="street-food tour", price=35.0),))
        assert get(cart, "items[0].price") == 35.0
        assert get(cart, "items[3].price", default=0.0) == 0.0

        with pytest.raises(KeyError):
            get(cart, "items[3].price")
        ```
    """
    # For a default on the last step only, get the prefix first:
    # get(get(obj, prefix), [k], default=d) still raises KeyError on a missing prefix.
    # With a Traversal[S, A] (planned, V6): list[A] of every focus (missing ones
    # skipped, never KeyError), the same as traversal.get(obj); no default
    # (TypeError if one is passed).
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
    """Tell whether a path leads to a value.

    A `None` stored at the end of the path counts as present. A level on the way that is
    missing or `None` makes the answer `False`; `has` does not raise for a missing path.

    Guide: [Reading: `get`, `has`, and
    `has_all`](guide/02-paths.md#reading-get-has-and-has_all).

    Args:
        obj: The value to look in.
        path: A raw path or a lens.

    Returns:
        `True` when [`get`][triefocals.get] would find a value at `path`.

    Example:
        ```python
        from immutables import Map

        from triefocals import has

        m = Map(a=Map(b=None))
        assert has(m, "a.b")  # None is a value
        assert not has(m, "a.c")
        assert not has(m, "a.b.c")
        ```
    """
    # With a lens, lens.has(obj): a value failing one of its .check steps (V5, planned)
    # also counts as missing. With a traversal (V6, planned): at least one focus exists.
    if isinstance(path, (Lens, Traversal)):
        return path.has(obj)
    return next(iter(collect(parse(path), obj)), MISSING) is not MISSING


def has_all[S](obj: S, path: PathLike | Lens[S, Any] | Traversal[S, Any]) -> bool:
    """Tell whether every focus of a path exists.

    A raw path and a lens each have exactly one focus, so today this is
    [`has`][triefocals.has]. It is here for traversals, which are planned: a traversal
    focuses many spots, and there `has` will mean that at least one exists, and
    `has_all` that every one does.

    Guide: [Reading: `get`, `has`, and
    `has_all`](guide/02-paths.md#reading-get-has-and-has_all).

    Args:
        obj: The value to look in.
        path: A raw path or a lens.

    Returns:
        `True` when `path` leads to a value in `obj`.
    """
    # With a traversal (V6, planned), traversal.has_all(obj): a missing segment
    # anywhere (before the selection included) or a .check failure counts as a missing
    # focus; an empty collection is vacuously True and a missing collection is False.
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
    """Write a value at a path and return the new object.

    `obj` is not changed. The result is a new value that shares every part the write did
    not touch, and a write of the value that is already there returns `obj` itself. A
    `Map` or a `tuple` on the way is rebuilt, a `dict` or a `list` is copied, and a
    dataclass or a namedtuple is replaced with `copy.replace`.

    Missing levels on the way are created, and a level that holds `None` counts as
    missing. With a raw path, a key creates a `Map()`, and an index creates a `tuple`,
    padded with `None` up to the index. With a lens, the levels are created as
    [`Lens.set`][triefocals.Lens.set] creates them.

    Guide: [Writing: `set_`](guide/02-paths.md#writing-set_) and [Write
    semantics](guide/02-paths.md#write-semantics).

    Args:
        obj: The value to write into.
        path: A raw path or a lens. The empty path `[]` is `obj` itself, so the result
            is `value`.
        value: The value to store. With a `Lens[S, A]`, mypy checks that it is an `A`.

    Returns:
        The new object. With a lens it has the type of `obj`. With a raw path it is
        `Any`, because a raw path can write anything.

    Raises:
        TypeError: A `str` or a `bytes` is on the way: there is nothing inside one to
            write to.
        IndexError: A negative index, such as `"a[-1]"`, points into a level that had to
            be created.

    Example:
        ```python
        from immutables import Map

        from triefocals import set_

        state = Map(users=Map(dmitri=Map(city="Paris")))
        moved = set_(state, "users.dmitri.city", "Lyon")
        assert moved == Map(users=Map(dmitri=Map(city="Lyon")))
        assert state["users"]["dmitri"]["city"] == "Paris"  # unchanged

        assert set_(Map(), "a.b[1]", "x") == Map(a=Map(b=(None, "x")))  # levels created
        ```
    """
    # Why Any for a raw path: sound-creation.md Q4. pydash writes a None key for the
    # empty path. With a Traversal[S, A] (planned, V6), every focus is set.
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
    """Replace the value at a path with the result of a function.

    The function receives the current value and returns the new one. `obj` is not
    changed, missing levels on the way are created as [`set_`][triefocals.set_] creates
    them, and when the function returns the value it was given, you get `obj` itself
    back.

    Guide: [Updating: `update`](guide/02-paths.md#updating-update).

    Args:
        obj: The value to write into.
        path: A raw path or a lens.
        updater: Called as `updater(value)`. A function of two or three parameters is
            called as `updater(value, key)` or `updater(value, key, parent)`, where
            `key` is the last key of the path and `parent` is the container that holds
            the value. With a `Lens[S, A]`, mypy checks that it takes an `A` and returns
            one.
        default: Passed to `updater` in place of the current value when there is none.
            `None` is a real default.

    Returns:
        The new object. With a lens it has the type of `obj`; with a raw path it is
        `Any`.

    Raises:
        KeyError: There is no value at `path` and no `default` was given.
        TypeError: `updater` is not callable. To write a constant, use
            [`set_`][triefocals.set_].

    Example:
        ```python
        import pytest
        from immutables import Map

        from triefocals import update

        counts = Map(apples=3)
        assert update(counts, "apples", lambda n: n + 1) == Map(apples=4)
        assert update(counts, "pears", lambda n: n + 1, default=0) == Map(apples=3, pears=1)

        with pytest.raises(KeyError):
            update(counts, "pears", lambda n: n + 1)
        ```
    """
    # updater is called by arity like pydash callbacks (pydash.helpers.callit). The
    # 1-argument overload comes first so that lambdas are fully checked. A None leaf
    # is a real value and is passed as is. A Traversal[S, A] (planned, V6) is typed the
    # same way and updates every focus.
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
    """Remove the value at a path and return the new object.

    `obj` is not changed. When there is nothing at the path, you get `obj` itself back,
    and nothing is created. Removing an element of a sequence shifts the later elements
    down.

    An entry is removed only from a container that can lose one: a `Map`, a `list`, or a
    container whose declared type says so, such as the `dict` under
    `at[dict[str, int]]`. Everything else is refused with `TypeError`: a `dict` or a
    `tuple` with no declared type, which is what a raw path meets; a key of a
    `TypedDict`; a slot of a fixed tuple; a field of a record. The exception is a slot
    or a field whose declared type admits `None`: it is set to `None`. The refusal is
    decided by the type of the container, before looking at the data, so it applies to
    an absent key too.

    Guide: [Removing: `unset` and `pop`](guide/02-paths.md#removing-unset-and-pop) and
    [Why a removal can be refused](guide/02-paths.md#why-a-removal-can-be-refused).

    Args:
        obj: The value to remove from.
        path: A raw path or a lens.

    Returns:
        The new object, with the type of `obj`. pydash returns a `bool` here.

    Raises:
        TypeError: The container cannot lose an entry, as described above; or `path` is
            empty: the empty path is `obj` itself, and there is nothing to remove it
            from.

    Example:
        ```python
        import pytest
        from immutables import Map

        from triefocals import at, unset

        m = Map(a=Map(b=1, c=2))
        assert unset(m, "a.b") == Map(a=Map(c=2))
        assert unset(m, "a.x") is m  # nothing there

        with pytest.raises(TypeError):
            unset({"a": 1}, "a")  # a plain dict, with no declared type

        assert unset({"a": 1}, at[dict[str, int]] / "a") == {}
        ```
    """
    # The removal rule in full is docs/differences-from-pydash.md section 6; the empty
    # path is section 7 (pydash's unset is a silent no-op there). A present Lens.of
    # focus can't be removed either (TypeError). With a traversal (planned, V6), every
    # focus is removed.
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
    """Remove the value at a path, and return it with the new object.

    `pop(obj, p)` is `(get(obj, p), unset(obj, p))` in one walk. It reads as
    [`get`][triefocals.get] does, and it removes what [`unset`][triefocals.unset]
    removes.

    Guide: [Removing: `unset` and `pop`](guide/02-paths.md#removing-unset-and-pop).

    Args:
        obj: The value to remove from.
        path: A raw path or a lens.
        default: What to return as the value when the path is missing. `None` is a real
            default.

    Returns:
        The pair `(value, new_obj)`. When the path is missing and `default` is given,
        the pair is `(default, obj)`, with `obj` itself.

    Raises:
        KeyError: The path is missing and no `default` was given.
        TypeError: [`unset`][triefocals.unset] refuses this removal, or `path` is empty.
            `default` does not help: the refusal is decided by type, before the read.

    Example:
        ```python
        from immutables import Map

        from triefocals import pop

        sessions = Map(hana="token-1", tomas="token-2")
        token, sessions = pop(sessions, "hana")
        assert token == "token-1"
        assert sessions == Map(tomas="token-2")
        ```
    """
    # pydash's pop(array, index) made persistent and generalized to paths: at depth
    # one pop(xs_tuple, i) gives the value and remaining elements pydash.pop(xs_list, i)
    # does, except that out of range is KeyError (as get), and the path is required.
    if isinstance(path, Traversal):
        raise NotImplementedError("pop with a Traversal arrives with V6")
    if isinstance(path, Lens):
        return path.pop(obj, default=default)
    return _pop_steps(parse(path), obj, default, path)
