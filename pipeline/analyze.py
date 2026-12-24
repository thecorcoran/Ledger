"""Drafts blank brief outlines from agenda facts.

The software gathers and checks. A person writes. See pipeline/quality.py for the checks.
"""

import argparse
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import yaml

from pipeline.db import DEFAULT_DB_PATH, get_db_connection
from pipeline.upstream.chains import get_item_lineage, format_lineage_display
from pipeline.clock import today
from pipeline.documents import get_all_documents_for_item
from pipeline.quality import NEEDS_SOURCE, is_canned
from pipeline.titles import classify_item_tier, generate_display_title

logger = logging.getLogger(__name__)

DEFAULT_CONTACTS_PATH = Path(__file__).resolve().parent.parent / "config" / "contacts.yaml"
DEFAULT_POSSIBLE_ASKS_PATH = Path(__file__).resolve().parent.parent / "config" / "possible_asks.yaml"


def is_procedural_or_header(title: str) -> bool:
    """Detects whether an item is an agenda heading, minutes, procedural item, or media file."""
    if classify_item_tier({"title": title}, has_brief=False, is_test_case=False) == 3:
        return True
    t = title.strip().lower()
    t_clean = re.sub(r"^[0-9]+(\.[0-9a-zA-Z]+)*\.?\s*", "", t).strip()
    t_clean = re.sub(r"&[a-z]+;", " ", t_clean)
    t_clean = re.sub(r"\s+", " ", t_clean).strip()

    if "minutes" in t_clean or "proclamation" in t_clean or "retreat" in t_clean:
        return True
    if "special recognition" in t_clean or "study session outcome" in t_clean:
        return True
    if t_clean in ("staff report", "staff reports", "recruitment subcommittee", "other business", "general business"):
        return True

    procedural_indicators = [
        "call to order",
        "roll call",
        "pledge of allegiance",
        "approval of minutes",
        "approval of the minutes",
        "minutes approval",
        "approval of agenda",
        "agenda review",
        "executive session",
        "adjournment",
        "new employee orientation",
        "proclamation",
        "proclamations",
        "ceremonial",
        "accommodations",
        "special accommodations",
        "upcoming",
        "weekly schedule",
        "holiday observance",
        "county closed",
        "sign-in sheet",
        "chair script",
        "neighbor notice letter",
        "press release",
        "webmailer",
        "legal notice",
        "audio",
        "video",
        "livestream",
        "board work session",
    ]
    if any(t_clean == k or t_clean.startswith(k + ":") or t_clean.startswith(k + " -") for k in procedural_indicators):
        return True

    bare_headers = [
        "business items",
        "reports",
        "other topics",
        "public hearing",
        "public hearings",
        "consent calendar",
        "consent agenda",
        "regular agenda",
        "action items",
        "general business",
        "public comments",
        "public comment",
        "staff report",
        "staff reports",
        "planning commission: agenda",
        "planning commission: minutes",
        "planning commission: public comment",
        "board of county commissioners business meeting",
        "board of county commissioners business meeting & public hearing(s)",
        "board of health meeting & public hearing(s)",
    ]
    if t_clean in bare_headers or any(t_clean == h for h in bare_headers):
        return True

    if t_clean.startswith("planning commission: agenda") or t_clean.startswith("planning commission: minutes"):
        return True
    if t_clean.startswith("planning commission: public comment"):
        return True

    return False


