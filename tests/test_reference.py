"""docs/reference.md mentions every public name.

A name added to ``triefocals.__all__``, to ``triefocals.testing.__all__``, to the
``Map`` methods of ``triefocals.patch``, or to the public methods of ``Lens`` and
``Focus`` fails here until the quick reference has an entry for it. A mention is
an inline code span outside the fenced blocks: the entries, not the example.
"""

import re
from pathlib import Path

import pytest

import triefocals
import triefocals.patch
import triefocals.testing
from triefocals import Focus, Lens

REFERENCE = Path(__file__).resolve().parent.parent / "docs" / "reference.md"
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`([^`\n]+)`")


def _spans(text: str) -> list[str]:
    return INLINE_CODE.findall(FENCE.sub("", text))


def _mentioned(spans: list[str], name: str, *, method: bool, called: bool) -> bool:
    """``name`` appears in a code span: after a dot for a method, at the start of a
    word otherwise, and followed by ``(`` when it is something you call (so the
    parameter ``path`` is not a mention of the function ``path``)."""
    before = r"\." if method else r"(?<![\w.])"
    after = r"\(" if called else r"\b"
    pattern = re.compile(before + re.escape(name) + after)
    return any(pattern.search(span) for span in spans)


def _is_called(obj: object) -> bool:
    """A function or method, as opposed to a class, a type alias, or the ``at`` object
    (which is also spelled ``at[T]`` and ``at / k``)."""
    at: object = triefocals.at
    return callable(obj) and not isinstance(obj, type) and obj is not at


def _module_names() -> list[tuple[str, bool, bool]]:
    return [
        (name, False, _is_called(getattr(module, name)))
        for module in (triefocals, triefocals.testing)
        for name in module.__all__
    ]


def _method_names() -> list[tuple[str, bool, bool]]:
    names = {
        name: callable(getattr(cls, name))
        for cls in (Lens, Focus)
        for name in vars(cls)
        if not name.startswith("_")
    }
    names.update(dict.fromkeys(triefocals.patch.METHODS, True))
    return [(name, True, called) for name, called in sorted(names.items())]


NAMES = _module_names() + _method_names()


def test_names_found() -> None:
    found = {name for name, _, _ in NAMES}
    assert {"get", "set_", "at", "check_laws", "field", "merge_with", "obj", "set_path"} <= found


@pytest.mark.parametrize(
    ("name", "method", "called"),
    [pytest.param(*n, id=("." if n[1] else "") + n[0]) for n in NAMES],
)
def test_reference_mentions(name: str, method: bool, called: bool) -> None:
    assert _mentioned(_spans(REFERENCE.read_text()), name, method=method, called=called), (
        f"docs/reference.md has no entry for {'.' if method else ''}{name}"
    )


def test_a_missing_name_is_noticed() -> None:
    spans = _spans("`get(obj, path)` reads, and `lens.get(obj)` too.\n```python\npath('a')\n```\n")
    assert _mentioned(spans, "get", method=False, called=True)
    assert _mentioned(spans, "get", method=True, called=True)
    assert not _mentioned(spans, "path", method=False, called=True)  # a parameter, and a fenced block
    assert not _mentioned(spans, "set_", method=False, called=True)
    assert not _mentioned(spans, "ge", method=False, called=False)
