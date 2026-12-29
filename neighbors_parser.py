"""Extract land-border neighbors from Wikipedia."""

import re

from bs4 import BeautifulSoup


def parse_neighbors(html: str, country: str) -> list[str] | None:
    """Extract land-border neighbors for a country."""
    soup = BeautifulSoup(html, "html.parser")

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
                    reference.decompose()

            name = cells[0].get_text(" ", strip=True)

            if name.casefold() != country.casefold():
                continue

            expected_count = int(
                cells[-2].get_text(strip=True)
            )

            if expected_count == 0:
                return []

            neighbors_cell = cells[-1]

            # Preserve the separation between neighbors.
            for separator in neighbors_cell.find_all("br"):
                separator.replace_with("|||")

            for item in neighbors_cell.find_all(["li", "p"]):
                item.insert_after("|||")

            text = neighbors_cell.get_text(" ", strip=True)
            neighbors = []

            for entry in text.split("|||"):
                if ":" not in entry:
                    continue

                neighbor = entry.split(":", 1)[0].strip()

                # Remove the number of distinct borders.
                neighbor = re.sub(
                    r"\s*\(\d+\)\s*$", "", neighbor
                ).strip()

                if neighbor and neighbor not in neighbors:
                    neighbors.append(neighbor)

            if len(neighbors) != expected_count:
                raise ValueError(
                    f"Unexpected neighbor count for {country}: "
                    f"expected {expected_count}, "
                    f"found {len(neighbors)}"
                )

            return sorted(neighbors)

    return None