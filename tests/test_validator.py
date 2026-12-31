"""Tests for country data validation."""

import unittest

from validator import (
    validate_country,
    is_valid_timezone,
    validate_dataset,
)


class TestValidator(unittest.TestCase):

    def setUp(self):
        self.country = {
            "name": "Romania",
            "capital": ["Bucharest"],
            "population": 19041322,
            "area": 238397.0,
            "density": 79.9,
            "language": ["Romanian"],
            "timezone": ["UTC+02:00", "UTC+03:00"],
            "political_system": "Unitary semi-presidential republic",
            "neighbors": [
                "Bulgaria", "Hungary", "Moldova",
                "Serbia", "Ukraine"
            ]
        }

    def test_valid_country(self):
        self.assertTrue(validate_country(self.country)["valid"])

    def test_missing_field(self):
        self.country["language"] = None

        result = validate_country(self.country)

        self.assertFalse(result["valid"])
        self.assertIn("language", result["missing_fields"])

    def test_absent_field(self):
        del self.country["capital"]

        result = validate_country(self.country)

        self.assertFalse(result["valid"])
        self.assertIn("Required field absent: capital", result["errors"])

    def test_invalid_population(self):
        for value in (-100, 0, "19000000", True):

            with self.subTest(value=value):
                self.country["population"] = value
                result = validate_country(self.country)

                self.assertIn("Invalid population", result["errors"])

    def test_invalid_numeric_fields(self):
        self.country["area"] = -100
        self.country["density"] = float("nan")

        result = validate_country(self.country)

        self.assertIn("Invalid numeric field: area", result["errors"])
        self.assertIn("Invalid numeric field: density", result["errors"])

    def test_invalid_list(self):
        self.country["capital"] = "Bucharest"

        result = validate_country(self.country)

        self.assertIn("Expected a list: capital", result["errors"])

    def test_duplicate_values(self):
        self.country["language"] = ["Romanian", "Romanian"]

        result = validate_country(self.country)

        self.assertIn("Duplicate values: language", result["errors"])

    def test_country_without_neighbors(self):
        self.country["neighbors"] = []

        self.assertTrue(validate_country(self.country)["valid"])

    def test_self_neighbor(self):
        self.country["neighbors"].append("Romania")

        result = validate_country(self.country)

        self.assertIn(
            "Country cannot be its own neighbor",
            result["errors"]
        )

    def test_valid_timezones(self):
        values = (
            "UTC+00:00",
            "UTC+05:30",
            "UTC+05:45",
            "UTC-03:30",
            "UTC+14:00",
            "UTC-12:00",
        )

        for value in values:
            with self.subTest(value=value):
                self.assertTrue(is_valid_timezone(value))

    def test_invalid_timezones(self):
        values = (
            "UTC+25:00",
            "UTC+14:30",
            "UTC-12:30",
            "UTC+02:90",
            "UTC-00:00",
            "UTC+2",
            "invalid",
        )

        for value in values:
            with self.subTest(value=value):
                self.assertFalse(is_valid_timezone(value))

