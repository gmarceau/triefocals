"""LeetCode 1797. Design Authentication Manager - one Map of expiry times.

Tokens live ``timeToLive`` seconds. ``generate`` creates one, ``renew``
extends an unexpired one (a no-op otherwise), ``countUnexpiredTokens`` counts
the live ones. A token expiring at ``e`` is live at time ``t`` iff ``e > t``.

What this shows:

- ``tf.at().key(token_id)`` to address a user-supplied string key literally.
  Raw paths are parsed: ``"a.b"`` splits on the dot, and even a one-token
  list re-parses bracket forms (``["[0]"]`` is int key ``0``, pydash parity).
- ``tf.get(m, path, default)`` folding "missing" into an ordinary value:
  ``default=0`` makes an unknown token behave like one that expired long ago,
  so ``renew`` is one read and a guard.
- Where triefocals stops today: a count over all values is a plain fold over
  ``Map.values()`` (traversals are future work).

Wave-1 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf


def _token(token_id: str) -> tf.Lens[Any, Any]:
    # Lens.key() is the one literal spelling for data-derived keys.
    return tf.at().key(token_id)


class AuthenticationManager:
    def __init__(self, timeToLive: int) -> None:
        self.ttl = timeToLive
        self.tokens: Map[str, int] = Map()  # tokenId -> expiry second

    def generate(self, tokenId: str, currentTime: int) -> None:
        self.tokens = tf.set_(self.tokens, _token(tokenId), currentTime + self.ttl)

    def renew(self, tokenId: str, currentTime: int) -> None:
        # currentTime >= 1 per the constraints, so default=0 reads as "expired".
        if tf.get(self.tokens, _token(tokenId), default=0) > currentTime:
            self.tokens = tf.set_(self.tokens, _token(tokenId), currentTime + self.ttl)

    def countUnexpiredTokens(self, currentTime: int) -> int:
        return sum(1 for expiry in self.tokens.values() if expiry > currentTime)


def run(ops: list[str], args: list[list[object]]) -> list[object]:
    """Replay a LeetCode-style op/arg transcript; ops[0] is the constructor.

    The untyped args are parsed here, at the boundary, so the class only ever
    stores well-typed values.
    """
    match ops[0], args[0]:
        case "AuthenticationManager", [int() as ttl]:
            obj = AuthenticationManager(ttl)
        case _:
            raise ValueError(f"bad constructor or args: {ops[0]}{tuple(args[0])}")
    out: list[object] = [None]
    for op, a in zip(ops[1:], args[1:], strict=True):
        result: object = None
        match op, a:
            case "generate", [str() as token_id, int() as t]:
                obj.generate(token_id, t)
            case "renew", [str() as token_id, int() as t]:
                obj.renew(token_id, t)
            case "countUnexpiredTokens", [int() as t]:
                result = obj.countUnexpiredTokens(t)
            case _:
                raise ValueError(f"bad op or args: {op}{tuple(a)}")
        out.append(result)
    return out


def test_official_example() -> None:
    assert run(
        ["AuthenticationManager", "renew", "generate", "countUnexpiredTokens",
         "generate", "renew", "renew", "countUnexpiredTokens"],
        [[5], ["aaa", 1], ["aaa", 2], [6], ["bbb", 7], ["aaa", 8], ["bbb", 10], [15]],
    ) == [None, None, None, 1, None, None, None, 0]  # fmt: skip


def test_renews_chain_and_expiries_are_stored() -> None:
    am = AuthenticationManager(5)
    am.renew("aaa", 1)
    am.generate("aaa", 2)  # -> 7
    am.renew("aaa", 6)  # -> 11
    am.generate("bbb", 7)  # -> 12
    am.renew("aaa", 8)  # -> 13
    am.renew("bbb", 10)  # -> 15
    am.generate("ccc", 14)  # -> 19
    assert am.countUnexpiredTokens(15) == 1
    assert tf.get(am.tokens, ["aaa"]) == 13
    assert tf.get(am.tokens, ["bbb"]) == 15


def test_expiry_is_exclusive_and_renew_at_expiry_is_a_no_op() -> None:
    am = AuthenticationManager(3)
    am.generate("t", 1)  # expires at 4
    assert am.countUnexpiredTokens(3) == 1
    assert am.countUnexpiredTokens(4) == 0
    am.renew("t", 4)
    assert am.countUnexpiredTokens(4) == 0
    assert tf.get(am.tokens, ["t"]) == 4


def test_renew_just_before_expiry_extends_it() -> None:
    am = AuthenticationManager(3)
    am.generate("u", 10)  # -> 13
    am.renew("u", 12)  # -> 15
    am.renew("u", 14)  # -> 17
    assert am.countUnexpiredTokens(16) == 1
    assert am.countUnexpiredTokens(17) == 0


def test_renew_of_an_unknown_token_creates_nothing() -> None:
    am = AuthenticationManager(10)
    am.renew("ghost", 1)
    assert not tf.has(am.tokens, ["ghost"])
    assert am.countUnexpiredTokens(1) == 0


def test_generate_again_resets_even_an_expired_token() -> None:
    am = AuthenticationManager(10)
    am.generate("x", 1)  # -> 11
    am.generate("x", 50)  # -> 60
    assert am.countUnexpiredTokens(59) == 1
    assert len(am.tokens) == 1


def test_ids_that_look_like_path_syntax_are_literal_keys() -> None:
    am = AuthenticationManager(5)
    am.generate("a.b", 1)
    am.generate("7", 1)
    am.generate("[0]", 1)
    assert set(am.tokens.keys()) == {"a.b", "7", "[0]"}  # no splitting, no int keys
    am.renew("a.b", 3)
    assert tf.get(am.tokens, ["a.b"]) == 8
    assert am.countUnexpiredTokens(6) == 1


def test_why_not_a_token_list_path() -> None:
    # The obvious [token_id] spelling is parsed per token: "[0]" becomes int 0.
    assert tf.set_(Map(), ["[0]"], 1) == Map({0: 1})
    assert tf.set_(Map(), _token("[0]"), 1) == Map({"[0]": 1})


def test_writes_never_touch_earlier_snapshots() -> None:
    am = AuthenticationManager(5)
    am.generate("old", 1)
    before = am.tokens
    am.generate("new", 6)
    assert not tf.has(before, ["new"]) and tf.has(am.tokens, ["new"])


_ops = st.lists(
    st.tuples(
        st.sampled_from(["generate", "renew", "count"]),
        st.sampled_from(["aaa", "b.c", "7", "[0]"]),
        st.integers(0, 4),  # time step; times are strictly increasing per LC
    ),
    max_size=60,
)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(st.integers(1, 8), _ops)
def test_matches_a_dict_reference(ttl: int, ops: list[tuple[str, str, int]]) -> None:
    am = AuthenticationManager(ttl)
    ref: dict[str, int] = {}
    t = 0
    for op, tid, dt in ops:
        t += dt + 1
        if op == "generate":
            am.generate(tid, t)
            ref[tid] = t + ttl
        elif op == "renew":
            am.renew(tid, t)
            if ref.get(tid, 0) > t:
                ref[tid] = t + ttl
        else:
            assert am.countUnexpiredTokens(t) == sum(e > t for e in ref.values())
    assert dict(am.tokens) == ref
