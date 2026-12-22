# Real-world findings

Veritas 1.0.0 was run on 24 popular Python projects on 22 December 2026. It raised 784
flags. These 42 were confirmed by checking them against each project's source code.

**Crash** means the documented call was run on that release and failed. Line numbers
match the commits listed at the end, and may move as the projects change.

## Rich (23)

| File and line | Docs say | Code actually has |
|---|---|---|
| rich/traceback.py:269 | `locals_overflow` | `locals_overlow` (misspelled). **Crash on Rich 15.0.0** |
| rich/syntax.py:332 | `dedent` defaults to True | defaults to False |
| rich/console.py:1263 | `hide_cursor` defaults to False | defaults to True |
| rich/_inspect.py:33 | `all` defaults to False | defaults to True |
| rich/logging.py:46 | `tracebacks_extra_lines` defaults to None | defaults to 3 |
| rich/panel.py:36 | `padding` defaults to 0 | defaults to (0, 1) |
| rich/text.py:302 | `tab_size` defaults to None | defaults to 8 |
| rich/text.py:365 | `tab_size` defaults to None | defaults to 8 |
| rich/segment.py:492 | `style` defaults to None | it is required, no default |
| rich/progress.py:121 | `description` defaults to "Working" | "Working..." |
| rich/progress.py:320 | `description` defaults to "Reading" | "Reading..." |
| rich/console.py:1825 | `x` | no such parameter |
| rich/console.py:1826 | `y` | no such parameter |
| rich/pretty.py:177 | `max_frames` | no such parameter |
| rich/box.py:123 | `width` | `widths` |
| rich/console.py:414 | `renderable` | `*renderables` |
| rich/console.py:1608 | `control_codes` | `*control` |
| rich/progress.py:734 | `task` | `speed` |
| rich/screen.py:15 | `renderable` | `*renderables` |
| rich/segment.py:351 | `segments` | `line` |
| rich/filesize.py:68 | `int (size)` | name and type are swapped |
| rich/filesize.py:69 | `int (precision)` | name and type are swapped |
| rich/filesize.py:70 | `str (separator)` | name and type are swapped |

## SQLAlchemy (13), under lib/sqlalchemy

| File and line | Docs say | Code actually has |
|---|---|---|
| sql/_elements_constructors.py:1116 | `type` | `type_`. **Crash on SQLAlchemy 2.1.10** |
| sql/_dml_constructors.py:49 | `inline` | no such parameter. **Crash on SQLAlchemy 2.1.10** |
| sql/_dml_constructors.py:42 | `values` | no such parameter |
| sql/_elements_constructors.py:1402 | `obj` | `element` |
| sql/ddl.py:558 | `on` | no such parameter |
| sql/ddl.py:1064 | `on` | no such parameter |
| orm/util.py:2150 | `property` | `prop` |
| orm/strategy_options.py:745 | `expr` | `expression` |
| orm/events.py:2392 | `deleted` | no such parameter |
| orm/events.py:2690 | `value` | `values` |
| engine/events.py:475 | `conn` | `engine` |
| engine/events.py:825 | `context` | `exception_context` |
| engine/interfaces.py:2702 | `dbapi_connection` | `dbapi_conn` |

## Others (6)

| Project | File and line | Docs say | Code actually has |
|---|---|---|---|
| LangGraph | libs/checkpoint/langgraph/checkpoint/memory/\_\_init\_\_.py:751 | returns RunnableConfig | returns None |
| LangGraph | libs/langgraph/langgraph/\_internal/\_pydantic.py:192 | `module_name` | no such parameter |
| smolagents | src/smolagents/agents.py:818 | `images` | no such parameter |
| smolagents | src/smolagents/agents.py:821 | returns str | returns ChatMessage |
| Celery | celery/apps/worker.py:332 | `sig` defaults to 'TERM' | defaults to 'SIGTERM' |
| pytest | src/\_pytest/python.py:1603 | `nodeid str` | name and type are swapped |

## Why the other flags were wrong or not counted

| Cause | Flags |
|---|---|
| A usage example was read as a default value | 567 |
| Old text in changelogs and upgrade guides | 53 |
| Test, example or bundled code | 45 |
| Wrong number picked from a sentence | 14 |
| Same type, spelled differently | 12 |
| Escaped newline characters | 10 |
| Functions with several signatures | 10 |
| Decimal number cut short (12.5 read as 12) | 4 |

A quick filter for these causes left 69 flags. That filter also hid 2 of the 42 real mistakes, so it needs care. The rest of the 69 were false alarms, borderline cases, or not checked.

## Versions scanned

| Project | Commit |
|---|---|
| [aio-libs/aiohttp](https://github.com/aio-libs/aiohttp) | `c1f2bb683a99` |
| [celery/celery](https://github.com/celery/celery) | `e24fb61da5c4` |
| [encode/httpx](https://github.com/encode/httpx) | `e347fb5e93b9` |
| [encode/starlette](https://github.com/encode/starlette) | `a82d6354056b` |
| [fastapi/fastapi](https://github.com/fastapi/fastapi) | `2d6a88492474` |
| [huggingface/smolagents](https://github.com/huggingface/smolagents) | `91a27040ea04` |
| [jd/tenacity](https://github.com/jd/tenacity) | `72a0d432ffbd` |
| [langchain-ai/langgraph](https://github.com/langchain-ai/langgraph) | `88bcebd3ffcc` |
| [marshmallow-code/marshmallow](https://github.com/marshmallow-code/marshmallow) | `91094c2c2ce0` |
| [openai/openai-python](https://github.com/openai/openai-python) | `2bdd5f620922` |
| [pallets/click](https://github.com/pallets/click) | `656c391b60c9` |
| [pallets/flask](https://github.com/pallets/flask) | `49943b5a9441` |
| [pola-rs/polars](https://github.com/pola-rs/polars) | `38d24330c9cf` |
| [psf/requests](https://github.com/psf/requests) | `76dfda3dbbe3` |
| [pydantic/pydantic](https://github.com/pydantic/pydantic) | `779f9c03144d` |
| [pytest-dev/pytest](https://github.com/pytest-dev/pytest) | `d724b39372f8` |
| [python-attrs/attrs](https://github.com/python-attrs/attrs) | `272d2fc8c973` |
| [python-poetry/poetry](https://github.com/python-poetry/poetry) | `2ff8206a5117` |
| [redis/redis-py](https://github.com/redis/redis-py) | `c1cf11f90790` |
| [scikit-learn/scikit-learn](https://github.com/scikit-learn/scikit-learn) | `f8b5af7c3b8b` |
| [scrapy/scrapy](https://github.com/scrapy/scrapy) | `6b827b7ce58c` |
| [sqlalchemy/sqlalchemy](https://github.com/sqlalchemy/sqlalchemy) | `ee6b3f962097` |
| [Textualize/rich](https://github.com/Textualize/rich) | `7d1483398fac` |
| [tiangolo/typer](https://github.com/tiangolo/typer) | `22c3b597b15e` |
