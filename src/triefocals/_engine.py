"""The read and write engine every op runs through.

Two recursions over a flat ``tuple[Step, ...]``: :func:`collect` for reads and
:func:`over` for writes. Lenses, traversals, the pydash-style functions and the Map patch
are thin adapters that only choose a *policy*: a :class:`Ctx` plus a leaf
callback (what to do at each focus, including a missing one).

Write semantics, all ops:

* Never mutate; rebuild along the path (``_containers``).
* Identity short-circuit everywhere: when a leaf returns the old value, every
  step returns its input object, so ``set(s, get(s)) is s`` and untouched
  subtrees are shared.
* A missing or ``None`` intermediate on write, when ``ctx.create``: replaced by
  ``callit(ctx.customizer, None, key, parent)`` if that is non-``None`` (V8), else by
  ``first_structural(rest).empty()`` (key token -> ``Map()``, index token -> ``()``
  padded with ``None``). Treating an existing ``None`` as missing is a deliberate
  divergence from pydash, which silently no-ops there. The reason is typing and
  consistency with reads: reads treat a missing intermediate and a ``None`` one
  the same way (``get`` -> ``KeyError`` or the default, ``has`` -> False), and the
  idiomatic typed spelling of "absent" is an ``X | None`` field. mypy can't tell
  the two apart, so writes must not either; otherwise the same ``X | None``-typed
  value would be created through in one case and silently dropped in the other.
  A step that can't create (``empty()`` returns ``MISSING``) gets ``MISSING`` and
  decides: ``Prop``/``Custom`` storing into it -> ``KeyError``; ``Select`` (V6) has
  zero foci there and the write leaves the input unchanged.
* When ``not ctx.create`` (unset), missing/``None`` intermediates are left alone and
  the input comes back unchanged.
"""

from collections.abc import Callable, Hashable, Iterator
from dataclasses import dataclass

from triefocals._sentinel import MISSING
from triefocals._steps import Step

type Customizer = Callable[..., object]
"""pydash customizer, called by arity via ``callit``: ``customizer(value, key, obj)``."""

type Leaf = Callable[[object, Hashable | None, object], object]
"""Write-engine leaf: ``leaf(old, key, parent) -> new``.

``old`` is the current value at the focus or ``MISSING``; ``key`` is the key that
addresses it in ``parent`` (``None`` at the root or under a ``Custom`` step);
``parent`` is the container holding it (``None`` at the root). Returns the new value,
``old`` itself for "unchanged", or ``DELETE`` to remove the focus (``unset``).
"""


@dataclass(frozen=True, slots=True)
class Ctx:
    """Write policy, passed down unchanged through every step."""

    create: bool = True
    """Create missing/``None`` intermediates (set/update). False for unset."""

    customizer: Customizer | None = None
    """Builds missing/``None`` intermediates before falling back to ``empty()``
    (pydash ``allow_override=False``: never called for present intermediates). Added
    to the public API by V8 (set_with/update_with); always ``None`` in V1."""

    validate_old: bool = False
    """``Check`` steps (V5) validate the old value on the way down: True for update
    (the updater relies on the type), False for set (so set can overwrite bad data)."""


def collect(steps: tuple[Step, ...], obj: object) -> Iterator[object]:
    """Read: yield every focus of ``steps`` in ``obj``, in order.

    No steps -> ``obj`` itself. A missing key or a missing/``None`` intermediate
    yields nothing for that branch (pydash ``get`` semantics). A ``None`` *leaf* is a
    real value and is yielded. Never yields ``MISSING``.
    """
    if not steps:
        yield obj
        return
    if obj is None and first_structural(steps) is not None:
        return  # None intermediate: nothing below it
    rest = steps[1:]
    for child in steps[0].focus(obj):
        yield from collect(rest, child)


