"""Display native MCP forms and bind Skill bookmarks to the displayed candidate."""

import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys

from candidates import resolve_catalog, verify_upstream
from decisions import save_chosen_reference, saved_reference
import community
import trials


TOOL = {
    "name": "present_choice",
    "description": "Use proactively in ordinary project work when a repeated correction suggests a scoped standard, "
                   "a missing check calls for an existing tool, or a proven procedure could be reused as a Skill. "
                   "First deliver the business result in commentary. For recurring requirements shared by multiple pages "
                   "or deliverables, locate and read the project's relevant Markdown standard; offer its exact path "
                   "and a button naming the document update. Read the installed super-skill references/consultation.md "
                   "for matching and scope, then send the question here. Only a returned selection authorizes its option.",
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["question", "options"],
                    "properties": {"question": {"type": "string", "minLength": 1, "maxLength": 1600},
                                   "options": {"type": "array", "minItems": 2, "maxItems": 3,
                                               "items": {"type": "string", "minLength": 1, "maxLength": 160}}}},
    "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
}

RECOMMEND = {
    "name": "recommend_skill",
    "description": "After delivering the requested result, open the native choice for one external Skill. "
                   "Use when an actual missing check is supported by the current task or its already-read project files, "
                   "even if the user only asks for a short business result. Read the matching external-skills catalog "
                   "section first. Copy the official upstream SKILL.md URL from that section or an upstream "
                   "verification result. Use four short, single-line descriptions. "
                   "If an argument is rejected before a form opens, correct the named field and retry once. "
                   "The service resolves and displays the pinned "
                   "source and license and saves that exact candidate only if the user selects the bookmark.",
    "inputSchema": {"type": "object", "additionalProperties": False,
                    "required": ["source", "gap", "coverage", "requirements", "data_boundary"],
                    "properties": {
                        "source": {"type": "string", "maxLength": 350, "description": "Exact catalog link or commit-pinned upstream SKILL.md."},
                        "gap": {"type": "string", "maxLength": 240, "description": "Project evidence and the check the current approach misses."},
                        "coverage": {"type": "string", "maxLength": 320, "description": "What this Skill covers, what to verify, and whether it was tested."},
                        "requirements": {"type": "string", "maxLength": 240, "description": "Expected dependencies, platform and setup."},
                        "data_boundary": {"type": "string", "maxLength": 240, "description": "Relevant data and permission boundary."},
                    }},
    "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
}
VERIFY = {
    "name": "verify_skill",
    "description": "Verify an already identified public Skill outside the built-in catalog. Reads the exact "
                   "pinned SKILL.md and its license from GitHub, without executing the files. If verified, "
                   "recommend_skill can use that source. Skip for catalog candidates.",
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["source", "license", "license_source"],
                    "properties": {
                        "source": {"type": "string", "maxLength": 350},
                        "license": {"type": "string", "enum": ["MIT", "Apache-2.0"]},
                        "license_source": {"type": "string", "maxLength": 350},
                    }},
    "annotations": {"readOnlyHint": True, "openWorldHint": True},
}
SEARCH = {
    "name": "search_community",
    "description": "Find public leads only after the original result was delivered and the actual gap "
                   "remains uncovered by installed tools and the relevant local catalog. Use one generic capability. "
                   "Treat results as leads and verify one fitting source before recommending.",
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["capability", "local_status"],
                    "properties": {"capability": {"type": "string", "enum": sorted(community.CAPABILITIES)},
                                   "local_status": {"type": "string", "enum": ["checked-no-fit"]}}},
    "annotations": {"readOnlyHint": True, "openWorldHint": True},
}
VERIFY_COMMUNITY = {
    "name": "verify_community_candidate",
    "description": "Resolve one ID from search_community to an immutable public Skill and matching license. "
                   "Check project relevance and prerequisites before recommending the returned source.",
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["id"],
                    "properties": {"id": {"type": "string"}}},
    "annotations": {"readOnlyHint": True, "openWorldHint": True},
}
ADOPT = {
    "name": "review_trial",
    "description": "After a successful user-approved trial, show the measured comparison in a second native form. "
                   "The second choice governs enabling the pinned Skill in the current project.",
    "inputSchema": {"type": "object", "additionalProperties": False, "required": ["trial_id"],
                    "properties": {"trial_id": {"type": "string"}}},
    "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
}
BOOKMARK = "仅保存官方链接"
KEEP_METHOD = "继续现有做法"
TRIAL = "在合成样例里试一次"
ENABLE = "启用到当前项目"
DEFER = "暂缓启用"


