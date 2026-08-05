"""The widgets client."""

RETRIES = 5
TIMEOUT = 30


class Client:
    """An API client."""

    def __init__(self, base_url, retries=3):
        """Build a client.

        Args:
            base_url: Where the API lives.
            retries: How many times to retry (default: 3).
            verify: Whether to check certificates.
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

    def close(self, force=False):
        """Close the client.

        :param force: Whether to close even with requests in flight.
        :rtype: None
        """
        return force


def health():
    """Check the service is up."""
    return "pong"


def summarise(rows, scale=4):
    """Summarise rows.

    Parameters
    ----------
    rows : list[int]
        The rows to summarise.
    scale : int
        Multiplier, defaults to 2.

    Returns
    -------
    int
        The total.
    """
    return rows
