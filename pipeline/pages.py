"""Public pages for notices, hand-written briefs, the home page and Our Proposals."""

import html
import re
from typing import Any, Dict, List, Optional

from pipeline.content import KINDS

E = html.escape
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
STATUS = {
    "open": "Waiting for an answer",
    "adopted": "Adopted",
    "partly": "Partly adopted",
    "refused": "Refused",
    "no answer": "No answer",
}


def day(d: Any) -> str:
    d = str(d or "")[:10]
    try:
        return f"{MONTHS[int(d[5:7]) - 1]} {int(d[8:10])}, {d[:4]}"
    except (ValueError, IndexError):
        return "Date not posted"


def link(url: str, label: str) -> str:
    ext = ' target="_blank" rel="noopener"' if url.startswith("http") else ""
    return f'<a href="{E(url)}"{ext}>{E(label)}</a>'


def outcome_box(o: Optional[Dict[str, Any]]) -> str:
    if not o:
        return ""
    return f"""<div class="memo-box"><h2 class="section-label" style="margin-top:0">What Happened</h2>
    <p><strong>{E(day(o['date']))}:</strong> {E(o['result'])} {link(o['source'], 'See the record')}.</p></div>"""


def contact_box(c: Dict[str, Any]) -> str:
    """One clerk or staff contact, not a directory."""
    if not c:
        return ""
    name = c.get("clerk_name") or c.get("contact_name") or c.get("entity_name", "")
    role = c.get("clerk_title") or c.get("contact_title") or ""
    email, phone = c.get("clerk_email") or c.get("email"), c.get("clerk_phone") or c.get("phone")
    bits = [f'<a href="mailto:{E(email)}">{E(email)}</a>' if email else "", E(phone or "")]
    return f"""<h2 class="section-label">Who to Ask</h2>
    <p><strong>{E(name)}</strong>{', ' + E(role) if role else ''}<br>{' &bull; '.join(b for b in bits if b)}</p>
    <p style="font-size:14px;color:var(--ink-muted)">{E(c.get('entity_name', ''))}. Checked {E(day(c.get('last_verified')))} against the
    {link(c['source_url'], 'official page')}. <a href="../how-to-take-part.html">How to write to them</a>.</p>"""


def slot(kind: str, matter: Dict[str, Any]) -> str:
    """A marked spot that fill_slots() can update later without the database."""
    ids = "|".join(str(matter.get(k)) for k in ("id", "stable_id") if matter.get(k)).replace("--", "")
    return f"<!--{kind}:{E(ids)}--><!--/{kind}-->"


def fill_slots(page: str, briefs: List[Dict[str, Any]], outcomes: List[Dict[str, Any]]) -> str:
    """Puts the current brief link and outcome into a notice page."""
    def ids(m):
        return set(html.unescape(m[1]).split("|")) - {""}

    def brief_link(m):
        for b in briefs:
            own = b.get("matter") or []
            if ids(m) & set([own] if isinstance(own, str) else map(str, own)):
                return (f'<!--brief:{m[1]}--><div class="memo-box"><p><strong>Read our {KINDS[b["kind"]].lower()}:</strong> '
                        f'<a href="{E(b["slug"])}.html">{E(b["title"])}</a></p></div><!--/brief-->')
        return f"<!--brief:{m[1]}--><!--/brief-->"

    def result(m):
        o = next((o for o in outcomes if str(o.get("matter")) in ids(m)), None)
        return f"<!--outcome:{m[1]}-->{outcome_box(o)}<!--/outcome-->"

    page = re.sub(r"(?s)<!--brief:(.*?)-->.*?<!--/brief-->", brief_link, page)
    return re.sub(r"(?s)<!--outcome:(.*?)-->.*?<!--/outcome-->", result, page)


