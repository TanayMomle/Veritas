"""The widgets client.

Talks to the Widgets API over HTTP.
"""

TIMEOUT = 30


class Client:
    """An API client.

    Args:
        base_url: Where the API lives.
        retries (int): How many times to retry. Defaults to 3.
        session: A transport to reuse (default: None).
    """

    def fetch(self, url, timeout=30):
        """fetch(url, timeout=30)

        Fetch one resource.

        Args:
            url: The address to fetch.
            timeout: Seconds to wait before giving up (default: 30).
            headers: Extra headers to send. Defaults to whatever the session has.

        Returns:
            bytes: The response body.

        Raises:
            TimeoutError: If the server does not answer.

        Examples:
            >>> client = Client("https://api.example.com")
            >>> client.fetch(url, timeout=5)
            b'ok'
        """

        def inner():
            """Nested, and therefore attached to nothing the table indexes."""
            return 1

        return inner()

    def close(self, force=False):
        """Close the client.

        :param force: Whether to close even with requests in flight.
        :type force: bool
        :rtype: None
        """

    def _private(self):
        """Args:
        hidden: A parameter of a private method is still documented.
        """


def summarise(rows, scale=2):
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
