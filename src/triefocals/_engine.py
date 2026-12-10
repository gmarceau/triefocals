"""The read and write engine every op runs through.

Reads (:func:`collect`) and writes (:func:`over`) run over a flat ``tuple[Step, ...]``.
A read is an explicit stack of ``focus`` iterators; a write is an explicit spine walk
when every step has a single focus — a :class:`Prop` (every raw path and every
``.key``/``.index``/``.attr``/``.field`` chain) or a :class:`Custom` (``Lens.of``) —
and the recursive continuation engine otherwise. So path depth is bounded by memory, not the recursion limit.
Lenses, traversals, the pydash-style functions and the Map patch
are thin adapters that only choose a *policy*: a :class:`Ctx` plus a leaf
callback (what to do at each focus, including a missing one).

Write semantics, all ops:

* Never mutate; rebuild along the path (``_containers``).
* Identity short-circuit everywhere: when a leaf returns the old value, every
  step returns its input object, so ``set(s, get(s)) is s`` and untouched
  subtrees are shared.
* A missing or ``None`` intermediate on write, when ``ctx.create``: replaced by
  ``callit(ctx.customizer, None, key, parent)`` if that is non-``None`` (V8), else by
  the empty value of its declared type when the write has a form (``at[T]``, walked
  down the steps by :func:`declared_forms`; ``_forms.create``: typed creation,
  triefocals-4az.76), else by ``first_structural(rest).empty()`` (key token ->
  ``Map()``, index token -> ``()``; raw tokens pad it with ``None``, typed steps
  append at ``len`` only). Treating an existing ``None`` as missing is a deliberate
  divergence from pydash, which silently no-ops there. The reason is typing and
  consistency with reads: reads treat a missing intermediate and a ``None`` one
  the same way (``get`` -> ``KeyError`` or the default, ``has`` -> False), and the
  idiomatic typed spelling of "absent" is an ``X | None`` field. mypy can't tell
  the two apart, so writes must not either; otherwise the same ``X | None``-typed
  value would be created through in one case and silently dropped in the other.
  A step that can't create (``empty()`` returns ``MISSING``) gets ``MISSING`` and
  decides: ``Prop``/``Custom`` storing into it -> ``KeyError``; ``Select`` (V6) has
  zero foci there and the write leaves the input unchanged.
* When ``not ctx.create`` (unset, pop: a removal), missing/``None`` intermediates are
  left alone and the input comes back unchanged.
* A removal first asks :func:`_forms.check_removal` whether the container that would
  lose the entry may lose one (by its class or its declared form, before looking at
  the data: ``TypeError`` otherwise, even for an absent key). An absent container is
  judged only when its form is known (triefocals-4az.86.20). A fixed tuple slot or a
  record field whose declared type admits ``None`` gets ``None`` instead of losing
  the entry (triefocals-4az.86.30).
* A storing write (``ctx.create``) through a typed int item step (``.index(i)``,
  ``/ i``, ``.getitem(i)``) into a container declared as a fixed tuple raises
  ``TypeError`` before looking at the data (:func:`_forms.check_index_write`,
  triefocals-4az.86.18): its result would claim a type the written value was never
  checked against. Raw steps and ``.field`` subscripts stay allowed.
* Any write (storing or removing) through a ``readonly`` step (``.attr``, a ``.field``
  function that calls something or reads a dunder) raises ``TypeError`` before
  looking at the data (:func:`check_writable`, triefocals-4az.86.35).
"""

from collections.abc import Callable, Hashable, Iterator
from dataclasses import dataclass
from typing import cast

import functools

