"""LeetCode 355. Design Twitter (Medium), solved with triefocals.

All state is ONE immutables.Map, read and written only through triefocals::

    State     = Map[int uid -> User]
    User      = Map[str, Tweets | Following]      # keys "tweets", "following"
    Tweets    = tuple[tuple[int time, int tweetId], ...]   # oldest first, <= 10
    Following = Map[int followee -> bool]          # always True; Map as a set

plus ``self._clock``, an int auxiliary (the global post counter that orders
tweets; it is not part of the queryable state, so it stays a plain attribute).

Writes, one triefocals call each:

* post     = ``merge_with(state, Map({uid: Map(tweets=((t, tid),))}), combine=_append)``
             - creates a brand-new user AND appends for an existing one.
             Memory choice: ``_append`` caps each user's tuple at the 10 most
             recent tweets (a feed never shows more than 10 from one user).
* follow   = ``merge(state, Map({follower: Map(following=Map({followee: True}))}))``
             - creates the follower and/or the following Map as needed.
* unfollow = ``unset(state, [follower, "following", followee])`` - a no-op when
             any segment is missing.

Reads go through a typed lens (``at(State).key(uid).key("tweets")``) and the
feed is a ``heapq.merge`` of the (newest-first) tweet tuples of the user and
their followees, cut at 10.

## Friction notes

1. A Map cannot carry per-key value types: the record-shaped ``User`` (two
   fixed keys of different types) can only be typed ``Map[str, Tweets |
   Following]``. Every read through the typed lens yields the union and needs
   an ``isinstance`` narrowing (``_tweets`` / ``_following`` below), and every
   typed write admits EITHER member at EITHER key (see self-check C). A
   dataclass / NamedTuple record would type it exactly, but merge into a
   missing uid would then need a record source and the "one call creates or
   appends" idiom changes shape. FINDING: no TypedDict-like Map record type;
   the V5 ``.check(T)`` / pydantic schema inherit the same blind spot.
2. ``merge_with``'s ``combine`` is ``Callable[[Any, Any], Any]``: mypy checks
   nothing about it. ``_append`` is annotated ``(Tweets, Tweets) -> Tweets``
   by hand, but a combine returning the wrong shape (a list, a flattened
   tuple) type-checks fine and silently lands in state (self-check A).
   FINDING: merge_with could be generic in the leaf type (``combine:
   Callable[[A, A], A]``) at least when the caller names it - it cannot be
   inferred from ``S`` today, so a ``merge_with[A]``-style typed variant or a
   checked-merge (triefocals-4az.35) is the only guard.
3. ``merge``/``merge_with`` take ``*sources: object``: a dict-literal source
   for a new uid is placed verbatim as a ``dict`` inside the Map tree, mypy
   green (self-check B; same gotcha as 1396 friction 8). Map(...) at every
   level is mandatory and noisy: ``Map({uid: Map(following=Map({fid:
   True}))})``. A typed source (``sources: S``) would have caught it
   statically, since ``State`` says Map at every level.
4. Raw-path ``set_``/``get`` are ``Any``-valued: ``set_(state, [uid, "tweets"],
   "oops")`` is mypy-green (self-check E). The typed lens closes this one -
   ``set_(state, lens_tweets(uid), "oops")`` is a mypy error (pinned below by
   a ``# type: ignore[misc]`` that ``warn_unused_ignores`` would flag if
   mypy stopped catching it). But per friction 1 the lens still lets a
   ``Following`` land under "tweets".
5. Post reads beautifully with merge_with: creation and append are one call,
   no ``default=``, no has-check. The one wart is that ``combine`` is global
   to the call - it would also fire on any OTHER colliding leaf in the
   source; fine here (the source has a single leaf), a trap in a richer
   source. Follow as a plain ``merge`` also reads well; ``unset`` for
   unfollow needs nothing (missing path = no-op, exactly LC semantics).
   A ``set_`` of ``[follower, "following", followee]`` would have been equally
   short for follow (missing intermediates are created as Map()) - merge
   wins only by being the same shape as post.
6. Int uids need token lists (``[uid, "following", fid]``); ``f"{uid}.following"``
   would write str keys on a fresh Map. Known contract (4az.23), no surprise.
7. The strict pydantic schema (``TypeAdapter(State).validate_python(state,
   strict=True)``) caught A (list leaf, flattened ints), B (dict node) and E
   (str leaf); it did NOT catch C (a Tweets tuple stored under "following")
   because the schema is the same union as the mypy type. It runs after every
   random op sequence in the cross-check, which is how a runtime ``.check``
   would be used today: as a whole-state assertion, O(size) per call.
   FINDING: a per-write check (checked merge, 4az.35) would localise the bad
   write; the whole-state check only says "somewhere".
8. Typed-lens ergonomics: ``tf.at(State)`` with ``type State = Map[...]``
   (PEP 695 alias) fails mypy ("No overload variant of at matches argument
   type TypeAliasType"), so the root is ``ROOT: Lens[State, State] =
   tf.at()``. And a wrong-typed value through a typed lens is reported as
   "Cannot infer value of type parameter A of set_" [misc] - correct, but
   it does not name the expected focus type. FINDING: ``at`` could accept
   a TypeAliasType (unwrap ``__value__``), or docs should show the
   annotated-root spelling.
"""

