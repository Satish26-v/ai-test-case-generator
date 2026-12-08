"""testgen — AI test-case generation with validation against the real code.

Generation is the easy half. The half that makes generated tests safe
to use is validation: every generated test is checked against the API
surface actually extracted from the codebase, then executed against
it, and the failures are triaged into the categories that matter —
invented APIs, incorrect assertions, and real failures.
"""

__all__ = ["extract", "generate", "validate", "triage"]
__version__ = "1.0.0"
