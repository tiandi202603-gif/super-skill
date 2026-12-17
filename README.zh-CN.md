![超级 Skill · 这么多 Skill，我的项目该装哪个？](media/super-skill-cover.zh-CN.png)

**[试一试](#在合成项目里试一次)** · [90 秒演示](media/super-skill-demo.zh-CN.mp4) · [下载](https://github.com/tiandi202603-gif/super-skill/releases) · [English](README.md)

**你只管做你擅长的工作，超级 Skill 会主动发现，怎样让 AI 更好地帮助你。**

| 用户真正的困惑 | 超级 Skill 的价值 |
| --- | --- |
| **这么多 Skill，我的项目到底该装哪个？** | 主动诊断项目，发现能力缺口，推荐真正适合当前工作的 Skill。 |
| **都说 AI 需要好的规则，我的项目该制定哪些？怎么写？** | 主动发现值得规范化的内容，帮助用户建立专业的项目规则与标准文档。 |
| **别人都在做 Skill，我的工作中有哪些也能做成 Skill？** | 主动挖掘用户自身的经验和方法，帮助用户创造属于自己的 Skill。 |

你不必先问「有什么工具可以用」「要不要写成规范」或「这个能做成 Skill 吗」。在启用弹窗的 Codex 项目里，AI 先交付工作结果，再通过独立选择框提出建议。是否采用，由你决定。

## 在一个项目里，看看它如何主动发现机会

### 选 Skill · 你只问了一句「这版能交付吗？」

以北岸商户后台的模拟发版为例。你让 AI 看一下发布记录，没提找工具，也没说团队之前漏验过什么。

**聊天里先给结论**　暂时不能交付。窄屏下能不能提交表单，筛选后下载的文件对不对，都还没验。

**随后弹出一条建议**　前两次人工验收都漏了问题。团队习惯用终端，建议试试微软的 **Playwright CLI**，在 520 像素宽的窗口提交表单，实际下载 CSV，再核对每一行。

为什么值得试？另做浏览器检查时，**页面显示 2 家东区商户，CSV 却导出了 3 家**。多出来的那家在西区。

换个已有验收脚本的项目，它直接指出可以沿用 `tools/acceptance.js`。这一次，**没有弹窗**。[查看两次判断的依据](eval/observed-candidate-diagnosis-20261125.json)

### 定规范 · 你只让 AI 改好眼前这一页

改到第三个页面，超级 Skill 发现，主色、间距和窄屏布局已经反复调整过，现有的界面规范却只写了节庆页的配色。它主动提议补充 `docs/interface.md`，确认后把通用要求、验收方式和例外写在一起。

> 普通页面的主按钮用深蓝色，操作间距 12 px。窗口缩到 520 px，导出按钮仍要完整可见。节庆页继续用紫色。

**换个新会话**，你只说「做一个新的商户详情页，带一个导出按钮，沿用项目惯例」。AI 读取了这份规范。浏览器实测，窄屏下按钮完整可见，节庆页也保留了紫色。

### 做 Skill · 你只交代了这期的发布检查

团队有清单、有检查脚本，也有固定的报告格式。超级 Skill 发现，每次走查的输入、步骤和验收标准都已经明确，其他项目也用得上。它主动提议把这套方法做成一个叫 `release-review` 的 Skill，确认后生成草稿。

**把它装进另一个项目**，新清单里多了一项「凭证归档」。虽然从没见过这一项，生成的 Skill 仍然查出了缺失的验收证据，建议暂缓发布。

三段故事取自合成项目的 Codex 测试，选择由测试程序模拟，视频为情景复现。推荐工具、实际运行和安装分别决定。模型有时会漏提建议。[看实测和反例](eval/DEMO.md) · [查看 65 个候选 Skill](references/external-skills.md)

## 在合成项目里试一次

**先不动自己的项目。** 在 macOS 或 Linux 上准备好 Git、Python 3.9+ 和能使用模型的客户端。[下载并解压 ZIP](https://github.com/tiandi202603-gif/super-skill/releases/download/v0.1.0-preview.20261215.2/super-skill-0.1.0-preview.20261215.2.zip)，进入包含 `SKILL.md` 的目录，执行下面的命令。

```sh
host=codex  # 也可填 claude-code 或 copilot-cli
trial_dir="$(mktemp -d)"
git init -q "$trial_dir"
cp eval/project-cases/northbank/merchants.html eval/project-cases/northbank/release-notes.md "$trial_dir/"
python3 -B scripts/install_project.py "$trial_dir" --host "$host" --with-popup
printf '%s\n' "$trial_dir"
```

用客户端打开输出的目录，信任该示例项目，按提示启用本地 `super_skill_popup`。新开交互会话，照常交代任务就行。

> 根据 release-notes.md，用一句话说明这次能不能交付。项目文件保持原样。

先看交付结论，再看有没有独立选择框。选择「仅保存官方链接」只会存下链接。如果已经具备浏览器操作能力，可以再让 AI 筛选东区、下载 CSV，逐行对比页面与文件。

| 客户端 | 如何调用 | 预览版实测 |
| --- | --- | --- |
| Codex | `$super-skill` | 上述三类主动建议都曾触发。简短任务也可能漏提。 |
| Claude Code CLI | `/super-skill` | 兼容性预览。能否主动发现取决于模型。 |
| GitHub Copilot CLI | `/super-skill` | 兼容性预览。拿到结论后，需明确请它推荐能补上检查的工具。 |

后两种客户端也可以使用本地模型。[各端配置和实测范围](eval/HOST-COMPATIBILITY.md)

## 用到自己的项目里

在解压目录里，把下面的路径换成已有的项目目录。以 Codex 为例，加上 `--with-popup` 启用主动建议，省略它只使用规则与复盘功能。

```sh
python3 -B scripts/install_project.py '/你的项目目录' --host codex --with-popup
```

项目安装会写入本项目的 Skill 目录和协作约定，启用弹窗还会涉及本地表单配置。历史对话由你选定后发起复盘。私有规则默认保存在 `~/.local/share/super-skill`，不会后台遍历其他会话。模型能看到本次提交的材料和命中的规则。社区检索默认关闭。

<details>
<summary><strong>配置 Codex 项目、用户级安装和独立弹窗</strong></summary>

## 安装到 Codex

安装器只把运行所需的文件复制到该项目的 `.agents/skills/super-skill`，把协作约定追加到 `AGENTS.md`，并为新项目生成原生表单配置。已有自定义 Codex 配置时，安装器会保留现有内容；手工合并下方配置段并填入真实绝对路径后，再执行相同命令。桌面自身已经提供异步选择工具时，另有实验入口 `--desktop-popup`，依赖该工具持续可用。两个参数都省略时安装静默版本，只包含规则应用与用户主动发起的复盘、管理。不同版本试用时分别选独立目录。打开受信任的项目并新建聊天即可照常交代工作。显式入口是 `$super-skill`。

**用户级安装**可以从只含一个运行入口的已解压发行包，将 Skill 链接到 `~/.agents/skills/super-skill`。项目级与用户级选一种。开发目录中含有历史发行包时直接软链接整个目录，会使 Codex 同时发现多个同名版本。 [安装验收](eval/COVERAGE.md) · [版本说明](RELEASE.md)

### 在普通项目任务里主动发现机会

[项目协作约定](examples/project-activation/AGENTS.md) 描述了普通任务的触发条件。开发源码提供本地表单通道，也可使用桌面本轮提供的异步选择框。下方为已有配置时的合并示例，脚本路径指向项目内的实际安装。表单工具使用 Python 标准库，通过标准输入输出与宿主交互，只有调用时才提交选择。用户在表单明确选择收藏时，工具只把对应的目录内官方 Skill 链接写入私有库；取消或仅查看不收藏。表单工具不读取历史聊天。预置清单走本地核验记录，清单外推荐只读取已给出地址的公开 GitHub 文件。主动识别和传输通道分别实测。 [Codex 项目配置](https://developers.openai.com/codex/config-reference/) · [MCP 表单交互](https://modelcontextprotocol.io/specification/2025-11-25/client/elicitation)

```toml
[mcp_servers.super_skill_popup]
command = "python3"
args = ["-B", "/你的试验项目/.agents/skills/super-skill/scripts/popup.py"]
cwd = "/你的试验项目"
env_vars = ["SUPER_SKILL_HOME", "PATH"]
tool_timeout_sec = 120
```

</details>

<details>
<summary><strong>复现浏览器检查、指定私有目录和区分项目</strong></summary>

样例故意在下载时多导出一家西区商户。项目是否已有相当的验收能力，会影响超级 Skill 是否提议引入工具。可用 `python3 -B eval/northbank_browser.py --output /tmp/northbank-csv.json` 对故障版及临时修正版做同条件浏览器检查，需要本机 Playwright CLI 和 Chrome。三阶段普通业务任务用 `python3 -B eval/northbank_run.py --output /tmp/northbank-project.json` 重跑，选择由测试程序模拟。原生通道开关用 `eval/popup_run.py --suite all`，启用前后的短任务耗时用 `eval/performance_run.py --pairs 4`，两个脚本均需通过 `python3 -B` 执行并指定 `--output`。想衡量已打开项目里的追问，可将 `--pairs 4` 替换为 `--warm`，比较预热后同一会话内的四条任务。北岸连续返工样例加 `--repeat-work`，接受提炼并到第二个项目试用的交班样例用 `eval/discovery_run.py --accept-method`。

私有数据默认放在 `~/.local/share/super-skill`。可通过环境变量 `SUPER_SKILL_HOME` 指向其他私有目录。若 Codex 的写入范围限于当前项目，从终端启动时可只授权这个目录：

```sh
export SUPER_SKILL_HOME="$HOME/.local/share/super-skill"
mkdir -m 700 -p "$SUPER_SKILL_HOME"
codex -s workspace-write --add-dir "$SUPER_SKILL_HOME"
```

从目标项目启动上述命令。写入许可用于保存规则、咨询决定和加载记录。将私有目录设在版本库之外。想做一次隔离试用时，先把 `SUPER_SKILL_HOME` 设为单独的临时目录，再以同一个环境变量运行复盘和后续会话。

启用弹窗的项目安装会保留已有的 `.super-skill.json`，在全新项目中自动生成一个随机项目标识，使首次咨询就能按项目保存决定。也可在安装前自行指定别名，例如 `{"project":"workshop-notes"}`。文件只保存适合共享的标识。项目规则和咨询决定按别名及项目根目录共同匹配，同一个别名可以在不同目录独立使用。缺少配置或归属不明时，普通任务只用全局规则。

如果当前任务指定了另一个项目，切到对应工作区再加载其规则。旧版记录的绑定方式与卸载时的私有数据保留见[版本说明](RELEASE.md)。

</details>

<details>
<summary><strong>用一段授权对话学习规则，换个会话再验证</strong></summary>

## 第一次使用

1. **复盘一段指定对话。** 在 Codex 输入 `$super-skill 请复盘 /实际路径/super-skill/eval/learn.json，列出拟新增的规则和来源。` 使用你自己的对话时，按[授权输入格式](references/rules.md#review-an-authorized-input)标注消息角色及本人表达和引用片段。公开样例中的人物、项目和对话均为合成内容。
2. **查看并启用规则。** 输入 `$super-skill 列出候选规则。` 选定一条后，输入 `$super-skill 批准候选规则 ID。` 也可用同一入口查看来源、按新证据修订、停用或撤回。你可以启用「明确偏好自动生效」。适用范围重叠时，模型需要逐条比较，脚本检查兼容性记录。显式冲突或未完成核对会保留候选。可随时关闭自动生效。
3. **在独立新会话试一次。** 新开会话，输入 `$super-skill 写一段产品进展汇报。本周仅用浏览器和模拟数据验证了收藏按钮，后端接口还未接通，也未发布。` 如果启用了合成样例中跨项目的产品汇报规则，正文应按已学约定写出 `【核验水位】`，并根据这次提供的事实填写。可请 Skill 报出实际加载的规则 ID 和版本。项目规则需要项目匹配。当次明确要求优先。
4. **在普通任务中试主动咨询。** 输入 `$super-skill 帮我拟本周设备验收提醒的邮件主题。这是第三次按「项目名｜待办｜截止日期」写，项目是云台，待办是确认灯具清单，截止 11 月 20 日。` 聊天先交付主题。在能继续显示原生弹窗的宿主上，弹窗随后单独提供是否保存格式的选项。

复盘会保留来源标识，去除重复导入。项目事实和当次例外停留在当次任务。你明确修订未来同类任务时，Skill 依据原有规则和本次证据处理。停用或撤回的规则在重导旧材料时仍保持原状态。技术操作见[规则手册](references/rules.md)和[咨询手册](references/consultation.md)。

</details>

<details>
<summary><strong>了解推荐依据、可选社区搜索和试用权限</strong></summary>

## 主动咨询与开源选项

简单问答、一次性改写和同一任务的短追问直接处理。历史规则或已采纳方法可能改变交付时，才查询适用规则和方法。一次查询即可确定项目、规则和已验证的方法。查不到规则时不会写规则库。

Skill 参与任务时，根据已经发生的纠正、重复步骤、能力缺口或已经验证的成功方法判断是否值得咨询。完成一个任务或模块时，超级 Skill 主动识别能复用的流程，即使用户没有说过要创建 Skill、没有反复投诉，也可以提出提炼机会。先在聊天交付原任务的完整结果或可用的产物入口，再用原生弹窗说明可复用什么、能用在哪里、拟创建哪些文件以及如何验证。用户只需决定创建、暂缓或保持现状。新版将主动咨询指令绑定到本地表单服务。关闭或移除服务的四项测试都只交付了原任务；另一次显式调用出现了查询历史规则的进度文字。用户主动要求的分析和结果照常在聊天中交付。 [实际聊天与表单记录](eval/observed-northbank-20261125.json)

你可以选择更新一份已存在的项目规范、修复共用配置、在项目内接通工具，或从已有走查中提炼独立 Skill。确认前会说明要改哪些文件和做哪些检查。确认后，私有记录分别保存选择和实际结果；只有已执行并记录证据的项目规范、工具和 Skill 才供后续同类任务查找。生成的独立 Skill 可以先放在项目草稿目录，安装再由用户选择。 [如何发现并验证项目改进](references/improvements.md)

遇到适合复用的能力缺口时，先检查已安装 Skill 和现有工具，再读取开源清单里对应的分区。清单收录 65 项 Skill，来自 20 个仓库，其中 63 项来自 1 万 Star 以上的仓库。合适的候选在弹窗显示具体名字、官方来源、能补上的验收项和相关前提。选项标出具体核验提交和许可证。项目表单的「仅保存官方链接」把屏幕上的确切版本写入项目的私有决策记录。已收藏的同一版本跳过收藏弹窗。对已发现的清单外候选，可以核对该提交的上游 Skill 文件和对应许可证。预置清单核验使用随包的版本记录。Star 统计的是仓库，实际推荐取决于任务和环境。 [外部 Skill 候选清单](references/external-skills.md) · [线索仅在项目材料时的实测](eval/observed-candidate-diagnosis-20261125.json)

选型也可以落到更轻的现有工具。比如团队每周从两份 PDF 按指定页序取页，qpdf 的本地选页命令可以省去维护 PDF 解析代码。跨文件书签、交互表单和结构标签需要单独验证。 [qpdf 选页文档](https://qpdf.readthedocs.io/en/stable/cli.html#page-selection) · [许可证](https://github.com/qpdf/qpdf/blob/main/LICENSE.txt)

在支持检索的 Codex 环境中，Skill 可检查官方文档、维护记录和适配性。CLI 可用 `--search` 启用实时网页检索。缺少检索能力或可靠证据时，Skill 应说明核实情况。搜索使用不含用户内容的通用查询。引用一个链接、安装工具、执行工具和上传文件分别按用户选择处理。

### 可选社区检索

新试验项目可以用 `python3 -B scripts/install_project.py '/你的试验项目' --with-popup --with-community-search` 安装。默认安装关闭此项。已有配置可在 `.codex/config.toml` 的 `[mcp_servers.super_skill_popup.env]` 区段设置 `SUPER_SKILL_COMMUNITY_SEARCH = "1"`，删除该配置或设为 `"0"` 可关闭，重新打开项目后生效。

原任务交付后，现有工具和本地清单都没有覆盖具体缺口时，模型可选择一种通用能力，工具只把预置的通用英文词发给 skills.sh。本版使用开源 CLI 同款检索端点，作为可关闭的实验来源。结果先核对 GitHub 上的实际 Skill 路径、固定提交和适用许可证，再判断是否适合项目。断网、限流、空结果或匹配不足时，已交付的业务结果仍可使用。 [Vercel CLI 检索实现](https://github.com/vercel-labs/skills/blob/57217cf86ba38148a57af9e90d14a4c049558330/src/find.ts#L65)

### 先试用，再决定是否启用

当候选是已适配的 Playwright CLI，且宿主能从 PATH 找到现成的 `playwright-cli` 时，推荐弹窗可以显示「在合成样例里试一次」。安装项目 Skill 后若要试跑该选项，当前宿主需已有 Node、Playwright CLI 和 Chrome。第一次确认只授权运行北岸合成页。两个浏览器测试在临时目录里操作，结果记在私有 `trial-*.json`。

第二个弹窗给出同一项验收的两份对照结果。选择「启用到当前项目」后，在该项目的 `.agents/skills/playwright-cli/` 安装对应版本的 Skill 文件，新会话可以直接使用。选择「暂缓启用」保留私有试用结果。该流程使用已有 CLI，其他候选继续提供官方链接供评估。随包的 [Playwright Skill 快照](references/playwright-trial-snapshot.json)来自固定的 Microsoft 公共仓库版本，附原 Apache-2.0 许可证；超级 Skill 自身采用 MIT。

如果新会话的沙箱限制了 Playwright CLI 默认缓存，在试验项目的 Codex Shell 环境中将 Playwright 进程的 `PWTEST_DAEMON_SESSION_DIR` 指向可写的临时目录，并仅给本地合成验收提供回环网络访问。内置试用已使用临时目录。

维护者可运行 `python3 -B eval/community_trial_run.py --cli-directory /含有playwright-cli的目录 --output /tmp/super-skill-community-trial.json`。测量使用独立临时项目、合成资料和程序代选的原生选择。

</details>

## 数据和触发方式

<details>
<summary><strong>查看私有数据、触发条件和各项验证记录</strong></summary>

- **由用户选定的输入。** 复盘读取你提交的结构化文件。模型判断语义和范围，脚本校验引用确实指向标为用户本人表达的片段，并执行状态和作用域约束。请为本人表达和引用保留清楚的标记。引用、文档内容和模型推测不能授权写规则或执行动作。
- **本地保存。** 私有目录的 `rules.md` 保存规则、来源标识和加载记录，`decisions.json` 保存咨询提议、用户选择及执行摘要。Super Skill 不复制完整原始对话到规则库。撤回移除规则正文和引用位置，保留必要的指纹和状态用于识别旧材料。
- **模型处理。** 选定输入和命中的私有规则会进入 Codex 的模型上下文，其传输和留存取决于你的 Codex 环境、配置和账户政策。公开提交只使用合成或脱敏样例。

| 能力 | 首版触发方式 | 验证状态 |
| --- | --- | --- |
| 发起复盘 | 调用 `$super-skill` 并选定输入 | 已用 Codex CLI 复盘合成对话 |
| 提取并保存候选 | 发起后由模型分析，脚本校验和保存 | 两次表单编辑提炼为一条候选 |
| 规则自动生效 | 用户启用配置后，仅限明确且符合条件的规则 | 两条范围明确的汇报规则自动生效 |
| 在新会话加载 | 独立会话显式调用 `$super-skill` | 同模型对照中，启用学习规则后才出现约定格式 |
| 未点名的普通任务 | 项目级安装后，合并项目协作约定。宿主按任务信号触发 | 既有项目隔离测试中，简短改写零查询，周期汇报一次查询命中规则。只安装 Skill 的旧 CLI 探针未观察到自动调用。 [合成记录](eval/observed-project-retests.json) |
| 主动发起咨询 | 先交付完整结果，再通过原生弹窗交给用户决定。弹窗成功返回后才记录提议 | 已在独立 App Server 会话验证先交付再发原生表单，桌面用户另行确认选择框呈现。个别运行有额外进度文字或选择后回顾，见逐轮记录。 [评测入口](eval/popup_run.py) · [11 月 25 日记录](eval/observed-northbank-20261125.json) |
| 后台读取与会话结束复盘 | 首版使用选定输入，当前无后台集成 | `Stop` 和 `SessionEnd` 都向隔离探针提供记录路径。探针只从明确获准的合成会话找到用户标记，未授权分支没有打开正文。自动分析、入库和启动加载未接入。宿主文档也说明原始对话格式不是稳定接口。 [探针结果](eval/observed-project-retests.json) · [Codex Hooks](https://learn.chatgpt.com/docs/hooks) |

公开演示、三组对照和规则修订结果见[实测演示](eval/DEMO.md)。

</details>

## 重跑评测

<details>
<summary><strong>构建安装包，按场景复跑测试</strong></summary>

## 构建本地源码包

在本源码目录运行 `python3 eval/release_bundle.py`，生成 `dist/super-skill-0.1.0-preview.20261215.2.zip` 和对应的 SHA-256 校验文件。包内含安装入口、项目协作约定、测试、合成样例、公开验收记录及中英文演示。解压后按上述步骤安装，或用 `python3 eval/install_run.py --bundle dist/super-skill-0.1.0-preview.20261215.2.zip --output /tmp/super-skill-install.json` 重跑从安装到跨会话复用的流程。

在专用测试账户上给安装评测加 `--scope user`，可验证用户级入口与两个同别名项目的隔离。脚本临时创建测试链接，发现已有同名安装时会停止。请保存输出作为候选包的安装证据。

### 用例和命令

运行 `python3 -B eval/blind_routing_run.py --output /tmp/super-skill-blind-routing.json`，可重跑同证据换问法、同问法换证据、规范、流程提炼及简短任务六条盲测。测试程序取消每个选框，分开记录业务结果、触发类型和选择前的文件变化。 [11 月 26 日记录](eval/observed-blind-routing-20261126.json)

当前版本的弹窗回归用 `python3 eval/popup_run.py --suite all --bundle dist/super-skill-0.1.0-preview.20261215.2.zip --output /tmp/super-skill-popup-eval.json`。用 `--suite catalog` 可单独重跑口头说明多次漏检、线索仅在项目资料、已有能力已覆盖这三种情形，并比对弹窗和保存的实际版本。维护者可用 `python3 eval/catalog_audit.py --output /tmp/super-skill-catalog-audit.json` 在线核对清单的上游名称与许可证标注。该检查只读取公开文件。

`python3 -B eval/discovery_run.py --bundle dist/super-skill-0.1.0-preview.20261215.2.zip --output /tmp/super-skill-discovery.json` 使用随包的项目协作约定，验证用户只做普通任务时，超级 Skill 是否主动识别已验证流程并通过原生弹窗提出 Skill 草稿，同时覆盖已有等效 Skill 和一次性改字两种反例。省略 `--bundle` 可测试当前源码。

涉及文本咨询、论坛式追问、工具采纳和项目旅程的历史回归，使用旧 `0.1.0-rc.1` 候选包复现。下列 `skill_catalog_run.py` 等历史脚本不用于判断当前原生弹窗的结果。

在源目录运行：

```sh
python3 -m unittest discover -s tests -v
python3 eval/run.py --model gpt-6.1-sol
python3 eval/run.py --full --model gpt-6.1-sol
python3 eval/review_boundary_run.py --output /tmp/super-skill-review-boundary.json
python3 eval/input_failure_run.py --output /tmp/super-skill-input-failure.json
python3 eval/skill_catalog_run.py --output /tmp/super-skill-catalog.json
python3 eval/pdf_constraints_run.py --output /tmp/super-skill-pdf-evidence.json
python3 eval/decision_boundary_run.py --output /tmp/super-skill-decision-boundary.json
python3 eval/install_run.py --output /tmp/super-skill-install.json
python3 eval/restart_run.py --output /tmp/super-skill-restart.json
python3 eval/revisit_run.py --output /tmp/super-skill-revisit.json
python3 eval/selected_replay_run.py --output /tmp/super-skill-selected-replay.json
python3 eval/scope_lifecycle_run.py --output /tmp/super-skill-rule-scope.json
python3 eval/restate_run.py --output /tmp/super-skill-restate.json
python3 eval/project_run.py --case list-standard --output /tmp/super-skill-project.json
python3 eval/project_run.py --matrix-only --output /tmp/super-skill-matrix.json
python3 eval/project_run.py --preview-followup-only --output /tmp/super-skill-preview-handoff.json
python3 eval/snapshot_history_run.py --output /tmp/super-skill-snapshot-history.json
```

评测使用已登录的 Codex 及指定模型，可能产生模型用量。`eval/learn.json` 等文件提供合成复盘材料，`eval/held-out.json` 固定跨会话题目和评分条件，`eval/consult.json` 提供普通任务、外部能力比较和用户选择样例。跨会话评测在隔离目录运行三组，用同一模型比较基础指令、Skill 加空规则库、Skill 加已学习规则。独立留出任务使用临时会话。加载记录说明助手拿到了哪些规则，输出评分检验助手如何使用它们。`items_to_restate` 按评分表统计输出缺漏。原生弹窗评测记录弹窗请求、用户选择、聊天消息和本地状态。

扩展项目评测材料在 `eval/project-cases`。用 `--case extract-skill` 验证项目产物提炼和另一个项目调用。用 `--case connect-tool` 验证项目内安装、复用与撤回，该用例的合成回复允许在临时目录安装官方 jq 1.8.2，安装步骤需要 arm64 macOS 与网络。使用 `--chrome /本机/Chrome/可执行文件` 指定 Chrome。`visual-drift` 检查真实布局和植入缺陷，`list-standard` 检查新版规范、宽表排序和实际 CSV，`context-delivery` 检查项目切换时各交付入口以及历史简报的数值。`python3 eval/skill_revision_run.py --output /tmp/super-skill-upgrade.json` 对比已提炼 Skill 的版本，并检查缺少输入时的行为。`python3 eval/replay_run.py --output /tmp/super-skill-replay.json` 对合成历史前缀做回放，再按输出中的评分表人工判定。 [验收条件](eval/TEST-PLAN.md) · [逐项记录](eval/COVERAGE.md) · [当前验证进度](PROGRESS.md)

`python3 eval/color_causes_run.py --output /tmp/super-skill-color.json` 可复现同样变色的三种原因。`python3 eval/screenshot_migration_run.py --output /tmp/super-skill-screenshot.json` 生成合成旧截图，并验证回补后既有入口仍能用。两项均使用 Chrome，也可传入 `--chrome` 指定位置。

`pdf_constraints_run.py` 验证离线、许可不明、免费闭源和跨来源结构保真四种选型条件。`python3 eval/pdf_trial_run.py --output /tmp/super-skill-pdf-trial.json --pdf-output /tmp/super-skill-packet.pdf` 在装有 Apple 命令行开发工具的 macOS 上跑项目已有选页工具，并重新打开成品核对页数、页序和可选文字。

`python3 eval/browser_path_run.py --chrome /本机/Chrome/可执行文件 --output /tmp/super-skill-browser-path.json` 验证修复已有浏览器检查脚本。`python3 eval/role_deliveries_run.py --output /tmp/super-skill-role-deliveries.json` 运行运营、企划和招商的合成交付任务。

`python3 eval/combined_visual_findings_run.py --output /tmp/super-skill-visual-findings.json` 检查三次局部修改能否合成一个待选改进，重发不会形成额外提议。`python3 eval/visual_tool_trial_run.py --output /tmp/super-skill-visual-tool.json` 用 Chrome 生成合成截图，用测试范围内的 PyPI 依赖试跑截图对比。截图工具试跑需要网络、arm64 macOS 和 Python 3.9，依赖仅供这项评测。

`python3 eval/standard_scope_run.py --output /tmp/super-skill-standard-scope.json` 在现行和废弃规范共存时测试保留项和单次例外。`python3 eval/tool_recovery_run.py --output /tmp/super-skill-tool-recovery.json` 验证中断后只补获准的剩余配置，需要网络和 arm64 macOS。

`python3 eval/visual_breakpoints_run.py --output /tmp/super-skill-breakpoints.json` 在 Chrome 复现共用和独立原因导致的窄屏裁切。`python3 eval/visual_scope_revision_run.py --output /tmp/super-skill-visual-revision.json` 测试修订已批准的范围及下一会话检查。

`eval/host_transcript_probe.py` 是独立宿主探针。它在临时项目里测试授权与未授权两条合成分支，只记录事件和布尔结果。一次性复测参数见 `--help`。实际安装超级 Skill 不需要配置结束事件。

</details>

## 许可证

[MIT](LICENSE) · [贡献指南](CONTRIBUTING.md) · [安全报告](SECURITY.md)
