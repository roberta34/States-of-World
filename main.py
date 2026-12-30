"""Entry point for the States of the World project."""

import argparse
import json
from pathlib import Path

from requests.exceptions import RequestException

from crawler import fetch_country_page
from country_parser import parse_country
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


def load_pilot_articles() -> list[str]:
    """Select pilot countries from the discovered manifest."""

    manifest = json.loads(
        MANIFEST_PATH.read_text(encoding="utf-8")
    )

    available_articles = {
        country["article"]
        for country in manifest["countries"]
    }

    for article in PILOT_ARTICLES:
        if article not in available_articles:
            raise ValueError(
                f"Article not found in manifest: {article}"
            )

    return PILOT_ARTICLES.copy()


def main() -> None:
    """Download and parse country information."""

    parser = argparse.ArgumentParser(
        description="Collect country information from Wikipedia."
    )

    parser.add_argument(
        "--pilot",
        action="store_true",
        help="Test the crawler on multiple countries."
    )

    args = parser.parse_args()

    try:
        articles = (
            load_pilot_articles()
            if args.pilot
            else ["Romania"]
        )

        borders_html = fetch_country_page(BORDERS_PAGE)

    except (RequestException, OSError, ValueError) as error:
        print(f"Error: {error}")
        return

    successful = 0

    for article in articles:
        if args.pilot:
            print(f"\n--- {article} ---")

        # Download and parse the country article.
        try:
            html = fetch_country_page(article)
            country = parse_country(html)

        except (RequestException, OSError, ValueError) as error:
            print(f"Country parsing error: {error}")
            continue

        # Resolve incomplete time zone information.
        if country["timezone"] is None:
            timezone_page = TIMEZONE_SOURCES.get(article)

            if timezone_page is not None:
                try:
                    timezone_html = fetch_country_page(
                        timezone_page
                    )

                    country["timezone"] = parse_timezone_table(
                        timezone_html
                    )

                except (RequestException, OSError, ValueError) as error:
                    print(f"Timezone parsing error: {error}")

        # Extract land-border neighbors.
        try:
            country["neighbors"] = parse_neighbors(
                borders_html,
                country["name"]
            )

        except ValueError as error:
            country["neighbors"] = None
            print(f"Neighbors parsing error: {error}")

        # Display country information.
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

    # Display pilot results.
    if args.pilot:
        print("\n--- PILOT SUMMARY ---")
        print(f"Tested countries: {len(articles)}")
        print(f"Countries without missing fields: {successful}")


if __name__ == "__main__":
    main()