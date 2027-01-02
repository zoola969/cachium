from collections.abc import Callable
from typing import Annotated, Any

import pytest

from cachium import CacheWith
from cachium._helpers import NOT_SET, ArgInfo, FuncArgsInfo, cached, collect_args_info, get_call_args
from tests.functions import TestFunctions


@pytest.mark.parametrize(
    ("type_alias", "expected"),
    [
        (None, False),
        (int, False),
        (Annotated[int, CacheWith()], True),
        (Annotated[int, Exception(), CacheWith()], True),
        (Annotated[int, CacheWith], True),
        (Annotated[int, Exception(), CacheWith], True),
    ],
)
def test__cached(type_alias: Any, expected: bool) -> None:
    assert cached(type_alias) == expected


def _func(
    a: Annotated[int, CacheWith()],
    /,
    b: int = 0,
    *args: Any,
    c: int,
    d: Annotated[int, CacheWith] = -1,
    **kwargs: Any,
) -> None:
    return


@pytest.mark.parametrize(
    ("func", "args_info"),
    [
        (
            lambda: None,
            FuncArgsInfo(
                by_name={},
                by_position=[],
                args_name=None,
                kwargs_name=None,
                args_cached=True,
                kwargs_cached=True,
            ),
        ),
        (
            lambda *args_, **kwargs_: None,
            FuncArgsInfo(
                by_name={},
                by_position=[],
                args_name="args_",
                kwargs_name="kwargs_",
                args_cached=True,
                kwargs_cached=True,
            ),
        ),
        (
            lambda a, /, b="b", *args, c, d="d", **kwargs: None,
            FuncArgsInfo(
                by_name={
                    "a": ArgInfo(position=0, name="a", default=NOT_SET, cached=True, positional_only=True),
                    "b": ArgInfo(position=1, name="b", default="b", cached=True, positional_only=False),
                    "c": ArgInfo(position=2, name="c", default=NOT_SET, cached=True, positional_only=False),
                    "d": ArgInfo(position=3, name="d", default="d", cached=True, positional_only=False),
                },
                by_position=["a", "b"],
                args_name="args",
                kwargs_name="kwargs",
                args_cached=True,
                kwargs_cached=True,
            ),
        ),
        (
            _func,
            FuncArgsInfo(
                by_name={
                    "a": ArgInfo(position=0, name="a", default=NOT_SET, cached=True, positional_only=True),
                    "b": ArgInfo(position=1, name="b", default=0, cached=False, positional_only=False),
                    "c": ArgInfo(position=2, name="c", default=NOT_SET, cached=False, positional_only=False),
                    "d": ArgInfo(position=3, name="d", default=-1, cached=True, positional_only=False),
                },
                by_position=["a", "b"],
                args_name="args",
                kwargs_name="kwargs",
                args_cached=False,
                kwargs_cached=False,
            ),
        ),
    ],
)
def test__collect_args_info(func: Callable, args_info: FuncArgsInfo) -> None:
    assert collect_args_info(func) == args_info


@pytest.mark.parametrize(
    ("func", "args", "kwargs", "result"),
    [
        (func, args, kwargs, call_args)
        for func, possible_calls in TestFunctions.items()
        for (args, kwargs, call_args) in possible_calls
    ],
)
def test__get_call_args(
    func: Callable[..., Any],
    args: list[Any],
    kwargs: dict[str, Any],
    result: dict[str, Any],
):
    assert get_call_args(collect_args_info(func), args, kwargs) == (result, {})
