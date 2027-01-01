"""Hand-written briefs (content/briefs/*.md) and recorded outcomes (config/outcomes.yaml)."""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from pipeline.quality import NEEDS_SOURCE

ROOT = Path(__file__).resolve().parent.parent
BRIEFS = ROOT / "content" / "briefs"
OUTCOMES = ROOT / "config" / "outcomes.yaml"
KINDS = {"brief": "Proposal", "notice": "Notice", "letter": "Comment letter"}


def parse(text: str, slug: str) -> Dict[str, Any]:
    """Splits a brief file into its form fields and its text."""
    m = re.match(r"\A---\s*\n(.*?)\n---\s*\n(.*)\Z", text, re.DOTALL)
    if not m:
        raise ValueError(f"{slug}: the file must start with a form between two --- lines.")
    d = yaml.safe_load(m.group(1)) or {}
    d = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in d.items()}
    d["slug"], d["markdown"] = slug, m.group(2).strip()
    d.setdefault("kind", "brief")
    return d


def problems(b: Dict[str, Any]) -> List[str]:
    """What stops a hand-written brief from being published."""
    out = []
    if b["kind"] not in KINDS:
        out.append(f"kind must be one of: {', '.join(KINDS)}")
    for f in ("title", "body", "updated") + (("ask",) if b["kind"] == "brief" else ()):
        if not b.get(f):
            out.append(f"missing {f}")
    if b["kind"] == "brief" and not (b.get("decision_date") or b.get("decision_note")):
        out.append("missing decision_date (or decision_note if no date is posted)")
    if not b.get("sources"):
        out.append("missing sources")
    if NEEDS_SOURCE in b["markdown"]:
        out.append(f"still has {NEEDS_SOURCE}")
    return out


def load_briefs(folder: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Returns approved briefs. An approved brief with a problem stops the build."""
    found = []
    for p in sorted((folder or BRIEFS).glob("*.md")):
        if p.name.startswith("_"):
            continue
        b = parse(p.read_text(encoding="utf-8"), p.stem)
        if b.get("approved") is not True:
            continue
        bad = problems(b)
        if bad:
            raise ValueError(f"content/briefs/{p.name} is approved but not ready: {'; '.join(bad)}")
        found.append(b)
    return found


def load_meetings() -> List[Dict[str, Any]]:
    """Meetings a person added by hand in config/meetings.yaml."""
    return (yaml.safe_load((ROOT / "config" / "meetings.yaml").read_text(encoding="utf-8")) or {}).get("meetings") or []


def load_outcomes(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    p = path or OUTCOMES
    if not p.exists():
        return []
    rows = (yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("outcomes") or []
    for r in rows:
        r["date"] = str(r.get("date", ""))[:10]
    return sorted(rows, key=lambda r: r["date"], reverse=True)


def outcome_for(matter: Optional[Dict[str, Any]], outcomes: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    ids = {str((matter or {}).get(k) or "") for k in ("id", "stable_id")} - {""}
    return next((o for o in outcomes if str(o.get("matter")) in ids), None)


def record_outcome(matter: str, title: str, result: str, date: str, source: str, path: Optional[Path] = None) -> None:
    """Adds or replaces the outcome for a matter."""
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date or ""):
        raise ValueError("Use a date like 2027-01-06.")
    if not re.match(r"^https?://", source or ""):
        raise ValueError("Add a link to the record that shows the outcome.")
    if not (result or "").strip():
        raise ValueError("Say what happened.")
    p = path or OUTCOMES
    rows = [r for r in load_outcomes(p) if str(r.get("matter")) != matter]
    rows.append({"matter": matter, "title": title, "date": date, "result": result.strip(), "source": source})
    rows.sort(key=lambda r: r["date"], reverse=True)
    p.write_text(
        "# What happened. One entry per decision, each with a link to the record.\n"
        + yaml.safe_dump({"outcomes": rows}, sort_keys=False, allow_unicode=True, width=1000),
        encoding="utf-8",
    )


def approve_written(slug: str, folder: Optional[Path] = None) -> None:
    """Marks a hand-written brief approved. Called only when a person clicks Approve."""
    if not re.match(r"^[a-z0-9-]+$", slug or ""):
        raise ValueError("Unknown brief.")
    p = (folder or BRIEFS) / f"{slug}.md"
    text = p.read_text(encoding="utf-8")
    bad = problems(parse(text, slug))
    if bad:
        raise ValueError("Not ready: " + "; ".join(bad))
    new, n = re.subn(r"(?m)^approved:.*$", "approved: true", text, count=1)
    if not n:
        raise ValueError("The form has no approved line.")
    p.write_text(new, encoding="utf-8")


def waiting(folder: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Hand-written briefs that nobody has approved yet."""
    found = [parse(p.read_text(encoding="utf-8"), p.stem) for p in sorted((folder or BRIEFS).glob("*.md")) if not p.name.startswith("_")]
    return [b for b in found if b.get("approved") is not True]
