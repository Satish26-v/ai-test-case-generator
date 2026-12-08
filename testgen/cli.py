"""CLI: generate (or load) candidates, validate, triage, report.

    python -m testgen.cli --module examples/billing.py \
        --candidates examples/candidates --out triage-report.md

Exit code: 0 by default unless a category named by --fail-on occurs.
Production wiring fails the job on ASSERTION_FAILURE and ERROR (the
categories that can indicate real problems) while INVENTED_API counts
are reported as generator-quality metrics:

    python -m testgen.cli ... --fail-on ASSERTION_FAILURE,ERROR
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .extract import extract_api_from_path
from .generate import FixtureGenerator
from .triage import triage_all


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", required=True, help="module under test (.py)")
    parser.add_argument(
        "--candidates", required=True, help="directory of candidate test files"
    )
    parser.add_argument("--out", help="write the markdown triage report here")
    parser.add_argument(
        "--fail-on",
        default="",
        help="comma-separated verdict categories that make the exit code 1",
    )
    args = parser.parse_args(argv)

    module_path = Path(args.module)
    surface = extract_api_from_path(module_path)
    source = module_path.read_text(encoding="utf-8")
    candidates = FixtureGenerator(args.candidates).generate(surface, source)
    if not candidates:
        print(f"no candidates found in {args.candidates}", file=sys.stderr)
        return 2

    report = triage_all(candidates, surface, module_path)
    rendered = report.render()
    if args.out:
        Path(args.out).write_text(rendered, encoding="utf-8")
    print(rendered)

    fail_on = {c.strip() for c in args.fail_on.split(",") if c.strip()}
    counts = report.counts()
    return 1 if any(counts.get(c, 0) for c in fail_on) else 0


if __name__ == "__main__":
    raise SystemExit(main())
