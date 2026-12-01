"""The read and write engine every op runs through.

Two recursions over a flat ``tuple[Step, ...]``: :func:`collect` for reads and
:func:`over` for writes. Lenses, traversals, the free functions and the Map patch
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
  divergence from pydash, which silently no-ops there. The reason is typing: reads
  report a missing position and a ``None`` one the same way (``get`` -> ``None``,
  a free ``update`` with a typed optic receives ``A | None``), and the idiomatic
  typed spelling of "absent" is an ``X | None`` field. mypy can't tell the two
  apart, so writes must not either; otherwise the same ``X | None``-typed
  value would be created through in one case and silently dropped in the other.
  A step that can't create (``empty()`` returns ``MISSING``) -> ``KeyError``.
* When ``not ctx.create`` (unset), missing/``None`` intermediates are left alone and
  the input comes back unchanged.
"""

from collections.abc import Callable, Hashable, Iterator
from dataclasses import dataclass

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
    raise NotImplementedError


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
    raise NotImplementedError
