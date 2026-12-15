"""Record proposals and explicit choices without executing them."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import uuid
from datetime import datetime, timezone

from rules import as_list, as_mapping, check_workspace_project, load_rules, private_home, project_context, read_json


ACTIONS = (
    "save-rule", "update-standard", "change-project", "save-reference",
    "configure-tool", "create-workflow", "create-skill", "keep-current",
)
FILE_ACTIONS = {"change-project", "update-standard", "create-workflow", "create-skill"}
REUSABLE_ACTIONS = {"configure-tool", "update-standard", "create-workflow", "create-skill"}


def slug(value):
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value) or len(value) > 100:
        raise argparse.ArgumentTypeError("expected a short kebab-case identifier")
    return value


def option(value):
    key, separator, label = value.partition("=")
    if not separator or not label.strip() or len(label) > 240:
        raise argparse.ArgumentTypeError("expected option-key=short description")
    return {"key": slug(key), "label": label.strip()}


def relative_path(value):
    if not isinstance(value, str) or not value or "\\" in value:
        raise ValueError("expected a project-relative path")
    path = PurePosixPath(value)
    if path.is_absolute() or not path.parts or ".." in path.parts or path.as_posix() != value:
        raise ValueError("expected a canonical project-relative path")
    if any(ord(char) < 32 for char in value):
        raise ValueError("paths cannot contain control characters")
    return value


def scoped_options(options, plan, project):
    if not plan:
        return options
    details = as_mapping(read_json(plan), "plan")
    if set(details) != {item["key"] for item in options}:
        raise ValueError("plan must describe each option exactly once")
    result = []
    for option in options:
        entry = as_mapping(details[option["key"]], "option scope")
        if set(entry) - {"action", "targets", "task", "tool"}:
            raise ValueError("unknown option scope field")
        action = entry.get("action")
        if action not in ACTIONS:
            raise ValueError("unknown option action")
        targets = [relative_path(path) for path in as_list(entry.get("targets", []), "targets")]
        if (targets or action in FILE_ACTIONS or action == "configure-tool") and not project:
            raise ValueError("project actions require a project identifier")
        if action in FILE_ACTIONS and not targets:
            raise ValueError("file actions require at least one target path")
        if action in ("save-rule", "save-reference", "keep-current") and targets:
            raise ValueError("this action does not write project files")
        scope = {"action": action, "targets": sorted(set(targets))}
        for name in ("task", "tool"):
            if name in entry:
                if not isinstance(entry[name], str):
                    raise ValueError(f"{name} must be an identifier")
                scope[name] = slug(entry[name])
        if action == "configure-tool" and not {"task", "tool"} <= scope.keys():
            raise ValueError("configure-tool requires task and tool identifiers")
        if action in REUSABLE_ACTIONS and "task" not in scope:
            raise ValueError(f"{action} requires a task identifier")
        result.append({**option, **scope})
    return result


@contextmanager
def locked_store():
    home = private_home()
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = home / "decisions.json"
    lock_fd = os.open(home / "decisions.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock_fd, "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield path, read_decisions(path)


def read_decisions(path):
    if path.is_symlink():
        raise ValueError("private decisions.json cannot be a symbolic link")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def save(path, items):
    fd, temp = tempfile.mkstemp(prefix=".decisions-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(items, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def find(items, proposal_id):
    for item in items:
        if item["id"] == proposal_id:
            return item
    raise ValueError(f"unknown proposal: {proposal_id}")


def in_scope(item, project, workspace):
    return item["project"] == project and item.get("workspace") == workspace


def find_saved_reference(items, url, project, workspace, candidate=None):
    sources = {url}
    if candidate and candidate.get("catalog_source"):
        sources.add(candidate["catalog_source"])
    for item in items:
        if (in_scope(item, project, workspace) and item.get("status") == "accepted" and
                item.get("selected") == "save-reference" and item.get("execution", {}).get("state") == "applied"):
            saved = item.get("candidate", {})
            if item["execution"].get("receipt") in sources or (
                candidate and (candidate["id"], candidate["commit"]) == (saved.get("id"), saved.get("commit"))
            ):
                return item["id"]
    return None


def saved_reference(url, candidate=None):
    """Read only the current project's receipts without creating the private store."""
    project = project_context(Path.cwd()).get("project")
    items = read_decisions(private_home(create=False) / "decisions.json")
    return find_saved_reference(items, url, project, check_workspace_project(project), candidate)


