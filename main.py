"""Entry point for the States of the World project."""

import json
import time

from requests.exceptions import RequestException

from crawler import fetch_country_page
from country_parser import parse_country
from neighbors_parser import parse_neighbors


def main() -> None:
    """Download and parse country information."""
    try:
        html = fetch_country_page("Romania")
        country = parse_country(html)

        time.sleep(1)

        borders_html = fetch_country_page(
            "List_of_countries_and_territories_by_number_of_land_borders"
        )

        country["neighbors"] = parse_neighbors(
            borders_html,
            country["name"]
        )

        print(json.dumps(country, indent=4, ensure_ascii=False))

    except (RequestException, ValueError) as error:
        print(f"Error: {error}")


if __name__ == "__main__":
    main()