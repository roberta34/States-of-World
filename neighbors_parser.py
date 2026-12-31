"""Extract land-border neighbors from Wikipedia."""

import re

from bs4 import BeautifulSoup, Tag


COUNTRY_ROW_ALIASES = {
    "denmark": "Denmark, Kingdom of",
    "netherlands": "Netherlands, Kingdom of",
}

NEIGHBOR_ALIASES = {
    "greenland (denmark)": "Denmark",
    "sint maarten (netherlands)": "Netherlands",
    "saint martin (france)": "France",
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


def normalize_neighbor(name: str) -> str:
    """Normalize a neighbor name and its territorial affiliation."""
    name = re.sub(r"\s+", " ", name).strip()

    # Remove the number of distinct borders.
    name = re.sub(r"\s*\(\d+\)\s*$", "", name)

    # Normalize whitespace inside parentheses.
    name = re.sub(r"\(\s+", "(", name)
    name = re.sub(r"\s+\)", ")", name)

    name = name.strip()

    return NEIGHBOR_ALIASES.get(name.casefold(), name)


def parse_neighbors(html: str, country: str) -> list[str] | None:
    """Extract land-border neighbors for a country."""
    soup = BeautifulSoup(html, "html.parser")

    target_name = COUNTRY_ROW_ALIASES.get(
        country.casefold(), country
    )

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
                return []

            neighbors_cell = cells[-1]

            for separator in neighbors_cell.find_all("br"):
                separator.replace_with("|||")

            for item in neighbors_cell.find_all(["li", "p"]):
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

            if len(raw_neighbors) != expected_count:
                raise ValueError(
                    f"Unexpected neighbor count for {country}: "
                    f"expected {expected_count}, "
                    f"found {len(raw_neighbors)}"
                )

            neighbors = {
                normalize_neighbor(neighbor)
                for neighbor in raw_neighbors
            }

            return sorted(neighbors)

    return None