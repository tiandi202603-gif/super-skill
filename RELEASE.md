# Super Skill 0.1.0-preview.20261215.2

This preview adds account-free Ollama setup instructions for Claude Code CLI and GitHub Copilot CLI. Recommendation tools point to the relevant local catalog before requesting approval. Unverified sources are rejected and return the relevant catalog path for retry. The form uses the catalog's maintained conditions for listed Skills. [Local-model acceptance and client limits](eval/HOST-COMPATIBILITY.md)

The Linux checks use Ubuntu 24.04 to keep testing on Python 3.9. The initial build could not start the tests on Ubuntu 26.04.

Run `shasum -a 256 -c super-skill-0.1.0-preview.20261215.2.zip.sha256` beside the downloaded ZIP.

## December 14 preview (0.1.0-preview.20261214)

This preview adds project installers for Claude Code CLI and GitHub Copilot CLI. All three clients share the rule and decision tools. Copilot CLI uses the native decision form on explicit request. See the [compatibility checks and setup](eval/HOST-COMPATIBILITY.md) for test coverage by client.

Run `shasum -a 256 -c super-skill-0.1.0-preview.20261214.zip.sha256` beside the downloaded ZIP. The archive includes a file-by-file manifest.

## December 2 preview (0.1.0-preview.20261202)

This preview adds an English project homepage, a complete Simplified Chinese guide, and two 90-second walkthroughs. The recommendation form accepts a longer description of test coverage and identifies the specific field if it rejects an argument. The walkthrough uses synthetic projects and covers selecting a skill for a test gap, updating a UI guide, and reusing a release review as a skill in another project.

[English quickstart](README.md) · [简体中文](README.zh-CN.md) · [English demo](media/super-skill-demo.en.mp4) · [中文演示](media/super-skill-demo.zh-CN.mp4)

Run `shasum -a 256 -c super-skill-0.1.0-preview.20261202.zip.sha256` beside the downloaded ZIP. The archive includes a file-by-file manifest.

## 11 月 26 日开发预览（0.1.0-preview.20261126）

11 月 26 日的开发预览用于本地隔离试用。由项目安装器复制单一运行入口，支持原生表单和静默安装。可从源码目录执行 `python3 -B scripts/install_project.py /你的测试项目 --with-popup`。重新打开受信任的测试项目后，显式入口为 `$super-skill`。 [安装与三阶段试用](README.md)

本版试验使用 Codex App Server 的临时会话、桌面选择框和真实浏览器。主动触发、实际用户选择、执行副作用和跨项目复用分别判定。见[可读的合成项目记录](eval/DEMO.md)和[逐轮输出与计时](eval/observed-northbank-20261125.json)。

上一预览验证了从已读项目材料判断验收缺口。在三个独立合成会话中，返工线索分别来自用户请求、项目材料，以及已有工具已覆盖的反例。前两个会话先交付，再弹窗推荐 Playwright CLI，模拟收藏后保存了弹窗同一提交。已有工具覆盖时，助手直接给出可沿用的检查，无推荐弹窗。预置清单的 65 项已逐条核验。另用已知地址的 Find Skills 验证清单外来源和同版本去重。 [逐轮记录](eval/observed-candidate-diagnosis-20261125.json)

本次预览增加了可关闭的社区检索。现有工具和本地清单均未填补缺口时，向 skills.sh 查询预置的通用能力词，并从公开 GitHub 资料核验返回候选。Playwright CLI 支持两次原生选择，先在合成目录跑对照，再决定是否把固定版本的 Skill 启用到当前项目。 [社区检索和试用记录](eval/observed-community-trial-20261125.json)

本地构建产物为 `super-skill-0.1.0-preview.20261126.zip`。可在压缩包所在目录运行 `shasum -a 256 -c super-skill-0.1.0-preview.20261126.zip.sha256` 核对文件。

六个隔离的新会话覆盖换问法、换证据、新项目内规范和流程提炼以及一次性短任务。都匹配预先固定的触发类型，且试验取消各次选择，项目文件无变化。同模型预热后的四组短任务，无安装中位数 2.68 秒，启用后 2.56 秒。两组短任务均零额外工具调用。样本用于确认短任务路径。 [盲测与计时记录](eval/observed-blind-routing-20261126.json)

