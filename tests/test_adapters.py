"""Tests for ``agentvet.adapters``."""

from __future__ import annotations

import pytest

from agentvet import adapters


# --- shape ----------------------------------------------------------------


def test_shape_passes_when_all_required_present():
    v = adapters.shape({"name": "str", "age": "int"})
    r = v({"name": "Alice", "age": 30})
    assert r["valid"] is True
    assert r["value"] == {"name": "Alice", "age": 30}


def test_shape_fails_with_missing_required_field():
    v = adapters.shape({"name": "str", "age": "int"})
    r = v({"name": "Alice"})
    assert r["valid"] is False
    assert "missing required field 'age'" in r["error"]


def test_shape_optional_field_skips_when_absent():
    v = adapters.shape({"name": "str", "email": "str?"})
    r = v({"name": "Bob"})
    assert r["valid"] is True


def test_shape_wrong_type_reports_actual_type():
    v = adapters.shape({"age": "int"})
    r = v({"age": "thirty"})
    assert r["valid"] is False
    assert "should be int, got str" in r["error"]


def test_shape_accepts_js_synonyms():
    # JS sibling uses 'string'/'number'/'array'/'object'; we accept them too.
    v = adapters.shape({"a": "string", "b": "number", "c": "array", "d": "object"})
    r = v({"a": "x", "b": 1, "c": [], "d": {}})
    assert r["valid"] is True


def test_shape_rejects_non_object_args():
    v = adapters.shape({"a": "str"})
    r = v("not an object")
    assert r["valid"] is False
    assert "expected an object" in r["error"]


def test_shape_rejects_bool_when_int_required():
    v = adapters.shape({"x": "int"})
    r = v({"x": True})
    assert r["valid"] is False


def test_shape_rejects_int_when_bool_required():
    v = adapters.shape({"x": "bool"})
    r = v({"x": 1})
    assert r["valid"] is False


def test_shape_invalid_spec_raises():
    with pytest.raises(TypeError):
        adapters.shape("not a dict")  # type: ignore[arg-type]


def test_shape_non_string_type_spec_raises():
    with pytest.raises(TypeError):
        adapters.shape({"age": int})  # type: ignore[dict-item]


# --- fn -------------------------------------------------------------------


def test_fn_predicate_passes():
    v = adapters.fn(lambda a: a > 5, "must be > 5")
    assert v(10) == {"valid": True, "value": 10}


def test_fn_predicate_fails_with_static_message():
    v = adapters.fn(lambda a: a > 5, "must be > 5")
    r = v(3)
    assert r == {"valid": False, "error": "must be > 5"}


def test_fn_predicate_fails_with_dynamic_message():
    v = adapters.fn(lambda a: a > 5, lambda a: "got " + str(a))
    assert v(3) == {"valid": False, "error": "got 3"}


def test_fn_invalid_predicate_raises():
    with pytest.raises(TypeError):
        adapters.fn("nope")  # type: ignore[arg-type]


# --- pydantic (only runs if pydantic is installed) ------------------------


def test_pydantic_adapter_round_trip():
    pyd = pytest.importorskip("pydantic")

    class Person(pyd.BaseModel):
        name: str
        age: int

    v = adapters.pydantic(Person)
    r = v({"name": "Alice", "age": 30})
    assert r["valid"] is True
    assert r["value"] == {"name": "Alice", "age": 30}


def test_pydantic_adapter_reports_validation_errors():
    pyd = pytest.importorskip("pydantic")

    class Person(pyd.BaseModel):
        name: str
        age: int

    v = adapters.pydantic(Person)
    r = v({"name": "Alice", "age": "not-a-number"})
    assert r["valid"] is False
    assert "age" in r["error"]


def test_pydantic_adapter_rejects_non_pydantic_class():
    class Plain:
        pass

    with pytest.raises(TypeError):
        adapters.pydantic(Plain)


# --- zod (safeParse-style shim) -------------------------------------------


class _FakeIssue:
    def __init__(self, path, message):
        self.path = path
        self.message = message


class _FakeError:
    def __init__(self, issues):
        self.issues = issues


class _FakeResult:
    def __init__(self, success, data=None, error=None):
        self.success = success
        self.data = data
        self.error = error


def test_zod_adapter_success():
    class Schema:
        def safeParse(self, args):
            return _FakeResult(success=True, data=args)

    v = adapters.zod(Schema())
    r = v({"x": 1})
    assert r == {"valid": True, "value": {"x": 1}}


def test_zod_adapter_failure_reports_issues():
    class Schema:
        def safeParse(self, args):
            return _FakeResult(
                success=False,
                error=_FakeError([_FakeIssue(["age"], "Expected number")]),
            )

    v = adapters.zod(Schema())
    r = v({"age": "nope"})
    assert r["valid"] is False
    assert "age: Expected number" in r["error"]


def test_zod_adapter_rejects_non_safeparse():
    with pytest.raises(TypeError):
        adapters.zod(object())
