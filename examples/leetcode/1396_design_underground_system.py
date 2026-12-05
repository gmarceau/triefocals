"""LeetCode 1396. Design Underground System (Medium), solved with triefocals.

State is two immutables.Map values, read and written only through triefocals:

* ``checked_in``: Map[int id -> Map('station': str, 't': int)].
  Int ids are spelled as raw-path *token lists* (``[id, 't']``); a raw int
  token addresses a Map's int key directly, no lens needed.
* ``trips``: Map[start -> Map[end -> Map('total': int, 'count': int)]].
  Station names are arbitrary user text, so they are spelled ONLY with lens
  ``.key(name)`` steps when read (the one fully literal path spelling, see
  friction 1) and as exact keys of a merge source when written (friction 8);
  the fixed field names are plain keys.

An alternative ``trips_by_pair`` Map keyed by a ``(start, end)`` tuple is kept
in parallel (exact tuple keys of a merge source), to exercise tuple keys; the
two must always agree (checked in ``_consistent``).

## Friction notes

1. No raw-path spelling is literal for data-derived string keys - only
   ``Lens.key()`` is. Dotted strings split on '.', the obvious trap. Less
   obvious: token *lists* are not literal either, because each element
   still goes through pydash's token parser: ``['[0]']`` writes int key
   ``0``, ``['[-1]']`` writes ``-1``, and ``['a\\.b']`` writes ``'a.b'``
   (backslash eaten), while ``['a[0]']``, ``['[x]']``, ``['a.b']`` stay
   literal. Matches pydash (``pydash.set_({}, ['[0]','x'], 1) ==
   {0: {'x': 1}}``), but it means ``set_(m, [user_str], v)`` is subtly
   unsafe; this file first used token lists and the "[0]" station test
   caught it (station "[0]" landed under key 0). Worth a docs warning, and
   maybe a ``key(...)`` free helper / literal-token wrapper for raw paths.
2. Int ids in raw paths: ``[45, 't']`` works (int token -> int key). The
   string ``'45.t'`` also *reads* key 45 through the one-way int(key)
   fallback, but on a fresh Map ``set_(m, '45.t', ..)`` creates str key
   ``'45'`` - easy to get wrong; token lists avoid the question.
3. Tuple keys: Lens ``.key((s, e))`` accepts a tuple key fine (read, write,
   update with default). A *bare* tuple passed as a raw path,
   ``set_(m, ("A", "B"), 1)``, is also accepted and treated as ONE tuple
   key (-> ``Map({("A", "B"): 1})``), even though the docs say "a tuple is
   not a path" - surprising to anyone expecting a token sequence, and not
   what PathLike's type admits. ``[(s, e)]`` (one-token list) is the
   unambiguous raw spelling (used in ``_consistent``).
4. Two coordinated field writes (station and t on check-in) are a single
   ``set_`` of a sub-Map; writing fields separately would need two set_
   calls threading the Map. There is no multi-path set (set_many / assoc
   of several paths) - not needed here, but it was the first thing reached
   for when check-out needs to read two fields then unset the record:
   it is ``get`` x2 (or get of the sub-Map) + ``unset``; no "pop" op that
   returns the removed value together with the new Map.
5. Incrementing two counters (total, count) at one leaf Map is two
   ``update`` calls, each re-walking start/end. Reusing a lens prefix
   ``pair = at().key((s, e))`` reads well, but the first try,
   ``pair / "total"`` (plumbum-style, as ``/``'s docstring suggests), crashed
   with ``AttributeError: 'str' object has no attribute 'steps'`` - ``/``
   took only a Lens; strings needed ``//``. update's ``default=`` handled the
   "first trip of this pair" case cleanly, including creating the missing
   intermediate Maps.
   FIXED by triefocals-4az.24 (commit 55eb6df): ``lens / "a.b"`` now converts
   the raw path like ``//`` does (``pair / "total" == pair // "total"``), and
   both operators raise a TypeError naming the accepted kinds otherwise.
   The two-update spelling itself is superseded by friction 8.
6. Lens repr is the dataclass form ``Lens(steps=(Prop(key=...),...))``, not
   pydash notation; mildly noisy when debugging (design says pydash notation
   where possible - presumably later work).
7. mypy: examples/ is type-checked by task check since triefocals-4az.25; this
   file passes strict as-is. The free functions kept the types simple (get
   returns Any for raw paths, so the ``int(...)``/``str(...)`` casts below are
   for readers, not the checker).
8. (Follow-up, triefocals-8q8.4) checkOut's four ``update`` calls became two
   ``merge_with(.., combine=_add)`` calls, one per spelling. Where start/end
   is missing, merge places the source's own subtree (the bead text said it
   "creates" intermediates; it does not), so ``default=0`` disappears;
   the counters are scalar collisions, so ``combine`` sums them; and the
   source is a Map with exact keys, so station text and tuple keys are never
   parsed as paths - safer than friction 1's token lists and no lens needed.
   Catch: merge places a missing source value *untouched*, so the obvious
   dict-literal source (``{start: {end: {"total": d, "count": 1}}}``) leaves
   plain ``dict`` nodes inside the Map tree on the first trip of a pair
   (then ``get(trips, [s, e]) == Map(total=.., count=..)`` is False, and the
   declared Map types lie). The sources must be spelled with ``Map(...)`` at
   every level - noisier (and mypy needs an annotated local to infer a
   tuple-keyed ``Map({...})`` literal); a merge option to coerce placed
   values into the destination's family would remove it.
"""