def notice(it: Dict[str, Any], events: List[Dict[str, Any]], matter: Dict[str, Any],
           contact: Dict[str, Any], withdrawn: bool, today: str) -> str:
    """A short page of facts for an item that has no approved brief."""
    date = (it.get("meeting_date") or "")[:10]
    past = bool(date) and date < today
    deadline = it.get("comment_deadline")
    rows = [f"<li><strong>Official title:</strong> {E(html.unescape(it.get('title') or ''))}</li>",
            f"<li><strong>Body:</strong> {E(it.get('full_body_label') or '')}</li>",
            f"<li><strong>{'Last meeting we have' if past else 'Meeting'}:</strong> {E(day(date))}</li>"]
    if deadline and not past and str(deadline)[:4].isdigit():
        rows.append(f"<li><strong>Written comments due:</strong> {E(str(deadline))}</li>")
    rows.append(f"<li>{link(it.get('url') or '#', 'Official agenda or packet')}</li>")
    fix = """<div class="memo-box"><p><strong>Correction.</strong> Our earlier brief on this item has been withdrawn. It used
    general text that was not written from this item's own documents, and parts of it were wrong. Please don't rely on it.</p></div>""" if withdrawn else ""
    seen, hist = set(), []
    for e in events:
        key = (e.get("action_date"), e.get("record_url"))
        if key in seen:
            continue
        seen.add(key)
        title = html.unescape(e.get("item_title") or "Agenda item")
        vote = f" Result: {E(e['vote_tally'])}." if e.get("vote_tally") else ""
        hist.append(f"<li>{E(day(e.get('action_date')))}: {link(e.get('record_url') or '#', title)}.{vote}</li>")
    history = f'<h2 class="section-label">On the Agenda</h2><ul class="ledger-list">{"".join(hist)}</ul>' if hist else ""
    return f"""<div class="ledger-meta"><a href="../briefs.html">&larr; Local Decisions</a> &bull; Notice</div>
    <h1 class="headline-title">{E(it['display_title'])}</h1>
    {slot("brief", matter)}{fix}{slot("outcome", matter)}
    <ul class="ledger-list">{''.join(rows)}</ul>
    <p style="color:var(--ink-muted)">This is a notice, not a proposal. It lists facts from the agenda and gives no opinion.</p>
    {history}{contact_box(contact)}"""


def brief(b: Dict[str, Any], body_html: str) -> str:
    """A hand-written brief, notice or comment letter."""
    facts = [f"<strong>{E(b['body'])}</strong>"]
    if b.get("decision_date"):
        when = E(day(b["decision_date"])) + (f", {E(b['decision_time_text'])}" if b.get("decision_time_text") else "")
        facts.append(f"{E(b.get('decision_label') or 'Decision')}: {when}" + (f", {E(b['decision_place'])}" if b.get("decision_place") else ""))
    elif b.get("decision_note"):
        facts.append(f"{E(b.get('decision_label') or 'Decision')}: {E(b['decision_note'])}")
    if b.get("comment_deadline"):
        facts.append(f"Comments due: {E(b.get('comment_deadline_text') or day(b['comment_deadline']))}")
    ask = f'<div class="memo-box"><h2 class="section-label" style="margin-top:0">What We Propose</h2><p style="font-size:18px">{E(b["ask"])}</p></div>' if b.get("ask") else ""
    act = f'<p><a class="btn-brief" href="{E(b["comment_url"])}" target="_blank" rel="noopener">Send your comment &rarr;</a></p>' if b.get("comment_url") else ""
    src = "".join(f"<li>{link(s['url'], s['label'])}{': ' + E(s['note']) if s.get('note') else ''}</li>" for s in b["sources"])
    fix = "".join(f"<li>{E(day(c['date']))}: {E(c['text'])}</li>" for c in b.get("corrections") or [])
    back = ("briefs", "Local Decisions") if b["kind"] == "notice" else ("asks", "Our Proposals")
    return f"""<div class="ledger-meta"><a href="../{back[0]}.html">&larr; {back[1]}</a> &bull; {E(KINDS[b['kind']])} &bull; Updated {E(day(b['updated']))}</div>
    <h1 class="headline-title">{E(b['title'])}</h1>
    <p>{' &bull; '.join(facts)}</p>{ask}{body_html}{act}
    <h2 class="section-label">Sources</h2><ul class="ledger-list">{src}</ul>
    {f'<h2 class="section-label">Corrections</h2><ul class="ledger-list">{fix}</ul>' if fix else ''}
    <p style="color:var(--ink-muted)">Found a mistake? <a href="mailto:thecorcoran@gmail.com?subject=Correction">Tell us</a> and we will fix it here.</p>"""


