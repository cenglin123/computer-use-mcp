# Computer-use MCP × Codex 治理闭环计划

## 背景与目标

基于 Codex 中实际使用 computer-use 的路径审计，以及当前代码和既有测试记录，收敛四个会直接影响“观察 → 定位 → 操作 → 验证”的问题：

1. 内联截图经过缩放后，模型坐标与原图坐标之间没有机器可读的映射。
2. `click_by_uid` 依赖调用方回传完整旧快照，界面变化后仍可能使用旧中心点。
3. `batch(final_screenshot=true)` 只能返回路径，批量动作后仍需额外读图。
4. 真实桌面 smoke 测试在默认 pytest 中造成环境相关失败，削弱自动验收信号。

## 文件改动清单

| 文件 | 改动 | 验收 |
|---|---|---|
| `computer_use/core.py` | 新增不改变现有 `(bytes, mime)` 返回契约的几何辅助函数。定义内联图与原 PNG 的像素中心变换：`source_x = clamp(floor((inline_x + 0.5) * source_width / inline_width), 0, source_width - 1)`，`source_y` 同理；屏幕坐标再加 `capture_left/capture_top`。`max_width<=0` 或原图不超宽时尺寸保持一致。 | 宽图缩放、窄图不缩放、边界尺寸和像素中心公式测试通过。 |
| `computer_use/mcp_server.py` | 在 `screenshot(include_image=true)` 文本结果中返回 `inline_image_width/height`、`inline_source_width/height`、`inline_scale_x/y`、`inline_coordinate_space="inline_image_pixels"`、`source_coordinate_space="saved_image_pixels"`，并原样保留 `capture_left/top`、`coordinate_space`、`monitor`；scale 定义为 `source_pixels / inline_pixels`，两种坐标空间均以左上角为原点、单位为像素。`batch` 增加 `final_screenshot_include_image`；仅当 `final_screenshot=true` 时生效，外层出口编码一次、预算只 reserve 一次，ImageContent 与 `final_screenshot.saved_path` 关联；顺序固定为“截图保存 → 编码/尺寸检查 → 成功后 reserve → 组装响应”，编码失败、超大图和 reserve 失败都不消耗预算，路径保留并写机器可读 `inline_image_skipped`（`encoding_failed` / `payload_too_large` / `context_budget_exhausted` / `context_budget_unavailable`）。`final_screenshot=false` 时忽略 include 标志并返回路径结果。`run_task_plan` 内嵌 batch 不传播 ImageContent：即使传入 `final_screenshot_include_image=true`，也固定为路径和元数据结果，由顶层调用方显式请求一次 inline 图；该边界写入响应契约并有回归测试。 | 单次 screenshot 与 batch 都能由同一公式换算到 saved PNG，再由 sidecar 偏移换算到屏幕；ImageContent 不进入 JSON，预算不重复计数且不存在失败泄漏；嵌套 batch 的忽略行为可观测且稳定。 |
| `computer_use/snapshot.py` | 增加进程内有界快照注册表：随机 `snapshot_id`，TTL 30 秒，最多 64 个，`threading.Lock` 保护，按最近使用淘汰；记录结构固定为 `{snapshot, owner_task_id, scope, created_monotonic, last_access}`，每个控件的 `identity` 固定为 `{native_handle: int|null, process_id: int|null, runtime_id: [int,...]|null}`，缺失 native handle 统一为 JSON `null`，不使用 0 哨兵。`owner_task_id` 非空时句柄只接受同 explicit task；`owner_task_id=null` 表示 unbound，仅接受 direct Python 或 standalone MCP 调用。服务器把 standalone context 映射为 unbound（不把每次自动创建的临时 task_id 写入 owner），从而连续的无显式 task 调用仍可使用句柄；explicit task 则严格按 task_id 匹配。`mcp_server._dispatch_tool`、`_call_tool` 的 nested batch 和 `capture_snapshot` 均显式传入 `owner_task_id`/standalone 语义，避免显式任务被登记为 unbound。重启自然失效。新句柄点击前按原 scope 重取 live snapshot：按 control-level native handle + process id 形成候选集；若原 `runtime_id` 非空，候选必须含完全相同的 RuntimeId，缺失/变化/非唯一均返回 `stale_uid`；原 native handle 为 null 时只按唯一 RuntimeId 匹配，无法唯一匹配返回 `stale_uid`。随后必须校验 UID、name、control_type、class_name、process_name 一致，仅 bbox 移动时使用 live bbox。没有稳定身份锚点、可观测身份不一致、句柄失效或 task 所有权不符，统一返回 `stale_uid`，在任何输入前停止。若替换控件在所有可观测字段上完全相同，UIA 没有可验证证据区分实例，该不可观测情形明确不在本保证范围内，不编写拒绝性测试。旧的完整 `snapshot` 参数保留兼容，但标为 legacy：继续执行现有实时落点安全检查，不承诺无法区分无稳定身份的同构替换；schema 引导新调用优先使用 `snapshot_id`。 | 新句柄的控件移动可更新坐标；无稳定身份、可观测身份变化、重复 handle 无法唯一消歧、RuntimeId 缺失/变化、路径/语义变化、过期、跨 task、超过容量均拒绝；explicit、standalone、direct Python 三种 ownership 及 batch 内 `capture_snapshot` 传播测试齐全；旧快照兼容测试明确 legacy 语义；所有成功路径仍走现有安全链。 |
| `computer_use/task_session.py` | 为内联图片预算增加精确的一次性 reservation token（随机 token 写入槽位）和 `release_inline_image(task_id, token)`；只有在截图已保存、编码和大小检查成功后才 reserve；reserve 后响应组装若抛出异常，按 token 回滚，release 先读取并核对槽位 token，只有完全匹配才删除且不会删除已被复用的槽位；成功返回前 token 视为 committed。 | 编码失败、超大图、reserve 失败和 post-reserve 组装异常都不泄漏预算；成功 batch 只计一次；旧 token 无法删除新 reservation。 |
| `computer_use/runner.py` | `run_task_plan(final_state=true)` 生成 UI 快照时显式传播 `owner_task_id`：explicit task 绑定该 task，standalone 映射为 unbound；与 MCP 顶层和 batch 的 owner 规则一致。 | 显式任务的 final state 快照可在同一任务安全使用；standalone 不会被错误绑定到一次性内部 task；新增显式与 standalone 两条 owner 回归测试。`final_state` 响应固定**暴露** `snapshot_id`，字段位置为 `final_state.snapshot_id`（没有 `final_state` 时不返回该字段）。 |
| `computer_use/mcp_server.py` / `computer_use/tools/schemas.py` | `get_ui_snapshot` 返回 `snapshot_id`；`click_by_uid` schema 不使用 `oneOf`，仅声明 `snapshot_id` 与 legacy `snapshot` 两个可选字段及“handler 强制要求恰好一个”的描述。handler 校验组合：两者同时存在返回 `snapshot_selector_conflict`，两者都缺失返回 `snapshot_required`，句柄不存在/过期/所有权不符返回 `stale_uid`；不允许新旧参数不一致时静默选择。batch schema 明确 `final_screenshot_include_image` 只控制嵌套 `final_screenshot` 的 ImageContent，所有 inline 元数据位于 `final_screenshot` 对象内，JSON 永不含 base64。 | schema 与实现字段一致，客户端无需回传整棵快照；所有输入组合都有确定性错误。 |
| `tests/test_mcp_server.py` | 增加内联映射、batch 最终内联图、预算只 reserve 一次、include 与 final 组合、过大和编码失败退化测试。 | 受影响测试全通过。 |
| `tests/test_snapshot.py` | 增加句柄 TTL/容量/任务所有权、live bbox 更新、可观测身份变化、重复 handle/RuntimeId 消歧、无 native handle/RuntimeId、快照过期和安全阻断测试；完全同构替换只在测试说明中注明不可观测，不写拒绝断言。 | 受影响测试全通过。 |
| `tests/test_task_session.py` / `tests/test_mcp_server.py` | 增加 reservation token commit/rollback、batch post-reserve 异常不泄漏、显式/standalone/batch owner 传播和 click_by_uid 输入组合测试；外层 batch 回归断言恰有一个 ImageContent、JSON 不含 base64，嵌套 `run_task_plan` batch 没有 ImageContent。 | 受影响测试全通过。 |
| `tests/test_ui_automation.py` / `tests/manual/test_ui_automation_smoke.py` | 将真实窗口枚举 smoke 移到 `tests/manual/`，由现有 manual conftest 统一门控；默认套件保留 mock/fallback 测试。显式桌面命令为 `$env:COMPUTER_USE_RUN_MANUAL='1'; pytest tests/manual -m manual --basetemp <可写临时目录>`。 | 默认 pytest 不触碰真实桌面；manual 套件仍可显式运行。 |
| `tests/test_mcp_server.py` / `tests/manual/test_mcp_server_smoke.py` / `pytest.ini` | 将 `test_manual_real_screenshot_capture` 迁入 manual 目录；在 `pytest.ini` 增加 `norecursedirs = manual`，使默认递归收集不进入真实桌面目录，而显式 `pytest tests/manual` 仍可运行。 | 默认 `pytest tests/` 和 `--collect-only` 不执行/收集真实桌面 smoke；显式 manual 命令保留覆盖。 |
| `docs/api.md` | 统一截图、batch、UID 句柄和默认测试分层的契约说明；补充顶层 batch 与 `run_task_plan` 内嵌 batch 的响应示例，明确 `inline_image_skipped`、`visual_context` 和 ImageContent 的嵌套位置，并定义 `inline_scale_x/y` 为 source 像素 / inline 像素。 | 文档示例与 schema/响应字段一致。 |
| `docs/overview.md` / `docs/deployment.md` | 更新 UID 已从“仅当前快照有效”变为进程内短期 `snapshot_id` + legacy 完整快照；更新 include_image 为压缩 ImageContent（原 PNG 仍全分辨率落盘），补充坐标空间和 batch 最终图像契约。 | 公开设计、部署说明与 schema/实现一致。 |
| `skills/computer-use/workflows.md` / `skills/computer-use/tool-reference.md` / `.agents/skills/computer-use/` | 将 agent-facing 使用指导从“每次回传完整 snapshot、UID 仅当前快照有效”更新为优先使用短期 `snapshot_id`；说明 inline 图是压缩视图、坐标映射字段和 legacy 回退；说明嵌套 batch 不传播 ImageContent。编辑主副本后同步 `.agents/skills/computer-use/`，并运行 `python scripts/sync_global_skill.py` 更新全局发现副本。 | skill 指导、主副本、项目同步副本和全局副本一致，示例不会绕过新句柄与坐标契约。 |
| `docs/CURRENT.md` | 记录闭环状态，完成后清空为无。 | 不留下过期任务状态。 |

