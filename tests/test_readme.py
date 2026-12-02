"""Execute every ```python block of README.md and the docs, each in a fresh namespace."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = [ROOT / "README.md", ROOT / "docs" / "differences-from-pydash.md"]
BLOCK = re.compile(r"^```python\n(.*?)^```", re.MULTILINE | re.DOTALL)


def _blocks(doc: Path) -> list[tuple[int, str]]:
    text = doc.read_text()
    return [(text.count("\n", 0, m.start()) + 1, m.group(1)) for m in BLOCK.finditer(text)]


@pytest.mark.parametrize("doc", DOCS, ids=[d.name for d in DOCS])
def test_doc_has_python_blocks(doc: Path) -> None:
    assert _blocks(doc)


@pytest.mark.parametrize(
    ("doc", "line", "code"),
    [
        pytest.param(doc, line, code, id=f"{doc.stem}:line{line}")
        for doc in DOCS
        for line, code in _blocks(doc)
    ],
)
def test_doc_block(doc: Path, line: int, code: str) -> None:
    namespace: dict[str, object] = {"__name__": f"{doc.stem}_line{line}"}
    exec(compile(code, f"{doc}:{line}", "exec"), namespace)
