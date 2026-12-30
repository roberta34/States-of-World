"""Extract country information from Wikipedia HTML."""

import re
from urllib.parse import urlsplit
from decimal import Decimal
from bs4 import BeautifulSoup, Tag


NUMBER_PATTERN = r"(?:\d{1,3}(?:[,\s]\d{3})+|\d+)(?:\.\d+)?"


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

    # Remove references, coordinates and styling elements.
    for element in value.select(
        "sup, .reference, .mw-ref, .coordinates, "
        ".geo-inline, .geo, .geo-dms, .geo-dec, "
        ".geo-multi-punct, .geo-nondefault, .geo-default, "
        "style, script"
    ):
        if element.parent is not None:
            element.decompose()

    # Preserve separators between capital names.
    separator = "|||"

    for element in value.find_all(["br", "hr"]):
        element.replace_with(separator)

    for element in value.find_all(["li", "div", "p"]):
        element.insert_after(separator)

    text = value.get_text(" ", strip=True)

    # Remove explanatory text enclosed in parentheses.
    while re.search(r"\([^()]*\)", text):
        text = re.sub(r"\([^()]*\)", "", text)

    capitals = []

    for part in re.split(r"\|\|\||;", text):
        name = clean_capital(part).strip(" ,;:/")

        if not name:
            continue

        if name.casefold() in {
            "none",
            "no capital",
            "no official capital",
            "n/a",
        }:
            continue

        if name not in capitals:
            capitals.append(name)

    return capitals or None


def clean_cell_text(cell: Tag) -> str:
    """Extract text without Wikipedia references."""
    for element in cell.select(".reference, .mw-ref"):
        element.decompose()

    return cell.get_text(" ", strip=True)


def parse_number(text: str) -> float:
    """Convert a formatted numerical string into a float."""
    text = re.sub(r"[,\s]", "", text)

    return float(text)


def extract_population(text: str) -> int | None:
    """Extract population, including abbreviated numerical values."""

    match = re.match(
        rf"^\s*({NUMBER_PATTERN})(?![\d.,])"
        r"(?:\s*(thousand|million|billion)\b)?",
        text,
        flags=re.IGNORECASE
    )

    if match is None:
        return None

    number_text = re.sub(r"[,\s]", "", match.group(1))
    number = Decimal(number_text)

    multipliers = {
        "thousand": 1_000,
        "million": 1_000_000,
        "billion": 1_000_000_000,
    }

    unit = match.group(2)

    if unit is not None:
        number *= multipliers[unit.lower()]

    if number != number.to_integral_value():
        return None

    return int(number)


def extract_area(text: str) -> float | None:
    """Extract total area in square kilometers."""
    match = re.search(
        rf"(?<![\d.,])({NUMBER_PATTERN})\s*km\s*[²2]",
        text
    )

    if match:
        return parse_number(match.group(1))

    return None


def extract_density(text: str) -> float | None:
    """Extract population density per square kilometer."""
    match = re.search(
        rf"(?<![\d.,])({NUMBER_PATTERN})"
        r"\s*(?:(?:people|inhabitants)\s*)?"
        r"(?:/|per\s+)\s*km\s*[²2]",
        text
    )

    if match:
        return parse_number(match.group(1))

    return None


def extract_languages(value: Tag) -> list[str] | None:
    """Extract languages from an infobox cell."""

    # Remove references and styling elements.
    for element in value.select(
        "sup, .reference, .mw-ref, style, script"
    ):
        if element.parent is not None:
            element.decompose()

    # Remove secondary language sections.
    secondary_labels = (
        "languages with special status",
        "regional language",
        "minority language",
    )

    for section in value.select(".collapsible-list"):
        heading = section.find("div", recursive=False)

        if heading is None:
            continue

        heading_text = heading.get_text(
            " ", strip=True
        ).casefold()

        if any(
            label in heading_text
            for label in secondary_labels
        ):
            section.decompose()

    items = value.find_all("li")

    if items:
        texts = [
            item.get_text(" ", strip=True)
            for item in items
            if item.find_parent("li") is None
        ]
    else:
        for separator in value.find_all("br"):
            separator.replace_with(";")

        texts = [value.get_text(" ", strip=True)]

    languages = []

    for text in texts:
        # Remove explanations and percentages.
        while re.search(r"\([^()]*\)", text):
            text = re.sub(r"\([^()]*\)", "", text)

        for part in re.split(r"[,;•]", text):
            language = re.sub(r"\s+", " ", part).strip()

            if not language:
                continue

            # Ignore summaries such as "12 languages".
            if re.fullmatch(
                r"\d+\s+languages?",
                language,
                flags=re.IGNORECASE
            ):
                continue

            if language.casefold() in {"none", "n/a"}:
                continue

            if language not in languages:
                languages.append(language)

    return languages or None

