from __future__ import annotations

import asyncio
import time
from collections import defaultdict
from concurrent.futures.thread import ThreadPoolExecutor
from datetime import timedelta
from typing import TYPE_CHECKING, Annotated, Any

import pytest
from typing_extensions import override

from cachium import CacheWith, cache
from cachium.key_builders import KeyBuilder
from cachium.serializers import ReprSerializer
from cachium.storages.ttl_map import TTLMapAsyncStorage, TTLMapStorage

if TYPE_CHECKING:
    from collections.abc import Callable

    from cachium._decorators import PAsyncStorage, PStorage


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        (1, 2, 3),
        (1, 1, 2),
        (5, 10, 15),
    ],
)
def test_cache(a: int, b: int, expected: int) -> None:
    """Test that the cache decorator works correctly for synchronous functions."""
    calls: dict[tuple[int, int], int] = defaultdict(int)

    @cache(storage=TTLMapStorage.create_with(max_size=1000, ttl=timedelta(seconds=1)))
    def func(x: int, y: int) -> int:
        nonlocal calls
        calls[(x, y)] += 1
        return x + y

    # First call should execute the function
    assert func(a, b) == expected

    # Second call should use the cached result
    assert func(a, b) == expected

    # The function should only be called once for each unique set of arguments
    assert calls[(a, b)] == 1


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        (1, 2, 3),
        (1, 1, 2),
        (5, 10, 15),
    ],
)
async def test_cache_async(a: int, b: int, expected: int) -> None:
    """Test that the cache decorator works correctly for asynchronous functions."""
    calls: dict[tuple[int, int], int] = defaultdict(int)

    @cache(storage=TTLMapAsyncStorage.create_with(max_size=1000, ttl=timedelta(seconds=1)))
    async def func(x: int, y: int) -> int:
        nonlocal calls
        calls[(x, y)] += 1
        return x + y

    # First call should execute the function
    assert await func(a, b) == expected

    # Second call should use the cached result
    assert await func(a, b) == expected

    # The function should only be called once for each unique set of arguments
    assert calls[(a, b)] == 1


@pytest.mark.parametrize(
    ("a", "b", "expected", "tasks_count"),
    [
        (1, 2, 3, 100),
        (5, 10, 15, 50),
    ],
)
async def test_cache_dog_piling_async(a: int, b: int, expected: int, tasks_count: int) -> None:
    """Test dog-piling prevention in an asynchronous context.

    Tests the behavior of the caching mechanism to prevent dog-piling in an
    asynchronous context. It verifies that concurrent calls to a cached
    function with the same arguments at the same time result in only one actual function call,
    returning the cached result for the rest.
    """
    calls = 0

    @cache(storage=TTLMapAsyncStorage.create_with(max_size=1000, ttl=timedelta(seconds=1)))
    async def func(x: int, y: int) -> int:
        await asyncio.sleep(0.1)
        nonlocal calls
        calls += 1
        return x + y

    tasks = [func(a, b) for _ in range(tasks_count)]

    results = await asyncio.gather(*tasks)
    assert all(result == expected for result in results)
    assert calls == 1


@pytest.mark.parametrize(
    ("a", "b", "expected", "workers_count"),
    [
        (1, 2, 3, 16),
        (5, 10, 15, 8),
    ],
)
def test_cache_dog_piling_sync(a: int, b: int, expected: int, workers_count: int) -> None:
    """Test that the cache decorator prevents dog-piling in a multithreaded environment.

    Dog-piling occurs when multiple threads try to compute the same value simultaneously.
    The cache should ensure the function is called only once despite multiple concurrent requests.
    """
    calls = 0

    @cache(storage=TTLMapStorage.create_with(max_size=1000, ttl=timedelta(seconds=1)))
    def func(x: int, y: int) -> int:
        time.sleep(0.1)
        nonlocal calls
        calls += 1
        return x + y

    # Configure concurrent environment
    tasks_count = workers_count * 8
    executor = ThreadPoolExecutor(max_workers=workers_count)

    # Create input arguments - each call will pass a tuple of (a, b)
    input_args = ((a, b) for _ in range(tasks_count))

    # Execute a function concurrently and check results
    results = executor.map(lambda p: func(*p), input_args)

    # Verify all results equal the expected value, and the function was called exactly once
    assert all(result == expected for result in results)
    assert calls == 1