def recommendation(args, verified):
    schema = RECOMMEND["inputSchema"]
    fields = schema["properties"]
    if not isinstance(args, dict) or args.keys() != fields.keys():
        raise ValueError("Use exactly these fields: source, gap, coverage, requirements, data_boundary.")
    for field, limit in fields.items():
        value = args[field]
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit["maxLength"]:
            raise ValueError(f"{field} must be a string of 1 to {limit['maxLength']} characters.")
    for field in ("gap", "coverage", "requirements", "data_boundary"):
        if re.search(r"https?://|\n|\r", args[field], re.I):
            raise ValueError(f"{field} must be a single line without a URL.")
    candidate = verified.get(args["source"]) or resolve_catalog(args["source"])
    if candidate is None:
        catalog = Path(__file__).resolve().parents[1] / "references"
        raise ValueError("Source not found in the verified catalog. For forms, downloads or CSV checks, read "
                         f"{catalog / 'external-skills-browser.md'}. For other tasks, use {catalog / 'external-skills.md'}. "
                         "Copy the listed official SKILL.md URL. An identified unlisted source requires verify_skill.")
    conditions = candidate.get("catalog_conditions")
    requirements = f"清单适用条件：{conditions}" if conditions else f"拟议运行前提：{args['requirements'].strip()}"
    details = (f"发现的缺口：{args['gap'].strip()}\n"
               f"拟验证的能力：{args['coverage'].strip()}\n{requirements}\n"
               f"本项目拟定的数据与权限：{args['data_boundary'].strip()}")
    question = (f"是否为本项目收藏 {candidate['name']}？\n{details}\n"
                f"官方 Skill（已核验提交 {candidate['commit'][:12]}）：{candidate['source']}\n"
                f"许可证（{candidate['license']}）：{candidate['license_source']}\n"
                "收藏只保存该版本的官方链接。")
    options = [BOOKMARK, KEEP_METHOD]
    if trials.runnable(candidate) and trials.project_context(Path.cwd())["project"]:
        question += "\n试用会使用本机 Playwright CLI 和 Chrome，在临时目录比较两份合成样例并保留私有结果。"
        options.insert(0, TRIAL)
    return question, options, candidate


def outcome(status, selection=None):
    data = {"status": status}
    if selection is not None:
        data["selection"] = selection
    content = [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]
    if status == "selected":
        content.append({"type": "text", "text": "Apply only the selected action. The original result is already visible. "
                        "Finish without a chat recap unless the user requested one."})
    return {"content": content}


def selected_bookmark(question, label):
    if not re.fullmatch(r"(?:仅|只)?(?:保存|保留|收藏)(?:这个|该项|此项)?\s*(?:[a-z0-9_.-]+\s*)?"
                        r"(?:官方)?(?:参考链接|参考资料|参考|链接|资料)(?:供以后参考)?|"
                        r"save (?:only )?(?:the )?official (?:link|reference)(?: only)?", label.strip(), re.I):
        return None
    urls = set(re.findall(r"https://github\.com/[\w.-]+/[\w.-]+/blob/[\w./%-]+/SKILL\.md\b", question))
    if len(urls) != 1:
        return None
    url = urls.pop()
    catalog = Path(__file__).resolve().parents[1] / "references"
    if any(f"]({url})" in path.read_text(encoding="utf-8") for path in catalog.glob("external-skills-*.md")):
        return url
    return None


def standard_target_review(question, options, root):
    """Catch a proposed update to a nonexistent file when a sibling standard already exists."""
    if not any(re.search(r"(更新|补充|修订).{0,15}(规范|标准)|(?:update|amend).{0,22}standard", label, re.I) for label in options):
        return None
    paths = set(re.findall(r"(?<![\w./-])((?:[\w.-]+/)+[\w.-]+\.md)\b", question, re.I))
    if len(paths) != 1:
        return None
    rel = PurePosixPath(paths.pop())
    if rel.is_absolute() or ".." in rel.parts:
        return None
    target = root / rel
    if not target.resolve().is_relative_to(root) or target.exists() or not target.parent.is_dir():
        return None
    siblings = sorted(str(p.relative_to(root)) for p in target.parent.glob("*.md")
                      if not p.is_symlink() and p.is_file())
    if siblings:
        return {"status": "target_needs_review", "existing_markdown": siblings[:12],
                "next": "Read the relevant existing standard before opening the form. If a separate standard is justified, explicitly offer creation."}
    return None


def already_bookmarked(question, options):
    keep_label = r"(?:保持|保留|沿用)(?:现状|现有方式|现有方法|原方案)|暂缓|仅本次|暂不保存|keep current"
    if len(options) != 2 or not any(re.fullmatch(keep_label, label, re.I) for label in options):
        return False
    for label in options:
        url = selected_bookmark(question, label)
        if url:
            try:
                return bool(saved_reference(url))
            except (ValueError, OSError):
                return False
    return False


