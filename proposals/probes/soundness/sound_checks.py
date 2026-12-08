"""Checked and sound (no finding): what the audit probed that holds today.
Static-only (``uv run mypy --strict``; ``python`` just runs it). Each
``# type: ignore`` is an error mypy must report (warn_unused_ignores checks it)."""

from typing import Any, assert_type

from immutables import Map

from triefocals import Focus, Lens, at, get, merge, merge_with, pop, set_, unset, update

M = Map[str, int]
m: M = Map(a=1)
mb: Map[str, bool] = Map(a=True)


# Lens and Focus are invariant in both parameters (PEP 695 inference).
def widen_lens(x: Lens[M, int]) -> Lens[Map[str, object], object]:
    return x  # type: ignore[return-value]


def widen_focus_a(x: Focus[M, int]) -> Focus[M, object]:
    return x  # type: ignore[return-value]


# Map keys and values are exact: no widening through the self-type or context.
at[M].key(1)  # type: ignore[arg-type]
at(m) / 1  # type: ignore[operator]
narrowed: Focus[Map[str, bool], int] = at(mb) / "a"  # type: ignore[assignment]

# Map's covariant V: writing through a widened S returns the widened S (honest).
wide: Map[str, object] = m
assert_type((at(wide) / "a").set("x"), Map[str, object])

# Untyped writes are Any, untyped merges object (Q4); reads through raw paths Any.
assert_type(set_(m, "a", "x"), Any)
assert_type(update(m, "a", lambda v: v), Any)
assert_type(pop(m, "a"), tuple[Any, Any])
assert_type(get(m, "a"), Any)
assert_type(set_(m, at() / "a", "x"), Any)
assert_type(merge(m, Map(a="s")), Map[str, object])  # honest join
bad: M = merge(m, Map(a="s"))  # type: ignore[assignment]  # F3 closed: object fallback
bad2: M = merge_with(m, Map(a="s"), combine=lambda d, s: d)  # type: ignore[assignment]

# Through a lens, unset keeps S (only S2's shapes break it).
assert_type(unset(m, at[M] / "a"), M)

# A user-written Any in a type argument stays visible: Map[str, Any] (honest).
assert_type(set_(m, at[Map[str, Any]] / "a", "x"), Map[str, Any])

# The precise fixed-tuple spelling: .field types the position (set is sound).
t: tuple[int, str] = (1, "a")
assert_type(at(t).field(lambda p: p[1]), Focus[tuple[int, str], str])
at(t).field(lambda p: p[0]).set("x")  # type: ignore[arg-type]
