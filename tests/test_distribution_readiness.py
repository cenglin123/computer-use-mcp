from __future__ import annotations

from pathlib import Path


def test_distribution_guidance_entrypoints_exist() -> None:
    required = [
        Path("README.md"),
        Path("docs/agent-usage.md"),
        Path("skills/computer-use/SKILL.md"),
        Path(".agents/examples/clients/agent-prompt.md"),
    ]

    for path in required:
        assert path.exists(), path


def test_docs_reference_mcp_prompt_name() -> None:
    docs = "\n".join(
        path.read_text(encoding="utf-8")
        for path in [
            Path("README.md"),
            Path("docs/agent-usage.md"),
            Path("docs/deployment.md"),
        ]
    )

    assert "computer_use_guidance" in docs
    assert "saved_path" in docs or "读取" in docs or "read" in docs.lower()
    assert "doctor" in docs


def test_examples_do_not_hardcode_kimi_as_only_client() -> None:
    readme = Path("README.md").read_text(encoding="utf-8")

    assert "Generic MCP" in readme or "Generic MCP client" in readme
    before_first_run = readme
    for header in ("First run", "快速开始", "Get started"):
        if header in readme:
            before_first_run = readme.split(header, 1)[0]
            break
    assert "Kimi" not in before_first_run


def test_skill_copies_are_identical() -> None:
    """The canonical skill directory and its .agents distribution copy must not drift.

    The skill is split into SKILL.md (entry + index) plus topic reference
    files; every markdown file must stay byte-identical across both copies.
    """
    import hashlib

    source_dir = Path("skills/computer-use")
    dist_dir = Path(".agents/skills/computer-use")
    source_files = sorted(p.name for p in source_dir.glob("*.md"))
    dist_files = sorted(p.name for p in dist_dir.glob("*.md"))
    assert "SKILL.md" in source_files, source_dir / "SKILL.md"
    assert source_files == dist_files, (
        f"skill markdown file sets differ: {source_files} vs {dist_files}; "
        "sync with: Copy-Item skills/computer-use/*.md .agents/skills/computer-use/ -Force"
    )
    for name in source_files:
        assert (
            hashlib.sha256((source_dir / name).read_bytes()).hexdigest()
            == hashlib.sha256((dist_dir / name).read_bytes()).hexdigest()
        ), (
            f"skills/computer-use/{name} and .agents copy have drifted; "
            f"run: Copy-Item skills/computer-use/{name} .agents/skills/computer-use/{name} -Force"
        )


def test_skill_index_links_resolve() -> None:
    """Every relative markdown link in the main SKILL.md must point to an existing file."""
    import re

    for skill_dir in (Path("skills/computer-use"), Path(".agents/skills/computer-use")):
        content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        for target in re.findall(r"\[[^\]]+\]\(([^)#]+)\)", content):
            if target.startswith(("http://", "https://")):
                continue
            assert (skill_dir / target).exists(), f"broken link in {skill_dir}/SKILL.md: {target}"


def test_skill_description_routes_browser_work() -> None:
    """The frontmatter description sits in the host's skill list without the body
    being loaded, so it must carry the routing decision itself."""
    import re

    for skill_dir in (Path("skills/computer-use"), Path(".agents/skills/computer-use")):
        content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = re.match(r"---\n(.*?)\n---", content, re.S)
        assert frontmatter, f"missing frontmatter in {skill_dir}/SKILL.md"
        description = frontmatter.group(1)
        assert "browser" in description.lower(), skill_dir
        assert "Playwright" in description, skill_dir


def test_distribution_prompt_entrypoints_carry_browser_routing() -> None:
    """Clients that support neither skills nor MCP prompts only get these files."""
    for path in [
        Path("README.md"),
        Path("docs/agent-usage.md"),
        Path(".agents/examples/clients/agent-prompt.md"),
    ]:
        content = path.read_text(encoding="utf-8")
        assert "browser" in content.lower(), path
        assert "Playwright" in content or "Chrome DevTools" in content, path


def test_opencode_config_example_uses_environment_not_env() -> None:
    """Regression: README OpenCode example must use 'environment' per McpLocalConfig schema."""
    readme = Path("README.md").read_text(encoding="utf-8")

    # Locate the OpenCode JSON example block.
    marker = "**OpenCode**"
    assert marker in readme
    block_start = readme.index(marker)
    block_end = readme.find("**Codex**", block_start)
    block = readme[block_start:block_end]

    # The example must not use the invalid 'env' field...
    assert '"env"' not in block, "OpenCode example uses invalid 'env' field"
    # ...and must use the schema-correct 'environment' field.
    assert '"environment"' in block, "OpenCode example missing 'environment' field"
