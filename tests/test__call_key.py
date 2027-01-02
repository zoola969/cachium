from __future__ import annotations

from collections import namedtuple
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import IntEnum
from typing import Any

import pytest
from typing_extensions import override

from cachium.key_builders._call_key import CallKey


def _func() -> None:
    return


def _other_func() -> None:
    return


def _key(value: Any) -> CallKey:
    return CallKey(_func, None, {"a": value})


class _Color(IntEnum):
    RED = 1


_Point = namedtuple("_Point", "x")  # noqa: PYI024


class _Int(int):
    """A subclass that is equal to an `int` and has the same `repr`."""


class _OtherInt(int): ...


@dataclass(frozen=True)
class _Frozen:
    x: float


@dataclass
class _Mutable:
    x: float


class _Plain: ...


class _SameId:
    """Equality without a `__repr__`."""

    def __init__(self, id_: int) -> None:
        self.id = id_

    @override
    def __eq__(self, other: object) -> bool:
        return isinstance(other, _SameId) and self.id == other.id

    @override
    def __hash__(self) -> int:
        return hash(self.id)


_UTC = datetime(2024, 1, 1, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (1, 1.0),
        (1, True),
        ((1,), (1.0,)),
        ((1,), (True,)),
        (frozenset({1}), frozenset({1.0})),
        (0.0, -0.0),
        ((0.0,), (-0.0,)),
        (Decimal("1.0"), Decimal("1.00")),
        (_UTC, _UTC.astimezone(timezone(timedelta(hours=4)))),
        (_Color.RED, 1),
        (_Point(1), _Point(1.0)),
        (_Point(1), (1,)),
        (_Frozen(1), _Frozen(1.0)),
        (_Int(1), _OtherInt(1)),
        ((_Int(1),), (1,)),
        (((_Int(1),),), ((1,),)),
        (frozenset({_Int(1)}), frozenset({1})),
        # The item types are the same, so each one has to be tied to its item.
        (frozenset({True, 0}), frozenset({1, False})),
        ((frozenset({True, 0}),), (frozenset({1, False}),)),
    ],
)
def test__call_key__equal_but_different_values(first: Any, second: Any) -> None:
    """Values that Python calls equal, but a function can tell apart, have different keys."""
    assert first == second
    assert _key(first) != _key(second)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (1, 1),
        ("a", "a"),
        (None, None),
        (1.5, 1.5),
        ((1, "a"), (1, "a")),
        (Decimal("1.0"), Decimal("1.0")),
        (_UTC, _UTC + timedelta(0)),
        (_Frozen(1), _Frozen(1)),
        (_SameId(1), _SameId(1)),
        ((_SameId(1),), (_SameId(1),)),
        (frozenset({_SameId(1)}), frozenset({_SameId(1)})),
        (frozenset([0, 8]), frozenset([8, 0])),
        ((), ()),
    ],
)
def test__call_key__same_value(first: Any, second: Any) -> None:
    assert _key(first) == _key(second)
    assert hash(_key(first)) == hash(_key(second))


def test__call_key__different_plain_objects() -> None:
    plain = _Plain()
    assert _key(plain) == _key(plain)
    assert _key(plain) != _key(_Plain())


def test__call_key__function_and_prefix() -> None:
    key = CallKey(_func, "v1", {"a": 1})
    assert key == CallKey(_func, "v1", {"a": 1})
    assert key != CallKey(_func, "v2", {"a": 1})
    assert key != CallKey(_other_func, "v1", {"a": 1})


def test__call_key__hash_depends_on_the_name() -> None:
    """Otherwise calls that differ only in the names of extra keywords would all have the same hash."""
    first, second = CallKey(_func, None, {"**x": 1}), CallKey(_func, None, {"**y": 1})
    assert first != second
    assert hash(first) != hash(second)


def test__call_key__is_not_equal_to_other_types() -> None:
    assert _key(1) != (_func, None, "a", int, 1)


def test__call_key__hash_does_not_change() -> None:
    """A changed argument must not make the key unfindable."""
    value = _SameId(1)
    key = _key(value)
    storage = {key: "result"}
    value.id = 2
    assert storage[key] == "result"


@pytest.mark.parametrize(
    ("value", "type_name", "cause"),
    [
        ([1], "list", "unhashable type: 'list'"),
        ({"a": 1}, "dict", "unhashable type: 'dict'"),
        ({1}, "set", "unhashable type: 'set'"),
        ((1, [2]), "tuple", "unhashable type: 'list'"),
        (_Mutable(1), "_Mutable", "unhashable type: '_Mutable'"),
    ],
)
def test__call_key__unhashable(value: Any, type_name: str, cause: str) -> None:
    with pytest.raises(TypeError) as excinfo:
        CallKey(_func, None, {"a": 1, "b": value})

    message = str(excinfo.value)
    assert f"'_func': argument 'b' of type '{type_name}' is not hashable ({cause})" in message
    assert "a list to a tuple, a set to a frozenset" in message
    assert "frozen=True" in message
    assert "If the result does not depend on it" in message
    assert "CacheWith" in message
    assert isinstance(excinfo.value.__cause__, TypeError)


def test__call_key__error_in_hash_is_not_replaced() -> None:
    class Broken:
        @override
        def __hash__(self) -> int:
            msg = "broken hash"
            raise ValueError(msg)

    with pytest.raises(ValueError, match="broken hash"):
        _key(Broken())


def test__call_key__is_not_a_string() -> None:
    key = CallKey(_func, "v1", {"a": 1})
    assert repr(key) == f"<CallKey prefix='v1' func={_func!r} args={{'a': 1}}>"
    with pytest.raises(TypeError, match=r"`key_serializer` in the storage.*to DefaultKeyBuilder"):
        str(key)
    with pytest.raises(TypeError, match="key_serializer"):
        f"{key}"
