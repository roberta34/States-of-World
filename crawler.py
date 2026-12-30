"""Download and cache country pages from Wikipedia."""

import atexit
import hashlib
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote

import requests


BASE_URL = "https://en.wikipedia.org/wiki/"

CACHE_DIR = (
    Path(__file__).resolve().parent / ".cache" / "wikipedia"
)

REQUEST_DELAY = 1.0
MAX_ATTEMPTS = 3
MAX_RETRY_WAIT = 60.0

RETRY_STATUS_CODES = {
    429,
    500,
    502,
    503,
    504,
}

SESSION = requests.Session()

SESSION.headers.update({
    "User-Agent": (
        "StatesOfTheWorld/1.0 "
        "(https://github.com/roberta34/States-of-World)"
    )
})

atexit.register(SESSION.close)

_last_request_finished = None


def wait_between_requests() -> None:
    """Maintain a minimum delay between HTTP requests."""

    if _last_request_finished is None:
        return

    elapsed = time.monotonic() - _last_request_finished

    if elapsed < REQUEST_DELAY:
        time.sleep(REQUEST_DELAY - elapsed)


def parse_retry_after(value: str | None) -> float | None:
    """Convert a Retry-After header into seconds."""

    if value is None:
        return None

    value = value.strip()

    if value.isdigit():
        return float(value)

    try:
        retry_date = parsedate_to_datetime(value)

        if retry_date.tzinfo is None:
            retry_date = retry_date.replace(
                tzinfo=timezone.utc
            )

        seconds = (
            retry_date - datetime.now(timezone.utc)
        ).total_seconds()

        return max(0.0, seconds)

    except (ValueError, TypeError, OverflowError):
        return None


def download_page(url: str) -> str:
    """Download a page with bounded retries."""

    global _last_request_finished

    for attempt in range(1, MAX_ATTEMPTS + 1):
        wait_between_requests()

        try:
            response = SESSION.get(url, timeout=15)
            response.raise_for_status()

            return response.text

        except requests.exceptions.SSLError:
            raise

        except (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
        ):
            if attempt == MAX_ATTEMPTS:
                raise

            delay = 2 ** attempt

        except requests.exceptions.HTTPError as error:
            response = error.response

            if (
                response is None
                or response.status_code not in RETRY_STATUS_CODES
                or attempt == MAX_ATTEMPTS
            ):
                raise

            delay = 2 ** attempt

            retry_after = parse_retry_after(
                response.headers.get("Retry-After")
            )

            if retry_after is not None:
                delay = max(delay, retry_after)

            if delay > MAX_RETRY_WAIT:
                raise

        finally:
            _last_request_finished = time.monotonic()

        time.sleep(delay)

    raise RuntimeError("Download attempts exhausted.")


def fetch_country_page(
    country: str,
    refresh: bool = False
) -> str:
    """Return country HTML from cache or Wikipedia."""

    article = quote(
        country.replace(" ", "_"),
        safe=""
    )

    url = BASE_URL + article

    cache_key = hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()

    cache_path = CACHE_DIR / f"{cache_key}.html"

    if cache_path.exists() and not refresh:
        return cache_path.read_text(encoding="utf-8")

    html = download_page(url)

    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    temporary_path = cache_path.with_suffix(".tmp")

    temporary_path.write_text(
        html,
        encoding="utf-8"
    )

    temporary_path.replace(cache_path)

    return html