"""Tests for time zone extraction and normalization."""

import unittest

from country_parser import parse_country
from timezone_parser import (
    extract_timezones,
    has_timezone_range,
    parse_timezone_table,
)


class TestTimezoneParser(unittest.TestCase):
    """Test UTC offsets and Wikipedia time zone tables."""

    def test_integer_offset(self) -> None:
        self.assertEqual(
            extract_timezones("UTC+2"),
            ["UTC+02:00"]
        )

    def test_fractional_offsets(self) -> None:
        cases = [
            ("UTC−3.5", ["UTC-03:30"]),
            ("UTC+5.75", ["UTC+05:45"]),
            ("UTC+05:30", ["UTC+05:30"]),
        ]

        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(
                    extract_timezones(text),
                    expected
                )

    def test_zero_offset(self) -> None:
        self.assertEqual(
            extract_timezones("UTC"),
            ["UTC+00:00"]
        )

    def test_invalid_offsets(self) -> None:
        for text in ["UTC+15", "UTC+05:99", "UTC-13"]:
            with self.subTest(text=text):
                self.assertEqual(
                    extract_timezones(text),
                    []
                )

    def test_duplicate_offsets(self) -> None:
        self.assertEqual(
            extract_timezones("UTC+2 UTC+3 UTC+2"),
            ["UTC+02:00", "UTC+03:00"]
        )

    def test_timezone_range(self) -> None:
        text = "UTC−3.5 to −7"

        self.assertTrue(has_timezone_range(text))
        self.assertEqual(extract_timezones(text), [])

    def test_country_with_timezone_range(self) -> None:
        html = """
        <h1>Example Country</h1>
        <table class="infobox">
            <tr>
                <th>Time zone</th>
                <td>UTC-3.5 to -7</td>
            </tr>
            <tr>
                <th>Summer (DST)</th>
                <td>UTC-2.5</td>
            </tr>
        </table>
        """

        country = parse_country(html)

        self.assertIsNone(country["timezone"])

    def test_timezone_table(self) -> None:
        html = """
        <table class="wikitable">
            <tr>
                <th>Standard</th>
                <th>DST</th>
            </tr>
            <tr>
                <td>UTC-07:00</td>
                <td>UTC-06:00</td>
            </tr>
            <tr>
                <td>UTC-03:30</td>
                <td>UTC-02:30</td>
            </tr>
        </table>
        """

        self.assertEqual(
            parse_timezone_table(html),
            [
                "UTC-07:00",
                "UTC-06:00",
                "UTC-03:30",
                "UTC-02:30"
            ]
        )


if __name__ == "__main__":
    unittest.main()