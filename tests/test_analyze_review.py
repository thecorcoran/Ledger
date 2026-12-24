"""Unit tests for Phase 6 draft generation and editorial review CLI."""

from pathlib import Path
import tempfile
import unittest

from pipeline.db import init_db, get_db_connection
from pipeline.analyze import generate_brief_markdown, draft_item
from pipeline.review import approve_draft, reject_draft


class TestAnalyzeAndReview(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_ledger.db"
        init_db(self.db_path)
        self.conn = get_db_connection(self.db_path)

        self.item_id = "test-item-brief"
        self.conn.execute(
            """
            INSERT INTO items (id, source_id, jurisdiction, title, url, published_at, body_text, meeting_date, comment_deadline, status, hash)
            VALUES (?, 'olympia-legistar-api', 'olympia', 'Proposed Development Fee Increases', 'https://example.com/fees', '2026-10-06', 'Details on impact fees', '2026-10-06', '2026-10-06 5pm', 'active', 'hash_fee')
            """,
            (self.item_id,),
        )
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        self.temp_dir.cleanup()

    def test_draft_item_and_review_workflow(self):
        # 1. Generate brief draft
        res = draft_item(self.conn, self.item_id)
        self.assertEqual(res["created"], 1)

        # 2. Check draft stored with reviewed = 0
        rows = self.conn.execute("SELECT * FROM drafts WHERE item_id = ?", (self.item_id,)).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["kind"], "brief")
        self.assertEqual(rows[0]["reviewed"], 0)
        self.assertIsNone(rows[0]["reviewed_at"])

        # 3. Approve draft
        draft_id = rows[0]["id"]
        approve_draft(self.conn, draft_id)

        approved_row = self.conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        self.assertEqual(approved_row["reviewed"], 1)
        self.assertIsNotNone(approved_row["reviewed_at"])

        # 4. Reject draft
        reject_draft(self.conn, draft_id)
        rejected_row = self.conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        self.assertIsNone(rejected_row)

    def test_save_draft_edits(self):
        draft_item(self.conn, self.item_id)
        row = self.conn.execute("SELECT id FROM drafts WHERE item_id = ? LIMIT 1", (self.item_id,)).fetchone()
        draft_id = row["id"]

        # Save an edit
        new_text = "# Edited Brief Title\n\nCustom edited content with resident notes."
        self.conn.execute("UPDATE drafts SET markdown = ? WHERE id = ?", (new_text, draft_id))
        self.conn.commit()

        updated_row = self.conn.execute("SELECT markdown FROM drafts WHERE id = ?", (draft_id,)).fetchone()
        self.assertEqual(updated_row["markdown"], new_text)

    def test_principles_yaml_config(self):
        import yaml
        config_path = Path(__file__).resolve().parent.parent / "config" / "principles.yaml"
        self.assertTrue(config_path.exists())
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        self.assertIn("principles", cfg)
        principles = cfg["principles"]
        self.assertEqual(len(principles), 8)
        for key in ["subsidiarity", "ownership", "small_and_local", "family_and_household", "cost_and_who_pays", "consent_and_process", "reversibility_and_accountability", "place"]:
            self.assertIn(key, principles)
            p = principles[key]
            self.assertIn("name", p)
            self.assertIn("plain_question", p)
            self.assertIn("what_to_look_for", p)
            self.assertIn("verdicts", p)
            self.assertIn("advances", p["verdicts"])
            self.assertIn("mixed", p["verdicts"])
            self.assertIn("cuts_against", p["verdicts"])

    def test_stage_detection(self):
        from pipeline.analyze import detect_body_and_decider, detect_stage

        # Advisory body (Planning Commission)
        pc_body = detect_body_and_decider("Body: Thurston County Planning Commission\nScope: Land use", "thurston", "CAO Code Draft")
        self.assertTrue(pc_body["is_advisory"])
        self.assertIn("Planning Commission", pc_body["body_name"])
        self.assertEqual(pc_body["decider_name"], "Thurston County Board of County Commissioners")
        self.assertIn("advisory citizen body", pc_body["role_phrase"])

        pc_stage = detect_stage("DRAFT - CAO Chapter 24.30: Wetlands", "Body: Thurston County Planning Commission", is_advisory=True)
        self.assertEqual(pc_stage, "advisory review")

        # Hearing
        hearing_stage = detect_stage("Public Hearing: Proposed Ordinance to Adjust Rates", "Hearing notice", is_advisory=False)
        self.assertEqual(hearing_stage, "hearing")

        # Appeal
        appeal_stage = detect_stage("Appeal Hearing - Case 25-100", "Land use appeal", is_advisory=False)
        self.assertEqual(appeal_stage, "appeal")

        # Final vote
        vote_stage = detect_stage("Approval of Resolution Authorizing Contract", "Council action", is_advisory=False)
        self.assertEqual(vote_stage, "final vote")

    def test_past_date_handling(self):
        from pipeline.analyze import get_meeting_date_status

        today = "2026-10-09"
        past_res = get_meeting_date_status("2026-10-07", today_str=today)
        self.assertTrue(past_res["is_past"])
        self.assertNotIn("scheduled", past_res["status_text"].lower())
        self.assertIn("2026-10-07", past_res["status_text"])
        self.assertEqual(past_res["next_step"], "Next step not yet posted.")

        future_res = get_meeting_date_status("2026-10-20", today_str=today)
        self.assertFalse(future_res["is_past"])
        self.assertIn("scheduled", future_res["status_text"].lower())
