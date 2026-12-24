import unittest

from pipeline.export import recent_only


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


if __name__ == "__main__":
    unittest.main()
