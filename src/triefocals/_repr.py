"""Builder-chain repr for optics and focuses (V9): ``repr(lens)`` is code you can paste back.

Spec: skeleton triefocals-4az.14.3, amended by 14.6 with the V9 review decisions;
implemented by 14.1. ``_Optic.__repr__`` is :func:`render_optic` and
``Focus.__repr__`` is :func:`render_focus`.

Interim (14.1 was scoped to keys and focuses): ``Select``, ``Check`` and ``Find``
steps print as ``.then(<the step's dataclass repr>)`` until their verticals add
their builder cases to :func:`render_step` (their builders don't work yet).

Notation
--------

A method chain: the root, then one builder call per segment::

    at[Inventory].attr('counts').key('apples')
    at().key('users').filter({'active': True}).key('email')
    at().path('a.b').check(int)
    at().key('a').key(3)                   # int Map key: never '.3' or '[3]'
    at().key('a').getitem(3)               # at / 'a' / 3: an un-hinted int item step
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
    ``seq`` Prop, ``.attr(name)`` for a ``record`` Prop, ``.getitem(i)`` for an
    un-hinted int key (``/ i``, which creates differently from ``.key(i)``). So
    ``at / 'a'`` prints ``at().key('a')`` and ``at / 'a' / 3`` prints
    ``at().key('a').getitem(3)``;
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
  (:func:`render_pred`: ``{'active': True}``, ``['name', 'fatima']``, ``'active'``).

Not round-trippable parts print inline, in the same chain: a callable predicate
(``at().filter(<lambda>).key('email')``), a ``TypeAdapter`` form, an elided Focus
value (``...``). The repr stays one readable line rather than switching to a
different notation.

**Never raises.** These functions feed ``__repr__``, which error messages call
(``KeyError(lens)``, assertion rewriting, debuggers). Every renderer falls back
to ``repr()`` of the piece it cannot render, and that ``repr`` failing to
``<unrepresentable TYPE>``; tested with objects whose ``__repr__`` raises.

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
import types
import typing
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, TypeAliasType

from pydantic import TypeAdapter

from triefocals import _paths, _steps
from triefocals._pretty import _PrettyPrinter
from triefocals._steps import Custom, FrozenPred, Prop, Step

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
        return f".{self.method}({', '.join(self.args)})"


def render_optic(optic: _Optic) -> str:
    """The full builder-chain repr of a ``Lens`` or ``Traversal`` (see the module
    docstring): :func:`render_root` followed by :func:`render_steps` of its steps.

    ``at()`` and ``at[T]`` (no steps) print as just the root. Installed as
    ``_Optic.__repr__``. Never raises.
    """
    try:
        steps = optic.steps
        head = render_root(optic.root)
        if optic.root is None and steps and isinstance(steps[0], Custom):
            # ``at().then(Lens.of(g, s))`` and ``Lens.of(g, s)`` are equal optics.
            return _lens_of(steps[0]) + render_steps(steps[1:])
        return head + render_steps(steps)
    except Exception:
        return f"<{type(optic).__name__} {_safe_repr(getattr(optic, 'steps', None))}>"


def render_focus(focus: Focus[Any, Any]) -> str:
    """The repr of a ``Focus``: ``at(<render_value(focus.obj)>)`` followed by
    :func:`render_steps` of ``focus.lens.steps``, e.g.
    ``at(Map({'a': Map({'b': (1, Map({'c': 2}))})})).path('a.b')``.

    The segments are exactly the ones the focus's lens prints (its root is not
    shown: the value stands in for it). Installed as ``Focus.__repr__``. Never
    raises.
    """
    try:
        return f"at({render_value(focus.obj)})" + render_steps(focus.lens.steps)
    except Exception:
        return f"<Focus {_safe_repr(getattr(focus, 'lens', None))}>"


def render_steps(steps: Sequence[Step]) -> str:
    """The segments of a chain, without a root: ``".key('a').each().path('b.c')"``.

    Consecutive ``Prop`` steps go through :func:`merge_props`, every other step
    through :func:`render_step`; the calls are concatenated (``str`` of each
    :class:`Call`). Empty ``steps`` -> ``''``. Shared by :func:`render_optic` and
    :func:`render_focus`. Never raises.
    """
    calls: list[Call] = []
    run: list[Prop] = []
    for step in steps:
        if isinstance(step, Prop):
            run.append(step)
            continue
        calls.extend(merge_props(run))
        run = []
        calls.append(render_step(step))
    calls.extend(merge_props(run))
    return "".join(_safe_str(c) for c in calls)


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
    if root is None:
        return "at()"
    return f"at[{render_form(root)}]"


def merge_props(props: Sequence[Prop]) -> tuple[Call, ...]:
    """Render a run of consecutive ``Prop`` steps as builder calls (V9 review, Q4).

    Greedy from the left:

    * if the next two or more Props have a :func:`path_string`, take the longest
      such prefix and emit ``.path('<string>')``;
    * else emit one call for the next Prop alone: ``.attr(name)`` for a
      ``record`` Prop, ``.index(i)`` for a ``seq`` Prop, ``.getitem(i)`` for an
      un-hinted int key (``/ i``), ``.key(k)`` otherwise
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
    calls: list[Call] = []
    i, n = 0, len(props)
    while i < n:
        for j in range(n, i + 1, -1):  # longest run of 2+ first
            s = path_string(props[i:j])
            if s is not None:
                calls.append(Call("path", (_safe_repr(s),)))
                i = j
                break
        else:
            calls.append(_lone_prop(props[i]))
            i += 1
    return tuple(calls)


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
    if not props:
        return None
    parts: list[str] = []
    for p in props:
        if p.record:
            return None
        if p.seq:
            if type(p.key) is not int:
                return None
            parts.append(f"[{p.key}]")
        elif isinstance(p.key, str) and p.key and not any(c in p.key for c in _NEEDS_ESCAPE):
            parts.append(f".{p.key}" if parts else p.key)
        else:
            return None
    candidate = "".join(parts)
    try:
        if _paths.parse(candidate) == tuple(props):
            return candidate
    except Exception:
        pass
    return None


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

    Interim: only ``Custom`` is implemented; ``Select``/``Check``/``Find`` take the
    unknown-kind form until V5/V6/V7 add their cases.
    """
    if isinstance(step, Prop):
        raise TypeError("render_step does not take a Prop: runs of Props go through merge_props")
    try:
        if isinstance(step, Custom):
            return Call("then", (_lens_of(step),))
    except Exception:
        pass
    # Interim (V9 scoped to keys/Focus): Select, Check and Find print here until
    # their verticals add their builder cases; their builders don't work yet anyway.
    return Call("then", (_safe_repr(step),))


def render_callable(f: Callable[..., object]) -> str:
    """A callable by name: ``<lambda>`` for a lambda, else ``f.__qualname__``
    (``is_active``, ``User.is_active``, ``outer.<locals>.inner``); ``repr(f)`` when
    there is no ``__qualname__`` (``functools.partial``, callable instances)."""
    try:
        if getattr(f, "__name__", None) == "<lambda>":
            return "<lambda>"
        qualname = getattr(f, "__qualname__", None)
        if isinstance(qualname, str):
            return qualname
    except Exception:
        pass
    return _safe_repr(f)


def render_form(form: object) -> str:
    """A type form as source text.

    A class by ``__qualname__`` (``int``, ``Inventory``); a parametrized generic as
    origin plus rendered args (``Map[str, int]``, ``tuple[int, ...]``); a union
    with ``|`` (``int | None``); ``None``/``NoneType`` as ``None``; a PEP 695 alias
    by its ``__name__``; a ``TypeAdapter`` as ``TypeAdapter(<its type>)``; anything
    else (``Literal``, ``Annotated``...) by ``repr`` with ``typing.`` dropped.
    """
    try:
        return _render_form(form)
    except Exception:
        return _safe_repr(form)


def render_pred(pred: FrozenPred) -> str:
    """A ``Select``/``Find`` predicate as the user wrote it.

    A callable -> :func:`render_callable`; a shorthand -> ``repr(_steps.thaw(pred))``,
    so a frozen ``Map`` prints as a ``dict`` and a ``FrozenList`` as a ``list``
    (``{'active': True}``, ``['name', 'fatima']``, ``('a', 'b')``, ``'active'``);
    ``freeze`` of that text gives back ``pred``.
    """
    if callable(pred):
        return render_callable(pred)
    try:
        return repr(_steps.thaw(pred))
    except Exception:  # thaw is filled in by V6; until then the frozen form prints
        return _safe_repr(pred)


# ---- helpers

_NEEDS_ESCAPE = ".[]\\"
"""Characters that a path string can't spell in a key without escaping or brackets."""


