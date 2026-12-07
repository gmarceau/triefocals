"""LeetCode 1268. Search Suggestions System - a trie built by merge_with.

Given ``products`` and a ``searchWord``, after each typed character return
the (up to 3) lexicographically smallest products starting with the prefix
typed so far.

What this shows:

- ``tf.merge_with(dest, source, combine=...)`` as a one-call deep editor: the
  SOURCE's shape says where to write (here, every prefix node of a product)
  and ``combine`` says how colliding leaves merge (here, sorted union capped
  at 3). Inserting a product is one op, O(len(product)) node copies, no loop
  of path writes.
- Why not plain ``tf.merge``: its collision rule is fixed by family, and a
  tuple leaf is a sequence, merged index by index. A custom leaf rule needs
  ``merge_with``.
- Single-character data keys as ``/`` key steps (``tf.get(node, tf.at / c,
  None)``): ``/`` is one exact key, never parsed, while a bare string path is
  parsed, and a key like ``"."`` is path syntax.
- ``tf.get(..., default)`` as "child or stop" in the query walk.

The trie: an ``immutables.Map`` root; a node has ``'words'`` (the 3 smallest
products under that prefix, capped at construction) plus one key per next
character. Structural keys are multi-character, so they never collide with
the single-character child keys. Nodes below the root are plain dicts: merge
places a subtree new to the destination as the source spelled it, and
triefocals ops read both families alike.

Worked example, the product "mo" (prefixes "m" and "mo"):

    >>> shape("mo")
    {'m': {'o': {'words': ('mo',)}, 'words': ('mo',)}}
    >>> trie = insert(Map(), "mo")
    >>> tf.get(trie, ["m", "words"]), tf.get(trie, ["m", "o", "words"])
    (('mo',), ('mo',))
    >>> tf.has(trie, "words")  # the root (empty prefix) keeps no suggestions
    False
    >>> trie = insert(trie, "my")
    >>> tf.get(trie, ["m", "words"])  # combine: sorted union
    ('mo', 'my')
    >>> trie = insert(trie, "mb")
    >>> tf.get(trie, ["m", "words"])
    ('mb', 'mo', 'my')
    >>> trie = insert(trie, "mz")
    >>> tf.get(trie, ["m", "words"])  # capped AT CONSTRUCTION: 'mz' never stored
    ('mb', 'mo', 'my')

Wave-1 friction notes and findings for this problem: examples/leetcode/FINDINGS.md.
"""

from __future__ import annotations

import doctest
import sys
from collections.abc import Mapping
from typing import Any

from hypothesis import given, settings
from hypothesis import strategies as st
from immutables import Map

import triefocals as tf

# Honest node type: the root is a Map, nodes merged in below it are dicts.
Node = Mapping[str, Any]


def _cap3(d: Any, s: Any) -> tuple[str, ...]:
    """merge_with collision rule: sorted union of two words tuples, capped at 3."""
    return tuple(sorted(set(d) | set(s)))[:3]


def shape(product: str) -> dict[str, Any]:
    """A nested-dict edit shaped like one product.

    Every prefix node gets ``product`` in its 'words' leaf; each character
    becomes a child key. The root (empty prefix) gets no 'words' key.
    """
    node: dict[str, Any] = {"words": (product,)}
    for c in reversed(product[1:]):
        node = {c: node, "words": (product,)}
    return {product[0]: node}


def insert(trie: Node, product: str) -> Node:
    """Return a new trie with ``product`` added under every one of its prefixes."""
    return tf.merge_with(trie, shape(product), combine=_cap3)


class Solution:
    def suggestedProducts(self, products: list[str], searchWord: str) -> list[list[str]]:
        trie: Node = Map()
        for p in products:
            trie = insert(trie, p)

        result: list[list[str]] = []
        node: Node | None = trie
        for c in searchWord:
            node = None if node is None else tf.get(node, tf.at / c, None)
            result.append([] if node is None else list(tf.get(node, "words")))
        return result


def brute(products: list[str], word: str) -> list[list[str]]:
    srt = sorted(products)
    return [[p for p in srt if p.startswith(word[: i + 1])][:3] for i in range(len(word))]


def suggest(products: list[str], word: str) -> list[list[str]]:
    return Solution().suggestedProducts(products, word)


def test_module_doctest_is_true() -> None:
    result = doctest.testmod(sys.modules[__name__])
    assert result.attempted > 0 and result.failed == 0


def test_official_examples() -> None:
    assert suggest(["mobile", "mouse", "moneypot", "monitor", "mousepad"], "mouse") == [
        ["mobile", "moneypot", "monitor"],
        ["mobile", "moneypot", "monitor"],
        ["mouse", "mousepad"],
        ["mouse", "mousepad"],
        ["mouse", "mousepad"],
    ]
    assert suggest(["havana"], "havana") == [["havana"]] * 6


def test_no_product_shares_the_first_letter() -> None:
    assert suggest(["apple", "banana"], "cat") == [[], [], []]


def test_a_dead_prefix_stays_dead() -> None:
    assert suggest(["bags", "baggage", "banner", "box", "cloths"], "bags") == [
        ["baggage", "bags", "banner"],
        ["baggage", "bags", "banner"],
        ["baggage", "bags"],
        ["bags"],
    ]
    assert suggest(["abc"], "abx") == [["abc"], ["abc"], []]


def test_path_syntax_characters_are_plain_keys() -> None:
    # "." and "[" are path syntax in a raw string path; a / key step is literal.
    assert suggest(["a.b", "a[0]", "ab"], "a.b") == [["a.b", "a[0]", "ab"], ["a.b"], ["a.b"]]
    assert suggest(["a[0]"], "a[0]") == [["a[0]"]] * 4


def test_search_word_longer_than_every_product() -> None:
    assert suggest(["a", "ab"], "abc") == [["a", "ab"], ["ab"], []]


def test_only_the_three_smallest_whatever_the_insertion_order() -> None:
    assert suggest(["e", "d", "c", "b", "a"], "a") == [["a"]]
    assert suggest(["ad", "ac", "ab", "aa", "ae"], "a") == [["aa", "ab", "ac"]]


def test_constraint_sized_3000_char_product() -> None:
    # A 3000-deep trie: merge and the one-token query walk use no recursion.
    long_word = "z" * 3000
    out = suggest([long_word, "zy"], long_word)
    assert out[0] == ["zy", long_word]
    assert all(row == [long_word] for row in out[1:])


_words = st.text(alphabet="abc", min_size=1, max_size=5)


@settings(max_examples=200, deadline=None, derandomize=True)
@given(st.lists(_words, min_size=1, max_size=12, unique=True), st.text(alphabet="abc", min_size=1, max_size=6))
def test_matches_brute_force(products: list[str], word: str) -> None:
    assert suggest(products, word) == brute(products, word)
