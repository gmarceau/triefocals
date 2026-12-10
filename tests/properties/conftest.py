"""Hypothesis profiles for the property suite.

- ``default``: 100 examples, deterministic (``derandomize=True``) so ``task check``
  is reproducible.
- ``deep``: 5000 examples, fully random; run via ``task fuzz``.

The profile is chosen from the ``HYPOTHESIS_PROFILE`` env var (default ``default``).
"""

import os
from collections.abc import Iterator

import pytest
from hypothesis import settings

from triefocals import _engine

settings.register_profile("default", max_examples=100, deadline=None, derandomize=True)
settings.register_profile("deep", max_examples=5000, deadline=None)

settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))


def pytest_report_header() -> str:
    """Name the active profile in the banner (Hypothesis only does so under -v)."""
    name = settings.get_current_profile_name()
    return f"hypothesis profile {name!r}: max_examples={settings.get_profile(name).max_examples}"


@pytest.fixture(autouse=True, scope="module")
def allow_readonly_writes() -> Iterator[None]:
    """Writes through ``.attr`` and through ``.field`` functions that call something
    raise ``TypeError`` (``_engine.check_writable``, triefocals-4az.86.35). The
    strategies here build record steps from runtime names (``lens.attr(t)``,
    ``getattr`` in a ``.field`` function), which have no writable spelling, so the
    property suite patches the refusal out to keep testing the engine's writes
    through record steps. The refusal itself is tested in ``tests/test_readonly_steps.py``."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(_engine, "check_writable", lambda steps: None)
        yield
