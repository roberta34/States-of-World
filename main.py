"""Entry point for the States of the World project."""

from bs4 import BeautifulSoup
from requests.exceptions import RequestException

from crawler import fetch_country_page


def main() -> None:
    """Test Wikipedia country page retrieval."""
    try:
        html = fetch_country_page("Romania")
        soup = BeautifulSoup(html, "html.parser")

        print("Page downloaded successfully!")
        print("Page title:", soup.title.get_text(strip=True))
        print("HTML size:", len(html.encode("utf-8")), "bytes")

    except RequestException as error:
        print(f"Download failed: {error}")


if __name__ == "__main__":
    main()