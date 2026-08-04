# INSTALL — Agent Runbook

> **Audience: the AI agent performing this installation on behalf of a user.**
> Humans are welcome to follow along, but steps are written for deterministic agent
> execution: every step has a **Verify** command with an explicit success criterion.
> Execute steps in order. **If a Verify fails, stop, do not improvise past it** —
> follow the step's *On failure* note, then report to the user.
>
> Estimated effort: 5–10 minutes, no mouse/keyboard input is sent during installation.

## What you are installing

Two artifacts, delivered through two different channels:

1. **The MCP server** (`computer-use`) — a Python process your MCP client launches
   over stdio. Lives in a git checkout + virtualenv.
2. **The Computer Use SKILL** (`skills/computer-use/`) — an operating
   discipline document set (main `SKILL.md` entry/index plus topic reference
   files) that agent frameworks auto-load from the user-global skills
   directory (`~/.agents/skills/`, optionally `~/.claude/skills/`). Without it,
   agents can still call the tools but miss the usage discipline (task sessions,
   crop-first observation, wait-over-sleep, etc.).

Both must be installed; step 5 covers the SKILL.

## Consent boundaries

Ask the user before doing any of the following; never decide alone:

- Choosing the clone location (suggest one, let the user confirm).
- Editing an MCP client config file that already exists (show the diff first).
- Creating `~/.claude/skills/computer-use/` (enables the skill globally in
  Claude Code — opt-in; the sync script deliberately never creates it).
- Any change outside this repo, its venv, `~/.computer-use/`, `~/.agents/skills/computer-use/`,
  and the user's MCP client config.

---

## Step 0 — Preflight

**Goal**: confirm the machine can run this server at all.

| Check | Command | Success criterion |
|---|---|---|
| OS is Windows | `python -c "import sys; print(sys.platform)"` | prints `win32` |
| Python ≥ 3.11 | `python --version` | `3.11` or newer |
| git available | `git --version` | prints a version |
| Real/virtual display attached | ask the user if unsure | headless requires a virtual display driver (IddSampleDriver, Parsec VDD) |
| Uniform DPI scaling across monitors | ask the user if multi-monitor | mixed DPI → server fails fast by design |

*On failure*: missing Python/git → install them or ask the user to. Headless or
mixed-DPI → stop and explain the constraint (see README "What it does NOT do").

## Step 1 — Get the code

**Goal**: a checkout pinned to the latest release.

```powershell
git clone https://github.com/cenglin123/computer-use-mcp.git <user-approved-path>
cd <user-approved-path>
git fetch --tags
# Pin to the latest release tag if any exist; otherwise stay on master:
git tag --sort=-v:refname
git checkout <latest-vX.Y.Z-tag>   # skip if no tags
```

**Verify**: `git status` → clean tree; `git describe --tags --always` records the
installed version (include it when reporting completion).

## Step 2 — Python environment

**Goal**: isolated venv with the package installed.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Do not install `[dev]` extras unless the user wants to run the test suite.

**Verify**:
```powershell
.\.venv\Scripts\python.exe -c "import computer_use; print('import ok')"
```
Success criterion: prints `import ok`, exit code 0.

*On failure*: read the pip error; common causes are network access and Python
version. Do not fall back to the system interpreter — the venv path is written
into the client config in step 4.

## Step 3 — Configuration

**Goal**: user config exists at `~/.computer-use/config.yaml`.

```powershell
if (-not (Test-Path "$env:USERPROFILE\.computer-use")) { New-Item -ItemType Directory "$env:USERPROFILE\.computer-use" | Out-Null }
if (-not (Test-Path "$env:USERPROFILE\.computer-use\config.yaml")) { Copy-Item config.example.yaml "$env:USERPROFILE\.computer-use\config.yaml" }
```

Never overwrite an existing `config.yaml` (it may hold user whitelists). Defaults
are sane; do not tune settings during install unless the user asks.

**Verify**: `Test-Path "$env:USERPROFILE\.computer-use\config.yaml"` → `True`.

## Step 4 — Register with the user's MCP client

**Goal**: the client can spawn the server. This is the step with the most
environment variance — adapt, but verify.

1. Identify which MCP client the user runs (Claude Code, Claude Desktop,
   OpenCode, Codex, TRAE, other). Ask if ambiguous.
2. Locate its MCP config file. Known locations and working examples for
   OpenCode / Codex / Claude Code / TRAE / generic are in [README.md](README.md)
   → "Register with an MCP Client". Use those examples verbatim where they match.
   - TRAE config file: `~\AppData\Roaming\TRAE SOLO CN\User\mcp.json`
     (TRAE Work) or `~\AppData\Roaming\Trae CN\User\mcp.json` (TRAE IDE).
     Format is identical to Claude Code (`mcpServers` top-level key).
3. Semantics that must hold regardless of client syntax:
   - `command` = **absolute path** to `<checkout>\.venv\Scripts\python.exe`
     (JSON requires escaped backslashes: `C:\\...`).
   - args = `-m computer_use.mcp_server`.
- env `PYTHONUTF8=1` (strongly recommended on Chinese-locale Windows — without it CJK output may garble).
- stdio transport; no port, no URL.

**Auto-update option**: If the user wants the server to stay current with GitHub
automatically, use `-m computer_use.mcp_server_auto` instead of
`-m computer_use.mcp_server`. The auto-update entry point checks for new
commits on every start, pulls, reinstalls, syncs the SKILL, and falls back to
the current version if any step fails. See [AGENTS.md](AGENTS.md) for details.