## 0.1.0-rc.3 历史档案

该历史候选版的入口为 `$super-skill`。使用已登录的 Codex 和 Python 3.9+。主动咨询需要能在原任务交付后显示原生用户输入的宿主。按 [README](README.md) 安装。

**rc.3 发布状态**：该构建用于本地试用和验收。隔离宿主关闭原生选择时，普通任务和显式调用均有聊天回退。两个启用弹窗的邮件用例仍有额外的查规则提示。修复后需复测主动咨询，并确认桌面真实弹窗显示，再发布。 [验收记录](eval/observed-rc3-release.json)

## 下载与验收

- `super-skill-0.1.0-rc.3.zip` 是 rc.3 源码包。在其所在目录运行 `shasum -a 256 -c super-skill-0.1.0-rc.3.zip.sha256` 核对下载。包内 `RELEASE-MANIFEST.json` 记录版本和各文件的 SHA-256。
- 普通任务直接处理。需要规则或已采纳方法时，合并成一次本地查询。查空保持只读。已采纳方法的目标失效时，查询提示不可用并保留历史选择。
- 原任务先交付，主动咨询走原生弹窗。外部推荐使用实际 Skill 文件和对应许可证，采用范围由用户选择。[候选清单](references/external-skills.md)
- 补齐从普通项目任务主动发现独立 Skill 草稿的流程，随包提供 [项目协作约定](examples/project-activation/AGENTS.md) 和可直接针对该 ZIP 运行的 [发现评测](eval/discovery_run.py)。以前的 rc.2 ZIP 和记录仍对应当时的候选版本。
- 源码包含贡献和安全报告说明，以及 GitHub Actions 源码回归配置。GitHub 托管运行和仓库私密报告入口在建库后验证。宿主评测单独运行，详见 [README](README.zh-CN.md#重跑评测)。
- `super-skill-candidate.zip` 和 `release-verification.json` 对应旧版 0.1.0-rc.1 的文本咨询和当时的验收。历史用例见[用例验证记录](eval/COVERAGE.md)。后台自动复盘仍需要宿主集成。

## 开发预览的升级与卸载

安装器将运行文件复制进指定项目。不同配置先在新试验目录验证。升级已有项目时先比对和备份其本地修改，再用新版本建立运行目录；保留仓库之外的私有数据。结束试用后可移除项目安装目录、安装器追加在 `AGENTS.md` 的标记区块以及该项目的 `[mcp_servers.super_skill_popup]` 配置段。新建项目还会有一个只含随机标识的 `.super-skill.json`。保留原标识可以在同一目录重新安装后继续使用项目规则；永久结束试用时可一并移除安装器生成的标识文件。

## 历史链接安装的升级、回退与卸载

1. 关闭正在使用 Skill 的会话。先备份私有目录，默认是 `~/.local/share/super-skill`，或者你配置的 `SUPER_SKILL_HOME`。备份保存在仓库外，并保持私有访问权限。保留旧源码目录用于回退。
2. 验证新包，解压到另一个目录。确认现有 `super-skill` 安装入口是符号链接后，将它重新指向包含新 `SKILL.md` 的目录。项目级入口位于 `.agents/skills/super-skill`，用户级入口位于 `~/.agents/skills/super-skill`。新开聊天用 `$super-skill` 查询规则。需要回退时，把链接指回旧源码，再恢复对应的私有库备份。
3. 旧版只有项目别名的记录仍可查阅。进入原项目并核对配置后，明确告诉 `$super-skill` 要绑定哪些旧规则或旧提议。规则和提议可分别用 `rules.py bind-project ID` 和 `decisions.py bind-project ID` 恢复在该目录中的查询，记录保留原 ID。已经绑定的项目移动到新目录时，先核对旧记录，在新目录重新保存适用规则和提议。
4. 卸载时只移除实际安装位置的符号链接，重开 Codex。保留私有目录即可保留规则、决定与审计历史。项目内按以往授权产生的文档、工具或独立 Skill 随项目保留，按各自的使用范围管理。
