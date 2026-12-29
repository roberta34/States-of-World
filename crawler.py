"""Download country pages from Wikipedia."""

from urllib import response

import requests

BASE_URL = "https://en.wikipedia.org/wiki/"

def fetch_country_page(country : str) -> str:
    """Download and return the HTML of a country page."""

    url = BASE_URL + country.replace(" ", "_")

    headers = {
        "User-Agent": "StatesOfTheWorld/1.0 (Educational Python Project)"
    }

    response = requests.get(url, headers=headers, timeout=15)
    response.raise_for_status()

    return response.text