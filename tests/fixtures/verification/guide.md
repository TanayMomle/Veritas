# mypkg

A client for the Widgets API.

## Usage

```python
from mypkg.client import Client

client = Client("https://api.example.com", retries=3)
client.fetch(url, timeout=30)
client.drain()
```

Call `mypkg.client.ping()` to check the service is up.

The default `mypkg.client.RETRIES` is `3`, and `mypkg.client.TIMEOUT` defaults to `30`.

## `Client.fetch`

| Parameter | Default |
| --- | --- |
| `url` | |
| `timeout` | `30` |

## Routes

| Method | Handler |
| --- | --- |
| `POST /v1/widgets` | `mypkg.api.create_widget` |
| `GET /v1/widgets` | `mypkg.api.list_widgets` |
| `DELETE /v1/widgets/{id}` | `mypkg.api.delete_widget` |
