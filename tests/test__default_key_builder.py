from __future__ import annotations

import inspect
from typing import TYPE_CHECKING, Annotated, Any

import pytest

from cachium import CacheWith
from cachium.key_builders import DefaultKeyBuilder
from cachium.serializers import ReprSerializer, StrSerializer
from tests.functions import TestFunctions, func1

if TYPE_CHECKING:
    from collections.abc import Callable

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
