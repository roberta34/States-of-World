"""Tests for land-border neighbor extraction."""

import unittest

from neighbors_parser import normalize_neighbor, parse_neighbors, extract_border_entities

from neighbors_parser import extract_external_affiliation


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

class TestNeighborRegression(unittest.TestCase):
    """Test land-border parsing regression cases."""

    @staticmethod
    def make_html(name, count, neighbors):
        """Create a minimal land-border table fixture."""
        return f"""
        <table class="wikitable">
            <tr>
                <th>Country</th>
                <th>Column 2</th>
                <th>Column 3</th>
                <th>Column 4</th>
                <th>Number of neighbors</th>
                <th>Land border neighbours</th>
            </tr>
            <tr>
                <td><b><a>{name}</a></b></td>
                <td></td>
                <td></td>
                <td></td>
                <td>{count}</td>
                <td>{neighbors}</td>
            </tr>
        </table>
        """

    def test_bahamas_alias(self):
        """Resolve the Bahamas and return an empty neighbor list."""
        html = self.make_html("Bahamas", 0, "")

        self.assertEqual(
            parse_neighbors(html, "The_Bahamas"),
            []
        )

    def test_georgia_alias(self):
        """Resolve Georgia's article identifier."""
        html = self.make_html(
            "Georgia",
            4,
            "Armenia: 219 km<br>"
            "Azerbaijan: 428 km<br>"
            "Russia: 894 km<br>"
            "Turkey: 273 km"
        )

        self.assertEqual(
            parse_neighbors(html, "Georgia_(country)"),
            ["Armenia", "Azerbaijan", "Russia", "Turkey"]
        )

    def test_ireland_alias(self):
        """Resolve Ireland's alternative article name."""
        html = self.make_html(
            "Ireland",
            1,
            "United Kingdom: 499 km"
        )

        self.assertEqual(
            parse_neighbors(html, "Republic_of_Ireland"),
            ["United Kingdom"]
        )

    def test_israel_territorial_normalization(self):
        """Normalize Palestinian territories without duplicates."""
        html = self.make_html(
            "Israel",
            5,
            "Egypt: 266 km<br>"
            "Gaza Strip ( State of Palestine ): 51 km<br>"
            "Jordan: 238 km<br>"
            "Lebanon: 79 km<br>"
            "Syria: 76 km<br>"
            "West Bank ( state of Palestine ): 307 km"
        )

        self.assertEqual(
            parse_neighbors(html, "Israel"),
            ["Egypt", "Jordan", "Lebanon", "Palestine", "Syria"]
        )

    def test_dynamic_territorial_affiliation(self):
        """Resolve territorial affiliations using the country lookup."""
        lookup = {
            "france": "France",
            "united kingdom": "United Kingdom"
        }

        cases = [
            ("French Guiana (France)", "France"),
            ("Gibraltar (United Kingdom)", "United Kingdom"),
            (
                "Akrotiri and Dhekelia (United Kingdom)",
                "United Kingdom"
            )
        ]

        for raw_name, expected_name in cases:
            with self.subTest(neighbor=raw_name):
                html = self.make_html(
                    "Example",
                    1,
                    f"{raw_name}: 100 km"
                )

                self.assertEqual(
                    parse_neighbors(html, "Example", lookup),
                    [expected_name]
                )

    def test_included_enclave_annotation(self):
        """Remove annotations describing included enclaves."""
        html = self.make_html(
            "Bangladesh",
            2,
            "India (2), including Dahagram-Angarpota: 4,053 km<br>"
            "Myanmar: 193 km"
        )

        self.assertEqual(
            parse_neighbors(html, "Bangladesh"),
            ["India", "Myanmar"]
        )

    def test_unknown_territorial_affiliation(self):
        """Preserve affiliations that cannot be resolved."""
        html = self.make_html(
            "Example",
            1,
            "Territory (Unknown State): 100 km"
        )

        self.assertEqual(
            parse_neighbors(html, "Example", {}),
            ["Territory (Unknown State)"]
        )

    def test_paragraph_boundaries(self):
        """Prevent text concatenation across paragraph boundaries."""
        html = self.make_html(
            "Example",
            2,
            "Supplementary territory 25 km"
            "<p>"
            "Country A: 100 km<br>"
            "Country B: 200 km"
            "</p>"
        )

        self.assertEqual(
            parse_neighbors(html, "Example"),
            ["Country A", "Country B"]
        )

    def test_multiple_compatible_rows(self):
        """Select the most comprehensive compatible neighbor row."""
        html = (
                self.make_html(
                    "Example",
                    1,
                    "Country A: 100 km"
                )
                + self.make_html(
            "Example",
            3,
            "Country A: 100 km<br>"
            "Country B: 200 km<br>"
            "Country C: 300 km"
        )
        )

        self.assertEqual(
            parse_neighbors(html, "Example"),
            ["Country A", "Country B", "Country C"]
        )

    def test_conflicting_neighbor_rows(self):
        """Reject multiple incompatible neighbor rows."""
        html = (
                self.make_html(
                    "Example",
                    1,
                    "Country A: 100 km"
                )
                + self.make_html(
            "Example",
            1,
            "Country B: 200 km"
        )
        )

        with self.assertRaises(ValueError):
            parse_neighbors(html, "Example")

    def test_extract_border_entities(self):
        """Extract unique entity identities from Wikipedia links."""
        html = """
        <table class="wikitable">
            <tr>
                <th>Land border neighbours</th>
            </tr>
            <tr>
                <td>
                    <b><a href="/wiki/Example">Example</a></b>
                </td>
                <td></td>
                <td></td>
                <td></td>
                <td>1</td>
                <td>Neighbor: 100 km</td>
            </tr>
            <tr>
                <td>
                    <b><a href="/wiki/Example">Example</a></b>
                </td>
                <td></td>
                <td></td>
                <td></td>
                <td>2</td>
                <td>Neighbor: 100 km</td>
            </tr>
        </table>
        """

        source_url = "https://en.wikipedia.org/wiki/Border_table"

        entities = extract_border_entities(html, source_url)

        self.assertEqual(len(entities), 1)
        self.assertEqual(entities[0]["name"], "Example")
        self.assertEqual(entities[0]["article"], "Example")
        self.assertEqual(entities[0]["source_url"], source_url)

        self.assertEqual(
            entities[0]["url"],
            "https://en.wikipedia.org/wiki/Example"
        )

    def test_external_affiliation_extraction(self):
        """Extract an explicitly stated territorial affiliation."""
        html = """
        <p>
            External Example is a partially recognised entity
            recognised by most countries as part of
            <a href="/wiki/Example">Example</a>.
            It is described here for testing purposes.
        </p>
        """

        result = extract_external_affiliation(
            html,
            {"example": "Example"},
            "https://en.wikipedia.org/wiki/External_Example"
        )

        self.assertIsNotNone(result)
        self.assertEqual(result["affiliation_country"], "Example")

        self.assertTrue(result["affiliation_evidence"])
        self.assertTrue(result["affiliation_source_url"])

if __name__ == "__main__":
    unittest.main()