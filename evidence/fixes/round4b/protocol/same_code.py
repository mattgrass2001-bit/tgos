"""Round 4b protocol engineer: the outputs in this folder name service.py 72b306ea5af2f0fd (the private tree). After them only one
number in a docstring (service.py) and in a comment (lab/verifier-start.sh) changed, from "1.5 GiB" to "1.4-1.5 GiB", because the
measured peak of the round-4 code varies between runs (1,408 to 1,518 MiB). This shows that nothing else did: the syntax trees
without docstrings, and the shell script without comment lines, are identical.
usage (tgos-lab): python3 -B same_code.py OLD_TREE NEW_TREE"""
import ast
import difflib
import hashlib
import sys
from pathlib import Path

old, new = Path(sys.argv[1]), Path(sys.argv[2])


def code(path: Path) -> str:
    if path.suffix != ".py":
        return "\n".join(ln for ln in path.read_text().splitlines() if not ln.lstrip().startswith("#"))
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and node.body and isinstance(node.body[0], ast.Expr) \
                and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
            node.body = node.body[1:] or [ast.Pass()]
    return ast.dump(tree)


ok = True
for rel in ("src/tgos/verifier/service.py", "src/tgos/cli.py", "packaging/dashboard/tgos-status.service",
            "packaging/dashboard/README.md", "lab/verifier-start.sh", "tests/test_round4b_protocol.py",
            "tests/test_dashboard_packaging.py"):
    a, b = old / rel, new / rel
    h = [hashlib.sha256(p.read_bytes()).hexdigest()[:16] for p in (a, b)]
    same = h[0] == h[1] or (a.suffix in (".py", ".sh") and code(a) == code(b))
    ok &= same
    print(f"{rel}: {h[0]} -> {h[1]}: {'identical' if h[0] == h[1] else 'same code, other comment text' if same else 'DIFFERENT CODE'}")
    if h[0] != h[1]:
        for ln in difflib.unified_diff(a.read_text().splitlines(), b.read_text().splitlines(), lineterm="", n=0):
            if ln[0] in "+-" and not ln.startswith(("+++", "---")):
                print("    " + ln)
print("RESULT:", "PASS" if ok else "FAIL")
sys.exit(not ok)
