"""Builder-chain repr for optics and focuses (V9): ``repr(lens)`` is code you can paste back.

Skeleton (triefocals-4az.14.3, amended by 14.6 with the V9 review decisions):
signatures and the notation below are the spec; bodies raise
``NotImplementedError`` and are filled in by triefocals-4az.14.1. Nothing calls
these yet: ``Lens``/``Traversal`` keep the dataclass repr and ``Focus`` its
current repr until 14.1 wires :func:`render_optic` in as ``_Optic.__repr__`` and
:func:`render_focus` as ``Focus.__repr__``.

Notation
--------

A method chain: the root, then one builder call per segment::

    at[Inventory].attr('counts').key('apples')
    at().key('users').filter({'active': True}).key('email')
    at().path('a.b').check(int)
    at().key('a').key(3)                   # int Map key: never '.3' or '[3]'
    at().key('x').key('a.b').path('y.z')   # 'a.b' is one key: never escaped
    at(Map({'a': Map({'b': (1, Map({'c': 2}))})})).path('a.b')   # a Focus

* **Root**: ``at[T]`` for a lens built from ``at[T]`` (``T`` rendered by
  :func:`render_form`, so ``at[Map[str, int]]``), ``at()`` when ``root`` is ``None``
  (``at()``, ``at / k``, ``at // p``, ``path(p)``). A chain whose root is ``None``
  and whose first step is a ``Custom`` starts with ``Lens.of(...)`` instead of
  ``at().then(Lens.of(...))`` (equal optics). A ``Focus`` prints
  ``at(<value>)`` (:func:`render_focus`, the value by :func:`render_value`).
* **Segments** come from :func:`render_steps`, shared by optics and focuses, so
  ``at(v) / 'a' / 'b'`` and ``at / 'a' / 'b'`` print the same tail
  ``.path('a.b')``.
* **Props** (``.key``/``.index``/``.attr``/``.field``/``.path`` and ``/``/``//``
  all make the same ``Prop`` steps) are grouped by :func:`merge_props`:

  - a *lone* Prop prints as its own builder: ``.key(k)``, ``.index(i)`` for a
    ``seq`` Prop, ``.attr(name)`` for a ``record`` Prop. So ``at / 'a'`` prints
    ``at().key('a')`` and ``at / 'a' / 3`` prints ``at().key('a').key(3)``;
  - only a run of **2 or more** *plain* keys merges into ``.path('a.b')``
    (``at // 'a.b'`` -> ``at().path('a.b')``); a plain key is a ``str`` key that
    a path string spells as itself, with no escaping and no brackets. ``seq``
    Props inside a run print as ``[i]`` (``.path('a[0].b')``);
  - **never escape**: a key that would need escaping or brackets in a path
    string (it contains ``.``, ``[`` or ``]``, or ``\\``, or looks like
    ``'[0]'``), a non-``str`` key (an int Map key, a tuple, ``None``...) and a
    ``record`` Prop split the run and print as a lone ``.key(k)`` /
    ``.attr(name)``. Steps ``'x', 'a.b', 'y', 'z'`` -> ``.key('x').key('a.b')
    .path('y.z')``. There is no list form (``.path([...])``).
  - ``.field(lambda i: i.counts)`` makes ``Prop('counts', record=True)``, so
    ``at[Inventory].field(lambda i: i.counts).key('apples')`` prints
    ``at[Inventory].attr('counts').key('apples')``, which builds an equal lens.

* **Other steps** print as the builder that made them (:func:`render_step`):
  ``.each()``, ``.filter(pred)``, ``.reject(pred)`` (``Select``, V6),
  ``.find(pred)`` / ``.find_last(pred)`` (``Find``, V7: the case is added with the
  step type), ``.check(T)`` (``Check``, V5; ``.path(p, T)`` prints as
  ``.path(p).check(T)``, the same steps), and ``.then(Lens.of(get, set))`` /
  ``.then(Lens.of(get, set, 'name'))`` (``Custom``, V4).
* **Callables** by name (:func:`render_callable`): ``__qualname__``, ``<lambda>``
  for a lambda, else ``repr``. **Predicates** as the shorthand the user passed
  (:func:`render_pred`: ``{'active': True}``, ``['name', 'bob']``, ``'active'``).

Not round-trippable parts print inline, in the same chain: a callable predicate
(``at().filter(<lambda>).key('email')``), a ``TypeAdapter`` form, an elided Focus
value (``...``). The repr stays one readable line rather than switching to a
different notation.

**Never raises.** These functions feed ``__repr__``, which error messages call
(``KeyError(lens)``, assertion rewriting, debuggers). Every renderer falls back
to ``repr()`` of the piece it cannot render, and that ``repr`` failing to
``<unrepresentable TYPE>``; 14.1 tests this with objects whose ``__repr__`` raises.

Round trip: ``eval(repr(l)) == l`` for every *shorthand-only* optic, i.e. one made
of ``Prop`` steps, ``Select``/``Find`` steps whose predicate is a shorthand (not a
callable), and ``Check`` steps whose form is a plain type or a parametrized
generic (not a ``TypeAdapter``, which compares by identity), evaluated where
``at``, ``Lens`` and the named types are in scope. ``root`` is excluded from
equality, so the root never breaks the round trip. Names print bare
(``Inventory``, not ``mymod.Inventory``): the repr is meant to be pasted where the
user's own names are imported. A ``Focus`` round-trips too (with ``Map`` in scope)
when its value is not elided and every leaf's repr evaluates back.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

from triefocals._pretty import _PrettyPrinter
from triefocals._steps import FrozenPred, Prop, Step

if TYPE_CHECKING:
    from triefocals._focus import Focus
    from triefocals._optics import _Optic

__all__ = [
    "Call",
    "merge_props",
    "path_string",
    "render_callable",
    "render_focus",
    "render_form",
    "render_optic",
    "render_pred",
    "render_root",
    "render_step",
    "render_steps",
    "render_value",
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
    docstring): :func:`render_root` followed by :func:`render_steps` of its steps.

    ``at()`` and ``at[T]`` (no steps) print as just the root. 14.1 installs this
    as ``_Optic.__repr__``. Never raises.
    """
    raise NotImplementedError


