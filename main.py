"""Entry point for the States of the World project."""

import argparse
import json
import time
from pathlib import Path

from requests.exceptions import RequestException

from crawler import fetch_country_page
from country_parser import parse_country
from exporter import export_results, write_json_atomic
from neighbors_parser import (
    COUNTRY_ROW_ALIASES,
    extract_border_entities,
    extract_external_affiliation,
    parse_neighbors,
)
from timezone_parser import parse_timezone_table
from discovery import (
    ARTICLE_OVERRIDES,
    PAGE_NAME as DISCOVERY_PAGE,
    PAGE_URL as DISCOVERY_URL,
    is_external_status,
    parse_entities,
)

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


def build_country_lookup(
    manifest: dict[str, dict],
    countries: list[dict]
) -> dict[str, str]:
    """Build an unambiguous mapping from aliases to country names."""

    parsed_names = {}

    for country in countries:
        name = country.get("name")

        if isinstance(name, str) and name.strip():
            parsed_names[country["country_id"]] = name

    canonical_names = {}
    alias_candidates: dict[str, set[str]] = {}

    for article, record in manifest.items():

        # Prefer the name extracted from the actual country page.
        canonical_name = parsed_names.get(
            article,
            record["name"]
        )

        canonical_names[article] = canonical_name

        # Collect known names from the manifest and article.
        names = {
            canonical_name,
            record["name"],
            article.replace("_", " ")
        }

        # Include existing aliases from the border table.
        for name in tuple(names):
            row_name = COUNTRY_ROW_ALIASES.get(
                name.casefold()
            )

            if row_name:
                names.add(row_name)

        # Associate each normalized alias with its article identifier.
        for name in names:
            key = " ".join(
                name.replace("_", " ").split()
            ).casefold()

            if key:
                alias_candidates.setdefault(
                    key, set()
                ).add(article)

    # Ignore ambiguous aliases instead of selecting an arbitrary country.
    return {
        alias: canonical_names[next(iter(articles))]
        for alias, articles in alias_candidates.items()
        if len(articles) == 1
    }


def find_external_candidates(
    countries: list[dict],
    country_lookup: dict[str, str]
) -> set[str]:
    """Identify neighbor names not resolved within the country scope."""
    known_names = set(country_lookup)

    known_names.update(
        name.strip().casefold()
        for name in country_lookup.values()
    )

    candidates = set()

    for country in countries:
        neighbors = country.get("neighbors")

        if not isinstance(neighbors, list):
            continue

        for neighbor in neighbors:
            if isinstance(neighbor, str):
                key = neighbor.strip().casefold()

                if key and key not in known_names:
                    candidates.add(key)

    return candidates


def build_external_catalog(
    manifest: dict[str, dict],
    candidate_names: set[str],
    discovered_entities: list[dict[str, str]],
    border_entities: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Build a catalog of source-backed external neighbor entities."""
    known_articles = {
        article.replace(" ", "_").casefold()
        for article in manifest
    }

    catalog = {}

    for entity in discovered_entities + border_entities:
        key = entity["name"].strip().casefold()

        article = ARTICLE_OVERRIDES.get(
            entity["article"],
            entity["article"]
        )

        article_key = article.replace(" ", "_").casefold()

        # Include only entities encountered as external neighbors.
        if key not in candidate_names:
            continue

        # Do not classify in-scope countries as external entities.
        if article_key in known_articles:
            continue

        previous = catalog.get(key)

        if (
            previous is not None
            and previous["article"] != entity["article"]
        ):
            raise ValueError(
                f"Conflicting external entity identity: "
                f"{entity['name']}"
            )

        catalog.setdefault(key, dict(entity))

    return sorted(
        catalog.values(),
        key=lambda entity: entity["name"].casefold()
    )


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

    # First stage: collect and parse country articles.
    for index, article in enumerate(articles, start=1):

        if args.pilot or args.crawl:
            print(
                f"\n[{index}/{len(articles)}] {article}",
                flush=True
            )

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

        countries.append(country)

    # Build the lookup after collecting all available country names.
    country_lookup = build_country_lookup(
        manifest,
        countries
    )

    # Second stage: extract and normalize land-border neighbors.
    if args.pilot or args.crawl:
        print("\n--- RESOLVING LAND-BORDER NEIGHBORS ---")

    for country in countries:

        article = country["country_id"]

        try:
            country["neighbors"] = parse_neighbors(
                borders_html,
                country.get("name") or article,
                country_lookup
            )

        except ValueError as error:
            country["neighbors"] = None

            crawl_errors.append({
                "article": article,
                "stage": "neighbors",
                "error": str(error)
            })

            print(f"Neighbors parsing error: {article}: {error}")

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
            print(
                f"{article} - Missing fields:",
                ", ".join(missing_fields)
            )
        else:
            successful += 1

    # Identify and resolve external neighbor entities.
    external_entities = []

    candidate_names = find_external_candidates(
        countries,
        country_lookup
    )

    if candidate_names:

        try:
            discovery_html = fetch_country_page(
                DISCOVERY_PAGE,
                refresh=args.refresh
            )

            discovered_entities = [
                {
                    **entity,
                    "source_url": DISCOVERY_URL
                }
                for entity in parse_entities(discovery_html)
                if is_external_status(entity["status"])
            ]

            borders_source_url = (
                f"https://en.wikipedia.org/wiki/{BORDERS_PAGE}"
            )

            border_entities = extract_border_entities(
                borders_html,
                borders_source_url
            )

            external_entities = build_external_catalog(
                manifest,
                candidate_names,
                discovered_entities,
                border_entities
            )

            # Enrich external entities with source-backed affiliations.
            for entity in external_entities:
                try:
                    entity_html = fetch_country_page(
                        entity["article"],
                        refresh=args.refresh
                    )

                    affiliation = extract_external_affiliation(
                        entity_html,
                        country_lookup,
                        entity["url"]
                    )

                    if affiliation is not None:
                        entity.update(affiliation)

                except (RequestException, OSError, ValueError) as error:
                    crawl_errors.append({
                        "article": entity["article"],
                        "stage": "external_affiliation",
                        "error": str(error)
                    })

                    print(f"External affiliation error: {error}")

            print(
                "Identified external entities:",
                len(external_entities)
            )

        except (RequestException, OSError, ValueError) as error:
            crawl_errors.append({
                "article": DISCOVERY_PAGE,
                "stage": "external_entities",
                "error": str(error)
            })

            print(f"External entity discovery error: {error}")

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

        export_results(
            countries,
            articles,
            output_dir,
            check_all_neighbors=args.crawl,
            publish=False,
            external_entities=external_entities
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
