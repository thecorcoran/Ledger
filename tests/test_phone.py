"""Approving from a phone publishes only what the owner was shown, and only on a clear yes."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from pipeline import content, export, phone

TEXT = (content.BRIEFS / "_template.md").read_text().replace("NEEDS SOURCE", "Section 3 changes.").replace('matter: ""', 'matter: "M1"')
NOTICE = "<p>x</p><!--brief:m-1|M1--><!--/brief--><!--outcome:m-1|M1--><!--/outcome-->"


class Phone(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "docs"
        (self.out / "briefs").mkdir(parents=True)
        (self.out / "briefs" / "brief-a.html").write_text(NOTICE)
        (self.dir / "road-rules.md").write_text(TEXT)
        self.snap = self.dir / "snapshot.json"
        self.snap.write_text(json.dumps({"built": "2027-01-01", "upcoming": [], "rows": [], "search": []}))
        for target, name, value in ((content, "BRIEFS", self.dir), (content, "OUTCOMES", self.dir / "o.yaml"),
                                    (phone, "DOCS_DIR", self.out), (phone, "SNAPSHOT", self.snap)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def body(self):
        return phone.issue_text(content.waiting()[0], "o/r")

    def test_only_a_plain_yes_counts(self):
        for yes in ("approve", "Approve.", "\napproved\n\nSent from my phone"):
            self.assertTrue(phone.says_approve(yes), yes)
        for no in ("", "don't approve", "approve?", "approve after you fix the title", "looks good", "> approve"):
            self.assertFalse(phone.says_approve(no), no)

    def test_approval_publishes_and_links_the_notice(self):
        phone.approve(self.body(), "approve")
        phone.build()
        self.assertTrue((self.out / "briefs" / "road-rules.html").exists())
        self.assertIn("road-rules.html", (self.out / "briefs" / "brief-a.html").read_text())
        self.assertIn("which body should make which change", (self.out / "asks.html").read_text())

    def test_changed_text_is_refused(self):
        body = self.body()
        (self.dir / "road-rules.md").write_text(TEXT + "\nSneaky addition.")
        with self.assertRaises(ValueError):
            phone.approve(body, "approve")
        self.assertEqual(content.load_briefs(), [])

    def test_made_up_issue_is_refused(self):
        for body in ("", "<!-- ledger nothing-here 0123456789abcdef -->", "<!-- ledger ../x 0123456789abcdef -->"):
            with self.assertRaises(ValueError):
                phone.approve(body, "approve")

    def test_unapproved_text_stays_off_the_site_and_can_be_pulled(self):
        phone.build()
        self.assertFalse((self.out / "briefs" / "road-rules.html").exists())
        self.assertNotIn("Section 3 changes", (self.out / "search-index.json").read_text())
        phone.approve(self.body(), "approve")
        phone.build()
        p = self.dir / "road-rules.md"
        p.write_text(p.read_text().replace("approved: true", "approved: false"))
        phone.build()
        self.assertFalse((self.out / "briefs" / "road-rules.html").exists())
        self.assertNotIn("road-rules", (self.out / "briefs" / "brief-a.html").read_text())

    def test_connecting_a_domain_moves_the_links(self):
        ics = self.out / "all.ics"
        ics.write_bytes(b"URL:https://thecorcoran.github.io/Ledger/briefs/a.html\r\n")
        phone.build()
        self.assertIn(b"github.io", ics.read_bytes())
        (self.out / "CNAME").write_text("lorettasledger.org\n")
        phone.build()
        self.assertEqual(ics.read_bytes(), b"URL:https://lorettasledger.org/briefs/a.html\r\n")

    def test_workflow_guards(self):
        root = Path(export.__file__).resolve().parent.parent / ".github" / "workflows"
        wf = yaml.safe_load((root / "phone.yml").read_text())
        rule = wf["jobs"]["approve"]["if"]
        self.assertIn("comment.user.login == github.repository_owner", rule)
        self.assertIn("issue.user.login == 'github-actions[bot]'", rule)
        for job in wf["jobs"].values():
            for step in job["steps"]:
                self.assertNotIn("${{", step.get("run", ""))
        monday = yaml.safe_load((root / "monday-list.yml").read_text())
        self.assertEqual(monday["permissions"]["contents"], "read")


if __name__ == "__main__":
    unittest.main()