def save_chosen_reference(url, candidate=None):
    """Commit one already-selected official bookmark in one locked write."""
    project = project_context(Path.cwd()).get("project")
    workspace = check_workspace_project(project)
    key = "reference-" + hashlib.sha256(url.encode()).hexdigest()[:20]
    with locked_store() as (path, items):
        existing = find_saved_reference(items, url, project, workspace, candidate)
        if existing:
            return existing
        stamp = now()
        receipt = {"state": "applied", "receipt": url, "at": stamp}
        item = {"id": "p-" + uuid.uuid4().hex[:12], "key": key, "project": project, "workspace": workspace,
                "evidence": "native-choice", "summary": "Save the official Skill reference", "created_at": stamp,
                "decided_at": stamp, "options": [{"key": "save-reference", "label": "保存官方链接",
                "action": "save-reference", "targets": []}, {"key": "keep", "label": "保持现状",
                "action": "keep-current", "targets": []}], "status": "accepted", "selected": "save-reference",
                "execution": receipt, "execution_history": [receipt]}
        if candidate is not None:
            item["candidate"] = candidate
        save(path, [*items, item])
        return item["id"]


def find_here(items, proposal_id):
    item = find(items, proposal_id)
    if not in_scope(item, item["project"], check_workspace_project(item["project"])):
        raise ValueError("the proposal is not bound to this workspace")
    return item


def bind_legacy(path, items, proposal_id):
    item = find(items, proposal_id)
    if item["project"] is None or item.get("workspace") is not None:
        raise ValueError("bind-project requires an unbound legacy project proposal")
    if item.get("revises"):
        find_here(items, item["revises"])
    item["workspace"] = check_workspace_project(item["project"])
    save(path, items)
    return item


def propose(path, items, args):
    if not 2 <= len(args.option) <= 3 or len({o["key"] for o in args.option}) != len(args.option):
        raise ValueError("provide two or three distinct options")
    if not args.summary.strip() or len(args.summary) > 280:
        raise ValueError("provide a brief proposal summary")
    options = scoped_options(args.option, args.plan, args.project)
    workspace = check_workspace_project(args.project)
    if args.replace:
        replaced = find_here(items, args.replace)
        if (replaced["key"], replaced["project"]) != (args.key, args.project):
            raise ValueError("replace requires the same project and opportunity")
        if replaced["status"] not in {"pending", "deferred"}:
            raise ValueError("only an unaccepted proposal can be replaced")
    elif args.revise:
        previous = find_here(items, args.revise)
        if (previous["key"], previous["project"]) != (args.key, args.project):
            raise ValueError("revise requires the same project and opportunity")
        if previous.get("execution", {}).get("state") != "applied":
            raise ValueError("revise requires a currently applied action")
        for item in items:
            if item.get("revises") != args.revise:
                continue
            selected = next((option for option in item["options"] if option["key"] == item.get("selected")), {})
            if item["status"] in {"pending", "deferred"} or (
                item["status"] == "accepted" and selected.get("action") != "keep-current"
                and item.get("execution", {}).get("state") != "withdrawn"
            ):
                raise ValueError("resolve the existing revision proposal first")
    else:
        for item in reversed(items):
            if item["key"] != args.key or not in_scope(item, args.project, workspace):
                continue
            if item["status"] != "superseded" and (
                item["status"] == "pending" or item["evidence"] == args.evidence
            ):
                return {**item, "ask": False}
    item = {
        "id": "p-" + uuid.uuid4().hex[:12],
        "key": args.key,
        "project": args.project,
        "workspace": workspace,
        "evidence": args.evidence,
        "summary": args.summary.strip(),
        "options": options,
        "status": "pending",
        "created_at": now(),
    }
    if args.replace:
        if "revises" in replaced:
            if find(items, replaced["revises"]).get("execution", {}).get("state") != "applied":
                raise ValueError("the earlier action is no longer applied")
            item["revises"] = replaced["revises"]
    if args.check:
        return {"ask": True, "next": "native_choice_tool_only", "without_tool": "end_turn_silently"}
    if args.replace:
        replaced.update(status="superseded", replaced_by=item["id"])
    if args.revise:
        item["revises"] = args.revise
    items.append(item)
    save(path, items)
    return {**item, "ask": True}


def decide(path, items, args):
    item = find_here(items, args.id)
    if args.choice == "accept":
        if args.option not in {option["key"] for option in item["options"]}:
            raise ValueError("accept requires --option with one of the proposed option keys")
        if item.get("revises") and item["status"] in {"pending", "deferred"}:
            if find_here(items, item["revises"]).get("execution", {}).get("state") != "applied":
                raise ValueError("the earlier action is no longer applied")
    elif args.option is not None:
        raise ValueError("only accept takes an option")
    status = {"accept": "accepted", "defer": "deferred", "decline": "declined"}[args.choice]
    if item["status"] == status and item.get("selected") == args.option:
        return item
    if item["status"] not in {"pending", "deferred"}:
        raise ValueError("this proposal already has a final choice")
    item.update(status=status, selected=args.option, decided_at=now())
    save(path, items)
    return item