def render_focus(focus: Focus[Any, Any]) -> str:
    """The repr of a ``Focus``: ``at(<render_value(focus.obj)>)`` followed by
    :func:`render_steps` of ``focus.lens.steps``, e.g.
    ``at(Map({'a': Map({'b': (1, Map({'c': 2}))})})).path('a.b')``.

    The segments are exactly the ones the focus's lens prints (its root is not
    shown: the value stands in for it). 14.1 installs this as ``Focus.__repr__``
    (replacing today's ``at(<Map, 2 keys>) / 'A'`` form). Never raises.
    """
    raise NotImplementedError


def render_steps(steps: Sequence[Step]) -> str:
    """The segments of a chain, without a root: ``".key('a').each().path('b.c')"``.

    Consecutive ``Prop`` steps go through :func:`merge_props`, every other step
    through :func:`render_step`; the calls are concatenated (``str`` of each
    :class:`Call`). Empty ``steps`` -> ``''``. Shared by :func:`render_optic` and
    :func:`render_focus`. Never raises.
    """
    raise NotImplementedError


VALUE_MAX_CHARS = 200
"""Length budget of :func:`render_value` (characters, ``...`` included)."""


def render_value(obj: object, *, max_chars: int = VALUE_MAX_CHARS) -> str:
    """A ``Focus`` value on ONE line, in full when it fits in ``max_chars``.

    The one-line form is the pretty printer's (``_pretty._PrettyPrinter.format``
    with ``sort_dicts=True``): ``Map`` as ``Map({...})`` / ``Map()`` at any depth,
    ``tuple``/``dict``/``list`` and scalars as ``repr``, so
    ``Map({'a': Map({'b': (1, Map({'c': 2}))})})``. Never ``immutables.Map``, never
    wrapped.

    Size rule (pprint-depth style, then a hard cut):

    1. the full form (``depth=None``) if it is at most ``max_chars`` long;
    2. else the deepest ``depth`` (from the full depth down to ``1``) whose form
       fits: containers below that level print as ``...`` the way ``pprint``
       cuts them (``Map({...})``, ``(...)``, ``{...}``, ``[...]``), e.g.
       ``Map({'a': Map({...}), 'b': 1})``;
    3. else the ``depth=1`` form cut to ``max_chars - 3`` characters plus
       ``'...'`` (a huge flat Map or a long string leaf).

    An elided value doesn't evaluate back; it is printed inline anyway (accepted
    in the V9 review). Never raises: a leaf whose ``repr`` raises prints as
    ``<unrepresentable TYPE>``.
    """
    try:
        full = _one_line(obj, None)
        if len(full) <= max_chars:
            return full
        # Lengths grow with depth: the first depth that overflows (or reaches the
        # full form) ends the search, and the one before it is the deepest that fits.
        best = None
        depth = 1
        while True:
            form = _one_line(obj, depth)
            if len(form) > max_chars or form == full:
                break
            best = form
            depth += 1
        if best is not None:
            return best
        return _one_line(obj, 1)[: max(max_chars - 3, 0)] + "..."
    except Exception:
        return f"<unrepresentable {type(obj).__name__}>"


