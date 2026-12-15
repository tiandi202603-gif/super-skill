# 工程开发与协作

常见线索包括需求澄清、架构、代码修改、回归、流水线、长任务接续。热度与核验方法见[清单入口](external-skills.md)。

| 场景 | 候选 Skill | 适用条件 |
| --- | --- | --- |
| 反复修复仍复现的缺陷 | **systematic-debugging** · `obra/superpowers` | 先稳定复现、逐层定位根因，再用回归用例验证；适合能在授权环境重跑的问题。 [官方 Skill](https://github.com/obra/superpowers/blob/main/skills/systematic-debugging/SKILL.md) · [MIT](https://github.com/obra/superpowers/blob/main/LICENSE) |
| 新逻辑缺回归测试 | **test-driven-development** · `obra/superpowers` | 已有测试入口、需要先写失败用例再补实现时采用；不替换项目的测试框架。 [官方 Skill](https://github.com/obra/superpowers/blob/main/skills/test-driven-development/SKILL.md) · [MIT](https://github.com/obra/superpowers/blob/main/LICENSE) |
| 跨文件工程任务拆解 | **writing-plans** · `obra/superpowers` | 范围已明确，需把文件改动、验证命令和执行顺序写给接手人时使用。 [官方 Skill](https://github.com/obra/superpowers/blob/main/skills/writing-plans/SKILL.md) · [MIT](https://github.com/obra/superpowers/blob/main/LICENSE) |
| 完成声明缺证据 | **verification-before-completion** · `obra/superpowers` | 交付前需要以当次真实输出验证构建、测试或修复结论；不把上轮结果带入本次。 [官方 Skill](https://github.com/obra/superpowers/blob/main/skills/verification-before-completion/SKILL.md) · [MIT](https://github.com/obra/superpowers/blob/main/LICENSE) |
| 隔离实验分支 | **using-git-worktrees** · `obra/superpowers` | 仅在 Git 项目确需并行隔离且有创建工作区的权限时考虑；先确认工作树和依赖安装范围。 [官方 Skill](https://github.com/obra/superpowers/blob/main/skills/using-git-worktrees/SKILL.md) · [MIT](https://github.com/obra/superpowers/blob/main/LICENSE) |
| 领域对象与边界混淆 | **domain-modeling** · `mattpocock/skills` | 同一个业务术语指不同对象，或身份、租户与实体的关系反复被改时采用；以已经确认的术语为准。 [官方 Skill](https://github.com/mattpocock/skills/blob/main/skills/engineering/domain-modeling/SKILL.md) · [MIT](https://github.com/mattpocock/skills/blob/main/LICENSE) |
| 代码职责边界与重构 | **improve-codebase-architecture** · `mattpocock/skills` | 模块接口难测、调用方需要知道太多实现细节时，从已有代码与术语中找可验证的重构点。 [官方 Skill](https://github.com/mattpocock/skills/blob/main/skills/engineering/improve-codebase-architecture/SKILL.md) · [MIT](https://github.com/mattpocock/skills/blob/main/LICENSE) |
| 方案和现有文档反复冲突 | **grill-with-docs** · `mattpocock/skills` | 用现有领域词汇及架构记录核对模糊假设，逐个确认决策，再由用户选择是否更新文档。 [官方 Skill](https://github.com/mattpocock/skills/blob/main/skills/engineering/grill-with-docs/SKILL.md) · [MIT](https://github.com/mattpocock/skills/blob/main/LICENSE) |
| API 契约与兼容性 | **api-and-interface-design** · `addyosmani/agent-skills` | 有调用方依赖已有请求、响应或错误格式时，用于规划接口演进和兼容验证。 [官方 Skill](https://github.com/addyosmani/agent-skills/blob/main/skills/api-and-interface-design/SKILL.md) · [MIT](https://github.com/addyosmani/agent-skills/blob/main/LICENSE) |
| 持续集成重复失败 | **ci-cd-and-automation** · `addyosmani/agent-skills` | 需整理自动化检查、构建和部署关卡时使用；环境、凭据及写入 CI 需另有授权。 [官方 Skill](https://github.com/addyosmani/agent-skills/blob/main/skills/ci-cd-and-automation/SKILL.md) · [MIT](https://github.com/addyosmani/agent-skills/blob/main/LICENSE) |
| 架构决策难追溯 | **documentation-and-adrs** · `addyosmani/agent-skills` | 已经做过的技术取舍需把背景、备选和后果记录为 ADR；已采纳范围以现行项目为准。 [官方 Skill](https://github.com/addyosmani/agent-skills/blob/main/skills/documentation-and-adrs/SKILL.md) · [MIT](https://github.com/addyosmani/agent-skills/blob/main/LICENSE) |
| 错误缺运行信号 | **observability-and-instrumentation** · `addyosmani/agent-skills` | 多次遇到日志、指标与链路断点时考虑；现有观测系统和采集字段须先核实。 [官方 Skill](https://github.com/addyosmani/agent-skills/blob/main/skills/observability-and-instrumentation/SKILL.md) · [MIT](https://github.com/addyosmani/agent-skills/blob/main/LICENSE) |
| 长任务接续丢进展 | **planning-with-files** · `OthmanAdi/planning-with-files` | 确需用工作区计划、发现和进展文档跨会话接续，且项目没有同类机制时采用；先选允许写入的目录。 [官方 Skill](https://github.com/OthmanAdi/planning-with-files/blob/master/skills/planning-with-files/SKILL.md) · [MIT](https://github.com/OthmanAdi/planning-with-files/blob/master/LICENSE) |
| 有证据的技术债整理 | **ponytail-debt** · `DietrichGebert/ponytail` | 用于盘点历史折衷、债务和还债优先级；先做只读评估，按批准范围再修改。 [官方 Skill](https://github.com/DietrichGebert/ponytail/blob/main/skills/ponytail-debt/SKILL.md) · [MIT](https://github.com/DietrichGebert/ponytail/blob/main/LICENSE) |
