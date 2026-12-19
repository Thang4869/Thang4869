import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from PIL import Image

from generate_contribution_calendar import (
    EMPTY_COLOR,
    FRAME_DURATION_MS,
    OUTRO_DURATION_MS,
    PALETTE,
    ContributionParser,
    calendar_cells,
    calendar_grid_width,
    calendar_year,
    centered_offset,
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

    def test_zero_level_uses_default_cell_color_and_positive_levels_are_ordered_greens(self):
        self.assertEqual(len(PALETTE), 10)
        self.assertEqual(PALETTE[0], EMPTY_COLOR)
        self.assertEqual(len(set(PALETTE)), 10)

        def luminance(color):
            red, green, blue = (
                int(color[index:index + 2], 16) / 255
                for index in (1, 3, 5)
            )
            return 0.2126 * red + 0.7152 * green + 0.0722 * blue

        levels = [luminance(color) for color in PALETTE]
        self.assertEqual(levels, sorted(levels))
        self.assertTrue(
            all((right - left) * 255 >= 10 for left, right in zip(levels[1:], levels[2:])),
            "Adjacent positive contribution levels must have visible luminance separation.",
        )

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

    def test_calendar_grid_width_and_center_offset(self):
        start = date(2026, 1, 1)
        end = date(2026, 12, 31)
        grid_width = calendar_grid_width(start, end)
        self.assertGreater(grid_width, 0)
        self.assertEqual(centered_offset(720, grid_width), (720 - grid_width) // 2)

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
                self.assertEqual(animation.info.get("loop"), 0)

                expected_durations = [
                    500,
                    *([FRAME_DURATION_MS] * 3),
                    OUTRO_DURATION_MS,
                ]
                actual_durations = []
                for frame_index in range(animation.n_frames):
                    animation.seek(frame_index)
                    actual_durations.append(animation.info.get("duration"))
                self.assertEqual(actual_durations, expected_durations)

                grid_left = centered_offset(720, calendar_grid_width(start, end))
                first_cell = calendar_cells(start, end, left=grid_left)[0]
                x, y = first_cell[1], first_cell[2]

                animation.seek(0)
                blank_pixel = animation.convert("RGB").getpixel((x + 4, y + 4))
                self.assertEqual(blank_pixel, tuple(bytes.fromhex(EMPTY_COLOR[1:])))

                animation.seek(1)
                active_pixel = animation.convert("RGB").getpixel((x + 4, y + 4))
                self.assertNotEqual(active_pixel, blank_pixel)

                animation.seek(animation.n_frames - 1)
                final_frame = animation.convert("RGB")
                final_pixel = final_frame.getpixel((x + 4, y + 4))
                self.assertNotEqual(final_pixel, blank_pixel)

                zero_day = calendar_cells(start, end, left=grid_left)[1]
                zero_pixel = final_frame.getpixel((zero_day[1] + 4, zero_day[2] + 4))
                self.assertEqual(zero_pixel, tuple(bytes.fromhex(EMPTY_COLOR[1:])))

                grid_pixels = [
                    (pixel_x, pixel_y)
                    for pixel_y in range(22, 22 + 7 * 12)
                    for pixel_x in range(animation.width)
                    if final_frame.getpixel((pixel_x, pixel_y)) != (13, 17, 23)
                ]
                grid_left_edge = min(pixel_x for pixel_x, _ in grid_pixels)
                grid_right_edge = max(pixel_x for pixel_x, _ in grid_pixels)
                self.assertAlmostEqual(
                    (grid_left_edge + grid_right_edge + 1) / 2,
                    animation.width / 2,
                    delta=1,
                )


if __name__ == "__main__":
    unittest.main()
