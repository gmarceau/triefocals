"""Close gate for triefocals-4az.86.27: removing a TypedDict key through an erased form.

Run: uv run python proposals/probes/gates/gate_4az86_27.py   (every line PASS, exit 0)

Solution-agnostic: runs ``mypy --strict`` on gate_4az86_27_cases.py, then each case at
runtime. An ``R*`` case passes if it is refused: a mypy error on its line or a runtime
``TypeError`` (typing the result ``Any`` is NOT accepted). A ``K*`` case passes if
mypy is clean on its line, reveals an accepted type, and the runtime value is as listed.
"""

from __future__ import annotations

import contextlib
import io
import re
import subprocess
import sys
from pathlib import Path

from immutables import Map

import gate_4az86_27_cases as cases
from _gate import FAILED, done

CASES = Path(__file__).with_name("gate_4az86_27_cases.py")

# name -> (accepted revealed types, expected runtime value)
KEEP: dict[str, tuple[set[str], object]] = {
    "K1": ({"dict[str, int]"}, {"b": 2}),
    "K2": ({"immutables._map.Map[str, dict[str, int]]"}, Map(k={"b": 2})),
    "K3": ({"immutables._map.Map[str, int]"}, Map(b=2)),
    "K4": ({"TypedDict(gate_4az86_27_cases.TD, {'a': int, 'b': str})"}, {"a": 5, "b": "x"}),
    "K5": ({"int"}, 1),
    "K6": ({"dict[str, int]", "Any"}, {"b": 2}),  # raw unset may return Any (86.20)
}


def static_results() -> dict[str, tuple[str | None, list[str]]]:
    """name -> (revealed type or None, mypy errors on the case's line)."""
    line_of = {}
    for n, text in enumerate(CASES.read_text().splitlines(), 1):
        if hit := re.search(r"# ([RK]\d+)$", text):
            line_of[n] = hit.group(1)
    out = subprocess.run(
        [sys.executable, "-m", "mypy", "--strict", "--no-incremental", str(CASES)],
        capture_output=True,
        text=True,
    ).stdout
    res: dict[str, tuple[str | None, list[str]]] = {name: (None, []) for name in line_of.values()}
    for row in out.splitlines():
        hit = re.match(r".*?:(\d+): (note|error): (.*)$", row)
        if not hit or int(hit.group(1)) not in line_of:
            continue
        name = line_of[int(hit.group(1))]
        revealed, errors = res[name]
        if hit.group(2) == "error":
            errors.append(hit.group(3))
        elif r := re.match(r'Revealed type is "(.*)"$', hit.group(3)):
            revealed = r.group(1)
        res[name] = (revealed, errors)
    return res


def run(name: str) -> tuple[object, str]:
    with contextlib.redirect_stderr(io.StringIO()):  # silence runtime reveal_type
        try:
            return getattr(cases, name.lower())(), ""
        except Exception as e:  # noqa: BLE001 - a gate reports, it never crashes
            return type(e), str(e)


def report(ok: bool, name: str, detail: str) -> None:
    print("PASS" if ok else "FAIL", name, "|", detail)
    if not ok:
        FAILED.append(name)


for name, (revealed, errors) in static_results().items():
    got, msg = run(name)
    if name.startswith("R"):
        how = (
            f"static error: {errors[0]}" if errors
            else f"runtime TypeError: {msg}" if got is TypeError
            else None
        )
        report(how is not None, name, how or f"NOT refused: typed {revealed}, returned {got!r}")
    else:
        accepted, want = KEEP[name]
        ok = not errors and revealed in accepted and got == want
        report(ok, name, f"errors={errors} revealed={revealed} got={got!r} {msg} want={want!r}")
done()
