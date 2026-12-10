"""Checks for the lenses you write, to call from your own tests.

A lens built with `Lens.of` is only as good as its getter and its setter.
[`check_laws`][triefocals.testing.check_laws] asserts, on sample values, the laws that
the two must obey.
"""

import copy

from triefocals._optics import Lens, Traversal

__all__ = ["check_laws", "check_traversal_laws"]


def check_laws[S, A](lens: Lens[S, A], s: S, a: A, b: A) -> None:
    """Assert the lens laws for a lens, on sample values.

    The laws say that a lens reads back what it wrote and touches nothing else:

    - **get-set**: writing the focus that is already there changes nothing.
      `lens.set(s, lens.get(s))` is `s` itself.
    - **set-get**: you read back what you wrote. `lens.get(lens.set(s, a))` equals `a`.
    - **set-set**: the second write wins. `lens.set(lens.set(s, a), b)` equals
      `lens.set(s, b)`.
    - **restore**: after writing `a` or `b`, writing the first focus back rebuilds `s`.
      This one catches a setter that drops the rest of the value.

    It also checks that `s` was not changed in place. A getter or a setter that raises
    is reported as a failed law, with the exception as its cause. When the focus is
    missing from `s`, the laws that need a current focus, get-set and restore, are
    skipped.

    The lenses that the steps build obey these laws. The check earns its keep on a lens
    from [`Lens.of`][triefocals.Lens.of], where it catches a getter and a setter that
    disagree.

    Guide: [The lens laws:
    `check_laws`](guide/08-custom-lenses.md#the-lens-laws-check_laws).

    Args:
        lens: The lens to check.
        s: A sample value for the lens to read and write.
        a: A value to write at the focus.
        b: Another one. Pick `a` and `b` different from each other and from the focus
            that `s` holds, or a law can pass without testing anything.

    Raises:
        AssertionError: A law does not hold. The message names the law and the values.

    Example:
        ```python
        from dataclasses import dataclass, replace

        import pytest

        from triefocals import Lens
        from triefocals.testing import check_laws


        @dataclass(frozen=True)
        class User:
            name: str
            age: int


        age = Lens[User, int].of(lambda u: u.age, lambda u, n: replace(u, age=n))
        check_laws(age, User("nadia", 40), 41, 42)

        forgetful = Lens[User, int].of(lambda u: u.age, lambda u, n: u)  # stores nothing
        with pytest.raises(AssertionError):
            check_laws(forgetful, User("nadia", 40), 41, 42)
        ```
    """
    # Details. get-set also asserts `is s` (the identity short-circuit); it is checked
    # only when lens.has(s). In set-get, a value that set(s, v) broke is reported, not
    # leaked: when get on what set(s, v) returned raises (typically KeyError: the set
    # lost the focus, e.g. a Lens.of setter that returned an inner node, or TypeError
    # after returning a non-container), that is an AssertionError naming set-get with
    # the lens's own exception as __cause__. The same holds for a write that raises
    # during set-set.
    # The restore round-trip, lens.set(lens.set(s, v), lens.get(s)) == s, follows from
    # set-set + get-set, and it catches what the others cannot: the identity
    # short-circuit means get-set never calls a setter at all for set(s, get(s)), and
    # set-get / set-set only compare foci or two outputs of the same broken setter. It
    # reports an AssertionError naming set-set (restore) when the setter drops the
    # siblings of its focus, or writes the focus into a captured baseline instead of
    # into s. The no-mutation check compares s to a copy.deepcopy snapshot. Works for
    # any lens, and, once they land (V5), .check lenses.
    snapshot = copy.deepcopy(s)

    has = lens.has(s)
    if has:
        cur = lens.get(s)
        back = lens.set(s, cur)
        assert back == s, f"get-set law failed for {lens!r}: set(s, get(s)) = {back!r} != s = {s!r}"
        assert back is s, (
            f"get-set law failed for {lens!r}: set(s, get(s)) is equal to s but not s itself "
            "(no identity short-circuit)"
        )

    for v in (a, b):
        try:
            after = lens.set(s, v)
        except Exception as e:
            raise AssertionError(
                f"set-get law failed for {lens!r}: set(s, {v!r}) raised "
                f"{type(e).__qualname__}: {e}"
            ) from e
        try:
            got = lens.get(after)
        except Exception as e:
            # A broken setter can return a source with no focus (its getter raises,
            # usually KeyError) or none at all (TypeError after a non-container).
            # Report it as set-get with the cause attached; never leak it.
            raise AssertionError(
                f"set-get law failed for {lens!r}: focus missing after set(s, {v!r}): "
                f"get raised {type(e).__qualname__}: {e} (set returned {after!r})"
            ) from e
        assert got == v, f"set-get law failed for {lens!r}: get(set(s, {v!r})) = {got!r}"

    try:
        inner = lens.set(s, a)
        twice = lens.set(inner, b)
        once = lens.set(s, b)
    except Exception as e:
        raise AssertionError(
            f"set-set law failed for {lens!r}: set(set(s, {a!r}), {b!r}) raised "
            f"{type(e).__qualname__}: {e}"
        ) from e
    assert twice == once, (
        f"set-set law failed for {lens!r}: set(set(s, {a!r}), {b!r}) = {twice!r} "
        f"!= set(s, {b!r}) = {once!r}"
    )

    assert s == snapshot, f"{lens!r} mutated its source: {s!r} != snapshot {snapshot!r}"

    if has:
        # Restore round-trip, last: after these checks s is the snapshot, so it
        # was not mutated and ``cur`` is still its focus. A write that raises
        # here is reported like the set-set writes, never leaked.
        for v, after in ((a, inner), (b, once)):
            try:
                restored = lens.set(after, cur)
            except Exception as e:
                raise AssertionError(
                    f"set-set (restore) law failed for {lens!r}: set(set(s, {v!r}), "
                    f"get(s) = {cur!r}) raised {type(e).__qualname__}: {e}"
                ) from e
            assert restored == s, (
                f"set-set (restore) law failed for {lens!r}: set(set(s, {v!r}), "
                f"get(s) = {cur!r}) = {restored!r} != s = {s!r}"
            )


