# AI Test Case Generator — with validation against the real code

An AI test-case generator that turns code into candidate unit and
regression tests — and, more importantly, **proves the generated tests
are real before anyone trusts them**.

In production this cut test-writing time by **~40%** and was adopted by
the team. It also taught its central lesson early: the model sometimes
**invents APIs** — methods that sound exactly right and do not exist —
along with incorrect assertions. A generator without validation ships
those hallucinations straight into the test suite. So the pipeline is
built around the fix: **run every generated test against the real
codebase, and triage what fails.**

## The pipeline

```
code under change ──► generate ──► validate ──► triage ──► accept / reject
 (diff or module)      (Claude)     static +      PASS
                                    dynamic       INVENTED_API
                                                  ASSERTION_FAILURE
                                                  ERROR
```

1. **Extract** (`testgen/extract.py`) — the real API surface of the
   module, parsed from source with `ast`: functions, classes, methods,
   signatures. This is ground truth, obtained from the code — never
   from the model.
2. **Generate** (`testgen/generate.py`) — production: the code (diff or
   module) plus the existing test suite goes to Claude via the
   Anthropic API; the returned tests become candidates. Offline:
   fixture candidates loaded from disk, including one that reproduces
   the invented-API failure mode.
3. **Validate** (`testgen/validate.py`) — the centerpiece, two stages:
   - *Static:* every call in the candidate is resolved against the
     extracted surface. A call to a function, method, or import that
     isn't in the surface is an **invented API** — rejected with the
     exact symbol named, and never executed.
   - *Dynamic:* surviving candidates are executed against the real
     module in a subprocess, per test function.
4. **Triage** (`testgen/triage.py`) — every candidate gets a verdict:
   - `PASS` — statically clean and green: accept.
   - `INVENTED_API` — generator hallucination: auto-reject; a
     generator-quality signal, never a code problem.
   - `ASSERTION_FAILURE` — runs against the real API but an assertion
     fails: the human triage queue (the assertion is wrong, or the
     code is — a person decides).
   - `ERROR` — the test itself is broken: reject, feed back into the
     generation prompt.

## Results (production)

- **~40% of test-writing time saved**, measured by time tracking.
- Coverage work on the same codebase raised line coverage from
  **45% to 80%**, with the generated-and-validated tests running in
  CI (GitHub Actions) and failures triaged into the categories above.

## Run it

No dependencies for the offline path (Python 3.10+):

```bash
# Validate the fixture candidates against the example module
python -m testgen.cli --module examples/billing.py \
    --candidates examples/candidates --out triage-report.md

# Production-style gating: fail the job on assertion failures / errors
python -m testgen.cli --module examples/billing.py \
    --candidates examples/candidates \
    --fail-on ASSERTION_FAILURE,ERROR

# Tests
python -m pytest tests        # or: python -m unittest discover -s tests
```

The bundled demo produces one verdict of each kind:

| Candidate | Verdict | Why |
|---|---|---|
| `test_billing_valid` | PASS | Real API, correct assertions, 5 tests green |
| `test_billing_invented` | INVENTED_API | Calls `create_invoice` and `BillingAccount.process_payment` — neither exists |
| `test_billing_wrong_assertion` | ASSERTION_FAILURE | Real API, one wrong expected value |

`.github/workflows/testgen.yml` shows the CI wiring: validate in
GitHub Actions, upload the triage report, and (in production, where
candidates come from the generator rather than fixtures) fail the job
on assertion failures and errors.

## Production wiring

- `ClaudeGenerator` (`pip install anthropic`, `ANTHROPIC_API_KEY`) —
  the prompt includes the extracted API surface and instructs the model
  to use only those names. Validation still runs on everything it
  returns: the prompt reduces inventions, the validator eliminates
  them.
- Inputs in production are code diffs plus the existing test suite, so
  generated tests land where the change is, in the suite's own style.

## Layout

```
testgen/    extract (API surface), generate, validate, triage, cli
examples/   billing.py — a real module under test;
            candidates/ — fixture candidates: valid, invented-API,
            wrong-assertion
tests/      extraction, static validation, and end-to-end triage tests
.github/    sample GitHub Actions workflow
```