def _safe_repr(obj: object) -> str:
    """``repr(obj)``, or ``<unrepresentable TYPE>`` when that raises."""
    try:
        return repr(obj)
    except Exception:
        return f"<unrepresentable {type(obj).__name__}>"


def _safe_str(call: Call) -> str:
    """``str(call)``; never raises (``Call`` holds only strings, but be safe)."""
    try:
        return str(call)
    except Exception:
        return _safe_repr(call)


def _lone_prop(p: Prop) -> Call:
    """The call for one Prop alone: ``.attr(name)``, ``.index(i)``, ``.getitem(i)``
    (an un-hinted int item step, ``/ i``: it creates differently from ``.key(i)``)
    or ``.key(k)``."""
    unhinted_int = p.unhinted and isinstance(p.key, int)
    method = "attr" if p.record else "index" if p.seq else "getitem" if unhinted_int else "key"
    return Call(method, (_safe_repr(p.key),))


def _lens_of(step: Custom) -> str:
    """``Lens.of(<getter>, <setter>)``, plus ``, '<name>'`` when the step is named."""
    args = [render_callable(step.getter), render_callable(step.setter)]
    if step.name is not None:
        args.append(_safe_repr(step.name))
    return f"Lens.of({', '.join(args)})"


def _render_form(form: object) -> str:
    """:func:`render_form` without the fallback."""
    if form is None or form is type(None):
        return "None"
    if isinstance(form, TypeAliasType):
        return form.__name__
    if isinstance(form, TypeAdapter):
        return f"TypeAdapter({render_form(getattr(form, '_type', '?'))})"
    origin = typing.get_origin(form)
    if origin is typing.Union or isinstance(form, types.UnionType):
        return " | ".join(render_form(a) for a in typing.get_args(form))
    if isinstance(origin, type):
        args = typing.get_args(form)
        if args:
            return f"{render_form(origin)}[{', '.join(_render_arg(a) for a in args)}]"
        return render_form(origin)
    if isinstance(form, type):
        return form.__qualname__
    return repr(form).replace("typing.", "")


def _render_arg(arg: object) -> str:
    """One generic argument: a form, ``...``, or a ``[a, b]`` list (``Callable``)."""
    if arg is Ellipsis:
        return "..."
    if isinstance(arg, list):
        return f"[{', '.join(_render_arg(a) for a in arg)}]"
    return render_form(arg)
