"""S8: ``omit_by``'s last overload ``omit_by[S](obj: S, predicate: Callable[..., object])
-> S`` is the F3 pattern: when the typed overloads reject a lambda (here
``v.nope`` on an ``int``), mypy falls back to it, the lambda's parameters become
``Any`` and the error disappears, with or without an assignment context. It is
also the overload that returns ``S`` for a ``TypedDict`` (S2). Static error hidden;
the runtime raises ``AttributeError`` (no wrong value, so not a value hole).
"""

from typing import assert_type

from immutables import Map

from triefocals import omit_by

M = Map[str, int]
m: M = Map(a=1)


def typing_only() -> None:
    """Never called: mypy checks it."""
    assert_type(omit_by(m, lambda v: v.nope), M)  # mypy accepts: v is Any here
    x: M = omit_by(m, lambda v: v.nope)  # with an assignment context too
    del x


try:
    omit_by(m, lambda v: v.nope)
except AttributeError as e:
    print(
        "HOLE   omit_by(m, lambda v: v.nope) type-checks; runtime:", type(e).__name__, e
    )