def detect_body_and_decider(body_text: str, jurisdiction: str, title: str) -> Dict[str, Any]:
    """Determines the body and its role from the document ('Body: ...').

    If the body is advisory (e.g. Planning Commission), states that it recommends
    and names the body that decides next. Never calls an advisory body 'the governing body'.
    """
    body_match = re.search(r"Body:\s*([^\n\r]+)", body_text)
    raw_body = body_match.group(1).strip() if body_match else ""
    combined = f"{raw_body} {title} {body_text}".lower()

    jur_clean = "Olympia" if jurisdiction.lower() == "olympia" else "Thurston County"

    # Check for Planning Commission
    if "planning commission" in combined or "thurston-pc" in combined or "planning commission" in title.lower():
        b_name = f"{jur_clean} Planning Commission" if ("thurston" in combined or "thurston" in jurisdiction.lower()) else "Olympia Planning Commission"
        d_name = "Thurston County Board of County Commissioners" if ("thurston" in combined or "thurston" in jurisdiction.lower()) else "Olympia City Council"
        return {
            "body_name": b_name,
            "is_advisory": True,
            "decider_name": d_name,
            "role_phrase": f"The {b_name} is an advisory citizen body that conducts public reviews and makes recommendations. It does not pass ordinances. The {d_name} decides next whether to adopt the code into law.",
            "stage_influence": f"The {b_name} is currently holding an advisory review. This is the earliest and most direct window for public input to reshape draft code before formal recommendations are submitted to the {d_name}.",
        }

    # Hearing Examiner
    if "hearing examiner" in combined:
        b_name = f"{jur_clean} Hearing Examiner"
        d_name = f"{jur_clean} City Council" if jur_clean == "Olympia" else "Thurston County Board of County Commissioners"
        return {
            "body_name": b_name,
            "is_advisory": True,
            "decider_name": d_name,
            "role_phrase": f"The {b_name} is a quasi-judicial hearing officer who receives testimony and issues permit decisions; decisions are subject to administrative appeal.",
            "stage_influence": f"The {b_name} is conducting a quasi-judicial land use hearing where public testimony is placed into the formal evidentiary record.",
        }

    # Board of Health
    if "board of health" in combined or "boh" in combined:
        b_name = "Thurston County Board of Health"
        return {
            "body_name": b_name,
            "is_advisory": False,
            "decider_name": b_name,
            "role_phrase": f"The {b_name} is the governing body that enacts county sanitary regulations.",
            "stage_influence": f"The {b_name} is holding a public hearing to consider formal amendments to the county sanitary code.",
        }

    # Board of County Commissioners
    if "board of county commissioners" in combined or "commissioners" in combined or jurisdiction.lower() == "thurston":
        b_name = "Thurston County Board of County Commissioners"
        return {
            "body_name": b_name,
            "is_advisory": False,
            "decider_name": b_name,
            "role_phrase": f"The {b_name} is the legislative governing body that decides county policy and ordinances.",
            "stage_influence": f"The {b_name} is deliberating on county legislation.",
        }

    # City Council default
    b_name = "City of Olympia City Council"
    return {
        "body_name": b_name,
        "is_advisory": False,
        "decider_name": b_name,
        "role_phrase": f"The {b_name} is the legislative governing body that passes municipal laws and budget appropriations.",
        "stage_influence": f"The {b_name} is deliberating on municipal legislation.",
    }


def detect_stage(title: str, body_text: str, is_advisory: bool) -> str:
    """Detects stage: advisory review / hearing / final vote / appeal."""
    combined = (title + " " + body_text).lower()
    if "appeal" in combined:
        return "appeal"
    if "public hearing" in combined or "hearing:" in combined:
        return "hearing"
    if is_advisory or "work session" in combined or "study session" in combined or "draft" in combined or "presentation" in combined or "briefing" in combined:
        return "advisory review"
    return "final vote"


def get_meeting_date_status(meeting_date: Optional[str], today_str: Optional[str] = None) -> Dict[str, Any]:
    """Compares the meeting date to today.

    Past meetings say what happened (only if documents show it) and name the next step
    and date if documented, otherwise 'next step not yet posted.' Never says 'scheduled' for a past date.
    """
    today_str = today_str or today()
    if not meeting_date or meeting_date == "Date not specified":
        return {
            "is_past": False,
            "status_text": "Meeting date not specified in public notice.",
            "next_step": "Next step not yet posted.",
            "date_phrase": "an upcoming meeting",
        }
    if meeting_date < today_str:
        return {
            "is_past": True,
            "status_text": f"The body reviewed this draft at its meeting on {meeting_date}.",
            "next_step": "Next step not yet posted.",
            "date_phrase": f"its meeting on {meeting_date}",
        }
    elif meeting_date == today_str:
        return {
            "is_past": False,
            "status_text": f"Meeting scheduled for today ({meeting_date}).",
            "next_step": "Action or committee transmittal following today's session.",
            "date_phrase": f"its meeting today ({meeting_date})",
        }
    else:
        return {
            "is_past": False,
            "status_text": f"Scheduled for review or vote on {meeting_date}.",
            "next_step": f"Public review and vote scheduled for {meeting_date}.",
            "date_phrase": f"its meeting on {meeting_date}",
        }


