"""LeetCode 1797. Design Authentication Manager - one Map of expiry times.

Tokens live ``timeToLive`` seconds. ``generate`` creates one, ``renew``
extends an unexpired one (a no-op otherwise), ``countUnexpiredTokens`` counts
the live ones. A token expiring at ``e`` is live at time ``t`` iff ``e > t``.

What this shows:

- ``at(self.tokens) / token_id`` to address a user-supplied string key
  literally, with a ``Token`` focus typed from the value: ``/`` takes one
  exact key and never parses it. The focus is named once and used for the
  read and the write (``.get(None)`` then ``.set(...)``; ``.get()`` then
  ``.unset()``).
  Raw paths are parsed: ``"a.b"`` splits on the dot, and even a one-token
  list re-parses bracket forms (``["[0]"]`` is int key ``0``, pydash parity).
- ``@tf.int_key_fallback(False)`` on every public method: string keys look up
  only themselves, so an id like ``"7"`` can never reach an int key ``7``
  (pydash's ``int(key)`` fallback, on by default). Safe by construction, not
  because ``tokens`` happens to hold no int keys.
- ``.get(default)`` folding "missing" into an ordinary value:
  ``default=EXPIRED`` makes an unknown token behave like one that expired long
  ago, so ``renew`` is one read and a guard.
- Garbage collection in amortised O(1): a ``PArray`` (``parray.py``) FIFO of
  token ids is sorted by expiry for free. Each token records its entry's
  absolute key (``Token.slot``), so a renew deletes the old entry eagerly
  through ``PArray.to_map`` / ``from_map`` - an edit the PArray interface
  can't express. Every op walks the front, stepping over those holes,
  collecting the expired tokens, then drops them all with one ``tf.omit``
  (and their queue entries with another). The Map holds only live tokens and
  the count is ``len``.

Wave-1 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import cast

from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map
from parray import PArray

import triefocals as tf
from triefocals import Lens, at


@dataclass(frozen=True, slots=True)
class Token:
    """A live token: when it expires, and the absolute key of its queue entry."""

    expiry: int
    slot: int


# currentTime >= 1 per the constraints, so expiry 0 reads as "expired".
EXPIRED = Token(expiry=0, slot=-1)

Tokens = Map[str, Token]  # token id -> its live Token


class AuthenticationManager:
    def __init__(self, timeToLive: int) -> None:
        self.ttl = timeToLive
        self.tokens: Tokens = Map()
        # FIFO of token ids, oldest first. Times strictly increase and ttl is
        # fixed, so entries arrive sorted by expiry. Each live token has exactly
        # one entry, at its Token.slot; a renew deletes the old entry eagerly,
        # leaving a hole that garbage collection steps over.
        self.queue: PArray[str] = PArray()

    @tf.int_key_fallback(False)
    def generate(self, tokenId: str, currentTime: int) -> None:
        self._collect_garbage(currentTime)
        self._set_expiry(tokenId, currentTime + self.ttl)

    @tf.int_key_fallback(False)
    def renew(self, tokenId: str, currentTime: int) -> None:
        if (at(self.tokens) / tokenId).get(EXPIRED).expiry > currentTime:
            self._set_expiry(tokenId, currentTime + self.ttl)
        self._collect_garbage(currentTime)

    @tf.int_key_fallback(False)
    def countUnexpiredTokens(self, currentTime: int) -> int:
        self._collect_garbage(currentTime)
        return len(self.tokens)

    def _set_expiry(self, tokenId: str, expiry: int) -> None:
        """Give the token a new expiry: drop its old queue entry, enqueue a new one."""
        q = self.queue.to_map()
        token = at(self.tokens) / tokenId
        old = token.get(None)
        if old is not None:
            q = tf.unset(q, [old.slot])  # a hole; absolute keys never move
        slot = self.queue.start + len(self.queue)
        self.queue = PArray[str].from_map(q).append(tokenId)
        self.tokens = token.set(Token(expiry, slot))

    def _collect_garbage(self, currentTime: int) -> None:
        """Drop every token expired by ``currentTime``, in amortised O(1).

        Walks the queue's front: steps over holes left by renews, deletes
        expired entries and their tokens, stops at the first live entry. Each
        slot is passed once in its lifetime, and each hole was paid for by the
        renew that made it.
        """
        q = self.queue.to_map()
        end = self.queue.start + len(self.queue)
        expired: list[Lens[Tokens, Token]] = []
        expired_slots: list[int] = []
        for slot in range(self.queue.start, end):
            token_id: str | None = tf.get(q, [slot], default=None)
            if token_id is None:  # a hole left by a renew
                continue
            token = at(self.tokens) / token_id
            if token.get().expiry > currentTime:
                break  # slot is the first live entry
            expired.append(token.lens)
            expired_slots.append(slot)
        else:  # no live entry (or an empty queue): the queue is now empty
            slot = end
        # One batch delete each: the expired tokens, and their queue entries.
        q = tf.omit(q, *expired_slots)
        self.queue = PArray[str].from_map(q, start=slot, size=end - slot)
        self.tokens = tf.omit(self.tokens, *expired)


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


def expiries(am: AuthenticationManager) -> dict[str, int]:
    return {tid: tok.expiry for tid, tok in am.tokens.items()}


def check_queue(am: AuthenticationManager) -> None:
    """Invariant: the queue holds exactly one entry per live token, at its slot."""
    q = am.queue.to_map()
    entries = {k: v for k, v in q.items() if isinstance(k, int)}  # counter keys are private
    assert len(entries) == len(am.tokens)
    for tid, tok in am.tokens.items():
        assert entries[tok.slot] == tid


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
    am.generate("ccc", 14)  # -> 19; "aaa" expired at 13 and is collected
    assert expiries(am) == {"bbb": 15, "ccc": 19}
    assert am.countUnexpiredTokens(15) == 1
    assert expiries(am) == {"ccc": 19}


def test_expiry_is_exclusive_and_renew_at_expiry_is_a_no_op() -> None:
    am = AuthenticationManager(3)
    am.generate("t", 1)  # expires at 4
    assert am.countUnexpiredTokens(3) == 1
    assert am.countUnexpiredTokens(4) == 0
    am.renew("t", 4)
    assert am.countUnexpiredTokens(4) == 0
    assert not tf.has(am.tokens, ["t"])  # collected, not renewed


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
    assert expiries(am)["a.b"] == 8
    assert am.countUnexpiredTokens(6) == 1


def test_a_numeric_id_never_reaches_an_int_key() -> None:
    # Plant a stray int key 7. With pydash's fallback on, renew("7") would find
    # it, renew it and write to int key 7; the methods run with it off.
    stray = Token(expiry=99, slot=0)
    planted = cast(Tokens, Map({7: stray}))  # ill-typed on purpose
    am = AuthenticationManager(5)
    am.tokens = planted
    am.renew("7", 1)
    assert am.tokens is planted
    am.generate("7", 2)
    assert am.tokens == planted.set("7", Token(7, 0))
    with tf.int_key_fallback(True):  # the default, for contrast
        assert tf.get(planted, at[Tokens] / "7") is stray


def test_why_not_a_token_list_path() -> None:
    # The obvious [token_id] spelling is parsed per token: "[0]" becomes int 0.
    assert tf.set_(Map(), ["[0]"], 1) == Map({0: 1})
    assert tf.set_(Map(), at / "[0]", 1) == Map({"[0]": 1})


def test_expired_tokens_are_collected_so_memory_stays_bounded() -> None:
    am = AuthenticationManager(3)
    for t in range(1, 1000):
        am.generate(f"id{t}", t)  # a new id every second, never renewed
        assert len(am.tokens) <= 3 and len(am.queue) <= 3
    assert expiries(am) == {"id997": 1000, "id998": 1001, "id999": 1002}


def test_renew_removes_the_old_queue_entry_eagerly() -> None:
    am = AuthenticationManager(100)
    am.generate("a", 1)
    am.generate("b", 2)
    for t in range(3, 50):
        am.renew("a", t)
        check_queue(am)  # one entry per token, never a stale one
    assert expiries(am) == {"a": 149, "b": 102}
    assert am.countUnexpiredTokens(102) == 1 and expiries(am) == {"a": 149}
    check_queue(am)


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
        check_queue(am)
    # After the last op (at time t) only the live tokens remain.
    assert expiries(am) == {tid: e for tid, e in ref.items() if e > t}
