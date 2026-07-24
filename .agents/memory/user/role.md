# 用户画像

## 基本信息

- **称呼**：chenr（按系统用户名称呼，无更具体偏好）
- **技术栈**：Python（pytest、MCP 服务器）、Windows 桌面自动化（pyautogui / uiautomation）、多 Agent 框架（Kimi Code、OpenCode、Claude Code、Gemini CLI）
- **工作领域**：Windows GUI 自动化工具链与 AI Agent 协作基础设施

## 交互偏好

- 中文交互。
- 重要任务先规划再执行，倾向 converge 评审后落地；超大型计划走 ultraverge。
- 关注工具执行效率、安全性与可验证性；偏好机械可验证的硬约束优于口头约定。
- 文档治理上认同 Occam 与 Bitter Lesson：不为偶发场景预付机制成本，通用方法优于硬编码枚举。

## 项目约束

- 隐私文件（config.yaml、含真实路径/内部系统名的内容）绝不推送到远端。
- `computer_use/core.py` 的输入设备改动必须经过 `safety.py` 校验，禁止绕过。
- 文档体系脚本只认 `.agents/memory/` 与根目录 `STRUCTURE.md` / `CHANGELOG.md` 布局（有意定制，勿按上游模板搬迁）。
