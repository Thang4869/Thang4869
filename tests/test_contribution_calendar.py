import unittest
from datetime import date

from generate_contribution_calendar import ContributionParser, level_for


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


if __name__ == "__main__":
    unittest.main()
