"""The near-miss module.

Consider this:
    An indented block under a word and a colon. It opens no section, because
    only a fixed vocabulary of titles does.

It defaults to whatever the caller passes, and the timeout defaults to thirty
seconds unless the server disagrees.
"""


def process(rows, scale=2):
    """Process the rows.

    This function is thread-safe and idempotent. Prose that asserts behaviour is
    not answerable from a symbol table, so nothing here is a claim.

    Returns:
        Whatever the caller asked for, once the rows have settled.

    Raises:
        ValueError: If the rows are wrong.

    Note:
        Timeouts default to thirty seconds.

    Todo:
        Document the parameters properly.
    """
    return rows * scale


class Registry:
    """A registry.

    Attributes are documented elsewhere. See the guide for the full list of
    options, defaults and their meanings.
    """

    def register(self, name):
        """collect(name)

        The opening line calls something, but not this method under its own
        name. A signature claim would then be about the wrong symbol, so none
        is made.
        """
        return name
