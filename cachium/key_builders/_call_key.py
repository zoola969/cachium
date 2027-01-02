from __future__ import annotations

from typing import TYPE_CHECKING, Any

from typing_extensions import override

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

# For exactly these types, equal values of one type are interchangeable, so the slower `repr` adds nothing.
_EXACT_TYPES = frozenset({str, int, bool, bytes, type(None)})

# Annotated as `object`, because mypy rejects an identity check between the two method types.
_DEFAULT_REPR: object = object.__repr__


def _describe(value: Any) -> object:  # noqa: ANN401
    """Return what has to match, besides equality, for two arguments to share an entry.

    Equality alone is too loose: `1 == True`, `(1,) == (1.0,)`, `0.0 == -0.0`, and two datetimes in different time
    zones can be equal. The type and the `repr` tell them apart. The default `repr` shows only the memory address,
    which says nothing about the value.

    Tuples and frozensets are described item by item. Their `repr` can hide the type of an item, contain its address,
    and, for a frozenset, depend on the order in which the items were added.
    """
    type_ = type(value)
    if type_ is tuple:
        return type_, tuple(map(_describe, value))
    if type_ is frozenset:
        # In pairs, because `frozenset({True, 0})` equals `frozenset({1, False})` and has the same set of item types.
        return type_, frozenset([(_describe(item), item) for item in value])
    if type_ in _EXACT_TYPES or type_.__repr__ is _DEFAULT_REPR:
        return type_
    return type_, repr(value)


class CallKey:
    """Cache key that holds the function and the argument values themselves.

    Holding the values keeps them alive, so Python cannot give the address of an argument to another object while
    the entry exists.

    The hash is computed once. A method may change `self` while it runs, and the storage must still find the key.
    """

    __slots__ = ("_hash", "_parts")

    def __init__(self, func: Callable[..., Any], prefix: str | None, call_args: Mapping[str, Any]) -> None:
        parts: list[object] = [func, prefix]
        hashes: list[object] = [func, prefix]
        for name, value in call_args.items():
            try:
                value_hash = hash(value)
            except TypeError as e:
                msg = (
                    f"Cannot build a cache key for '{func.__qualname__}': "
                    f"argument '{name}' of type '{type(value).__name__}' is not hashable ({e}). "
                    "Convert it before the call: a list to a tuple, a set to a frozenset, a dict to a tuple of its "
                    "items. A dataclass needs `frozen=True`, another class with `__eq__` needs `__hash__`. "
                    "If the result does not depend on it, leave it out of the key: mark the other parameters with "
                    "CacheWith."
                )
                raise TypeError(msg) from e
            description = _describe(value)
            # The description goes before the value: a mismatch there ends the comparison before the value's `__eq__`.
            parts += (name, description, value)
            hashes += (name, description, value_hash)
        self._parts = tuple(parts)
        self._hash = hash(tuple(hashes))

    @override
    def __hash__(self) -> int:
        return self._hash

    @override
    def __eq__(self, other: object) -> bool:
        if not isinstance(other, CallKey):
            return NotImplemented
        return self._parts == other._parts

    @override
    def __repr__(self) -> str:
        func, prefix, *args = self._parts
        return f"<CallKey prefix={prefix!r} func={func!r} args={dict(zip(args[::3], args[2::3], strict=True))!r}>"

    @override
    def __str__(self) -> str:
        """Refuse to become a string: the text could contain memory addresses, which Python reuses."""
        msg = (
            "This cache key holds argument values and cannot be used as a string. "
            "To get string keys, set `key_serializer` in the storage, for example to ReprSerializer. "
            "If you create the key builder yourself, pass `key_serializer` to DefaultKeyBuilder."
        )
        raise TypeError(msg)
