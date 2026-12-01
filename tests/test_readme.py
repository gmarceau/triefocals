"""Execute every ```python block of README.md, each in a fresh namespace."""

import re
from pathlib import Path

import pytest

README = Path(__file__).resolve().parent.parent / "README.md"
BLOCK = re.compile(r"^```python\n(.*?)^```", re.MULTILINE | re.DOTALL)


def _blocks() -> list[tuple[int, str]]:
    text = README.read_text()
    return [(text.count("\n", 0, m.start()) + 1, m.group(1)) for m in BLOCK.finditer(text)]


def test_readme_has_python_blocks() -> None:
    assert _blocks()


@pytest.mark.parametrize(
    ("line", "code"), [pytest.param(line, code, id=f"line{line}") for line, code in _blocks()]
)
def test_readme_block(line: int, code: str) -> None:
    namespace: dict[str, object] = {"__name__": f"readme_line{line}"}
    exec(compile(code, f"{README}:{line}", "exec"), namespace)
