"""The commands ``veritas`` exposes.

One per module, each a function of parsed options and streams returning an
:class:`~veritas.cli.exits.ExitCode`. A command composes, runs, renders and
writes; it decides nothing about documentation.

Nothing is re-exported here on purpose: ``veritas.cli.commands.analyze`` must
keep naming the module, not the function inside it, or every reference to the
command's collaborators - in a test, in a traceback - resolves to something else.
"""
