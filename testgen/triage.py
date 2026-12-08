"""Triage: turn validation outcomes into a decision per candidate.

Categories mirror the production workflow, where generated tests run
in CI and every failure is triaged before anything reaches the
codebase:

* ``PASS`` — statically clean and green against the real code: accept.
* ``INVENTED_API`` — the generator hallucinated part of the API:
  auto-reject, with the invented symbols named. This is a generator
  quality signal, never a code problem.
* ``ASSERTION_FAILURE`` — the test runs against the real API but an
  assertion fails: the human triage queue. Either the generated
  assertion is wrong, or the code is — only a person decides which.
* ``ERROR`` — the test itself is broken (bad imports, wrong argument
  shapes, timeouts): reject, and feed back to the generator prompt.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .extract import ApiSurface
from .generate import CandidateTest
from .validate import (
    ASSERTION_FAILURE,
    ERROR,
    INVENTED_API,
    PASS,
    validate_dynamic,
    validate_static,
)


@dataclass
class CandidateVerdict:
    name: str
    verdict: str
    details: list[str] = field(default_factory=list)
    invented_symbols: list[str] = field(default_factory=list)


@dataclass
class TriageReport:
    verdicts: list[CandidateVerdict]

    def counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for verdict in self.verdicts:
            counts[verdict.verdict] = counts.get(verdict.verdict, 0) + 1
        return counts

    def accepted(self) -> list[str]:
        return [v.name for v in self.verdicts if v.verdict == PASS]

    def render(self) -> str:
        counts = self.counts()
        lines = ["# Test-generation triage report", ""]
        lines.append(
            f"Candidates: {len(self.verdicts)} | "
            + " | ".join(f"{k}: {counts.get(k, 0)}" for k in (PASS, INVENTED_API, ASSERTION_FAILURE, ERROR))
        )
        lines.append("")
        for verdict in self.verdicts:
            lines.append(f"## {verdict.name} — {verdict.verdict}")
            if verdict.invented_symbols:
                lines.append(
                    f"- Invented symbols: {', '.join(verdict.invented_symbols)}"
                )
            for detail in verdict.details:
                lines.append(f"- {detail}")
            lines.append("")
        return "\n".join(lines)


def triage_candidate(
    candidate: CandidateTest, surface: ApiSurface, module_path: str | Path
) -> CandidateVerdict:
    findings = validate_static(candidate, surface)
    if findings:
        return CandidateVerdict(
            name=candidate.name,
            verdict=INVENTED_API,
            details=[f.detail for f in findings],
            invented_symbols=[f.symbol for f in findings],
        )
    dynamic = validate_dynamic(candidate, module_path)
    return CandidateVerdict(
        name=candidate.name, verdict=dynamic.outcome, details=dynamic.details
    )


def triage_all(
    candidates: list[CandidateTest], surface: ApiSurface, module_path: str | Path
) -> TriageReport:
    return TriageReport(
        [triage_candidate(c, surface, module_path) for c in candidates]
    )
