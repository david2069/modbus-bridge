"""MkDocs hook: make the repo's own links work on the docs site.

README.md and INSTALL.md live at the repo root and are brought into the site as
index.md and install.md. Links to them become links to those pages; links to
other files outside docs/ (LICENSE, source files) go to the file on GitHub.
"""

import posixpath
import re
from typing import Any

REPO = "https://github.com/david2069/modbus-bridge/blob/main/"
PAGES = {"README.md": "index.md", "INSTALL.md": "install.md"}
LINK = re.compile(r"(\]\()([^)\s]+)(\))")


def on_page_markdown(markdown: str, page: Any, **_: Any) -> str:
    here = posixpath.dirname(page.file.src_uri)  # folder of the page, inside docs/

    def fix(match: re.Match[str]) -> str:
        target = match.group(2)
        if re.match(r"^[a-z]+:|^#|^/", target):
            return match.group(0)
        path, hash_, fragment = target.partition("#")
        in_repo = posixpath.normpath(posixpath.join("docs", here, path))
        if in_repo.startswith("docs/"):
            return match.group(0)
        if in_repo in PAGES:
            page_path = posixpath.relpath(PAGES[in_repo], here or ".")
            return f"{match.group(1)}{page_path}{hash_}{fragment}{match.group(3)}"
        return f"{match.group(1)}{REPO}{in_repo}{hash_}{fragment}{match.group(3)}"

    return LINK.sub(fix, markdown)
