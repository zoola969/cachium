from __future__ import annotations

import inspect
from typing import TYPE_CHECKING, Any, NamedTuple, TypeVar, final, get_args, get_type_hints

from typing_extensions import ParamSpec

from cachium._errors import NoKwargsError

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence

P = ParamSpec("P")
T = TypeVar("T")


@final
class NotSet: ...


NOT_SET = NotSet()


class ArgInfo(NamedTuple):
    position: int
    name: str
    cached: bool
    """Whether the argument goes into the key. True for every argument if nothing is marked with `CacheWith`."""
    default: Any | NotSet
    positional_only: bool


class FuncArgsInfo(NamedTuple):
    by_name: Mapping[str, ArgInfo]
    by_position: Sequence[str]
    args_name: str | None
    kwargs_name: str | None
    args_cached: bool
    kwargs_cached: bool


class CacheWith:
    """Class to mark an argument as cacheable."""


def get_arg_default_value(argspec: inspect.FullArgSpec, arg_position: int) -> Any | NotSet:  # noqa: ANN401
    """Return the default value for an argument at a given position."""
    if argspec.defaults is None:
        return NOT_SET
    # the argument is keyword-only
    if arg_position >= len(argspec.args):
        return NOT_SET
    offset = len(argspec.args) - len(argspec.defaults)
    if arg_position < offset:
        return NOT_SET
    return argspec.defaults[arg_position - offset]


def get_kwarg_default_value(argspec: inspect.FullArgSpec, kwarg_name: str) -> Any | NotSet:  # noqa: ANN401
    """Return the default value for a keyword-only argument."""
    if kwarg_name not in argspec.kwonlyargs:
        raise NoKwargsError
    if not argspec.kwonlydefaults:
        return NOT_SET
    return argspec.kwonlydefaults.get(kwarg_name, NOT_SET)


def build_cache_key_template(sorted_arg_names: Iterable[str], *, delimiter: str = "\t") -> str:
    return delimiter.join(f"{arg_name}={{{arg_name}}}" for arg_name in sorted_arg_names)


def cached(type_alias: Any) -> bool:  # noqa: ANN401
    if type_alias is None:
        return False
    return any(isinstance(type_arg, CacheWith) or type_arg is CacheWith for type_arg in get_args(type_alias))


def collect_args_info(f: Callable[P, T]) -> FuncArgsInfo:
    argspec = inspect.getfullargspec(f)
    # Unlike `getfullargspec`, `signature` tells positional-only parameters apart and leaves out a bound `self`.
    parameters = inspect.signature(f, follow_wrapped=False).parameters
    argspec = argspec._replace(args=[arg for arg in argspec.args if arg in parameters])

    hints = get_type_hints(f, include_extras=True)
    hints.pop("return", None)
    marked = {name for name, hint in hints.items() if cached(hint)}
    known = {*argspec.args, *argspec.kwonlyargs}
    # `functools.wraps` copies the annotations of the inner function. There, a mark named `args` can belong to a
    # regular parameter of the inner function and not to `*args` of the wrapper.
    if not hasattr(f, "__wrapped__"):
        known |= {argspec.varargs or "", argspec.varkw or ""}
    if not marked <= known:
        # A marked argument is hidden in `*args` or `**kwargs`, so it cannot be told apart. Use all arguments.
        marked = set()

    by_name = {}
    by_position: list[str] = []
    for j, arg in enumerate(argspec.args):
        by_name[arg] = ArgInfo(
            position=j,
            name=arg,
            default=get_arg_default_value(argspec, j),
            cached=not marked or arg in marked,
            positional_only=parameters[arg].kind is inspect.Parameter.POSITIONAL_ONLY,
        )
        by_position.append(arg)

    for j, arg in enumerate(argspec.kwonlyargs, start=len(argspec.args)):
        by_name[arg] = ArgInfo(
            position=j,
            name=arg,
            default=get_kwarg_default_value(argspec, arg),
            cached=not marked or arg in marked,
            positional_only=False,
        )
    return FuncArgsInfo(
        by_name=by_name,
        by_position=by_position,
        args_name=argspec.varargs,
        kwargs_name=argspec.varkw,
        args_cached=not marked or argspec.varargs in marked,
        kwargs_cached=not marked or argspec.varkw in marked,
    )


def get_call_args(
    info: FuncArgsInfo,
    args: Sequence[Any],
    kwargs: Mapping[str, Any],
) -> tuple[Mapping[str, Any], Mapping[str, Any]] | None:
    """Return the values of the named parameters, and the extra arguments that go into the key.

    Return `None` if the function cannot be called like this.
    """
    call_args = dict(zip(info.by_position, args, strict=False))
    extra_args = args[len(info.by_position) :]
    extra_kwargs = {}
    for name, value in kwargs.items():
        param = info.by_name.get(name)
        # With `def f(a, /, **kwargs)`, `f(1, a=2)` is a valid call: 2 goes to `kwargs`.
        if param is None or param.positional_only:
            extra_kwargs[name] = value
        elif name in call_args:
            return None
        else:
            call_args[name] = value
    if (extra_args and info.args_name is None) or (extra_kwargs and info.kwargs_name is None):
        return None

    for name, param in info.by_name.items():
        if name not in call_args:
            if param.default is NOT_SET:
                return None
            call_args[name] = param.default
    return call_args, _name_extras(info, extra_args, extra_kwargs)


def _name_extras(info: FuncArgsInfo, args: Sequence[Any], kwargs: Mapping[str, Any]) -> Mapping[str, Any]:
    """Name the extra arguments so that they differ from each other and from parameters, which cannot contain `*`."""
    extras = {}
    if args and info.args_cached:
        extras.update({f"*{info.args_name}[{i}]": value for i, value in enumerate(args)})
    if kwargs and info.kwargs_cached:
        # The order stays as in the call, because the function can see it.
        # `+` and not an f-string, because a subclass of `str`, such as an enum, can format itself as another text.
        extras.update({"**" + name: value for name, value in kwargs.items()})
    return extras


def get_call_error(f: Callable[..., Any], args: Sequence[Any], kwargs: Mapping[str, Any]) -> TypeError:
    """Return the error for a call that does not fit the signature."""
    reason = "got arguments that do not fit its signature"
    try:
        inspect.signature(f, follow_wrapped=False).bind(*args, **kwargs)
    except TypeError as e:
        reason = str(e)
    return TypeError(f"{f.__qualname__}() {reason}")