def extract_timezones(text: str) -> list[str]:
    """Extract and normalize UTC offsets."""
    text = text.replace("−", "-")
    timezones = []

    pattern = r"UTC(?:\s*([+-])\s*(\d{1,2})(?::(\d{2}))?)?"

    for match in re.finditer(pattern, text):
        sign = match.group(1) or "+"
        hours = int(match.group(2) or 0)
        minutes = int(match.group(3) or 0)

        if hours > 14 or minutes > 59:
            continue

        if hours == 14 and minutes != 0:
            continue

        if hours == 0 and minutes == 0:
            sign = "+"

        timezone = f"UTC{sign}{hours:02d}:{minutes:02d}"

        if timezone not in timezones:
            timezones.append(timezone)

    return timezones

def extract_political_system(text: str) -> str | None:
    """Extract and normalize the political system."""
    text = re.sub(r"\s+", " ", text).strip()

    return text or None


def parse_country(html: str) -> dict:
    """Extract country information from an HTML page."""
    soup = BeautifulSoup(html, "html.parser")

    heading = soup.find("h1")
    infobox = soup.find("table", class_="infobox")

    if heading is None or infobox is None:
        raise ValueError("Country heading or infobox not found.")

    name = heading.get_text(strip=True)
    capital = None
    population = None
    area = None
    density = None
    languages = None
    national_languages = None
    timezones = []
    political_system = None
    section = None
    population_candidates = []

    for row in infobox.find_all("tr"):
        header = row.find("th", recursive=False)
        value = row.find("td", recursive=False)

        if header is None:
            continue

        label = clean_cell_text(header).lower()
        label = label.replace("•", "").strip()

        # Identify section headers.
        if label == "area":
            section = "area"
        elif label == "population":
            section = "population"
        elif value is None:
            section = None

        if value is None:
            continue

        text = clean_cell_text(value)

        # Capital
        if label.startswith("capital"):
            capital = extract_capital(value)

        elif label in ("government", "political system", "form of government"):
            political_system = extract_political_system(text)

        # Official languages
        # Official languages
        elif label.startswith("official") and "language" in label:
            extracted = extract_languages(value)

            if extracted:
                languages = list(dict.fromkeys(
                    (languages or []) + extracted
                ))

        # National languages
        elif label.startswith("national") and "language" in label:
            extracted = extract_languages(value)

            if extracted:
                national_languages = list(dict.fromkeys(
                    (national_languages or []) + extracted
                ))

        # Time zones, including daylight saving time
        elif (
            label.startswith("time zone")
            or label.startswith("timezone")
            or "dst" in label
            or label.startswith("summer time")
        ):
            for timezone in extract_timezones(text):
                if timezone not in timezones:
                    timezones.append(timezone)

        # Area
        elif label in ("area", "total area") or (
            section == "area" and label == "total"
        ):
            area = extract_area(text)


        elif label in ("density", "population density"):
            if density is None:
                density = extract_density(text)

        # Population
        elif label == "population" or (
            section == "population"
            and ("estimate" in label or "census" in label)
        ):
            number = extract_population(text)

            if number is not None:
                priority = 0

                if "estimate" in label:
                    priority = 2
                elif "census" in label:
                    priority = 1

                year_match = re.search(r"\b\d{4}\b", label)
                year = int(year_match.group()) if year_match else 0

                population_candidates.append(
                    (priority, year, number)
                )

    if population_candidates:
        population = max(
            population_candidates,
            key=lambda item: (item[0], item[1])
        )[2]

    return {
        "name": name,
        "capital": capital,
        "population": population,
        "area": area,
        "density": density,
        "language": languages or national_languages,
        "timezone": timezones or None,
        "political_system": political_system,
    }