## 设计约束

- 不修改输入安全边界；所有最终坐标仍必须经过现有 safety 链。
- 不把服务器变成视觉判断或 LLM 编排器；服务器只提供坐标映射、短期句柄和确定性验证。
- 快照句柄必须有界、短期、不可跨进程信任。新句柄没有 control-level native handle 或 RuntimeId 时一律按 `stale_uid` 失败；旧完整快照仅作为 legacy 兼容路径，不扩大其既有信任边界。
- 原始 PNG 永远保持全分辨率；缩放只作用于 `ImageContent`。
- 真实桌面测试不得在默认测试套件中制造环境依赖失败。

## 验收标准

1. `pytest tests/test_mcp_server.py -k "screenshot or crop or batch" -v` 通过。
2. `pytest tests/test_snapshot.py tests/test_ui_automation.py -v` 通过；真实桌面测试不被收集。
3. `pytest tests/ -m "not manual" -v --basetemp <可写临时目录>` 通过，且 `pytest --collect-only tests/` 不包含真实桌面 smoke；`pytest tests/manual -m manual --basetemp <可写临时目录>` 在显式环境开关下保留真实桌面覆盖。
4. `python scripts/agent_links.py check` 通过；文档引用、schema 字段和实现响应一致；技能主副本、`.agents/skills/computer-use/` 副本及全局发现副本完成内容或哈希核对。
5. `pytest --collect-only tests/` 的输出不出现 `tests/manual/`，并增加嵌套 `run_task_plan` batch 忽略 inline 图的断言；外层 batch 恰有一个 ImageContent 且 JSON 不含 base64；`run_task_plan(final_state=true)` 的 `final_state.snapshot_id` 字段位置固定；代码 diff 不包含构建产物、临时文件或安全边界绕过。

## 不纳入本轮

- 不新增浏览器自动化能力。
- 不重写现有 memory/trace 子系统。
- 不改变默认内联图片数量预算，只修正其坐标和 batch 传播契约；batch 的最终图像计为一次预算消耗。
