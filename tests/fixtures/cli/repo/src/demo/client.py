"""The demo client."""

TIMEOUT = 60


class Client:
    """An API client."""

    def __init__(self, base_url, retries=3):
        """Build a client.

        Args:
            base_url: Where the API lives.
            retries: How many times to retry (default: 3).
        """
        self.base_url = base_url

    def fetch(self, url, timeout_s=60) -> bytes:
        """Fetch one resource.

        Args:
            url: The address to fetch.
            timeout: Seconds to wait (default: 30).

        Returns:
            str: The response body.
        """
        return url
