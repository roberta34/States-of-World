"""Tests for the Wikipedia HTTP client."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import requests

from crawler import download_page, fetch_country_page


def create_response(status_code: int) -> requests.Response:
    """Create a simulated HTTP response."""

    response = requests.Response()
    response.status_code = status_code
    response._content = b"Test successful"
    response.encoding = "utf-8"
    response.url = "https://example.com"

    return response


class TestCrawler(unittest.TestCase):
    """Test HTTP requests, caching and retry behavior."""

    def setUp(self) -> None:
        """Disable real HTTP requests and waiting."""

        get_patch = patch("crawler.SESSION.get")
        sleep_patch = patch("crawler.time.sleep")
        state_patch = patch(
            "crawler._last_request_finished",
            None
        )

        self.mock_get = get_patch.start()
        self.mock_sleep = sleep_patch.start()
        state_patch.start()

        self.addCleanup(get_patch.stop)
        self.addCleanup(sleep_patch.stop)
        self.addCleanup(state_patch.stop)

    def test_successful_download(self) -> None:
        """Verify a successful HTTP request."""

        self.mock_get.return_value = create_response(200)

        result = download_page("https://example.com")

        self.assertEqual(result, "Test successful")
        self.assertEqual(self.mock_get.call_count, 1)

    def test_retry_after_timeout(self) -> None:
        """Verify recovery from a temporary timeout."""

        self.mock_get.side_effect = [
            requests.exceptions.Timeout(),
            create_response(200),
        ]

        result = download_page("https://example.com")

        self.assertEqual(result, "Test successful")
        self.assertEqual(self.mock_get.call_count, 2)

    def test_no_retry_for_404(self) -> None:
        """Verify that a permanent HTTP error is not retried."""

        self.mock_get.return_value = create_response(404)

        with self.assertRaises(requests.exceptions.HTTPError):
            download_page("https://example.com")

        self.assertEqual(self.mock_get.call_count, 1)

    def test_retry_after_429(self) -> None:
        """Verify that Retry-After is respected."""

        response = create_response(429)
        response.headers["Retry-After"] = "7"

        self.mock_get.side_effect = [
            response,
            create_response(200),
        ]

        result = download_page("https://example.com")

        self.assertEqual(result, "Test successful")
        self.assertEqual(self.mock_get.call_count, 2)
        self.mock_sleep.assert_any_call(7)

    def test_retry_limit(self) -> None:
        """Verify that retry attempts are bounded."""

        self.mock_get.side_effect = requests.exceptions.Timeout()

        with self.assertRaises(requests.exceptions.Timeout):
            download_page("https://example.com")

        self.assertEqual(self.mock_get.call_count, 3)

    def test_cache(self) -> None:
        """Verify that cached pages avoid additional requests."""

        self.mock_get.return_value = create_response(200)

        with TemporaryDirectory() as directory:
            with patch("crawler.CACHE_DIR", Path(directory)):
                first = fetch_country_page("Romania")
                second = fetch_country_page("Romania")

                self.assertEqual(first, second)
                self.assertEqual(self.mock_get.call_count, 1)


if __name__ == "__main__":
    unittest.main()