def outcome_items(outcomes: List[Dict[str, Any]]) -> str:
    return "".join(f'<li><strong>{E(day(o["date"]))}</strong>, {E(o["title"])}: {E(o["result"])} {link(o["source"], "Record")}</li>' for o in outcomes)


def home(briefs: List[Dict[str, Any]], upcoming: List[Dict[str, Any]], outcomes: List[Dict[str, Any]], today: str) -> str:
    """One thing to do, what is coming up, what happened."""
    def due(b):
        return str(b.get("comment_deadline") or b.get("decision_date") or "")
    live = sorted((b for b in briefs if b["kind"] == "brief" and due(b) >= today), key=due)
    if live:
        b = live[0]
        when = b.get("comment_deadline_text") or day(due(b))
        lead = f"""<div class="attention-card" style="display:block"><div class="ledger-meta">{'Open for comment' if b.get('comment_deadline') else 'Our proposal'} &bull; {E(b['body'])}</div>
        <h1 class="headline-title" style="margin:6px 0"><a href="briefs/{E(b['slug'])}.html" style="color:var(--ink);text-decoration:none">{E(b['title'])}</a></h1>
        <p style="font-size:18px">{E(b['ask'])}</p>
        <p><strong>Act by:</strong> {E(when)}</p>
        <p><a class="btn-brief" href="briefs/{E(b['slug'])}.html">Read our proposal &rarr;</a></p></div>"""
    else:
        lead = "<p>No proposal is waiting on a deadline right now. See what is coming up below.</p>"
    other = [b for b in briefs if not live or b is not live[0]]
    other.sort(key=lambda b: str(b["updated"]), reverse=True)
    also = "".join(f'<li>{E(KINDS[b["kind"]])}: <a href="briefs/{E(b["slug"])}.html">{E(b["title"])}</a></li>' for b in other[:3])
    up = "".join(f'<li><strong>{E(day(u["date"]))}</strong>, {E(u["body"])}: <a href="{E(u["href"])}">{E(u["title"])}</a></li>' for u in upcoming[:5])
    done = outcome_items(outcomes[:5])
    return f"""<p style="font-size:24px;line-height:1.35;font-weight:700;margin:0 0 12px">Every month, the City of Olympia and Thurston County make
    decisions that shape how families own homes, use land, and do business. That work is important.</p>
    <p style="font-size:18px">Loretta's Ledger tracks <a href="briefs.html">those decisions</a>, explains them in plain English, and sometimes
    <a href="asks.html">proposes ways</a> to help more families own a place and make something of it.</p>
    {lead}
    {f'<h2 class="section-label">Also New</h2><ul class="ledger-list">{also}</ul>' if also else ''}
    <h2 class="section-label">Coming Up</h2>{f'<ul class="ledger-list">{up}</ul>' if up else '<p>Nothing posted yet.</p>'}
    <p><a href="calendar.html">Full meeting list and calendar feeds &rarr;</a></p>
    <h2 class="section-label">What Happened</h2>{f'<ul class="ledger-list">{done}</ul>' if done else '<p>No outcomes recorded yet.</p>'}
    <p><a href="how-to-take-part.html">New to this? How to take part &rarr;</a></p>"""