@pytest.mark.parametrize(
    ("a", "b", "workers_count"),
    [
        (1, 2, 16),
        (5, 10, 8),
    ],
)
def test_cache_failing_func_sync(a: int, b: int, workers_count: int) -> None:
    """Test that failing functions are not cached in synchronous context."""
    calls = 0

    @cache(storage=TTLMapStorage.create_with(max_size=1000, ttl=timedelta(seconds=1)))
    def func(x: int, y: int) -> int:
        time.sleep(0.03)
        nonlocal calls
        calls += 1
        msg = f"Test error: {x}, {y}"
        raise ValueError(msg)

    tasks_count = workers_count * 2
    executor = ThreadPoolExecutor(max_workers=workers_count)

    # Create input arguments - each call will pass the same tuple
    input_args = ((a, b) for _ in range(tasks_count))

    # Execute a function concurrently and check results
    def func2(p: tuple[int, int]) -> int:
        try:
            return func(*p)
        except ValueError:
            return 0

    results = executor.map(func2, input_args)

    assert all(result == 0 for result in results)
    # Each call should execute the function (no caching of errors)
    assert calls == tasks_count


@pytest.mark.parametrize(
    ("a", "b", "tasks_count"),
    [
        (1, 2, 10),
        (5, 10, 5),
    ],
)
async def test_cache_failing_func_async(a: int, b: int, tasks_count: int) -> None:
    """Test that failing functions are not cached in asynchronous context."""
    calls = 0

    @cache(storage=TTLMapAsyncStorage.create_with(max_size=1000, ttl=timedelta(seconds=1)))
    async def func(x: int, y: int) -> int:
        await asyncio.sleep(0.1)
        nonlocal calls
        calls += 1
        msg = f"Test error: {x}, {y}"
        raise ValueError(msg)

    async def func2(x: int, y: int) -> int:
        try:
            return await func(x, y)
        except ValueError:
            return 0

    tasks = [func2(a, b) for _ in range(tasks_count)]

    results = await asyncio.gather(*tasks)

    assert all(result == 0 for result in results)
    # Each call should execute the function (no caching of errors)
    assert calls == tasks_count


async def _af() -> None:
    pass


def _f() -> None:
    pass


@pytest.mark.parametrize(
    ("func", "storage"),
    [
        (_af, TTLMapStorage.create_with(max_size=1000, ttl=timedelta(seconds=1))),
        (_f, TTLMapAsyncStorage.create_with(max_size=1000, ttl=timedelta(seconds=1))),
    ],
)
def test__decorator__invalid_storage(func: Callable[..., Any], storage: PStorage | PAsyncStorage) -> None:
    """Test that the decorator raises TypeError for invalid storage."""
    with pytest.raises(TypeError, match=r"(Async|Regular) function requires a(n async| sync) storage"):
        cache(storage=storage)(func)


def test__decorator__cache_only_by_chosen_args():
    calls: dict[tuple[str, int, float], int] = defaultdict(int)

    @cache(storage=TTLMapStorage.create_with(max_size=1000, ttl=timedelta(seconds=1)))
    def func(a: Annotated[str, CacheWith()], b: int, c: Annotated[float, CacheWith]) -> str:
        nonlocal calls
        calls[(a, b, c)] += 1
        return f"{a}, {c}"

    result = []
    result.append(func("test", 1, 1.0))
    result.append(func("test", 2, 1.0))  # this call hits the cache, despite different `b`
    result.append(func("test2", 1, 1.0))
    result.append(func("test", 1, 2.0))

    assert result == ["test, 1.0", "test, 1.0", "test2, 1.0", "test, 2.0"]
    assert all(v == 1 for v in calls.values())


class _Box:
    """Object with the default `__repr__`, which shows the memory address."""

    def __init__(self, value: int) -> None:
        self.value = value

    @cache(storage=TTLMapStorage.create_with())
    def get(self) -> int:
        return self.value

    @cache(storage=TTLMapAsyncStorage.create_with())
    async def aget(self) -> int:
        return self.value


