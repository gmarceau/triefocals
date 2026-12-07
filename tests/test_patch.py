"""``import triefocals.patch``: the ``*_path`` methods on ``immutables.Map``.

Each scenario runs in a fresh interpreter so we can observe ``Map`` both before
and after the patch, independent of what the test process already imported.
"""

import subprocess
import sys
import textwrap


def _run(code: str) -> None:
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_methods_absent_without_import() -> None:
    _run(
        """
        import triefocals
        from immutables import Map

        for name in ("get_path", "has_path", "set_path", "update_path", "unset_path"):
            assert not hasattr(Map(), name), name
        """
    )


def test_methods_work_after_import() -> None:
    _run(
        """
        from immutables import Map

        m = Map(a=Map(b=1))  # created before the patch: still sees the methods
        import triefocals
        import triefocals.patch

        assert m.get_path("a.b") == 1
        assert m.get_path("a.zz", default=7) == 7
        assert m.get_path("a.zz", default=None) is None
        try:
            m.get_path("a.zz")
        except KeyError:
            pass
        else:
            raise AssertionError("expected KeyError")

        assert m.has_path("a.b") and not m.has_path("a.c")
        assert Map(a=None).has_path("a")

        assert m.set_path("a.c", 2) == Map(a=Map(b=1, c=2))
        assert m.set_path("a.b", 1) is m
        assert m.set_path("x[1]", 5) == Map(a=Map(b=1), x=(None, 5))
        assert m == Map(a=Map(b=1))  # never mutates

        assert m.update_path("a.b", lambda n: n + 1) == Map(a=Map(b=2))
        assert m.update_path("n", lambda n: n + 1, default=0) == Map(a=Map(b=1), n=1)
        assert m.update_path("a.b", lambda v, k: k) == Map(a=Map(b="b"))
        for bad, exc in ((lambda: m.update_path("n", lambda n: n), KeyError),
                         (lambda: m.update_path("a.b", 5), TypeError)):
            try:
                bad()
            except exc:
                pass
            else:
                raise AssertionError(f"expected {exc}")

        assert m.unset_path("a.b") == Map(a=Map())
        assert m.unset_path("a.zz") is m

        # same semantics as the free functions
        assert m.set_path("a.c", 2) == triefocals.set_(m, "a.c", 2)
        assert m.unset_path(["a", "b"]) == triefocals.unset(m, ["a", "b"])
        """
    )


def test_double_import_and_reload_are_fine() -> None:
    _run(
        """
        import importlib
        from immutables import Map
        import triefocals.patch
        import triefocals.patch
        importlib.reload(triefocals.patch)
        triefocals.patch._install()

        assert Map(a=1).set_path("b", 2) == Map(a=1, b=2)
        assert Map.__dict__["set_path"] is triefocals.patch.set_path
        """
    )


def test_existing_map_methods_untouched() -> None:
    _run(
        """
        from immutables import Map
        get, set_ = Map.get, Map.set
        import triefocals.patch

        assert Map.get is get and Map.set is set_
        assert Map(a=1).get("a") == 1
        """
    )