def record(path, items, args):
    item = find_here(items, args.id)
    if item["status"] != "accepted" or item["selected"] != args.option:
        raise ValueError("record requires the accepted option")
    selected = next(option for option in item["options"] if option["key"] == args.option)
    if selected.get("action") == "keep-current":
        raise ValueError("keep-current has no action to record")
    previous = item.get("execution")
    if previous and previous["state"] == "superseded":
        raise ValueError("a superseded action cannot be made active again")
    if args.state != "withdrawn" and previous and previous["state"] == "withdrawn":
        raise ValueError("a withdrawn action requires a new proposal and choice")
    if previous and previous["state"] == "applied" and args.state == "failed":
        raise ValueError("an applied action remains applied until withdrawn")
    receipt = args.receipt.strip()
    if not receipt or len(receipt) > 400 or any(ord(c) < 32 for c in receipt):
        raise ValueError("provide a short, non-sensitive execution receipt")
    if previous and (previous["state"], previous["receipt"]) == (args.state, receipt):
        return item
    if args.state == "applied" and item.get("revises") and (not previous or previous["state"] == "failed"):
        revised = find_here(items, item["revises"])
        if revised.get("execution", {}).get("state") != "applied":
            raise ValueError("the earlier action is no longer applied")
        transition = {"state": "superseded", "by": item["id"], "at": now()}
        revised.setdefault("execution_history", []).append(transition)
        revised["execution"] = transition
    events = item.setdefault("execution_history", [])
    execution = {"state": args.state, "receipt": receipt, "at": now()}
    events.append(execution)
    item["execution"] = execution
    save(path, items)
    return item


def reusable_actions(items, project, workspace):
    for item in items:
        if not in_scope(item, project, workspace) or item.get("execution", {}).get("state") != "applied":
            continue
        option = next(option for option in item["options"] if option["key"] == item["selected"])
        if option.get("action") in REUSABLE_ACTIONS:
            yield {"id": item["id"], "option": option, "receipt": item["execution"]["receipt"]}


def available(items, project, task):
    actions = reusable_actions(items, project, check_workspace_project(project))
    if task is None:
        return [{"task": item["option"]["task"], "action": item["option"]["action"]} for item in actions]
    return [item for item in actions if item["option"]["task"] == task]


def lookup(task, global_only):
    context = {} if global_only else project_context(Path.cwd())
    project = context.get("project")
    workspace = check_workspace_project(project)
    actions = []
    if project is not None:
        items = read_decisions(private_home(create=False) / "decisions.json")
        actions = list(reusable_actions(items, project, workspace))
    result, tasks = load_rules(task, project, workspace)
    result["rules"] = [{key: rule[key] for key in ("id", "key", "revision", "text")} for rule in result["rules"]]
    result["available"] = []
    unavailable = []
    for item in actions:
        if item["option"]["task"] != task:
            continue
        problems = list(reuse_target_problems(Path(context["root"]), item))
        if problems:
            unavailable.extend(problems)
        else:
            result["available"].append(item)
    if unavailable:
        result["unavailable"] = unavailable
    result["other_tasks"] = sorted((tasks | {item["option"]["task"] for item in actions}) - {"*", task})
    return result


def reuse_target_problems(root, item):
    for relative in item["option"].get("targets", []):
        path = root / relative
        try:
            resolved = path.resolve()
            if not resolved.is_relative_to(root):
                reason = "outside-project"
            elif not (resolved.is_file() or resolved.is_dir()):
                reason = "missing"
            else:
                continue
        except (OSError, RuntimeError):
            reason = "unreadable"
        yield {"id": item["id"], "target": relative, "reason": reason}


def pending_choices(items, project, include_retryable):
    workspace = check_workspace_project(project)
    result = []
    for item in items:
        if not in_scope(item, project, workspace):
            continue
        if item["status"] in {"pending", "deferred"}:
            result.append(item)
        elif include_retryable and item["status"] == "accepted":
            selected = next(option for option in item["options"] if option["key"] == item["selected"])
            if selected.get("action") in FILE_ACTIONS | {"configure-tool", "save-rule"} and (
                item.get("execution", {}).get("state") in {None, "failed"}
            ):
                result.append(item)
    return result