from __future__ import annotations

import heapq
import itertools
import random

import pydantic
from immutables import Map

import triefocals as tf

type Tweets = tuple[tuple[int, int], ...]
type Following = Map[int, bool]
type User = Map[str, Tweets | Following]
type State = Map[int, User]

FEED = 10
STATE = pydantic.TypeAdapter(State)


def valid(state: State) -> bool:
    """Strict pydantic validation of the whole state (no coercion, Map required)."""
    try:
        STATE.validate_python(state, strict=True)
    except pydantic.ValidationError:
        return False
    return True


# tf.at(State) is rejected by mypy (a PEP 695 ``type`` alias is a
# TypeAliasType, not a type[T]; friction 8), so the root lens is annotated.
ROOT: tf.Lens[State, State] = tf.at()


def lens_tweets(uid: int) -> tf.Lens[State, Tweets | Following]:
    return ROOT.key(uid).key("tweets")


def lens_following(uid: int) -> tf.Lens[State, Tweets | Following]:
    return ROOT.key(uid).key("following")


def _append(d: Tweets, s: Tweets) -> Tweets:
    """merge_with collision rule for "tweets": append, keep the 10 most recent."""
    return (*d, *s)[-FEED:]


class Twitter:
    def __init__(self) -> None:
        self.state: State = Map()
        self._clock = 0  # auxiliary: global post order (strictly increasing)

    def _tweets(self, uid: int) -> Tweets:
        v = tf.get(self.state, lens_tweets(uid), ())
        assert isinstance(v, tuple)  # friction 1: the union needs narrowing
        return v

    def _following(self, uid: int) -> Following:
        v = tf.get(self.state, lens_following(uid), Map())
        assert isinstance(v, Map)
        return v

    def postTweet(self, userId: int, tweetId: int) -> None:
        self._clock += 1
        src: State = Map({userId: Map(tweets=((self._clock, tweetId),))})
        self.state = tf.merge_with(self.state, src, combine=_append)

    def getNewsFeed(self, userId: int) -> list[int]:
        uids = {userId, *self._following(userId)}
        newest_first = (reversed(self._tweets(u)) for u in uids)
        merged = heapq.merge(*newest_first, reverse=True)
        return [tid for _, tid in itertools.islice(merged, FEED)]

    def follow(self, followerId: int, followeeId: int) -> None:
        src: State = Map({followerId: Map(following=Map({followeeId: True}))})
        self.state = tf.merge(self.state, src)

    def unfollow(self, followerId: int, followeeId: int) -> None:
        self.state = tf.unset(self.state, [followerId, "following", followeeId])


class Reference:
    """Plain dict/list reference, uncapped."""

    def __init__(self) -> None:
        self.t = 0
        self.tweets: dict[int, list[tuple[int, int]]] = {}
        self.follows: dict[int, set[int]] = {}

    def postTweet(self, u: int, tid: int) -> None:
        self.t += 1
        self.tweets.setdefault(u, []).append((self.t, tid))

    def getNewsFeed(self, u: int) -> list[int]:
        pool = [tw for v in {u} | self.follows.get(u, set()) for tw in self.tweets.get(v, [])]
        return [tid for _, tid in sorted(pool, reverse=True)[:FEED]]

    def follow(self, a: int, b: int) -> None:
        self.follows.setdefault(a, set()).add(b)

    def unfollow(self, a: int, b: int) -> None:
        self.follows.get(a, set()).discard(b)


