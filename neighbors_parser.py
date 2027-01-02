"""Extract land-border neighbors from Wikipedia."""

import re

from bs4 import BeautifulSoup, Tag
from urllib.parse import unquote, urljoin, urlsplit


COUNTRY_ROW_ALIASES = {
    "denmark": "Denmark, Kingdom of",
    "netherlands": "Netherlands, Kingdom of",
    "the bahamas": "Bahamas",
    "bahamas, the": "Bahamas",
    "georgia (country)": "Georgia",
    "republic of ireland": "Ireland",
}

NEIGHBOR_ALIASES = {
    "greenland (denmark)": "Denmark",
    "sint maarten (netherlands)": "Netherlands",
    "saint martin (france)": "France",
    "gaza strip (state of palestine)": "Palestine",
    "west bank (state of palestine)": "Palestine",
}


def extract_row_name(cell: Tag) -> str:
    """Extract the primary country name from a table cell."""
    bold = cell.find("b")

    if bold:
        for link in bold.find_all("a"):
            name = link.get_text(" ", strip=True)

            if name:
                return name

    return cell.get_text(" ", strip=True)


def normalize_neighbor(
    name: str,
    country_lookup: dict[str, str] | None = None
) -> str:
    """Normalize neighbor names using known country identities."""
    name = re.sub(r"\s+", " ", name).strip()

    # Remove annotations describing included enclaves.
    name = re.sub(
        r"\s*\(\d+\)\s*,\s*including\b.*$",
        "",
        name,
        flags=re.IGNORECASE
    )

    # Remove the number of distinct borders.
    name = re.sub(r"\s*\(\d+\)\s*$", "", name)

    # Normalize whitespace inside parentheses.
    name = re.sub(r"\(\s+", "(", name)
    name = re.sub(r"\s+\)", ")", name)

    name = name.strip()

    if country_lookup is not None:

        # Resolve direct country names.
        canonical_name = country_lookup.get(name.casefold())

        if canonical_name is not None:
            return canonical_name

        # Resolve explicitly stated territorial affiliations.
        affiliation = re.search(r"\(([^()]+)\)$", name)

        if affiliation:
            parent_name = affiliation.group(1).strip()

            canonical_name = country_lookup.get(
                parent_name.casefold()
            )

            if canonical_name is not None:
                return canonical_name

    # Preserve compatibility with existing aliases.
    normalized = NEIGHBOR_ALIASES.get(name.casefold(), name)

    if country_lookup is not None:
        return country_lookup.get(
            normalized.casefold(), normalized
        )

    return normalized


def parse_neighbors(
    html: str,
    country: str,
    country_lookup: dict[str, str] | None = None
) -> list[str] | None:
    """Extract and reconcile land-border neighbors for a country."""
    soup = BeautifulSoup(html, "html.parser")

    # Normalize country names originating from article identifiers.
    country = country.replace("_", " ").strip()

    target_name = COUNTRY_ROW_ALIASES.get(
        country.casefold(), country
    )

    # Collect all rows matching the requested country.
    matching_rows: list[set[str]] = []

    for table in soup.find_all("table", class_="wikitable"):
        headers = table.find_all("th")

        if not any(
            "land border neighbours" in header.get_text(
                " ", strip=True
            ).lower()
            for header in headers
        ):
            continue

        for row in table.find_all("tr"):
            cells = row.find_all(["th", "td"], recursive=False)

            if len(cells) < 6:
                continue

            for cell in cells:
                for reference in cell.select(".reference, .mw-ref"):
                    if reference.parent is not None:
                        reference.decompose()

            name = extract_row_name(cells[0])

            if name.casefold() != target_name.casefold():
                continue

            expected_count = int(
                cells[-2].get_text(strip=True)
            )

            if expected_count == 0:
                matching_rows.append(set())
                continue

            neighbors_cell = cells[-1]

            # Preserve line break separators.
            for separator in neighbors_cell.find_all("br"):
                separator.replace_with("|||")

            # Preserve both boundaries of paragraphs and list items.
            for item in neighbors_cell.find_all(["li", "p"]):
                item.insert_before("|||")
                item.insert_after("|||")

            text = neighbors_cell.get_text(" ", strip=True)
            raw_neighbors = set()

            for entry in text.split("|||"):
                if ":" not in entry:
                    continue

                neighbor = entry.split(":", 1)[0].strip()

                neighbor = re.sub(
                    r"\s*\(\d+\)\s*$", "", neighbor
                ).strip()

                if neighbor:
                    raw_neighbors.add(neighbor)

            # Resolve country identities and remove duplicates.
            neighbors = {
                normalize_neighbor(neighbor, country_lookup)
                for neighbor in raw_neighbors
            }

            # Validate the source count before or after normalization.
            if expected_count not in (
                len(raw_neighbors),
                len(neighbors)
            ):
                raise ValueError(
                    f"Unexpected neighbor count for {country}: "
                    f"expected {expected_count}, "
                    f"found {len(raw_neighbors)} raw and "
                    f"{len(neighbors)} normalized"
                )

            matching_rows.append(neighbors)

    # No matching country row was found.
    if not matching_rows:
        return None

    # Select the most comprehensive matching row.
    largest = max(matching_rows, key=len)

    # Reject conflicting rows instead of merging them arbitrarily.
    if not all(
        neighbors.issubset(largest)
        for neighbors in matching_rows
    ):
        raise ValueError(
            f"Conflicting neighbor rows for {country}"
        )

    return sorted(largest)

