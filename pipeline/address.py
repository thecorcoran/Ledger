"""The site's public address. It follows docs/CNAME, which GitHub writes when a domain is connected."""

import re
from pathlib import Path
from typing import Optional

DOCS = Path(__file__).resolve().parent.parent / "docs"
FIRST_ADDRESS = "https://thecorcoran.github.io/Ledger"


def site_url(docs: Optional[Path] = None) -> str:
    """Returns the address with no slash at the end."""
    f = (docs or DOCS) / "CNAME"
    name = f.read_text(encoding="utf-8").strip().lower() if f.exists() else ""
    return f"https://{name}" if re.match(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$", name) else FIRST_ADDRESS


def update_links(docs: Path) -> int:
    """Moves links in already built pages and calendars to the current address."""
    new = site_url(docs)
    if new == FIRST_ADDRESS:
        return 0
    changed = 0
    for f in docs.rglob("*"):
        if f.suffix not in (".html", ".ics", ".json"):
            continue
        with open(f, encoding="utf-8", newline="") as h:
            old = h.read()
        text = old.replace(FIRST_ADDRESS, new).replace(FIRST_ADDRESS.replace("https:", "webcal:"), new.replace("https:", "webcal:"))
        if text != old:
            with open(f, "w", encoding="utf-8", newline="") as h:
                h.write(text)
            changed += 1
    return changed
