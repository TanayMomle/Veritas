"""Adapters: the outermost layer, where Veritas meets the outside world.

Everything that knows about a specific technology lives here - tree-sitter
grammars, forges, databases, model providers. Adapters implement the ports
declared in :mod:`veritas.core.ports`; nothing inside the engine ever imports
this package, which is what allows the engine to be exercised with no parser, no
network and no database.

Each adapter subpackage is reachable only through an optional install extra, so
a bare ``pip install veritas`` stays dependency-free (see
``docs/adr/0003-optional-embeddings.md``). Importing a subpackage whose extra is
absent must fail with a :class:`~veritas.shared.errors.ConfigurationError` that
names the extra - never with a bare ``ImportError`` halfway through a run.
"""
