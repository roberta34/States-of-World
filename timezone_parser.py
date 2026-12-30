"""Extract and normalize Wikipedia time zone information."""

import re
from decimal import Decimal

from bs4 import BeautifulSoup


OFFSET_PATTERN = r"[+-]\s*\d{1,2}(?::\d{2}|\.\d+)?"

RANGE_PATTERN = re.compile(
    rf"\bUTC\s*{OFFSET_PATTERN}\s*"
    r"(?:to\b|[-–—])\s*"
    r"(?:UTC\s*)?[+-]?\s*\d{1,2}"
    r"(?::\d{2}|\.\d+)?",
    flags=re.IGNORECASE
)


def has_timezone_range(text: str) -> bool:
    """Check whether UTC offsets are expressed as a range."""

    text = text.replace("−", "-")

    return RANGE_PATTERN.search(text) is not None


def extract_timezones(text: str) -> list[str]:
    """Extract and normalize explicitly listed UTC offsets."""

    text = text.replace("−", "-")

    if has_timezone_range(text):
        return []

    pattern = (
        r"\bUTC\b(?:"
        r"\s*([+-])\s*(\d{1,2})"
        r"(?::(\d{2})|\.(\d+))?(?![\w.:])"
        r"|(?!\s*[+-]))"
    )

    timezones = []

    for match in re.finditer(pattern, text):
        sign = match.group(1) or "+"
        hours = int(match.group(2) or 0)
        minutes = int(match.group(3) or 0)

        decimal_part = match.group(4)

        if decimal_part is not None:
            fractional_minutes = (
                Decimal(f"0.{decimal_part}") * 60
            )

            if fractional_minutes != fractional_minutes.to_integral_value():
                continue

            minutes = int(fractional_minutes)

        max_hours = 14 if sign == "+" else 12

        if hours > max_hours or minutes > 59:
            continue

        if hours == max_hours and minutes != 0:
            continue

        if hours == 0 and minutes == 0:
            sign = "+"

        timezone = f"UTC{sign}{hours:02d}:{minutes:02d}"

        if timezone not in timezones:
            timezones.append(timezone)

    return timezones


def parse_timezone_table(html: str) -> list[str] | None:
    """Extract standard and DST offsets from a Wikipedia table."""

    soup = BeautifulSoup(html, "html.parser")

    for table in soup.find_all("table", class_="wikitable"):
        rows = table.find_all("tr")

        for index, row in enumerate(rows):
            headers = [
                cell.get_text(" ", strip=True).casefold()
                for cell in row.find_all(
                    ["th", "td"],
                    recursive=False
                )
            ]

            if "standard" not in headers or "dst" not in headers:
                continue

            timezones = []

            for data_row in rows[index + 1:]:
                cells = data_row.find_all(
                    ["th", "td"],
                    recursive=False
                )

                for cell in cells:
                    text = cell.get_text(" ", strip=True)

                    if not text.startswith("UTC"):
                        continue

                    for timezone in extract_timezones(text):
                        if timezone not in timezones:
                            timezones.append(timezone)

            if timezones:
                return timezones

    return None