"""Law checks for user-built optics, for use in your own tests.

``check_laws`` (V4) checks the three lens laws on concrete values; V6 adds
``check_traversal_laws``.
"""

from triefocals._optics import Lens

__all__ = ["check_laws"]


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
    raise NotImplementedError