def load_contacts() -> Dict[str, Any]:
    if not DEFAULT_CONTACTS_PATH.exists():
        return {}
    with open(DEFAULT_CONTACTS_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_possible_asks(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    p = path or DEFAULT_POSSIBLE_ASKS_PATH
    if not p.exists():
        return []
    with open(p, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
        return data.get("asks", [])


def check_duplicate_action(action: str, existing_actions: set) -> bool:
    """Returns True if the action is too similar to an existing action (near-duplicate)."""
    norm = set(re.findall(r"\w{4,}", action.lower()))
    for ex in existing_actions:
        ex_norm = set(re.findall(r"\w{4,}", ex.lower()))
        if norm and ex_norm:
            overlap = len(norm & ex_norm) / max(len(norm), len(ex_norm))
            if overlap >= 0.70:
                return True
    return False


def generate_brief_markdown(
    item: Dict[str, Any],
    refs: List[Dict[str, Any]],
    lineage_display: str,
    today_str: Optional[str] = None,
) -> str:
    """Builds a blank brief outline: facts from the agenda, and gaps marked NEEDS SOURCE.

    It never writes analysis. A person fills the gaps from the packet, and a brief with
    any gap left in it cannot be published.
    """
    today_str = today_str or today()
    body = detect_body_and_decider(item.get("body_text", "") or "", item.get("jurisdiction", ""), item.get("title", ""))
    url = item.get("url", "")
    meeting_date = item.get("meeting_date") or "Date not specified"
    docs = [d for d in get_all_documents_for_item(dict(item)) if d.get("url")]
    sources = [f"- [{d.get('title') or 'Document'}]({d['url']})" for d in docs if d["url"] != url]
    upstream = [
        f"- {r['actor_name']}: {r.get('evidence_ref') or 'see packet'}" for r in refs if r.get("actor_name")
    ]
    deadline = item.get("comment_deadline") or f"{NEEDS_SOURCE}: the agenda did not give one."
    upstream_text = ("\n\nNamed in the packet:\n" + "\n".join(upstream)) if upstream else ""
    return f"""# {generate_display_title(item)}
**Official Title**: {item.get("title", "")} | **Date**: {meeting_date}

## The Ask
{NEEDS_SOURCE}: one sentence naming the body, the section and the change.

## What Is Changing
{NEEDS_SOURCE}: the old text and the new text, with section numbers.

## Who Pays
{NEEDS_SOURCE}: one worked example for a real household or small shop.

## State Rule or Local Choice
{NEEDS_SOURCE}: say which parts the state requires and which are chosen here.{upstream_text}

## Suggested Wording
{NEEDS_SOURCE}: two or three sentences staff could paste into the draft.

## Weighing the Common Good
{NEEDS_SOURCE}: the real goods at stake, who carries each cost, and why we land where we do. Written so people on every side would nod.

## Who Decides, and When
{body["role_phrase"]}

- **Meeting**: {meeting_date}
- **Written comments due**: {deadline}

## Sources
- [Agenda item or packet]({url})
{chr(10).join(sources)}
"""


def draft_item(conn, item_id: str, force: bool = False, today_str: Optional[str] = None) -> Dict[str, Any]:
    """Generates a policy brief draft for an item and saves with reviewed = 0."""
    item = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    if not item:
        return {"created": 0, "updated": 0, "skipped": False}

    item_dict = dict(item)

    # Skip procedural items and agenda headers
    if is_procedural_or_header(item_dict["title"]):
        conn.execute("DELETE FROM drafts WHERE item_id = ? AND reviewed = 0", (item_id,))
        conn.commit()
        return {"created": 0, "updated": 0, "skipped": True}

    # Get refs & lineage
    refs = conn.execute(
        """
        SELECT r.*, a.name as actor_name, a.upstream_type
        FROM upstream_refs r
        JOIN upstream_actors a ON r.actor_id = a.id
        WHERE r.item_id = ?
        """,
        (item_id,),
    ).fetchall()
    refs_list = [dict(r) for r in refs]

    lineage = get_item_lineage(conn, item_id)
    lineage_str = format_lineage_display(lineage) if lineage else ""

    brief_md = generate_brief_markdown(item_dict, refs_list, lineage_str, today_str=today_str)

    # Check if drafts already exist for item_id
    existing = conn.execute("SELECT id, kind, markdown, reviewed, reviewed_at FROM drafts WHERE item_id = ? AND kind = 'brief' ORDER BY reviewed DESC, id DESC", (item_id,)).fetchall()
    if existing:
        keep = existing[0]
        if len(existing) > 1:
            for extra in existing[1:]:
                conn.execute("DELETE FROM drafts WHERE id = ?", (extra["id"],))
        # Replace old template text, or a blank outline. Never overwrite what a person wrote.
        untouched = is_canned(keep["markdown"]) or keep["markdown"].count(NEEDS_SOURCE) >= 6
        if untouched or force:
            conn.execute(
                "UPDATE drafts SET markdown = ?, reviewed = 0, reviewed_at = NULL WHERE id = ?",
                (brief_md, keep["id"]),
            )
        conn.commit()
        return {"created": 0, "updated": 1, "skipped": False}

    # Insert new brief draft
    conn.execute(
        """
        INSERT INTO drafts (item_id, kind, markdown, reviewed, reviewed_at)
        VALUES (?, 'brief', ?, 0, NULL)
        """,
        (item_id, brief_md),
    )

    conn.commit()
    return {"created": 1, "updated": 0, "skipped": False}


def run_drafts(conn, limit: int = 15, today_str: Optional[str] = None) -> int:
    """Generates drafts strictly for substantive policy items (excluding procedural headers and duplicates)."""
    items = conn.execute(
        """
        SELECT i.*, 
               (CASE WHEN t.item_id IS NOT NULL THEN 1 WHEN r.item_id IS NOT NULL THEN 2 ELSE 3 END) as priority_rank
        FROM items i
        LEFT JOIN upstream_refs r ON i.id = r.item_id
        LEFT JOIN test_cases t ON i.id = t.item_id
        WHERE i.id NOT IN (SELECT DISTINCT item_id FROM drafts)
        ORDER BY priority_rank ASC, i.meeting_date DESC
        """
    ).fetchall()

    seen_signatures = set()
    existing_items = conn.execute(
        """
        SELECT i.title, i.meeting_date
        FROM drafts d
        JOIN items i ON d.item_id = i.id
        """
    ).fetchall()
    for ex in existing_items:
        norm_t = re.sub(r"^[0-9]+(\.[0-9a-zA-Z]+)*\.?\s*", "", ex["title"].lower()).strip()
        seen_signatures.add((norm_t, ex["meeting_date"]))

    total_created = 0
    for it in items:
        if total_created >= limit:
            break
        it_dict = dict(it)
        if is_procedural_or_header(it_dict["title"]):
            continue

        norm_title = re.sub(r"^[0-9]+(\.[0-9a-zA-Z]+)*\.?\s*", "", it_dict["title"].lower()).strip()
        sig = (norm_title, it_dict["meeting_date"])
        if sig in seen_signatures:
            continue
        seen_signatures.add(sig)

        res = draft_item(conn, it_dict["id"], today_str=today_str)
        total_created += res["created"]

    return total_created


def regenerate_all_unreviewed_drafts(conn, force: bool = False, today_str: Optional[str] = None) -> int:
    """Regenerates drafts for items in the drafts table, removing procedural and duplicate/superseded drafts."""
    query = "SELECT DISTINCT item_id FROM drafts" if force else "SELECT DISTINCT item_id FROM drafts WHERE reviewed = 0"
    rows = conn.execute(query).fetchall()
    count = 0
    for r in rows:
        res = draft_item(conn, r["item_id"], force=force, today_str=today_str)
        if not res.get("skipped"):
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description="Generate drafts for Loretta's Ledger")
    parser.add_argument("--item-id", type=str, default=None, help="Generate drafts for specific item ID")
    parser.add_argument("--limit", type=int, default=15, help="Number of priority items to draft")
    parser.add_argument("--regenerate-unreviewed", action="store_true", help="Regenerate all unreviewed drafts with latest rubric")
    parser.add_argument("--all", action="store_true", help="Regenerate all drafts with latest rubric and document facts")
    parser.add_argument("--force", action="store_true", help="Force overwrite even reviewed drafts with latest rubric")

    args = parser.parse_args()

    conn = get_db_connection()
    try:
        if args.item_id:
            res = draft_item(conn, args.item_id, force=args.force)
            print(f"Drafts for {args.item_id}: created={res['created']}, updated={res['updated']}")
        elif args.all or args.force:
            count = regenerate_all_unreviewed_drafts(conn, force=True)
            print(f"Regenerated all drafts for {count} items with latest document facts.")
        elif args.regenerate_unreviewed:
            count = regenerate_all_unreviewed_drafts(conn, force=False)
            print(f"Regenerated drafts for {count} unreviewed items.")
        else:
            print(f"Generating drafts for up to {args.limit} priority items...")
            count = run_drafts(conn, limit=args.limit)
            print(f"Draft generation complete. Total new draft documents created: {count}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
