# CLAUDE.md

Guidance for AI agents and new contributors. `AGENTS.md` is a symlink to this file.

Setup, hook installation, the commit format and pull request rules are in [CONTRIBUTING.md](CONTRIBUTING.md).

## What this is

cachium is a caching decorator for regular and `async` functions. It supports a time to live (TTL), a size limit and a lock for each key.

- The top-level package exports two names: `cache` and `CacheWith`.
- Runtime dependencies: `ttlru-map` and `typing-extensions`.
- Python: `requires-python` is `>=3.10`. CI tests 3.10 to 3.15.

## Commands

CONTRIBUTING.md lists the everyday commands. These are the checks to pass before you open a pull request:

```bash
# Types: strict mypy, library code only (tests/ is not type-checked)
uv run mypy cachium

# Tests: CI fails if coverage is below 100%
uv run coverage run -m pytest tests/ && uv run coverage report --show-missing --fail-under=100

# Lint and format the files changed by the commits on your branch
uv run pre-commit run --from-ref origin/master --to-ref HEAD

# Docs: writes to site/, which git ignores
uv run mkdocs build --strict
```

Ruff is not a project dependency, so `uv run ruff` fails unless you have installed ruff yourself. Its version is pinned in `.pre-commit-config.yaml`; run it through pre-commit.

## Code layout

| Path | Contents |
|------|----------|
| `cachium/_decorators.py` | `cache`, and the sync and async wrappers it returns |
| `cachium/_helpers.py` | `CacheWith`, and the code that reads function signatures |
| `cachium/key_builders/` | `KeyBuilder` base class, `DefaultKeyBuilder` and `CallKey`, the key it returns |
| `cachium/serializers/` | `Serializer` base class and four serializers: repr, str, hash, MD5 |
| `cachium/storages/_abc.py` | Base classes for storages and locks, and `Result` |
| `cachium/storages/ttl_map.py` | In-memory storages and their locks |
| `tests/functions.py` | Table of function signatures and calls, shared by several tests |

### What happens when a function is decorated

1. `cache` calls the key builder factory and the storage factory once each. Every decorated function therefore has its own storage, unless your factory returns a shared one.
2. An `async def` function needs a `BaseAsyncStorage`, and any other function needs a `BaseStorage`. The wrong kind raises `TypeError`.

### What happens on each call

1. Build the key.
2. Take the lock for that key.
3. Look the key up in the storage. If it is there, return the stored value.
4. If not, call the function, store the result and return it.

The lock is held while the function runs. Other callers with the same key wait, then read the stored value instead of running the function again. An exception is not cached. `None` is cached like any other value.

### What the default key looks like

`CallKey` (`cachium/key_builders/_call_key.py`) holds the function object, the prefix and, for each argument, its name, a description and the value itself. Arguments follow the order of the signature and defaults are filled in, so `f(1)` and `f(a=1)` share one entry.

Two arguments match when they have the same type, are equal and have the same `repr`. Equality alone is too loose: `1 == True`, `(1,) == (1.0,)`, `Decimal("1.0") == Decimal("1.00")`. The `repr` is skipped for a few built-in types, where it adds nothing, and for the default `repr` of an object, which shows only the address. Exact tuples and frozensets are described item by item, because their `repr` can hide the type of an item, contain addresses and depend on insertion order. The key keeps the values alive, so an address cannot be reused while the entry exists.

The hash is computed once, when the key is built. A method may change `self` while it runs, and the lock and the storage must still find the key.

Arguments collected by `*args` and `**kwargs` are in the key under names that no parameter can have: `*args[0]` (with the real name of the `*args` parameter) and `**x`. They follow the named arguments. The order of extra keywords matters, because the function can see it: `f(x=1, y=2)` and `f(y=2, x=1)` have different keys.

With a `key_serializer` the key is a string: `[prefix:]<source file>:<function name>:<arg>=<serialized value>`, with a tab between arguments. External storages need it. The name of an extra argument is written with `repr`, because a keyword can be any string: `a=1`, then `'*args[0]'=2`, then `'**x'=3`.

If at least one parameter is marked with `CacheWith`, only the marked parameters go into the key. Example: `user_id: Annotated[int, CacheWith()]`. `*args` and `**kwargs` can be marked too, each on its own.

A call that does not fit the signature raises `TypeError` while the key is built, before the lock is taken. This also covers arguments that are not in the key.

### How the in-memory storages drop entries

An entry expires when its TTL has passed since it was written. When the storage is over `max_size`, the entry written longest ago goes first. Reading an entry does not extend its life or save it from removal, so this is not true LRU, even though the docs and the package description say "LRU".

## Adding a storage

- Subclass `BaseStorage` (`lock`, `get`, `set`) or `BaseAsyncStorage` (`lock`, `aget`, `aset`).
- `lock()` is a regular method in both classes. In the async class it returns an async context manager.
- `get` and `aget` return `Result(value)` when the key is found and `None` when it is not. If you return the bare value, the decorator treats it as not found and gives no error.
- Locks subclass `BaseLock` or `BaseAsyncLock`. In the built-in locks, `timeout=None` waits forever, and a caller whose timeout expires takes the lock by force. The decorator never passes a timeout.
- `cache(storage=...)` takes a factory, not an instance. The built-in storages have a `create_with` class method that returns one.
- `cachium.storages` exports only the base classes and `Result`. Import a concrete storage from its own module, for example `cachium.storages.ttl_map`.
- Annotate keys as `TCacheKey` (any hashable value). If the storage needs strings, set the class attribute `key_serializer`, for example to `ReprSerializer`; the default key is then a string. Without it the storage gets a `CallKey`, and `str(key)` raises `TypeError` on purpose: its text could contain memory addresses. `docs/api/storages.md` has a complete example.
- Log keys with `%r`, not `%s`, for the same reason.
- Add the storage to `docs/api/storages.md` and write tests.

