"""Steps: the atoms an optic (and a parsed raw path) is made of.

A path is a flat ``tuple[Step, ...]``. Every step kind implements the small
:class:`Step` protocol, so the engine never matches on step type. Steps are
private (frozen, slotted dataclasses; structural equality; hashable when their
payload is). Users only see them through ``Lens.steps`` (V4).

V1 adds the protocol and :class:`Prop`. Later verticals add, in this module:
``Select`` (V6: each/filter/reject), ``Find`` (V7), ``Check`` (V5) and ``Custom``
(V4: ``Lens.of``).
"""

from collections.abc import Callable, Hashable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, ClassVar, Protocol

from triefocals import _containers
from triefocals._sentinel import DELETE, MISSING

if TYPE_CHECKING:
    from triefocals._engine import Ctx

type Kont = Callable[[object, Hashable], object]
"""Continuation a step's ``over`` calls once per focus: ``k(child, key) -> new``.

``child`` is the current value at the focus, or ``MISSING``; ``key`` is the key
that addresses it in the parent (for ``Prop``, the key that actually hit, see
``_containers.resolve_key``). It returns the new child, the *same object* to mean
"unchanged", or ``DELETE`` to remove the focus.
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
        """Write: call ``k(child, key)`` for each focus and rebuild ``obj``.

        ``obj`` may be ``MISSING`` (a parent that couldn't be created); a step that
        has to write into it raises ``KeyError``. When ``k`` returns the child itself
        the step must return ``obj`` itself (identity short-circuit: structural
        sharing, cheap get-set). When ``k`` returns ``DELETE`` the focus is dropped
        via :meth:`remove`-style logic; a missing focus with ``DELETE`` leaves ``obj``
        unchanged.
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

    transparent: ClassVar[bool] = False

    def focus(self, obj: object) -> Iterator[object]:
        """Yield ``_containers.lookup(obj, key)`` unless it is ``MISSING``."""
        v = _containers.lookup(obj, self.key)
        if v is not MISSING:
            yield v

    def over(self, obj: object, k: Kont, ctx: "Ctx") -> object:
        """``v = lookup(obj, key)``; ``rk = resolve_key(obj, key)``; ``new = k(v, rk)``.

        ``new is v`` -> ``obj``; ``new is DELETE`` -> ``delete(obj, rk)`` (``obj`` if
        ``v`` is ``MISSING``); otherwise ``store(obj, rk, new)``. ``obj`` ``MISSING``
        and a value to store -> ``KeyError`` (parent could not be created).
        """
        v = _containers.lookup(obj, self.key)
        rk = _containers.resolve_key(obj, self.key)
        new = k(v, rk)
        if new is v:
            return obj
        if new is DELETE:
            return obj if v is MISSING else _containers.delete(obj, rk)
        return _containers.store(obj, rk, new)

    def remove(self, parent: object) -> object:
        """``_containers.delete(parent, resolve_key(parent, key))``; missing key ->
        ``parent`` unchanged."""
        return _containers.delete(parent, _containers.resolve_key(parent, self.key))

    def empty(self) -> object:
        """``_containers.empty(seq)``: ``()`` if ``seq`` else ``immutables.Map()``."""
        return _containers.empty(self.seq)
