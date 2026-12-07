"""Law checks for user-built optics, for use in your own tests.

``check_laws`` checks the three lens laws plus the derived restore
round-trip (which catches a setter that loses the rest of the source) on
concrete values. ``check_traversal_laws`` (the traversal laws) is planned with
traversals (V6) and raises ``NotImplementedError`` for now.
"""

import copy

from triefocals._optics import Lens, Traversal

__all__ = ["check_laws", "check_traversal_laws"]


def check_laws[S, A](lens: Lens[S, A], s: S, a: A, b: A) -> None:
    """Assert the lens laws for ``lens`` at source ``s`` with focus values ``a``, ``b``.

    * get-set: ``lens.set(s, lens.get(s)) == s``, and ``is s`` (identity
      short-circuit). Checked only when ``lens.has(s)``; a missing focus has no
      value to put back.
    * set-get: ``lens.get(lens.set(s, a)) == a`` (and the same for ``b``). A
      value that ``set(s, v)`` broke is reported, not leaked: when ``get`` on
      what ``set(s, v)`` returned raises (typically ``KeyError``: the set lost
      the focus, e.g. a ``Lens.of`` setter that returned an inner node, or
      ``TypeError`` after returning a non-container), that is an ``AssertionError``
      naming set-get with the lens's own exception as
      ``__cause__``.
    * set-set: ``lens.set(lens.set(s, a), b) == lens.set(s, b)``. The same holds
      for a write that raises during set-set (the doubled write through a broken
      setter), reported as an ``AssertionError`` naming set-set.
    * set-set (restore), when ``lens.has(s)``: after writing a foreign value
      ``v`` (``a``, then ``b``), putting the current focus back must rebuild the
      source exactly: ``lens.set(lens.set(s, v), lens.get(s)) == s``. This
      round-trip follows from set-set + get-set, and it catches what the others
      cannot: the identity short-circuit means get-set never calls a setter at
      all for ``set(s, get(s))``, and set-get / set-set only compare foci or two
      outputs of the same broken setter. It reports an ``AssertionError`` naming
      set-set (restore) when the setter drops the siblings of its focus, or
      writes the focus into a captured baseline instead of into ``s``.

    Raises ``AssertionError`` naming the failed law and the values involved; returns
    ``None`` when all hold. Also checks that ``s`` is not mutated (compared to a
    snapshot taken with ``==``-preserving ``copy.deepcopy``). Works for any lens:
    built-in steps, ``.field``, ``Lens.of`` (where it is the useful part: it catches
    a getter/setter pair that disagree), and, once they land (V5), ``.check`` lenses. Pick ``a`` and
    ``b`` distinct from each other and from the current focus, or set-get, set-set
    and the restore round-trip can pass vacuously.
    """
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
    """Assert the traversal laws for ``t`` at source ``s`` with focus values ``a``, ``b``.

    Planned (V6): ``NotImplementedError`` for now.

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
