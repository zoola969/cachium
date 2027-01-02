# Concepts

This page explains the core concepts behind cachium so you can reason about cache hits, misses, and correctness in your application.

## Cache key model
- What becomes the key: By default, the key holds the function and the argument values themselves, as in `functools.lru_cache`. Defaults are filled in, so `f(1)` and `f(a=1)` share an entry.
- Extra arguments: Arguments collected by `*args` and `**kwargs` are in the key too. The order of these extra keywords matters, because the function can see it: for `def f(**kwargs)`, `f(x=1, y=2)` and `f(y=2, x=1)` have separate entries. The order of keywords that match a named parameter does not matter.
- Invalid calls: A call that does not fit the signature raises `TypeError`, even if a similar call is already cached.
- Selective arguments: Use the `CacheWith` type annotation to mark which parameters should participate in the key. If any parameter is marked, only marked parameters are included. This helps avoid non-deterministic or heavy framework objects such as requests or DB sessions. You can mark `*args` and `**kwargs` too, for example `**filters: Annotated[str, CacheWith()]`. If you mark other parameters only, the extra arguments are left out of the key.
- Other decorators: Put `@cache` directly above the function, below the other decorators. Above a decorator that uses `functools.wraps`, it sees only the signature of the wrapper, often `(*args, **kwargs)`. Then `f(1)` and `f(a=1)` have separate entries. If a marked parameter is missing from that signature, all marks are ignored and every argument goes into the key.
- Custom builders and serializers: Provide your own `KeyBuilder` factory to control which args/kwargs are included and how they are serialized. Use serializers such as `Md5Serializer` when you need compact string keys.

### When two calls share an entry
Two calls share an entry when every argument in the key has the same type, is equal (`==`) and has the same `repr`. The default `repr` of an object shows only its memory address, so it is ignored.

- `1`, `1.0` and `True` are equal in Python, but they have different entries. So do `(1,)` and `(1.0,)`, `0.0` and `-0.0`, `Decimal("1.0")` and `Decimal("1.00")`, and the same moment in two time zones.
- Inside a tuple or a frozenset the same rule applies to each item, at any depth. Inside other objects, such as a dataclass or a namedtuple, a difference between equal values counts only if the object's `repr` shows it. If that `repr` contains a memory address, or a set in some order, equal objects can miss each other. Give the inner class its own `__repr__` or, for a set, the outer one.
- Objects of your own classes follow their `__eq__`. Without one, each object has its own entries. If your `__eq__` ignores a field that changes the result, show that field in `__repr__` or pass it as a separate argument.
- `float("nan")` is not equal to another `float("nan")`, so such calls are usually not found in the cache.

### Arguments must be hashable
A list, a dict or a set in the key raises `TypeError`, and the function is not called. So does a tuple that contains one. There are two ways to fix it:

- Convert the value before the call, for example `f(tuple(items))`.
- If the result does not depend on the argument, leave it out of the key: mark the other parameters with `CacheWith`.

A dict can become `tuple(d.items())`, if its values are hashable.

Objects of a regular `@dataclass`, or of a class with `__eq__` and no `__hash__`, are not hashable either. This includes `self` in their methods. For a dataclass, use `@dataclass(frozen=True)`. For another class, define `__hash__`.

### Objects that change or run their own code
The key holds the object itself, not a copy. The safest arguments are values that do not change, such as numbers, strings, tuples of them and frozen dataclasses.

- **A change can go unnoticed.** If the `repr` and the hash of an object stay the same, its entry is still found. After `box.value = 2`, `box.get()` can return the result for the old value.
- **Do not change a field that `__eq__` uses while the entry exists or a call is running.** Python expects the same of `dict` keys. The entry compares with the object as it is now, so another object that equals it now can get the old result. In rare cases later calls wait forever or raise `KeyError` until the process restarts.
- **Do not call the cached function from `__repr__`, `__eq__`, `__hash__` or `__del__` of its own argument.** The call can wait for itself forever or never stop recursing.
- **Pass the real object or its id, not a context-local proxy** such as `current_user` in Flask. The key holds the proxy, not the object behind it, so one user can get the result of another.

### Cached arguments stay in memory
The key holds the arguments, including `self` for methods. They stay in memory as long as the entry does. The built-in storages remove an expired entry during the next call of the cached function, not at the moment it expires. If the function is never called again, the last entries stay, up to `max_size`.

If the objects are large, cache a function that takes an id instead of the object, or set a small `max_size`.

### String keys
A storage outside the process needs string keys. Such a storage sets `key_serializer`, and the default key is then a string: the source file path, the function name and the serialized arguments. Extra arguments come last, with their names in quotes, for example `a=1`, `'*args[0]'=2`, `'**x'=3`. See [Storages](../api/storages.md).

A string key is only as unique as its text. The default `repr` of an object contains its memory address, and Python reuses addresses, so do not put such objects into a string key. Lists and dicts are allowed.

## Storage model
- In-memory TTL + LRU: The built-in `TTLMapStorage` and `TTLMapAsyncStorage` keep values in-memory with time-to-live expiration and a least-recently-used eviction policy when `max_size` is reached.
- Sizing: `max_size` bounds the number of cached entries. When the cache is full, the least recently used entries are evicted first. TTL expiration removes entries after their time window passes. Set `ttl=None` for entries that do not expire by age.
- Storage factories: The `cache` decorator expects a callable that creates storage, for example `TTLMapStorage.create_with(...)`. The factory is called once at decoration time, so each decorated function gets its own storage instance.
- Fit for purpose: In-memory storages are ideal for function-level caching within a single process. For multi-process or cross-machine caches, use an external store (e.g., Redis) — planned for future releases.

## Concurrency model
- Per-key locking: cachium prevents dog-piling by ensuring only one caller computes a missing value per key. Others wait and reuse the result. This applies to both sync and async flows with appropriate lock types.
- Safety: The decorator verifies that sync functions use a sync storage and async functions use an async storage to avoid accidental cross-usage.
- Granularity: Locks are per-key, so independent keys proceed in parallel.

## Invalidation strategies
- TTL: Set an appropriate TTL for data that naturally becomes stale after a period.
- Direct delete by key: With a custom storage integration, you can remove entries by their constructed key (useful for precise invalidation hooks).
- Prefix rotation / versioned keys: Add a version or prefix component to your keys; bump it to invalidate a whole class of entries at once.

See also:
- Quickstart: ../guides/quickstart.md
- API overview: ../api/index.md
- Examples: ../examples.md
