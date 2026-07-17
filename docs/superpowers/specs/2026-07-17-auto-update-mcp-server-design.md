# Auto-Update MCP Server Wrapper Design

Date: 2026-07-17
Topic: Git-based auto-update wrapper for the `computer-use` MCP server

## Problem

The `computer-use` MCP server is installed from a local git checkout. When the upstream GitHub repository is updated, the local checkout can be refreshed with `git pull`, but the MCP client (e.g., OpenCode) keeps the old server process running until it is respawned. This leads to stale tool versions and requires manual coordination between code updates and client restarts.

`chrome-devtools-mcp` solves this by relying on `npx -y chrome-devtools-mcp@latest`, which always resolves the latest published package on startup. We want a similar always-latest behavior for this project, while keeping the existing manual update path intact.

## Goal

Provide an optional, git-based auto-update wrapper that:

1. Checks the upstream repository for new commits on every server start.
2. Pulls, reinstalls, and re-syncs the global SKILL only when updates exist.
3. Falls back to the currently installed version if any update step fails (network, dirty git tree, pip error, etc.).
4. Coexists with the existing manual `python -m computer_use.mcp_server` entry point.
5. Is documented in `AGENTS.md` so future agents can update the server without repeatedly asking the user.

## Approach

Add a new module `computer_use/mcp_server_auto.py` that acts as a drop-in replacement for `computer_use.mcp_server`. The MCP client starts the wrapper instead of the server directly. The wrapper determines the repository root from its own module path, performs the update dance in that directory, and then imports and runs the real server entry point.

## Components

- `computer_use/mcp_server_auto.py` — new wrapper module.
  - `_repo_root()` — derives the checkout root from `__file__` so the wrapper works regardless of the MCP client's working directory.
  - `_commits_behind()` — checks whether `HEAD..@{u}` contains any commits (strictly-behind test).
  - `_should_update()` — runs `git fetch` and returns `True` only when upstream has commits local does not.
  - `_update_repo()` — runs `git pull --ff-only`, `pip install -e . --upgrade`, and `scripts/sync_global_skill.py`.
  - `_start_server()` — delegates to `computer_use.mcp_server.main()`.
  - `main()` — orchestrates check → update → start server, with failure fallback.

## Flow

```text
MCP client spawns: python -m computer_use.mcp_server_auto
  |
  v
Derive repo root from __file__
  |
  v
Is the repo root a git repo?
  |
  +-- No  --> start server with warning
  |
  v
git fetch --quiet (with timeout)
  |
  v
Does HEAD..@{u} contain any commits?
  |
  +-- No  --> start server
  |
  v
Try update:
  - git pull --ff-only
  - pip install -e . --upgrade
  - python scripts/sync_global_skill.py
  |
  v
Update succeeded?
  |
  +-- No  --> log warning, start server anyway
  |
  v
Start computer_use.mcp_server
```

## Error Handling

Any update failure must not prevent the server from starting. The wrapper logs the failure to `stderr` and proceeds with the existing installed version.

| Failure | Behavior |
|---|---|
| Not a git repo | Warn, start server |
| Network down / `git fetch` fails | Warn, start server |
| Dirty working tree / `pull --ff-only` fails | Warn, start server |
| `pip install -e .` fails | Warn, start server |
| `sync_global_skill.py` fails | Warn, start server (SKILL out of sync is non-fatal) |

## Configuration

Manual mode (unchanged):

```json
"command": [
  "D:\\project\\computer-use-mcp\\.venv\\Scripts\\python.exe",
  "-m", "computer_use.mcp_server"
]
```

Auto-update mode (new):

```json
"command": [
  "D:\\project\\computer-use-mcp\\.venv\\Scripts\\python.exe",
  "-m", "computer_use.mcp_server_auto"
]
```

## Documentation Updates

- `AGENTS.md`: add a new "更新 MCP 服务器" section that describes both manual and auto-update modes, including the exact OpenCode command arrays.
- `INSTALL.md`: mention the auto-update option next to Step 7 (manual update).
- `CHANGELOG.md`: record the new feature.

## Testing

- `pytest tests/ -v` must still pass.
- `python -m computer_use.mcp_server_auto` should start successfully on a clean git tree.
- Simulated dirty-tree / offline failure must not crash; wrapper should fall back to starting the server.