## Adding a serializer

- Create `cachium/serializers/_<name>.py` with a subclass of `Serializer`.
- Implement `serialize(cls, value) -> str`. Put `@override` above `@classmethod`.
- Serializers are passed as classes, not instances: `key_serializer=StrSerializer`.
- Export it from `cachium/serializers/__init__.py`, add it to `docs/api/serializers.md` and test it in `tests/test__serializers.py`.

## Adding a key builder

- Subclass `KeyBuilder` and implement `build_key(*args, **kwargs) -> TCacheKey`. `TCacheKey` is an alias of `Hashable`, so a builder may return `str`.
- `cache(key_builder=...)` takes a factory that is called with no arguments.
- `build_key` gets the arguments exactly as the caller passed them, including `self` for methods. It runs on every call, before the lock is taken, so keep it fast.
- If the cached function can get a keyword named `self`, declare `build_key(self, /, *args, **kwargs)`. Without the `/` such a call raises `TypeError`.
- Export it from `cachium/key_builders/__init__.py`, add it to `docs/api/builders.md` and write tests.

## Gotchas

- **`DefaultKeyBuilder` options do not work with the `@cache(...)` syntax.** The builder needs `func`, which does not exist yet when the factory runs. To set `prefix`, `key_serializer` or `delimiter`, define `f` first, then write `f = cache(storage=..., key_builder=lambda: DefaultKeyBuilder(func=f, prefix="v1"))(f)`.
- **String keys can be wrong for objects.** The default `repr` of an object contains its memory address, and Python reuses addresses. With `key_serializer` a new object can get the result cached for an old one. In a shared storage, same-named functions in one file also share string keys. See [the Redis issue](https://github.com/zoola969/cachium/issues/79).
- **Arguments in the key must be hashable.** A list, a dict or a regular `@dataclass` (also as `self`) raises `TypeError`.
- **The key keeps arguments alive, including `self`.** The built-in storages drop an expired entry only during the next read or write.
- **An argument's own code runs inside the cache.** `__eq__` and `__del__` can run while the storage holds its internal lock: if they call the same cached function, the thread waits for itself forever. `__hash__` and `__repr__` run while the key is built, so the same call there never stops recursing.
- **The hash of a key is fixed, but its equality is not.** If an argument changes, two different keys can become equal. That is why `set` and `aset` delete an equal entry before they write.
- **Put `@cache` directly above the function, below other decorators.** If it is above a `functools.wraps` decorator, the key follows the signature of the wrapper, often `(*args, **kwargs)`. Then `f(1)` and `f(a=1)` have separate entries. If a parameter marked with `CacheWith` is missing from that signature, all marks are ignored and every argument goes into the key.
- **`CacheWith` must be at the top level of the annotation.** In `Annotated[int, CacheWith()] | None` it is ignored. Write `Annotated[int | None, CacheWith()]`.
- **Type hints must be resolvable at runtime.** With `DefaultKeyBuilder`, a name imported only under `TYPE_CHECKING` raises `NameError` when the function is decorated.
- **An async storage must not be shared between event loops.** Its lock binds to the loop where a caller first has to wait, and waiting in another loop raises `RuntimeError`. In tests, create the cached async function inside the test.
- **The default `max_size` differs.** It is 1024 in the constructor of the built-in storages and 1000 in `create_with`.
- **Moving or renaming a module can break the docs.** `docs/api/` refers to private modules by path, and the docs workflow does not run on a pull request that changes only `cachium/`. Run the docs build yourself.

## Conventions

- Ruff runs with all rules on, except a short ignore list in `pyproject.toml`. The line length is 120.
- Imports needed only for type hints go under `if TYPE_CHECKING:`.
- Mark every overriding method with `@override` from `typing_extensions`. Mypy requires it.
- In `key_builders/`, `serializers/` and `storages/`, code lives in private modules (`_name.py`) and the package `__init__.py` exports the public names. The exception is `storages/ttl_map.py`.
- Test files are named `tests/test__<subject>.py`. Async tests need no marker. Add new kinds of signatures to `tests/functions.py`.
- `toml-sort` keeps `pyproject.toml` sorted.

## Planning and releases

- Planned work lives in [GitHub issues](https://github.com/zoola969/cachium/issues), not in a file in the repo.
- Pull request titles follow Conventional Commits. CI checks this.
- **Never create a release, a tag or a PyPI upload without the maintainer's explicit yes for that release.**
- Creating a GitHub release runs `publish.yml`, which uploads the package to PyPI.
- The package version comes from the git tag. The tag must start with `v`, for example `v0.1.0`. A tag without the `v` is ignored, and the build gets a `0.0.0` development version.
