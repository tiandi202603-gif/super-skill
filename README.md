# Super Skill

[简体中文](README.zh-CN.md) · [Watch the 90-second English demo](media/super-skill-demo.en.mp4) · [English captions](media/super-skill-demo.en.srt)

**Which AI skill would help with the task in front of you? How do you stop repeating the same feedback? Which parts of your project are worth turning into a skill of your own?**

Set up Super Skill in your AI project and keep working. When it finds a concrete opportunity in the current task or project files it has already read, it can finish the task and open a separate decision dialog. You choose what happens next.

| When you run into this | What Super Skill can do |
| --- | --- |
| You see plenty of skills and need one that fits this project | Recommend a specific skill and explain which step it can cover. In the Northbank example, it suggested Playwright CLI for missing form and download checks. |
| You keep giving the same feedback about colors, spacing, and narrow layouts | Offer to update the existing UI guide with rules, scope, and exceptions. A fresh chat used the guide to keep an export button visible at 520 px and preserve the seasonal page color. |
| A release review already works and another project could reuse it | Offer to turn the checklist, verification steps, and report into a skill. A second example project ran the generated skill and flagged a missing receipt record. |

The demo reenacts conversations and decisions from synthetic projects. The browser comparison was a separate test after the recommendation. The recorded runs also include missed suggestions and occasional extra progress messages. [Test evidence and replay commands](eval/DEMO.md)

## Try it in one project

You need Python 3.9 or later on macOS or Linux and a working model connection for your AI client. From the repository root or an extracted release archive, pick a host and run:

```sh
host=codex  # codex, claude-code, or copilot-cli
trial_dir="$(mktemp -d)"
git init -q "$trial_dir"
cp eval/project-cases/northbank/merchants.html eval/project-cases/northbank/release-notes.md "$trial_dir/"
python3 -B scripts/install_project.py "$trial_dir" --host "$host" --with-popup
printf '%s\n' "$trial_dir"
```

Open and trust the printed folder in your client. Start Claude Code or Copilot CLI in that folder and use the interactive session for native forms. Approve the project’s local `super_skill_popup` entry when the client asks to enable it. Try this ordinary request:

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

Use your client's Super Skill command to review a specific role-tagged JSON conversation. Start with [the synthetic example](eval/learn.json) or use [the input format](references/rules.md#review-an-authorized-input) for your own transcript. Review the proposed changes and approve a rule to make it available to a fresh chat. You can revise, disable, or withdraw it at any time. Project rules are scoped to their project, and the current task's explicit instructions take priority.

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
