"""LeetCode 1797. Design Authentication Manager (Medium), solved with triefocals.

State: a single ``immutables.Map[str, int]`` mapping tokenId -> expiry second.
A token is unexpired at time t iff expiry > t.

## Friction notes

- Paths for user-supplied string keys: a dotted string path splits on '.', so
  ``tf.set_(tokens, "a.b", x)`` writes ``Map(a=Map(b=x))``, not key "a.b".
  LeetCode token ids are lowercase letters, but a general-purpose manager must
  wrap the key in a list (``[token_id]``) to address it literally. Easy to
  forget; every op below uses the list form. A numeric-looking id like "7" is
  safe only because the int(key) fallback needs an existing int key.
- renew, two spellings tried:
    (a) ``tf.get(tokens, [tid], default=0) > now`` then ``tf.set_`` - one read,
        reads well, the default doubles as "expired since forever". Kept.
    (b) ``tf.has(tokens, [tid]) and tf.get(tokens, [tid]) > now`` - two path
        resolutions and longer; no advantage.
  ``tf.update`` does not fit: the new value ignores the old one (it is
  ``now + ttl``), and the guard is conditional, so update(f) would need an
  updater that returns the old value to mean "no-op". A conditional update
  (update_if / a filter step on a Lens) would make renew a single op.
- countUnexpiredTokens has no triefocals spelling: it is a fold over the Map's
  values. Traversals (each/filter, V6) don't exist yet, so it iterates
  ``tokens.values()`` directly. With V6 this could read like
  ``len(tf.get_all(tokens, at().each().filter(lambda e: e > now)))``.
- Expired entries are never removed (pruning would be ``tf.unset`` per key
  inside a plain loop - same missing-traversal gap). Correctness doesn't need
  it; memory grows with distinct ids, as in the naive LeetCode solution.
- The epic's design field says the patched ``Map.*_path`` methods install on
  plain ``import triefocals``; in this checkout they need
  ``import triefocals.patch`` (``Map().get_path`` -> AttributeError otherwise).
  Not used here (typed code uses free functions), but the doc/epic mismatch is
  worth fixing.
"""

from __future__ import annotations

from immutables import Map

import triefocals as tf


class AuthenticationManager:
    def __init__(self, timeToLive: int) -> None:
        self.ttl = timeToLive
        # tokenId -> expiry second. Every read/write goes through tf ops.
        self.tokens: Map[str, int] = Map()

    def generate(self, tokenId: str, currentTime: int) -> None:
        self.tokens = tf.set_(self.tokens, [tokenId], currentTime + self.ttl)

    def renew(self, tokenId: str, currentTime: int) -> None:
        # default=0: a missing token behaves like one that expired long ago
        # (currentTime >= 1 per the constraints).
        if tf.get(self.tokens, [tokenId], default=0) > currentTime:
            self.tokens = tf.set_(self.tokens, [tokenId], currentTime + self.ttl)

    def countUnexpiredTokens(self, currentTime: int) -> int:
        # No traversal op exists yet: fold over the Map's values directly.
        return sum(1 for expiry in self.tokens.values() if expiry > currentTime)


def run(ops: list[str], args: list[list[object]]) -> list[object]:
    """Replay a LeetCode-style op/arg transcript; returns the outputs."""
    out: list[object] = []
    obj: AuthenticationManager | None = None
    for op, a in zip(ops, args, strict=True):
        if op == "AuthenticationManager":
            obj = AuthenticationManager(*a)  # type: ignore[arg-type]
            out.append(None)
        else:
            assert obj is not None
            out.append(getattr(obj, op)(*a))
    return out


def main() -> None:
    # Official example.
    assert run(
        ["AuthenticationManager", "renew", "generate", "countUnexpiredTokens",
         "generate", "renew", "renew", "countUnexpiredTokens"],
        [[5], ["aaa", 1], ["aaa", 2], [6], ["bbb", 7], ["aaa", 8], ["bbb", 10], [15]],
    ) == [None, None, None, 1, None, None, None, 0]

    # The bead's restatement of the example.
    am = AuthenticationManager(5)
    am.renew("aaa", 1)
    am.generate("aaa", 2)
    am.renew("aaa", 6)
    am.generate("bbb", 7)
    am.renew("aaa", 8)
    am.renew("bbb", 10)
    am.generate("ccc", 14)
    assert am.countUnexpiredTokens(15) == 1  # aaa@13 gone, bbb@15 gone, ccc@19
    assert tf.get(am.tokens, ["aaa"]) == 13  # 2+5=7, renew@6 -> 11, renew@8 -> 13
    assert tf.get(am.tokens, ["bbb"]) == 15

    # Edge: expiry boundary is exclusive; renew exactly at expiry is a no-op.
    am = AuthenticationManager(3)
    am.generate("t", 1)  # expires at 4
    assert am.countUnexpiredTokens(3) == 1
    assert am.countUnexpiredTokens(4) == 0
    am.renew("t", 4)
    assert am.countUnexpiredTokens(4) == 0
    assert tf.get(am.tokens, ["t"]) == 4

    # Renew just before expiry extends it; repeated renews chain.
    am.generate("u", 10)  # expires 13
    am.renew("u", 12)  # -> 15
    am.renew("u", 14)  # -> 17
    assert am.countUnexpiredTokens(16) == 1
    assert am.countUnexpiredTokens(17) == 0

    # Renew of a never-generated token is a no-op and creates no entry.
    am = AuthenticationManager(10)
    am.renew("ghost", 1)
    assert not tf.has(am.tokens, ["ghost"])
    assert am.countUnexpiredTokens(1) == 0

    # Re-generating an existing (even expired) id resets its expiry.
    am.generate("x", 1)  # 11
    am.generate("x", 50)  # 60
    assert am.countUnexpiredTokens(59) == 1
    assert len(am.tokens) == 1

    # Ids containing '.' or digits are addressed literally (list paths).
    am = AuthenticationManager(5)
    am.generate("a.b", 1)
    am.generate("7", 1)
    assert set(am.tokens.keys()) == {"a.b", "7"}
    am.renew("a.b", 3)
    assert tf.get(am.tokens, ["a.b"]) == 8
    assert am.countUnexpiredTokens(6) == 1

    # Writes never mutate earlier snapshots.
    before = am.tokens
    am.generate("new", 6)
    assert not tf.has(before, ["new"]) and tf.has(am.tokens, ["new"])

    print("1797 OK")


if __name__ == "__main__":
    main()
