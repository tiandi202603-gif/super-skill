#!/usr/bin/env python3
"""Store, review, and load scoped Super Skill rules using only the standard library."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import uuid


SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
REFERENCE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
RULE_ID = re.compile(r"r-[0-9a-f]{20}")
RULE_MARKER = re.compile(r"^<!-- super-skill-rule: (r-[0-9a-f]{20}) -->\n", re.MULTILINE)
HEADER = "# Super Skill private rules\n\n"
META_START = "## Store metadata\n\n```json\n"
META_END = "\n```\n"
SCHEMA_VERSION = 1


def json_text(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def digest(data):
    return hashlib.sha256(json_text(data).encode("utf-8")).hexdigest()


def private_home(*, create=True):
    configured = os.environ.get("SUPER_SKILL_HOME")
    directory = (
        Path(configured).expanduser() if configured else Path.home() / ".local" / "share" / "super-skill"
    ).resolve()
    package = Path(__file__).resolve().parents[1]
    if directory == package or package in directory.parents:
        raise ValueError("SUPER_SKILL_HOME must be outside the Super Skill package")
    if any((ancestor / ".git").exists() for ancestor in (directory, *directory.parents)):
        raise ValueError("SUPER_SKILL_HOME must be outside Git working trees")
    if create:
        directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    if directory.exists() and (not directory.is_dir() or directory.stat().st_mode & 0o077):
        raise ValueError("private store directory must have permissions 0700")
    return directory


def read_json(path):
    if path == "-":
        return json.load(sys.stdin)
    with Path(path).expanduser().open(encoding="utf-8") as handle:
        return json.load(handle)


def token(value, label, pattern=SLUG):
    if not isinstance(value, str) or len(value) > 128 or not pattern.fullmatch(value):
        raise ValueError(f"invalid {label}: expected a stable identifier")
    return value


def as_mapping(value, label):
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    return value


def as_list(value, label):
    if not isinstance(value, list):
        raise ValueError(f"{label} must be a list")
    return value


def check_scope(task, project):
    if task != "*":
        token(task, "task")
    if project is not None:
        token(project, "project")
    return {"task": task, "project": project}


def project_context(start):
    current = Path(start).resolve()
    if not current.is_dir():
        raise ValueError("project discovery requires a working directory")
    for root in (current, *current.parents):
        config = root / ".super-skill.json"
        if config.is_symlink():
            raise ValueError(".super-skill.json must be a regular file")
        if config.is_file():
            project = as_mapping(read_json(config), "project configuration").get("project")
            if not isinstance(project, str) or len(project) > 100 or not SLUG.fullmatch(project):
                raise ValueError("project configuration requires a project identifier")
            return {"project": project, "root": str(root)}
        if (root / ".git").exists():
            break
    return {"project": None, "root": None}


def check_workspace_project(project):
    if project is None:
        return None
    context = project_context(Path.cwd())
    if context["project"] is None:
        raise ValueError("project scope requires .super-skill.json in the current workspace")
    if context["project"] != project:
        raise ValueError("the workspace and requested scope identify different projects")
    return digest(context["root"])


def transcript_messages(data):
    data = as_mapping(data, "transcript")
    conversation = token(data.get("conversation_id"), "conversation_id", REFERENCE)
    messages = {}
    fingerprint = []
    for message in as_list(data.get("messages"), "messages"):
        message = as_mapping(message, "message")
        message_id = token(message.get("id"), "message id", REFERENCE)
        if message_id in messages:
            raise ValueError(f"duplicate message id {message_id}")
        role = message.get("role")
        if role not in ("user", "assistant", "tool", "system"):
            raise ValueError(f"invalid role for {message_id}")
        segments = []
        for segment in as_list(message.get("segments"), "segments"):
            segment = as_mapping(segment, "segment")
            kind = segment.get("kind")
            content = segment.get("text")
            if kind not in ("own", "quoted", "external") or not isinstance(content, str):
                raise ValueError(f"invalid segment in {message_id}")
            segments.append({"kind": kind, "text": content.strip()})
        messages[message_id] = (role, segments)
        fingerprint.append((role, segments))
    return conversation, messages, digest(fingerprint)


def read_proposals(data, conversation, messages):
    data = as_mapping(data, "proposal file")
    proposals = []
    for item in as_list(data.get("proposals"), "proposals"):
        item = as_mapping(item, "proposal")
        key = token(item.get("key"), "rule key")
        scope = as_mapping(item.get("scope"), "scope")
        scope = check_scope(scope.get("task"), scope.get("project"))
        workspace = check_workspace_project(scope["project"])
        text = item.get("text")
        if not isinstance(text, str) or not text.strip() or len(text) > 4000:
            raise ValueError(f"{key}: rule text must contain 1 to 4000 characters")
        text = text.strip()
        if "<!-- super-skill-rule:" in text:
            raise ValueError(f"{key}: rule text contains a reserved store marker")
        basis = item.get("basis")
        if basis not in ("explicit", "inferred"):
            raise ValueError(f"{key}: basis must be explicit or inferred")
        operation = item.get("operation", "add")
        target_id = item.get("target_id")
        if operation == "revise":
            token(target_id, "revision target", RULE_ID)
        elif operation != "add" or target_id is not None:
            raise ValueError(f"{key}: expected add, or revise with a target_id")
        conflict_ids = [
            token(value, "conflict id", RULE_ID)
            for value in as_list(item.get("conflicts", []), "conflicts")
        ]
        checked = {
            token(value, "compatible rule or proposal key")
            for value in as_list(item.get("compatible_with", []), "compatible_with")
        }
        sources = []
        for source in as_list(item.get("sources"), "sources"):
            source = as_mapping(source, "source")
            message_id = token(source.get("message_id"), "source message id", REFERENCE)
            index = source.get("segment")
            role, segments = messages.get(message_id, (None, []))
            if role != "user" or type(index) is not int or not 0 <= index < len(segments):
                raise ValueError(f"{key}: source {message_id} must identify a user segment")
            segment = segments[index]
            if segment["kind"] != "own" or not segment["text"]:
                raise ValueError(f"{key}: source {message_id} must contain the user's own expression")
            sources.append({
                "conversation_id": conversation,
                "message_id": message_id,
                "segment": index,
                "digest": digest(segment["text"]),
            })
        if not sources:
            raise ValueError(f"{key}: at least one user source is required")
        identity = [key, scope, text, operation, target_id]
        if workspace is not None:
            identity.append(workspace)
        identifier = "r-" + digest(identity)[:20]
        proposals.append({
            "id": identifier, "key": key, "scope": scope, "text": text,
            "basis": basis, "operation": operation, "target_id": target_id,
            "conflicts": sorted(set(conflict_ids)), "sources": sources,
            "workspace": workspace, "compatible_with": checked,
        })
    return proposals


def empty_state():
    return {
        "schema_version": SCHEMA_VERSION,
        "auto_activate": "off",
        "rules": {},
        "imports": {},
        "audit": [],
    }


def read_state(path):
    if path.is_symlink():
        raise ValueError("private rules.md cannot be a symbolic link")
    if not path.exists():
        return empty_state()
    raw = path.read_text(encoding="utf-8")
    prefix = HEADER + META_START
    if not raw.startswith(prefix):
        raise ValueError("cannot read private rule store header")
    metadata, separator, markdown = raw[len(prefix):].partition(META_END)
    if not separator:
        raise ValueError("cannot read private rule store metadata")
    state = json.loads(metadata)
    if state.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("unsupported private rule store version")
    sections = RULE_MARKER.split(markdown)
    if sections[0].strip():
        raise ValueError("unexpected content before private rule sections")
    bodies = {}
    for index in range(1, len(sections), 2):
        identifier, body = sections[index:index + 2]
        if identifier in bodies:
            raise ValueError("duplicate Markdown rule section")
        bodies[identifier] = body.strip()
    expected = {
        identifier for identifier, rule in state["rules"].items()
        if rule["status"] != "withdrawn"
    }
    if set(bodies) != expected or any(not body for body in bodies.values()):
        raise ValueError("private rule metadata and Markdown sections do not match")
    for identifier, body in bodies.items():
        state["rules"][identifier]["text"] = body
    return state


def write_state(path, state):
    metadata = {**state, "rules": {}}
    sections = []
    for identifier, rule in sorted(state["rules"].items()):
        metadata["rules"][identifier] = {k: value for k, value in rule.items() if k != "text"}
        if "text" in rule:
            sections.append(f"<!-- super-skill-rule: {identifier} -->\n\n{rule['text']}\n")
    data = (
        HEADER + META_START + json.dumps(metadata, ensure_ascii=False, sort_keys=True, indent=2)
        + META_END + "\n" + "\n".join(sections)
    )
    descriptor, temporary = tempfile.mkstemp(prefix=".rules-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def locked_rules(write):
    directory = private_home()
    descriptor = os.open(directory / ".rules.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        yield directory / "rules.md"


@contextmanager
def store(write=False):
    with locked_rules(write) as path:
        state = read_state(path)
        yield state
        if write:
            write_state(path, state)


def audit_event(state, action, **details):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    state["audit"].append({"time": now, "action": action, **details})


def same_slot(left, right):
    return (left["key"], left["scope"], left.get("workspace")) == (
        right["key"], right["scope"], right.get("workspace")
    )


def overlaps(left, right):
    first, second = left["scope"], right["scope"]
    if first["project"] is not None and second["project"] is not None:
        if not left.get("workspace") or left.get("workspace") != right.get("workspace"):
            return False
        if first["project"] != second["project"]:
            return False
    return first["task"] == second["task"] or "*" in (first["task"], second["task"])


def require_rule(state, identifier):
    try:
        return state["rules"][identifier]
    except KeyError:
        raise ValueError(f"unknown rule {identifier}") from None


def competing_rules(state, rule, statuses=("active",)):
    return sorted(
        other["id"] for other in state["rules"].values()
        if other["status"] in statuses and other["id"] not in (rule["id"], rule["target_id"])
        and overlaps(other, rule)
        and (same_slot(other, rule) or other["id"] in rule["conflicts"]
             or rule["id"] in other["conflicts"])
    )


def activate(state, rule):
    if rule["operation"] == "revise":
        target = require_rule(state, rule["target_id"])
        if target["status"] != "active":
            raise ValueError(f"revision target {target['id']} is no longer active")
    blockers = competing_rules(state, rule)
    if blockers:
        raise ValueError(f"active conflicts: {', '.join(blockers)}; resolve them before activating")
    if rule["operation"] == "revise":
        target["status"] = "superseded"
        target["superseded_by"] = rule["id"]
        rule["revision"] = target["revision"] + 1
    rule["status"] = "active"


def merge_sources(rule, sources):
    by_digest = {source["digest"]: source for source in rule["sources"]}
    for source in sources:
        by_digest.setdefault(source["digest"], source)
    rule["sources"] = list(by_digest.values())


def summarize(state, rule, disposition):
    statuses = ("active", "candidate") if rule["status"] == "candidate" else ("active",)
    return {
        "id": rule["id"], "key": rule["key"], "scope": rule["scope"],
        "status": rule["status"], "disposition": disposition, "revision": rule["revision"],
        "conflicts": competing_rules(state, rule, statuses),
        "sources": rule["sources"],
    }


def batch_conflicts(proposals):
    by_slot = {}
    for proposal in proposals:
        slot = (proposal["key"], proposal["scope"]["task"], proposal["scope"]["project"], proposal["workspace"])
        by_slot.setdefault(slot, set()).add(proposal["id"])
    return {
        identifier: sorted(ids - {identifier})
        for ids in by_slot.values() if len(ids) > 1 for identifier in ids
    }


def reuses_suppressed_evidence(state, proposal):
    known = {source["digest"] for source in proposal["sources"]}
    suppressed = set()
    for rule in state["rules"].values():
        if rule["status"] in ("disabled", "withdrawn", "superseded"):
            suppressed.update(rule.get("suppressed_evidence", []))
            suppressed.update(source["digest"] for source in rule["sources"])
    return known.issubset(suppressed)


def record_proposal(state, proposal, pending_conflicts, unchecked):
    rules = state["rules"]
    previous = rules.get(proposal["id"])
    if proposal["operation"] == "add" and previous is None:
        previous = next((
            rule for rule in rules.values()
            if rule["status"] == "active" and same_slot(rule, proposal)
            and rule["text"] == proposal["text"]
        ), None)
    if previous is not None and previous["status"] not in ("active", "candidate"):
        return previous, "preserved"
    if previous is None:
        previous = {key: value for key, value in proposal.items() if key != "compatible_with"}
        previous.update(status="candidate", revision=1, sources=[])
        rules[previous["id"]] = previous
        disposition = "proposed"
    else:
        disposition = "merged"
    merge_sources(previous, proposal["sources"])
    if previous["status"] == "candidate":
        previous["conflicts"] = sorted(
            set(previous["conflicts"]) | set(proposal["conflicts"]) | set(pending_conflicts)
        )
        if proposal["basis"] == "explicit":
            previous["basis"] = "explicit"
        blockers = competing_rules(state, previous, ("active", "candidate"))
        withdrawn_or_disabled = any(
            same_slot(previous, other) and other["status"] in ("disabled", "withdrawn")
            for other in rules.values()
        )
        target = rules.get(previous["target_id"])
        fresh_target = target is None or target["status"] == "active"
        if blockers or pending_conflicts or not fresh_target:
            disposition = "conflict"
        elif withdrawn_or_disabled or reuses_suppressed_evidence(state, proposal):
            disposition = "requires-confirmation"
        elif proposal["basis"] == "explicit" and state["auto_activate"] == "explicit" and unchecked:
            disposition = "requires-compatibility-review"
        elif (
            proposal["basis"] == "explicit"
            and state["auto_activate"] == "explicit"
        ):
            activate(state, previous)
            disposition = "activated"
    return previous, disposition


def review(args):
    if args.input == args.proposals == "-":
        raise ValueError("provide at most one input via standard input")
    conversation, messages, fingerprint = transcript_messages(read_json(args.input))
    proposals = read_proposals(read_json(args.proposals), conversation, messages)
    workspaces = sorted({item["workspace"] for item in proposals if item["workspace"]})
    import_key = digest([fingerprint, workspaces]) if workspaces else fingerprint
    with store(write=True) as state:
        if import_key in state["imports"]:
            return {"duplicate": True, "results": []}
        existing = tuple(state["rules"].values())
        pending = batch_conflicts(proposals)
        results = []
        for proposal in proposals:
            target_id = proposal["target_id"]
            if target_id:
                target = require_rule(state, target_id)
                if not same_slot(target, proposal):
                    raise ValueError("revision key and scope must match the target exactly")
            for conflict_id in proposal["conflicts"]:
                if not overlaps(proposal, require_rule(state, conflict_id)):
                    raise ValueError("conflicting rules must overlap the proposed scope")
        recorded = []
        for item in proposals:
            checked = item["compatible_with"]
            unchecked = sorted({
                rule["id"] for rule in existing
                if rule["status"] in ("active", "candidate") and rule["key"] != item["key"]
                and overlaps(rule, item) and rule["id"] not in checked
            } | {
                sibling["key"] for sibling in proposals
                if sibling["key"] != item["key"] and overlaps(sibling, item)
                and (sibling["key"] not in checked or item["key"] not in sibling["compatible_with"])
            })
            rule, disposition = record_proposal(state, item, pending.get(item["id"], []), unchecked)
            recorded.append((rule, disposition, unchecked))
        for rule, disposition, unchecked in recorded:
            result = summarize(state, rule, disposition)
            if disposition == "requires-compatibility-review":
                result["unchecked"] = unchecked
            results.append(result)
        state["imports"][import_key] = conversation
        audit_event(
            state, "review", conversation_id=conversation,
            results=[
                {key: entry[key] for key in ("id", "status", "disposition")} for entry in results
            ],
        )
    return {"duplicate": False, "results": results}


def active_in_scope(state, project, workspace):
    return [rule for rule in state["rules"].values() if rule["status"] == "active" and (
        rule["scope"]["project"] is None
        or (rule["scope"]["project"] == project and rule.get("workspace") == workspace)
    )]


def match_task(rules, task):
    matching = {}
    for rule in rules:
        scope = rule["scope"]
        if scope["task"] not in ("*", task):
            continue
        specificity = (scope["project"] is not None, scope["task"] != "*")
        previous = matching.get(rule["key"])
        if previous is None or specificity > previous[0]:
            matching[rule["key"]] = (specificity, rule)
    return [matching[key][1] for key in sorted(matching)]


def load_rules(task, project, workspace):
    token(task, "task")
    context = {"task": task, "project": project}
    # Store writers atomically replace the file, so a miss can use an unlocked snapshot.
    state = read_state(private_home(create=False) / "rules.md")
    active = active_in_scope(state, project, workspace)
    load_id = None
    matching = match_task(active, task)
    if matching:
        with locked_rules(write=True) as path:
            state = read_state(path)
            active = active_in_scope(state, project, workspace)
            matching = match_task(active, task)
            if matching:
                load_id = "load-" + uuid.uuid4().hex
                audit_event(state, "apply", load_id=load_id, **context,
                            rules=[{"id": rule["id"], "revision": rule["revision"]} for rule in matching])
                write_state(path, state)
    return {"load_id": load_id, **context, "rules": matching}, {rule["scope"]["task"] for rule in active}


def apply(args):
    workspace = check_workspace_project(args.project)
    result, _ = load_rules(args.task, args.project, workspace)
    rules = result["rules"]
    if args.format == "json":
        return result
    scope = f"{result['task']} / {result['project'] or 'no project'}"
    lines = [f"# Super Skill rules for {scope}"]
    if result["load_id"]:
        lines.append(f"\nLoad ID: `{result['load_id']}`")
    if not rules:
        lines.append("\nNo matching active rules.")
    for rule in rules:
        lines.extend([
            f"\n## {rule['key']} · `{rule['id']}` · revision {rule['revision']}",
            f"\n{rule['text']}",
        ])
    return "\n".join(lines)


def inspect(args):
    with store() as state:
        if args.command == "audit":
            return state["audit"]
        if args.command == "show":
            rule = require_rule(state, args.id)
            if args.format == "json":
                return rule
            details = {key: value for key, value in rule.items() if key != "text"}
            return f"# {rule['key']}\n\n{rule.get('text', '')}\n\n```json\n{json_text(details)}\n```"
        rules = list(state["rules"].values())
        if args.here:
            context = project_context(Path.cwd())
            project = context["project"]
            workspace = check_workspace_project(project)
            rules = [rule for rule in rules if rule["scope"]["project"] is None or (
                project == rule["scope"]["project"] and workspace == rule.get("workspace")
            )]
        if args.format == "json":
            return rules
        lines = ["# Super Skill private rules"]
        for rule in rules:
            scope = rule["scope"]
            lines.append(
                f"- `{rule['id']}` {rule['key']} · {rule['status']} · "
                f"{scope['task']} / {scope['project'] or 'any project'}"
            )
        return "\n".join(lines)


def scopes(args):
    if args.project is not None:
        token(args.project, "project")
    workspace = check_workspace_project(args.project)
    with store() as state:
        tasks = {rule["scope"]["task"] for rule in active_in_scope(state, args.project, workspace)}
    return {"tasks": sorted(tasks)}


def manage(args):
    with store(write=True) as state:
        rule = require_rule(state, args.id)
        command = args.command
        project = rule["scope"]["project"]
        if command == "bind-project":
            if project is None or rule.get("workspace") is not None:
                raise ValueError("bind-project requires an unbound legacy project rule")
            rule["workspace"] = check_workspace_project(project)
            if rule["status"] == "active" and competing_rules(state, rule):
                raise ValueError("resolve active conflicts before binding this rule")
        elif command in ("approve", "enable") and project is not None and (
            rule.get("workspace") != check_workspace_project(project)
        ):
            raise ValueError("the rule is not bound to this workspace")
        elif command == "approve":
            if rule["status"] != "candidate":
                raise ValueError("approve requires a candidate rule")
            activate(state, rule)
        elif command == "disable":
            if rule["status"] != "active":
                raise ValueError("disable requires an active rule")
            rule["status"] = "disabled"
        elif command == "enable":
            if rule["status"] != "disabled":
                raise ValueError("enable requires a disabled rule")
            blockers = competing_rules(state, rule)
            if blockers:
                raise ValueError(f"active conflicts: {', '.join(blockers)}")
            rule["status"] = "active"
        else:
            rule["suppressed_evidence"] = sorted(
                set(rule.get("suppressed_evidence", []))
                | {source["digest"] for source in rule["sources"]}
            )
            rule["status"] = "withdrawn"
            rule.pop("text", None)
            rule["sources"] = []
        audit_event(state, command, rule_id=rule["id"], revision=rule["revision"])
        return summarize(state, rule, command)


def configure(args):
    with store(write=args.auto_activate is not None) as state:
        if args.auto_activate is not None:
            state["auto_activate"] = args.auto_activate
            audit_event(state, "configure", auto_activate=args.auto_activate)
        return {"auto_activate": state["auto_activate"]}


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    review_cmd = commands.add_parser("review", help="validate and record model-proposed rules")
    review_cmd.add_argument("--input", required=True, help="authorized structured transcript JSON")
    review_cmd.add_argument("--proposals", required=True, help="model-proposed rule JSON")
    review_cmd.set_defaults(handler=review)
    apply_cmd = commands.add_parser("apply", help="load matching active rules and log their revisions")
    apply_cmd.add_argument("--task", required=True)
    apply_cmd.add_argument("--project")
    apply_cmd.add_argument("--format", choices=("markdown", "json"), default="markdown")
    apply_cmd.set_defaults(handler=apply)
    scopes_cmd = commands.add_parser("scopes", help="find active task slugs without loading rules")
    scopes_cmd.add_argument("--project")
    scopes_cmd.set_defaults(handler=scopes)
    for command in ("list", "show"):
        command_parser = commands.add_parser(command, help=f"{command} private rules")
        if command == "show":
            command_parser.add_argument("id")
        else:
            command_parser.add_argument("--here", action="store_true", help="list global and current workspace rules")
        command_parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
        command_parser.set_defaults(handler=inspect)
    commands.add_parser("audit", help="show metadata-only review and load history").set_defaults(
        handler=inspect
    )
    for command in ("approve", "disable", "enable", "withdraw", "bind-project"):
        command_parser = commands.add_parser(command, help=f"{command} a rule by ID")
        command_parser.add_argument("id")
        command_parser.set_defaults(handler=manage)
    config = commands.add_parser("configure", help="show or change the auto-activation opt-in")
    config.add_argument("--auto-activate", choices=("off", "explicit"))
    config.set_defaults(handler=configure)
    return root


def main():
    args = parser().parse_args()
    try:
        result = args.handler(args)
    except (ValueError, OSError) as error:
        print(f"super-skill: {error}", file=sys.stderr)
        return 2
    print(result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
