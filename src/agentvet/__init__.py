"""agentvet -- validate LLM-generated tool args before execution.

Public surface (mirrors the JS sibling):

* ``vet(name, schema, fn, on_error=None)`` -- wrap a tool function with arg validation.
* ``validate(name, schema, args)`` -- one-off check; returns ``(ok, value | error)``.
* ``adapters`` -- bridges for shape-spec, predicate, and pydantic validators.
* ``ToolArgError`` -- raised by vetted tools on bad args; carries an
  ``to_llm_feedback()`` helper for next-turn retry messaging.
"""

from .adapters import adapters
from .errors import ToolArgError
from .vet import ValidationResult, validate, vet

__version__ = "0.1.0"
VERSION = __version__

__all__ = [
    "VERSION",
    "ToolArgError",
    "ValidationResult",
    "adapters",
    "validate",
    "vet",
]
