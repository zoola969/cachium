from __future__ import annotations

import inspect
from typing import TYPE_CHECKING, Any

from typing_extensions import override

from cachium._helpers import build_cache_key_template, collect_args_info, get_call_args, get_call_error

from ._abc import KeyBuilder
from ._call_key import CallKey

if TYPE_CHECKING:
    from collections.abc import Callable

    from cachium.serializers import Serializer

    from ._abc import TCacheKey


class DefaultKeyBuilder(KeyBuilder):
    """Build a cache key from the function and the arguments of the call.

    Arguments are matched to the signature and defaults are filled in, so `f(1)` and `f(a=1)` have the same key. A call
    that does not fit the signature raises `TypeError`. If any parameter is marked with `CacheWith`, only the marked
    ones are part of the key.

    Arguments collected by `*args` and `**kwargs` are part of the key too, and the order of these extra keywords
    matters. `*args` and `**kwargs` can be marked with `CacheWith` like any other parameter.

    By default the key holds the argument values themselves. Two calls share an entry when every argument has the
    same type, is equal and has the same `repr`. The default `repr` of an object shows only its address and is ignored.
    In a tuple or a frozenset this applies to each item. Arguments must be hashable, otherwise `build_key` raises
    `TypeError`.

    With a `key_serializer` the key is a string, which a storage outside the process needs. It is only as unique as
    the strings that the serializer returns.
    """

    def __init__(
        self,
        *,
        prefix: str | None = None,
        func: Callable[..., Any],
        key_serializer: type[Serializer] | None = None,
        delimiter: str = "\t",
    ) -> None:
        """:param prefix: A string that separates these keys from other keys of the same function.

        :type prefix: str
        :param func: The function whose arguments will be analyzed for cache generation purposes.
        :type func: Callable[..., Any]
        :param key_serializer: A serializer class that turns each argument into a string. `None` keeps the values.
        :type key_serializer: type[Serializer] | None
        :param delimiter: A string between the arguments of a string key. Not used without `key_serializer`.
        :type delimiter: str
        :returns: None
        :rtype: None
        """
        self._func = func
        self._prefix = prefix
        self._key_serializer = key_serializer
        self._string_prefix = self._build_key_prefix(func, prefix)
        self._delimiter = delimiter
        self._args_info = collect_args_info(func)
        # `by_name` follows the order of the signature, so `f(a=1, b=2)` and `f(b=2, a=1)` have the same key.
        self._key_args = tuple(name for name, arg_info in self._args_info.by_name.items() if arg_info.cached)
        self._cache_key_template = build_cache_key_template(self._key_args, delimiter=delimiter)

    @staticmethod
    def _build_key_prefix(func: Callable[..., Any], prefix: str | None) -> str:
        """Build the prefix for a string cache key."""
        if not prefix:
            return f"{inspect.getfile(func)}:{func.__name__}"
        return f"{prefix}:{inspect.getfile(func)}:{func.__name__}"

    @override
    def build_key(
        self,
        /,  # `**kwargs` can contain `self`
        *args: Any,
        **kwargs: Any,
    ) -> TCacheKey:
        call = get_call_args(self._args_info, args, kwargs)
        if call is None:
            raise get_call_error(self._func, args, kwargs)
        call_args, extras = call
        key_args = {name: call_args[name] for name in self._key_args}
        if self._key_serializer is None:
            return CallKey(self._func, self._prefix, {**key_args, **extras})
        serialized = {name: self._key_serializer.serialize(value) for name, value in key_args.items()}
        key = f"{self._string_prefix}:{self._cache_key_template.format(**serialized)}"
        for name, value in extras.items():
            # A keyword can be any string. `repr` puts it in quotes, so it cannot look like another part of the key.
            key += f"{self._delimiter}{name!r}={self._key_serializer.serialize(value)}"
        return key