def test__short_lived_objects__sync() -> None:
    """Python reuses the address of a deleted object. A new object must not get the result of the deleted one."""

    @cache(storage=TTLMapStorage.create_with())
    def read(box: _Box) -> int:
        return box.value

    assert [_Box(i).get() for i in range(1000)] == list(range(1000))
    assert [read(_Box(i)) for i in range(1000)] == list(range(1000))


async def test__short_lived_objects__async() -> None:
    @cache(storage=TTLMapAsyncStorage.create_with())
    async def read(box: _Box) -> int:
        return box.value

    assert [await _Box(i).aget() for i in range(1000)] == list(range(1000))
    assert [await read(_Box(i)) for i in range(1000)] == list(range(1000))


def test__unhashable_argument__function_is_not_called() -> None:
    calls = 0

    @cache(storage=TTLMapStorage.create_with())
    def func(a: list[int]) -> int:
        nonlocal calls
        calls += 1
        return len(a)

    with pytest.raises(TypeError, match=r"argument 'a' of type 'list' is not hashable"):
        func([1])
    assert calls == 0


class _Counter:
    """Object whose hash and equality depend on a value that changes."""

    def __init__(self, value: int) -> None:
        self.value = value

    @override
    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Counter) and self.value == other.value

    @override
    def __hash__(self) -> int:
        return hash(self.value)


def _increase(counter: _Counter) -> int:
    counter.value += 10
    return counter.value


def test__argument_changed_by_the_function__sync() -> None:
    """The lock is released, the result is stored under the original value, and eviction works."""
    storage = TTLMapStorage[int](max_size=2, ttl=None)
    func = cache(storage=lambda: storage)(_increase)

    assert [func(_Counter(i)) for i in (0, 10, 20, 30)] == [10, 20, 30, 40]
    assert storage._lock_storage._locks == {}


async def test__argument_changed_by_the_function__async() -> None:
    storage = TTLMapAsyncStorage[int](max_size=2, ttl=None)

    @cache(storage=lambda: storage)
    async def func(counter: _Counter) -> int:
        return _increase(counter)

    assert [await func(_Counter(i)) for i in (0, 10, 20, 30)] == [10, 20, 30, 40]
    assert storage._lock_storage._locks == {}


class _Entity:
    """Object with a constant hash, equal to another one while their values are equal."""

    def __init__(self, value: int) -> None:
        self.value = value

    @override
    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Entity) and self.value == other.value

    @override
    def __hash__(self) -> int:
        return 1


def _save(entity: _Entity) -> int:
    entity.value += 1
    return entity.value


def test__keys_become_equal_during_the_call__sync() -> None:
    """Two keys that differ before the call and are equal after it must not break the storage."""
    storage = TTLMapStorage[int](max_size=1, ttl=None)
    func = cache(storage=lambda: storage)(_save)

    first, second = _Entity(1), _Entity(1)
    assert (func(first), func(second)) == (2, 2)
    assert len(storage._storage) == 1
    second.value = 99  # From here on the two keys differ again.

    assert [func(_Entity(i)) for i in (10, 20, 30)] == [11, 21, 31]


async def test__keys_become_equal_during_the_call__async() -> None:
    storage = TTLMapAsyncStorage[int](max_size=1, ttl=None)

    @cache(storage=lambda: storage)
    async def func(entity: _Entity) -> int:
        return _save(entity)

    first, second = _Entity(1), _Entity(1)
    assert (await func(first), await func(second)) == (2, 2)
    assert len(storage._storage) == 1
    second.value = 99

    assert [await func(_Entity(i)) for i in (10, 20, 30)] == [11, 21, 31]


def test__shared_storage__functions_do_not_collide() -> None:
    storage = TTLMapStorage[int]()

    def create(result: int) -> Callable[[int], int]:
        @cache(storage=lambda: storage)
        def func(a: int) -> int:
            return result

        return func

    first, second = create(1), create(2)
    assert (first(0), second(0)) == (1, 2)


