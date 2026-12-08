"""Candidate test generation.

Production path: ``ClaudeGenerator`` sends the code under change (the
diff, or the module) plus the existing test suite to Claude and parses
the returned tests into candidates. That is how the production tool
works — and its output is exactly why the validator exists: the model
sometimes invents methods that sound right and do not exist.

Offline path: ``FixtureGenerator`` loads candidate tests from files on
disk, standing in for model output so the validation pipeline can be
run and tested anywhere. The fixtures under ``examples/candidates/``
include a candidate with invented APIs — the production failure mode,
reproduced.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .extract import ApiSurface

_CODE_BLOCK_RE = re.compile(r"```(?:python)?\n(.*?)```", re.DOTALL)


@dataclass(frozen=True)
class CandidateTest:
    name: str  # file stem or generated id
    code: str
    target: str = ""  # symbol the candidate claims to test


class Generator(Protocol):
    def generate(self, surface: ApiSurface, source: str) -> list[CandidateTest]: ...


class FixtureGenerator:
    """Loads candidate tests from a directory of .py files."""

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)

    def generate(self, surface: ApiSurface, source: str) -> list[CandidateTest]:
        candidates = []
        for file in sorted(self.directory.glob("*.py")):
            candidates.append(
                CandidateTest(name=file.stem, code=file.read_text(encoding="utf-8"))
            )
        return candidates


class ClaudeGenerator:  # pragma: no cover - needs API key at runtime
    """Production generator: Claude via the Anthropic API."""

    PROMPT = """You write unit tests for Python code.

Module API surface (extracted from the real code — use ONLY these names):
{surface}

Module source:
```python
{source}
```

Write pytest-style tests (plain `test_*` functions with asserts) that
exercise the API above. Rules:
- Call only functions, classes, and methods that appear in the API surface.
- Assert behaviour the source actually implements.
- Return the tests in a single python code block.
"""

    def __init__(self, model: str = "claude-sonnet-4-5") -> None:
        try:
            import anthropic  # noqa: F401
        except ImportError as exc:
            raise RuntimeError(
                "ClaudeGenerator needs the 'anthropic' package: pip install anthropic"
            ) from exc
        import os

        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        self._client = anthropic.Anthropic()
        self.model = model

    def generate(self, surface: ApiSurface, source: str) -> list[CandidateTest]:
        prompt = self.PROMPT.format(surface=surface.summary(), source=source)
        resp = self._client.messages.create(
            model=self.model,
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(block.text for block in resp.content if block.type == "text")
        blocks = _CODE_BLOCK_RE.findall(text)
        return [
            CandidateTest(name=f"generated-{i + 1}", code=block)
            for i, block in enumerate(blocks)
        ]
