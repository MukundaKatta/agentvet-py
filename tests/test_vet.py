"""Tests for ``agentvet.vet`` and ``agentvet.validate``."""

from __future__ import annotations

import asyncio

import pytest

from agentvet import ToolArgError, adapters, validate, vet


# --- vet() ----------------------------------------------------------------


def test_vet_calls_fn_when_valid():
    schema = adapters.shape({"name": "str"})
    wrapped = vet(name="hello", schema=schema, fn=lambda a: "Hi " + a["name"])
    assert wrapped({"name": "Alice"}) == "Hi Alice"


def test_vet_raises_tool_arg_error_when_invalid():
    schema = adapters.shape({"name": "str"})
    wrapped = vet(name="hello", schema=schema, fn=lambda a: None)
    with pytest.raises(ToolArgError) as exc:
        wrapped({"name": 42})
    err = exc.value
    assert err.tool == "hello"
    assert "should be str" in err.validation_error
    assert err.attempted_args == {"name": 42}


def test_vet_on_error_can_substitute_value():
    schema = adapters.shape({"name": "str"})
    wrapped = vet(
        name="hello",
        schema=schema,
        fn=lambda a: None,
        on_error=lambda err, args: "fallback",
    )
    assert wrapped({"name": 42}) == "fallback"


def test_vet_on_error_returning_none_allows_raise():
    schema = adapters.shape({"name": "str"})
    wrapped = vet(
        name="hello",
        schema=schema,
        fn=lambda a: None,
        on_error=lambda err, args: None,
    )
    with pytest.raises(ToolArgError):
        wrapped({"name": 42})


def test_vet_async_fn_returns_coroutine():
    async def async_fn(args):
        return args["x"] * 2

    wrapped = vet(
        name="x2",
        schema=adapters.shape({"x": "int"}),
        fn=async_fn,
    )
    result = asyncio.run(wrapped({"x": 5}))
    assert result == 10


def test_vet_async_fn_raises_before_call_when_invalid():
    async def async_fn(args):
        return 1

    wrapped = vet(
        name="x2",
        schema=adapters.shape({"x": "int"}),
        fn=async_fn,
    )

    async def runner():
        return await wrapped({"x": "not-an-int"})

    with pytest.raises(ToolArgError):
        asyncio.run(runner())


def test_vet_invalid_name_raises():
    with pytest.raises(TypeError):
        vet(name="", schema=lambda a: {"valid": True}, fn=lambda a: a)


def test_vet_invalid_schema_raises():
    with pytest.raises(TypeError):
        vet(name="x", schema="nope", fn=lambda a: a)  # type: ignore[arg-type]


def test_vet_invalid_fn_raises():
    with pytest.raises(TypeError):
        vet(name="x", schema=lambda a: {"valid": True}, fn="nope")  # type: ignore[arg-type]


def test_vet_validator_returning_non_dict_raises():
    wrapped = vet(name="x", schema=lambda a: "not-a-dict", fn=lambda a: a)
    with pytest.raises(TypeError):
        wrapped({})


# --- validate() -----------------------------------------------------------


def test_validate_returns_ok_true_on_success():
    r = validate("greet", adapters.shape({"name": "str"}), {"name": "Bob"})
    assert r.ok is True
    assert r.value == {"name": "Bob"}
    assert r.error is None


def test_validate_returns_tool_arg_error_on_failure():
    r = validate("greet", adapters.shape({"name": "str"}), {"name": 99})
    assert r.ok is False
    assert isinstance(r.error, ToolArgError)
    assert r.error.tool == "greet"


# --- ToolArgError ---------------------------------------------------------


def test_tool_arg_error_to_llm_feedback_includes_retry_instruction():
    err = ToolArgError("send_email", "missing required field 'to'", {"subject": "hi"})
    msg = err.to_llm_feedback()
    assert "send_email" in msg
    assert "missing required field 'to'" in msg
    assert "Call 'send_email' again" in msg
