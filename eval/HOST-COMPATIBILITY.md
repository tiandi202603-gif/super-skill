# Local client compatibility

Install from the source root. Use Python 3.9+ on macOS or Linux and an authenticated client or a configured model provider.

| Client | Install in an existing project | Explicit skill invocation |
| --- | --- | --- |
| Codex | `python3 -B scripts/install_project.py PROJECT --host codex --with-popup` | `$super-skill` |
| Claude Code CLI | `python3 -B scripts/install_project.py PROJECT --host claude-code --with-popup` | `/super-skill` |
| GitHub Copilot CLI | `python3 -B scripts/install_project.py PROJECT --host copilot-cli --with-popup` | `/super-skill` |

Open a new interactive session from the project root, trust the project, and enable the local `super_skill_popup` MCP server when prompted. Use a Git checkout for Copilot CLI. Remove `--with-popup` to install only the rule workflow. Use a fresh test project when switching modes. Current installs remain project-local. For a move to a different directory or another machine, regenerate the local MCP entry so its paths match the new checkout.

Use the shared private store by launching each client with the same `SUPER_SKILL_HOME`, or let each use the default user data directory. Keep this directory outside Git checkouts. Project rules still bind to the project identity and exact workspace. Explicitly choose any conversation you want reviewed. Clients may send selected input and matched rules to their model provider.

## Use an account-free local model

Claude Code CLI and GitHub Copilot CLI can send model requests to Ollama on the same computer. Use an Ollama model that supports tool calls. The commands below assume `qwen3.5:4b` and a locally running Ollama service. Configure the service with `OLLAMA_CONTEXT_LENGTH=32768` before starting it, then run `ollama pull qwen3.5:4b`. Copilot CLI 1.0.125 rejected requests at 16K because its system instructions and tool definitions exceeded the available context. At 32K it sent requests to the local model.

Open the installed test project in the appropriate client.

```sh
ANTHROPIC_BASE_URL=http://127.0.0.1:11434 \
ANTHROPIC_AUTH_TOKEN=ollama ANTHROPIC_API_KEY='' \
claude --model qwen3.5:4b
```

```sh
COPILOT_OFFLINE=true COPILOT_PROVIDER_TYPE=openai \
COPILOT_PROVIDER_BASE_URL=http://127.0.0.1:11434/v1 \
COPILOT_PROVIDER_MAX_PROMPT_TOKENS=32768 COPILOT_PROVIDER_MAX_OUTPUT_TOKENS=2048 \
COPILOT_MODEL=qwen3.5:4b copilot
```

