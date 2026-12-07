"""A working model of the proposed ``pop`` (proposal: pop.md).

Not library code. Three spellings, one engine walk each:

* ``L(lens).pop(s[, default])``   models the method ``Lens.pop(s[, default])``
* ``T(trav).pop(s)``              models the method ``Traversal.pop(s)``
* ``F(focus).pop([default])``     models the method ``Focus.pop([default])``
* ``pop(obj, path[, default])``   models the free function ``tf.pop``

``L``/``T``/``F`` are one-field wrappers so that ``pop`` is a real method: ``S`` and
``A`` are fixed by the receiver, exactly as they would be on ``Lens``/``Focus``. That
matters (pop.md, "Typing"): with a default, a method can return ``tuple[A | D, S]``,
but a generic free function must return ``tuple[A, S] | tuple[D, S]``, or unpacking
its result fails to type-check.

One walk: ``over`` with ``Ctx(create=False)`` (unset's policy) and a leaf that
records the old value and returns ``DELETE``. ``validate_old=True`` so a ``.check``
on the path validates what is returned, as ``get`` does.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Hashable
from typing import Any, cast, overload

from triefocals import Lens, PathLike
from triefocals._engine import Ctx, over
from triefocals._optics import Traversal, _UNSET_EMPTY
from triefocals._paths import parse
from triefocals._sentinel import DELETE, MISSING, NO_DEFAULT
from triefocals._steps import Step

from focus_model import Focus

_POP = Ctx(create=False, validate_old=True)


def _pop_steps(steps: tuple[Step, ...], s: object, default: object, where: object) -> tuple[Any, Any]:
    if not steps:
        raise TypeError(_UNSET_EMPTY)  # the root is not stored anywhere: as unset
    seen: list[object] = []

    def leaf(old: object, key: Hashable | None, parent: object) -> object:
        if old is not MISSING:
            seen.append(old)
        return DELETE

    new = over(steps, s, leaf, _POP)
    if not seen:
        if default is NO_DEFAULT:
            raise KeyError(where)
        return default, s  # missing: the root itself, untouched (as unset)
    return seen[0], (s if new is DELETE else new)


# ---- Lens.pop, Traversal.pop, Focus.pop (as methods)


@dataclasses.dataclass(frozen=True, slots=True)
class L[S, A]:
    lens: Lens[S, A]

    @overload
    def pop(self, s: S) -> tuple[A, S]: ...
    @overload
    def pop[D](self, s: S, default: D) -> tuple[A | D, S]: ...
    def pop(self, s: S, default: object = NO_DEFAULT) -> tuple[Any, S]:
        return _pop_steps(self.lens.steps, s, default, self.lens)


@dataclasses.dataclass(frozen=True, slots=True)
class T[S, A]:
    """Every focus, in get order; nothing is missing, so no default."""

    trav: Traversal[S, A]

    def pop(self, s: S) -> tuple[list[A], S]:
        return self.trav.get(s), self.trav.unset(s)  # model only; one walk in src


@dataclasses.dataclass(frozen=True, slots=True)
class F[S, A]:
    focus: Focus[S, A]

    @overload
    def pop(self) -> tuple[A, S]: ...
    @overload
    def pop[D](self, default: D) -> tuple[A | D, S]: ...
    def pop(self, default: object = NO_DEFAULT) -> tuple[Any, S]:
        return L(self.focus.lens).pop(self.focus.obj, default)


# ---- tf.pop: same overload shape as tf.get


@overload
def pop[S, A](obj: S, path: Lens[S, A]) -> tuple[A, S]: ...
@overload
def pop[S, A, D](obj: S, path: Lens[S, A], default: D) -> tuple[A, S] | tuple[D, S]: ...
@overload
def pop[S, A](obj: S, path: Traversal[S, A]) -> tuple[list[A], S]: ...
@overload
def pop[S](obj: S, path: PathLike, default: Any = ...) -> tuple[Any, S]: ...
def pop(obj: object, path: object, default: object = NO_DEFAULT) -> tuple[Any, Any]:
    if isinstance(path, Traversal):
        return T(path).pop(obj)
    if isinstance(path, Lens):
        return L(path).pop(obj, default)
    return _pop_steps(parse(cast("PathLike", path)), obj, default, path)
