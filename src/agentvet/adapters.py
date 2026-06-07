"""Validator adapters.

Each adapter turns a third-party validator (or a tiny built-in) into the
shape ``vet()`` expects:

    (args) -> {"valid": True, "value": ...} | {"valid": False, "error": str}

Zero deps for ``shape``/``fn``. ``pydantic`` is an optional extra
(``pip install agentvet-py[pydantic]``).
"""

from __future__ import annotations

from typing import Any, Callable, Mapping, Union


class _Adapters:
    """Namespace object so callers do ``adapters.shape(...)`` etc."""

    @staticmethod
    def shape(spec: Mapping[str, str]) -> Callable[[Any], dict]:
        """Tiny built-in shape checker.

        ``spec`` format::

            {"name": "str", "age": "int", "email": "str?"}

        Required by default. Suffix with ``?`` for optional.

        Supported types: ``str``, ``int``, ``float``, ``bool``, ``list``,
        ``dict``. (JS sibling uses ``string``/``number``/etc; this Python
        version uses Python type names. Both forms are accepted as
        synonyms below.)
        """
        if not isinstance(spec, Mapping):
            raise TypeError("adapters.shape: spec must be a mapping (dict)")
        for key, type_spec in spec.items():
            if not isinstance(type_spec, str):
                raise TypeError(
                    "adapters.shape: type for field '"
                    + str(key)
                    + "' must be a string (e.g. 'str', 'int', 'str?'), got "
                    + type(type_spec).__name__
                )

        def validator(args):
            if not isinstance(args, Mapping):
                return {"valid": False, "error": "expected an object as tool arguments"}
            errors = []
            for key, type_spec in spec.items():
                optional = type_spec.endswith("?")
                base_type = type_spec[:-1] if optional else type_spec
                present = key in args
                if not present:
                    if not optional:
                        errors.append("missing required field '" + key + "'")
                    continue
                if not _matches_type(args[key], base_type):
                    errors.append(
                        "field '"
                        + key
                        + "' should be "
                        + base_type
                        + ", got "
                        + _describe(args[key])
                    )
            if errors:
                return {"valid": False, "error": "; ".join(errors)}
            return {"valid": True, "value": args}

        return validator

    @staticmethod
    def fn(
        predicate: Callable[[Any], bool],
        error_builder: Union[
            str, Callable[[Any], str]
        ] = "arguments did not pass predicate",
    ) -> Callable[[Any], dict]:
        """Predicate adapter for ad-hoc validation.

        Pass a callable returning ``True`` if args are acceptable, plus an
        optional error string or string-builder.
        """
        if not callable(predicate):
            raise TypeError("adapters.fn: predicate must be callable")

        def validator(args):
            if predicate(args):
                return {"valid": True, "value": args}
            err = error_builder(args) if callable(error_builder) else error_builder
            return {"valid": False, "error": err}

        return validator

    @staticmethod
    def pydantic(model_cls) -> Callable[[Any], dict]:
        """Adapter for pydantic v2 ``BaseModel`` subclasses.

        Wraps ``model_cls.model_validate(args)`` and reports field-level
        errors as a single semicolon-separated string. Requires the
        ``pydantic`` optional extra (``pip install agentvet-py[pydantic]``).
        """
        if not hasattr(model_cls, "model_validate"):
            raise TypeError(
                "adapters.pydantic: model_cls must be a pydantic v2 BaseModel "
                "(missing model_validate). Install pydantic >= 2."
            )

        def validator(args):
            try:
                model = model_cls.model_validate(args)
            except Exception as exc:
                # ValidationError carries .errors() in pydantic v2; fall back
                # to str(exc) for anything weirder.
                msgs = []
                if hasattr(exc, "errors"):
                    try:
                        for e in exc.errors():
                            loc = ".".join(str(p) for p in e.get("loc", [])) or "<args>"
                            msgs.append(loc + ": " + e.get("msg", "invalid"))
                    except Exception:
                        msgs = [str(exc)]
                if not msgs:
                    msgs = [str(exc)]
                return {"valid": False, "error": "; ".join(msgs)}
            try:
                value = model.model_dump()
            except Exception:
                value = model
            return {"valid": True, "value": value}

        return validator

    @staticmethod
    def zod(schema) -> Callable[[Any], dict]:
        """Compatibility shim for safeParse-style validators.

        Kept for parity with the JS sibling. Most Python users want
        :meth:`pydantic` instead -- pydantic is the natural Python equivalent.
        """
        if not hasattr(schema, "safeParse") and not hasattr(schema, "safe_parse"):
            raise TypeError(
                "adapters.zod: schema must have a safeParse() (or safe_parse()) method"
            )

        method = getattr(schema, "safeParse", None) or schema.safe_parse

        def validator(args):
            r = method(args)
            success = getattr(r, "success", None)
            if success is None and isinstance(r, dict):
                success = r.get("success")
            if success:
                data = (
                    getattr(r, "data", None)
                    if not isinstance(r, dict)
                    else r.get("data")
                )
                return {"valid": True, "value": data}
            error = (
                getattr(r, "error", None) if not isinstance(r, dict) else r.get("error")
            )
            issues = getattr(error, "issues", None) or getattr(error, "errors", None)
            if not issues and isinstance(error, dict):
                issues = error.get("issues") or error.get("errors")
            if not issues:
                return {"valid": False, "error": str(error)}
            parts = []
            for i in issues:
                path = (
                    i.get("path") if isinstance(i, dict) else getattr(i, "path", None)
                )
                msg = (
                    i.get("message")
                    if isinstance(i, dict)
                    else getattr(i, "message", "invalid")
                )
                loc = ".".join(str(p) for p in (path or [])) or "<args>"
                parts.append(loc + ": " + str(msg))
            return {"valid": False, "error": "; ".join(parts)}

        return validator


# Singleton exposed as ``agentvet.adapters``.
adapters = _Adapters()


# --- helpers --------------------------------------------------------------

_SYNONYMS = {
    "string": str,
    "str": str,
    "number": (int, float),
    "int": int,
    "integer": int,
    "float": float,
    "boolean": bool,
    "bool": bool,
    "array": list,
    "list": list,
    "object": dict,
    "dict": dict,
}


def _matches_type(value, type_name: str) -> bool:
    expected = _SYNONYMS.get(type_name)
    if expected is None:
        return False
    if expected is bool:
        # bool is a subclass of int in Python; handle distinctly.
        return isinstance(value, bool)
    if expected in (int, float):
        if isinstance(value, bool):
            return False  # don't accept True/False where number is asked
        return isinstance(value, expected)
    if expected is dict:
        return isinstance(value, dict)
    return isinstance(value, expected)


def _describe(value) -> str:
    if value is None:
        return "None"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, list):
        return "list"
    return type(value).__name__
