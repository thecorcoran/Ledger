"""Writes the Monday list: what is coming up in the next three weeks, as plain text."""

import re
import sys
from datetime import datetime, timedelta
from typing import Any, Dict, List

import yaml

from pipeline.analyze import is_procedural_or_header
from pipeline.clock import today
from pipeline.content import BRIEFS, parse
from pipeline.db import get_db_connection
from pipeline.titles import classify_item_tier


def build(conn, today_str: str, failed: List[str]) -> str:
    end = (datetime.strptime(today_str, "%Y-%m-%d") + timedelta(days=21)).strftime("%Y-%m-%d")
    rows = conn.execute(
        "SELECT * FROM items WHERE meeting_date BETWEEN ? AND ? ORDER BY meeting_date, id", (today_str, end)
    ).fetchall()
    big: List[str] = []
    small = 0
    seen = set()
    for r in rows:
        it: Dict[str, Any] = dict(r)
        key = (it["meeting_date"], re.sub(r"\W+", " ", it["title"].lower()))
        if key in seen:
            continue
        seen.add(key)
        if re.match(r"planning commission: agenda", it["title"], re.I):
            place = "Olympia" if it["jurisdiction"] == "olympia" else "Thurston County"
            big.append(f"- [ ] **{it['meeting_date']}**, {place}: [Planning Commission meeting]({it['url']}). Read the agenda.")
            continue
        if is_procedural_or_header(it["title"]):
            continue
        if classify_item_tier(it) == 1:
            place = "Olympia" if it["jurisdiction"] == "olympia" else "Thurston County"
            due = f" Comments due {it['comment_deadline']}." if it.get("comment_deadline") else ""
            title = re.sub(r"[\[\]@]", "", it["title"])
            big.append(f"- [ ] **{it['meeting_date']}**, {place}: [{title}]({it['url']}).{due}")
        else:
            small += 1
    waiting = []
    for p in sorted(BRIEFS.glob("*.md")):
        if not p.name.startswith("_"):
            b = parse(p.read_text(encoding="utf-8"), p.stem)
            if b.get("approved") is not True:
                waiting.append(f"- {b.get('title')} (`content/briefs/{p.name}`)")
    out = [f"# Monday list, {today_str}", "", "Pick at most one item for a brief this week. Ignore the rest.", ""]
    if failed:
        out += [f"**Could not reach: {', '.join(failed)}.** Check those agendas by hand.", ""]
    out += ["## Meetings, hearings, code changes and budgets in the next three weeks", ""] + (big or ["None posted."])
    city = (yaml.safe_load((BRIEFS.parent.parent / "config" / "city_items.yaml").read_text(encoding="utf-8")) or {}).get("items") or []
    county = "https://www.thurstoncountywa.gov/departments/community-planning-and-economic-development/community-planning"
    out += ["", "## Projects to check by hand", "", "Tap each one. If something changed, edit `config/city_items.yaml`.", "",
            f"- [ ] [County Planning Commission]({county}/planning-commission): open the newest agenda and read the list of coming meetings at the end",
            f"- [ ] [County two-year work plan]({county}/plans-programs-and-code-projects/comprehensive-plan-and-development-code-dockets): open any project with a date in the next few months",
            "- [ ] [The city's meeting calendar](https://olympia.legistar.com/Calendar.aspx): add new meetings to `config/meetings.yaml`"]
    out += [f"- [ ] [{c['title']}]({c['url']}): {c.get('next_date') or c.get('next')}" for c in city] or ["None."]
    out += ["", f"{small} smaller items are not shown.", "", "## Drafts waiting for you", ""] + (waiting or ["None."])
    return "\n".join(out) + "\n"


def main() -> None:
    from pipeline.ingest import run_ingest

    results = run_ingest(all_sources=True, days_back=1, days_ahead=30, limit=100)
    failed = [k for k, v in results.items() if v.get("error")]
    conn = get_db_connection()
    try:
        text = build(conn, today(), failed)
    finally:
        conn.close()
    path = sys.argv[1] if len(sys.argv) > 1 else "monday.md"
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    main()
