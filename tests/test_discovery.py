"""Test sovereign state and external entity discovery."""

import unittest
from unittest.mock import patch

from discovery import (
    discover_countries,
    discover_external_entities,
    normalize_status,
    is_external_status,
    parse_entities,
)


HTML = """
<table class="wikitable">
    <tr>
        <th>Country</th>
        <th>Membership within the UN System</th>
    </tr>
    <tr>
        <td><a href="/wiki/Example_A">Example A</a></td>
        <td>UN member state</td>
    </tr>
    <tr>
        <td><a href="/wiki/Example_B">Example B</a></td>
        <td>UN General Assembly observer state</td>
    </tr>
    <tr>
        <td><a href="/wiki/Example_C">Example C</a></td>
        <td>D No membership</td>
    </tr>
    <tr>
        <td><a href="/wiki/Example_D">Example D</a></td>
        <td>D Member of two UN specialised agencies</td>
    </tr>
</table>
"""


class TestDiscovery(unittest.TestCase):
    """Test entity extraction and scope classification."""

    def test_normalize_status(self):
        """Remove membership status markers."""
        self.assertEqual(
            normalize_status("D No membership"),
            "No membership"
        )

        self.assertEqual(
            normalize_status("A UN member state"),
            "UN member state"
        )

    def test_external_status(self):
        """Identify external membership categories."""
        self.assertTrue(
            is_external_status("No membership")
        )

        self.assertTrue(
            is_external_status(
                "Member of two UN specialised agencies"
            )
        )

        self.assertFalse(
            is_external_status("UN member state")
        )

    def test_parse_entities(self):
        """Extract both internal and external entities."""
        entities = parse_entities(HTML)

        self.assertEqual(len(entities), 4)

        self.assertEqual(
            {entity["article"] for entity in entities},
            {
                "Example_A",
                "Example_B",
                "Example_C",
                "Example_D"
            }
        )

    @patch("discovery.fetch_country_page", return_value=HTML)
    def test_discover_countries(self, mock_fetch):
        """Include only countries within the project scope."""
        countries = discover_countries()

        self.assertEqual(
            [country["name"] for country in countries],
            ["Example A", "Example B"]
        )

    @patch("discovery.fetch_country_page", return_value=HTML)
    def test_discover_external_entities(self, mock_fetch):
        """Discover external entities without network access."""
        entities = discover_external_entities()

        self.assertEqual(
            [entity["name"] for entity in entities],
            ["Example C", "Example D"]
        )


if __name__ == "__main__":
    unittest.main()