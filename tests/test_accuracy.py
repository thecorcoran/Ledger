"""Nothing wrong, unsourced or unapproved may reach the public site."""

import re
import tempfile
import unittest
from pathlib import Path

from pipeline import content
from pipeline.analyze import draft_item, generate_brief_markdown
from pipeline.clock import today
from pipeline.db import get_db_connection, init_db
from pipeline.export import export_site_content
from pipeline.matters import link_matters
from pipeline.packet import build_packet
from pipeline.quality import NEEDS_SOURCE, approval_problems, blocks_publication, is_canned
from pipeline.review import approve_draft
from pipeline.view import check_before_approval, save_edit

CANNED = (
    "# Council opposes rate increase\n\n## Why This Matters Now\nThe Board of County Commissioners may approve, reduce, or "
    "reject the **assessment (a fee charged on property tax statements for a dedicated service)** schedule requested by the "
    "conservation district supervisors."
)
GOOD = """# Council weighs road standards

## The Ask
We ask the council to keep the review date.

## What Is Changing
Section 3 drops the review date (page 4).

## Sources
- [Packet](https://example.com/a)
"""


class Accuracy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name) / "out"
        path = Path(self.tmp.name) / "t.db"
        init_db(path)
        self.conn = get_db_connection(path)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def item(self, id="a1", title="Public Hearing: Proposed Ordinance on Road Standards", date="2027-01-12"):
        self.conn.execute(
            "INSERT INTO items (id, source_id, jurisdiction, title, url, body_text, meeting_date, hash) VALUES (?,?,?,?,?,?,?,?)",
            (id, "olympia", "olympia", title, f"https://example.com/{id}", "Body: City Council", date, id),
        )
        self.conn.commit()

    def draft(self, text, reviewed, id="a1"):
        cur = self.conn.execute("INSERT INTO drafts (item_id, kind, markdown, reviewed) VALUES (?, 'brief', ?, ?)", (id, text, reviewed))
        self.conn.commit()
        return cur.lastrowid

    def page(self, id="a1"):
        return self.out / "briefs" / f"brief-{id}.html"

    def export(self):
        return export_site_content(self.conn, out_dirs=[self.out], today_str="2027-01-02")

    def test_outline_has_no_analysis_and_cannot_publish(self):
        for title in ("Opposing a 30% Electrical Rate Increase", "West Bay Marina Replacement", "Wetlands Chapter 24.30"):
            md = generate_brief_markdown({"title": title, "jurisdiction": "olympia", "url": "https://example.com", "meeting_date": "2027-01-12"}, [], "")
            self.assertFalse(is_canned(md))
            self.assertIn(NEEDS_SOURCE, md)
            self.assertTrue(blocks_publication(md))
            for stray in ("Conservation District", "37 single-family", "parcel"):
                self.assertNotIn(stray, md)

    def test_approved_canned_text_becomes_a_withdrawal_notice(self):
        self.item()
        self.draft(CANNED, 1)
        stats = self.export()
        self.assertEqual(stats["briefs"], 0)
        text = self.page().read_text()
        self.assertIn("has been withdrawn", text)
        self.assertNotIn("conservation district", text.lower())

    def test_canned_text_is_replaced_by_a_blank_outline_and_kept_aside(self):
        self.item()
        self.draft(CANNED, 1)
        link_matters(self.conn, today_str="2027-01-02")
        mb = self.conn.execute("SELECT * FROM matter_briefs").fetchone()
        self.assertEqual(mb["reviewed"], 0)
        self.assertIn(NEEDS_SOURCE, mb["markdown"])
        self.assertTrue(is_canned(mb["prior_markdown"]))
        self.export()
        self.export()
        self.assertIn("has been withdrawn", self.page().read_text())

    def test_unapproved_draft_gets_no_page(self):
        self.item()
        self.draft(GOOD, 0)
        self.export()
        self.assertFalse(self.page().exists())
        self.assertNotIn("keep the review date", (self.out / "search-index.json").read_text())

    def test_approved_good_brief_publishes(self):
        self.item()
        approve_draft(self.conn, self.draft(GOOD, 0))
        self.assertEqual(self.export()["briefs"], 1)
        self.assertIn("keep the review date", self.page().read_text())

    def test_hand_edits_survive_a_new_run(self):
        self.item()
        self.draft(GOOD, 0)
        draft_item(self.conn, "a1")
        self.assertEqual(self.conn.execute("SELECT markdown FROM drafts").fetchone()[0], GOOD)

    def test_edit_after_approval_needs_approval_again(self):
        self.item()
        did = self.draft(GOOD, 0)
        link_matters(self.conn, today_str="2027-01-02")
        mid = self.conn.execute("SELECT id FROM matters").fetchone()[0]
        approve_draft(self.conn, did)
        self.assertEqual(self.export()["briefs"], 1)
        save_edit(self.conn, did, mid, GOOD.replace("keep the review date", "UNAPPROVED WORDS"))
        self.export()
        self.export()
        self.assertFalse(self.page().exists())

    def test_filled_in_outline_is_not_published_on_an_old_approval(self):
        self.item()
        did = self.draft(CANNED, 1)
        self.export()
        mid = self.conn.execute("SELECT id FROM matters").fetchone()[0]
        save_edit(self.conn, did, mid, GOOD)
        self.export()
        self.assertEqual(self.export()["briefs"], 0)

    def test_blank_outlines_do_not_count_as_copies(self):
        a = generate_brief_markdown({"title": "Road Standards", "jurisdiction": "olympia", "url": "https://example.com/1"}, [], "")
        b = generate_brief_markdown({"title": "Fee Schedule", "jurisdiction": "olympia", "url": "https://example.com/2"}, [], "")
        self.assertFalse(any("copied" in p for p in approval_problems(a, {"B": b})))

    def test_approval_checks(self):
        self.assertEqual(approval_problems(GOOD, {}, "2027-01-12", "2027-01-02", False, "2026-12-24"), [])
        self.assertTrue(approval_problems(GOOD, {}, "2026-12-01", "2027-01-02"))
        self.assertEqual(approval_problems(GOOD, {}, "2026-12-01", "2027-01-02", True), [])
        self.assertTrue(approval_problems(GOOD, {}, "2027-01-12", "2027-01-02", False, "2026-10-13"))
        para = "\n\n" + "This same long paragraph about local costs turns up in two different briefs, word for word, which is a warning sign."
        self.assertTrue(approval_problems(GOOD + para, {"Other": "# Other" + para}))
        self.assertTrue(approval_problems(GOOD.replace("https://example.com/a", "none")))

    def test_dashboard_gate_reads_the_matter(self):
        self.item()
        link_matters(self.conn, today_str="2027-01-02")
        mid = self.conn.execute("SELECT id FROM matters").fetchone()[0]
        self.assertTrue(any(NEEDS_SOURCE in p for p in check_before_approval(self.conn, 0, mid)))

    def test_packet(self):
        self.item()
        link_matters(self.conn, today_str="2027-01-02")
        mid = self.conn.execute("SELECT id FROM matters").fetchone()[0]
        self.assertIn("https://example.com/a1", build_packet(self.conn, mid))

    def test_written_briefs_need_a_person(self):
        folder = Path(self.tmp.name)
        text = (content.BRIEFS / "_template.md").read_text()
        (folder / "x.md").write_text(text)
        self.assertEqual(content.load_briefs(folder), [])
        self.assertEqual(len(content.waiting(folder)), 1)
        with self.assertRaises(ValueError):
            content.approve_written("x", folder)
        (folder / "x.md").write_text(text.replace(NEEDS_SOURCE, "Section 3."))
        content.approve_written("x", folder)
        self.assertEqual(len(content.load_briefs(folder)), 1)
        with self.assertRaises(ValueError):
            content.approve_written("../x", folder)

    def test_outcomes_need_a_record(self):
        p = Path(self.tmp.name) / "o.yaml"
        with self.assertRaises(ValueError):
            content.record_outcome("M1", "T", "Passed", "2027-01-12", "", p)
        content.record_outcome("M1", "T", "Passed 5-2", "2027-01-12", "https://example.com", p)
        content.record_outcome("M1", "T", "Passed 6-1", "2027-01-12", "https://example.com", p)
        self.assertEqual([o["result"] for o in content.load_outcomes(p)], ["Passed 6-1"])
        self.assertTrue(content.outcome_for({"stable_id": "M1"}, content.load_outcomes(p)))

    def test_no_fixed_dates_left(self):
        self.assertRegex(today(), r"^\d{4}-\d{2}-\d{2}$")
        for p in (Path(__file__).resolve().parent.parent / "pipeline").glob("*.py"):
            self.assertIsNone(re.search(r'str = "20\d\d-', p.read_text()), p.name)


if __name__ == "__main__":
    unittest.main()
