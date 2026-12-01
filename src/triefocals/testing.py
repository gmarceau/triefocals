from triefocals import Lens

__all__ = ["check_laws"]


def check_laws[S, A](lens: Lens[S, A], s: S, a1: A, a2: A) -> None:
    assert lens.set(s, lens.get(s)) == s  # get-set
    assert lens.get(lens.set(s, a1)) == a1  # set-get
    assert lens.set(lens.set(s, a1), a2) == lens.set(s, a2)  # set-set