def typed_state_checks() -> None:
    """Can a wrong-typed value reach state with mypy green? (Do NOT fix in src/.)"""
    tw = Twitter()
    tw.postTweet(1, 100)
    tw.postTweet(1, 101)
    tw.follow(1, 2)
    good = tw.state
    assert valid(good)

    # A. combine returning the wrong shape: mypy green (Combine is Any -> Any).
    #    A1 returns a list, A2 flattens the pair into bare ints.
    a1 = tf.merge_with(good, Map({1: Map(tweets=((9, 102),))}), combine=lambda d, s: [*d, *s])
    assert isinstance(tf.get(a1, [1, "tweets"]), list)  # silent corruption
    assert not valid(a1)  # strict pydantic: list is not a tuple
    a2 = tf.merge_with(good, Map({1: Map(tweets=((9, 102),))}), combine=lambda d, s: d + s[0])
    assert tf.get(a2, [1, "tweets"])[-1] == 102  # (..., 9, 102) - flattened
    assert not valid(a2)

    # B. dict-literal source placed verbatim for a new uid: mypy green.
    b = tf.merge(good, {7: {"following": {1: True}}})
    assert type(tf.get(b, [7])) is dict and tf.get(b, [7]) != Map(following=Map({1: True}))
    assert not valid(b)  # strict pydantic: dict at a Map position

    # C. A Tweets value stored under "following" via the TYPED lens: mypy green
    #    (the lens's focus is the union) and pydantic green (same union).
    leaked = tf.get(good, lens_tweets(1))  # Tweets | Following
    c = tf.set_(good, lens_following(1), leaked)
    assert isinstance(tf.get(c, [1, "following"]), tuple)  # silent corruption
    assert valid(c)  # NOT caught - per-key types are not expressible (friction 1)

    # D. The typed lens does catch a value outside the union, statically: the
    #    ignore below is REQUIRED (mypy --strict has warn_unused_ignores). The
    #    error mypy gives is "Cannot infer value of type parameter A" [misc],
    #    not an arg-type mismatch naming the expected focus type (friction 8).
    d = tf.set_(good, lens_tweets(1), "oops")  # type: ignore[misc]
    assert not valid(d)

    # E. Raw paths: get is Any, set_ takes Any - mypy green.
    any_leaf = tf.get(good, [1, "tweets", 0])  # Any: a (time, id) pair
    e = tf.set_(good, [1, "tweets"], any_leaf)
    assert tf.get(e, [1, "tweets"]) == (1, 100)  # a pair where a tuple of pairs belongs
    assert not valid(e)  # strict pydantic: int is not tuple[int, int]
    e2 = tf.set_(good, [1, "tweets"], "oops")
    assert not valid(e2)

    assert valid(good)  # persistence: none of the above touched it


def main() -> None:
    # Official example.
    tw = Twitter()
    tw.postTweet(1, 5)
    assert tw.getNewsFeed(1) == [5]
    tw.follow(1, 2)
    tw.postTweet(2, 6)
    assert tw.getNewsFeed(1) == [6, 5]
    tw.unfollow(1, 2)
    assert tw.getNewsFeed(1) == [5]
    assert valid(tw.state)

    # Extra 1: unknown user / empty feed; unfollow of a non-followee or of an
    # unknown follower is a no-op (state identity even).
    tw = Twitter()
    assert tw.getNewsFeed(42) == []
    before = tw.state
    tw.unfollow(3, 4)
    assert tw.state is before
    tw.follow(3, 4)
    s = tw.state
    tw.unfollow(3, 5)
    assert tw.state == s
    assert tw.getNewsFeed(3) == []  # following someone who never posted

    # Extra 2: more than 10 tweets; the cap keeps only the newest 10 per user,
    # feed interleaves users by recency, tweetId 0 works.
    tw = Twitter()
    for i in range(15):
        tw.postTweet(1 + i % 2, i)
    tw.follow(1, 2)
    assert tw.getNewsFeed(1) == list(range(14, 4, -1))
    assert tw.getNewsFeed(2) == [13, 11, 9, 7, 5, 3, 1]
    assert len(tf.get(tw.state, [1, "tweets"])) == 8
    for i in range(15, 30):
        tw.postTweet(1, i)
    assert len(tf.get(tw.state, [1, "tweets"])) == FEED
    assert tw.getNewsFeed(1) == list(range(29, 19, -1))

    # Extra 3: follow is idempotent; follow-before-post creates the user without
    # "tweets"; a follower's later post keeps their "following"; self-follow
    # does not duplicate own tweets.
    tw = Twitter()
    tw.follow(1, 2)
    tw.follow(1, 2)
    assert tw.state == Map({1: Map(following=Map({2: True}))})
    tw.postTweet(1, 10)
    assert tf.get(tw.state, [1]) == Map(following=Map({2: True}), tweets=((1, 10),))
    tw.follow(1, 1)
    assert tw.getNewsFeed(1) == [10]
    assert valid(tw.state)

    # Extra 4: persistence - an old snapshot is a working timeline.
    tw = Twitter()
    tw.postTweet(1, 1)
    snap = tw.state
    tw.postTweet(1, 2)
    tw.state = snap
    assert tw.getNewsFeed(1) == [1]

    typed_state_checks()

    # Randomized cross-check against the plain reference (and strict schema).
    rng = random.Random(355)
    tid = itertools.count()
    for _ in range(300):
        a, r = Twitter(), Reference()
        nusers = rng.randint(1, 6)
        for _ in range(rng.randint(1, 80)):
            op = rng.choice(["postTweet", "postTweet", "getNewsFeed", "follow", "unfollow"])
            u, v = rng.randint(1, nusers), rng.randint(1, nusers)
            if op == "postTweet":
                t = next(tid)
                a.postTweet(u, t)
                r.postTweet(u, t)
            elif op == "getNewsFeed":
                assert a.getNewsFeed(u) == r.getNewsFeed(u), (u, a.state)
            elif u != v:
                getattr(a, op)(u, v)
                getattr(r, op)(u, v)
        for u in range(1, nusers + 1):
            assert a.getNewsFeed(u) == r.getNewsFeed(u)
        assert valid(a.state)

    print("all 355 asserts passed")


if __name__ == "__main__":
    main()
