"""Tests for land-border neighbor extraction."""

import unittest

from neighbors_parser import normalize_neighbor, parse_neighbors


class TestNeighborsParser(unittest.TestCase):

    def test_multiple_borders(self):
        self.assertEqual(
            normalize_neighbor("United States (4)"),
            "United States"
        )

    def test_greenland_alias(self):
        self.assertEqual(
            normalize_neighbor("Greenland ( Denmark )"),
            "Denmark"
        )

    def test_sint_maarten_alias(self):
        self.assertEqual(
            normalize_neighbor("Sint Maarten ( Netherlands )"),
            "Netherlands"
        )

    def test_saint_martin_alias(self):
        self.assertEqual(
            normalize_neighbor("Saint Martin ( France )"),
            "France"
        )

    def test_unknown_country(self):
        self.assertIsNone(
            parse_neighbors("<html></html>", "Romania")
        )

    def test_country_without_neighbors(self):
        html = """
        <table class="wikitable">
            <tr>
                <th>Land border neighbours</th>
            </tr>
            <tr>
                <td>Japan</td>
                <td>---</td>
                <td>---</td>
                <td>---</td>
                <td>0</td>
                <td>---</td>
            </tr>
        </table>
        """

        self.assertEqual(parse_neighbors(html, "Japan"), [])

    def test_country_with_neighbors(self):
        html = """
        <table class="wikitable">
            <tr>
                <th>Land border neighbours</th>
            </tr>
            <tr>
                <td>Canada</td>
                <td>---</td>
                <td>---</td>
                <td>---</td>
                <td>2</td>
                <td>
                    United States (4): 8893 km<br>
                    Greenland ( Denmark ): 1.2 km
                </td>
            </tr>
        </table>
        """

        self.assertEqual(
            parse_neighbors(html, "Canada"),
            ["Denmark", "United States"]
        )


if __name__ == "__main__":
    unittest.main()