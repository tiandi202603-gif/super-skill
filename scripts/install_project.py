"""Install the Super Skill runtime into one local AI project."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from uuid import uuid4

from rules import project_context


ROOT = Path(__file__).resolve().parents[1]
HOSTS = {
    "codex": (".agents/skills", "AGENTS.md"),
    "claude-code": (".claude/skills", "CLAUDE.md"),
    "copilot-cli": (".agents/skills", "AGENTS.md"),
}
QUIET_ACTIVATION = ("直接完成用户交代的业务任务。用户明确要求沿用历史规则、复盘所选材料或管理规则时，"
                    "使用项目的 `.agents/skills/super-skill/SKILL.md`。普通交付只包含请求的内容。"
                    "短任务直接给可用结果，省略准备如何处理的开场消息。")
MCP_ACTIVATION = QUIET_ACTIVATION + "\n本轮如有注册的 super_skill_popup 服务，按该服务随工具提供的项目协作说明工作。"
HOST_MCP_ACTIVATION = ("\nWhen the super_skill_popup server exposes its decision tools, use concrete evidence from "
                       "the task and files already read to notice gaps, recurring standards, or proven workflows. "
                       "Send the complete requested result visibly, then read Super Skill's references/consultation.md "
                       "before making a decision tool call. Use recommend_skill for an external candidate. "
                       "Show suggestions only through the host's separate native form. After dismissal or an "
                       "unavailable form, finish quietly. Keep one-off tasks direct.")
COPILOT_MCP_ACTIVATION = ("\nIn Copilot CLI, use the native super_skill_popup choice tools when the user explicitly "
                          "asks for a Super Skill suggestion or decision. Complete ordinary project tasks directly.")


def install_runtime(destination, source=ROOT, *, proactive=True, channel_bound=False):
    files = [Path("SKILL.md"), Path("scripts/rules.py"), Path("scripts/decisions.py")]
    if proactive and (source / "scripts/popup.py").is_file():
        files.append(Path("scripts/popup.py"))
        if (source / "scripts/candidates.py").is_file():
            files.extend([Path("scripts/candidates.py"), Path("references/catalog-commits.json")])
        if (source / "scripts/community.py").is_file():
            files.extend(Path(name) for name in ("scripts/community.py", "scripts/trials.py",
                "references/playwright-trial-snapshot.json", "eval/project-cases/northbank/merchants.html",
                "eval/project-cases/northbank/csv-trial.js"))
    if proactive:
        files.extend(p.relative_to(source) for p in sorted((source / "references").glob("*.md")))
    else:
        files.append(Path("references/rules.md"))
    entry = (source / "SKILL.md").read_bytes()
    if not proactive or channel_bound:
        text = entry.decode("utf-8")
        header, marker, ordinary = text.partition("## Ordinary work")
        if not marker or "## Optional suggestions" not in ordinary:
            raise ValueError("this source version does not support the quiet installation")
        header = "\n".join("description: Apply approved rules to matching work and review selected conversations when requested."
                           if line.startswith("description:") else line for line in header.split("\n"))
        entry = (header + marker + ordinary.split("## Optional suggestions", 1)[0] +
                 "## Requested rule operations\n\nWhen the user explicitly asks to review selected role-tagged conversations "
                 "or manage rules, follow [rules.md](references/rules.md). Otherwise deliver the original task.\n").encode("utf-8")
    if destination.is_symlink():
        raise ValueError(f"existing link at {destination}; install into a fresh project or move the link first")
    if destination.exists():
        if destination.is_dir() and all((destination / f).is_file() and not (destination / f).is_symlink()
                and (destination / f).read_bytes() == (entry if f == Path("SKILL.md") else (source / f).read_bytes()) for f in files
                ) and list(destination.rglob("SKILL.md")) == [destination / "SKILL.md"]:
            return destination
        raise ValueError(f"different installation already exists at {destination}; preserve it before upgrading")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent.parent) as staging:
        runtime = Path(staging) / "runtime"
        for rel in files:
            target = runtime / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if rel == Path("SKILL.md"):
                target.write_bytes(entry)
            else:
                shutil.copy2(source / rel, target)
        runtime.rename(destination)
    return destination


def install(project, with_popup=False, source=ROOT, *, desktop_popup=False, community_search=False, host="codex"):
    project = project.resolve(strict=True)
    fd = os.open(project, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        return install_locked(project, with_popup, desktop_popup, source, community_search, host)
    finally:
        os.close(fd)


def native_mcp_definition(project, skills_dir, community_search):
    script = project / skills_dir / "super-skill/scripts/popup.py"
    server = {"type": "stdio", "command": "python3", "args": ["-B", str(script), "--project-root", str(project)]}
    if community_search:
        server["env"] = {"SUPER_SKILL_COMMUNITY_SEARCH": "1"}
    return server


def native_mcp_update(project, host, skills_dir, community_search):
    config = project / ".mcp.json"
    copilot_config = project / ".github/mcp.json"
    if host == "copilot-cli" and not config.exists() and not config.is_symlink():
        if copilot_config.exists() or copilot_config.is_symlink():
            config = copilot_config
    if config.is_symlink() or config.parent.is_symlink():
        raise ValueError("merge the native MCP entry into the linked project configuration manually")
    document = json.loads(config.read_text(encoding="utf-8")) if config.exists() else {"mcpServers": {}}
    if not isinstance(document, dict):
        raise ValueError("project MCP configuration must be a JSON object")
    if "mcpServers" in document:
        servers = document["mcpServers"]
    elif host == "copilot-cli" and all(isinstance(value, dict) for value in document.values()):
        servers = document
    else:
        raise ValueError("add the super_skill_popup entry to the project's mcpServers object manually")
    if not isinstance(servers, dict):
        raise ValueError("project mcpServers must be a JSON object")
    key = "super_skill_popup"
    if key in servers:
        known = (native_mcp_definition(project, directory, community_search)
                 for directory in {path for path, _ in HOSTS.values()})
        if servers[key] not in known:
            raise ValueError("existing super_skill_popup MCP entry differs; preserve it and merge manually")
        registered = Path(servers[key]["args"][1])
        expected = project / skills_dir / "super-skill/scripts/popup.py"
        if registered != expected and (not registered.is_file() or registered.resolve() != registered):
            raise ValueError("existing super_skill_popup points to a missing or linked sibling installation")
        return config, None
    servers[key] = native_mcp_definition(project, skills_dir, community_search)
    return config, json.dumps(document, ensure_ascii=False, indent=2) + "\n"


def install_locked(project, with_popup, desktop_popup, source, community_search, host):
    if community_search and not with_popup:
        raise ValueError("Community search requires the project's --with-popup service")
    if desktop_popup and host != "codex":
        raise ValueError("--desktop-popup is specific to Codex; use --with-popup for this host")
    skills_dir, instructions_name = HOSTS[host]
    runtime = project / skills_dir / "super-skill"
    if (runtime.parent.is_symlink() or runtime.parent.parent.is_symlink()) or (
        host == "codex" and with_popup and (project / ".codex").is_symlink()
    ):
        raise ValueError("project configuration or skill directory is linked; select the intended destination manually")
    proactive = with_popup or desktop_popup
    identity = project / ".super-skill.json"
    if proactive and (identity.exists() or identity.is_symlink()):
        if identity.is_symlink() or not identity.is_file():
            raise ValueError(".super-skill.json must be a regular project file")
        project_context(project)
    template = QUIET_ACTIVATION.replace(".agents/skills", skills_dir)
    if with_popup:
        template = {
            "codex": MCP_ACTIVATION,
            "claude-code": template + HOST_MCP_ACTIVATION,
            "copilot-cli": template + COPILOT_MCP_ACTIVATION,
        }[host]
    if desktop_popup:
        template = (source / "examples/project-activation/AGENTS.md").read_text(encoding="utf-8").strip()
    instructions = project / instructions_name
    if instructions.is_symlink():
        raise ValueError(f"merge the activation into the linked {instructions_name} manually")
    original = instructions.read_bytes() if instructions.exists() else b""
    start, end = b"<!-- super-skill:start -->", b"<!-- super-skill:end -->"
    def managed_block(text):
        return start + b"\n" + text.encode() + b"\n" + end

    block = managed_block(template)
    if with_popup and instructions_name == "AGENTS.md":
        # Codex and Copilot CLI may share a project and keep either existing block.
        for shared_template in (MCP_ACTIVATION, QUIET_ACTIVATION + COPILOT_MCP_ACTIVATION):
            if managed_block(shared_template) in original:
                block = managed_block(shared_template)
                break
    if (start in original or end in original) and block not in original:
        raise ValueError(f"the managed {instructions_name} section was edited; merge the project activation manually")
    config = project / ".codex/config.toml"
    snippet = ('[mcp_servers.super_skill_popup]\ncommand = "python3"\nargs = ["-B", '
               + json.dumps(str(runtime / "scripts/popup.py"), ensure_ascii=False) + ']\ncwd = '
               + json.dumps(str(project), ensure_ascii=False) + '\nenv_vars = ["SUPER_SKILL_HOME", "PATH"]\n')
    if (source / "scripts/community.py").is_file():
        snippet += "tool_timeout_sec = 120\n"
    if community_search:
        snippet += '\n[mcp_servers.super_skill_popup.env]\nSUPER_SKILL_COMMUNITY_SEARCH = "1"\n'
    config_update = None
    if with_popup:
        if host == "codex":
            if config.is_symlink() or config.exists() and snippet.encode() not in config.read_bytes():
                raise ValueError("existing Codex config needs a manual merge; add the documented MCP section or install without --with-popup")
            if not config.exists():
                config_update = snippet
        else:
            config, config_update = native_mcp_update(project, host, skills_dir, community_search)
    install_runtime(runtime, source, proactive=proactive, channel_bound=with_popup)
    if block not in original:
        with instructions.open("ab") as handle:
            handle.write((b"\n\n" if original else b"") + block + b"\n")
    if config_update is not None:
        config.parent.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=config.parent) as temp:
            staged = Path(temp) / config.name
            staged.write_text(config_update, encoding="utf-8")
            if config.exists():
                staged.chmod(config.stat().st_mode & 0o777)
            staged.replace(config)
    if proactive and not identity.exists():
        with identity.open("x", encoding="utf-8") as handle:
            json.dump({"project": "project-" + uuid4().hex}, handle)
            handle.write("\n")
    return runtime


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="existing project directory")
    parser.add_argument("--host", choices=HOSTS, default="codex", help="local AI tool (default: codex)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--with-popup", action="store_true", help="enable proactive work and register the local MCP form")
    group.add_argument("--desktop-popup", action="store_true", help="enable proactive work with an existing desktop native choice tool")
    parser.add_argument("--with-community-search", action="store_true", help="allow optional skills.sh lookup after local checks")
    args = parser.parse_args()
    try:
        print(install(args.project, args.with_popup, desktop_popup=args.desktop_popup,
                      community_search=args.with_community_search, host=args.host))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
