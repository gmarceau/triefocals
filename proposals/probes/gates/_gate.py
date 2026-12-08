"""Shared helper for the close-gate programs in this directory (not a gate itself)."""

from __future__ import annotations

import sys
from collections.abc import Callable

FAILED: list[str] = []


def expect(name: str, f: Callable[[], object], want: object, msg: str = "") -> None:
    """PASS iff f() == want, or f() raises exactly the exception class ``want``
    (and, when ``msg`` is given, every '|'-separated part of it is in the message)."""
    try:
        got: object = f()
        text = ""
    except Exception as e:  # noqa: BLE001 - a gate reports, it never crashes
        got, text = type(e), str(e)
    ok = got == want and all(part in text for part in msg.split("|") if part)
    print("PASS" if ok else "FAIL", name, "| got", got, (f"({text})" if text else ""), "| want", want, msg)
    if not ok:
        FAILED.append(name)


def done() -> None:
    print(f"{len(FAILED)} failed" if FAILED else "all passed")
    sys.exit(1 if FAILED else 0)
