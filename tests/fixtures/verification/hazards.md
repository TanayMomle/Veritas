# hazards

Every construct on this page looks verifiable and is not. Verification must
answer each of them with an abstention, never with a break.

## A third-party interface

```python
import requests

requests.get(url, timeout=30)
```

## A constant bound to a name

The default `hazards.LIMIT` is `100`.

## An ambiguous reference

Call `send()` to send. See also `numpy.array` and `hazards.Widget.refresh`.

## `send`

| Parameter | Default |
| --- | --- |
| `missing` | `1` |

## `gather`

| Parameter | Default |
| --- | --- |
| `items` | `()` |

## A bound call

```python
beta = Beta()
beta.send(payload)
```
