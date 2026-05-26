import ast
from pathlib import Path

files = sorted(Path("src").rglob("*.py")) + sorted(Path("tests").rglob("*.py"))
for f in files:
    ast.parse(f.read_text(encoding="utf-8"), filename=str(f))
print(f"OK: parsed {len(files)} Python files")
