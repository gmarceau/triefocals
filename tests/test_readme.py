"""Execute every ```python block of README.md and docs/**/*.md, each in a fresh namespace."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = [ROOT / "README.md", *sorted((ROOT / "docs").glob("**/*.md"))]
# Pages that may have no code to run: the index is only links, the
# persistent-data page is one paragraph, and the API page is generated from
# the docstrings when the site is built.
MAY_LACK_CODE = {"docs/index.md", "docs/guide/01-persistent-data.md", "docs/api.md"}
BLOCK = re.compile(r"^```python\n(.*?)^```", re.MULTILINE | re.DOTALL)


def _rel(doc: Path) -> str:
    return doc.relative_to(ROOT).as_posix()


def _blocks(doc: Path) -> list[tuple[int, str]]:
    text = doc.read_text()
    return [(text.count("\n", 0, m.start()) + 1, m.group(1)) for m in BLOCK.finditer(text)]


def test_docs_found() -> None:
    assert len(DOCS) > 1


CODE_DOCS = [d for d in DOCS if _rel(d) not in MAY_LACK_CODE]


@pytest.mark.parametrize("doc", CODE_DOCS, ids=[_rel(d) for d in CODE_DOCS])
def test_doc_has_python_blocks(doc: Path) -> None:
    assert _blocks(doc)


@pytest.mark.parametrize(
    ("doc", "line", "code"),
    [
        pytest.param(doc, line, code, id=f"{_rel(doc)}:line{line}")
        for doc in DOCS
        for line, code in _blocks(doc)
    ],
)
def test_doc_block(doc: Path, line: int, code: str) -> None:
    namespace: dict[str, object] = {"__name__": f"{doc.stem}_line{line}"}
    exec(compile(code, f"{doc}:{line}", "exec"), namespace)
