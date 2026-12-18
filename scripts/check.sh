#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
export PATH="$HOME/.local/bin:$PATH"

RUN_E2E=0
for arg in "$@"; do
    case "$arg" in
        --e2e) RUN_E2E=1 ;;
        *)
            echo "[!] Unknown option: $arg (supported: --e2e)" >&2
            exit 2
            ;;
    esac
done

echo "[*] Checking required tools..."
for tool in python3 ruff; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "[!] Missing required tool: $tool" >&2
        exit 1
    fi
done

if ! python3 -m pytest --version >/dev/null 2>&1; then
    echo "[!] Missing required Python module: pytest" >&2
    exit 1
fi

echo "[*] Running ruff check..."
ruff check .

echo "[*] Checking Python bytecode compilation..."
python3 -m compileall -q megaparted tests

echo "[*] Checking line limits (<300 lines/code file, <=350 blueprint.md)..."
python3 - << "PYEOF"
from pathlib import Path
import sys

root = Path(".")
failed = False
skip_dirs = {".git", "__pycache__", ".pytest_cache", ".ruff_cache", "venv", ".venv"}

for path in sorted(root.rglob("*")):
    if not path.is_file() or any(p in skip_dirs for p in path.parts):
        continue
    lines = len(path.read_text(encoding="utf-8", errors="replace").splitlines())
    if path.name == "blueprint.md":
        if lines > 350:
            print(f"[!] {path}: {lines} lines (max 350)")
            failed = True
    elif path.suffix in {".py", ".sh"}:
        if lines >= 300:
            print(f"[!] {path}: {lines} lines (must be <300)")
            failed = True

if failed:
    sys.exit(1)
print("[+] Line-limit gate passed.")
PYEOF

echo "[*] Checking R3 UI borderless & format compliance..."
python3 - << "PYEOF"
from pathlib import Path
import re
import sys

root = Path(".")
failed = False
ui_dir = root / "megaparted" / "ui"
forbidden_qss = [
    (re.compile(r"box-shadow\s*:", re.I), "box-shadow forbidden"),
    (re.compile(r"backdrop-filter\s*:", re.I), "backdrop-filter forbidden"),
    (re.compile(r"stroke\s*=", re.I), "wireframe SVG stroke forbidden"),
]
border_prop_re = re.compile(
    r"\b(border(?:-(?:top|right|bottom|left))?|outline)\s*:\s*([^;}\n]+)", re.I
)

if ui_dir.exists():
    for py_file in sorted(ui_dir.rglob("*.py")):
        text = py_file.read_text(encoding="utf-8")
        if "\u2014" in text or "\u2013" in text:
            print(f"[!] {py_file}: em/en-dash forbidden")
            failed = True
        for pattern, msg in forbidden_qss:
            if pattern.search(text):
                print(f"[!] {py_file}: {msg}")
                failed = True
        for m in border_prop_re.finditer(text):
            val = m.group(2).strip().lower()
            if val not in {"none", "0", "0px"}:
                print(f"[!] {py_file}: non-zero {m.group(1)}: {val}")
                failed = True

if failed:
    sys.exit(1)
print("[+] UI R3 compliance gate passed.")
PYEOF

echo "[*] Running portable OPSEC scan..."
python3 - << "PYEOF"
from pathlib import Path
import re
import sys

root = Path(".")
skip_dirs = {".git", "__pycache__", ".pytest_cache", ".ruff_cache", "venv", ".venv"}
patterns = [
    (re.compile(r"/home/[a-zA-Z0-9_.-]+/"), "hardcoded /home/<user>/ path"),
    (re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[0-1]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b"), "Tailscale IP"),
    (re.compile(r"\b192\.168\.\d{1,3}\.\d{1,3}\b"), "LAN IP"),
    (re.compile(r"BEGIN (?:RSA|OPENSSH|EC|DSA) PRIVATE KEY"), "private key"),
]
failed = False

for path in sorted(root.rglob("*")):
    if not path.is_file() or any(p in skip_dirs for p in path.parts):
        continue
    if path.as_posix() == "scripts/check.sh":
        continue
    if path.suffix in {".png", ".jpg", ".webp", ".ico", ".pyc"}:
        continue
    text = path.read_text(encoding="utf-8", errors="replace")
    for pattern, label in patterns:
        if pattern.search(text):
            print(f"[!] OPSEC leak ({label}) in {path}")
            failed = True

if failed:
    sys.exit(1)
print("[+] OPSEC scan passed.")
PYEOF

if [ "$RUN_E2E" -eq 1 ]; then
    echo "[*] Running full pytest suite (including loopback E2E)..."
    python3 -m pytest -v
else
    echo "[*] Running non-loopback pytest suite..."
    python3 -m pytest -v -m "not loopback"
fi

echo "[+] ALL CHECKS PASSED."
