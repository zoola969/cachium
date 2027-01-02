from __future__ import annotations

import inspect
import re
from dataclasses import dataclass
from functools import wraps
from itertools import combinations
from typing import TYPE_CHECKING, Annotated, Any

import pytest
from typing_extensions import override

from cachium import CacheWith
from cachium.key_builders import DefaultKeyBuilder
from cachium.serializers import ReprSerializer, StrSerializer
from tests.functions import TestFunctions, func1

if TYPE_CHECKING:
    from collections.abc import Callable

    from cachium.key_builders import TCacheKey

_TEST_FILE = inspect.getfile(func1)


@pytest.mark.parametrize(
    ("func", "args", "kwargs", "expected_key"),
    [
        (
            func,
            args,
            kwargs,
            f"{_TEST_FILE}"
            f":{func.__name__}"
            f":{','.join(f'{arg_name}={arg_value}' for arg_name, arg_value in call_args.items())}",
        )
        for func, possible_calls in TestFunctions.items()
        for (args, kwargs, call_args) in possible_calls
    ],
)
def test__default_key_builder__build_key(
    func: Callable[..., Any],
    args: list[Any],
    kwargs: dict[str, Any],
    expected_key: str,
):
    assert (
        DefaultKeyBuilder(func=func, key_serializer=StrSerializer, delimiter=",").build_key(*args, **kwargs)
        == expected_key
    )


def _add(a: int, b: int = 0) -> int:
    return a + b


def test__default_key_builder__same_call_has_same_key() -> None:
    builder = DefaultKeyBuilder(func=_add)
    key = builder.build_key(1)
    assert key == builder.build_key(a=1)
    assert key == builder.build_key(1, 0)
    assert key == builder.build_key(b=0, a=1)
    assert key != builder.build_key(0, 1)


def test__default_key_builder__unhashable_argument_left_out() -> None:
    def func(a: Annotated[int, CacheWith()], b: list[int]) -> None:
        return

    builder = DefaultKeyBuilder(func=func)
    assert builder.build_key(1, [1]) == builder.build_key(1, [2])


def test__default_key_builder__serializer_accepts_unhashable() -> None:
    key = DefaultKeyBuilder(func=_add, key_serializer=ReprSerializer).build_key([1])
    assert key == f"{inspect.getfile(_add)}:_add:a=[1]\tb=0"


def _func() -> None:
    return


_TEST_FILE = inspect.getfile(_func)


@pytest.mark.parametrize(
    ("prefix", "expected"),
    [
        (None, f"{_TEST_FILE}:_func"),
        ("", f"{_TEST_FILE}:_func"),
        ("_prefix_", f"_prefix_:{_TEST_FILE}:_func"),
    ],
)
def test__default_key_builder__build_key_prefix(prefix: str | None, expected: str):
    assert DefaultKeyBuilder._build_key_prefix(_func, prefix) == expected


def _extras(a: int = 0, *args: Any, **kwargs: Any) -> None:
    return


def _positional_only(a: int = 0, /, **kwargs: Any) -> None:
    return


def _build(func: Callable[..., Any], *calls: tuple[tuple[Any, ...], dict[str, Any]], string: bool) -> list[TCacheKey]:
    builder = DefaultKeyBuilder(func=func, key_serializer=ReprSerializer if string else None)
    return [builder.build_key(*args, **kwargs) for args, kwargs in calls]


