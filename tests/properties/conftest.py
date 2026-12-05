"""Hypothesis profiles for the property suite.

- ``default``: 100 examples, deterministic (``derandomize=True``) so ``task check``
  is reproducible.
- ``deep``: 5000 examples, fully random; run via ``task fuzz``.

The profile is chosen from the ``HYPOTHESIS_PROFILE`` env var (default ``default``).
"""

import os

from hypothesis import settings

settings.register_profile("default", max_examples=100, deadline=None, derandomize=True)
settings.register_profile("deep", max_examples=5000, deadline=None)

settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "default"))


def pytest_report_header() -> str:
    """Name the active profile in the banner (Hypothesis only does so under -v)."""
    name = settings.get_current_profile_name()
    return f"hypothesis profile {name!r}: max_examples={settings.get_profile(name).max_examples}"
