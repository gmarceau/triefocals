"""Law checks for user-built optics, for use in your own tests.

``check_laws`` (V4) checks the three lens laws on concrete values;
``check_traversal_laws`` (V6) the traversal laws.
"""

import copy

from triefocals._optics import Lens, Traversal

__all__ = ["check_laws", "check_traversal_laws"]


def check_laws[S, A](lens: Lens[S, A], s: S, a: A, b: A) -> None:
    """Assert the lens laws for ``lens`` at source ``s`` with focus values ``a``, ``b``.

    * get-set: ``lens.set(s, lens.get(s)) == s``, and ``is s`` (identity
      short-circuit). Checked only when ``lens.has(s)``; a missing focus has no
      value to put back.
    * set-get: ``lens.get(lens.set(s, a)) == a`` (and the same for ``b``).
    * set-set: ``lens.set(lens.set(s, a), b) == lens.set(s, b)``.

    Raises ``AssertionError`` naming the failed law and the values involved; returns
    ``None`` when all hold. Also checks that ``s`` is not mutated (compared to a
    snapshot taken with ``==``-preserving ``copy.deepcopy``). Works for any lens:
    built-in steps, ``.field``, ``Lens.of`` (where it is the useful part: it catches
    a getter/setter pair that disagree), and ``.check`` lenses from V5. Pick ``a`` and
    ``b`` distinct from each other and from the current focus, or set-set and set-get
    can pass vacuously.
    """
    snapshot = copy.deepcopy(s)

    if lens.has(s):
        cur = lens.get(s)
        back = lens.set(s, cur)
        assert back == s, f"get-set law failed for {lens!r}: set(s, get(s)) = {back!r} != s = {s!r}"
        assert back is s, (
            f"get-set law failed for {lens!r}: set(s, get(s)) is equal to s but not s itself "
            "(no identity short-circuit)"
        )

    for v in (a, b):
        got = lens.get(lens.set(s, v))
        assert got == v, f"set-get law failed for {lens!r}: get(set(s, {v!r})) = {got!r}"

    twice = lens.set(lens.set(s, a), b)
    once = lens.set(s, b)
    assert twice == once, (
        f"set-set law failed for {lens!r}: set(set(s, {a!r}), {b!r}) = {twice!r} "
        f"!= set(s, {b!r}) = {once!r}"
    )

    assert s == snapshot, f"{lens!r} mutated its source: {s!r} != snapshot {snapshot!r}"


def check_traversal_laws[S, A](t: Traversal[S, A], s: S, a: A, b: A) -> None:
    """Assert the traversal laws for ``t`` at source ``s`` with focus values ``a``, ``b``.

    * identity (get-set): ``t.update(s, lambda v: v) is s``, and
      ``t.set(s, x) is s`` when every focus already ``is`` ``x`` (checked when all
      current foci are the same object). Only meaningful when ``t.has_all(s)``: an
      update with missing leaves raises ``KeyError`` without ``default=``, so that
      part is skipped otherwise.
    * set-get: every value of ``t.get(t.set(s, a))`` equals ``a`` (and the same for
      ``b``), and there is at least one when ``t.has(s)`` was True. Setting may add
      foci (missing leaves below the selection are created) but never loses one.
    * set-set: ``t.set(t.set(s, a), b) == t.set(s, b)``.
    * no mutation of ``s`` (``==`` against a ``copy.deepcopy`` snapshot).

    Raises ``AssertionError`` naming the failed law and the values; ``None`` when
    all hold. For ``.filter``/``.reject`` traversals, pick ``a`` and ``b`` that
    still satisfy the predicate: the selection is recomputed on every op, so a
    focus whose new value no longer matches drops out and set-get / set-set fail
    (that is how filter traversals behave, not a bug in ``t``). Pick ``a`` and ``b``
    distinct from each other and from the current foci, or the laws can pass
    vacuously.
    """
    raise NotImplementedError
