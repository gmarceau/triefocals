"""LeetCode 355. Design Twitter - posts, follows and feeds in two typed Maps.

Users post tweets, follow and unfollow each other; ``getNewsFeed(u)`` returns
the 10 most recent tweet ids by ``u`` and everyone ``u`` follows.

State, two ``immutables.Map`` attributes on the class::

    self.tweets:    Map[int uid -> Tweets]
    self.following: Map[int uid -> Following]
    Tweets    = PArray[tuple[int time, int tweetId]]   # oldest first
    Following = Map[int followee -> bool]              # a Map used as a set

What this shows:

- A value-bound focus on each attribute, typed from its declaration:
  ``at(self.tweets) / uid`` is a ``Focus[Map[int, Tweets], Tweets]``.
- Post as ``.update(lambda ts: ts.append(tweet), default=PArray())``:
  create-or-append in one call.
- Follow as ``(at(self.following) / f).key(e).set(True)``, which creates the
  inner Map for a new follower (``.key`` says the missing level is a Map; a bare
  int ``/ e`` can't tell a Map from a tuple there); unfollow as ``.unset()``, where a missing
  path is a no-op - exactly LeetCode's semantics.
- The feed reads each timeline newest first, lazily: ``heapq.merge`` plus
  ``islice`` touch only the 10 tweets it returns (and one per timeline).

Wave-2 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

import heapq
import itertools

from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map
from parray import PArray

from triefocals import at

type Tweets = PArray[tuple[int, int]]
type Following = Map[int, bool]

FEED = 10


class Twitter:
    def __init__(self) -> None:
        self.tweets: Map[int, Tweets] = Map()
        self.following: Map[int, Following] = Map()
        self._clock = 0  # global post order

    def postTweet(self, userId: int, tweetId: int) -> None:
        self._clock += 1
        tweet = (self._clock, tweetId)
        self.tweets = (at(self.tweets) / userId).update(lambda ts: ts.append(tweet), default=PArray())

    def getNewsFeed(self, userId: int) -> list[int]:
        uids = {userId, *(at(self.following) / userId).get(default=Map())}
        newest_first = (reversed((at(self.tweets) / u).get(default=PArray())) for u in uids)
        merged = heapq.merge(*newest_first, reverse=True)
        return [tid for _, tid in itertools.islice(merged, FEED)]

    def follow(self, followerId: int, followeeId: int) -> None:
        self.following = (at(self.following) / followerId).key(followeeId).set(True)

    def unfollow(self, followerId: int, followeeId: int) -> None:
        self.following = (at(self.following) / followerId / followeeId).unset()


# -- test helpers ----------------------------------------------------------------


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


# -- tests -----------------------------------------------------------------------


def test_official_example() -> None:
    tw = Twitter()
    tw.postTweet(1, 5)
    assert tw.getNewsFeed(1) == [5]
    tw.follow(1, 2)
    tw.postTweet(2, 6)
    assert tw.getNewsFeed(1) == [6, 5]
    tw.unfollow(1, 2)
    assert tw.getNewsFeed(1) == [5]


def test_unknown_users_and_noop_unfollows() -> None:
    tw = Twitter()
    assert tw.getNewsFeed(42) == []
    before = tw.following
    tw.unfollow(3, 4)  # unknown follower: unset of a missing path
    assert tw.following is before
    tw.follow(3, 4)
    s = tw.following
    tw.unfollow(3, 5)  # not followed
    assert tw.following == s
    assert tw.getNewsFeed(3) == []  # following someone who never posted


def test_feed_interleaves_by_recency_and_shows_ten() -> None:
    tw = Twitter()
    for i in range(15):
        tw.postTweet(1 + i % 2, i)  # tweet id 0 is ordinary
    tw.follow(1, 2)
    assert tw.getNewsFeed(1) == list(range(14, 4, -1))
    assert tw.getNewsFeed(2) == [13, 11, 9, 7, 5, 3, 1]
    for i in range(15, 30):
        tw.postTweet(1, i)
    assert tw.getNewsFeed(1) == list(range(29, 19, -1))


def test_follow_creates_the_inner_map_and_self_follow_does_not_duplicate() -> None:
    tw = Twitter()
    tw.follow(1, 2)
    tw.follow(1, 2)  # idempotent
    assert tw.following == Map({1: Map({2: True})})
    tw.postTweet(1, 10)
    tw.follow(1, 1)  # self-follow does not duplicate own tweets
    assert tw.getNewsFeed(1) == [10]


def test_an_old_snapshot_is_a_working_timeline() -> None:
    tw = Twitter()
    tw.postTweet(1, 1)
    snap = tw.tweets
    tw.postTweet(1, 2)
    tw.tweets = snap
    assert tw.getNewsFeed(1) == [1]


_ops = st.lists(
    st.tuples(
        st.sampled_from(["postTweet", "postTweet", "getNewsFeed", "follow", "unfollow"]),
        st.integers(1, 6),
        st.integers(1, 6),
    ),
    max_size=80,
)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(_ops)
def test_matches_a_dict_reference(ops: list[tuple[str, int, int]]) -> None:
    a, r, tid = Twitter(), Reference(), itertools.count()
    for op, u, v in ops:
        if op == "postTweet":
            t = next(tid)
            a.postTweet(u, t)
            r.postTweet(u, t)
        elif op == "getNewsFeed":
            assert a.getNewsFeed(u) == r.getNewsFeed(u)
        elif u != v:
            getattr(a, op)(u, v)
            getattr(r, op)(u, v)
    for u in range(1, 7):
        assert a.getNewsFeed(u) == r.getNewsFeed(u)
