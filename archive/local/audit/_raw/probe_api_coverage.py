"""Poor-man's coverage: which public methods of big modules are exercised by ANY test's AST body."""
import ast, sys, itertools
from pathlib import Path
root = Path(sys.argv[1]).resolve()
tests_src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((root / "tests").glob("*.py")))
# collect attribute names and string literals used in tests
test_attrs, test_strings = set(), set()
for p in sorted((root / "tests").glob("*.py")):
    tree = ast.parse(p.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            test_attrs.add(node.attr)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            test_strings.add(node.value)
for name in ["baias_core", "quality_and_privacy", "departments_dev_it", "departments_fin_acc", "company_ceo_and_api", "webapp", "orchestrator", "cli"]:
    tree = ast.parse((root / "src/ai_dev_company" / f"{name}.py").read_text(encoding="utf-8"))
    classes, funcs = {}, []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            classes[node.name] = [n.name for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("_")]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
            funcs.append(node.name)
    total = hit = 0
    missed = []
    for cls, methods in classes.items():
        for m in methods:
            total += 1
            if m in test_attrs or f"{m}" in test_strings or f"{cls}.{m}" in test_strings:
                hit += 1
            else:
                missed.append(f"{cls}.{m}")
    for f in funcs:
        total += 1
        if f in test_attrs or f in test_strings:
            hit += 1
        else:
            missed.append(f)
    pct = (100.0 * hit / total) if total else 0.0
    print(f"\n== {name}: public callables={total} referenced_by_tests={hit} ({pct:.0f}%)")
    print("   unreferenced:", ", ".join(missed[:40]) + (" ..." if len(missed) > 40 else ""))
