"""_typedict.install on immutables.Map.

Each scenario runs in a fresh interpreter so nothing installed on ``Map`` leaks
into the test process (or into other tests).
"""

import subprocess
import sys
import textwrap

from triefocals import _typedict


def _run(code: str) -> None:
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(code)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_install_visible_on_existing_instances() -> None:
    _run(
        """
        from immutables import Map
        from triefocals import _typedict

        m = Map(a=1)
        assert not hasattr(m, "probe")

        def probe(self, k):
            return self[k] * 10

        _typedict.install(Map, "probe", probe)
        assert m.probe("a") == 10
        assert Map(a=2).probe("a") == 20
        assert _typedict.is_ours(Map.__dict__["probe"])
        """
    )


def test_reinstall_is_noop_and_replace_ours() -> None:
    _run(
        """
        from immutables import Map
        from triefocals import _typedict

        def probe(self):
            return 1

        _typedict.install(Map, "probe", probe)
        _typedict.install(Map, "probe", probe)
        assert Map.__dict__["probe"] is probe

        def probe2(self):
            return 2

        _typedict.install(Map, "probe", probe2)
        assert Map().probe() == 2
        """
    )


def test_classmethod_and_staticmethod() -> None:
    _run(
        """
        from immutables import Map
        from triefocals import _typedict

        def make(cls):
            return cls(a=1)

        _typedict.install(Map, "make", classmethod(make))
        assert Map.make() == Map(a=1)
        assert _typedict.is_ours(Map.__dict__["make"])
        _typedict.install(Map, "make", classmethod(make))  # ours: replace freely

        _typedict.install(Map, "seven", staticmethod(lambda: 7))
        assert Map().seven() == 7
        """
    )


def test_refuses_to_clobber() -> None:
    _run(
        """
        from immutables import Map
        from triefocals import _typedict

        original_get = Map.__dict__["get"]
        assert "__init_subclass__" not in Map.__dict__  # inherited from object
        before = dict(Map.__dict__)
        for name in ("get", "__init_subclass__"):
            try:
                _typedict.install(Map, name, lambda self: None)
            except RuntimeError:
                pass
            else:
                raise AssertionError(f"clobbered Map.{name}")
        assert dict(Map.__dict__) == before
        assert Map.__dict__["get"] is original_get
        assert Map(a=1).get("a") == 1
        """
    )


def test_is_ours() -> None:
    def f(cls: type) -> None: ...

    assert not _typedict.is_ours(f)
    assert not _typedict.is_ours(classmethod(f))
    setattr(f, _typedict.MARKER, True)
    assert _typedict.is_ours(f)
    assert _typedict.is_ours(classmethod(f))
    assert _typedict.is_ours(staticmethod(f))  # marker read through __func__