from __future__ import annotations

from immutables import Map

import triefocals as tf


def _add(d: int, s: int) -> int:
    return d + s


class UndergroundSystem:
    def __init__(self) -> None:
        self.checked_in: Map[int, Map[str, object]] = Map()
        self.trips: Map[str, Map[str, Map[str, int]]] = Map()
        self.trips_by_pair: Map[tuple[str, str], Map[str, int]] = Map()

    def checkIn(self, id: int, stationName: str, t: int) -> None:
        # One set_ of a whole sub-Map: both fields land together.
        self.checked_in = tf.set_(self.checked_in, [id], Map(station=stationName, t=t))

    def checkOut(self, id: int, stationName: str, t: int) -> None:
        start = str(tf.get(self.checked_in, [id, "station"]))
        t0 = int(tf.get(self.checked_in, [id, "t"]))
        self.checked_in = tf.unset(self.checked_in, [id])
        duration = t - t0

        # One merge_with per spelling (friction 8): a missing start/end takes
        # the source's subtree as-is, and the counters collide as scalars, so
        # combine sums them - no default= bookkeeping. The source is a Map
        # with exact keys, so station text never goes through path parsing.
        # Map (not dict) sources: merge places a missing source value
        # untouched, so a dict source would leave dict leaves in the Map tree.
        trip = Map(total=duration, count=1)
        self.trips = tf.merge_with(self.trips, Map({start: Map({stationName: trip})}), combine=_add)
        by_pair: Map[tuple[str, str], Map[str, int]] = Map({(start, stationName): trip})
        self.trips_by_pair = tf.merge_with(self.trips_by_pair, by_pair, combine=_add)

    def getAverageTime(self, startStation: str, endStation: str) -> float:
        leaf = tf.get(self.trips, tf.at().key(startStation).key(endStation))
        avg = tf.get(leaf, "total") / tf.get(leaf, "count")
        assert self._consistent(startStation, endStation)
        return float(avg)

    def _consistent(self, start: str, end: str) -> bool:
        return bool(
            tf.get(self.trips, tf.at().key(start).key(end)) == tf.get(self.trips_by_pair, [(start, end)])
        )


def run(ops: list[str], args: list[list[object]]) -> list[object]:
    """Replay a LeetCode-style op list; the first op is the constructor."""
    assert ops[0] == "UndergroundSystem"
    obj = UndergroundSystem()
    out: list[object] = [None]
    for op, a in zip(ops[1:], args[1:]):
        out.append(getattr(obj, op)(*a))
    return out


def close(a: object, b: float) -> bool:
    return isinstance(a, float) and abs(a - b) < 1e-5


