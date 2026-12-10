"""Every relative link in README.md and docs/**/*.md points at a file and a heading that exist."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("**/*.md"))]
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`[^`\n]*`")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*$", re.MULTILINE)
EXTERNAL = re.compile(r"^[a-z][a-z0-9+.-]*:")


def _rel(doc: Path) -> str:
    return doc.relative_to(ROOT).as_posix()


def _anchors(doc: Path) -> set[str]:
    """The heading anchors of a page, as GitHub generates them."""
    anchors: set[str] = set()
    for title in HEADING.findall(FENCE.sub("", doc.read_text())):
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        n = 0
        anchor = slug
        while anchor in anchors:
            n += 1
            anchor = f"{slug}-{n}"
        anchors.add(anchor)
    return anchors


def _links(doc: Path) -> list[tuple[int, str]]:
    text = FENCE.sub(lambda m: "\n" * m.group().count("\n"), doc.read_text())
    text = INLINE_CODE.sub("", text)
    return [
        (text.count("\n", 0, m.start()) + 1, m.group(1))
        for m in LINK.finditer(text)
        if not EXTERNAL.match(m.group(1))
    ]


def test_links_found() -> None:
    assert any(_links(doc) for doc in DOCS)


@pytest.mark.parametrize(
    ("doc", "target"),
    [
        pytest.param(doc, target, id=f"{_rel(doc)}:line{line}:{target}")
        for doc in DOCS
        for line, target in _links(doc)
    ],
)
def test_link_resolves(doc: Path, target: str) -> None:
    path, _, anchor = target.partition("#")
    page = (doc.parent / path).resolve() if path else doc
    assert page.exists(), f"{_rel(doc)} links to missing file {path}"
    if anchor:
        assert page.suffix == ".md", f"{_rel(doc)} links to an anchor in non-markdown {path}"
        assert anchor in _anchors(page), f"{_rel(doc)} links to missing heading #{anchor} in {path}"


def test_every_cheat_sheet_entry_ends_with_a_see_link() -> None:
    readme = FENCE.sub("", (ROOT / "README.md").read_text())
    sheet = readme.split("\n## Cheat sheet\n", 1)[1].split("\n## ", 1)[0]
    entries = sheet.split("\n### ")[1:]
    assert entries
    for entry in entries:
        title, _, body = entry.partition("\n")
        last = body.strip().split("\n\n")[-1]
        assert re.search(r"\bSee \[[^\]]*\]\(docs/", last), f"README entry {title!r} has no closing See link"


@pytest.mark.parametrize("index", ["README.md", "docs/index.md"])
def test_every_guide_page_is_listed_in_reading_order(index: str) -> None:
    doc = ROOT / index
    pages = sorted(p.name for p in (ROOT / "docs" / "guide").glob("*.md"))
    text = doc.read_text()
    listed = re.findall(r"^\d+\. \[[^\]]*\]\((?:docs/)?guide/([^)#]+)\)", text, re.MULTILINE)
    assert listed == pages, f"{index} does not list every guide page, in order"
    if index == "docs/index.md":
        for other in sorted((ROOT / "docs").glob("*.md")):
            if other.name not in {"index.md", "readme-voice.md"}:
                assert f"]({other.name})" in text, f"docs/index.md does not list {other.name}"


@pytest.mark.parametrize("page", sorted((ROOT / "docs" / "guide").glob("*.md")), ids=_rel)
def test_guide_page_links_to_the_next(page: Path) -> None:
    pages = sorted((ROOT / "docs" / "guide").glob("*.md"))
    following = pages[pages.index(page) + 1 :]
    nexts = re.findall(r"^Next: \[[^\]]*\]\(([^)]+)\)\.$", page.read_text(), re.MULTILINE)
    assert nexts == [p.name for p in following[:1]]