def city_row(it: Dict[str, Any], today: str) -> str:
    """One item a person added by hand, in the same shape as the rows built from agendas."""
    following = day(it["next_date"]) if str(it.get("next_date") or "") >= today else it.get("next") or "Not yet posted"
    small = 'style="font-size: 12px; color: var(--ink-muted);"'
    return f"""
        <tr data-active="1" data-closed="0" data-archive="active" data-testcase="0">
            <td><a href="{E(it['url'])}"><strong>{E(it['title'])}</strong></a>
                <div style="font-size: 12px; color: var(--ink-faint); margin-top: 2px;">Official: {E(it['official'])}</div>
                <div style="font-size: 13px; color: var(--ink-muted); margin-top: 3px;">{E(it['detail'])}</div></td>
            <td><strong>{E(it['place'])}</strong><div {small}>{E(it['body'])}</div></td>
            <td><span class="status-badge">{E(it['status'])}</span></td>
            <td style="white-space: nowrap;">{E(day(it['last_date']))}</td>
            <td><strong>{E(following)}</strong></td>
        </tr>"""


def asks(briefs: List[Dict[str, Any]]) -> str:
    """Every proposal we have made, and what came of it."""
    out = []
    for b in sorted((b for b in briefs if b.get("ask")), key=lambda b: str(b["updated"]), reverse=True):
        status = STATUS.get(str(b.get("status") or "open"), str(b.get("status")))
        result = E(status) + (f': {E(b["result"])}' if b.get("result") else "")
        out.append(f"""<div class="ledger-entry"><div class="ledger-meta">{E(b['body'])} &bull; {E(day(b['updated']))}</div>
    <h2 style="margin: 0 0 6px 0;"><a href="briefs/{E(b['slug'])}.html">{E(b['title'])}</a></h2>
    <p>{E(b['ask'])}</p><p><strong>Result:</strong> {result}</p></div>""")
    return ('<h1 class="headline-title">Our Proposals</h1><p>Ways we think Olympia and Thurston County could help more families own a place and make something of it, '
            'and the answer to each one. We list the refusals too.</p>' + ("".join(out) or "<p>None yet.</p>"))


def redirect(to: str) -> str:
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><title>Moved</title><meta http-equiv="refresh" content="0; url={E(to)}">'
            f'<link rel="canonical" href="{E(to)}"></head><body><p>This page has moved. <a href="{E(to)}">Go to the new page</a>.</p></body></html>')


ROLES = {"mandate": "State law or rule requires it", "funding": "Funding", "guidance": "Guidance"}


def _kind(act: Any) -> str:
    return E(act["upstream_type"].replace("_", " ").capitalize())


def actor(act: Any, rows: List[str]) -> str:
    """One agency or law, with the items that name it."""
    site = f'<p><a href="{E(act["home_url"])}" target="_blank" rel="noopener">Official site &rarr;</a></p>' if act["home_url"] else ""
    table = f"""<h2 class="section-label">Items That Name It</h2>
    <table class="ledger-table"><thead><tr><th>Date</th><th>Who Decides</th><th>Item</th><th>Role</th><th>Source</th></tr></thead><tbody>{''.join(rows)}</tbody></table>""" if rows else ""
    return f"""<div class="ledger-meta"><a href="../actors.html">&larr; Who's in the Room</a> &bull; {_kind(act)}</div>
    <h1 class="headline-title">{E(act['name'])}</h1>
    <p>{E(act['notes'] or '')}</p>{site}{table}"""


def actor_card(act: Any, count: int) -> str:
    items = f" &bull; {count} item{'' if count == 1 else 's'}" if count else ""
    return f"""<div class="ledger-entry"><div class="ledger-meta">{_kind(act)}{items}</div>
    <h3 style="margin: 0 0 6px 0;"><a href="actors/{E(act['id'])}.html">{E(act['name'])}</a></h3><p>{E(act['notes'] or '')}</p></div>"""


def actors(cards: List[str]) -> str:
    return f"""<h1 class="headline-title">Who's in the Room</h1>
    <p>State agencies and laws that shape what Olympia and Thurston County can decide. This page does not yet show who took part in each item.</p>
    {''.join(cards) or '<p>None listed yet.</p>'}"""