def main() -> None:
    # Official example 1.
    u = UndergroundSystem()
    u.checkIn(45, "Leyton", 3)
    u.checkIn(32, "Paradise", 8)
    u.checkIn(27, "Leyton", 10)
    u.checkOut(45, "Waterloo", 15)
    u.checkOut(27, "Waterloo", 20)
    u.checkOut(32, "Campbell", 22)
    assert close(u.getAverageTime("Paradise", "Campbell"), 14.0)
    assert close(u.getAverageTime("Leyton", "Waterloo"), 11.0)
    snap = (u.checked_in, u.trips, u.trips_by_pair)
    u.checkIn(10, "Leyton", 24)
    assert close(u.getAverageTime("Leyton", "Waterloo"), 11.0)
    u.checkOut(10, "Waterloo", 38)
    assert close(u.getAverageTime("Leyton", "Waterloo"), 12.0)  # (12+10+14)/3
    assert len(u.checked_in) == 0

    # The bead's transcription of example 1 ends checkIn(45,'Leyton',24) /
    # checkOut(45,'Waterloo',32) and claims 12.0; that trip lasts 8, so the
    # true average is (12+10+8)/3 = 10.0 (LeetCode's real example uses id 10
    # and t=38, above). Replay that variant from the persistent snapshot.
    u.checked_in, u.trips, u.trips_by_pair = snap
    u.checkIn(45, "Leyton", 24)
    u.checkOut(45, "Waterloo", 32)
    assert close(u.getAverageTime("Leyton", "Waterloo"), 10.0)

    # Official example 2.
    out = run(
        ["UndergroundSystem", "checkIn", "checkOut", "getAverageTime", "checkIn",
         "checkOut", "getAverageTime", "checkIn", "checkOut", "getAverageTime"],
        [[], [10, "Leyton", 3], [10, "Paradise", 8], ["Leyton", "Paradise"],
         [5, "Leyton", 10], [5, "Paradise", 16], ["Leyton", "Paradise"],
         [2, "Leyton", 21], [2, "Paradise", 30], ["Leyton", "Paradise"]],
    )
    assert close(out[3], 5.0) and close(out[6], 5.5) and close(out[9], 6.66667)

    # Extra 1: direction matters (A->B and B->A are different pairs).
    u = UndergroundSystem()
    u.checkIn(1, "A", 0)
    u.checkOut(1, "B", 10)
    u.checkIn(1, "B", 20)
    u.checkOut(1, "A", 22)
    assert close(u.getAverageTime("A", "B"), 10.0)
    assert close(u.getAverageTime("B", "A"), 2.0)

    # Extra 2: station names that would break dotted-string paths, and a
    # station whose name looks like an int, and a round trip to the same station.
    u = UndergroundSystem()
    u.checkIn(7, "St. Pancras", 1)
    u.checkIn(8, "[0]", 1)
    u.checkIn(9, "42", 5)
    u.checkIn(10, "a\\.b", 2)
    u.checkOut(7, "Kings.X", 4)
    u.checkOut(8, "a.b[1]", 101)
    u.checkOut(9, "42", 6)
    u.checkOut(10, "[-1]", 9)
    assert close(u.getAverageTime("St. Pancras", "Kings.X"), 3.0)
    assert close(u.getAverageTime("[0]", "a.b[1]"), 100.0)
    assert close(u.getAverageTime("42", "42"), 1.0)
    assert close(u.getAverageTime("a\\.b", "[-1]"), 7.0)
    # No accidental splitting or int-ification of station names.
    assert set(u.trips) == {"St. Pancras", "[0]", "42", "a\\.b"}
    assert set(tf.get(u.trips, tf.at().key("a\\.b"))) == {"[-1]"}
    # Friction 1, pinned: the token-list spelling would have mangled these.
    assert tf.set_(Map(), ["[0]", "x"], 1) == Map({0: Map(x=1)})
    assert tf.set_(Map(), ["a\\.b"], 1) == Map({"a.b": 1})
    assert ("St. Pancras", "Kings.X") in u.trips_by_pair

    # Extra 3: same station, same time, many customers; ids 0 and large;
    # non-integer average; persistence (old snapshots unchanged).
    u = UndergroundSystem()
    u.checkIn(0, "X", 5)
    u.checkIn(10**6, "X", 5)
    snapshot = u.checked_in
    u.checkOut(0, "Y", 6)
    u.checkOut(10**6, "Y", 8)
    assert close(u.getAverageTime("X", "Y"), 2.0)
    u.checkIn(0, "X", 9)
    u.checkOut(0, "Y", 9 + 3)
    assert close(u.getAverageTime("X", "Y"), 7 / 3)
    assert len(snapshot) == 2 and tf.get(snapshot, [10**6, "t"]) == 5
    assert tf.get(u.trips, ["X", "Y"]) == Map(total=7, count=3)

    # Extra 4: a customer checked in but not yet out does not affect averages.
    u = UndergroundSystem()
    u.checkIn(1, "A", 0)
    u.checkOut(1, "B", 4)
    u.checkIn(2, "A", 1)
    assert close(u.getAverageTime("A", "B"), 4.0)
    assert tf.has(u.checked_in, [2]) and not tf.has(u.checked_in, [1])

    print("all 1396 asserts passed")


if __name__ == "__main__":
    main()
