"""LC 355 ported to at(v) (value-bound-focus.md, section 8). mypy --strict green; runnable.

Same state shape as examples/leetcode/test_0355_design_twitter.py: a PEP 695 alias
root with a union Map value type. Run: uv run python proposals/probes/focus/probe_0355.py
"""

from __future__ import annotations

import heapq
import itertools
import random
from typing import assert_type

from immutables import Map

from focus_model import Focus, at

type Tweets = tuple[tuple[int, int], ...]
type Following = Map[int, bool]
type User = Map[str, Tweets | Following]
type State = Map[int, User]

FEED = 10


def _append(d: Tweets, s: Tweets) -> Tweets:
    return (*d, *s)[-FEED:]


class Twitter:
    def __init__(self) -> None:
        self.state: State = Map()
        self._clock = 0

    def _tweets(self, uid: int) -> Tweets:
        v = (at(self.state) / uid / "tweets").get(())
        assert isinstance(v, tuple)  # still one union for every key of User
        return v

    def _following(self, uid: int) -> Following:
        v = (at(self.state) / uid / "following").get(Map())
        assert isinstance(v, Map)
        return v

    def postTweet(self, userId: int, tweetId: int) -> None:
        self._clock += 1
        user = at(self.state) / userId
        assert_type(user, Focus[State, User])  # no ROOT constant, no annotation: from the value
        # The source is typed as the focus (User): a dict literal would be a mypy error.
        self.state = user.merge_with(Map(tweets=((self._clock, tweetId),)), combine=_append)

    def getNewsFeed(self, userId: int) -> list[int]:
        uids = {userId, *self._following(userId)}
        newest_first = (reversed(self._tweets(u)) for u in uids)
        merged = heapq.merge(*newest_first, reverse=True)
        return [tid for _, tid in itertools.islice(merged, FEED)]

    def follow(self, followerId: int, followeeId: int) -> None:
        user = at(self.state) / followerId
        self.state = user.merge(Map(following=Map({followeeId: True})))

    def unfollow(self, followerId: int, followeeId: int) -> None:
        # / cannot go past the union (Tweets | Following): narrow with // (untyped) ...
        self.state = (at(self.state) / followerId // ["following", followeeId]).unset()
        # ... or with check() (V5, not in src yet), typed and validated at runtime:
        # (at(self.state) / followerId / "following").check(Map[int, bool]) / followeeId


if __name__ == "__main__":
    t = Twitter()
    t.postTweet(1, 5)
    assert t.getNewsFeed(1) == [5]
    t.follow(1, 2)
    t.postTweet(2, 6)
    assert t.getNewsFeed(1) == [6, 5]
    t.unfollow(1, 2)
    assert t.getNewsFeed(1) == [5]
    t.unfollow(9, 9)  # missing user: no-op
    assert 9 not in t.state

    rng = random.Random(355)
    for _ in range(100):
        tw, ref_tweets, ref_follows, clock = Twitter(), dict[int, list[tuple[int, int]]](), dict[int, set[int]](), 0
        for _ in range(60):
            op, a, b = rng.randrange(4), rng.randrange(4), rng.randrange(100)
            if op == 0:
                clock += 1
                tw.postTweet(a, b)
                ref_tweets.setdefault(a, []).append((clock, b))
            elif op == 1:
                tw.follow(a, b % 4)
                ref_follows.setdefault(a, set()).add(b % 4)
            elif op == 2:
                tw.unfollow(a, b % 4)
                ref_follows.get(a, set()).discard(b % 4)
            else:
                pool = [x for v in {a} | ref_follows.get(a, set()) for x in ref_tweets.get(v, [])]
                assert tw.getNewsFeed(a) == [tid for _, tid in sorted(pool, reverse=True)[:FEED]]
    print("probe_0355: ok")