@pytest.mark.parametrize("string", [False, True])
@pytest.mark.parametrize(
    ("func", "calls"),
    [
        (_extras, [((1,), {}), ((1,), {"x": 1}), ((1,), {"x": 2}), ((1,), {"y": 1}), ((1,), {"x": 1, "y": 1})]),
        (_extras, [((1,), {}), ((1, 2), {}), ((1, 3), {}), ((1, 2, 3), {}), ((1, 3, 2), {}), ((1,), {"args": (2,)})]),
        # The function can see the order of extra keywords.
        (_extras, [((1,), {"x": 1, "y": 2}), ((1,), {"y": 2, "x": 1})]),
        # Here `a=9` is an extra keyword, and the parameter `a` keeps its own value.
        (_positional_only, [((1,), {"a": 9}), ((2,), {"a": 9}), ((), {"a": 9}), ((9,), {}), ((), {})]),
        (_extras, [((1,), {"self": 3}), ((1,), {"self": 4})]),
        (_extras, [((1,), {"x": 1}), ((1,), {"x": 1.0}), ((1,), {"x": True})]),
        (_extras, [((1, 1), {}), ((1, 1.0), {}), ((1, True), {})]),
        (lambda *args, **kwargs: None, [((), {}), ((1,), {}), ((1, 2), {}), ((), {"x": 1}), ((), {"args": (1,)})]),
        # Names that look like a part of a string key.
        (
            _extras,
            [
                ((1,), {"x": 1, "y": 2}),
                ((1,), {"x=1\t**y": 2}),
                ((1,), {"x'=1\t'**y": 2}),
                ((1,), {"'**x'=1\t'**y'": 2}),
                ((1, 2), {}),
                ((1,), {"*args[0]": 2}),
                ((1,), {"args[0]": 2}),
                ((1,), {"odd = {name}\t": 1}),
            ],
        ),
    ],
)
def test__default_key_builder__extras__different_keys(
    func: Callable[..., Any],
    calls: list[tuple[tuple[Any, ...], dict[str, Any]]],
    string: bool,
) -> None:
    for first, second in combinations(_build(func, *calls, string=string), 2):
        assert first != second
    assert _build(func, *calls, string=string) == _build(func, *calls, string=string)


def test__default_key_builder__extras__order_of_named_keywords_does_not_matter() -> None:
    def func(*, a: int, b: int, **kwargs: Any) -> None:
        return

    builder = DefaultKeyBuilder(func=func)
    assert builder.build_key(a=1, x=3, b=2) == builder.build_key(b=2, a=1, x=3)


def test__default_key_builder__extras__string_key() -> None:
    builder = DefaultKeyBuilder(func=_extras, key_serializer=ReprSerializer)
    key = builder.build_key(1, "b", x=3, **{"\ud800": 4})
    assert key == f"{inspect.getfile(_extras)}:_extras:a=1\t'*args[0]'='b'\t'**x'=3\t'**\\ud800'=4"
    assert key.encode()


def test__default_key_builder__extras__keyword_is_a_string_subclass() -> None:
    """Only the text of the name counts, not how its class formats it."""

    class Name(str):
        __slots__ = ()

        @override
        def __format__(self, format_spec: str) -> str:
            return "name"

    builder = DefaultKeyBuilder(func=_extras)
    assert builder.build_key(**{Name("x"): 1}) == builder.build_key(x=1)
    assert builder.build_key(**{Name("x"): 1}) != builder.build_key(**{Name("y"): 1})


@pytest.mark.parametrize(
    ("args", "kwargs", "name"),
    [
        ((1, 2, []), {}, "*args[1]"),
        ((1,), {"x": []}, "**x"),
    ],
)
def test__default_key_builder__extras__unhashable(args: tuple[Any, ...], kwargs: dict[str, Any], name: str) -> None:
    with pytest.raises(TypeError, match=re.escape(f"argument '{name}' of type 'list' is not hashable")):
        DefaultKeyBuilder(func=_extras).build_key(*args, **kwargs)


def _strict(a: int, /, b: int, *, c: int = 0) -> None:
    return


@pytest.mark.parametrize(
    ("args", "kwargs", "name"),
    [
        ((1, 2, 3), {}, ""),
        ((1, 2), {"zzz": 3}, "'zzz'"),
        ((1, 2), {"b": 3}, "'b'"),
        ((1,), {}, "'b'"),
        ((), {"a": 1, "b": 2}, "'a'"),
    ],
)
def test__default_key_builder__invalid_call(args: tuple[Any, ...], kwargs: dict[str, Any], name: str) -> None:
    with pytest.raises(TypeError, match=rf"_strict\(\) .*{name}"):
        DefaultKeyBuilder(func=_strict).build_key(*args, **kwargs)


def test__default_key_builder__marked_args() -> None:
    def func(a: int, *args: Annotated[int, CacheWith()], **kwargs: Any) -> None:
        return

    builder = DefaultKeyBuilder(func=func)
    assert builder.build_key(1, 2, x=1) == builder.build_key(5, 2, x=[])
    assert builder.build_key(1, 2) != builder.build_key(1, 3)
    assert builder.build_key(1, 2) != builder.build_key(1)


