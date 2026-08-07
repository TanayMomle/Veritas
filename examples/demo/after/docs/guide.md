# Inventory client guide

`inventory.client.InventoryClient` reads stock levels from the inventory
service.

## Fetching one SKU

```python
client = InventoryClient("https://inventory.internal", timeout=30)
client.fetch("SKU-1001", timeout=30)
```

The default `inventory.client.DEFAULT_TIMEOUT` is `30`.

### `InventoryClient.fetch`

| Parameter | Default |
| --- | --- |
| `sku` | |
| `timeout` | `30` |

## Searching

```python
client.search("widget", page_size=100)
```

The largest page `inventory.client.MAX_PAGE_SIZE` is `100`.

### `InventoryClient.search`

| Parameter | Default |
| --- | --- |
| `query` | |
| `page_size` | `100` |

Call `inventory.client.build_client` to construct a client.
