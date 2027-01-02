"""Automated tests for the crawler orchestrator."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch, call

from requests.exceptions import RequestException

import main


class TestMain(unittest.TestCase):
    """Test manifest selection and crawler integration."""

    def setUp(self):
        """Create an isolated synthetic country manifest."""

        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)

        self.data_dir = Path(temp_dir.name) / "data"
        self.data_dir.mkdir()

        self.manifest_path = self.data_dir / "manifest.json"

        articles = main.PILOT_ARTICLES + [
            f"Test_Country_{index}"
            for index in range(
                195 - len(main.PILOT_ARTICLES)
            )
        ]

        self.manifest = {
            "total_countries": 195,
            "countries": [
                {
                    "name": article.replace("_", " "),
                    "article": article,
                    "url": f"https://en.wikipedia.org/wiki/{article}"
                }
                for article in articles
            ]
        }

        self.write_manifest()

        patcher = patch(
            "main.MANIFEST_PATH",
            self.manifest_path
        )

        patcher.start()
        self.addCleanup(patcher.stop)

    def write_manifest(self):
        """Write the synthetic manifest to disk."""

        self.manifest_path.write_text(
            json.dumps(self.manifest),
            encoding="utf-8"
        )

    @staticmethod
    def fake_country(article):
        """Return synthetic country information for parser mocking."""

        return {
            "name": article.replace("_", " "),
            "capital": ["Example Capital"],
            "population": 1000,
            "area": 100.0,
            "density": 10.0,
            "language": ["Example Language"],
            "timezone": (
                None if article == "Canada"
                else ["UTC+00:00"]
            ),
            "political_system": "Example Republic"
        }

    def run_main(self, arguments, failed_article=None):
        """Execute the orchestrator without real HTTP requests."""

        def fake_fetch(article, refresh=False):
            if article == failed_article:
                raise RequestException("Simulated download error")

            return article

        with (
            patch("sys.argv", ["main.py"] + arguments),
            patch(
                "main.fetch_country_page",
                side_effect=fake_fetch
            ) as mock_fetch,
            patch(
                "main.parse_country",
                side_effect=self.fake_country
            ),
            patch(
                "main.parse_neighbors",
                return_value=[]
            ),
            patch(
                "main.parse_timezone_table",
                return_value=["UTC+00:00"]
            ),
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO())
        ):
            main.main()

        return mock_fetch.call_args_list

    def test_load_manifest(self):
        """Verify that all 195 articles are loaded."""

        manifest = main.load_manifest()

        self.assertEqual(len(manifest), 195)
        self.assertIn("Romania", manifest)

    def test_duplicate_manifest_article(self):
        """Verify that duplicate articles are rejected."""

        self.manifest["countries"][1] = (
            self.manifest["countries"][0].copy()
        )

        self.write_manifest()

        with self.assertRaises(ValueError):
            main.load_manifest()

    def test_select_articles(self):
        """Verify single, pilot and full article selection."""

        manifest = main.load_manifest()

        single = main.select_articles(manifest)

        pilot = main.select_articles(
            manifest,
            pilot=True
        )

        full = main.select_articles(
            manifest,
            crawl=True
        )

        self.assertEqual(single, ["Romania"])
        self.assertEqual(pilot, main.PILOT_ARTICLES)
        self.assertEqual(len(full), 195)

    def test_incompatible_modes(self):
        """Verify that pilot and crawl cannot be combined."""

        with self.assertRaises(SystemExit) as context:
            self.run_main(["--pilot", "--crawl"])

        self.assertEqual(context.exception.code, 2)

    def test_pilot_export(self):
        """Verify validated pilot export without publication."""

        full_report = self.data_dir / "quality_report.json"

        full_report.write_text(
            '{"existing_full_report": true}',
            encoding="utf-8"
        )

        self.run_main(["--pilot"])

        pilot_dir = self.data_dir / "pilot"

        report = json.loads(
            (pilot_dir / "quality_report.json").read_text(
                encoding="utf-8"
            )
        )

        countries = json.loads(
            (pilot_dir / "countries_candidate.json").read_text(
                encoding="utf-8"
            )
        )

        self.assertTrue(report["valid"])
        self.assertEqual(report["collected_countries"], 11)
        self.assertFalse(report["published"])

        self.assertEqual(len(countries), 11)

        self.assertEqual(
            countries[0]["country_id"],
            "Romania"
        )

        self.assertEqual(
            countries[0]["source_url"],
            "https://en.wikipedia.org/wiki/Romania"
        )

        self.assertFalse(
            (pilot_dir / "countries.json").exists()
        )

        self.assertEqual(
            json.loads(
                full_report.read_text(encoding="utf-8")
            ),
            {"existing_full_report": True}
        )

    def test_refresh_propagation(self):
        """Verify refresh propagation to all HTTP requests."""

        calls = self.run_main(["--pilot", "--refresh"])

        self.assertIn(
            call(main.BORDERS_PAGE, refresh=True),
            calls
        )

        self.assertIn(
            call("Romania", refresh=True),
            calls
        )

        self.assertIn(
            call("Time_in_Canada", refresh=True),
            calls
        )

        self.assertTrue(
            all(
                request.kwargs.get("refresh") is True
                for request in calls
            )
        )

    def test_failed_country_collection(self):
        """Verify reporting and validation after a download failure."""

        with self.assertRaises(SystemExit) as context:
            self.run_main(
                ["--pilot"],
                failed_article="France"
            )

        self.assertEqual(context.exception.code, 1)

        pilot_dir = self.data_dir / "pilot"

        crawl_report = json.loads(
            (pilot_dir / "crawl_report.json").read_text(
                encoding="utf-8"
            )
        )

        quality_report = json.loads(
            (pilot_dir / "quality_report.json").read_text(
                encoding="utf-8"
            )
        )

        self.assertEqual(
            crawl_report["collected_countries"],
            10
        )

        self.assertEqual(
            crawl_report["failed_countries"],
            1
        )

        self.assertEqual(crawl_report["error_count"], 1)

        self.assertEqual(
            crawl_report["errors"][0]["article"],
            "France"
        )

        self.assertEqual(
            crawl_report["errors"][0]["stage"],
            "country_fetch_and_parse"
        )

        self.assertFalse(quality_report["valid"])
        self.assertFalse(quality_report["published"])

    def test_single_country_export(self):
        """Verify that single-country output is isolated."""

        self.run_main([])

        single_dir = self.data_dir / "single"

        report = json.loads(
            (single_dir / "quality_report.json").read_text(
                encoding="utf-8"
            )
        )

        self.assertTrue(report["valid"])
        self.assertEqual(report["collected_countries"], 1)
        self.assertFalse(report["published"])

        self.assertFalse(
            (self.data_dir / "pilot").exists()
        )

    def test_full_crawl_export(self):
        """Verify collection of the entire synthetic manifest."""
        self.run_main(["--crawl"])

        report = json.loads(
            (self.data_dir / "quality_report.json").read_text(
                encoding="utf-8"
            )
        )

        candidates = json.loads(
            (self.data_dir / "countries_candidate.json").read_text(
                encoding="utf-8"
            )
        )

        manifest = json.loads(
            (self.data_dir / "manifest.json").read_text(
                encoding="utf-8"
            )
        )

        expected_ids = {
            record["article"]
            for record in manifest["countries"]
        }

        self.assertTrue(report["valid"])
        self.assertEqual(report["expected_countries"], 195)
        self.assertEqual(report["collected_countries"], 195)
        self.assertEqual(report["neighbor_check_mode"], "full")
        self.assertTrue(report["candidate_written"])
        self.assertEqual(report["export_status"], "completed")
        self.assertFalse(report["published"])
        self.assertEqual(len(candidates), 195)

        self.assertEqual(
            {country["country_id"] for country in candidates},
            expected_ids
        )

        self.assertFalse(
            (self.data_dir / "countries.json").exists()
        )

    def test_build_country_lookup(self):
        """Resolve aliases to names extracted from Wikipedia."""
        manifest = {
            "Georgia_(country)": {"name": "Georgia"},
            "Republic_of_Ireland": {"name": "Ireland"},
            "State_of_Palestine": {"name": "Palestine"},
            "France": {"name": "France"}
        }

        countries = [
            {
                "country_id": "Georgia_(country)",
                "name": "Georgia (country)"
            },
            {
                "country_id": "Republic_of_Ireland",
                "name": "Republic of Ireland"
            },
            {
                "country_id": "State_of_Palestine",
                "name": "Palestine"
            }
        ]

        lookup = main.build_country_lookup(manifest, countries)

        self.assertEqual(lookup["georgia"], "Georgia (country)")
        self.assertEqual(lookup["ireland"], "Republic of Ireland")
        self.assertEqual(lookup["state of palestine"], "Palestine")
        self.assertEqual(lookup["france"], "France")

    def test_ambiguous_country_alias(self):
        """Ensure ambiguous aliases are not resolved arbitrarily."""
        manifest = {
            "Example_A": {"name": "Shared name"},
            "Example_B": {"name": "Shared name"}
        }

        countries = [
            {
                "country_id": "Example_A",
                "name": "Example A"
            },
            {
                "country_id": "Example_B",
                "name": "Example B"
            }
        ]

        lookup = main.build_country_lookup(manifest, countries)

        self.assertNotIn("shared name", lookup)
        self.assertEqual(lookup["example a"], "Example A")
        self.assertEqual(lookup["example b"], "Example B")

    def test_find_external_candidates(self):
        """Identify only neighbors outside the known country scope."""
        countries = [
            {
                "neighbors": ["Example A", "External Example"]
            },
            {
                "neighbors": None
            }
        ]

        lookup = {
            "example a": "Example A"
        }

        self.assertEqual(
            main.find_external_candidates(countries, lookup),
            {"external example"}
        )

    def test_build_external_catalog(self):
        """Combine external entities from both Wikipedia sources."""
        manifest = {
            "Example_A": {"name": "Example A"}
        }

        discovered_entities = [
            {
                "name": "External A",
                "article": "External_A",
                "url": "https://en.wikipedia.org/wiki/External_A"
            }
        ]

        border_entities = [
            {
                "name": "External B",
                "article": "External_B",
                "url": "https://en.wikipedia.org/wiki/External_B"
            },
            {
                "name": "Example Alias",
                "article": "Example_A",
                "url": "https://en.wikipedia.org/wiki/Example_A"
            }
        ]

        catalog = main.build_external_catalog(
            manifest,
            {"external a", "external b", "example alias"},
            discovered_entities,
            border_entities
        )

        self.assertEqual(
            [entity["name"] for entity in catalog],
            ["External A", "External B"]
        )

    def test_conflicting_external_catalog(self):
        """Reject conflicting sources for the same external entity."""
        first = {
            "name": "External Example",
            "article": "First_Article",
            "url": "https://en.wikipedia.org/wiki/First_Article"
        }

        second = {
            "name": "External Example",
            "article": "Second_Article",
            "url": "https://en.wikipedia.org/wiki/Second_Article"
        }

        with self.assertRaises(ValueError):
            main.build_external_catalog(
                {},
                {"external example"},
                [first],
                [second]
            )

    def test_external_catalog_forwarded_to_exporter(self):
        """Verify that the external catalog reaches the exporter."""
        external_entity = {
            "name": "External Example",
            "article": "External_Example",
            "url": "https://en.wikipedia.org/wiki/External_Example",
            "status": "No membership"
        }

        with (
            patch(
                "main.find_external_candidates",
                return_value={"external example"}
            ),
            patch(
                "main.parse_entities",
                return_value=[external_entity]
            ),
            patch(
                "main.extract_border_entities",
                return_value=[]
            ),
            patch(
                "main.export_results",
                wraps=main.export_results
            ) as export_mock
        ):
            self.run_main(["--pilot"])

        export_mock.assert_called_once()

        catalog = export_mock.call_args.kwargs["external_entities"]

        self.assertEqual(len(catalog), 1)
        self.assertEqual(catalog[0]["name"], "External Example")


if __name__ == "__main__":
    unittest.main()