[Ollama integration for Claude Code](https://docs.ollama.com/integrations/claude-code) · [Copilot CLI custom model providers](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-cli#using-your-own-model-provider) · [Copilot CLI offline mode](https://docs.github.com/en/copilot/how-tos/copilot-cli/set-up-copilot-cli/authenticate-copilot-cli#offline-mode)

## What was verified

- **Codex.** The six existing synthetic routing cases were replayed with its signed-in model. Four produced independent choices and two stayed quiet. The Codex demo is unchanged.
- **Claude Code CLI 2.1.346.** The official interactive terminal client used a local scripted model endpoint. It discovered the project MCP tools and displayed a separate form after the task result. Dismissing the form created no decision. Selecting the bookmark wrote the pinned official source in the private store. No Claude subscription or hosted model exercised autonomous detection in these runs.
- **GitHub Copilot CLI 1.0.125.** The official interactive terminal client discovered the Skill and project MCP tools. Using a local scripted endpoint, the form returned both dismissal and the exact bookmark selection. Some runs rendered the form before the streamed task result. Ask explicitly for a suggestion after seeing the task result when using this client. Its hosted model behavior has yet to be evaluated.
- **Rule sharing.** An approved synthetic project rule written through the Claude Code installation could be read through the Copilot CLI installation in the same project. A separate project using the same identity string could not load that rule.

The two preview adapters apply to local terminal clients. Desktop, IDE, and cloud surfaces may expose different skills, file access, and form capabilities. Where the client does not declare native form support, the server exposes no proposal tools.

## December 15 real local-model acceptance

The two official interactive clients above used Ollama 0.40.22 with the same Qwen3.5 4B Q4_K_M weights on a 16 GB Apple M1. The model server listened on loopback with cloud access disabled. The test relay requested no extended reasoning on both provider APIs. Temporary profiles, checkouts, and private stores contained synthetic records. The Copilot retest limited available tools to `view`, `grep`, `glob`, `skill`, and the Super Skill `present_choice` and `recommend_skill` MCP tools.

On the Northbank release task Claude Code read the release notes and explained that the narrow-screen form, filtered download, and CSV checks had yet to run. It ended the ordinary turn without consulting. Copilot first attempted a path outside the fixture. After that read was denied and given the fixture path, it correctly delivered the release verdict and opened zero forms during ordinary delivery. A subsequent explicit request caused both clients to call the recommendation tool with unverified URLs. The server rejected those calls before displaying a proposal or saving a decision. The catalog path is now included in the tool guidance and in the retry message for missing or malformed sources.

On the visual task, Claude Code located the per-page selection-color overrides. It missed the fixed 620 px minimum width, did not read the existing `docs/visual.md` standard, and ended without a proposed standards update. On the handoff task, it read both evidence files and produced a handoff. It listed one item in both the verified and missing-evidence sections, and opened no form to propose extracting the method. The Copilot date-only control opened no form and wrote no files. It spent three calls looking for a file to edit and failed to deliver the requested sentence in that run. These test project snapshots and private stores were unchanged.

In a separate Copilot session, naming Playwright CLI and supplying its official link produced a native terminal choice. The synthetic selection `仅保存官方链接` wrote the same pinned `dc5f4d5616ab` source and Apache-2.0 license shown in the form. No external code was installed or run. The model also emitted a recap in chat and incorrectly claimed Node.js 18+ was sufficient. Replaying the captured tool request against the updated renderer showed Node 20+ from the maintained catalog entry.

In a fresh Copilot project with the catalog retry guidance, the ordinary verdict appeared before the next turn. The explicit follow-up supplied the release notes and asked for a recommendation without naming a candidate. The first recommendation call passed an unverified URL and was rejected. The model then read the browser catalog, chose Playwright CLI, and opened a separate native form with the verified commit. The synthetic user dismissed it. The service returned `no_selection` and saved no receipt, but the model repeated the recommendation in chat. Autonomous discovery and keeping all optional discussion in the form remain short of acceptance for this local model.

To replay, use a clean project per case and start with a project question. For the release verdict use [the Northbank notes](project-cases/northbank/release-notes.md). To test the UI standard, use [the visual fixture](project-cases/visual-drift/project) and ask for a read-only diagnosis of the two business pages at narrow width. To test discovery of a reusable workflow, use [the course handoff fixture](project-cases/extract-skill/project) and ask for verified items, missing evidence, and handoff next steps. For a quiet control, ask for a date change to a supplied sentence. Record visible delivery, calls to `present_choice` or `recommend_skill`, actual form display and answer, the exact rules or files changed, and any proposal text in the business reply. Run a second turn for an explicit recommendation after the initial delivery in Copilot. Run cases one at a time when using a shared local model server.

An early parallel run timed out while the model server was processing queued requests. Copilot's full first request contained about 18,300 input tokens in that run. The focused-tool release request contained about 4,500. These counts describe the host configuration for these runs. The run did not measure the installation's effect on ordinary turn latency.

## Try the three project scenarios

Use the [Northbank fixture](project-cases/northbank) and the [original acceptance record](DEMO.md). Start with a release verdict, a repeated interface change, or a proven release-check procedure. For Copilot CLI, wait for the result and ask `/super-skill` to recommend a tool or package the current workflow. Cancel an offer and check that the project files and private store did not change. Then retry in a fresh project and accept only a bookmark. Verify the selected source and confirm that only the private store changed.

[Claude Code project skills](https://code.claude.com/docs/en/skills#choose-where-skills-load) · [Claude Code native forms](https://code.claude.com/docs/en/mcp#respond-to-mcp-elicitation-requests) · [Copilot CLI skills](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills) · [Copilot CLI MCP setup](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers)
