# 外部 Skill 候选清单

共 **65 项 Skill、20 个上游仓库**，其中 **63 项**来自 GitHub 1 万 Star 以上的仓库。每项链接指向上游的 `SKILL.md` 和适用许可证。项目推荐弹窗使用 2026-11-25 核验过的固定提交，[提交记录](catalog-commits.json)补全了清单中的分支链接。GitHub Star 统计的是整个仓库，同仓库的条目共用这个数字。

先检查已安装 Skill 和现有工具，再按当前痛点读取下表对应分区。匹配到能补上验收缺口的候选时，在原生弹窗给出名字、官方来源、用途和前提。需要跨分区时只读取相关分区。仓库热度用于筛选，框架、依赖、权限和当前验收项决定实际推荐。现有做法足够时直接沿用。

| 分区 | 条目 | 常见任务 |
| --- | ---: | --- |
| [工程开发与协作](external-skills-engineering.md) | 14 | 需求澄清、架构、代码修改、回归、流水线、长任务接续 |
| [UI 设计和前端实现](external-skills-frontend.md) | 10 | 颜色、字体、同类页面视觉不一致、设计系统、布局、组件、动效 |
| [浏览器验收与运行诊断](external-skills-browser.md) | 10 | 表单、下载、窄屏、性能、无障碍、验收用例、Actions 耗时 |
| [文档、图解和知识库](external-skills-documents.md) | 10 | Word、PDF、Excel、PPT、英文稿、流程图、Obsidian |
| [产品发现、规划与发布](external-skills-product.md) | 11 | PRD、访谈、需求归并、优先级、路线图、竞品、发布 |
| [数据分析、指标与增长](external-skills-data.md) | 10 | SQL、留存、实验、仪表盘、埋点、SEO、新用户引导 |

## 社区采用度快照

Star 使用 2026-11-16 的 GitHub 仓库 API 快照，最近推送日期按 UTC。高星用于建立候选池。两个较低星的专项候选覆盖可访问性检查和可维护的 Mermaid 源图。

| 仓库 | Star | 最近推送 | 收录项 |
| --- | ---: | --- | ---: |
| [mattpocock/skills](https://github.com/mattpocock/skills) | 325,455 | 2026-11-13 | 3 |
| [obra/superpowers](https://github.com/obra/superpowers) | 318,228 | 2026-11-03 | 5 |
| [anthropics/skills](https://github.com/anthropics/skills) | 195,565 | 2026-11-14 | 7 |
| [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) | 191,676 | 2026-10-29 | 1 |
| [nextlevelbuilder/ui-ux-pro-max-skill](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) | 150,128 | 2026-11-16 | 1 |
| [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) | 118,082 | 2026-11-14 | 5 |
| [pbakaus/impeccable](https://github.com/pbakaus/impeccable) | 110,977 | 2026-11-16 | 1 |
| [blader/humanizer](https://github.com/blader/humanizer) | 69,624 | 2026-11-10 | 1 |
| [cathrynlavery/diagram-design](https://github.com/cathrynlavery/diagram-design) | 67,483 | 2026-11-12 | 1 |
| [coreyhaines31/marketingskills](https://github.com/coreyhaines31/marketingskills) | 60,662 | 2026-11-11 | 7 |
| [emilkowalski/skills](https://github.com/emilkowalski/skills) | 57,303 | 2026-11-15 | 3 |
| [ChromeDevTools/chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp) | 57,291 | 2026-11-16 | 4 |
| [obsidianmd/obsidian-skills](https://github.com/obsidianmd/obsidian-skills) | 52,874 | 2026-11-11 | 3 |
| [github/awesome-copilot](https://github.com/github/awesome-copilot) | 41,205 | 2026-11-16 | 2 |
| [vercel-labs/agent-skills](https://github.com/vercel-labs/agent-skills) | 34,153 | 2026-11-12 | 2 |
| [OthmanAdi/planning-with-files](https://github.com/OthmanAdi/planning-with-files) | 28,086 | 2026-11-11 | 1 |
| [phuryn/pm-skills](https://github.com/phuryn/pm-skills) | 28,030 | 2026-11-08 | 15 |
| [microsoft/playwright-cli](https://github.com/microsoft/playwright-cli) | 15,228 | 2026-11-11 | 1 |
| [addyosmani/web-quality-skills](https://github.com/addyosmani/web-quality-skills) | 3,093 | 2026-08-24 | 1 |
| [softaworks/agent-toolkit](https://github.com/softaworks/agent-toolkit) | 2,690 | 2026-03-05 | 1 |

更新条目时核对：上游 `SKILL.md` 是否仍有效、许可证是否覆盖该文件、关键依赖和数据范围是否变化。在当前环境安装、执行上游代码和传送用户材料，分别由当次授权决定。
