"""Every public name has a docstring that the API reference can render.

The API page (docs/api.md) is generated from the docstrings, so a public name
without one is a hole in the page. For each public name this checks that:

* it has a docstring that opens with a one-line summary;
* every ```python block in the docstring runs, in a fresh namespace;
* every link to a guide page points at a file and a heading that exist (the
  docs build rewrites these links, but does not check their anchors);
* docs/api.md has a place for it.

The public names are ``triefocals.__all__``, ``triefocals.testing.__all__``, the
``Map`` methods of ``triefocals.patch``, and the public methods and operators of
``Lens``, ``Focus`` and ``at``.
"""

import ast
import inspect
import re
import textwrap
from pathlib import Path

import pytest

import triefocals
import triefocals.patch
import triefocals.testing
from triefocals import Focus, Lens

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
SRC = ROOT / "src" / "triefocals"
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
FENCED = re.compile(r"^\s*```.*?^\s*```", re.MULTILINE | re.DOTALL)
INLINE_CODE = re.compile(r"`[^`]*`")
LINK = re.compile(r"\]\(([^)\s]+)\)")
HEADING = re.compile(r"^#{1,6}\s+(.*?)\s*$", re.MULTILINE)
EXTERNAL = re.compile(r"^[a-z][a-z0-9+.-]*:")
OPERATORS = ("__call__", "__getitem__", "__truediv__", "__floordiv__")


def _attribute_docs(path: Path, owner: str | None) -> dict[str, str]:
    """The string literal that follows each assignment, annotation or ``type``
    statement in a module (``owner`` is None) or in one of its classes: the
    docstring of a name that has no ``__doc__`` of its own."""
    tree = ast.parse(path.read_text())
    body: list[ast.stmt] = tree.body
    if owner is not None:
        body = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == owner).body
    docs: dict[str, str] = {}
    for stmt, after in zip(body, body[1:]):
        if isinstance(stmt, ast.TypeAlias):
            target: ast.expr = stmt.name
        elif isinstance(stmt, ast.AnnAssign):
            target = stmt.target
        else:
            continue
        is_doc = (
            isinstance(after, ast.Expr)
            and isinstance(after.value, ast.Constant)
            and isinstance(after.value.value, str)
        )
        if isinstance(target, ast.Name) and is_doc:
            assert isinstance(after, ast.Expr) and isinstance(after.value, ast.Constant)
            docs[target.id] = inspect.cleandoc(str(after.value.value))
    return docs


def _doc(obj: object) -> str:
    return inspect.cleandoc(getattr(obj, "__doc__", None) or "")


def _members(cls: type, label: str) -> dict[str, str]:
    """The docstrings of a class's public methods and of the operators it defines."""
    return {
        f"{label}.{name}": _doc(member)
        for name, member in vars(cls).items()
        if callable(member) and (not name.startswith("_") or name in OPERATORS)
    }


def _public() -> dict[str, str]:
    docs: dict[str, str] = {}
    at: object = triefocals.at
    for name in triefocals.__all__:
        obj: object = getattr(triefocals, name)
        if obj is at:
            docs[name] = _doc(type(obj))
            docs.update(_members(type(obj), name))
        elif name == "PathLike":  # a type alias has no __doc__
            docs[name] = _attribute_docs(SRC / "_paths.py", None).get(name, "")
        else:
            docs[name] = _doc(obj)
    for name in triefocals.testing.__all__:
        docs[f"testing.{name}"] = _doc(getattr(triefocals.testing, name))
    docs["testing"] = _doc(triefocals.testing)
    docs["patch"] = _doc(triefocals.patch)
    for name, method in triefocals.patch.METHODS.items():
        docs[f"patch.{name}"] = _doc(method)
    docs.update(_members(Lens, "Lens"))
    docs.update(_members(Focus, "Focus"))
    fields = _attribute_docs(SRC / "_focus.py", "Focus")
    for name in ("obj", "lens"):
        docs[f"Focus.{name}"] = fields.get(name, "")
    return docs


