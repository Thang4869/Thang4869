import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from PIL import Image

from generate_contribution_calendar import (
    EMPTY_COLOR,
    ContributionParser,
    calendar_cells,
    calendar_year,
    level_for,
    render_gif,
)


class ContributionCalendarTests(unittest.TestCase):
    def test_maps_exact_requested_thresholds(self):
        expected = {
            0: 0, 1: 1, 10: 1, 11: 2, 20: 2, 21: 3, 30: 3,
            31: 4, 40: 4, 41: 5, 50: 5, 51: 6, 60: 6,
            61: 7, 70: 7, 71: 8, 80: 8, 81: 9, 500: 9,
        }
        for count, level in expected.items():
            with self.subTest(count=count):
                self.assertEqual(level_for(count), level)

    def test_rejects_negative_counts(self):
        with self.assertRaises(ValueError):
            level_for(-1)

    def test_calendar_year_handles_leap_year(self):
        self.assertEqual(
            calendar_year(date(2024, 6, 15)),
            (date(2024, 1, 1), date(2024, 12, 31)),
        )
        start, end = calendar_year(date(2024, 6, 15))
        self.assertEqual((end - start).days + 1, 366)

    def test_parses_daily_count_from_linked_tooltip(self):
        source = """
        <table><tr><td id="day-1" data-date="2026-12-19" data-level="2"></td>
        <td id="day-2" data-date="2026-12-20" data-level="0"></td></tr></table>
        <tool-tip for="day-1">12 contributions on December 19th</tool-tip>
        <tool-tip for="day-2">No contributions on December 20th</tool-tip>
        """
        parser = ContributionParser()
        parser.feed(source)
        self.assertEqual(
            parser.daily_counts(),
            {date(2026, 12, 19): 12, date(2026, 12, 20): 0},
        )

    def test_rejects_missing_tooltip_instead_of_fabricating_zero(self):
        parser = ContributionParser()
        parser.feed('<td id="day-1" data-date="2026-12-19"></td>')
        with self.assertRaisesRegex(ValueError, "Missing contribution tooltip"):
            parser.daily_counts()

    def test_calendar_cells_follow_sunday_first_columns(self):
        start = date(2026, 12, 20)  # Sunday
        cells = calendar_cells(start, start + timedelta(days=1))
        self.assertEqual(cells[0][1:], (8, 22))
        self.assertEqual(cells[1][1:], (8, 34))

    def test_gif_starts_blank_then_reveals_each_day_and_finishes_filled(self):
        start = date(2026, 12, 19)
        end = start + timedelta(days=2)
        counts = {start: 5, start + timedelta(days=1): 0, end: 22}

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "contributions.gif"
            self.assertEqual(render_gif(counts, start, end, output), 3)

            with Image.open(output) as animation:
                self.assertEqual(animation.format, "GIF")
                self.assertEqual(animation.n_frames, 5)

                first_cell = calendar_cells(start, end)[0]
                x, y = first_cell[1], first_cell[2]

                animation.seek(0)
                blank_pixel = animation.convert("RGB").getpixel((x + 4, y + 4))
                self.assertEqual(blank_pixel, tuple(bytes.fromhex(EMPTY_COLOR[1:])))

                animation.seek(1)
                active_pixel = animation.convert("RGB").getpixel((x + 4, y + 4))
                self.assertNotEqual(active_pixel, blank_pixel)

                animation.seek(animation.n_frames - 1)
                final_pixel = animation.convert("RGB").getpixel((x + 4, y + 4))
                self.assertNotEqual(final_pixel, blank_pixel)


if __name__ == "__main__":
    unittest.main()
