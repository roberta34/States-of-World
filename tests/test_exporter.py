"""Tests for dataset export and publication safeguards."""

import json
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory

from exporter import export_results, write_json_atomic
from unittest.mock import patch

def build_dataset(count: int = 195) -> tuple[list[dict], list[str]]:
    """Build a synthetic dataset for offline export tests."""
    countries = []
    articles = []

    for index in range(count):
        article = f"Example_{index}"
        articles.append(article)

        countries.append({
            "country_id": article,
            "name": f"Example Country {index}",
            "capital": [f"Capital {index}"],
            "population": 1000000,
            "area": 10000.0,
            "density": 100.0,
            "language": ["Example Language"],
            "timezone": ["UTC+02:00"],
            "political_system": "Republic",
            "neighbors": [],
        })

    return countries, articles


class TestExporter(unittest.TestCase):

    def test_write_json(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.json"
            data = {"name": "România"}

            write_json_atomic(path, data)

            with path.open(encoding="utf-8") as file:
                self.assertEqual(json.load(file), data)

    def test_valid_dataset(self):
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            countries, articles = build_dataset()

            published = export_results(
                countries,
                articles,
                output_dir,
                publish=True,
            )

            self.assertTrue(published)

            with (output_dir / "countries.json").open(
                encoding="utf-8"
            ) as file:
                self.assertEqual(json.load(file), countries)

    def test_invalid_dataset(self):
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            _, articles = build_dataset()

            published = export_results(
                [],
                articles,
                output_dir,
                publish=True,
            )

            self.assertFalse(published)
            self.assertFalse(
                (output_dir / "countries.json").exists()
            )
            self.assertTrue(
                (output_dir / "quality_report.json").exists()
            )

    def test_incomplete_pilot(self):
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            countries, articles = build_dataset(11)

            published = export_results(
                countries,
                articles,
                output_dir,
                check_all_neighbors=False,
                publish=True,
            )

            self.assertFalse(published)
            self.assertFalse(
                (output_dir / "countries.json").exists()
            )

    def test_short_manifest(self):
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            countries, articles = build_dataset(10)

            published = export_results(
                countries,
                articles,
                output_dir,
                publish=True,
            )

            self.assertFalse(published)

    def test_full_dataset_without_publication(self):
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            countries, articles = build_dataset()

            published = export_results(
                countries,
                articles,
                output_dir,
                publish=False,
            )

            self.assertFalse(published)
            self.assertTrue(
                (output_dir / "countries_candidate.json").exists()
            )
            self.assertFalse(
                (output_dir / "countries.json").exists()
            )

    def test_invalid_export_preserves_previous_dataset(self):
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            countries, articles = build_dataset()

            self.assertTrue(export_results(
                countries,
                articles,
                output_dir,
                publish=True,
            ))

            path = output_dir / "countries.json"
            previous_content = path.read_bytes()

            countries[0]["population"] = None

            published = export_results(
                countries,
                articles,
                output_dir,
                publish=True,
            )

            self.assertFalse(published)
            self.assertEqual(
                path.read_bytes(), previous_content
            )

    def test_full_dataset_without_global_neighbor_check(self):
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            countries, articles = build_dataset()

            published = export_results(
                countries,
                articles,
                output_dir,
                check_all_neighbors=False,
                publish=True,
            )

            self.assertFalse(published)

    def test_failed_write_preserves_previous_file(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.json"

            write_json_atomic(path, {"valid": True})

            with self.assertRaises(ValueError):
                write_json_atomic(
                    path, {"value": float("nan")}
                )

            with path.open(encoding="utf-8") as file:
                self.assertEqual(json.load(file), {"valid": True})

    def test_completed_export_status(self):
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            countries, articles = build_dataset()

            export_results(
                countries,
                articles,
                output_dir,
                publish=False,
            )

            with (output_dir / "quality_report.json").open(
                encoding="utf-8"
            ) as file:
                report = json.load(file)

            self.assertEqual(
                report["export_status"], "completed"
            )
            self.assertTrue(report["candidate_written"])
            self.assertFalse(report["published"])
            self.assertIsNone(report["export_error"])

    def test_failed_candidate_export_status(self):
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            countries, articles = build_dataset()

            self.assertTrue(export_results(
                countries,
                articles,
                output_dir,
                publish=True,
            ))

            candidate_path = output_dir / "countries_candidate.json"
            final_path = output_dir / "countries.json"

            previous_candidate = candidate_path.read_bytes()
            previous_final = final_path.read_bytes()

            countries[0]["density"] = float("nan")

            with self.assertRaises(ValueError):
                export_results(
                    countries,
                    articles,
                    output_dir,
                    publish=True,
                )

            with (output_dir / "quality_report.json").open(
                encoding="utf-8"
            ) as file:
                report = json.load(file)

            self.assertEqual(
                report["export_status"], "failed"
            )
            self.assertFalse(report["candidate_written"])
            self.assertFalse(report["published"])
            self.assertIsNotNone(report["export_error"])

            self.assertEqual(
                candidate_path.read_bytes(),
                previous_candidate
            )

            self.assertEqual(
                final_path.read_bytes(),
                previous_final
            )

    def test_failed_publication_status(self):
        with TemporaryDirectory() as directory:
            output_dir = Path(directory)
            countries, articles = build_dataset()

            def simulate_write(path, data):
                if path.name == "countries.json":
                    raise OSError("Simulated publication failure")

                write_json_atomic(path, data)

            with patch(
                "exporter.write_json_atomic",
                side_effect=simulate_write,
            ):
                with self.assertRaises(OSError):
                    export_results(
                        countries,
                        articles,
                        output_dir,
                        publish=True,
                    )

            with (output_dir / "quality_report.json").open(
                encoding="utf-8"
            ) as file:
                report = json.load(file)

            self.assertEqual(report["export_status"], "failed")
            self.assertTrue(report["candidate_written"])
            self.assertFalse(report["published"])
            self.assertIsNotNone(report["export_error"])

            self.assertTrue(
                (output_dir / "countries_candidate.json").exists()
            )

            self.assertFalse(
                (output_dir / "countries.json").exists()
            )

if __name__ == "__main__":
    unittest.main()