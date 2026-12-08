"""Extract the real API surface of a module from its source.

This is the ground truth the validator checks against. It is built by
parsing the module with ``ast`` — not by asking the model what the API
looks like. If a name is not in this surface, it does not exist, no
matter how plausible the generated test makes it sound.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class FunctionSig:
    name: str
    args: tuple[str, ...]
    is_method: bool = False


@dataclass
class ClassInfo:
    name: str
    methods: dict[str, FunctionSig] = field(default_factory=dict)


@dataclass
class ApiSurface:
    module_name: str
    functions: dict[str, FunctionSig] = field(default_factory=dict)
    classes: dict[str, ClassInfo] = field(default_factory=dict)

    def has_name(self, name: str) -> bool:
        return name in self.functions or name in self.classes

    def summary(self) -> str:
        lines = [f"module {self.module_name}"]
        for name in sorted(self.functions):
            lines.append(f"  def {name}({', '.join(self.functions[name].args)})")
        for cls in self.classes.values():
            lines.append(f"  class {cls.name}")
            for method in cls.methods.values():
                lines.append(f"    def {method.name}({', '.join(method.args)})")
        return "\n".join(lines)


def _args(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[str, ...]:
    return tuple(a.arg for a in node.args.args)


def extract_api(source: str, module_name: str = "<module>") -> ApiSurface:
    tree = ast.parse(source)
    surface = ApiSurface(module_name=module_name)
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_"):
                surface.functions[node.name] = FunctionSig(node.name, _args(node))
        elif isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            info = ClassInfo(name=node.name)
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if not item.name.startswith("_") or item.name == "__init__":
                        info.methods[item.name] = FunctionSig(
                            item.name, _args(item), is_method=True
                        )
            surface.classes[node.name] = info
    return surface


def extract_api_from_path(path: str | Path) -> ApiSurface:
    path = Path(path)
    return extract_api(path.read_text(encoding="utf-8"), module_name=path.stem)
