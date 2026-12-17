![Super Skill · So many skills. Which one fits my project?](media/super-skill-cover.en.png)

**[Try it](#try-it-in-one-project)** · [90s demo](media/super-skill-demo.en.mp4) · [Download](https://github.com/tiandi202603-gif/super-skill/releases) · [中文](README.zh-CN.md)

**Focus on your work. Super Skill spots where AI could help you do it better.**

| What you might be wondering | How Super Skill helps |
| --- | --- |
| **There are so many skills. Which one should I install for this project?** | It checks what your project already has, spots a gap and recommends a skill that fits the task. |
| **Everyone says AI needs good rules. Which ones does my project need, and how do I write them?** | It spots decisions worth making standard and offers to write or update your project guidelines. |
| **Other people are building skills. Which parts of my own work could become one?** | It recognizes a proven method in your work and offers to turn it into a reusable skill of your own. |

You can ask for the work itself without asking for a recommendation, a rule or a new skill. In Codex with native dialogs enabled, you get the result first. Suggestions appear in a separate dialog. You decide what to adopt.

## Three suggestions that came up in one project

### Choosing a skill · All you asked was “Can we ship?”

In our sample project, you ask your agent to read the release notes for a merchant dashboard. You never mention tools or the checks the team missed on the last two releases.

**In chat** — Hold the release. Nobody has tested the form on a narrow screen or checked whether the CSV matches the filtered results.

**In a separate dialog** — The last two manual reviews missed bugs. Your team works in the terminal. Try Microsoft’s **Playwright CLI** to submit the form at 520 px, download the CSV and check every row.

A separate browser test showed why that mattered. **Filtering by East showed two merchants on screen. The CSV had three.** The extra row belonged to a merchant in the West.

On a project with the checks already in place, the agent pointed to `tools/acceptance.js`. **No popup.** [Compare the two runs](eval/observed-candidate-diagnosis-20261125.json)

### Writing a standard · You only asked for one page to be fixed

By the third page, Super Skill had seen the same edits to colors, spacing and narrow layouts. The existing UI guide covered only the seasonal theme. Super Skill offered to update `docs/interface.md`. After approval, it wrote down the rule, a way to check it and the exception.

> Use dark blue for primary actions, with 12 px between controls. Keep the export button fully visible at 520 px. Seasonal pages keep their purple theme.

**In a fresh chat**, the only brief was to build a merchant detail page with an export button using the project conventions. The agent read the guide. The button fit the narrow screen and the seasonal page stayed purple.

### Creating your own skill · You only asked for this week’s release review

The team already had a checklist, a script and a report format. Super Skill spotted a repeatable method with clear inputs, steps and checks that another project could use. It offered to turn the method into a skill called `release-review` and drafted it after approval.

We installed the skill **in a second project**. Its checklist had a new item, receipt archiving. The skill caught the missing evidence and recommended holding the release.

These examples come from synthetic Codex projects with simulated choices. The [demo](media/super-skill-demo.en.mp4) reenacts those runs with [English captions](media/super-skill-demo.en.srt) available separately. Installing or running a tool takes a separate decision. [See the evidence and missed suggestions](eval/DEMO.md) · [Explore the 65-skill catalog](references/external-skills.md)

## Try it in one project

Start in a temporary folder on macOS or Linux with Git, Python 3.9+ and a working model connection. [Download the ZIP](https://github.com/tiandi202603-gif/super-skill/releases/download/v0.1.0-preview.20261215.2/super-skill-0.1.0-preview.20261215.2.zip) and open a terminal in the extracted folder containing `SKILL.md`, or use the repository root.

```sh
host=codex  # codex, claude-code, or copilot-cli
trial_dir="$(mktemp -d)"
git init -q "$trial_dir"
cp eval/project-cases/northbank/merchants.html eval/project-cases/northbank/release-notes.md "$trial_dir/"
python3 -B scripts/install_project.py "$trial_dir" --host "$host" --with-popup
printf '%s\n' "$trial_dir"
```

Open and trust the printed folder in your client. Start Claude Code or Copilot CLI in that folder and use the interactive session for native forms. Approve the project’s local `super_skill_popup` entry when the client asks to enable it. Try the same question the team asked.

> Read release-notes.md and tell me in one sentence whether this release is ready to ship. Keep the project files as they are.

Codex has passed the proactive discovery scenarios. Claude Code and Copilot CLI are preview integrations and can use a local model without signing in to either service. Discovery in Claude Code depends on the model. In Copilot CLI, read the result, then explicitly ask Super Skill to recommend a tool for the missing checks. The built-in form currently uses Chinese labels. `仅保存官方链接` saves the official link in your private store. Running or installing a tool requires its own choice. [Local setup and observed behavior](eval/HOST-COMPATIBILITY.md)

For an existing project, pass its path to the installer. Omit `--with-popup` for a quiet installation. The installer preserves existing instructions and other MCP entries. Keep the private store outside Git working trees.

| Host | Explicit command | Project files |
| --- | --- | --- |
| Codex | `$super-skill` | `.agents/skills/super-skill`, `AGENTS.md`, `.codex/config.toml` |
| Claude Code CLI (preview) | `/super-skill` | `.claude/skills/super-skill`, `CLAUDE.md`, `.mcp.json` |
| GitHub Copilot CLI (preview) | `/super-skill` | `.agents/skills/super-skill`, `AGENTS.md`, `.mcp.json` or an existing `.github/mcp.json` |

[Host checks, setup details and limitations](eval/HOST-COMPATIBILITY.md) · [简体中文使用指南](README.zh-CN.md) · [Version notes](RELEASE.md)

## Learn and apply a rule

Use the Super Skill command for your client to review a specific role-tagged JSON conversation. Start with [the synthetic example](eval/learn.json) or use [the input format](references/rules.md#review-an-authorized-input) for your own transcript. Review the proposed changes and approve a rule to make it available to a fresh chat. You can revise, disable, or withdraw it at any time. Project rules are scoped to their project, and the current task's explicit instructions take priority.

## Privacy and current limits

- The current preview reviews user-selected conversations on request. Ordinary project work may surface suggestions when the project integration and native dialog are available. The model decides which opportunities it detects.
- The private store is `~/.local/share/super-skill` by default. Set `SUPER_SKILL_HOME` to use a different private directory. Selected inputs and matched rules can enter the model context. See the data handling terms for your client and provider.
- Community search is optional and disabled by default. When enabled, it sends preset generic capability terms to skills.sh. User inputs and project notes stay out of those search terms.
- The three scenarios were tested with synthetic data. The videos are reenactments. The test record distinguishes actual browser checks, simulated choices, and observed desktop dialogs.

## Develop and verify

```sh
python3 -B -m unittest discover -s tests -v
python3 -B eval/release_bundle.py
```

[Contributing](CONTRIBUTING.md) · [Report a security issue privately](SECURITY.md) · [MIT License](LICENSE)
