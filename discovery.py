"""Discover sovereign states and external entities from Wikipedia."""

import json
import re

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from bs4 import BeautifulSoup

from crawler import fetch_country_page


PAGE_NAME = "List_of_sovereign_states"
PAGE_URL = f"https://en.wikipedia.org/wiki/{PAGE_NAME}"

VALID_STATUSES = {
    "UN member state",
    "UN General Assembly observer state",
}

ARTICLE_OVERRIDES = {
    "Danish_Realm": "Denmark",
    "Kingdom_of_the_Netherlands": "Netherlands",
    "Palestine": "State_of_Palestine",
}


def normalize_status(status: str) -> str:
    """Normalize membership status labels from Wikipedia."""
    status = re.sub(
        r"^[A-Z]\s*(?=UN\b|No membership\b|Member of\b)",
        "",
        status
    ).strip()

    if status.startswith("UN General Assembly observer state"):
        return "UN General Assembly observer state"

    return status


def is_external_status(status: str) -> bool:
    """Identify entities outside the project's UN-based scope."""
    if status == "No membership":
        return True

    return re.fullmatch(
        r"Member of .+ UN speciali[sz]ed agenc(?:y|ies)",
        status
    ) is not None


def parse_entities(html: str) -> list[dict[str, str]]:
    """Extract country and external entity records from HTML."""
    soup = BeautifulSoup(html, "html.parser")

    entities = []
    seen_articles = set()

    for table in soup.find_all("table", class_="wikitable"):
        headers = [
            header.get_text(" ", strip=True)
            for header in table.find_all("th")
        ]

        if not any(
            "Membership within the UN System" in header
            for header in headers
        ):
            continue

        for row in table.find_all("tr"):
            cells = row.find_all(
                ["th", "td"],
                recursive=False
            )

            for cell in cells:
                for reference in cell.select(".reference, .mw-ref"):
                    if reference.parent is not None:
                        reference.decompose()

            for index, cell in enumerate(cells):

                status = normalize_status(
                    cell.get_text(" ", strip=True)
                )

                if index == 0:
                    continue

                # Accept both in-scope and external entities.
                if (
                    status not in VALID_STATUSES
                    and not is_external_status(status)
                ):
                    continue

                country_cell = cells[index - 1]

                for link in country_cell.find_all("a", href=True):
                    name = link.get_text(" ", strip=True)
                    url = urljoin(PAGE_URL, link["href"])
                    parsed_url = urlsplit(url)

                    if not name:
                        continue

                    if parsed_url.netloc != "en.wikipedia.org":
                        continue

                    if not parsed_url.path.startswith("/wiki/"):
                        continue

                    article = unquote(
                        parsed_url.path.removeprefix("/wiki/")
                    )

                    if ":" in article:
                        continue

                    if article in ARTICLE_OVERRIDES:
                        article = ARTICLE_OVERRIDES[article]

                        url = urljoin(
                            PAGE_URL,
                            f"/wiki/{article}"
                        )

                    if article not in seen_articles:
                        seen_articles.add(article)

                        entities.append({
                            "name": name,
                            "article": article,
                            "url": url,
                            "status": status,
                        })

                    break

    return sorted(
        entities,
        key=lambda entity: entity["name"].casefold()
    )


def discover_countries() -> list[dict[str, str]]:
    """Discover countries included in the project's scope."""
    html = fetch_country_page(PAGE_NAME)

    return [
        entity
        for entity in parse_entities(html)
        if entity["status"] in VALID_STATUSES
    ]


def discover_external_entities() -> list[dict[str, str]]:
    """Discover entities outside the project's defined scope."""
    html = fetch_country_page(PAGE_NAME)

    return [
        entity
        for entity in parse_entities(html)
        if is_external_status(entity["status"])
    ]


def save_manifest(countries: list[dict[str, str]]) -> None:
    """Validate and save the discovered country manifest."""

    status_counts = Counter(
        country["status"] for country in countries
    )

    unique_articles = {
        country["article"]
        for country in countries
    }

    if (
        len(countries) != 195
        or len(unique_articles) != 195
        or status_counts["UN member state"] != 193
        or status_counts["UN General Assembly observer state"] != 2
    ):
        raise ValueError("Invalid country manifest.")

    data_dir = Path(__file__).resolve().parent / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "source": PAGE_URL,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "total_countries": len(countries),
        "status_counts": dict(status_counts),
        "countries": countries,
    }

    manifest_path = data_dir / "manifest.json"

    manifest_path.write_text(
        json.dumps(manifest, indent=4, ensure_ascii=False),
        encoding="utf-8"
    )

    print(f"\nManifest saved to: {manifest_path}")


if __name__ == "__main__":
    countries = discover_countries()

    for index, country in enumerate(countries, start=1):
        print(
            f"{index}. {country['name']} - {country['article']}"
        )

    print(f"\nTotal countries: {len(countries)}")

    save_manifest(countries)

    status_counts = Counter(
        country["status"] for country in countries
    )

    for status, count in status_counts.items():
        print(f"{status}: {count}")

    print(
        "Unique articles:",
        len({country["article"] for country in countries})
    )