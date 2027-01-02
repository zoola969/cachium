from __future__ import annotations

from asyncio import iscoroutinefunction
from collections.abc import Callable
from functools import wraps
from typing import TYPE_CHECKING, Any, Protocol, TypeVar, cast

from typing_extensions import ParamSpec

from cachium.key_builders import DefaultKeyBuilder
from cachium.logger import logger
from cachium.storages import BaseAsyncLock, BaseAsyncStorage, BaseLock, BaseStorage, Result

if TYPE_CHECKING:
    from collections.abc import Awaitable

    from cachium.key_builders import KeyBuilder

TLock = TypeVar("TLock", bound=BaseLock)
TAsyncLock = TypeVar("TAsyncLock", bound=BaseAsyncLock)
P = ParamSpec("P")
T = TypeVar("T")
F = TypeVar("F", bound=Callable[..., Any])


class PKeyBuilder(Protocol):
    def __call__(self) -> KeyBuilder: ...


class PStorage(Protocol[T, TLock]):
    def __call__(self) -> BaseStorage[T, TLock]: ...


class PAsyncStorage(Protocol[T, TAsyncLock]):
    def __call__(self) -> BaseAsyncStorage[T, TAsyncLock]: ...


def cache(
    *,
    storage: PStorage[T, TLock] | PAsyncStorage[T, TAsyncLock],
    key_builder: PKeyBuilder | None = None,
) -> Callable[[F], F]:
    """Cache decorator.

    Decorate a function to cache its results based on a generated key.

    Args:
      storage: A callable that returns a storage instance used to store cached
        values. For synchronous functions this must return a subclass of
        BaseStorage; for asynchronous functions this must return a subclass of
        BaseAsyncStorage. Passing a sync storage to an async function (or vice
        versa) raises TypeError.
      key_builder: Optional callable that returns a KeyBuilder to construct
        cache keys from the function call. If omitted, DefaultKeyBuilder is
        used, which builds the key from the function and the argument values.
        The arguments must then be hashable, unless the storage sets
        `key_serializer` to get string keys.

    Returns:
      A wrapper function with the same signature that retrieves values from the
      storage when available and stores fresh results otherwise.

    Examples:
      Minimal usage:
        >>> from cachium import cache
        >>> from cachium.storages.ttl_map import TTLMapStorage
        >>> @cache(storage=TTLMapStorage.create_with())
        ... def add(a: int, b: int) -> int:
        ...     return a + b
        >>> add(1, 2)
        3
        >>> add(1, 2)
        3

      Async usage:
        >>> import asyncio
        >>> from cachium import cache
        >>> from cachium.storages.ttl_map import TTLMapAsyncStorage
        >>> @cache(storage=TTLMapAsyncStorage.create_with())
        ... async def add_async(a: int, b: int) -> int:
        ...     return a + b
        >>> asyncio.run(add_async(1, 2))
        3

    """

    def _create_key_builder(f: F, s: BaseStorage[T, TLock] | BaseAsyncStorage[T, TAsyncLock]) -> KeyBuilder:
        if key_builder is not None:
            return key_builder()
        return DefaultKeyBuilder(func=f, key_serializer=s.key_serializer)

    def _decorator(f: F) -> F:
        s = storage()
        if iscoroutinefunction(f):
            if not isinstance(s, BaseAsyncStorage):
                msg = "Async function requires an async storage"
                raise TypeError(msg)
            return cast(
                "F",
                _async_wrapper(func=f, storage=s, key_builder=_create_key_builder(f, s)),
            )
        if not isinstance(s, BaseStorage):
            msg = "Regular function requires a sync storage"
            raise TypeError(msg)
        return cast(
            "F",
            _wrapper(func=f, storage=s, key_builder=_create_key_builder(f, s)),
        )

    return _decorator


def _wrapper(
    func: Callable[P, T],
    storage: BaseStorage[T, TLock],
    key_builder: KeyBuilder,
) -> Callable[P, T]:

    @wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        key = key_builder.build_key(*args, **kwargs)
        with storage.lock(key):
            if (cached_result := storage.get(key)) and isinstance(cached_result, Result):
                logger.debug("Value for key %r has been retrieved from cache", key)
                return cached_result.value
            logger.debug("No entry for key %r in cache", key)

            result = func(*args, **kwargs)

            storage.set(key, result)
            logger.debug("Value for key %r has been set to cache", key)
        return result

    return wrapper


def _async_wrapper(
    func: Callable[P, Awaitable[T]],
    storage: BaseAsyncStorage[T, TAsyncLock],
    key_builder: KeyBuilder,
) -> Callable[P, Awaitable[T]]:

    @wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> T:
        key = key_builder.build_key(*args, **kwargs)
        async with storage.lock(key):
            if (cached_result := await storage.aget(key)) and isinstance(cached_result, Result):
                logger.debug("Value for key %r has been retrieved from cache", key)
                return cached_result.value
            logger.debug("No entry for key %r in cache", key)

            result = await func(*args, **kwargs)
            await storage.aset(key, result)
            logger.debug("Value for key %r has been set to cache", key)
        return result

    return wrapper
