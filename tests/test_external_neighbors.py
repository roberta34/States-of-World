"""Test external neighbor validation and export."""

import json
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory

from exporter import export_results
from validator import validate_dataset


class TestExternalNeighbors(unittest.TestCase):
    """Test the classification of external neighbor entities."""

    def setUp(self):
        """Create a valid synthetic country and external catalog."""
        self.country = {
            "country_id": "Example",
            "name": "Example",
            "capital": ["Example Capital"],
            "population": 1000,
            "area": 100.0,
            "density": 10.0,
            "language": ["Example Language"],
            "timezone": ["UTC+00:00"],
            "political_system": "Republic",
            "neighbors": ["External Example"],
        }

        self.external_entity = {
            "name": "External Example",
            "article": "External_Example",
            "url": "https://en.wikipedia.org/wiki/External_Example",
            "status": "No membership",
        }

    def test_known_external_neighbor(self):
        """Accept a neighbor identified in the external catalog."""
        report = validate_dataset(
            [self.country],
            ["Example"],
            external_entities=[self.external_entity],
        )

        self.assertTrue(report["valid"])
        self.assertEqual(report["unresolved_neighbors"], [])
        self.assertEqual(len(report["external_neighbors"]), 1)

        relation = report["external_neighbors"][0]

        self.assertEqual(relation["neighbor"], "External Example")
        self.assertEqual(relation["entity"], self.external_entity)

    def test_unknown_neighbor(self):
        """Reject a neighbor missing from both known scopes."""
        report = validate_dataset(
            [self.country],
            ["Example"],
            external_entities=[],
        )

        self.assertFalse(report["valid"])
        self.assertEqual(len(report["unresolved_neighbors"]), 1)
        self.assertEqual(report["external_neighbors"], [])

    def test_external_neighbor_case_insensitive(self):
        """Resolve external entity names regardless of case."""
        self.country["neighbors"] = ["external example"]

        report = validate_dataset(
            [self.country],
            ["Example"],
            external_entities=[self.external_entity],
        )

        self.assertTrue(report["valid"])
        self.assertEqual(len(report["external_neighbors"]), 1)

    def test_ambiguous_external_entity(self):
        """Reject conflicting external entity identities."""
        conflicting_entity = {
            **self.external_entity,
            "article": "Different_Article",
        }

        with self.assertRaises(ValueError):
            validate_dataset(
                [self.country],
                ["Example"],
                external_entities=[
                    self.external_entity,
                    conflicting_entity,
                ],
            )

    def test_external_neighbor_export(self):
        """Preserve external entity information in quality reports."""
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)

            published = export_results(
                [self.country],
                ["Example"],
                output_dir,
                external_entities=[self.external_entity],
                publish=False,
            )

            report = json.loads(
                (output_dir / "quality_report.json").read_text(
                    encoding="utf-8"
                )
            )

            self.assertFalse(published)
            self.assertTrue(report["valid"])
            self.assertEqual(
                len(report["external_neighbors"]),
                1
            )
            self.assertEqual(
                report["export_status"],
                "completed"
            )

    def test_explained_asymmetric_neighbor(self):
        """Explain a scope difference using source-backed evidence."""
        self.country["neighbors"] = ["Other"]

        other = {
            **self.country,
            "country_id": "Other",
            "name": "Other",
            "neighbors": ["External Example"]
        }

        entity = {
            **self.external_entity,
            "affiliation_country": "Example",
            "affiliation_evidence": (
                "recognised by most countries as part of Example"
            ),
            "affiliation_source_url": self.external_entity["url"]
        }

        report = validate_dataset(
            [self.country, other],
            ["Example", "Other"],
            external_entities=[entity],
        )

        self.assertTrue(report["valid"])
        self.assertEqual(report["asymmetric_neighbors"], [])

        self.assertEqual(
            len(report["explained_asymmetric_neighbors"]),
            1
        )

        # Keep the original neighbor relationship unchanged.
        self.assertEqual(
            other["neighbors"],
            ["External Example"]
        )

    def test_affiliation_without_evidence(self):
        """Reject unexplained territorial asymmetries."""
        self.country["neighbors"] = ["Other"]

        other = {
            **self.country,
            "country_id": "Other",
            "name": "Other",
            "neighbors": ["External Example"]
        }

        entity = {
            **self.external_entity,
            "affiliation_country": "Example"
        }

        report = validate_dataset(
            [self.country, other],
            ["Example", "Other"],
            external_entities=[entity],
        )

        self.assertFalse(report["valid"])
        self.assertEqual(len(report["asymmetric_neighbors"]), 1)

        self.assertEqual(
            report["explained_asymmetric_neighbors"],
            []
        )


if __name__ == "__main__":
    unittest.main()