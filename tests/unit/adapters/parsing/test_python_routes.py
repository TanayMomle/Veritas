"""Routes are recognised by decorator shape, and only when the shape is a route."""

from __future__ import annotations

from tests.parsing import parse, table
from veritas.core.models import Symbol, SymbolKind


def routes(source: str) -> list[str]:
    """Return the value of every route symbol declared by ``source``."""
    return [symbol.value or "" for symbol in parse(source) if symbol.kind is SymbolKind.ROUTE]


class TestRecognition:
    def test_a_verb_decorator_declares_one_route(self):
        assert routes('@app.get("/v1/users")\ndef f(): ...\n') == ["GET /v1/users"]

    def test_every_http_verb_is_recognised(self):
        source = "".join(
            f'@app.{verb}("/x")\ndef f_{verb}(): ...\n\n'
            for verb in ("get", "post", "put", "patch", "delete", "head", "options", "trace")
        )
        assert routes(source) == [
            "GET /x",
            "POST /x",
            "PUT /x",
            "PATCH /x",
            "DELETE /x",
            "HEAD /x",
            "OPTIONS /x",
            "TRACE /x",
        ]

    def test_a_generic_route_decorator_defaults_to_get(self):
        assert routes('@app.route("/legacy")\ndef f(): ...\n') == ["GET /legacy"]

    def test_declared_methods_each_become_a_route(self):
        source = '@app.route("/legacy", methods=["POST", "PUT"])\ndef f(): ...\n'
        assert routes(source) == ["POST /legacy", "PUT /legacy"]

    def test_repeated_methods_are_collapsed(self):
        source = '@app.route("/legacy", methods=["POST", "post"])\ndef f(): ...\n'
        assert routes(source) == ["POST /legacy"]

    def test_two_decorators_declare_two_routes(self):
        source = '@app.get("/new")\n@app.route("/old")\ndef f(): ...\n'
        assert routes(source) == ["GET /new", "GET /old"]

    def test_an_undotted_decorator_is_recognised(self):
        assert routes('@route("/x")\ndef f(): ...\n') == ["GET /x"]

    def test_routes_on_methods_are_recognised(self):
        source = 'class View:\n    @app.get("/x")\n    def handle(self): ...\n'
        assert routes(source) == ["GET /x"]


class TestNonRoutes:
    def test_a_decorator_whose_argument_is_not_a_path(self):
        # ``@cache.get("key")`` is the reason the path prefix is checked.
        assert routes('@cache.get("key")\ndef f(): ...\n') == []

    def test_a_decorator_that_is_not_a_call(self):
        assert routes("@app.get\ndef f(): ...\n") == []

    def test_a_decorator_with_no_arguments(self):
        assert routes("@app.get()\ndef f(): ...\n") == []

    def test_a_decorator_whose_first_argument_is_a_name(self):
        assert routes("@app.get(USERS_PATH)\ndef f(): ...\n") == []

    def test_a_decorator_with_an_unrelated_name(self):
        assert routes('@app.mount("/static")\ndef f(): ...\n') == []

    def test_a_keyword_only_call(self):
        assert routes('@app.route(rule="/x")\ndef f(): ...\n') == []

    def test_methods_that_are_not_a_list_fall_back_to_the_default(self):
        assert routes('@app.route("/x", methods=METHODS)\ndef f(): ...\n') == ["GET /x"]

    def test_an_empty_methods_list_falls_back_to_the_default(self):
        assert routes('@app.route("/x", methods=[])\ndef f(): ...\n') == ["GET /x"]

    def test_methods_that_are_not_literals_fall_back_to_the_default(self):
        # Resolving ``METHOD_POST`` would mean evaluating the repository.
        assert routes('@app.route("/x", methods=[METHOD_POST])\ndef f(): ...\n') == ["GET /x"]

    def test_other_keyword_arguments_are_ignored(self):
        source = '@app.route("/x", strict_slashes=False, methods=["PUT"])\ndef f(): ...\n'
        assert routes(source) == ["PUT /x"]


class TestRouteSymbols:
    def source(self) -> str:
        return (
            '@app.get("/v1/users")\n'
            "async def list_users(limit: int = 10) -> list[str]:\n"
            '    """List them."""\n'
            "    return []\n"
        )

    def route(self) -> Symbol:
        return next(item for item in parse(self.source()) if item.kind is SymbolKind.ROUTE)

    def test_is_named_after_its_handler_and_its_own_method(self):
        assert self.route().qualified_name == "mypkg.client.list_users[GET /v1/users]"

    def test_carries_the_handler_signature(self):
        # So a claim about a documented query parameter has something to check.
        signature = self.route().signature
        assert signature is not None
        assert signature.names == ("limit",)

    def test_cites_the_decorator_not_the_handler(self):
        assert self.route().location.start_line == 1

    def test_carries_no_body_hash(self):
        # Sharing the handler's hash would let a rename pair a route with the
        # function it decorates.
        assert self.route().body_hash is None

    def test_inherits_the_handler_docstring(self):
        assert self.route().docstring == "List them."

    def test_a_reference_to_the_handler_still_resolves(self):
        # A documentation reference stops at the bracket, so the bracketed name
        # degrades to the handler rather than to nothing.
        resolved = table(self.source()).resolve("mypkg.client.list_users[GET /v1/users]")
        assert [symbol.kind for symbol in resolved] == [SymbolKind.FUNCTION]

    def test_the_handler_is_indexed_as_well(self):
        kinds = [symbol.kind for symbol in parse(self.source())]
        assert kinds == [SymbolKind.MODULE, SymbolKind.FUNCTION, SymbolKind.ROUTE]
