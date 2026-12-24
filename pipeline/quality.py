"""Checks that keep wrong or unsupported text off the public site.

Two levels:
- blocks_publication(): the site builder refuses these outright, approved or not.
- approval_problems(): the review page will not approve a brief until these are fixed.
"""

import re
from datetime import datetime
from typing import Dict, List, Optional

NEEDS_SOURCE = "NEEDS SOURCE"

# Sentences from the old keyword templates (removed Dec 2026). Any brief that still
# carries one was never written from its own packet.
CANNED_SENTENCES = (
    "assessment schedule requested by the conservation district",
    "it can assist farmers and rural landowners with voluntary soil conservation",
    "may shift local administrative practices relative to state or regional frameworks",
    "maintaining orderly, predictable local government operations is a sound goal",
    "fulfills required agency scheduling, updates obsolete program language",
    "creates 37 single-family residential homeownership lots",
    "narrows rural landowner autonomy by expanding hydrogeological review burdens",
    "narrows the usable yard, garden, and building space on private parcels",
    "narrows private parcel management by expanding stream buffers",
    "protects local municipal taxpayers by directing $376,415.00",
    "concentrates compliance costs on ordinary families and small builders",
    "does not significantly engage the core policy principles of loretta's ledger",
    "possible ask (performance review sunset)",
)


def _plain(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text or "", flags=re.DOTALL)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = text.replace("’", "'").replace("**", "")
    # The old generator dropped definitions into the middle of sentences.
    text = re.sub(r"\((?:a|an) (?:local law|formal policy|fee charged|shared contract)[^)]*\)", "", text)
    return re.sub(r"\s+", " ", text).lower()


def is_canned(markdown: Optional[str]) -> bool:
    """True when a brief contains text from the old keyword templates."""
    plain = _plain(markdown or "")
    return any(s in plain for s in CANNED_SENTENCES)


def blocks_publication(markdown: Optional[str]) -> List[str]:
    """Reasons a brief must never be published, whoever approved it."""
    problems = []
    if not (markdown or "").strip():
        problems.append("The brief is empty.")
    if is_canned(markdown):
        problems.append("It contains old template text that was not written from this item's documents.")
    if NEEDS_SOURCE in (markdown or ""):
        problems.append(f"Some parts are still marked {NEEDS_SOURCE}.")
    return problems


def section(markdown: str, name: str) -> str:
    m = re.search(rf"^## {re.escape(name)}\s*\n(.*?)(?=^## |\Z)", markdown or "", re.DOTALL | re.MULTILINE)
    return m.group(1).strip() if m else ""


def _paragraphs(markdown: str) -> set:
    """Long paragraphs a person wrote. Skips blanks and the standard line on who decides."""
    text = re.sub(r"^## Who Decides, and When.*?(?=^## |\Z)", "", markdown or "", flags=re.DOTALL | re.MULTILINE)
    text = re.sub(r"^## .*$", "", text, flags=re.MULTILINE)
    found = {_plain(p).strip() for p in re.split(r"\n\s*\n|\n[-*] ", text) if NEEDS_SOURCE not in p}
    return {p for p in found if len(p) > 90}


def approval_problems(
    markdown: str,
    other_briefs: Optional[Dict[str, str]] = None,
    meeting_date: Optional[str] = None,
    today: Optional[str] = None,
    has_outcome: bool = False,
    contact_checked: Optional[str] = None,
) -> List[str]:
    """Everything to fix before a brief can be approved, in plain language."""
    problems = blocks_publication(markdown)
    if not section(markdown, "The Ask"):
        problems.append("There is no ask. Say what one body should do.")
    if not re.search(r"\]\(https?://", section(markdown, "Sources")):
        problems.append("The Sources section has no link.")

    mine = _paragraphs(markdown)
    for title, text in (other_briefs or {}).items():
        theirs = _paragraphs(text)
        if mine & theirs:
            problems.append(f"A paragraph is copied from another brief: {title}.")
            break

    if meeting_date and today and meeting_date[:10] < today[:10] and not has_outcome:
        problems.append("The meeting has passed. Record what happened first.")
    if contact_checked and today:
        try:
            age = (datetime.strptime(today[:10], "%Y-%m-%d") - datetime.strptime(str(contact_checked)[:10], "%Y-%m-%d")).days
            if age > 60:
                problems.append(f"The contact was last checked {age} days ago. Check it and update config/contacts.yaml.")
        except ValueError:
            pass
    return problems
