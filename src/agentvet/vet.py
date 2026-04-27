"""vet() and validate() -- the core wrappers."""

from __future__ import annotations

import asyncio
import inspect
from dataclasses import dataclass
from typing import Any, Callable, Optional, Union

from .errors import ToolArgError


@dataclass
class ValidationResult:
    """Return value from :func:`validate`.

    ``ok`` is the boolean outcome. On success, ``value`` carries the
    (possibly coerced) value. On failure, ``error`` carries a
    :class:`ToolArgError`.
    """

    ok: bool
    value: Any = None
    error: Optional[ToolArgError] = None


Validator = Callable[[Any], dict]
OnError = Callable[[ToolArgError, Any], Any]


def vet(
    *,
    name: str,
    schema: Validator,
    fn: Callable[[Any], Any],
    on_error: Optional[OnError] = None,
) -> Callable[[Any], Any]:
    """Wrap a tool function with arg validation.

    The returned callable validates ``args`` against ``schema`` BEFORE calling
    ``fn``. If validation fails, raises :class:`ToolArgError` (or invokes
    ``on_error`` if provided -- return a non-``None`` value from ``on_error``
    to substitute as the tool's return and suppress the raise).

    Args:
        name: Tool name. Surfaces in :class:`ToolArgError`.
        schema: Validator returning ``{"valid": True, "value": ...}`` or
            ``{"valid": False, "error": "..."}``. Use one of the adapters or
            a custom callable matching that signature.
        fn: The underlying tool. Receives validated args (with any coercion
            the validator did).
        on_error: Optional callback. Called with ``(error, args)``. Return
            a non-``None`` value to substitute; return ``None`` to let the
            raise proceed.

    Both sync and async ``fn`` are supported. The wrapper preserves the
    sync/async nature: sync ``fn`` -> sync wrapper; async ``fn`` -> async
    wrapper (you must ``await`` it).
    """
    if not isinstance(name, str) or not name:
        raise TypeError("vet: name must be a non-empty string")
    if not callable(schema):
        raise TypeError(
            "vet: schema must be a validator callable. "
            "Use one of adapters.shape(...), adapters.pydantic(...), "
            "adapters.fn(...), or pass your own."
        )
    if not callable(fn):
        raise TypeError("vet: fn must be callable")
    if on_error is not None and not callable(on_error):
        raise TypeError("vet: on_error must be callable (or None)")

    is_coroutine = asyncio.iscoroutinefunction(fn)

    def _check(args):
        result = schema(args)
        if not isinstance(result, dict):
            raise TypeError(
                "vet: validator for tool '" + name + "' returned a non-dict. "
                "Validators must return {'valid': True, 'value': ...} or "
                "{'valid': False, 'error': str}."
            )
        if result.get("valid") is True:
            value = result.get("value", args)
            return value, None
        err_msg = result.get("error")
        if not isinstance(err_msg, str):
            err_msg = "validation failed (no error message)"
        return None, ToolArgError(name, err_msg, args)

    if is_coroutine:

        async def async_wrapper(args):
            value, err = _check(args)
            if err is None:
                return await fn(value)
            if on_error is not None:
                handled = on_error(err, args)
                if handled is not None:
                    return handled
            raise err

        async_wrapper.__name__ = name + "_vetted"
        return async_wrapper

    def sync_wrapper(args):
        value, err = _check(args)
        if err is None:
            return fn(value)
        if on_error is not None:
            handled = on_error(err, args)
            if handled is not None:
                return handled
        raise err

    sync_wrapper.__name__ = name + "_vetted"
    return sync_wrapper


def validate(name: str, schema: Validator, args: Any) -> ValidationResult:
    """One-shot validation without wrapping a tool.

    Returns a :class:`ValidationResult`. Useful for inline checks or when
    you want to inspect the error before deciding what to do.
    """
    if not isinstance(name, str) or not name:
        raise TypeError("validate: name must be a non-empty string")
    if not callable(schema):
        raise TypeError("validate: schema must be a validator callable")
    result = schema(args)
    if not isinstance(result, dict):
        raise TypeError(
            "validate: validator for '" + name + "' returned a non-dict -- "
            "must return {'valid': bool, 'value': ... | 'error': str}"
        )
    if result.get("valid") is True:
        value = result.get("value", args)
        return ValidationResult(ok=True, value=value)
    err_msg = result.get("error")
    if not isinstance(err_msg, str):
        err_msg = "validation failed (no error message)"
    return ValidationResult(ok=False, error=ToolArgError(name, err_msg, args))
