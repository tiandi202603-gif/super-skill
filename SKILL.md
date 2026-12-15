---
name: super-skill
description: Apply approved project standards and tools, learn from user-selected conversations, and manage project decisions. In projects with a native choice channel, discover suitable tools, standards and reusable workflows.
license: MIT
metadata:
  compatibility: Local agent with Python 3.9+ and access to the configured private store. Proactive suggestions require a native choice tool.
---

# Super Skill

## Ordinary work

Start with the user's task. Handle one-off edits, brief explanations, calculations and short continuations directly unless an applicable saved preference or project method would matter. Reuse rules already loaded for the same task and workspace while they remain current. Reload when the task type, workspace or rule state changes. Current instructions and current project evidence take priority. Recheck current names, facts and statuses.

For a new recurring deliverable, such as a product update, a weekly report, a standard form or a module review, look up saved experience when it could affect the result. A short deliverable whose entire format and content the user just specified needs no lookup or progress announcement. If the user refers to a previous rule or adopted method, look it up. From the task workspace run `python3 -B <skill>/scripts/decisions.py lookup --task product-update` with a short lowercase English identifier for the actual task (for example, `form-edit`, `weekly-report` or `module-technical-review`). Resolve `<skill>` from this file. Use `--global-only` if the project is unclear. Read relevant matched targets and verify they still apply. Skip methods listed under `unavailable` and use the current project method. An empty result ends the lookup, except when a returned identifier clearly fits better. In that case call once with that identifier. Continue ordinary delivery if the store is unavailable.

## Optional suggestions

Chat is reserved for the business deliverable. Calling this Skill by name does not change the requested output.

The project's `super_skill_popup` MCP server supplies `present_choice` and `recommend_skill` when the host supports native forms. A Codex desktop session can use its own native choice tool when available. If ordinary work reveals a concrete opportunity and a choice tool is available, send the original result visibly before the tool call, then follow [consultation.md](references/consultation.md). Without a choice tool, end after delivering the original result.

## Review and management

When explicitly asked to learn from selected, role-tagged conversations, use [rules.md](references/rules.md). The same entry can list, show, revise, disable or withdraw rules. Read the configured store only; report store errors for requested store operations. When the user explicitly addresses an open proposal or makes a popup choice, use [consultation.md](references/consultation.md) to resolve the exact choice, authorized scope and execution receipt. Distinguish approval from verified execution. If continuing a substantial project task, use current files and verified results, respect paused work, and keep an agreed checkpoint if needed.