def test__default_key_builder__marked_kwargs() -> None:
    def func(a: int, *args: Any, **kwargs: Annotated[int, CacheWith()]) -> None:
        return

    builder = DefaultKeyBuilder(func=func)
    assert builder.build_key(1, 2, x=1) == builder.build_key(5, [], x=1)
    assert builder.build_key(1, x=1) != builder.build_key(1, x=2)


def test__default_key_builder__marked_parameter_and_kwargs() -> None:
    def func(a: Annotated[int, CacheWith()], b: int = 0, **kwargs: Annotated[int, CacheWith()]) -> None:
        return

    builder = DefaultKeyBuilder(func=func)
    assert builder.build_key(1, 2, x=1) == builder.build_key(1, 3, x=1)
    assert builder.build_key(1, x=1) != builder.build_key(2, x=1)
    assert builder.build_key(1, x=1) != builder.build_key(1, x=2)


def test__default_key_builder__unmarked_extras_left_out() -> None:
    def func(a: Annotated[int, CacheWith()], *args: Any, **kwargs: Any) -> None:
        return

    builder = DefaultKeyBuilder(func=func)
    assert builder.build_key(1, [], x=[]) == builder.build_key(1)
    assert builder.build_key(1) != builder.build_key(2)


def test__default_key_builder__marked_return_is_ignored() -> None:
    def func(a: Annotated[int, CacheWith()], b: int) -> Annotated[int, CacheWith()]:
        return a

    def unmarked(a: int) -> Annotated[int, CacheWith()]:
        return a

    builder = DefaultKeyBuilder(func=func)
    assert builder.build_key(1, 1) == builder.build_key(1, 2)
    builder = DefaultKeyBuilder(func=unmarked)
    assert builder.build_key(1) != builder.build_key(2)


def _pass_all(func: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(func)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        return func(*args, **kwargs)

    return wrapper


def _pass_first(func: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(func)
    def wrapper(a: Any, *args: Any, **kwargs: Any) -> Any:
        return func(a, *args, **kwargs)

    return wrapper


def _wrapped_plain(a: int, b: int) -> None:
    return


def _wrapped_first_marked(a: Annotated[int, CacheWith()], b: int) -> None:
    return


def _wrapped_second_marked(a: int, b: Annotated[int, CacheWith()]) -> None:
    return


def _wrapped_args_marked(a: int, args: Annotated[int, CacheWith()]) -> None:
    return


@pytest.mark.parametrize(
    "func",
    [
        _pass_all(_wrapped_plain),
        _pass_all(_wrapped_first_marked),
        _pass_all(_wrapped_second_marked),
        _pass_all(_wrapped_args_marked),
        _pass_first(_wrapped_second_marked),
        _pass_first(_wrapped_args_marked),
    ],
)
def test__default_key_builder__wraps__hidden_marks_are_ignored(func: Callable[..., Any]) -> None:
    """A mark on a parameter that the wrapper does not have cannot be applied, so every argument counts."""
    builder = DefaultKeyBuilder(func=func)
    keys = {builder.build_key(1, 1), builder.build_key(1, 2), builder.build_key(2, 1)}
    assert len(keys) == 3


def test__default_key_builder__wraps__visible_mark_is_used() -> None:
    builder = DefaultKeyBuilder(func=_pass_first(_wrapped_first_marked))
    assert builder.build_key(1, []) == builder.build_key(1, b=[])
    assert builder.build_key(1, 1) != builder.build_key(2, 1)


class _Service:
    def get(self, a: Annotated[int, CacheWith()], b: int = 0) -> int:
        return a + b


@dataclass
class _Data:
    a: Annotated[int, CacheWith()]
    b: int = 0


@pytest.mark.parametrize("func", [_Service().get, _Data])
def test__default_key_builder__bound_self_is_not_an_argument(func: Callable[..., Any]) -> None:
    builder = DefaultKeyBuilder(func=func)
    assert builder.build_key(1, 2) == builder.build_key(a=1, b=3)
    assert builder.build_key(1, 2) != builder.build_key(2, 2)
