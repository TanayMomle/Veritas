"""Declarations that documentation can look wrong about, and is not."""

LIMIT = DEFAULT_LIMIT


class Alpha:
    """One of two classes declaring the same method name."""

    def send(self, payload, **options):
        """Send a payload.

        Args:
            payload: What to send.
            retries: Forwarded to the transport (default: 3).

        Returns:
            list[str]: Whatever came back.
        """
        return payload


class Beta:
    """The other one."""

    def send(self, payload):
        """Send a payload.

        Args:
            payload: What to send.
        """
        return payload


def gather(*items, key=None):
    """Gather items.

    Args:
        items: The items to gather.
        key: Sort key (default: None).
    """
    return items


class Widget(BaseWidget):
    """A class whose interface is mostly inherited."""

    def describe(self):
        """Describe the widget."""
        return self
