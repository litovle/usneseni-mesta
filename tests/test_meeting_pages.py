import tempfile
import unittest
from pathlib import Path

from static_export import write_meeting_index
from static_export.usneseni import render_meeting_link


class MeetingPagesTest(unittest.TestCase):
    def test_pages_name_council_and_board_meetings_differently(self):
        for org, rid, word, link in [("ZM", "UZ-1-1/26", "zasedání", "z tohoto zasedání"),
                                     ("RM", "UR-1-1/26", "schůze", "z této schůze")]:
            with self.subTest(org=org), tempfile.TemporaryDirectory() as tmp:
                write_meeting_index("2026", org, "1", [(rid, "/x/", "smlouvu", [])],
                                    {"organ": "Orgán", "datum": "2026-11-02"}, Path(tmp))
                page = (Path(tmp) / f"usneseni/2026/{org}-1/index.html").read_text(encoding="utf-8")
                self.assertIn(f"<h1>Orgán: 1. {word}</h1>", page)
                self.assertIn(link, render_meeting_link({"id": rid}))
                front_matter = page.split("---")[1]
                for line in (f"meeting_organ: {org}", "meeting_number: 1",
                             'meeting_date: "2026-11-02"', "resolution_count: 1"):
                    self.assertIn(line, front_matter.splitlines())


if __name__ == "__main__":
    unittest.main()
