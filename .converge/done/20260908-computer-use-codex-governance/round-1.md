---
round: 1
reviewer_backend: codex
generated_at: 2026-09-08T07:39:12.998028+00:00
invocation_id: 2f505d74-d693-4492-9dba-f661c2bebdcf
reservation_id: 5b283cc2ec90
reviewer_instance_id: /root/plan_reviewer_r1
verdict: 阻断需修复
---
# (skeleton)

## Reviewer 完整输出

```yaml
round: 1
verdict: 阻断需修复
deterministic_check: fail
deterministic_check_skip_reason: ""
blocking_issues:
  - id: 1
    description: "计划只列出 inline_image_width/height、inline_scale_x/y 等字段，没有规定缩放图像的像素坐标原点、横纵轴映射公式、浮点到物理坐标的舍入与边界规则、monitor 的 capture_left/top 如何叠加，以及宿主再次显示缩放时这些字段是否仍可用于定位。因此同一实现可产生不同 screen 坐标，验收中的“无歧义换算”无法机械判断。必须固定编码图像像素与原 PNG 像素的关系，覆盖不缩放、比例缩放和 virtual desktop 偏移，并用端到端契约测试锁定。"
    attribution: plan_defect
    severity: architectural
    plan_amendment_required: true
    location: "computer_use/mcp_server.py 改动行、设计约束、验收标准 1"
    rubric_gap: false
  - id: 2
    description: "snapshot_id 的产生、存储和刷新算法未定义：没有 TTL、最大句柄或控制项容量、淘汰、并发锁、task/session 所有权、随机性与跨进程隔离，也没有说明如何从旧 UID 重新定位没有 NativeWindowHandle 的控件、窗口移动后何时接受新 bbox、控件替换为同名同类型对象时如何判定身份，以及 live mismatch 与 safety block 的错误优先级。仅说“短期、有界、重新取得位置”无法保证不会无限增长或在错误控件上点击；还缺少 TTL、容量、跨任务和重启测试。必须补齐状态模型、身份锚点、snapshot_id 与旧 snapshot 的互斥或优先级，以及失败语义。"
    attribution: plan_defect
    severity: architectural
    plan_amendment_required: true
    location: "computer_use/snapshot.py 改动行、设计约束、tests/test_snapshot.py 验收"
    rubric_gap: false
  - id: 3
    description: "现有批量实现只把最终 screenshot 作为 JSON 路径，ImageContent 只在外层 name == 'screenshot' 且 include_image 时生成；计划没有规定 batch 如何把 final_screenshot_include_image 传到外层内容列表、ImageContent 与 final_screenshot 元数据如何关联、预算如何只 reserve 一次、批量内部调用如何退化、include=true 但 final=false 时的行为，以及失败或预算耗尽的响应结构。若执行者只在 _batch_tool 中复用截图 helper，图像会丢失或把 base64 塞进 JSON；若外层再编码，可能重复计数。必须补充完整传输和预算生命周期契约及成功、过大、预算耗尽、编码失败测试。"
    attribution: plan_defect
    severity: architectural
    plan_amendment_required: true
    location: "computer_use/mcp_server.py 的 batch 与 _screenshot_result_content、验收标准 1"
    rubric_gap: false
  - id: 4
    description: "把 tests/test_ui_automation.py 中的真实窗口 smoke 加上 pytest.mark.manual 并不能让默认 pytest 跳过它；当前 pytest.ini 只声明 marker，tests/manual/conftest.py 的环境门控只覆盖 tests/manual 子目录。计划没有说明是移动测试、增加全局 collection skip，还是配置默认 -m not manual，也没有给出显式 manual 命令和默认套件的隔离 fixture。当前基线运行已出现真实桌面 smoke 失败（windows 为 None），并出现 pytest tmp_path 的 TEMP 权限错误，因此“默认 pytest 不依赖真实桌面”和“隔离临时目录通过”无法由现有改动清单验收。必须把门控、目录重定向和可写 basetemp 的实现文件与命令写入计划，同时保留手动测试的实际桌面覆盖。"
    attribution: plan_defect
    severity: structural
    plan_amendment_required: true
    location: "tests/test_ui_automation.py 改动行、pytest.ini、验收标准 2-3"
    rubric_gap: false
suggestion_issues:
  - description: "单轮同时改动压缩元数据、MCP 异步内容传输、UIA 有状态句柄、schemas、三套测试与文档，跨越两个独立的安全敏感契约。建议拆成坐标与 batch 最终观察、快照句柄两阶段，或在计划中给出每阶段的可运行门槛和回滚边界。"
antipattern_observations: []
contract_amendment_required: false
```

## Orchestrator 处理记录

- **[Orchestrator Detection]** Round 1 verdict 为“阻断需修复”；四项均为 plan_defect，需先修订计划再进入 executor。
- **[Orchestrator Detection]** 计划范围保持在四个代码目标；为回应 reviewer，将补充确定的坐标公式、句柄状态模型、batch 内容出口和测试门控命令。