def extract_border_entities(
    html: str,
    source_url: str
) -> list[dict[str, str]]:
    """Extract geographic entity identities from land-border tables."""
    soup = BeautifulSoup(html, "html.parser")
    entities = {}

    for table in soup.find_all("table", class_="wikitable"):
        headers = table.find_all("th")

        if not any(
            "land border neighbours" in header.get_text(
                " ", strip=True
            ).lower()
            for header in headers
        ):
            continue

        for row in table.find_all("tr"):
            cells = row.find_all(["th", "td"], recursive=False)

            if len(cells) < 6:
                continue

            bold = cells[0].find("b")

            if bold is None:
                continue

            for link in bold.find_all("a", href=True):
                name = link.get_text(" ", strip=True)
                url = urljoin(source_url, link["href"])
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

                if not article or ":" in article:
                    continue

                key = (name.casefold(), article)

                entities[key] = {
                    "name": name,
                    "article": article,
                    "url": url,
                    "source_url": source_url,
                }

                break

    return sorted(
        entities.values(),
        key=lambda entity: entity["name"].casefold()
    )

def extract_external_affiliation(
    html: str,
    country_lookup: dict[str, str],
    source_url: str,
) -> dict[str, str] | None:
    """Extract explicitly stated international recognition affiliations."""
    soup = BeautifulSoup(html, "html.parser")
    affiliations = {}

    for paragraph in soup.find_all("p"):
        text = paragraph.get_text(" ", strip=True)
        text = re.sub(r"\s+", " ", text).strip()

        if len(text) < 100:
            continue

        for link in paragraph.find_all("a", href=True):
            label = link.get_text(" ", strip=True)

            if not label:
                continue

            pattern = (
                r"\brecogni[sz]ed by "
                r"(?:most countries|the international community)"
                r"\s+as part of\s+"
                + re.escape(label)
                + r"(?!\w)"
            )

            match = re.search(pattern, text, re.IGNORECASE)

            if match is None:
                continue

            url = urljoin(source_url, link["href"])
            parsed_url = urlsplit(url)

            if parsed_url.netloc != "en.wikipedia.org":
                continue

            if not parsed_url.path.startswith("/wiki/"):
                continue

            article = unquote(
                parsed_url.path.removeprefix("/wiki/")
            )

            key = article.replace("_", " ").casefold()
            canonical_name = country_lookup.get(key)

            if canonical_name is not None:
                affiliations[canonical_name] = {
                    "affiliation_country": canonical_name,
                    "affiliation_evidence": match.group(0),
                    "affiliation_source_url": source_url,
                }

        # Inspect only the first substantial introductory paragraph.
        break

    if len(affiliations) == 1:
        return next(iter(affiliations.values()))

    return None