class TestDatasetValidator(unittest.TestCase):
    """Test dataset completeness and country relations."""

    def setUp(self):
        self.countries = [
            {
                "country_id": "Example_A",
                "name": "Example A",
                "capital": ["Capital A"],
                "population": 1000000,
                "area": 10000.0,
                "density": 100.0,
                "language": ["Language A"],
                "timezone": ["UTC+02:00"],
                "political_system": "Republic",
                "neighbors": ["Example B"],
            },
            {
                "country_id": "Example_B",
                "name": "Example B",
                "capital": ["Capital B"],
                "population": 2000000,
                "area": 20000.0,
                "density": 100.0,
                "language": ["Language B"],
                "timezone": ["UTC+03:00"],
                "political_system": "Republic",
                "neighbors": ["Example A"],
            },
        ]

        self.expected_articles = ["Example_A", "Example_B"]

    def test_valid_dataset(self):
        result = validate_dataset(
            self.countries, self.expected_articles
        )

        self.assertTrue(result["valid"])
        self.assertEqual(result["collected_countries"], 2)

    def test_missing_country(self):
        result = validate_dataset(
            self.countries[:1], self.expected_articles
        )

        self.assertFalse(result["valid"])
        self.assertEqual(
            result["missing_countries"], ["Example_B"]
        )

    def test_unexpected_country(self):
        result = validate_dataset(
            self.countries, ["Example_A"]
        )

        self.assertFalse(result["valid"])
        self.assertEqual(
            result["unexpected_countries"], ["Example_B"]
        )

    def test_duplicate_country(self):
        self.countries.append(self.countries[0].copy())

        result = validate_dataset(
            self.countries, self.expected_articles
        )

        self.assertFalse(result["valid"])
        self.assertIn("Example_A", result["duplicate_ids"])
        self.assertIn("example a", result["duplicate_names"])

    def test_unresolved_neighbor(self):
        self.countries[0]["neighbors"].append("Unknown Country")

        result = validate_dataset(
            self.countries, self.expected_articles
        )

        self.assertFalse(result["valid"])

        self.assertIn(
            {
                "country": "Example A",
                "neighbor": "Unknown Country",
            },
            result["unresolved_neighbors"]
        )

    def test_asymmetric_neighbors(self):
        self.countries[1]["neighbors"] = []

        result = validate_dataset(
            self.countries, self.expected_articles
        )

        self.assertFalse(result["valid"])

        self.assertIn(
            {
                "country": "Example A",
                "neighbor": "Example B",
            },
            result["asymmetric_neighbors"]
        )

    def test_missing_field_statistics(self):
        self.countries[0]["population"] = None
        self.countries[1]["population"] = None

        result = validate_dataset(
            self.countries, self.expected_articles
        )

        self.assertFalse(result["valid"])
        self.assertEqual(
            result["missing_fields_by_type"]["population"], 2
        )

    def test_missing_country_id(self):
        del self.countries[0]["country_id"]

        result = validate_dataset(
            self.countries, self.expected_articles
        )

        self.assertFalse(result["valid"])
        self.assertTrue(result["country_errors"])

    def test_pilot_unchecked_neighbors(self):
        result = validate_dataset(
            self.countries[:1],
            ["Example_A"],
            check_all_neighbors=False,
        )

        self.assertTrue(result["valid"])
        self.assertEqual(result["unresolved_neighbors"], [])

        self.assertIn(
            {
                "country": "Example A",
                "neighbor": "Example B",
            },
            result["unchecked_neighbors"]
        )

    def test_pilot_detects_asymmetric_neighbors(self):
        self.countries[1]["neighbors"] = []

        result = validate_dataset(
            self.countries,
            self.expected_articles,
            check_all_neighbors=False,
        )

        self.assertFalse(result["valid"])
        self.assertTrue(result["asymmetric_neighbors"])

    def test_consistent_density(self):
        self.countries[0]["density"] = 105.0

        result = validate_dataset(
            self.countries,
            self.expected_articles
        )

        self.assertTrue(result["valid"])
        self.assertEqual(result["density_warnings"], [])

    def test_inconsistent_density(self):
        self.countries[0]["density"] = 200.0

        result = validate_dataset(
            self.countries,
            self.expected_articles
        )

        self.assertTrue(result["valid"])

        self.assertEqual(
            len(result["density_warnings"]), 1
        )

        warning = result["density_warnings"][0]

        self.assertEqual(warning["country"], "Example A")
        self.assertEqual(warning["reported_density"], 200.0)
        self.assertEqual(warning["calculated_density"], 100.0)
        self.assertEqual(
            warning["relative_difference_percent"], 100.0
        )

    def test_missing_density(self):
        self.countries[0]["density"] = None

        result = validate_dataset(
            self.countries,
            self.expected_articles
        )

        self.assertFalse(result["valid"])
        self.assertEqual(result["density_warnings"], [])
        self.assertEqual(
            result["missing_fields_by_type"]["density"], 1
        )

if __name__ == "__main__":
    unittest.main()