# widgets

A client for the Widgets API. See `README.md` and `pyproject.toml`.

## Installation

```bash
pip install widgets
```

## Usage

```python
from widgets.client import Client

client = Client("https://api.example.com", retries=3)
client.fetch(url, timeout=30)
client.fetch("https://api.example.com/things", verify=False, retries=2)
print(client.session)
```

The `Client.fetch` method returns bytes. Call `close()` when you are done.

The default `Client.RETRIES` is `3`, and `widgets.client.TIMEOUT` defaults to `30`.

> The default `timeout` is `30` seconds.

## `Client.fetch`

| Parameter | Default | Description |
| --- | --- | --- |
| `url` | | Address to fetch |
| `timeout` | `30` | Seconds to wait |
| `verify` | `True` | Check certificates |
| a phrase | `1` | Not an identifier |

### Notes

Nothing in this heading names a symbol, so `Client.fetch` is still the subject.

| Parameter | Default |
| --- | --- |
| `retries` | `3` |

## Routes

| Method | Handler |
| --- | --- |
| `POST /v1/widgets` | `widgets.api.create_widget` |
| `GET /v1/widgets` | Lists every widget |

- `DELETE /v1/widgets/{id}` — handled by `widgets.api.delete_widget`

## A broken example

```python
def (
```

## Configuration

| Option | Default |
| --- | --- |
| `WIDGETS_TIMEOUT` | `30` |