class _StringKeyStorage(TTLMapStorage[int]):
    key_serializer = ReprSerializer


class _AsyncStringKeyStorage(TTLMapAsyncStorage[int]):
    key_serializer = ReprSerializer


async def test__storage_with_key_serializer_gets_string_keys() -> None:
    storage, async_storage = _StringKeyStorage(), _AsyncStringKeyStorage()

    @cache(storage=lambda: storage)
    def func(a: int) -> int:
        return a

    @cache(storage=lambda: async_storage)
    async def async_func(a: int) -> int:
        return a

    assert (func(1), await async_func(1)) == (1, 1)
    assert list(storage._storage) == [f"{__file__}:func:a=1"]
    assert list(async_storage._storage) == [f"{__file__}:async_func:a=1"]


class _FirstArgumentKeyBuilder(KeyBuilder):
    @override
    def build_key(self, *args: Any, **kwargs: Any) -> str:
        return f"first:{args[0]}"


def test__custom_key_builder() -> None:
    storage = TTLMapStorage[int]()

    @cache(storage=lambda: storage, key_builder=_FirstArgumentKeyBuilder)
    def add(a: int, b: int) -> int:
        return a + b

    assert (add(1, 2), add(1, 3)) == (3, 3)
    assert list(storage._storage) == ["first:1"]


def _join(a: int, *args: int, **kwargs: int) -> str:
    return f"{a} {args} {kwargs}"


_JOIN_CALLS: list[tuple[tuple[int, ...], dict[str, int]]] = [
    ((1,), {}),
    ((1, 2), {}),
    ((1, 3), {}),
    ((1,), {"x": 1}),
    ((1,), {"x": 2}),
    ((1,), {"x": 1, "y": 2}),
    ((1,), {"y": 2, "x": 1}),
]


def test__extra_arguments__sync() -> None:
    """Each call gets its own result, also when it is read from the cache."""
    func = cache(storage=TTLMapStorage.create_with())(_join)
    for args, kwargs in _JOIN_CALLS * 2:
        assert func(*args, **kwargs) == _join(*args, **kwargs)


async def test__extra_arguments__async() -> None:
    @cache(storage=TTLMapAsyncStorage.create_with())
    async def func(a: int, *args: int, **kwargs: int) -> str:
        return _join(a, *args, **kwargs)

    for args, kwargs in _JOIN_CALLS * 2:
        assert await func(*args, **kwargs) == _join(*args, **kwargs)


_INVALID_CALLS: list[tuple[tuple[int, ...], dict[str, int]]] = [
    ((1, 2), {"zzz": 3}),
    ((1, 2), {"a": 1}),
    ((1, 2, 3), {}),
    ((1,), {}),
    ((), {}),
]


@pytest.mark.parametrize(("args", "kwargs"), _INVALID_CALLS)
def test__invalid_call_does_not_hit_the_cache__sync(args: tuple[int, ...], kwargs: dict[str, int]) -> None:
    @cache(storage=TTLMapStorage.create_with())
    def func(a: int, b: int) -> int:
        return a + b

    @cache(storage=TTLMapStorage.create_with())
    def marked(a: Annotated[int, CacheWith()], b: int) -> int:
        return a + b

    for f in (func, marked):
        assert f(1, 2) == 3
        with pytest.raises(TypeError, match=rf"{f.__name__}\(\)"):
            f(*args, **kwargs)


@pytest.mark.parametrize(("args", "kwargs"), _INVALID_CALLS)
async def test__invalid_call_does_not_hit_the_cache__async(args: tuple[int, ...], kwargs: dict[str, int]) -> None:
    @cache(storage=TTLMapAsyncStorage.create_with())
    async def func(a: int, b: int) -> int:
        return a + b

    @cache(storage=TTLMapAsyncStorage.create_with())
    async def marked(a: Annotated[int, CacheWith()], b: int) -> int:
        return a + b

    for f in (func, marked):
        assert await f(1, 2) == 3
        with pytest.raises(TypeError, match=rf"{f.__name__}\(\)"):
            await f(*args, **kwargs)
