from __future__ import annotations


def test_guidance_prompt_registry_contains_distribution_prompts() -> None:
    from computer_use import guidance

    names = {prompt.name for prompt in guidance.PROMPTS}

    assert names == {
        "computer_use_guidance",
        "computer_use_visual_task",
        "computer_use_text_only_limits",
        "computer_use_safety_checklist",
    }


def test_guidance_mentions_screenshot_reading_and_no_pyautogui_bypass() -> None:
    from computer_use import guidance

    text = guidance.prompt_text("computer_use_guidance")

    assert "saved_path" in text or "read the saved" in text.lower()
    assert "screenshot" in text.lower()
    assert "Do not bypass" in text
    assert "pyautogui" in text
    assert "start_task" in text
    assert "batch" in text
    assert "review_task_session" in text


def test_mcp_prompt_objects_are_registered() -> None:
    from computer_use import mcp_server

    names = {prompt.name for prompt in mcp_server.PROMPTS}

    assert "computer_use_guidance" in names
    prompt = next(
        item for item in mcp_server.PROMPTS if item.name == "computer_use_guidance"
    )
    assert "Windows GUI" in prompt.description


def test_get_prompt_result_contains_text_message() -> None:
    from computer_use import mcp_server

    result = mcp_server._get_prompt("computer_use_guidance")

    assert result.description
    assert len(result.messages) == 1
    assert result.messages[0].role == "user"
    assert "Computer Use MCP" in result.messages[0].content.text


def test_guidance_contains_task_id_rejection_rule() -> None:
    from computer_use import guidance

    text = guidance.prompt_text("computer_use_guidance")

    assert "task_id" in text
    assert "rejected" in text or "missing_task_id" in text


def test_guidance_contains_blocked_desktop_snapshot_rule() -> None:
    from computer_use import guidance

    text = guidance.prompt_text("computer_use_guidance")

    assert "desktop" in text
    assert "include_screenshot" in text
    assert "blocked" in text


def test_guidance_contains_png_and_long_response_rule() -> None:
    from computer_use import guidance

    text = guidance.prompt_text("computer_use_guidance")

    assert "60s" in text or "60 seconds" in text
    assert "PNG" in text or "png" in text.lower()


def test_visual_task_prompt_contains_blocked_snapshot_and_task_id_rules() -> None:
    from computer_use import guidance

    text = guidance.prompt_text("computer_use_visual_task")

    assert "blocked" in text
    assert "task_id" in text
    assert "rejected" in text or "missing_task_id" in text


def test_get_ui_snapshot_schema_description_contains_blocked_phrase() -> None:
    from computer_use.tools.schemas import TOOLS

    tool = next(t for t in TOOLS if t.name == "get_ui_snapshot")
    assert "blocked" in tool.description.lower()


def test_start_task_schema_description_contains_rejected_phrase() -> None:
    from computer_use.tools.schemas import TOOLS

    tool = next(t for t in TOOLS if t.name == "start_task")
    assert "rejected" in tool.description or "must" in tool.description.lower()


def test_server_instructions_carry_browser_routing_rule() -> None:
    """The initialize response is the only channel guaranteed to be in context
    before the agent picks a tool, so the routing rule must be complete there."""
    from computer_use import guidance

    text = guidance.SERVER_INSTRUCTIONS

    assert "Playwright" in text
    assert "DOM" in text
    # The exception branches must all survive: without them the rule reads as a
    # ban on browser work rather than a routing decision.
    assert "no such tool is available" in text
    assert "signed-in" in text
    assert "extension popups" in text


def test_server_instructions_stay_within_word_budget() -> None:
    """Guards against growth: this text costs context in every session."""
    from computer_use import guidance

    word_count = len(guidance.SERVER_INSTRUCTIONS.split())

    assert word_count <= guidance.SERVER_INSTRUCTIONS_WORD_BUDGET, (
        f"SERVER_INSTRUCTIONS grew to {word_count} words; keep routing and "
        "boundary only, and move operating detail to the skill or prompts."
    )


def test_built_server_ships_instructions_in_initialization_options() -> None:
    """Assert the SDK actually forwards instructions to the initialize response.

    Constructed via build_server() on purpose: serve() would start stdio
    transport and mutate process-global logging/pyautogui state.
    """
    from computer_use import guidance, mcp_server

    options = mcp_server.build_server().create_initialization_options()

    assert options.instructions == guidance.SERVER_INSTRUCTIONS


def test_guidance_contains_browser_routing_rule() -> None:
    from computer_use import guidance

    for name in ("computer_use_guidance", "computer_use_visual_task"):
        text = guidance.prompt_text(name)
        assert "Playwright" in text, name
        assert "browser" in text.lower(), name


def test_launch_and_activate_schema_descriptions_route_browser_work() -> None:
    """launch_app is where a browser task usually enters this server."""
    from computer_use.tools.schemas import TOOLS

    launch = next(t for t in TOOLS if t.name == "launch_app")
    assert "Playwright" in launch.description
    assert "browser" in launch.description.lower()

    activate = next(t for t in TOOLS if t.name == "activate_window")
    assert "browser" in activate.description.lower()
