"""Shared helper for the soundness probes in this directory (not a probe itself).

Each probe file is clean under ``uv run mypy --strict <file>`` (the unsound
expression type-checks, and ``assert_type`` pins the type mypy claims) and, under
``uv run python <file>``, shows the value that disagrees with that type.

``hole(...)`` prints ``HOLE`` while the finding reproduces and ``CLOSED`` once an op
raises or returns a value of the claimed type; ``done()`` exits 1 if any hole is
closed, so a probe turns into a regression check after its fix (invert it then).
"""

from __future__ import annotations

import sys
from collections.abc import Callable

CLOSED: list[str] = []


def hole(
    name: str, f: Callable[[], object], claimed: str, agrees: Callable[[object], bool]
) -> None:
    """``f()`` returns a value statically typed ``claimed``; ``agrees(value)`` says
    whether the value really is one. HOLE when it is not."""
    try:
        got = f()
    except Exception as e:  # noqa: BLE001 - a probe reports, it never crashes
        print(f"CLOSED {name}: raises {type(e).__name__}: {e}")
        CLOSED.append(name)
        return
    if agrees(got):
        print(f"CLOSED {name}: {got!r} is a {claimed}")
        CLOSED.append(name)
    else:
        print(f"HOLE   {name}: {got!r}, typed {claimed}")


def done() -> None:
    print(
        f"{len(CLOSED)} closed (fix landed? invert this probe)"
        if CLOSED
        else "every hole reproduces"
    )
    sys.exit(1 if CLOSED else 0)