**Known trap**: OpenCode's field is `environment`, **not** `env`, and its
`command` is a single array including the args. See
[docs/pitfalls.md](docs/pitfalls.md) before editing an unfamiliar client's config.

**Verify** (protocol-level, no client restart needed):
```powershell
# On Chinese-locale Windows set this first — without it this verify itself fails
# with a GBK decode error before reaching the server:
$env:PYTHONUTF8 = "1"
# Everything after --args is passed through verbatim to the server process as its startup arguments.
.\.venv\Scripts\python.exe tools\smoke_mcp_client.py --server .\.venv\Scripts\python.exe --args -m computer_use.mcp_server
```
Success criterion: output reports `status: ok` and lists the server's tools.
This proves the exact command line you wrote into the config actually speaks MCP.

*On failure*: the problem is in this repo/venv, not the client — recheck steps 1–2
before touching the client config again.

## Step 5 — Install the SKILL globally

**Goal**: the operating discipline is available to agents in any working directory.

```powershell
.\.venv\Scripts\python.exe scripts\sync_global_skill.py
```

This copies every markdown file in `skills/computer-use/` (main `SKILL.md`
plus its topic reference files) to `~/.agents/skills/computer-use/`
(always) and refreshes `~/.claude/skills/computer-use/` **only if it already
exists**. The whole directory must travel together — `SKILL.md` links to the
reference files relatively. If the user runs Claude Code and wants the skill
there, get their
explicit consent, then create the directory and re-run the script.

Copies, not symlinks — frameworks rewrite files delete-then-write, which breaks
symlinks. Re-run this script after every update (step 7 includes it).

**Verify**:
```powershell
.\.venv\Scripts\python.exe -c "import hashlib,pathlib; src=pathlib.Path('skills/computer-use'); dst=pathlib.Path.home()/'.agents/skills/computer-use'; files=sorted(p.name for p in src.glob('*.md')); ok=files and all((dst/f).exists() and hashlib.sha256((src/f).read_bytes()).digest()==hashlib.sha256((dst/f).read_bytes()).digest() for f in files); print('skill ok' if ok else 'skill MISMATCH')"
```
Success criterion: prints `skill ok`.

## Step 6 — Acceptance

Run all three; report the results to the user.

1. **Doctor** (no input is sent):
   ```powershell
   .\.venv\Scripts\python.exe -m computer_use doctor
   ```
   Success criterion: JSON with top-level `"status": "ok"`. Expected warnings that
   are **not** failures: `model_capability` (always warns — reminds that visual
   tasks need an image-capable agent), `uiautomation` (only if that package
   failed to install — it is a regular dependency of this project). Any
   `"status": "failed"` check → stop and resolve.

2. **Protocol smoke** — already done in step 4; re-run if anything changed since.

3. **Live client check** — after the user restarts their MCP client, run this
   read-only sequence through MCP (no clicks, no typing):
   `get_monitors()` → `get_ui_snapshot(scope="foreground")` →
   `start_task(goal="install smoke")` → `review_task_session(task_id)` →
   `finish_task(task_id, summary="smoke complete")`.
   Carry the `task_id` returned by `start_task` into the two calls that follow it.
   Success criterion: all five calls return without error.
   The finished smoke task remains under `~/.computer-use/tasks/` and is safe to delete.

Installation is complete only when all three pass. When reporting completion,
include: installed version (`git describe --tags --always`), client configured,
whether the SKILL was installed to `~/.claude/skills/`, and any doctor warnings.

---

## Step 7 — Updating an existing installation

### Manual update

```powershell
cd <checkout>
git fetch --tags
git checkout <latest-vX.Y.Z-tag>          # or: git pull, if tracking master
.\.venv\Scripts\python.exe -m pip install -e . --upgrade
.\.venv\Scripts\python.exe scripts\sync_global_skill.py
.\.venv\Scripts\python.exe -m computer_use doctor
```

Then have the user **restart the MCP client** (the old server process keeps
running until the client respawns it). Re-verify with the step 6 live check.
Check [CHANGELOG.md](CHANGELOG.md) for migration notes between the old and new
versions and surface anything relevant to the user.

If `git pull` reports local changes blocking the update, show the user
`git status` output and ask — never discard local changes on your own.

### Auto-update alternative

Instead of running Step 7 manually, register the auto-update entry point in the
MCP client config:

```powershell
# args for the MCP client config
-m computer_use.mcp_server_auto
```

This entry point checks GitHub on every server start, pulls the latest code,
reinstalls the package, and syncs the global SKILL. Failures are retried up to
5 times with exponential backoff; if all attempts fail it falls back to the
current installed version. The outcome of the last run (result, attempts,
error) is recorded in `~/.computer-use/auto_update.json`. The manual
`mcp_server` entry point remains unchanged for users who prefer to control
updates themselves.

## Uninstall

1. Remove the server entry from the MCP client config.
2. Delete `~/.agents/skills/computer-use/` (and `~/.claude/skills/computer-use/` if present).
3. Delete the checkout.
4. Optionally delete `~/.computer-use/` — **ask first**: it holds the user's
   config, whitelists, traces, and task history.

## Failure protocol

- Stop at the first failed Verify; do not continue past it.
- Consult [docs/pitfalls.md](docs/pitfalls.md) and README → Troubleshooting.
- Report to the user: which step, the exact command, the exact output.
- If the user agrees to file a bug, open an issue at
  <https://github.com/cenglin123/computer-use-mcp/issues> including the `doctor`
  JSON and the failing step. The doctor output contains the local username in
  paths — offer to redact it first.
