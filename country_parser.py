"""Extract country information from Wikipedia HTML."""

import re
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, Tag


def clean_capital(text: str) -> str:
    """Remove geographical coordinates and unnecessary whitespace."""
    pattern = (
        r"\d+(?:[.,]\d+)?\s*°\s*"
        r"(?:\d+(?:[.,]\d+)?\s*['′]\s*)?"
        r'(?:\d+(?:[.,]\d+)?\s*["″]\s*)?'
        r"[NSEW]"
    )

    text = re.sub(pattern, "", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip(" /")


def extract_capital(value: Tag) -> list[str] | None:
    """Extract capital names from an infobox cell."""
    for element in value.select(
        "sup, .coordinates, .geo, .geo-dms, .geo-dec, "
        ".geo-multi-punct, .geo-nondefault, .geo-default"
    ):
        element.decompose()

    capitals = []

    for link in value.find_all("a", href=True):
        href = urlsplit(link["href"])

        if href.netloc and href.netloc != "en.wikipedia.org":
            continue

        if not href.path.startswith(("/wiki/", "./")):
            continue

        name = clean_capital(link.get_text(" ", strip=True))

        if name and name not in capitals:
            capitals.append(name)

    if not capitals:
        text = clean_capital(value.get_text(" ", strip=True))

        if text:
            capitals.append(text)

    return capitals or None


def parse_country(html: str) -> dict:
    """Extract country information from an HTML page."""
    soup = BeautifulSoup(html, "html.parser")

    heading = soup.find("h1")
    infobox = soup.find("table", class_="infobox")

    if heading is None or infobox is None:
        raise ValueError("Country heading or infobox not found.")

    name = heading.get_text(strip=True)
    capital = None

    for row in infobox.find_all("tr"):
        header = row.find("th", recursive=False)
        value = row.find("td", recursive=False)

        if header is None or value is None:
            continue

        label = header.get_text(" ", strip=True).lower()

        if label.startswith("capital"):
            capital = extract_capital(value)
            break

    return {
        "name": name,
        "capital": capital,
    }