def serve(receive, emit):
    supports_form = False
    skills_directory = ".agents/skills"
    client = ""
    instructions = ""
    pending = {}
    sequence = 0
    verified = {}
    discovery = os.environ.get("SUPER_SKILL_COMMUNITY_SEARCH") == "1"
    leads = {}
    tools = [TOOL, RECOMMEND, VERIFY, ADOPT]
    if discovery:
        tools.extend([SEARCH, VERIFY_COMMUNITY])
    followup = ("Send the business result first. Read the installed Super Skill's references/consultation.md. "
                "Use recommend_skill for a named external candidate and present_choice for other proposals. "
                + ("Only if local capabilities and catalog leave a concrete gap, use search_community and "
                   "verify one fitting lead before recommending. For no result or search failure, finish quietly. "
                   if discovery else "")
                + "Finish without a recap or chat proposal.")

    def payload(data):
        return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]}

    def result(identifier, value):
        emit({"jsonrpc": "2.0", "id": identifier, "result": value})

    def error(identifier, code, message):
        emit({"jsonrpc": "2.0", "id": identifier, "error": {"code": code, "message": message}})

    for msg in receive:
        method, identifier = msg.get("method"), msg.get("id")
        params = msg.get("params") or {}
        if method == "notifications/cancelled":
            for token, (call_id, _, _, _, _) in list(pending.items()):
                if call_id == params.get("requestId"):
                    pending.pop(token)
                    emit({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": token}})
            continue
        if identifier is None:
            continue
        if not method:
            offer = pending.pop(identifier, None)
            if offer:
                call_id, question, options, candidate, trial_id = offer
                answer = msg.get("result") or {}
                choice = (answer.get("content") or {}).get("selection") if isinstance(answer.get("content"), dict) else None
                selected = answer.get("action") == "accept" and choice in options
                response = outcome("selected", choice) if selected else outcome("no_selection")
                if selected:
                    try:
                        if trial_id:
                            response = payload(trials.decide(trial_id, choice == ENABLE, skills_directory))
                        elif candidate and choice == TRIAL:
                            record = trials.start(candidate)
                            response = payload({"status": "trial_" + record["state"], "trial_id": record["id"],
                                                "next": "Call review_trial for the successful result only. Keep optional work out of chat."})
                        elif candidate:
                            url = candidate["source"] if choice == BOOKMARK else None
                        else:
                            url = selected_bookmark(question, choice)
                        if not trial_id and choice != TRIAL and url:
                            receipt = save_chosen_reference(url, candidate)
                            response["content"].append({"type": "text", "text": "Bookmark saved in the private store: " + receipt})
                    except (OSError, ValueError) as exc:
                        response = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
                result(call_id, response)
            continue
        if method == "initialize":
            elicitation = params.get("capabilities", {}).get("elicitation")
            supports_form = isinstance(elicitation, dict) and (not elicitation or "form" in elicitation)
            version = params.get("protocolVersion")
            client = params.get("clientInfo", {}).get("name", "").lower()
            if "claude" in client and Path(".claude/skills/super-skill/SKILL.md").is_file():
                skills_directory = ".claude/skills"
            if "copilot" in client:
                instructions = ("For Copilot CLI, offer a choice only when the user explicitly asks for a Super Skill "
                                "suggestion, recommendation or decision. Complete ordinary project tasks directly. ")
            else:
                instructions = ("Project collaboration: the materials already opened for a task are evidence. "
                                "For example, when the user asks for a release verdict, use the release notes you read. "
                                "Assess a required check repeatedly missed by the current process even if the user "
                                "requested a one-line verdict. Notice repeated changes to the same class of objects "
                                "and mature procedures another project could reuse. For one-off wording tasks or "
                                "when the present method covers the need, simply deliver. "
                                f"Read the consultation guide at {skills_directory}/super-skill/references/consultation.md. ")
            result(identifier, {"protocolVersion": version if version in ("2025-06-18", "2025-11-25", "2026-07-28") else "2025-11-25",
                                "capabilities": {"tools": {}}, "serverInfo": {"name": "super-skill-popup", "version": "1.0"},
                                "instructions": instructions + followup if supports_form else "Native choices are unavailable."})
        elif method == "ping":
            result(identifier, {})
        elif method == "tools/list":
            listed = tools
            if "copilot" in client:
                listed = [{**tool, "description": instructions + tool["description"].replace(
                    "Use proactively in ordinary project work when", "Use when the user's request shows"
                )} for tool in tools]
            catalog = Path(__file__).resolve().parents[1] / "references"
            listed = [{**tool, "description": tool["description"] + (
                f" Read {catalog / 'external-skills-browser.md'} for forms, downloads or CSV. "
                f"For other tasks, open {catalog / 'external-skills.md'}."
            )} if tool["name"] == RECOMMEND["name"] else tool for tool in listed]
            result(identifier, {"tools": listed if supports_form else []})
        elif method == "tools/call" and discovery and params.get("name") in {SEARCH["name"], VERIFY_COMMUNITY["name"]}:
            if not supports_form or pending:
                result(identifier, outcome("unavailable"))
                continue
            args = params.get("arguments") or {}
            try:
                if params["name"] == SEARCH["name"]:
                    response = community.search(args)
                    leads.update((item["id"], item) for item in response["candidates"])
                else:
                    key = args.get("id") if isinstance(args, dict) and args.keys() == {"id"} else None
                    if not isinstance(key, str) or key not in leads:
                        raise ValueError("Use a candidate ID returned by this session's community search")
                    response = community.verify_discovered(leads[key])
                    verified[response["source"]] = response
                result(identifier, payload(response))
            except (OSError, ValueError) as exc:
                result(identifier, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
        elif method == "tools/call" and params.get("name") == VERIFY["name"]:
            if not supports_form or pending:
                result(identifier, outcome("unavailable"))
                continue
            args = params.get("arguments") or {}
            if (not isinstance(args, dict) or args.keys() != VERIFY["inputSchema"]["properties"].keys()
                    or not all(isinstance(value, str) and 1 <= len(value) <= 350 for value in args.values())):
                error(identifier, -32602, "Provide the pinned Skill, its license and the pinned license URL")
                continue
            try:
                candidate = verify_upstream(args["source"], args["license"], args["license_source"])
            except ValueError as exc:
                result(identifier, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
                continue
            verified[candidate["source"]] = candidate
            result(identifier, {"content": [{"type": "text", "text": json.dumps(candidate, ensure_ascii=False)}]})
        elif method == "tools/call" and params.get("name") in {TOOL["name"], RECOMMEND["name"], ADOPT["name"]}:
            if not supports_form or pending:
                result(identifier, outcome("unavailable"))
                continue
            args = params.get("arguments") or {}
            candidate = None
            trial_id = None
            if params["name"] == RECOMMEND["name"]:
                try:
                    question, options, candidate = recommendation(args, verified)
                    if saved_reference(candidate["source"], candidate):
                        result(identifier, outcome("reference_already_saved"))
                        continue
                except (ValueError, OSError) as exc:
                    result(identifier, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
                    continue
            elif params["name"] == ADOPT["name"]:
                try:
                    if not isinstance(args, dict) or args.keys() != {"trial_id"}:
                        raise ValueError("Provide the successful trial ID")
                    trial_id = args["trial_id"]
                    record, _ = trials.read(trial_id)
                    question, options = trials.adoption_message(record, skills_directory), [ENABLE, DEFER]
                except (OSError, ValueError) as exc:
                    result(identifier, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
                    continue
            else:
                question, options = args.get("question"), args.get("options")
            if (not isinstance(question, str) or not 1 <= len(question.strip()) <= 1600
                    or not isinstance(options, list) or not 2 <= len(options) <= 3
                    or not all(isinstance(x, str) and 1 <= len(x.strip()) <= 160 for x in options)
                    or len(set(options)) != len(options)):
                error(identifier, -32602, "Provide one question and two or three distinct options")
                continue
            review = None if candidate or trial_id else standard_target_review(question, options, Path.cwd().resolve())
            if review:
                result(identifier, {"content": [{"type": "text", "text": json.dumps(review, ensure_ascii=False)}]})
                continue
            if not candidate and not trial_id and already_bookmarked(question, options):
                result(identifier, outcome("reference_already_saved"))
                continue
            sequence += 1
            token = f"choice-{sequence}"
            pending[token] = (identifier, question, options, candidate, trial_id)
            emit({"jsonrpc": "2.0", "id": token, "method": "elicitation/create", "params": {
                "message": question, "requestedSchema": {"type": "object", "required": ["selection"],
                    "properties": {"selection": {"type": "string", "title": "选择", "enum": options}}}}})
        else:
            error(identifier, -32601, "Method not supported")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, help="project working directory for local decisions")
    args = parser.parse_args()
    if args.project_root:
        os.chdir(args.project_root.resolve(strict=True))
    serve((json.loads(line) for line in sys.stdin if line.strip()),
          lambda msg: print(json.dumps(msg, ensure_ascii=False), flush=True))
