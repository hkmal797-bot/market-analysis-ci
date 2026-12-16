#!/usr/bin/env python3
"""Apply the public-runner-only V623 datetime scope fix to an immutable source checkout.

This is a temporary CI overlay. It never writes to the private repository.
The identical source change must be committed to the private source after this
overlay proves the fix on both CI operating systems.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

EXPECTED_IMPORTS = 17
TARGET = Path(sys.argv[1]) if len(sys.argv) == 2 else Path("private-source/tools/local_server.py")

def main() -> int:
    source = TARGET.read_text(encoding="utf-8")
    lines = source.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if line.startswith("        def do_POST(")), None)
    if start is None:
        raise SystemExit("V623_PATCH_REFUSED: do_POST handler not found")
    end = next(
        (i for i in range(start + 1, len(lines))
         if lines[i].startswith("        def do_PUT(")),
        None,
    )
    if end is None:
        raise SystemExit("V623_PATCH_REFUSED: do_GET boundary not found")

    remove = [
        i for i in range(start + 1, end)
        if lines[i].strip() == "from datetime import datetime, timezone"
        and len(lines[i]) - len(lines[i].lstrip()) > 8
    ]
    if len(remove) == 0:
        tree = ast.parse(source, filename=str(TARGET))
        handler = next(
            node for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "do_POST"
        )
        local_datetime_imports = [
            node.lineno for node in ast.walk(handler)
            if isinstance(node, ast.ImportFrom) and node.module == "datetime"
            and any(alias.name == "datetime" for alias in node.names)
        ]
        module_datetime_imports = [
            node for node in tree.body
            if isinstance(node, ast.ImportFrom) and node.module == "datetime"
            and any(alias.name == "datetime" for alias in node.names)
        ]
        if not local_datetime_imports and module_datetime_imports:
            compile(source, str(TARGET), "exec")
            print("V623_DATETIME_SCOPE_ALREADY_SATISFIED=0")
            print("V623_DATETIME_SCOPE_CONTRACT=PASS")
            return 0

    if len(remove) != EXPECTED_IMPORTS:
        raise SystemExit(
            f"V623_PATCH_REFUSED: expected {EXPECTED_IMPORTS} handler-local datetime imports, found {len(remove)}"
        )
    for i in reversed(remove):
        del lines[i]

    updated = "".join(lines)
    tree = ast.parse(updated, filename=str(TARGET))
    handler = next(
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "do_POST"
    )
    local_datetime_imports = [
        node.lineno for node in ast.walk(handler)
        if isinstance(node, ast.ImportFrom) and node.module == "datetime"
        and any(alias.name == "datetime" for alias in node.names)
    ]
    if local_datetime_imports:
        raise SystemExit(f"V623_PATCH_REFUSED: datetime remains locally bound at {local_datetime_imports}")
    if not any(
        isinstance(node, ast.ImportFrom) and node.module == "datetime"
        and any(alias.name == "datetime" for alias in node.names)
        for node in tree.body
    ):
        raise SystemExit("V623_PATCH_REFUSED: module-level datetime import missing")

    TARGET.write_text(updated, encoding="utf-8", newline="")
    compile(updated, str(TARGET), "exec")
    print(f"V623_DATETIME_SCOPE_OVERLAY_APPLIED={len(remove)}")
    print("V623_DATETIME_SCOPE_CONTRACT=PASS")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
