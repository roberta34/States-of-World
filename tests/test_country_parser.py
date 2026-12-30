"""Tests for country information extraction."""

import unittest

from country_parser import extract_population, parse_country

from bs4 import BeautifulSoup

from country_parser import (
    extract_population,
    extract_capital,
    parse_country,
)


class TestCountryParser(unittest.TestCase):
    """Test country data extraction."""

    def test_integer_population(self) -> None:
        self.assertEqual(
            extract_population("19,041,322"),
            19041322
        )

    def test_population_in_billions(self) -> None:
        self.assertEqual(
            extract_population("1.48 billion"),
            1480000000
        )

    def test_population_in_millions(self) -> None:
        self.assertEqual(
            extract_population("63.5 million"),
            63500000
        )

    def test_population_in_thousands(self) -> None:
        self.assertEqual(
            extract_population("2.5 thousand"),
            2500
        )

    def test_invalid_fractional_population(self) -> None:
        self.assertIsNone(
            extract_population("1.48")
        )

    def test_population_estimate_priority(self) -> None:
        html = """
        <h1>Example Country</h1>
        <table class="infobox">
            <tr>
                <th>Population</th>
            </tr>
            <tr>
                <th>2026 estimate</th>
                <td>1.48 billion</td>
            </tr>
            <tr>
                <th>2011 census</th>
                <td>1,210,854,977</td>
            </tr>
        </table>
        """

        country = parse_country(html)

        self.assertEqual(
            country["population"],
            1480000000
        )

    def test_multiple_density_rows(self) -> None:
        html = """
        <h1>Example Country</h1>
        <table class="infobox">
            <tr>
                <th>Population</th>
            </tr>
            <tr>
                <th>Density</th>
                <td>109/km²</td>
            </tr>
            <tr>
                <th>Density</th>
                <td>123/km²</td>
            </tr>
        </table>
        """

        country = parse_country(html)

        self.assertEqual(country["density"], 109.0)


    def test_capital_variants(self) -> None:
        """Verify different capital HTML structures."""

        cases = [
            (
                "<td><a>Bucharest</a></td>",
                ["Bucharest"]
            ),
            (
                "<td>None (<a>de jure</a>); "
                "<a>Bern</a> (<a>de facto</a>)</td>",
                ["Bern"]
            ),
            (
                "<td>Vatican City<br>"
                "(<a>city-state</a>)</td>",
                ["Vatican City"]
            ),
            (
                "<td><ul>"
                "<li>Jerusalem (limited recognition)</li>"
                "<li>Ramallah (de facto)</li>"
                "</ul></td>",
                ["Jerusalem", "Ramallah"]
            ),
            (
                "<td>"
                "<div>Pretoria (executive)</div><hr>"
                "<div>Cape Town (legislative)</div><hr>"
                "<div>Bloemfontein (judicial)</div>"
                "</td>",
                ["Pretoria", "Cape Town", "Bloemfontein"]
            ),
        ]

        for html, expected in cases:
            with self.subTest(expected=expected):
                soup = BeautifulSoup(html, "html.parser")
                value = soup.find("td")

                self.assertEqual(
                    extract_capital(value),
                    expected
                )


if __name__ == "__main__":
    unittest.main()