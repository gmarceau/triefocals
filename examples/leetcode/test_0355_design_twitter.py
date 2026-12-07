"""LeetCode 355. Design Twitter - posts, follows and feeds in one typed Map.

Users post tweets, follow and unfollow each other; ``getNewsFeed(u)`` returns
the 10 most recent tweet ids by ``u`` and everyone ``u`` follows.

State, one ``immutables.Map``::

    State     = Map[int uid -> User]
    User      = Map[str, Tweets | Following]      # keys "tweets", "following"
    Tweets    = tuple[tuple[int time, int tweetId], ...]   # oldest first, <= 10
    Following = Map[int followee -> bool]          # a Map used as a set

What this shows:

- ``tf.merge_with(state, Map({uid: Map(tweets=((t, tid),))}), combine=_append)``
  as create-or-append in one call: a missing user (or missing ``"tweets"``)
  gets the source placed as-is, an existing tuple is handed to ``combine``
  (which also caps it at 10).
- ``tf.merge`` to follow (creates the follower and the ``"following"`` Map as
  needed) and ``tf.unset`` to unfollow (a missing path is a no-op - exactly
  LeetCode's semantics).
- Typed lenses (``ROOT / uid / "tweets"``) for reads: ``/`` steps into one
  exact Map key with a typed focus, here the value union ``Tweets |
  Following`` (one value type for all of a User's keys, so reads narrow with
  ``isinstance`` and the unfollow path below the union stays a raw path). The
  root lens is annotated because ``tf.at(State)`` (or ``at[State]``) on a PEP
  695 ``type`` alias is untyped.
- How far static typing goes, as tests: which wrong-typed writes mypy catches
  (a value outside the lens's focus type), which slip through (a wrong
  ``combine``, a dict-literal merge source, raw-path writes, a union member
  at the wrong key), and what a strict pydantic schema catches at runtime.

Wave-2 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

import heapq
import itertools

import pydantic
from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf

type Tweets = tuple[tuple[int, int], ...]
type Following = Map[int, bool]
type User = Map[str, Tweets | Following]
type State = Map[int, User]

FEED = 10

# tf.at(State) is untyped - Lens[Any, Any] (a ``type`` alias is a TypeAliasType,
# not a type[T], and mypy cannot unwrap it) - so the root lens is annotated.
ROOT: tf.Lens[State, State] = tf.at()


def lens_tweets(uid: int) -> tf.Lens[State, Tweets | Following]:
    return ROOT / uid / "tweets"


def lens_following(uid: int) -> tf.Lens[State, Tweets | Following]:
    return ROOT / uid / "following"


def _append(d: Tweets, s: Tweets) -> Tweets:
    """merge_with collision rule for "tweets": append, keep the 10 most recent."""
    return (*d, *s)[-FEED:]


class Twitter:
    def __init__(self) -> None:
        self.state: State = Map()
        self._clock = 0  # global post order; not queryable state, so a plain int

    def _tweets(self, uid: int) -> Tweets:
        v = tf.get(self.state, lens_tweets(uid), ())
        assert isinstance(v, tuple)  # a Map value type is one union for all keys
        return v

    def _following(self, uid: int) -> Following:
        v = tf.get(self.state, lens_following(uid), Map())
        assert isinstance(v, Map)
        return v

    def postTweet(self, userId: int, tweetId: int) -> None:
        self._clock += 1
        # Map(...) at every level: merge places a missing subtree untouched.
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
        # A raw path: ROOT / uid / "following" focuses the union, which has no
        # typed key step below it.
        self.state = tf.unset(self.state, [followerId, "following", followeeId])


# -- test helpers ----------------------------------------------------------------

STATE = pydantic.TypeAdapter(State)


def valid(state: State) -> bool:
    """Strict pydantic validation of the whole state (no coercion, Map required)."""
    try:
        STATE.validate_python(state, strict=True)
    except pydantic.ValidationError:
        return False
    return True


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


def small_state() -> State:
    tw = Twitter()
    tw.postTweet(1, 100)
    tw.postTweet(1, 101)
    tw.follow(1, 2)
    assert valid(tw.state)
    return tw.state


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
    assert valid(tw.state)


def test_unknown_users_and_noop_unfollows() -> None:
    tw = Twitter()
    assert tw.getNewsFeed(42) == []
    before = tw.state
    tw.unfollow(3, 4)  # unknown follower: unset of a missing path
    assert tw.state is before
    tw.follow(3, 4)
    s = tw.state
    tw.unfollow(3, 5)  # not followed
    assert tw.state == s
    assert tw.getNewsFeed(3) == []  # following someone who never posted


def test_feed_interleaves_by_recency_and_each_user_keeps_ten() -> None:
    tw = Twitter()
    for i in range(15):
        tw.postTweet(1 + i % 2, i)  # tweet id 0 is ordinary
    tw.follow(1, 2)
    assert tw.getNewsFeed(1) == list(range(14, 4, -1))
    assert tw.getNewsFeed(2) == [13, 11, 9, 7, 5, 3, 1]
    assert len(tf.get(tw.state, [1, "tweets"])) == 8
    for i in range(15, 30):
        tw.postTweet(1, i)
    assert len(tf.get(tw.state, [1, "tweets"])) == FEED  # capped by _append
    assert tw.getNewsFeed(1) == list(range(29, 19, -1))


def test_follow_creates_the_user_and_a_later_post_keeps_following() -> None:
    tw = Twitter()
    tw.follow(1, 2)
    tw.follow(1, 2)  # idempotent
    assert tw.state == Map({1: Map(following=Map({2: True}))})
    tw.postTweet(1, 10)
    assert tf.get(tw.state, [1]) == Map(following=Map({2: True}), tweets=((1, 10),))
    tw.follow(1, 1)  # self-follow does not duplicate own tweets
    assert tw.getNewsFeed(1) == [10]
    assert valid(tw.state)


def test_an_old_snapshot_is_a_working_timeline() -> None:
    tw = Twitter()
    tw.postTweet(1, 1)
    snap = tw.state
    tw.postTweet(1, 2)
    tw.state = snap
    assert tw.getNewsFeed(1) == [1]


# Typed state: can a wrong-typed value reach state with mypy green?


def test_a_combine_returning_the_wrong_shape_passes_mypy() -> None:
    # combine is Callable[[Any, Any], Any]: nothing checks its result.
    good = small_state()
    src = Map({1: Map(tweets=((9, 102),))})
    as_list = tf.merge_with(good, src, combine=lambda d, s: [*d, *s])
    assert isinstance(tf.get(as_list, [1, "tweets"]), list) and not valid(as_list)
    flattened = tf.merge_with(good, src, combine=lambda d, s: d + s[0])
    assert tf.get(flattened, [1, "tweets"])[-2:] == (9, 102) and not valid(flattened)


def test_a_dict_literal_merge_source_lands_as_a_dict() -> None:
    # merge's sources are typed ``object``; a missing uid gets the dict verbatim.
    b = tf.merge(small_state(), {7: {"following": {1: True}}})
    assert type(tf.get(b, [7])) is dict and tf.get(b, [7]) != Map(following=Map({1: True}))
    assert not valid(b)


def test_the_typed_lens_lets_a_union_member_land_at_the_wrong_key() -> None:
    # The lens's focus is the union, and so is the pydantic schema: neither
    # can say "tweets" holds Tweets and "following" holds Following.
    good = small_state()
    c = tf.set_(good, lens_following(1), tf.get(good, lens_tweets(1)))
    assert isinstance(tf.get(c, [1, "following"]), tuple)
    assert valid(c)  # NOT caught


def test_the_typed_lens_rejects_a_value_outside_the_union_statically() -> None:
    # The ignore is REQUIRED: mypy --strict warns on unused ignores, so this
    # line fails `task check` if mypy stops catching it. mypy reports it as
    # "Cannot infer value of type parameter" [misc], not a named type mismatch.
    d = tf.set_(small_state(), lens_tweets(1), "oops")  # type: ignore[misc]
    assert not valid(d)


def test_raw_path_writes_accept_anything() -> None:
    good = small_state()
    pair = tf.get(good, [1, "tweets", 0])  # Any: one (time, id) pair
    e = tf.set_(good, [1, "tweets"], pair)
    assert tf.get(e, [1, "tweets"]) == (1, 100) and not valid(e)
    assert not valid(tf.set_(good, [1, "tweets"], "oops"))
    assert valid(good)  # persistence: none of the above touched it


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
    assert valid(a.state)  # the whole-state schema check, as a runtime .check would be used
