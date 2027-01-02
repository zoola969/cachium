from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, ClassVar, Generic, TypeVar

from typing_extensions import override

if TYPE_CHECKING:
    from datetime import timedelta
    from types import TracebackType

    from typing_extensions import Self

    from cachium.key_builders import TCacheKey
    from cachium.serializers import Serializer

TValue = TypeVar("TValue")


class Result(Generic[TValue]):
    """Result wrapper."""

    __slots__ = ("_value",)

    def __init__(self, value: TValue) -> None:
        self._value = value

    @override
    def __repr__(self) -> str:
        return f"Result({self._value!r})"

    @property
    def value(self) -> TValue:
        """Return the inner value."""
        return self._value


class BaseLock(ABC):
    @abstractmethod
    def __enter__(self) -> Self: ...

    @abstractmethod
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...


class BaseAsyncLock(ABC):
    @abstractmethod
    async def __aenter__(self) -> Self: ...

    @abstractmethod
    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None: ...


TLock = TypeVar("TLock", bound=BaseLock)
TAsyncLock = TypeVar("TAsyncLock", bound=BaseAsyncLock)


class BaseStorage(ABC, Generic[TValue, TLock]):
    """Base class for storages of regular functions."""

    key_serializer: ClassVar[type[Serializer] | None] = None
    """Set it in a storage that needs string keys. The default key is then a string made with this serializer."""

    @abstractmethod
    def lock(self, key: TCacheKey, *, timeout: timedelta | None = None) -> TLock:
        """Return lock for the key."""

    @abstractmethod
    def get(self, key: TCacheKey) -> Result[TValue] | None:
        """Get value by key."""

    @abstractmethod
    def set(self, key: TCacheKey, value: TValue) -> None:
        """Set value by key."""


class BaseAsyncStorage(ABC, Generic[TValue, TAsyncLock]):
    """Base class for storages of `async` functions."""

    key_serializer: ClassVar[type[Serializer] | None] = None
    """Set it in a storage that needs string keys. The default key is then a string made with this serializer."""

    @abstractmethod
    def lock(self, key: TCacheKey, *, timeout: timedelta | None = None) -> TAsyncLock:
        """Return lock for the key."""

    @abstractmethod
    async def aget(self, key: TCacheKey) -> Result[TValue] | None:
        """Get value by key async."""

    @abstractmethod
    async def aset(self, key: TCacheKey, value: TValue) -> None:
        """Set value by key async."""
