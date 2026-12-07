"""LeetCode 355. Design Twitter - posts, follows and feeds in one typed Map.

Users post tweets, follow and unfollow each other; ``getNewsFeed(u)`` returns
the 10 most recent tweet ids by ``u`` and everyone ``u`` follows.

State, one ``immutables.Map``::

    State     = Map[int uid -> User]
    User      = Map[str, Tweets | Following]      # keys "tweets", "following"
    Tweets    = tuple[tuple[int time, int tweetId], ...]   # oldest first, <= 10
    Following = Map[int followee -> bool]          # a Map used as a set

What this shows:

- A value-bound focus from a PEP 695 alias root: ``at(self.state) / uid`` is
  a ``Focus[State, User]``, typed from the attribute's declared type.
  ``tf.at[State]`` on a ``type`` alias is untyped (mypy cannot unwrap a
  TypeAliasType to ``type[T]``), so the lens version needed an annotated
  ``ROOT`` constant; the focus does not.
- ``merge_with`` *at the focus* as create-or-append in one call:
  ``(at(state) / uid).merge_with(Map(tweets=((t, tid),)), combine=_append)``.
  A missing user (or missing ``"tweets"``) gets the source placed as-is, an
  existing tuple is handed to ``combine`` (which also caps it at 10). The
  source is typed ``User``, so it needs no ``{uid: ...}`` wrapper and a dict
  literal there is a mypy error.
- ``.merge`` at the focus to follow (creates the follower and the
  ``"following"`` Map as needed) and ``.unset()`` to unfollow (a missing
  path is a no-op - exactly LeetCode's semantics).
- The value type is one union ``Tweets | Following`` for all of a User's
  keys: reads narrow with ``isinstance``, and the unfollow step below the
  union is a raw ``//`` path (untyped, keeping the root type).
- How far static typing goes, as tests: which wrong-typed writes mypy catches
  (a value outside the focus type, a dict-literal source on a focus merge),
  which slip through (a wrong ``combine``, a dict-literal source on the root
  ``tf.merge``, raw-path writes, a union member at the wrong key), and what a
  strict pydantic schema catches at runtime.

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
from triefocals import at

type Tweets = tuple[tuple[int, int], ...]
type Following = Map[int, bool]
type User = Map[str, Tweets | Following]
type State = Map[int, User]

FEED = 10

def _append(d: Tweets, s: Tweets) -> Tweets:
    """merge_with collision rule for "tweets": append, keep the 10 most recent."""
    return (*d, *s)[-FEED:]


class Twitter:
    def __init__(self) -> None:
        self.state: State = Map()
        self._clock = 0  # global post order; not queryable state, so a plain int

    def _tweets(self, uid: int) -> Tweets:
        v = (at(self.state) / uid / "tweets").get(())
        assert isinstance(v, tuple)  # a Map value type is one union for all keys
        return v

    def _following(self, uid: int) -> Following:
        v = (at(self.state) / uid / "following").get(Map())
        assert isinstance(v, Map)
        return v

    def postTweet(self, userId: int, tweetId: int) -> None:
        self._clock += 1
        user = at(self.state) / userId
        self.state = user.merge_with(Map(tweets=((self._clock, tweetId),)), combine=_append)

    def getNewsFeed(self, userId: int) -> list[int]:
        uids = {userId, *self._following(userId)}
        newest_first = (reversed(self._tweets(u)) for u in uids)
        merged = heapq.merge(*newest_first, reverse=True)
        return [tid for _, tid in itertools.islice(merged, FEED)]

    def follow(self, followerId: int, followeeId: int) -> None:
        self.state = (at(self.state) / followerId).merge(Map(following=Map({followeeId: True})))

    def unfollow(self, followerId: int, followeeId: int) -> None:
        # A raw path: at(state) / uid / "following" focuses the union, which has
        # no typed key step below it.
        self.state = (at(self.state) / followerId // ["following", followeeId]).unset()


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
    # The root tf.merge types its sources ``object``; a missing uid gets the
    # dict verbatim.
    b = tf.merge(small_state(), {7: {"following": {1: True}}})
    assert type(tf.get(b, [7])) is dict and tf.get(b, [7]) != Map(following=Map({1: True}))
    assert not valid(b)


def test_a_focus_merge_rejects_a_dict_literal_source_statically() -> None:
    # The same pitfall at a focus: sources are typed as the focus (User), so the
    # ignore is REQUIRED (mypy --strict warns on unused ignores).
    b = (at(small_state()) / 7).merge({"following": Map({1: True})})  # type: ignore[arg-type]
    assert type(tf.get(b, [7])) is dict and not valid(b)


def test_the_typed_focus_lets_a_union_member_land_at_the_wrong_key() -> None:
    # The focus type is the union, and so is the pydantic schema: neither can
    # say "tweets" holds Tweets and "following" holds Following.
    good = small_state()
    c = (at(good) / 1 / "following").set((at(good) / 1 / "tweets").get())
    assert isinstance(tf.get(c, [1, "following"]), tuple)
    assert valid(c)  # NOT caught


def test_the_typed_focus_rejects_a_value_outside_the_union_statically() -> None:
    # The ignore is REQUIRED: mypy --strict warns on unused ignores, so this
    # line fails `task check` if mypy stops catching it.
    d = (at(small_state()) / 1 / "tweets").set("oops")  # type: ignore[arg-type]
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
