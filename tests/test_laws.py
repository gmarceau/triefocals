from copy import replace
from dataclasses import dataclass

import pytest

from triefocals import Lens
from triefocals.testing import check_laws


@dataclass(frozen=True)
class Counted:
    v: int
    n: int = 0


v_lens = Lens[Counted, int](lambda c: c.v, lambda c, v: replace(c, v=v))


def test_lawful_lens_passes() -> None:
    check_laws(v_lens, Counted(1), 2, 3)


def test_get_set_violation_is_caught() -> None:
    bumps = Lens[Counted, int](lambda c: c.v, lambda c, v: replace(c, v=v, n=c.n + 1))
    with pytest.raises(AssertionError):
        check_laws(bumps, Counted(1), 2, 3)


def test_set_get_violation_is_caught() -> None:
    ignores = Lens[Counted, int](lambda c: c.v, lambda c, v: c)
    with pytest.raises(AssertionError):
        check_laws(ignores, Counted(1), 2, 3)


def test_set_set_violation_is_caught() -> None:
    bumps_on_change = Lens[Counted, int](
        lambda c: c.v,
        lambda c, v: c if v == c.v else replace(c, v=v, n=c.n + 1),
    )
    with pytest.raises(AssertionError):
        check_laws(bumps_on_change, Counted(1), 2, 3)
