# Stop hook: if Python files changed (uncommitted) but no docs did, ask Claude to check the docs once.
import json
import subprocess
import sys

hookInput = json.load(sys.stdin)
# already reminded this turn: let Claude finish
if hookInput.get("stop_hook_active"):
    sys.exit(0)

try:
    status = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True,
                            cwd=hookInput.get("cwd") or None, check=True).stdout
except (OSError, subprocess.CalledProcessError):
    sys.exit(0)

changed = [line[3:].strip().strip('"') for line in status.splitlines()]
codeChanged = [path for path in changed if path.endswith(".py") and not path.startswith(".claude/")]
docsChanged = [path for path in changed if path.startswith("docs/") or path == "CLAUDE.md"]

if codeChanged and not docsChanged:
    print("Code changed (" + ", ".join(codeChanged[:5]) + ") but docs/ and CLAUDE.md did not. "
          "Check whether docs/ARCHITECTURE.md, docs/DATA.md or docs/HOWTO.md need updating "
          "(see 'Keeping the docs current' in CLAUDE.md). If nothing needs changing, say so and stop.",
          file=sys.stderr)
    sys.exit(2)
