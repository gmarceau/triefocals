"""Builder-chain repr for optics (V9): ``repr(lens)`` is code you can paste back.

Skeleton (triefocals-4az.14.3): signatures and the notation below are the spec;
bodies raise ``NotImplementedError`` and are filled in by triefocals-4az.14.1.
Nothing calls these yet: ``Lens``/``Traversal`` keep the dataclass repr until
14.1 wires :func:`render_optic` in as ``_Optic.__repr__`` (a raising ``__repr__``
would break every message that prints a lens, e.g. ``KeyError(lens)``).

Notation
--------

A method chain: the root, then one builder call per segment::

    at[Inventory].attr('counts').path('apples')
    at().path('users').filter({'active': True}).path('email')
    at().path('a.b').check(int)
    at().path('a').key(3)                  # int Map key: never '.3' or '[3]'
    at().path(['a', ('x', 1)])             # a tuple key: list form
    at().path('a\\\\.b')                     # the one key 'a.b' (repr doubles the \\)

* **Root**: ``at[T]`` for a lens built from ``at[T]`` (``T`` rendered by
  :func:`render_form`, so ``at[Map[str, int]]``), ``at()`` when ``root`` is ``None``
  (``at()``, ``at / k``, ``at // p``, ``path(p)``). A chain whose root is ``None``
  and whose first step is a ``Custom`` starts with ``Lens.of(...)`` instead of
  ``at().then(Lens.of(...))`` (equal optics).
* **Props** (``.key``/``.index``/``.attr``/``.field``/``.path`` and ``/``/``//``
  all make the same ``Prop`` steps) are merged by :func:`merge_props`: the longest
  ``.path('...')`` string that parses back (``_paths.parse``) to exactly the same
  ``Prop`` tuple, else the longest ``.path([...])`` list that does, else one
  ``.key(k)`` / ``.index(i)`` / ``.attr(name)`` call. Round-tripping through the
  parser is the only escape rule, so every tricky key falls out of it:

  - an int Map key (``Prop(3)``, from ``/ 3`` or ``.key(3)``) parses neither as
    ``'a.3'`` (the string key ``'3'``) nor as ``['a', 3]`` (an index), so it
    prints ``.key(3)``;
  - a record attribute (``Prop(name, record=True)``, from ``.attr``/``.field``)
    has no path spelling: ``.attr('name')``. So ``.field(lambda i: i.counts)``
    prints ``.attr('counts')``, which builds an equal lens;
  - a dot in a key is escaped (``'a\\\\.b'`` in the repr) when that round-trips;
  - a ``'[0]'``-looking string key, a key with brackets or backslashes the
    grammar rewrites, a non-``str`` key (tuple, ``None``, float) fall back to the
    list form or to ``.key(k)``, whichever round-trips first.

* **Other steps** print as the builder that made them (:func:`render_step`):
  ``.each()``, ``.filter(pred)``, ``.reject(pred)`` (``Select``, V6),
  ``.find(pred)`` / ``.find_last(pred)`` (``Find``, V7: the case is added with the
  step type), ``.check(T)`` (``Check``, V5; ``.path(p, T)`` prints as
  ``.path(p).check(T)``, the same steps), and ``.then(Lens.of(get, set))`` /
  ``.then(Lens.of(get, set, 'name'))`` (``Custom``, V4).
* **Callables** by name (:func:`render_callable`): ``__qualname__``, ``<lambda>``
  for a lambda, else ``repr``. **Predicates** as the shorthand the user passed
  (:func:`render_pred`: ``{'active': True}``, ``['name', 'bob']``, ``'active'``).

Round trip: ``eval(repr(l)) == l`` for every *shorthand-only* optic, i.e. one made
of ``Prop`` steps, ``Select``/``Find`` steps whose predicate is a shorthand (not a
callable), and ``Check`` steps whose form is a plain type or a parametrized
generic (not a ``TypeAdapter``, which compares by identity), evaluated where
``at``, ``Lens`` and the named types are in scope. ``root`` is excluded from
equality, so the root never breaks the round trip. Names print bare
(``Inventory``, not ``mymod.Inventory``): the repr is meant to be pasted where the
user's own names are imported.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

from triefocals._steps import FrozenPred, Prop, Step

if TYPE_CHECKING:
    from triefocals._optics import _Optic

__all__ = [
    "Call",
    "merge_props",
    "path_list",
    "path_string",
    "render_callable",
    "render_form",
    "render_optic",
    "render_pred",
    "render_root",
    "render_step",
]


@dataclasses.dataclass(frozen=True, slots=True)
class Call:
    """One segment of a rendered chain: a builder call ``.method(arg, ...)``.

    ``args`` are already rendered source text (``"'a.b'"``, ``"int"``,
    ``"{'active': True}"``), so tests can check the merging and the per-step
    rendering without parsing the final string. ``str(Call("path", ("'a.b'",)))``
    is ``".path('a.b')"``; ``str(Call("each", ()))`` is ``".each()"``.
    """

    method: str
    """The builder's name: ``path``, ``key``, ``index``, ``attr``, ``each``,
    ``filter``, ``reject``, ``find``, ``find_last``, ``check``, ``then``."""

    args: tuple[str, ...] = ()
    """The rendered positional arguments, in order."""

    def __str__(self) -> str:
        """``.method(arg1, arg2)``."""
        raise NotImplementedError


def render_optic(optic: _Optic) -> str:
    """The full builder-chain repr of a ``Lens`` or ``Traversal`` (see the module
    docstring): :func:`render_root` followed by the segments of its steps, Prop runs
    merged by :func:`merge_props`, every other step by :func:`render_step`.

    ``at()`` and ``at[T]`` (no steps) print as just the root. 14.1 installs this
    as ``_Optic.__repr__``.
    """
    raise NotImplementedError


def render_root(root: object) -> str:
    """``at()`` for ``None``, else ``at[<render_form(root)>]``: ``at[Inventory]``,
    ``at[Map[str, int]]``; a PEP 695 alias by its name (``at[State]``)."""
    raise NotImplementedError


def merge_props(props: Sequence[Prop]) -> tuple[Call, ...]:
    """Render a run of consecutive ``Prop`` steps as few builder calls as possible.

    Greedy from the left: take the longest prefix whose :func:`path_string`
    exists, and emit ``.path('<string>')``; if not even the first Prop has one,
    the longest prefix whose :func:`path_list` exists, ``.path([...])``; if
    neither, one call for the first Prop: ``.attr(name)`` for a ``record`` Prop,
    ``.index(i)`` for a ``seq`` Prop, ``.key(k)`` otherwise. Repeat on the rest.

    A prefix that is a lone index Prop prints ``.index(i)`` rather than
    ``.path('[i]')``. Concatenating the calls rebuilds ``props`` exactly
    (``seq``/``record`` flags included): that is the invariant tests check. Empty
    ``props`` -> ``()``.

    Examples: ``(Prop('a'), Prop('b'))`` -> ``.path('a.b')``;
    ``(Prop('a'), Prop(0, seq=True))`` -> ``.path('a[0]')``;
    ``(Prop('a'), Prop(3))`` -> ``.path('a')``, ``.key(3)``;
    ``(Prop('a'), Prop(('x', 1)))`` -> ``.path(['a', ('x', 1)])``;
    ``(Prop('counts', record=True), Prop('apples'))`` -> ``.attr('counts')``,
    ``.path('apples')``.
    """
    raise NotImplementedError


def path_string(props: Sequence[Prop]) -> str | None:
    """The pydash path string for ``props``, or ``None`` if there is none.

    Builds the candidate (``str`` keys joined by ``.`` with dots escaped as
    ``\\.``, ``seq`` int keys as ``[i]``) and returns it only if
    ``_paths.parse(candidate) == tuple(props)``. A non-``str`` non-``seq`` key, a
    ``record`` Prop, or a key the grammar rewrites (``'[0]'``, some backslash
    and bracket mixes) -> ``None``. Empty ``props`` -> ``None`` (``''`` parses to
    the one key ``''``).
    """
    raise NotImplementedError


def path_list(props: Sequence[Prop]) -> list[object] | None:
    """The pydash list path for ``props`` (``['a', ('x', 1), 0]``), or ``None``.

    One element per Prop, its key; returned only if
    ``_paths.parse(candidate) == tuple(props)``. Fails for a non-``seq`` int key
    (a list ``int`` is an index), a ``seq`` non-int key, a ``record`` Prop, and a
    ``'[0]'``-looking or backslashed string key. Empty ``props`` -> ``None``.
    """
    raise NotImplementedError


def render_step(step: Step) -> Call:
    """The builder call for one non-``Prop`` step.

    * ``Select(None)`` -> ``.each()``; ``Select(p)`` -> ``.filter(<render_pred(p)>)``;
      ``Select(p, negate=True)`` -> ``.reject(...)``;
    * ``Find(p, last)`` (V7) -> ``.find(...)`` / ``.find_last(...)``;
    * ``Check(form)`` -> ``.check(<render_form(form)>)``;
    * ``Custom(g, s, name)`` -> ``.then(Lens.of(<g>, <s>))``, with ``, '<name>'``
      when ``name`` is set.

    ``Prop`` is not handled here (``TypeError``): runs of Props go through
    :func:`merge_props`. An unknown step kind -> ``.then(<repr(step)>)``.
    """
    raise NotImplementedError


def render_callable(f: Callable[..., object]) -> str:
    """A callable by name: ``<lambda>`` for a lambda, else ``f.__qualname__``
    (``is_active``, ``User.is_active``, ``outer.<locals>.inner``); ``repr(f)`` when
    there is no ``__qualname__`` (``functools.partial``, callable instances)."""
    raise NotImplementedError


def render_form(form: object) -> str:
    """A type form as source text.

    A class by ``__qualname__`` (``int``, ``Inventory``); a parametrized generic as
    origin plus rendered args (``Map[str, int]``, ``tuple[int, ...]``); a union
    with ``|`` (``int | None``); ``None``/``NoneType`` as ``None``; a PEP 695 alias
    by its ``__name__``; a ``TypeAdapter`` as ``TypeAdapter(<its type>)``; anything
    else (``Literal``, ``Annotated``...) by ``repr`` with ``typing.`` dropped.
    """
    raise NotImplementedError


def render_pred(pred: FrozenPred) -> str:
    """A ``Select``/``Find`` predicate as the user wrote it.

    A callable -> :func:`render_callable`; a shorthand -> ``repr(_steps.thaw(pred))``,
    so a frozen ``Map`` prints as a ``dict`` and a ``FrozenList`` as a ``list``
    (``{'active': True}``, ``['name', 'bob']``, ``('a', 'b')``, ``'active'``);
    ``freeze`` of that text gives back ``pred``.
    """
    raise NotImplementedError
