"""Copy the repo's authoritative skill directory to the user-global skills directories.

Run after editing ``skills/computer-use/`` so frameworks that load from
the user-global location pick up the change.

The skill is split into a main ``SKILL.md`` (entry + index) plus topic
reference files (``tool-reference.md``, ``examples.md``, etc.). All markdown
files in the source directory are copied together so the relative links in
``SKILL.md`` keep resolving at the installed location.

Why copy (not symlink): agent frameworks modify files with delete-then-write,
which replaces a symlink with a plain file and breaks the link. A re-runnable
copy is the reliable mechanism.

Targets:
  - ~/.agents/skills/computer-use/   (always — primary deployment target)
  - ~/.claude/skills/computer-use/   (updated only if already installed
    there; not created, so we never auto-enable the skill in Claude Code)
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

_SOURCE_DIR = Path(__file__).resolve().parent.parent / "skills" / "computer-use"


def _targets() -> list[Path]:
    home = Path.home()
    targets = [home / ".agents" / "skills" / "computer-use"]
    # Update an existing Claude Code install, but do not create one — that would
    # silently enable the skill globally in Claude Code without the user opting in.
    claude_skill = home / ".claude" / "skills" / "computer-use" / "SKILL.md"
    if claude_skill.exists():
        targets.append(claude_skill.parent)
    return targets


def main() -> int:
    skill_files = sorted(_SOURCE_DIR.glob("*.md"))
    if not any(f.name == "SKILL.md" for f in skill_files):
        print(f"source SKILL not found: {_SOURCE_DIR / 'SKILL.md'}", file=sys.stderr)
        return 1
    for dest_dir in _targets():
        dest_dir.mkdir(parents=True, exist_ok=True)
        for src in skill_files:
            shutil.copyfile(src, dest_dir / src.name)
        print(f"synced {len(skill_files)} files -> {dest_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