def _one_line(obj: object, depth: int | None) -> str:
    """The pretty printer's one-line form of ``obj`` cut at ``depth``, never raising
    for a leaf whose ``repr`` raises."""
    printer = _PrettyPrinter(depth=depth, safe=True)
    return printer.format(obj, {}, depth or 0, 0)[0]


def render_root(root: object) -> str:
    """``at()`` for ``None``, else ``at[<render_form(root)>]``: ``at[Inventory]``,
    ``at[Map[str, int]]``; a PEP 695 alias by its name (``at[State]``)."""
    raise NotImplementedError


def merge_props(props: Sequence[Prop]) -> tuple[Call, ...]:
    """Render a run of consecutive ``Prop`` steps as builder calls (V9 review, Q4).

    Greedy from the left:

    * if the next two or more Props have a :func:`path_string`, take the longest
      such prefix and emit ``.path('<string>')``;
    * else emit one call for the next Prop alone: ``.attr(name)`` for a
      ``record`` Prop, ``.index(i)`` for a ``seq`` Prop, ``.key(k)`` otherwise
      (any key, ``str`` or not, passed as ``repr(k)``: never escaped).

    Repeat on the rest. A lone Prop never prints as ``.path(...)``, even when a
    path string would spell it (``Prop('a')`` -> ``.key('a')``). Concatenating
    the calls rebuilds ``props`` exactly (``seq``/``record`` flags included):
    that is the invariant tests check. Empty ``props`` -> ``()``.

    Examples: ``(Prop('a'),)`` -> ``.key('a')``;
    ``(Prop('a'), Prop('b'))`` -> ``.path('a.b')``;
    ``(Prop('a'), Prop(0, seq=True))`` -> ``.path('a[0]')``;
    ``(Prop('a'), Prop(3))`` -> ``.key('a')``, ``.key(3)``;
    ``(Prop('x'), Prop('a.b'), Prop('y'), Prop('z'))`` -> ``.key('x')``,
    ``.key('a.b')``, ``.path('y.z')``;
    ``(Prop('a'), Prop(('x', 1)))`` -> ``.key('a')``, ``.key(('x', 1))``;
    ``(Prop('counts', record=True), Prop('apples'))`` -> ``.attr('counts')``,
    ``.key('apples')``.
    """
    raise NotImplementedError


def path_string(props: Sequence[Prop]) -> str | None:
    """The pydash path string for ``props`` without any escaping, or ``None``.

    ``str`` keys joined by ``.``, ``seq`` int keys as ``[i]`` (``'a[0].b'``).
    ``None`` when any Prop is not *plain*: a ``record`` Prop, a non-``str``
    non-``seq`` key, a ``str`` key that contains ``.``, ``[``, ``]`` or ``\\``
    (it would need escaping or brackets), or the empty key. Then, as a safety
    net, the candidate is returned only if ``_paths.parse(candidate) ==
    tuple(props)``. A leading ``seq`` Prop is allowed (``'[0].a'``). Empty
    ``props`` -> ``None``.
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
