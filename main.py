"""Entry point for the States of the World project."""

import json

from requests.exceptions import RequestException

from crawler import fetch_country_page
from country_parser import parse_country


def main() -> None:
    """Download and parse country information."""
    try:
        html = fetch_country_page("Romania")
        country = parse_country(html)

        print(json.dumps(country, indent=4, ensure_ascii=False))

    except (RequestException, ValueError) as error:
        print(f"Error: {error}")


if __name__ == "__main__":
    main()