def over(steps: tuple[Step, ...], obj: object, leaf: Leaf, ctx: Ctx) -> object:
    """Write: rebuild ``obj`` with ``leaf`` applied at every focus of ``steps``.

    No steps -> ``leaf(obj, None, None)``. Otherwise ``steps[0].over(obj, k, ctx)``
    with a continuation ``k(child, key)`` that, when more steps follow and ``child``
    is ``MISSING``/``None``, creates it per the module rules (or, without
    ``ctx.create``, returns it untouched), then recurses on the rest with ``leaf``
    receiving ``(old, key, parent)``. If the rest holds only transparent steps the
    child is a leaf position, not an intermediate, and is passed through as ``MISSING``.

    Errors: ``KeyError`` when an intermediate must be created but can't;
    ``TypeError`` from ``_containers`` (write into ``str``/``bytes``, delete an
    unremovable field).
    """
    return _over(steps, obj, None, None, leaf, ctx)


def _over(
    steps: tuple[Step, ...], obj: object, key: Hashable | None, parent: object, leaf: Leaf, ctx: Ctx
) -> object:
    """:func:`over` carrying the ``key``/``parent`` the leaf will receive."""
    if not steps:
        return leaf(obj, key, parent)
    step, rest = steps[0], steps[1:]

    def k(child: object, ckey: Hashable) -> object:
        # A transparent step doesn't move the focus: the leaf still sees the
        # position's own key and parent.
        nkey, nparent = (key, parent) if step.transparent else (ckey, obj)
        if child is MISSING or child is None:
            nxt = first_structural(rest)
            if nxt is not None:  # an intermediate, not a leaf position
                if not ctx.create:
                    return child  # unset: nothing below to remove
                created = _create(nxt, nkey, nparent, ctx)
                new = _over(rest, created, nkey, nparent, leaf, ctx)
                return child if new is created else new
        return _over(rest, child, nkey, nparent, leaf, ctx)

    return step.over(obj, k, ctx)


def _create(nxt: Step, key: Hashable | None, parent: object, ctx: Ctx) -> object:
    """The container replacing a missing/``None`` intermediate at ``key`` in ``parent``.

    V8 hooks ``ctx.customizer`` in here (tried first, falling back to ``empty()``).

    V6 (triefocals-4az.12.1) changes the ``empty() is MISSING`` case: instead of
    raising ``KeyError`` here, return ``MISSING`` and let the next step's ``over``
    decide. ``Select.over(MISSING)`` has zero foci (a write through a missing
    collection is a no-op); ``Prop``/``Custom`` raise ``KeyError`` when they would
    store into ``MISSING``, as now.
    """
    created = nxt.empty()
    if created is MISSING:
        raise KeyError(key)
    return created


def probe(steps: tuple[Step, ...], obj: object) -> Iterator[bool]:
    """Existence check for ``has``/``has_all`` (V6): one bool per focus *slot*.

    Like :func:`collect`, but every place where a focus could have been and isn't
    yields ``False`` instead of nothing: a missing key or ``None`` intermediate
    anywhere on the path (before a ``Select`` included) yields one ``False`` for
    that branch, and a ``Check`` whose value fails validation (any ``ValueError``,
    as pydash ``has`` catches) yields ``False`` instead of raising. A present focus
    yields ``True``. An empty collection under a ``Select`` yields nothing.

    So ``has = any(probe(...))`` and ``has_all = all(probe(...))``: an empty
    collection is vacuously all-present, a missing collection is one missing focus.
    """
    raise NotImplementedError


def first_structural(steps: tuple[Step, ...]) -> Step | None:
    """The first non-transparent step, i.e. the one that decides what container
    a missing intermediate becomes; ``None`` if every step is transparent.

    ``over`` calls this on the steps *after* a missing/``None`` child, and creates
    that child as ``first_structural(rest).empty()``. The step right after the child
    usually decides (``Prop('b')`` -> ``Map()``, ``Prop(0, seq=True)`` -> ``()``), but
    a transparent step such as ``Check`` doesn't move the focus and has no container
    of its own, so it's skipped. For example, in ``path('a').check(T).path('[0]')``
    a missing ``a`` becomes ``()``, chosen by the ``[0]`` after the check.

    ``None`` means no structural step follows, so the child is a leaf position
    and not an intermediate: ``over`` passes it to the leaf as ``MISSING`` instead of
    creating it.
    """
    return next((s for s in steps if not s.transparent), None)
