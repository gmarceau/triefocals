"""Static close gate for triefocals-4az.86.22 (soundness-audit.md S4): the 2- and
3-argument updater overloads type ``key`` as ``Hashable | None`` and ``parent`` as
``object``, not ``Any``. An unannotated lambda returning the key or the parent no longer
type-checks as returning ``A``. Former holes from probes/soundness/s4_updater_key_any.py
carry the exact ``# type: ignore[code]``; ``warn_unused_ignores`` fails if one stops
erroring."""

from __future__ import annotations

from collections.abc import Hashable

from immutables import Map

from triefocals import at, update

M = Map[str, int]
m: M = Map(a=1)

# former holes: the key / parent written into an int slot
(at(m) / "a").update(lambda v, k: k)  # type: ignore[misc, arg-type]
(at[M] / "a").update(m, lambda v, k: k)  # type: ignore[misc, arg-type]
update(m, at[M] / "a", lambda v, k, p: p)  # type: ignore[misc, arg-type]
update(m, at[M].each(), lambda v, k: k)  # type: ignore[misc, arg-type]

# narrowing the key keeps the write typed
ok1: M = (at(m) / "a").update(lambda v, k: v + len(str(k)))
ok2: M = update(m, at[M] / "a", lambda v, k, p: v if isinstance(p, Map) else 0)


def keyed(v: int, k: Hashable | None) -> int:
    return v + (1 if k == "a" else 0)


ok3: M = (at(m) / "a").update(keyed)
