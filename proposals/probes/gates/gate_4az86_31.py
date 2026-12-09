"""Close gate for triefocals-4az.86.31: a TypedDict form never reaches Python's own
``isinstance``/``issubclass`` (which raise "TypedDict does not support instance and
class checks", PEP 589). At runtime a TypedDict value is a plain ``dict``, so the
root check and the raw-path check test ``dict``; a TypedDict is never created
(``KeyError``, as for a record without all defaults).

Run: uv run python proposals/probes/gates/gate_4az86_31.py   (every line PASS, exit 0)
"""

from __future__ import annotations

from collections.abc import Callable

from immutables import Map
from typing import NotRequired, TypedDict

from triefocals import at

from _gate import done, expect


class TD(TypedDict):
    a: int
    b: NotRequired[str]


td: TD = {"a": 1}
M = Map[str, TD]


def ours(f: Callable[[], object]) -> Callable[[], object]:
    """f, but Python's own TypedDict TypeError becomes a RuntimeError (so FAILs)."""

    def g() -> object:
        try:
            return f()
        except TypeError as e:
            if "does not support" in str(e):
                raise RuntimeError(str(e)) from e
            raise

    return g


expect("1 at[TD](td).get()", ours(lambda: at[TD](td).get()), {"a": 1})
expect("2 (at[TD](td) / 'a').set(2)", ours(lambda: (at[TD](td) / "a").set(2)), {"a": 2})  # type: ignore[operator]
expect("3 (at[TD](td) / 'a').get()", ours(lambda: (at[TD](td) / "a").get()), 1)  # type: ignore[operator]
expect("4 at[TD]([1])", ours(lambda: at[TD]([1])), TypeError, "dict")  # type: ignore[arg-type]
expect("5 at[TD](Map(a=1))", ours(lambda: at[TD](Map(a=1))), TypeError, "dict")  # type: ignore[arg-type]
expect("6 (at[M] / 'x' / 'a').set(Map(), 1)", ours(lambda: (at[M] / "x" / "a").set(Map(), 1)), KeyError)  # type: ignore[operator]
expect(
    "7 (at[Map[str, TD | None]] / 'x' / 'a').set(Map(), 1)",
    ours(lambda: (at[Map[str, TD | None]] / "x" / "a").set(Map(), 1)),  # type: ignore[operator]
    KeyError,
)
expect("8 (at[M] // 'x.a').set(Map(), 1)", ours(lambda: (at[M] // "x.a").set(Map(), 1)), TypeError, "raw path creates")
expect(
    "9 (at[M] / 'x' / 'a').set(Map(x=td), 5)",
    ours(lambda: (at[M] / "x" / "a").set(Map(x=td), 5)),  # type: ignore[operator]
    Map(x={"a": 5}),
)
expect("10 (at[TD] / 'a').set(td, 2)", ours(lambda: (at[TD] / "a").set(td, 2)), {"a": 2})  # type: ignore[operator]
expect("11 (at[TD] / 'a').unset(td)", ours(lambda: (at[TD] / "a").unset(td)), TypeError, "never loses a key")  # type: ignore[operator]
expect("12 at[TD | None](td).get()", ours(lambda: at[TD | None](td).get()), {"a": 1})

done()
