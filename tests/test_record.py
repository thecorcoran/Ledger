import unittest

import tempfile
from pathlib import Path

from pipeline.calendar import add_briefs
from pipeline.content import problems
from pipeline.export import plain_rows, recent_only
from pipeline.pages import city_row


def row(href, last, following="Not yet posted"):
    return f'<tr><td><a href="{href}">x</a></td><td>c</td><td>s</td><td>{last}</td><td><strong>{following}</strong></td></tr>'


class RecordTest(unittest.TestCase):
    def test_old_items_drop_out_unless_something_is_coming_up(self):
        rows = [row("old", "Oct 31, 2026"), row("new", "Nov 1, 2026"), row("live", "Sep 1, 2026", "Jan 6, 2027"),
                row("done", "Sep 1, 2026", "Oct 1, 2026"), row("undated", "Date not posted")]
        search = [{"href": h} for h in ("old", "new", "live", "done", "undated")]
        kept, found = recent_only(rows, search, "2026-11-01", "2026-12-24")
        self.assertEqual([e["href"] for e in found], ["new", "live", "undated"])
        self.assertEqual(len(kept), 3)

    def test_plain_title_and_next_meeting_replace_the_agenda_wording(self):
        rows = ['<tr><td><a href="x"><strong>Old</strong></a><div>Official: CAO &amp; More &bull; code</div></td><td><strong>Not yet posted</strong></td></tr>']
        names = {"CAO & More": {"title": "Plain", "next": "2027-01-06"}}
        out, search = plain_rows(rows, [{"href": "x", "title": "Old"}], names, "2026-12-25")
        self.assertIn("<strong>Plain</strong>", out[0])
        self.assertIn("Jan 6, 2027", out[0])
        self.assertEqual(search[0]["title"], "Plain")
        self.assertIn("Not yet posted", plain_rows(rows, [], names, "2027-01-07")[0][0])

    def test_calendar_gets_our_hearing_once_and_drops_old_meetings(self):
        old = "BEGIN:VEVENT\r\nUID:a\r\nDTSTART;TZID=America/Los_Angeles:20261006T140000\r\nEND:VEVENT\r\n"
        brief = {"slug": "b", "title": "Keep it, please", "body": "Board", "jurisdiction": "Thurston County", "updated": "2026-12-24",
                 "decision_date": "2027-01-06", "decision_time": "19:00", "comment_deadline": "2027-01-06"}
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "thurston.ics"
            f.write_bytes(("BEGIN:VCALENDAR\r\nEND:VTIMEZONE\r\n" + old + "END:VCALENDAR\r\n").encode())
            add_briefs(Path(d), [brief], "2026-11-01")
            first = f.read_bytes()
            add_briefs(Path(d), [brief], "2026-11-01")
            self.assertEqual(first, f.read_bytes())
            meeting = {"date": "2027-01-11", "time": "18:30", "place": "Thurston County", "body": "Board", "where": "Room 1", "url": "https://example.org", "checked": "2026-12-26"}
            for _ in range(2):
                add_briefs(Path(d), [brief], "2026-11-01", [meeting])
            self.assertEqual(f.read_text().count("20270111T183000"), 1)
        text = first.decode()
        self.assertEqual(text.count("BEGIN:VEVENT"), 2)
        self.assertIn("20270106T190000", text)
        self.assertIn("Keep it\\, please", text)
        self.assertNotIn("20261006", text)

    def test_hand_added_item_shows_its_date_only_until_it_passes(self):
        item = {"url": "u", "title": "Shops & more", "official": "o", "detail": "d", "place": "City of Olympia", "body": "b",
                "status": "s", "last_date": "2026-12-07", "next_date": "2027-02-01", "next": "Not yet posted"}
        self.assertIn("Feb 1, 2027", city_row(item, "2026-12-25"))
        self.assertIn("Not yet posted", city_row(item, "2027-02-02"))
        self.assertIn("Shops &amp; more", city_row(item, "2026-12-25"))

    def test_brief_without_a_hearing_date_must_say_so(self):
        b = {"slug": "x", "kind": "brief", "title": "t", "body": "b", "updated": "2026-12-25", "ask": "a", "sources": [1], "markdown": "m"}
        self.assertTrue(problems(b))
        self.assertEqual(problems({**b, "decision_note": "No date yet."}), [])


if __name__ == "__main__":
    unittest.main()
