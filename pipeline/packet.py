"""Gathers one matter's documents and a blank brief into a file to work from."""

from typing import Any, Dict

from pipeline.analyze import generate_brief_markdown
from pipeline.documents import get_all_documents_for_item

INSTRUCTIONS = """# Work packet: {title}

How to use this: read it yourself, or paste it into Claude with this request:

> Fill in the brief outline using only the documents below. Follow each fact with a short exact
> quote and its page number. If the documents do not say, write NEEDS SOURCE. Do not guess at
> motives, votes, dollar amounts or deadlines. Keep the finished brief to 400 to 600 words.

Then check every quote against the packet before you approve anything.

---
"""


def build_packet(conn, matter_id: str) -> str:
    m = conn.execute("SELECT * FROM matters WHERE id = ?", (matter_id,)).fetchone()
    if not m:
        raise KeyError(matter_id)
    items = [
        dict(r)
        for r in conn.execute(
            """SELECT DISTINCT i.* FROM items i JOIN matter_events e ON e.item_id = i.id
               WHERE e.matter_id = ? AND e.confidence = 'confirmed' ORDER BY i.meeting_date DESC""",
            (matter_id,),
        )
    ]
    title = m["plain_title"] or m["title"]
    parts = [INSTRUCTIONS.format(title=title)]
    if items:
        parts.append("# Brief outline\n\n" + generate_brief_markdown(items[0], [], ""))
    seen = set()
    for it in items:
        parts.append(f"\n---\n\n# Agenda item, {it.get('meeting_date')}\n\n{it['title']}\n\n{it['url']}\n\n{it.get('body_text') or ''}")
        for d in get_all_documents_for_item(it):
            text = d.get("text") or ""
            if not text.strip() or text in seen:
                continue
            seen.add(text)
            pages = text.split("\x0c")
            parts.append(f"\n---\n\n# Document: {d.get('title', 'Attachment')}\n\n{d.get('url', '')}")
            parts += [f"\n[Page {n}]\n\n{p.strip()}" for n, p in enumerate(pages, 1) if p.strip()]
    if not seen:
        parts.append("\n---\n\nNo packet text was downloaded for this matter. Open the links above and read them there.")
    return "\n".join(parts)
