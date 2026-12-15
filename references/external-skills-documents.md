# 文档、图解和知识库

常见线索包括Word、PDF、Excel、PPT、英文稿、流程图、Obsidian。热度与核验方法见[清单入口](external-skills.md)。

| 场景 | 候选 Skill | 适用条件 |
| --- | --- | --- |
| Word 模板保真 | **docx** · `anthropics/skills` | 保留模板、仅改指定内容、处理批注或修订时选用；需相应本地文档依赖并前后渲染比对。 [官方 Skill](https://github.com/anthropics/skills/blob/2c5958ecac7cee2b583967a2c4981d0f4a75c579/skills/docx/SKILL.md) · [Apache-2.0](https://github.com/anthropics/skills/blob/2c5958ecac7cee2b583967a2c4981d0f4a75c579/skills/docx/LICENSE.txt) |
| PDF 批量处理 | **pdf** · `anthropics/skills` | 整合取页、提取或表单处理时考虑；若简单选页工具足够则直接选工具，书签、表单与结构标签需代表件测试。 [官方 Skill](https://github.com/anthropics/skills/blob/2c5958ecac7cee2b583967a2c4981d0f4a75c579/skills/pdf/SKILL.md) · [Apache-2.0](https://github.com/anthropics/skills/blob/2c5958ecac7cee2b583967a2c4981d0f4a75c579/skills/pdf/LICENSE.txt) |
| Excel 模板与公式验收 | **xlsx** · `anthropics/skills` | 需保留表格结构、改公式并检查重算时考虑；核对本地工具对关键函数支持情况。 [官方 Skill](https://github.com/anthropics/skills/blob/2c5958ecac7cee2b583967a2c4981d0f4a75c579/skills/xlsx/SKILL.md) · [Apache-2.0](https://github.com/anthropics/skills/blob/2c5958ecac7cee2b583967a2c4981d0f4a75c579/skills/xlsx/LICENSE.txt) |
| 可编辑演示文稿与版面检查 | **pptx** · `anthropics/skills` | 需编辑模板、输出可编辑演示文稿并检查渲染时采用；取决于运行依赖和客户端字体。 [官方 Skill](https://github.com/anthropics/skills/blob/2c5958ecac7cee2b583967a2c4981d0f4a75c579/skills/pptx/SKILL.md) · [Apache-2.0](https://github.com/anthropics/skills/blob/2c5958ecac7cee2b583967a2c4981d0f4a75c579/skills/pptx/LICENSE.txt) |
| 英文稿件语言编辑 | **humanizer** · `blader/humanizer` | 成稿有生硬套话和重复句式时使用，保留作者观点、事实与必要专业词；其他语言先用小段比对。 [官方 Skill](https://github.com/blader/humanizer/blob/main/SKILL.md) · [MIT](https://github.com/blader/humanizer/blob/main/LICENSE) |
| 可发布的品牌化图解 | **diagram-design** · `cathrynlavery/diagram-design` | 同类流程或概念图需统一版式、导出图稿时比较；核对本地预览和导出依赖、字体与图例信息。 [官方 Skill](https://github.com/cathrynlavery/diagram-design/blob/main/skills/diagram-design/SKILL.md) · [MIT](https://github.com/cathrynlavery/diagram-design/blob/main/LICENSE) |
| Obsidian 知识库笔记 | **obsidian-markdown** · `obsidianmd/obsidian-skills` | 目标是含双链、注释块或属性的 Obsidian 笔记；跨仓库共享先确认兼容格式。 [官方 Skill](https://github.com/obsidianmd/obsidian-skills/blob/main/plugins/obsidian/skills/obsidian-markdown/SKILL.md) · [MIT](https://github.com/obsidianmd/obsidian-skills/blob/main/LICENSE) |
| 可编辑 Canvas 关系图 | **json-canvas** · `obsidianmd/obsidian-skills` | 需交付 Obsidian 等应用能打开的节点关系图，能用实际客户端复核画布布局时采用。 [官方 Skill](https://github.com/obsidianmd/obsidian-skills/blob/main/plugins/obsidian/skills/json-canvas/SKILL.md) · [MIT](https://github.com/obsidianmd/obsidian-skills/blob/main/LICENSE) |
| 笔记库视图与筛选 | **obsidian-bases** · `obsidianmd/obsidian-skills` | 用户正在使用 Obsidian Bases，需可维护的筛选、公式和视图时采用；按客户端版本验证。 [官方 Skill](https://github.com/obsidianmd/obsidian-skills/blob/main/plugins/obsidian/skills/obsidian-bases/SKILL.md) · [MIT](https://github.com/obsidianmd/obsidian-skills/blob/main/LICENSE) |
| 可随项目维护的流程图 | **mermaid-diagrams** · `softaworks/agent-toolkit` | 需要可编辑的时序、流程或 ER 图源文件时考虑；已有 Mermaid 流程优先沿用，私有图用获准渲染器。 [官方 Skill](https://github.com/softaworks/agent-toolkit/blob/main/skills/mermaid-diagrams/SKILL.md) · [MIT](https://github.com/softaworks/agent-toolkit/blob/main/LICENSE) |

## 优先考虑的文档工具

| 场景 | 开源工具与试用范围 |
| --- | --- |
| Word 指定字段 | [python-docx](https://github.com/python-openxml/python-docx) · [MIT](https://github.com/python-openxml/python-docx/blob/master/LICENSE)。在副本编辑，重新打开并比对版面及未改字段。涉及批注、修订或特殊内容时，先拿代表件验证。 |
| PDF 选页或重排 | [qpdf](https://qpdf.readthedocs.io/en/stable/cli.html#page-selection) · [许可证](https://github.com/qpdf/qpdf/blob/main/LICENSE.txt)。试跑代表件，打开输出核对页序。需要 OCR、书签或结构保真时逐项验证。 |
| Excel 编辑工作簿 | [openpyxl](https://openpyxl.readthedocs.io/en/stable/) · MIT。比较改前改后的单元格、样式和公式，另用适用的计算引擎验证重算。 |
| 可编辑 PowerPoint | [python-pptx](https://github.com/scanny/python-pptx) · [MIT](https://github.com/scanny/python-pptx/blob/master/LICENSE)。先在模板副本编辑，用实际应用打开并检查布局和可编辑性。 |

Anthropic 于 2026 年 11 月 6 日在上游仓库将这四项改为 Apache-2.0。上表固定到同时包含 Skill 与对应许可证的提交。 [上游授权变更](https://github.com/anthropics/skills/commit/2c5958ecac7cee2b583967a2c4981d0f4a75c579)
