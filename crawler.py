"""Download and cache country pages from Wikipedia."""

import atexit
import hashlib
import time
from pathlib import Path
from urllib.parse import quote

import requests


BASE_URL = "https://en.wikipedia.org/wiki/"

CACHE_DIR = (
    Path(__file__).resolve().parent / ".cache" / "wikipedia"
)

REQUEST_DELAY = 1.0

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


def fetch_country_page(
    country: str,
    refresh: bool = False
) -> str:
    """Return country HTML from cache or Wikipedia."""

    global _last_request_finished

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

    wait_between_requests()

    try:
        response = SESSION.get(url, timeout=15)
        response.raise_for_status()

        html = response.text

    finally:
        _last_request_finished = time.monotonic()

    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    temporary_path = cache_path.with_suffix(".tmp")

    temporary_path.write_text(
        html,
        encoding="utf-8"
    )

    temporary_path.replace(cache_path)

    return html