from triefocals import _containers, _forms
from triefocals._sentinel import DELETE, MISSING
from triefocals._steps import Custom, Prop, Step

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

    Iterative (an explicit stack of suspended ``focus`` iterators, no traversal
    recursion), so a deep path reads without a ``RecursionError``; yields same
    values in the same order as the recursive formulation it replaces.
    """
    if not steps:
        yield obj
        return
    n = len(steps)
    structural = _structural_below(steps)
    if obj is None and structural[0]:
        return  # None intermediate: nothing below it

    # stack[l] is the iterator of steps[l]'s foci; the children it yields are
    # expanded at level len(stack) after the (possible) push.
    stack: list[Iterator[object]] = [steps[0].focus(obj)]
    while stack:
        try:
            child = next(stack[-1])
        except StopIteration:
            stack.pop()
            continue
        level = len(stack)
        if level == n:
            yield child  # leaf: no frame needed, the parent's iterator stays on top
            continue
        if child is None and structural[level]:
            continue  # None intermediate: nothing below it
        stack.append(steps[level].focus(child))


def _structural_below(steps: tuple[Step, ...]) -> list[bool]:
    """``flags[l]`` == (``first_structural(steps[l:])`` is not ``None``), precomputed.

    One backward scan per :func:`collect` call, so the read loop can tell a ``None``
    intermediate (dead branch) from a ``None`` leaf (real value) in O(1) per level.
    """
    flags = [False] * len(steps)
    seen = False
    for i in range(len(steps) - 1, -1, -1):
        if not steps[i].transparent:
            seen = True
        flags[i] = seen
    return flags


def over(steps: tuple[Step, ...], obj: object, leaf: Leaf, ctx: Ctx, form: object = None) -> object:
    """Write: rebuild ``obj`` with ``leaf`` applied at every focus of ``steps``.

    ``form`` is the declared type of ``obj`` (``Lens.root``; ``None`` for no form):
    missing intermediates are created from it (module docstring).

    No steps -> ``leaf(obj, None, None)``. Otherwise :func:`over` dispatches:

    * All steps ``Prop`` or ``Custom`` (every raw path, every ``.key``/``.index``/
      ``.attr``/``.field``/``Lens.of`` lens step): :func:`_over_spine` walks down
      the existing containers, creating missing/``None`` intermediates per the
      module rules, applies ``leaf`` at the focus, then rebuilds upward the way
      each step's ``over`` would. Iterative: succeeds at any depth.
    * Otherwise (a ``Check`` or ``Select`` step on the path): :func:`_over` recurses
      through ``step.over(obj, k, ctx)`` with the continuation ``k(child, key)``
      described below. Behavior for the steps around it is identical to the
      fast path.

    In both engines ``k`` (or the up-walk) runs the rest of the path: when more
    steps follow and ``child`` is ``MISSING``/``None``, it creates it per the module
    rules (or, without ``ctx.create``, leaves it untouched); ``leaf`` receives
    ``(old, key, parent)``. If the rest holds only transparent steps the child is a
    leaf position, not an intermediate, and is passed through as ``MISSING``.

    Errors: ``KeyError`` when an intermediate must be created but can't;
    ``TypeError`` from ``_containers`` (write into ``str``/``bytes``, delete an
    unremovable field). Both engines fail at the same level first.
    """
    check_writable(steps)
    if not steps:
        return leaf(obj, None, None)
    forms = declared_forms(form, steps)
    if ctx.create:  # a storing write: refuse typed index steps into a fixed tuple (S1)
        for step, cform in zip(steps, (form, *forms)):
            _forms.check_index_write(step, cform)
    if all(type(s) is Prop or type(s) is Custom for s in steps):
        return _over_spine(cast("tuple[Prop | Custom, ...]", steps), obj, leaf, ctx, (form, *forms))
    return _over(steps, 0, obj, None, None, leaf, ctx, forms, form)


def check_writable(steps: tuple[Step, ...]) -> None:
    """Refuse any write (storing or removing) through a step marked ``readonly``
    (``.attr``, a ``.field`` function that calls something): ``TypeError`` with the
    step's own message, before looking at the data (triefocals-4az.86.35).

    The one seam for the refusal: every caller looks it up on this module, so the
    property tests, which build record steps from runtime names (``.attr(t)``,
    ``getattr`` in ``.field``), patch it out to exercise those writes."""
    for step in steps:
        if type(step) is Prop and step.readonly is not None:
            raise TypeError(step.readonly)


def _check_removal(steps: tuple[Step, ...], parent: object, key: Hashable | None, cforms: tuple[object, ...]) -> bool:
    """The removal rule (:func:`_forms.check_removal`) for the leaf of ``steps``:
    ``parent`` holds it at ``key`` (``MISSING``: an absent container). ``cforms[i]``
    is the declared type of the container ``steps[i]`` enters (the root's form first).
    The leaf's step is the last structural one; a ``Custom`` step keeps its own rule
    (``Custom.over``), and a leaf at the root (only transparent steps) has no container.
    ``True``: a present leaf gets ``None`` in place of ``DELETE`` (a fixed tuple slot
    or a record field that admits ``None``)."""
    j = next((i for i in range(len(steps) - 1, -1, -1) if not steps[i].transparent), None)
    if j is None or type(steps[j]) is not Prop:
        return False
    step = cast("Prop", steps[j])
    return _forms.check_removal(parent, step.key if key is None else key, step, cforms[j])


def _removed(write_none: bool, old: object, new: object) -> object:
    """The leaf's result ``new`` after the removal rule: ``DELETE`` of a present
    ``old`` becomes ``None`` when the slot takes ``None`` (``old`` itself when it is
    already ``None``, so the root comes back unchanged)."""
    return None if write_none and new is DELETE and old is not MISSING else new


def _over(
    steps: tuple[Step, ...],
    i: int,
    obj: object,
    key: Hashable | None,
    parent: object,
    leaf: Leaf,
    ctx: Ctx,
    forms: tuple[object, ...],
    root: object,
) -> object:
    """The recursive write engine: :func:`over` for step types with custom logic.

    ``i`` indexes the next step to run (no per-token slice of ``steps``); ``key``/
    ``parent`` are what the leaf will receive; ``forms`` is
    :func:`declared_forms` of the whole path, ``root`` the root's form.
    """
    if i == len(steps):
        if not ctx.create:
            write_none = _check_removal(steps, parent, key, (root, *forms))
            return _removed(write_none, obj, leaf(obj, key, parent))
        return leaf(obj, key, parent)
    step = steps[i]

    def k(child: object, ckey: Hashable) -> object:
        # A transparent step doesn't move the focus: the leaf still sees the
        # position's own key and parent.
        nkey, nparent = (key, parent) if step.transparent else (ckey, obj)
        if child is MISSING or child is None:
            nxt = first_structural(steps[i + 1 :])
            if nxt is not None:  # an intermediate, not a leaf position
                if not ctx.create:
                    _check_removal(steps, MISSING, None, (root, *forms))
                    return child  # unset: nothing below to remove
                created = _create(nxt, nkey, nparent, ctx, forms[i])
                new = _over(steps, i + 1, created, nkey, nparent, leaf, ctx, forms, root)
                return child if new is created else new
        return _over(steps, i + 1, child, nkey, nparent, leaf, ctx, forms, root)

    return step.over(obj, k, ctx)


def _over_spine(
    steps: tuple[Prop | Custom, ...], obj: object, leaf: Leaf, ctx: Ctx, cforms: tuple[object, ...]
) -> object:
    """The single-focus write over an all-:class:`Prop`/:class:`Custom` path, without recursion.

    Rebuilds what :func:`_over`'s ``step.over(obj, k, ctx)`` chain rebuilds, in one
    down-walk and one up-walk (pydash-parity, shallow and deep):

    * Down: each step looks up its child (``Prop``: ``_containers.lookup`` at the
      resolved key; ``Custom``: ``getter``, ``MISSING`` on ``KeyError``, key ``None``)
      and records a spine entry ``(step, container, key, v, entered)`` — the step,
      the container it writes into,
      the resolved key it writes at, the value it found, and the value the walk
      steps into (``v`` itself when present; the container built for a missing/
      ``None`` intermediate per the module rules; ``v`` when there are no steps
      after, i.e. a leaf position). Then ``leaf`` runs at the focus.
    * Up: each level acts on what the level below it returned, per
      :meth:`Prop.over` / :meth:`Custom.over`: the child itself -> keep
      ``container`` as is (identity short-circuit, untouched subtrees shared);
      ``DELETE`` -> remove the child (nothing to remove if it was ``MISSING``; a
      present ``Custom`` focus -> ``TypeError``); otherwise store the new child
      (``Custom``: ``setter``).

    Errors: ``KeyError`` when an intermediate must be created but can't;
    ``TypeError`` from ``_containers`` (write into ``str``/``bytes``, delete an
    unremovable field). The same error from the same level comes out first, as in
    the recursion.

    ``cforms`` is the root's form followed by :func:`declared_forms`: ``cforms[i]`` is
    the declared type of the container ``steps[i]`` enters, ``cforms[i + 1]`` of the
    child it focuses. A removal (``not ctx.create``) checks the leaf's container
    with :func:`_check_removal` before the leaf runs.
    """
    spine: list[tuple[Prop | Custom, object, Hashable | None, object, object]] = []
    parent = obj
    last = len(steps) - 1
    for i, step in enumerate(steps):
        key: Hashable | None
        if type(step) is Prop:
            v = _containers.lookup(parent, step.key)
            key = _containers.resolve_key(parent, step.key)
        else:
            step = cast("Custom", step)
            try:
                v = step.getter(parent)
            except KeyError:
                v = MISSING
            key = None
        child = v
        if (v is MISSING or v is None) and i < last:
            # An intermediate: create it per the module rules. (Without
            # ctx.create nothing below can be removed, so the whole write is a
            # no-op — the recursive engine reaches the same conclusion.)
            if not ctx.create:
                _check_removal(steps, MISSING, None, cforms)
                return obj
            child = _create(steps[i + 1], key, parent, ctx, cforms[i + 1])
        spine.append((step, parent, key, v, child))
        parent = child

    _step, leaf_parent, leaf_key, leaf_old, _entered = spine[-1]  # at the leaf, child is v
    write_none = not ctx.create and _check_removal(steps, leaf_parent, leaf_key, cforms)
    result = _removed(write_none, leaf_old, leaf(leaf_old, leaf_key, leaf_parent))
    for step, container, key, v, child in reversed(spine):
        if result is child and child is not v:
            result = v  # the container created for a missing/None came back unchanged
        if result is v or (result is DELETE and v is MISSING):
            result = container  # unchanged: hand this container up as is (identity short-circuit)
            continue
        if type(step) is Prop:
            if result is DELETE:
                result = _containers.delete(container, key)
            else:
                result = _containers.store(container, key, result, pad=step.raw)
        else:
            step = cast("Custom", step)
            if result is DELETE:
                raise TypeError(f"cannot unset a custom lens focus ({step._label()})")
            result = step.setter(container, result)
    return result


def _create(nxt: Step, key: Hashable | None, parent: object, ctx: Ctx, declared: object) -> object:
    """The container replacing a missing/``None`` intermediate at ``key`` in ``parent``.

    ``declared`` is its declared type (``None``: no form): ``_forms.create`` builds
    its empty value (``KeyError`` when it has none, ``TypeError`` when a raw token
    would create a container that disagrees with it); without a form,
    ``nxt.empty()``.

    V8 hooks ``ctx.customizer`` in here (tried first, falling back to ``empty()``).

    V6 (triefocals-4az.12.1) changes the ``empty() is MISSING`` case: instead of
    raising ``KeyError`` here, return ``MISSING`` and let the next step's ``over``
    decide. ``Select.over(MISSING)`` has zero foci (a write through a missing
    collection is a no-op); ``Prop``/``Custom`` raise ``KeyError`` when they would
    store into ``MISSING``, as now.
    """
    created = _forms.create(declared, nxt, key)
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


def declared_forms(form: object, steps: tuple[Step, ...]) -> tuple[object, ...]:
    """The declared type of the focus after each step, walking ``form`` (the declared
    type of the root, ``Lens.root``) down ``steps`` with ``_forms.child``.

    ``forms[i]`` is the declared type of the child ``steps[i]`` focuses, i.e. of the
    level :func:`over` creates when it is missing before ``steps[i + 1]``. ``None``
    entries mean "no form" (``at()``, below ``Any``/a TypeVar/``Lens.of``). The walk
    is the only place the form meets the steps; it is cached per ``(form, steps)``.
    """
    if form is None:
        return (None,) * len(steps)
    try:
        return _declared_forms(form, steps)
    except TypeError:  # an unhashable form or step payload: walk uncached
        return _declared_forms.__wrapped__(form, steps)


@functools.lru_cache(maxsize=1024)
def _declared_forms(form: object, steps: tuple[Step, ...]) -> tuple[object, ...]:
    out: list[object] = []
    for step in steps:
        form = _forms.child(form, step)
        out.append(form)
    return tuple(out)
