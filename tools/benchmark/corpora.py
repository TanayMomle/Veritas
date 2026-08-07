"""Synthetic repositories, generated deterministically.

A benchmark over one real repository says how long that repository takes. It
cannot say how the cost *grows*, which is the only question a reader with a
monorepo actually has. So the harness also runs over generated repositories at
several sizes, and the generator has one hard requirement: **the same arguments
must produce the same bytes**, or two runs are not comparable and a regression
is indistinguishable from a different corpus.

Determinism here is structural rather than seeded-random-with-fingers-crossed:
every name, signature, default and sentence is a function of the module's index.
``seed`` selects which of a fixed set of shapes each module takes, through a
``random.Random`` constructed per generation, never the global one.

The generated documentation is deliberately *mixed*: roughly one module in four
is documented incorrectly, so verification has findings to build rather than a
uniformly clean corpus that exercises only the cheap path.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from pathlib import Path
from typing import Final

#: How many modules in every N are documented with a wrong default, so the
#: verification stage has real work rather than a table of agreements.
_BROKEN_EVERY: Final = 4

_MODULE_TEMPLATE: Final = '''"""Module {index} of the generated corpus."""

from __future__ import annotations

#: The retry ceiling for :class:`Client{index}`.
MAX_RETRIES_{index} = {retries}

DEFAULT_TIMEOUT_{index} = {timeout}


class Client{index}:
    """A generated client, documented in ``docs/module_{index}.md``."""

    def __init__(self, endpoint: str, timeout: int = {timeout}) -> None:
        """Store the endpoint and the timeout.

        Args:
            endpoint: Where requests are sent.
            timeout: Seconds before a request is abandoned.
        """
        self.endpoint = endpoint
        self.timeout = timeout

    def fetch(self, path: str, {parameter}: int = {retries}) -> dict[str, int]:
        """Fetch ``path`` and return the decoded body.

        Args:
            path: The path to request.
            {parameter}: How many times to retry.

        Returns:
            The decoded response body.
        """
        return {{"status": 200, "retries": {parameter}}}

    def close(self) -> None:
        """Release the underlying connection."""
        return None


def build_client_{index}(endpoint: str) -> Client{index}:
    """Return a :class:`Client{index}` for ``endpoint``."""
    return Client{index}(endpoint)
'''

_DOCUMENT_TEMPLATE: Final = """# Module {index}

`corpus.module_{index}.Client{index}` talks to one endpoint.

```python
client = Client{index}("https://example.invalid", timeout={documented_timeout})
client.fetch("/widgets", {parameter}={documented_retries})
```

| Parameter | Type | Default | Description |
| --- | --- | --- | --- |
| `path` | `str` | — | The path to request |
| `{parameter}` | `int` | `{documented_retries}` | How many times to retry |

The default timeout is {documented_timeout} seconds, and
`corpus.module_{index}.MAX_RETRIES_{index}` is {documented_retries}.

Call `corpus.module_{index}.build_client_{index}` to construct one.
"""


@dataclass(frozen=True, slots=True)
class Corpus:
    """A generated repository, and what is in it."""

    root: Path
    modules: int
    documents: int
    broken_documents: int


def generate(root: Path, *, modules: int, seed: int = 0) -> Corpus:
    """Write a repository of ``modules`` modules under ``root``.

    Args:
        root: The directory to write into. Created if it does not exist.
        modules: How many Python modules, each with one Markdown document.
        seed: Selects the per-module shapes. The same seed and module count
            always produce identical bytes.

    Returns:
        What was written.

    Raises:
        ValueError: If fewer than one module is asked for.
    """
    if modules < 1:
        raise ValueError("a corpus needs at least one module")

    choose = random.Random(seed)  # noqa: S311 - corpus shape, not a security decision
    source_root = root / "src" / "corpus"
    document_root = root / "docs"
    source_root.mkdir(parents=True, exist_ok=True)
    document_root.mkdir(parents=True, exist_ok=True)
    _write(source_root / "__init__.py", '"""The generated corpus package."""\n')

    broken = 0
    for index in range(modules):
        retries = 2 + choose.randrange(4)
        timeout = 15 + 5 * choose.randrange(6)
        parameter = "retries" if index % 2 == 0 else "attempts"

        _write(
            source_root / f"module_{index}.py",
            _MODULE_TEMPLATE.format(
                index=index,
                retries=retries,
                timeout=timeout,
                parameter=parameter,
            ),
        )

        is_broken = index % _BROKEN_EVERY == 0
        broken += int(is_broken)
        _write(
            document_root / f"module_{index}.md",
            _DOCUMENT_TEMPLATE.format(
                index=index,
                parameter=parameter,
                documented_retries=retries + 1 if is_broken else retries,
                documented_timeout=timeout + 5 if is_broken else timeout,
            ),
        )

    return Corpus(root=root, modules=modules, documents=modules, broken_documents=broken)


def _write(path: Path, text: str) -> None:
    """Write ``text`` with LF endings, whatever platform this is."""
    path.write_text(text, encoding="utf-8", newline="\n")