PUBLIC = _public()


def test_names_found() -> None:
    assert {"get", "at", "at.__call__", "PathLike", "Lens.field", "Lens.__truediv__"} <= set(PUBLIC)
    assert {"Focus.obj", "Focus.merge_with", "testing.check_laws", "patch.set_path"} <= set(PUBLIC)


@pytest.mark.parametrize("name", sorted(PUBLIC))
def test_has_a_docstring_with_a_summary_line(name: str) -> None:
    doc = PUBLIC[name]
    assert doc, f"{name} has no docstring"
    summary, _, rest = doc.partition("\n")
    assert summary.endswith("."), f"{name}: the summary line must be one sentence, ending with a period"
    assert not rest or rest.startswith("\n"), f"{name}: a blank line must follow the one-line summary"


def _blocks(doc: str) -> list[str]:
    """The ```python blocks of a docstring, whatever their indentation."""
    blocks: list[str] = []
    current: list[str] | None = None
    for line in doc.split("\n"):
        if current is None:
            if line.strip() == "```python":
                current = []
        elif line.strip() == "```":
            blocks.append(textwrap.dedent("\n".join(current)) + "\n")
            current = None
        else:
            current.append(line)
    return blocks


EXAMPLES = [
    pytest.param(name, code, id=f"{name}:{i}")
    for name in sorted(PUBLIC)
    for i, code in enumerate(_blocks(PUBLIC[name]))
]


def test_examples_found() -> None:
    assert len(EXAMPLES) > 20


@pytest.mark.parametrize(("name", "code"), EXAMPLES)
def test_example_runs(name: str, code: str) -> None:
    namespace: dict[str, object] = {"__name__": f"docstring_{name.replace('.', '_')}"}
    exec(compile(code, f"<docstring of {name}>", "exec"), namespace)


def _anchors(page: Path) -> set[str]:
    """The heading anchors of a page, as GitHub generates them."""
    anchors: set[str] = set()
    for title in HEADING.findall(FENCE.sub("", page.read_text())):
        slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
        n = 0
        anchor = slug
        while anchor in anchors:
            n += 1
            anchor = f"{slug}-{n}"
        anchors.add(anchor)
    return anchors


LINKS = [
    pytest.param(name, target, id=f"{name}:{target}")
    for name in sorted(PUBLIC)
    for target in LINK.findall(INLINE_CODE.sub("", " ".join(FENCED.sub("", PUBLIC[name]).split())))
    if not EXTERNAL.match(target)
]


def test_links_found() -> None:
    assert len(LINKS) > 20


@pytest.mark.parametrize(("name", "target"), LINKS)
def test_guide_link_resolves(name: str, target: str) -> None:
    """A docstring's links are relative to docs/, where the API page is built."""
    path, _, anchor = target.partition("#")
    page = (DOCS / path).resolve()
    assert page.is_file(), f"{name} links to missing file docs/{path}"
    if anchor:
        assert anchor in _anchors(page), f"{name} links to missing heading #{anchor} in docs/{path}"


def _api_identifiers() -> set[str]:
    return set(re.findall(r"^::: (\S+)$", (DOCS / "api.md").read_text(), re.MULTILINE))


@pytest.mark.parametrize("name", triefocals.__all__)
def test_api_page_renders(name: str) -> None:
    at: object = triefocals.at
    obj: object = getattr(triefocals, name)
    identifier = "triefocals._api._At" if obj is at else f"triefocals.{name}"
    assert identifier in _api_identifiers(), f"docs/api.md has no `::: {identifier}` for {name}"


def test_api_page_renders_the_submodules() -> None:
    assert {"triefocals.testing", "triefocals.patch"} <= _api_identifiers()
    members = set(re.findall(r"^\s+- (\w+)$", (DOCS / "api.md").read_text(), re.MULTILINE))
    assert set(triefocals.patch.METHODS) <= members
