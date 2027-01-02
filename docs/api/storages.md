# Storages

Storages keep cached values and provide the per-key locks used by the decorator to prevent dog-piling.

Built-in storages:
- `TTLMapStorage`: synchronous in-memory storage with TTL expiration and LRU eviction.
- `TTLMapAsyncStorage`: asynchronous counterpart for `async def` functions.

Usage:

```python
from datetime import timedelta
from cachium import cache
from cachium.storages.ttl_map import TTLMapStorage

@cache(storage=TTLMapStorage.create_with(max_size=1000, ttl=timedelta(minutes=5)))
def get_value(key: str) -> str:
    return f"value:{key}"
```

Important details:
- `cache` expects a storage factory, not a storage instance.
- The factory is called once at decoration time, giving each decorated function its own storage.
- Use `TTLMapStorage` for regular functions and `TTLMapAsyncStorage` for async functions.
- `max_size` limits entry count; `ttl` controls age-based expiration. Use `ttl=None` to disable age-based expiration.
- Built-in storages keep the arguments in memory as long as the entry exists. See [Concepts](../guides/concepts.md#cached-arguments-stay-in-memory).
- Built-in storages are process-local. Use a custom storage backend for shared multi-process or cross-machine caching.

## Custom storages

Subclass `BaseStorage` or `BaseAsyncStorage`. By default a storage receives a key that holds the argument values. It can be a key of a `dict`, but it cannot be turned into a string: `str(key)` raises `TypeError`.

If your storage needs strings, set `key_serializer`. The default key is then a string. This example keeps pickled results in a dict, which stands in for the client of an external store:

```python
import pickle
from datetime import timedelta
from threading import RLock

from typing_extensions import Self

from cachium import cache
from cachium.key_builders import TCacheKey
from cachium.serializers import ReprSerializer
from cachium.storages import BaseLock, BaseStorage, Result

class OneLock(BaseLock):
    """One lock for all keys, to keep the example short. It ignores the timeout."""

    def __init__(self) -> None:
        self._lock = RLock()

    def __enter__(self) -> Self:
        self._lock.acquire()
        return self

    def __exit__(self, *args: object) -> None:
        self._lock.release()

def as_str(key: TCacheKey) -> str:
    if not isinstance(key, str):
        raise TypeError(f"Expected a string key, got {type(key).__name__}")
    return key

class PickleStorage(BaseStorage[object, OneLock]):
    key_serializer = ReprSerializer

    def __init__(self) -> None:
        self._data: dict[str, bytes] = {}
        self._lock = OneLock()

    def lock(self, key: TCacheKey, *, timeout: timedelta | None = None) -> OneLock:
        return self._lock

    def get(self, key: TCacheKey) -> Result[object] | None:
        data = self._data.get(as_str(key))
        return None if data is None else Result(pickle.loads(data))

    def set(self, key: TCacheKey, value: object) -> None:
        self._data[as_str(key)] = pickle.dumps(value)

@cache(storage=PickleStorage)
def add(a: int, b: int) -> int:
    return a + b

print(add(1, 2))  # 3, calculated
print(add(1, 2))  # 3, from the storage
```

- Annotate keys as `TCacheKey`. A method annotated `key: str` no longer passes mypy, because a storage must accept every key type.
- Check that the key is a string, as `as_str` does. A key builder passed to `cache` ignores the storage's `key_serializer`, so it must return strings itself. For `DefaultKeyBuilder`, pass `key_serializer` to it.
- Never store `repr(key)`. It is meant for logs and can contain memory addresses, which Python reuses, so a new object could get the result of an old one.

Full reference below.

::: cachium.storages._abc.Result

---

::: cachium.storages._abc.BaseStorage

---

::: cachium.storages._abc.BaseAsyncStorage

---

::: cachium.storages.ttl_map.TTLMapStorage

---

::: cachium.storages.ttl_map.TTLMapAsyncStorage
