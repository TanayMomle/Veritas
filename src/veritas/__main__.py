"""Makes ``python -m veritas`` equivalent to the ``veritas`` console script."""

import sys

from veritas.cli.main import main

if __name__ == "__main__":  # pragma: no cover - run as a subprocess by the CLI tests
    sys.exit(main())
