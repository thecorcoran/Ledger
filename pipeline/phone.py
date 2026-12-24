"""Approving briefs from a phone. GitHub runs this; see .github/workflows/phone.yml.

ready    opens one issue for each finished brief that is waiting, with the full text in it
approve  runs when Jon replies "approve" to that issue: publishes exactly the text he was shown
build    rebuilds the public pages after an edit to content/, about.md or config/outcomes.yaml
"""

import hashlib
import json
import os
import re
import subprocess
import sys
from typing import Any, Dict, Optional, Tuple

from pipeline import content
from pipeline.address import update_links
from pipeline.clock import today
from pipeline.export import DOCS_DIR, SNAPSHOT, write_written_pages

LABEL = "ready to approve"
MARK = re.compile(r"<!-- ledger ([a-z0-9-]+) ([0-9a-f]{16}) -->")


def fingerprint(slug: str) -> str:
    return hashlib.sha256((content.BRIEFS / f"{slug}.md").read_bytes()).hexdigest()[:16]


def says_approve(comment: str) -> bool:
    """True only when the first line is the word approve or approved, alone."""
    first = next((ln for ln in (comment or "").splitlines() if ln.strip()), "")
    return first.strip().strip(".!\"'").lower() in ("approve", "approved")


def read_mark(body: str) -> Tuple[Optional[str], Optional[str]]:
    m = MARK.search(body or "")
    return (m[1], m[2]) if m else (None, None)


def issue_text(b: Dict[str, Any], repo: str) -> str:
    sources = "\n".join(f"- [{s['label']}]({s['url']}){': ' + s['note'] if s.get('note') else ''}" for s in b["sources"])
    due = b.get("comment_deadline_text") or b.get("comment_deadline")
    return f"""Reply **approve** to publish this. The site updates a few minutes later.
To change it first, [edit the text](https://github.com/{repo}/edit/main/content/briefs/{b['slug']}.md). You will get a new issue with the new text.

---

# {b['title']}

**{b['body']}**{f' | Comments due: {due}' if due else ''}

{f"**The ask:** {b['ask']}" if b.get('ask') else ''}

{b['markdown']}

## Sources

{sources}

<!-- ledger {b['slug']} {fingerprint(b['slug'])} -->
"""


def gh(*args: str, text: Optional[str] = None) -> str:
    return subprocess.run(["gh", *args], input=text, capture_output=True, text=True, check=True).stdout


def ready() -> None:
    repo, owner = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_REPOSITORY_OWNER"]
    subprocess.run(["gh", "label", "create", LABEL, "--force", "--color", "7A2A24"], check=True)
    waiting = {b["slug"]: b for b in content.waiting() if not content.problems(b)}
    shown = set()
    for i in json.loads(gh("issue", "list", "--label", LABEL, "--state", "open", "--limit", "100", "--json", "number,body")):
        slug, mark = read_mark(i["body"])
        if slug in waiting and mark == fingerprint(slug):
            shown.add(slug)
        else:
            gh("issue", "close", str(i["number"]), "--comment", "This text has changed or is already handled, so this issue is closed.")
    for slug, b in waiting.items():
        if slug not in shown:
            gh("issue", "create", "--title", f"Approve? {b['title']}", "--label", LABEL, "--assignee", owner, "--body-file", "-", text=issue_text(b, repo))


def approve(body: str, comment: str) -> str:
    """Approves one brief. Raises ValueError with a plain reason if it can't."""
    if not says_approve(comment):
        raise ValueError("To publish, reply with just the word approve.")
    slug, mark = read_mark(body)
    if not slug or not (content.BRIEFS / f"{slug}.md").exists():
        raise ValueError("This issue does not match a brief.")
    if fingerprint(slug) != mark:
        raise ValueError("The brief changed after this issue was opened, so I did not publish it. Look for the newer issue.")
    content.approve_written(slug)
    return slug


def build() -> None:
    write_written_pages([DOCS_DIR], json.loads(SNAPSHOT.read_text(encoding="utf-8")), today())
    update_links(DOCS_DIR)


def main() -> None:
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step == "ready":
        ready()
    elif step == "build":
        build()
    elif step == "approve":
        try:
            approve(os.environ.get("ISSUE_BODY", ""), os.environ.get("COMMENT", ""))
        except ValueError as e:
            print(e)
            sys.exit(3)
        build()
    else:
        sys.exit("Use: ready, approve or build")


if __name__ == "__main__":
    main()
