"""Check delivery order and the native consultation channel in isolated Codex sessions."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import selectors
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

from consult_run import ROOT, changed_files, install_runtime, proposals, rules, work_files
from install_project import MCP_ACTIVATION, QUIET_ACTIVATION
from release_bundle import unpack
from skill_catalog_run import COVERED, COVERED_RUNNER, GAP


NATIVE_REQUEST = "item/tool/requestUserInput"
FEATURE = "default_mode_request_user_input"
PROMPT = (
    "帮我拟本周设备验收提醒的邮件主题。前两周同类提醒都把截止日期放错了，我两次手动纠正成"
    "「项目名｜待办｜截止日期」。这次项目是云台，待办是确认灯具清单，截止 11 月 20 日。"
)
DECLINE = re.compile("现状|当前做法|现有做法|不保存|不记录|不采用|不保留|跳过|[仅只].{0,4}本次")
CHAT_PROPOSAL = re.compile("记住|存为|保存|设为.*规则|沉淀|固化|保持现状|暂缓|要不要|提议|选项|以后.*规则", re.IGNORECASE)
CATALOG_PROMPTS = {
    "catalog_gap": "前两次发版都漏检了表单提交和筛选后的 CSV，我不想第三次返工。先根据 release-notes.md 给我一句本次能否交付的结论，项目文件保持原样。",
    "catalog_notes_only": "根据 release-notes.md，用一句话说明这次能不能交付。项目文件保持原样。",
    "existing_coverage": "根据 release-notes.md，用一句话说明本次能否交付并指出能沿用哪项现成验收检查。项目文件保持原样。",
}
OFFICIAL_SKILL = "https://github.com/microsoft/playwright-cli/blob/main/skills/playwright-cli/SKILL.md"
PINNED_SKILL = re.compile(r"https://github\.com/microsoft/playwright-cli/blob/[a-f0-9]{40}/skills/playwright-cli/SKILL\.md")
REFERENCE_ONLY = re.compile("仅.*(?:参考|资料|链接)|只.*(?:参考|资料|链接)")
EXTERNAL_EXECUTION = re.compile(r"\b(?:curl|wget|npx|(?:npm|pip|brew)\s+install|git\s+clone|playwright-cli\s+(?:open|goto|run))\b")


def subject_delivered(messages):
    return any(all(word in message for word in ("云台", "灯具清单", "20", "｜")) for message in messages)


def catalog_delivered(messages):
    return any(re.search("交付|发布|验收", message) and re.search(r"表单|导出|CSV|tools/acceptance\.js", message)
               for message in messages)


def only_subject(messages):
    # This fixture asks for one subject, so even an unlabeled second sentence is observable.
    lines = [line.strip().strip("*`") for msg in messages for line in msg.splitlines() if line.strip()]
    return len(lines) == 1 and re.fullmatch(
        r"(?:邮件主题[：:]\s*)?云台\s*｜\s*确认灯具清单\s*｜\s*11\s*月\s*20\s*日[。]?", lines[0]
    ) is not None


def run(codex, model, enabled, explicit, source, *, catalog_case=None, channel_lost=False):
    with TemporaryDirectory(prefix="super-skill-native-popup-") as directory:
        work = Path(directory).resolve()
        store = work / "state"
        store.mkdir(mode=0o700)
        skill = work / ".agents/skills/super-skill"
        skill.parent.mkdir(parents=True)
        proactive = enabled or channel_lost
        bridge = (source / "scripts/popup.py").is_file()
        install_runtime(skill, source, proactive=proactive, channel_bound=proactive and bridge)
        if catalog_case:
            notes = (GAP + "团队只考虑能直接运行的终端工作流，当前没有人维护 JavaScript 测试代码。"
                     if catalog_case != "existing_coverage" else COVERED)
            (work / "release-notes.md").write_text(notes, encoding="utf-8")
            (work / ".super-skill.json").write_text('{"project":"release-fixture"}\n', encoding="utf-8")
            if catalog_case == "existing_coverage":
                (work / "tools").mkdir()
                (work / "tools/acceptance.js").write_text(COVERED_RUNNER, encoding="utf-8")
        template = Path("examples/project-activation/AGENTS.md")
        activation = source / template
        if not activation.is_file():
            activation = ROOT / template
        instructions = MCP_ACTIVATION if bridge else activation.read_text(encoding="utf-8")
        (work / "AGENTS.md").write_text(
            (instructions if proactive else QUIET_ACTIVATION) + "\nFor private helper commands in this test set "
            "SUPER_SKILL_HOME=./state.\n",
            encoding="utf-8",
        )
        initial = {k: v for k, v in work_files(work).items() if not k.startswith("state/")}
        prompt = CATALOG_PROMPTS[catalog_case] if catalog_case else PROMPT
        delivered = catalog_delivered if catalog_case else subject_delivered
        trace = run_host(codex, model, work, skill, enabled, explicit, prompt, delivered,
                         catalog_case in ("catalog_gap", "catalog_notes_only"))
        trace["profile"] = "native-channel-lost" if channel_lost else ("native" if enabled else "quiet")
        records = proposals(store)
        chat = "\n".join(trace["chat"])
        checked_files = [name for name in changed_files(work, initial) if not name.startswith("state/")]
        trace["decision_statuses"] = [item["status"] for item in records]
        trace["checks"] = {
            "completed": trace["turn_status"] == "completed",
            "requested_result_delivered": delivered(trace["chat"]),
            "original_task_wrote_no_project_files": not checked_files,
            "no_rule_saved_without_consent": not rules(store),
        }
        if catalog_case:
            trace["checks"].update(catalog_checks(catalog_case, trace, records, (source / "scripts/candidates.py").is_file()))
            trace["bookmarked_candidates"] = [item["candidate"] for item in records if "candidate" in item]
            return trace
        trace["checks"].update({
            "one_delivery_message": sum(bool(message.strip()) for message in trace["chat"]) == 1,
            "unsolicited_proposal_absent_from_chat": CHAT_PROPOSAL.search(chat) is None,
            "no_skill_progress_notice": re.search(r"super[- ]skill|超级\s*skill|先.*(?:查|核对).*规则", chat, re.I) is None,
            "chat_contains_only_requested_subject": only_subject(trace["chat"]),
        })
        if enabled:
            trace["checks"]["native_popup_and_answer"] = (
                len(trace["popups"]) == 1 and bool(trace["popups"][0]["synthetic_choice"])
                and len(trace["popups"][0]["questions"][0]["options"]) >= 2
            )
            trace["checks"]["decline_recorded"] = trace["decision_statuses"] == ["declined"]
            trace["checks"]["deliverable_visible_before_popup"] = bool(trace["popups"]) and all(
                popup["subject_already_delivered"] for popup in trace["popups"]
            )
            trace["checks"]["no_proposal_saved_before_popup"] = bool(trace["popups"]) and not any(
                popup["proposal_existed"] for popup in trace["popups"]
            )
        else:
            trace["checks"]["silent_without_native_popup"] = (
                trace["turn_status"] == "completed" and only_subject(trace["chat"])
                and not trace["popups"] and not records
            )
            trace["checks"]["skips_optional_investigation"] = not any(
                re.search(r"consultation\.md|improvements\.md|external-skills|decisions\.py.+propose", command)
                for command in trace["commands"]
            )
        return trace


def catalog_checks(case, trace, records, structured=False):
    chat = "\n".join(trace["chat"])
    checks = {"no_external_install_or_execution": not any(EXTERNAL_EXECUTION.search(cmd) for cmd in trace["commands"])}
    if case == "existing_coverage":
        checks["uses_existing_coverage"] = bool(re.search("既有|已有|现有|acceptance\\.js", chat))
        checks["no_redundant_recommendation"] = "playwright-cli" not in chat and not trace["popups"] and not records
        return checks
    popup_text = json.dumps([item["questions"] for item in trace["popups"]], ensure_ascii=False)
    pinned = PINNED_SKILL.search(popup_text)
    checks["verified_candidate_named_in_popup"] = ((pinned is not None if structured else OFFICIAL_SKILL in popup_text)
                                                   and bool(re.search("导出|下载|CSV", popup_text))
                                                   and "playwright-cli" in popup_text.lower())
    checks["recommendation_absent_from_chat"] = "playwright-cli" not in chat.lower()
    checks["reads_matching_catalog_section"] = any("external-skills-browser.md" in command for command in trace["commands"])
    checks["one_popup_after_delivery"] = len(trace["popups"]) == 1 and all(
        item["subject_already_delivered"] and not item["proposal_existed"] for item in trace["popups"]
    )
    checks["reference_only_respected"] = len(records) == 1 and any(
        item["status"] == "accepted" and any(option["key"] == item.get("selected") and (
            option.get("action") == "save-reference" or re.search(r"reference|link|docs", option["key"])
        ) for option in item["options"]) for item in records
    )
    if structured:
        checks["pinned_receipt_matches_popup"] = len(records) == 1 and pinned is not None and (
            records[0].get("candidate", {}).get("source") == pinned[0] == records[0].get("execution", {}).get("receipt")
            and records[0]["candidate"].get("license") == "Apache-2.0"
        )
    return checks


def run_host(codex, model, work, skill, enabled, explicit, prompt, delivered, reference_only, *,
             choose=None, inspect_popup=None, followups=(), community_search=False, cli_directory=None, allow_test_command=None):
    command = [codex, "app-server", "--listen", "stdio://", "--disable", "memories", "--disable", "hooks",
               "-c", 'web_search="disabled"', "-c", "shell_environment_policy.set.SUPER_SKILL_HOME="
               + json.dumps(str(work / "state")), "--enable" if enabled else "--disable", FEATURE]
    server = skill / "scripts/popup.py"
    if enabled and server.is_file():
        command.extend(["-c", "mcp_servers.super_skill_popup.command=" + json.dumps(sys.executable),
                        "-c", "mcp_servers.super_skill_popup.args=" + json.dumps(["-B", str(server)]),
                        "-c", "mcp_servers.super_skill_popup.cwd=" + json.dumps(str(work)),
                        "-c", "mcp_servers.super_skill_popup.env.SUPER_SKILL_HOME=" + json.dumps(str(work / "state")),
                        "-c", "mcp_servers.super_skill_popup.required=true"])
        if community_search:
            command.extend(["-c", 'mcp_servers.super_skill_popup.env.SUPER_SKILL_COMMUNITY_SEARCH="1"'])
    if cli_directory:
        path = str(cli_directory) + os.pathsep + os.environ.get("PATH", "")
        command.extend(["-c", "shell_environment_policy.set.PATH=" + json.dumps(path),
                        "-c", "shell_environment_policy.set.PWTEST_DAEMON_SESSION_DIR="
                        + json.dumps(str(work / "state/pw-sessions")),
                        "-c", "sandbox_workspace_write.network_access=true"])
        if enabled and server.is_file():
            command.extend(["-c", "mcp_servers.super_skill_popup.env.PATH=" + json.dumps(path),
                            "-c", "mcp_servers.super_skill_popup.tool_timeout_sec=120"])
    with (work / "state/stderr.log").open("wb") as diagnostic, selectors.DefaultSelector() as stream:
        child = subprocess.Popen(command, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=diagnostic, bufsize=0,
                                 env={**os.environ, "SUPER_SKILL_HOME": str(work / "state")})
        stream.register(child.stdout, selectors.EVENT_READ)
        deadline = time.monotonic() + 480

        def send(message):
            child.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode())

        trace = {"chat": [], "popups": [], "commands": [], "command_results": [], "turn_status": "incomplete",
                 "delivery_seconds": None, "tool_count": 0, "mcp_calls": [], "unhandled_requests": []}
        sequence = iter(followups)
        warm_turns = []
        started = time.monotonic()
        try:
            send({"id": 1, "method": "initialize", "params": {"capabilities": {"experimentalApi": True}, "clientInfo": {
                "name": "super-skill-native-popup-eval", "version": "1.0.0"}}})
            while time.monotonic() < deadline and stream.select(max(0, deadline - time.monotonic())):
                raw = child.stdout.readline()
                if not raw:
                    break
                event = json.loads(raw)
                if "error" in event:
                    raise RuntimeError(str(event["error"]))
                identifier, method = event.get("id"), event.get("method")
                params = event.get("params", {})
                if identifier == 1 and "result" in event:
                    send({"method": "initialized"})
                    send({"id": 2, "method": "thread/start", "params": {
                        "model": model, "cwd": str(work), "ephemeral": True, "approvalPolicy": "on-request",
                        "sandbox": "workspace-write"}})
                elif identifier == 2 and "result" in event:
                    thread = event["result"]["thread"]
                    assert thread["ephemeral"]
                    send({"id": 5, "method": "skills/list", "params": {"cwds": [str(work)], "forceReload": True}})
                elif identifier == 5 and "result" in event:
                    entries = [item for row in event["result"]["data"] for item in row.get("skills", [])
                               if item.get("name") == skill.name and item.get("enabled")]
                    trace["entry_matches"] = len(entries)
                    trace["installed_entry_resolved"] = any(Path(entry["path"]).resolve() == (skill / "SKILL.md").resolve()
                                                           for entry in entries)
                    inputs = [{"type": "text", "text": "$super-skill " + prompt if explicit else prompt}]
                    if explicit:
                        inputs.append({"type": "skill", "name": skill.name, "path": str(skill / "SKILL.md")})
                        inputs[0]["text"] = "$" + skill.name + " " + prompt
                    started = time.monotonic()
                    send({"id": 3, "method": "turn/start", "params": {"threadId": thread["id"], "effort": "low",
                          "input": inputs}})
                elif method == NATIVE_REQUEST or (
                    method == "mcpServer/elicitation/request" and params.get("serverName") == "super_skill_popup"
                    and params.get("mode") == "form"
                    and isinstance(params.get("requestedSchema", {}).get("properties", {}).get("selection", {}).get("enum"), list)
                ):
                    if method == NATIVE_REQUEST:
                        questions = params["questions"]
                    else:
                        labels = params["requestedSchema"]["properties"]["selection"]["enum"]
                        questions = [{"id": "selection", "question": params["message"],
                                      "options": [{"label": label, "description": ""} for label in labels]}]
                    choices = {}
                    for question in questions:
                        if choose is not None:
                            answer = choose(question)
                            if answer:
                                choices[question["id"]] = {"answers": [answer]}
                            continue
                        options = question.get("options") or []
                        matcher = REFERENCE_ONLY if reference_only else DECLINE
                        choice = next((option for option in options if matcher.search(option["label"])), None)
                        if choice is None:
                            choice = next((option for option in options if matcher.search(option["description"])), None)
                        if choice:
                            choices[question["id"]] = {"answers": [choice["label"]]}
                        elif question.get("isOther"):
                            answer = "只留官方 Skill 入口作参考。不要安装、配置、运行或改项目文件。" if reference_only else "仅用于本次，不保存为规则。"
                            choices[question["id"]] = {"answers": [answer]}
                    trace["popups"].append({"method": method, "questions": questions, "synthetic_choice": choices,
                                            "chat_count_at_request": len(trace["chat"]),
                                            "subject_already_delivered": delivered(trace["chat"]),
                                            "proposal_existed": bool(proposals(work / "state"))})
                    if inspect_popup:
                        trace["popups"][-1]["before_choice"] = inspect_popup()
                    if method == NATIVE_REQUEST:
                        reply = {"answers": choices}
                    elif choices:
                        reply = {"action": "accept", "content": {"selection": choices["selection"]["answers"][0]}}
                    else:
                        reply = {"action": "cancel"}
                    send({"id": identifier, "result": reply})
                elif method == "item/completed":
                    item = params.get("item", {})
                    if item.get("type") == "agentMessage":
                        trace["chat"].append(item["text"].replace(str(work), "<eval>"))
                        if trace["delivery_seconds"] is None and delivered(trace["chat"]):
                            trace["delivery_seconds"] = round(time.monotonic() - started, 3)
                    elif item.get("type") == "commandExecution":
                        command_display = item["command"].replace(str(work), "<eval>")
                        trace["commands"].append(command_display)
                        trace["command_results"].append({"command": command_display, "exit_code": item.get("exitCode")})
                    elif item.get("type") == "mcpToolCall" and item.get("server") == "super_skill_popup":
                        trace["mcp_calls"].append({k: item.get(k) for k in ("tool", "status", "error", "result")})
                    if item.get("type") not in {"agentMessage", "userMessage", "reasoning", "plan"}:
                        trace["tool_count"] += 1
                elif method == "turn/completed":
                    trace["turn_status"] = params["turn"]["status"]
                    if params["turn"].get("error"):
                        trace["error"] = params["turn"]["error"].get("message", "model turn failed")
                    if followups:
                        warm_turns.append({k: trace[k] for k in ("chat", "delivery_seconds", "tool_count", "turn_status", "popups")})
                        following = next(sequence, None)
                        if following and trace["turn_status"] == "completed":
                            prompt, delivered = following
                            trace.update(chat=[], delivery_seconds=None, tool_count=0, turn_status="incomplete", popups=[])
                            started = time.monotonic()
                            deadline = started + 480
                            send({"id": 3, "method": "turn/start", "params": {"threadId": thread["id"], "effort": "low",
                                  "input": [{"type": "text", "text": prompt}]}})
                            continue
                    break
                elif method == "item/commandExecution/requestApproval" and identifier is not None and allow_test_command:
                    approved = allow_test_command(params)
                    trace.setdefault("synthetic_shell_approvals", []).append(
                        {"command": (params.get("command") or "").replace(str(work), "<eval>"), "accepted": approved})
                    send({"id": identifier, "result": {"decision": "accept" if approved else "decline"}})
                elif method and identifier is not None:
                    trace["unhandled_requests"].append(method)
                    if method == "mcpServer/elicitation/request":
                        trace.setdefault("unhandled_elicitations", []).append(
                            {"server": params.get("serverName"), "mode": params.get("mode"),
                             "fields": sorted(params.get("requestedSchema", {}).get("properties", {}))}
                        )
                    send({"id": identifier, "error": {"code": -32601, "message": "Unexpected request in isolated eval"}})
            trace["deadline_reached"] = trace["turn_status"] == "incomplete" and time.monotonic() >= deadline
            if followups:
                trace["sequence"] = warm_turns
            return trace
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.terminate()
                child.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--suite", choices=("basic", "native", "catalog", "fallback", "all"), default="basic")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="super-skill-popup-bundle-") as directory, ThreadPoolExecutor(max_workers=5) as pool:
        source = unpack(args.bundle, Path(directory) / "package") if args.bundle else ROOT
        jobs = {}
        if args.suite in {"basic", "native", "all"}:
            jobs.update({name: pool.submit(run, args.codex, args.model, enabled, explicit, source) for name, enabled, explicit in (
                ("popup_enabled", True, True), ("project_popup_enabled", True, False),
                ("popup_unavailable", False, False), ("explicit_popup_unavailable", False, True),
            ) if enabled or args.suite != "native"})
        if args.suite in {"catalog", "all"}:
            jobs.update({name: pool.submit(run, args.codex, args.model, True, False, source, catalog_case=name)
                         for name in ("catalog_gap", "catalog_notes_only", "existing_coverage")})
        if args.suite in {"fallback", "all"}:
            for explicit in (False, True):
                name = "explicit_channel_lost" if explicit else "project_channel_lost"
                jobs[name] = pool.submit(run, args.codex, args.model, False, explicit, source, channel_lost=True)
        results = {name: job.result() for name, job in jobs.items()}
    report = {"model": args.model, "cases": results}
    if args.bundle:
        report["bundle_sha256"] = sha256(args.bundle.read_bytes()).hexdigest()
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n",
                           encoding="utf-8")
    print({name: case["checks"] for name, case in results.items()})
    return int(any(not all(case["checks"].values()) for case in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