def check_traversal_laws[S, A](t: Traversal[S, A], s: S, a: A, b: A) -> None:
    """Assert the laws for a lens that focuses many spots. Planned.

    This function raises `NotImplementedError` for now. See
    [Planned](reference.md#planned).

    Args:
        t: The traversal to check.
        s: A sample value.
        a: A value to write at every focus.
        b: Another one.

    Raises:
        NotImplementedError: Always, for now.
    """
    # Spec (V6). Assert the traversal laws for t at source s with focus values a, b.
    #
    # * identity (get-set): t.update(s, lambda v: v) is s, and t.set(s, x) is s when
    #   every focus already is x (checked when all current foci are the same object).
    #   Only meaningful when t.has_all(s): an update with missing leaves raises
    #   KeyError without default=, so that part is skipped otherwise.
    # * set-get: every value of t.get(t.set(s, a)) equals a (and the same for b), and
    #   there is at least one when t.has(s) was True. Setting may add foci (missing
    #   leaves below the selection are created) but never loses one.
    # * set-set: t.set(t.set(s, a), b) == t.set(s, b).
    # * no mutation of s (== against a copy.deepcopy snapshot).
    #
    # Raises AssertionError naming the failed law and the values; None when all hold.
    # For .filter/.reject traversals, pick a and b that still satisfy the predicate:
    # the selection is recomputed on every op, so a focus whose new value no longer
    # matches drops out and set-get / set-set fail (that is how filter traversals
    # behave, not a bug in t). Pick a and b distinct from each other and from the
    # current foci, or the laws can pass vacuously.
    raise NotImplementedError
