"""MkDocs hooks: README.md is the site's home page.

README.md is written for GitHub, at the repository root, and stays the single
source of the home page. MkDocs wants the home page at docs/index.md, which on
GitHub is the short reading-order page for someone browsing docs/. So the site
renders the README in that page's place, with its links re-based from the
repository root to docs/.
"""

import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
REPO_BLOB = "https://github.com/gmarceau/triefocals/blob/main/"
FENCE = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
LINK = re.compile(r"(\]\()([^)\s]+)(\))")
EXTERNAL = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|#)")


def _rebase(target: str) -> str:
    """A README link target, as it must read from docs/index.md."""
    if EXTERNAL.match(target):
        return target
    if target.startswith("docs/"):
        return target.removeprefix("docs/")
    return REPO_BLOB + target  # a file outside docs/ (LICENSE): link to it on GitHub


def _home(readme: str) -> str:
    out: list[str] = []
    last = 0
    for fence in FENCE.finditer(readme):  # code blocks are left as they are
        out.append(LINK.sub(lambda m: m[1] + _rebase(m[2]) + m[3], readme[last : fence.start()]))
        out.append(fence.group())
        last = fence.end()
    out.append(LINK.sub(lambda m: m[1] + _rebase(m[2]) + m[3], readme[last:]))
    return "".join(out)


def on_page_read_source(page: Any, config: Any) -> str | None:
    if page.file.src_uri != "index.md":
        return None
    return _home((ROOT / "README.md").read_text(encoding="utf-8"))
