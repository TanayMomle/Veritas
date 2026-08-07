"""A tiny inventory client, after a change the guide was never told about.

Two edits landed here, and the docstrings in this file were updated with them.
``docs/guide.md`` was not, which is the situation Veritas exists to detect.
"""

from __future__ import annotations

#: How long a request may take before it is abandoned.
DEFAULT_TIMEOUT = 60

#: The largest page the API will return.
MAX_PAGE_SIZE = 100


class InventoryClient:
    """Reads stock levels from the inventory service."""

    def __init__(self, endpoint: str, timeout: int = DEFAULT_TIMEOUT) -> None:
        """Store the endpoint and the request timeout.

        Args:
            endpoint: Root URL of the inventory service.
            timeout: Seconds before a request is abandoned.
        """
        self.endpoint = endpoint
        self.timeout = timeout

    def fetch(self, sku: str, timeout_s: int = DEFAULT_TIMEOUT) -> dict[str, int]:
        """Return the stock level for one SKU.

        Args:
            sku: The stock keeping unit to look up.
            timeout_s: Seconds before this request is abandoned.

        Returns:
            A mapping of warehouse identifier to quantity on hand.
        """
        return {"main": 0, "overflow": 0}

    def search(self, query: str, page_size: int = MAX_PAGE_SIZE) -> list[str]:
        """Return the SKUs matching ``query``.

        Args:
            query: A free-text search.
            page_size: How many results to return at once.
        """
        return []


def build_client(endpoint: str) -> InventoryClient:
    """Return a client for ``endpoint``."""
    return InventoryClient(endpoint)
