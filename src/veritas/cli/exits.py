"""Exit codes, and the reasoning behind the mapping.

One distinction carries the whole design: **zero and one mean Veritas answered;
everything else means it did not.** A continuous-integration gate written as
``veritas analyze . || exit 1`` is therefore correct without understanding any
other code, while a gate that needs to tell "the documentation is wrong" from
"the tool could not run" tests for exactly ``1``.

The rest follows from that:

* ``2`` is argparse's own code for a usage error and cannot be reassigned
  without fighting the standard library, so nothing else claims it.
* ``3`` and ``4`` separate the two recoverable failures, because their fixes are
  different: correct the environment, or point at a real checkout.
* ``70`` is ``EX_SOFTWARE`` from ``sysexits.h``. It is the only code that means
  *file a bug*, and no domain outcome can reach it.
* ``130`` is the shell convention for a process ended by ``SIGINT``.

Severity is deliberately absent from the mapping. Whether a break blocks is a
question about the verdict; how loud it is is policy, and letting policy suppress
a proven contradiction is the failure ``docs/adr/0001-deterministic-verification.md``
exists to prevent.
"""

from __future__ import annotations

from enum import IntEnum

__all__ = ["ExitCode"]


class ExitCode(IntEnum):
    """The status ``veritas`` exits with."""

    #: The analysis ran and nothing reached the failure threshold.
    OK = 0
    #: The analysis ran and found documentation at or above the threshold.
    FINDINGS = 1
    #: The command line could not be parsed. Argparse's own code.
    USAGE = 2
    #: Settings are missing, malformed, or an install extra is absent.
    CONFIGURATION = 3
    #: The target could not be read, or the output could not be written.
    IO_ERROR = 4
    #: An unexpected failure. A defect in Veritas, not in the repository.
    INTERNAL = 70
    #: Interrupted from the terminal.
    INTERRUPTED = 130
