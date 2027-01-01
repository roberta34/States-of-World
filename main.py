"""Entry point for the States of the World project."""

import argparse
import json
import time
from pathlib import Path

from requests.exceptions import RequestException

from crawler import fetch_country_page
from country_parser import parse_country
from exporter import export_results, write_json_atomic
from neighbors_parser import parse_neighbors
from timezone_parser import parse_timezone_table


MANIFEST_PATH = (
    Path(__file__).resolve().parent
    / "data"
    / "manifest.json"
)

BORDERS_PAGE = (
    "List_of_countries_and_territories_by_number_of_land_borders"
)

TIMEZONE_SOURCES = {
    "Canada": "Time_in_Canada",
}

PILOT_ARTICLES = [
    "Romania",
    "France",
    "Switzerland",
    "South_Africa",
    "Japan",
    "India",
    "Canada",
    "Vatican_City",
    "State_of_Palestine",
    "Denmark",
    "Netherlands",
]


def load_manifest() -> dict[str, dict]:
    """Load and validate the discovered country manifest."""

    manifest = json.loads(
        MANIFEST_PATH.read_text(encoding="utf-8")
    )

    countries = manifest["countries"]

    if len(countries) != 195:
        raise ValueError(
            f"Expected 195 countries, found {len(countries)}"
        )

    if manifest["total_countries"] != len(countries):
        raise ValueError("Manifest country count mismatch")

    countries_by_article = {}

    for country in countries:
        article = country["article"]

        if article in countries_by_article:
            raise ValueError(
                f"Duplicate article in manifest: {article}"
            )

        countries_by_article[article] = country

    return countries_by_article


def select_articles(
    manifest: dict[str, dict],
    *,
    pilot: bool = False,
    crawl: bool = False,
) -> list[str]:
    """Select country articles for the requested execution mode."""

    if crawl:
        return list(manifest)

    articles = PILOT_ARTICLES.copy() if pilot else ["Romania"]

    for article in articles:
        if article not in manifest:
            raise ValueError(
                f"Article not found in manifest: {article}"
            )

    return articles


def main() -> None:
    """Download, parse, validate and export country information."""

    parser = argparse.ArgumentParser(
        description="Collect country information from Wikipedia."
    )

    mode = parser.add_mutually_exclusive_group()

    mode.add_argument(
        "--pilot",
        action="store_true",
        help="Test the crawler on multiple countries."
    )

    mode.add_argument(
        "--crawl",
        action="store_true",
        help="Collect information for all countries."
    )

    parser.add_argument(
        "--refresh",
        action="store_true",
        help="Download fresh Wikipedia pages instead of using cache."
    )

    args = parser.parse_args()

    # Temporarily prevent full crawling before integration tests.
    if args.crawl:
        parser.error(
            "Full crawl requires completed integration tests."
        )

    # Start measuring collection duration.
    started_at = time.perf_counter()

    try:
        manifest = load_manifest()

        articles = select_articles(
            manifest,
            pilot=args.pilot,
            crawl=args.crawl
        )

        borders_html = fetch_country_page(
            BORDERS_PAGE,
            refresh=args.refresh
        )

    except (RequestException, OSError, ValueError) as error:
        print(f"Error: {error}")
        raise SystemExit(1)

    successful = 0
    countries: list[dict] = []
    crawl_errors: list[dict] = []

    for index, article in enumerate(articles, start=1):

        # Display collection progress.
        if args.pilot or args.crawl:
            print(
                f"\n[{index}/{len(articles)}] {article}",
                flush=True
            )

        # Download and parse the country article.
        try:
            html = fetch_country_page(
                article,
                refresh=args.refresh
            )

            country = parse_country(html)

            country["country_id"] = article
            country["source_url"] = manifest[article]["url"]

        except (RequestException, OSError, ValueError) as error:
            crawl_errors.append({
                "article": article,
                "stage": "country_fetch_and_parse",
                "error": str(error)
            })

            print(f"Country parsing error: {error}")
            continue

        # Resolve incomplete time zone information.
        if country["timezone"] is None:
            timezone_page = TIMEZONE_SOURCES.get(article)

            if timezone_page is not None:
                try:
                    timezone_html = fetch_country_page(
                        timezone_page,
                        refresh=args.refresh
                    )

                    country["timezone"] = parse_timezone_table(
                        timezone_html
                    )

                except (RequestException, OSError, ValueError) as error:
                    crawl_errors.append({
                        "article": article,
                        "stage": "timezone",
                        "error": str(error)
                    })

                    print(f"Timezone parsing error: {error}")

        # Extract land-border neighbors.
        try:
            country["neighbors"] = parse_neighbors(
                borders_html,
                country["name"]
            )

        except ValueError as error:
            country["neighbors"] = None

            crawl_errors.append({
                "article": article,
                "stage": "neighbors",
                "error": str(error)
            })

            print(f"Neighbors parsing error: {error}")

        # Store the collected country information.
        countries.append(country)

        # Display detailed information only in single and pilot modes.
        if not args.crawl:
            print(json.dumps(
                country,
                indent=4,
                ensure_ascii=False
            ))

        # Identify missing fields.
        missing_fields = [
            field
            for field, value in country.items()
            if value is None
        ]

        if missing_fields:
            print("Missing fields:", ", ".join(missing_fields))
        else:
            successful += 1

    # Calculate collection duration before validation and export.
    collection_duration = round(
        time.perf_counter() - started_at,
        3
    )

    # Display pilot results.
    if args.pilot:
        print("\n--- PILOT SUMMARY ---")
        print(f"Tested countries: {len(articles)}")
        print(f"Countries without missing fields: {successful}")
        print(f"Collected countries: {len(countries)}")

    # Select the output directory based on the execution mode.
    if args.crawl:
        output_dir = MANIFEST_PATH.parent
    elif args.pilot:
        output_dir = MANIFEST_PATH.parent / "pilot"
    else:
        output_dir = MANIFEST_PATH.parent / "single"

    # Validate and export the collected country information.
    try:
        # Generate the crawl execution report.
        crawl_report = {
            "expected_countries": len(articles),
            "collected_countries": len(countries),
            "failed_countries": len(articles) - len(countries),
            "collection_duration_seconds": collection_duration,
            "error_count": len(crawl_errors),
            "errors": crawl_errors
        }

        write_json_atomic(
            output_dir / "crawl_report.json",
            crawl_report
        )

        # Validate and export the candidate dataset.
        export_results(
            countries,
            articles,
            output_dir,
            check_all_neighbors=args.crawl,
            publish=False
        )

        report = json.loads(
            (output_dir / "quality_report.json").read_text(
                encoding="utf-8"
            )
        )

    except (OSError, ValueError, TypeError) as error:
        print(f"Export error: {error}")
        raise SystemExit(1)

    # Display validation and export results.
    print("\n--- VALIDATION SUMMARY ---")
    print(f"Expected countries: {report['expected_countries']}")
    print(f"Collected countries: {report['collected_countries']}")
    print(f"Valid countries: {report['individually_valid_countries']}")
    print(f"Dataset valid: {report['valid']}")
    print(f"Density warnings: {len(report['density_warnings'])}")
    print(f"Crawl errors: {len(crawl_errors)}")
    print(f"Collection duration: {collection_duration} seconds")
    print(f"Export status: {report['export_status']}")
    print(f"Published: {report['published']}")
    print(f"Output directory: {output_dir}")

    if not report["valid"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()