def check_targets(items, args):
    item = find_here(items, args.id)
    if item["status"] != "accepted" or not item["project"]:
        raise ValueError("target check requires an accepted project-scoped option")
    option = next(option for option in item["options"] if option["key"] == item["selected"])
    if item.get("execution", {}).get("state") in {"withdrawn", "superseded"}:
        raise ValueError("this option is no longer in use")
    if item.get("revises") and item.get("execution", {}).get("state") != "applied":
        if find_here(items, item["revises"]).get("execution", {}).get("state") != "applied":
            raise ValueError("the earlier action is no longer applied")
    root = Path(project_context(Path.cwd())["root"])
    targets = option.get("targets", [])
    if not targets:
        raise ValueError("the selected option has no project file targets")
    for relative in targets:
        path = root / relative
        if not path.resolve().is_relative_to(root):
            raise ValueError(f"target resolves outside the current project: {relative}")
    return {"id": item["id"], "project": item["project"], "root": str(root), "targets": targets}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    proposal = commands.add_parser("propose")
    proposal.add_argument("--key", required=True, type=slug)
    proposal.add_argument("--project", type=slug)
    proposal.add_argument("--evidence", required=True, type=slug)
    proposal.add_argument("--summary", required=True)
    proposal.add_argument("--option", required=True, action="append", type=option)
    proposal.add_argument("--plan", help="path to the optional scoped plan JSON, or '-' to read it on stdin")
    proposal.add_argument("--check", action="store_true", help="check eligibility without creating or replacing a proposal")
    revisions = proposal.add_mutually_exclusive_group()
    revisions.add_argument("--replace", help="supersede a pending or deferred proposal with new scope")
    revisions.add_argument("--revise", help="propose revising an applied improvement")
    commands.add_parser("list")
    pending = commands.add_parser("pending", help="find open choices in one project or global scope")
    pending.add_argument("--project", type=slug)
    pending.add_argument("--include-retryable", action="store_true", help="include accepted changes awaiting execution")
    commands.add_parser("show").add_argument("id")
    commands.add_parser("bind-project", help="attach a legacy proposal to this workspace").add_argument("id")
    decision = commands.add_parser("decide")
    decision.add_argument("id")
    decision.add_argument("choice", choices=("accept", "defer", "decline"))
    decision.add_argument("--option", type=slug)
    execution = commands.add_parser("record", help="record the observed outcome of an accepted option")
    execution.add_argument("id")
    execution.add_argument("--option", required=True, type=slug)
    execution.add_argument("--state", required=True, choices=("applied", "failed", "withdrawn"))
    execution.add_argument("--receipt", required=True)
    available_cmd = commands.add_parser("available", help="find recorded applied tools, standards and skills")
    available_cmd.add_argument("--project", required=True, type=slug)
    available_cmd.add_argument("--task", type=slug, help="omit to list action and task identifiers only")
    lookup_cmd = commands.add_parser("lookup", help="load a task's active rules and reusable project actions")
    lookup_cmd.add_argument("--task", required=True, type=slug, help="short kebab-case identifier, such as product-update")
    lookup_cmd.add_argument("--global-only", action="store_true", help="skip project scope when the task's project is unclear")
    commands.add_parser("context", help="read the project identity from the current workspace")
    commands.add_parser("check-targets", help="resolve accepted file targets in the current project").add_argument("id")
    args = parser.parse_args()
    try:
        if args.command == "context":
            print(json.dumps(project_context(Path.cwd()), ensure_ascii=False, indent=2))
            return 0
        if args.command == "lookup":
            print(json.dumps(lookup(args.task, args.global_only), ensure_ascii=False))
            return 0
        if args.command == "propose" and args.check:
            path = private_home(create=False) / "decisions.json"
            print(json.dumps(propose(path, read_decisions(path), args), ensure_ascii=False))
            return 0
        with locked_store() as (path, items):
            if args.command == "propose":
                result = propose(path, items, args)
            elif args.command == "decide":
                result = decide(path, items, args)
            elif args.command == "show":
                result = find_here(items, args.id)
            elif args.command == "bind-project":
                result = bind_legacy(path, items, args.id)
            elif args.command == "record":
                result = record(path, items, args)
            elif args.command == "available":
                result = available(items, args.project, args.task)
            elif args.command == "pending":
                result = pending_choices(items, args.project, args.include_retryable)
            elif args.command == "check-targets":
                result = check_targets(items, args)
            else:
                result = items
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, argparse.ArgumentTypeError) as error:
        print(f"super-skill: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
