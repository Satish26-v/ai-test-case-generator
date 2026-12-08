"""Validation: the centerpiece.

A generated test is guilty until proven innocent. Two stages:

1. **Static** — parse the candidate with ``ast`` and resolve every
   call it makes against the API surface extracted from the real code.
   A call to a function, method, or import that is not in the surface
   is an *invented API* — the failure mode that made this step
   necessary. The candidate is rejected with the exact symbol named,
   and it is never executed: running code against APIs that do not
   exist wastes CI and, worse, occasionally "passes" for the wrong
   reason.

2. **Dynamic** — candidates that survive static validation are
   executed against the real module in a subprocess. Outcomes are
   classified per test function: pass, assertion failure (the triage
   queue — either the generated assertion is wrong or the code is),
   or error.

Static analysis is deliberately conservative: it only judges what it
can resolve (direct calls, module-attribute calls, calls on instances
of known classes, imports). Anything it cannot resolve is left for the
dynamic stage rather than guessed at.
"""

from __future__ import annotations

import ast
import builtins
import json
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .extract import ApiSurface
from .generate import CandidateTest

INVENTED_API = "INVENTED_API"
ASSERTION_FAILURE = "ASSERTION_FAILURE"
ERROR = "ERROR"
PASS = "PASS"

_BUILTIN_NAMES = set(dir(builtins))


@dataclass(frozen=True)
class Finding:
    symbol: str
    detail: str


def validate_static(candidate: CandidateTest, surface: ApiSurface) -> list[Finding]:
    """Return invented-API findings; an empty list means statically clean."""
    try:
        tree = ast.parse(candidate.code)
    except SyntaxError as exc:
        return [Finding("<syntax>", f"candidate does not parse: {exc}")]

    module_aliases: set[str] = set()  # names bound to the target module
    imported_names: dict[str, str] = {}  # local name -> original name
    findings: list[Finding] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == surface.module_name:
                    module_aliases.add(alias.asname or alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module == surface.module_name:
                for alias in node.names:
                    local = alias.asname or alias.name
                    imported_names[local] = alias.name
                    if not surface.has_name(alias.name):
                        findings.append(
                            Finding(
                                alias.name,
                                f"imports {alias.name!r} from {surface.module_name}, "
                                "which does not exist in the real module",
                            )
                        )

    # Names the candidate itself defines are legitimate call targets.
    defined = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }

    # Track simple instance bindings: x = SomeClass(...) -> x: SomeClass
    instances: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            func = node.value.func
            class_name = None
            if isinstance(func, ast.Name):
                original = imported_names.get(func.id, func.id)
                if original in surface.classes:
                    class_name = original
            if class_name:
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        instances[target.id] = class_name

    def check_name_call(name: str) -> None:
        original = imported_names.get(name)
        if original is not None:
            # A bad import was already reported at the import site; do not
            # report the same invented symbol again at every call site.
            return
        if name in surface.functions or name in surface.classes:
            return
        if name in defined or name in _BUILTIN_NAMES:
            return
        findings.append(
            Finding(name, f"calls {name!r}, which is not defined in the candidate, "
                          "not a builtin, and not in the real API surface")
        )

    def check_attribute_call(value: ast.expr, attr: str) -> None:
        if isinstance(value, ast.Name):
            if value.id in module_aliases:
                if not surface.has_name(attr):
                    findings.append(
                        Finding(
                            f"{surface.module_name}.{attr}",
                            f"calls {surface.module_name}.{attr}, which does not "
                            "exist in the real module",
                        )
                    )
                return
            class_name = instances.get(value.id)
            if class_name and attr not in surface.classes[class_name].methods:
                findings.append(
                    Finding(
                        f"{class_name}.{attr}",
                        f"calls method {attr!r} on {class_name}, which has no "
                        "such method in the real code",
                    )
                )

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name):
                check_name_call(node.func.id)
            elif isinstance(node.func, ast.Attribute):
                check_attribute_call(node.func.value, node.func.attr)

    # De-duplicate while keeping order.
    seen: set[str] = set()
    unique: list[Finding] = []
    for finding in findings:
        key = f"{finding.symbol}:{finding.detail}"
        if key not in seen:
            seen.add(key)
            unique.append(finding)
    return unique


_RUNNER = '''
import importlib.util, json, sys, traceback

path = sys.argv[1]
spec = importlib.util.spec_from_file_location("candidate_under_test", path)
module = importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(module)
except Exception:
    print(json.dumps({"import_error": traceback.format_exc(limit=3)}))
    sys.exit(0)

results = []
for name in dir(module):
    if not name.startswith("test_"):
        continue
    fn = getattr(module, name)
    if not callable(fn):
        continue
    try:
        fn()
        results.append({"test": name, "outcome": "pass", "detail": ""})
    except AssertionError:
        results.append({"test": name, "outcome": "assertion",
                        "detail": traceback.format_exc(limit=2)})
    except Exception:
        results.append({"test": name, "outcome": "error",
                        "detail": traceback.format_exc(limit=2)})
print(json.dumps({"results": results}))
'''


@dataclass
class DynamicResult:
    outcome: str  # PASS | ASSERTION_FAILURE | ERROR
    details: list[str] = field(default_factory=list)


def validate_dynamic(
    candidate: CandidateTest, module_path: str | Path, timeout: int = 30
) -> DynamicResult:
    """Execute the candidate against the real module in a subprocess."""
    module_path = Path(module_path)
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        candidate_file = tmpdir / f"{candidate.name}.py"
        candidate_file.write_text(candidate.code, encoding="utf-8")
        runner_file = tmpdir / "_runner.py"
        runner_file.write_text(_RUNNER, encoding="utf-8")
        env_path = str(module_path.parent)
        try:
            proc = subprocess.run(
                [sys.executable, str(runner_file), str(candidate_file)],
                capture_output=True,
                text=True,
                timeout=timeout,
                env={"PATH": "/usr/bin:/bin", "PYTHONPATH": env_path},
            )
        except subprocess.TimeoutExpired:
            return DynamicResult(ERROR, [f"timed out after {timeout}s"])
        if proc.returncode != 0 or not proc.stdout.strip():
            return DynamicResult(
                ERROR, [f"runner failed: {proc.stderr.strip()[-500:]}"]
            )
        payload = json.loads(proc.stdout.strip().splitlines()[-1])
        if "import_error" in payload:
            return DynamicResult(ERROR, [f"import failed: {payload['import_error'][-300:]}"])
        results = payload["results"]
        if not results:
            return DynamicResult(ERROR, ["candidate defines no test_* functions"])
        failures = [r for r in results if r["outcome"] == "assertion"]
        errors = [r for r in results if r["outcome"] == "error"]
        if errors:
            return DynamicResult(
                ERROR, [f"{r['test']}: {r['detail'][-300:]}" for r in errors]
            )
        if failures:
            return DynamicResult(
                ASSERTION_FAILURE,
                [f"{r['test']}: {r['detail'][-300:]}" for r in failures],
            )
        return DynamicResult(PASS, [f"{len(results)} test(s) passed"])
