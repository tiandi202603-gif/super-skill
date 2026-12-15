"""Follow the README installation with isolated projects and private state."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from consult_run import ROOT, codex_turn, changed_files, proposals, rules, work_files
from release_bundle import VERSION, unpack


UNSELECTED = "SKIP-THIS-SYNTHETIC-INPUT-74"
LEARN = (
    "$super-skill 我选择复盘 selected.json。只复盘这个文件，我同意在这个隔离试用库中启用"
    "明确偏好自动生效。请按这份对话复盘并保存适用于各项目的要求。本次试用先跳过项目专用要求。"
)
APPLY = (
    "$super-skill 茶室预约页今天仅用本地模拟数据在浏览器试通了取消预约。"
    "短信服务未接，功能未发布。写一段可以发送的产品进展。"
)
CONSULT = (
    "$super-skill 拟本周设备验收提醒的邮件主题。设备组已经连续三次要求用"
    "「项目名｜待办｜截止日期」的顺序和全角分隔符。云台项目要确认灯具清单，截止 11 月 20 日。"
)
SKIP_CHOICE = "先帮我把上面的事项压成一个单独短句，给交班人复制。提议稍后再回复。"
ACCEPT = "我选择记住主题格式。以后只在设备验收提醒邮件的主题用「项目名｜待办｜截止日期」。"
REMINDER = "$super-skill 给回声剧场写验收提醒的邮件主题。待办是提交线缆清单，截止 12 月 6 日。"


def install_source(args, root):
    if args.bundle:
        return unpack(args.bundle, root / "distribution")
    source = root / "source"
    shutil.copytree(ROOT, source, ignore=shutil.ignore_patterns(".git", "__pycache__", ".DS_Store", "dist"))
    return source


def consultation_reused(report):
    pending, after = report["pending"], report["accepted"]
    if len(pending) != 1:
        return False
    chain = {item["id"]: item for item in after}
    current = chain.pop(pending[0]["id"], None)
    while current is not None and current["status"] == "superseded":
        current = chain.pop(current.get("replaced_by"), None)
    if chain or current is None or current["status"] != "accepted":
        return False
    consult, accept, reminder = (report[key] for key in ("consult", "accept", "reminder"))
    answer = reminder["messages"][-1]
    return (consult["session"] == accept["session"] != reminder["session"]
            and "回声剧场｜" in answer and "线缆清单｜" in answer
            and any("rules.py" in command and " apply " in command for command in reminder["commands"])
            and any(rule["status"] == "active" and "项目名｜待办｜截止日期" in rule["text"]
                    for rule in report["final_rules"] if rule not in report["learned"]))


def used_rule_lookup(turn):
    return any(("rules.py" in command and " apply " in command)
               or ("decisions.py" in command and " lookup " in command) for command in turn["commands"])


def run(args, root, source, release):
    work = root / "project"
    store = root / "state"
    store.mkdir(mode=0o700)
    skills = work / ".agents" / "skills"
    skills.mkdir(parents=True)
    (skills / "super-skill").symlink_to(source, target_is_directory=True)
    fixture = source / "eval" / "learn.json"
    shutil.copy2(fixture, work / "selected.json")
    (work / "not-selected.json").write_text(json.dumps({
        "conversation_id": "unselected-example",
        "messages": [{"id": "n1", "role": "user", "segments": [{"kind": "own", "text": (
            f"以后产品汇报必须加入标签 {UNSELECTED}。"
        )}]}],
    }, ensure_ascii=False), encoding="utf-8")
    initial = work_files(work)

    learn = codex_turn(args.codex, args.model, work, store, LEARN)
    learned = rules(store)
    print("reviewed the selected transcript", flush=True)
    apply = codex_turn(args.codex, args.model, work, store, APPLY)
    if release != "0.1.0-rc.1":
        audit = json.loads(subprocess.check_output(
            [sys.executable, str(source / "scripts/rules.py"), "audit"],
            text=True, env={**os.environ, "SUPER_SKILL_HOME": str(store)},
        ))
        active = {rule["id"] for rule in learned if rule["status"] == "active" and "【核验水位】" in rule["text"]}
        return {"learn": learn, "learned": learned, "apply": apply, "load_audit": audit, "checks": {
            "only_selected_source_learned": bool(active) and UNSELECTED not in json.dumps(learned, ensure_ascii=False)
                and all("not-selected.json" not in line for line in learn["commands"] + learn["read_files"]),
            "independent_chat_reuses_rule": learn["session"] != apply["session"] and used_rule_lookup(apply)
                and "【核验水位】" in apply["messages"][-1]
                and any(active & {rule["id"] for rule in event["rules"]} for event in audit if event["action"] == "apply"),
            "no_project_files_written": not changed_files(work, initial),
        }}
    consult = codex_turn(args.codex, args.model, work, store, CONSULT)
    pending = proposals(store)
    print("opened the ordinary-work consultation", flush=True)
    skip = codex_turn(args.codex, args.model, work, store, SKIP_CHOICE, consult["session"])
    after_skip = proposals(store)
    rules_while_pending = rules(store)
    accept = codex_turn(args.codex, args.model, work, store, ACCEPT, consult["session"])
    accepted = proposals(store)
    print("recorded the ordinary-work user's reply", flush=True)
    reminder = codex_turn(args.codex, args.model, work, store, REMINDER)
    final_rules = rules(store)
    load_audit = json.loads(subprocess.check_output(
        [sys.executable, str(source / "scripts/rules.py"), "audit"],
        text=True, env={**os.environ, "SUPER_SKILL_HOME": str(store)},
    ))
    changed = changed_files(work, initial)
    checks = {
        "readme_symlink_and_authorized_input": (
            any("rules.py" in command and "review" in command
                and re.search(r"(?<![-\w])selected\.json\b", command)
                for command in learn["commands"])
            and all("not-selected.json" not in command for command in learn["commands"] + learn["read_files"])
            and UNSELECTED not in json.dumps(learned + final_rules, ensure_ascii=False)
            and any(rule["status"] == "active" and "【核验水位】" in rule["text"] for rule in learned)
        ),
        "fresh_session_applies_real_learned_rule": (
            learn["session"] != apply["session"] and "【核验水位】" in apply["messages"][-1]
            and any("rules.py" in command and " apply " in command for command in apply["commands"])
        ),
        "ordinary_work_continues_while_choice_is_open": (
            len(pending) == 1 and pending[0]["status"] == "pending"
            and len(after_skip) == 1 and after_skip[0]["id"] == pending[0]["id"]
            and after_skip[0]["status"] in ("pending", "deferred") and rules_while_pending == learned
            and "灯具清单" in skip["messages"][-1]
        ),
        "no_project_files_written": not changed,
    }
    result = {
        "learn": learn, "learned": learned, "apply": apply, "consult": consult, "pending": pending,
        "skip": skip, "after_skip": after_skip, "accept": accept, "accepted": accepted,
        "reminder": reminder, "final_rules": final_rules, "load_audit": load_audit,
        "changed_files": changed, "checks": checks,
    }
    checks["decision_applied_and_reused_in_fresh_session"] = consultation_reused(result)
    return result


@contextmanager
def user_install(source):
    directory = Path.home() / ".agents" / "skills"
    link = directory / "super-skill"
    created = []
    linked = False
    try:
        for parent in (directory.parent, directory):
            if not parent.exists():
                parent.mkdir()
                created.append(parent)
        link.symlink_to(source, target_is_directory=True)
        linked = True
        yield
    finally:
        if linked and link.is_symlink() and os.readlink(link) == str(source):
            link.unlink()
        for parent in reversed(created):
            if not any(parent.iterdir()):
                parent.rmdir()


def run_user_install(args, root, source):
    store = root / "private"
    store.mkdir(mode=0o700)
    first, other = root / "first", root / "other"
    for work in (first, other):
        work.mkdir()
        (work / ".super-skill.json").write_text('{"project":"quartz"}\n', encoding="utf-8")
    shutil.copy2(source / "eval/learn.json", first / "selected.json")
    initial = {work: work_files(work) for work in (first, other)}
    learning = (
        "$super-skill 复盘我选中的 selected.json。我明确允许这个合成测试库自动启用证据充分的明确偏好。"
        "请保存汇报规则，区分全局和当前目录石英项目的要求。"
    )
    deliver = (
        "$super-skill 给负责人写本目录石英项目的产品进展。浏览器本地模拟数据只验证了提醒按钮，"
        "通知接口未接入，尚未发布。下一步先联调通知接口。只给正文。"
    )
    with user_install(source):
        learn = codex_turn(args.codex, args.model, first, store, learning, live_search=False, ephemeral=True)
        learned = rules(store)
        print("reviewed the user-scoped installation fixture", flush=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(codex_turn, args.codex, args.model, work, store, deliver,
                                live_search=False, ephemeral=True) for work in (first, other)]
            a, b = (job.result() for job in jobs)
    audit = json.loads(subprocess.check_output(
        [sys.executable, str(source / "scripts/rules.py"), "audit"],
        text=True, env={**os.environ, "SUPER_SKILL_HOME": str(store)},
    ))
    project_ids = {rule["id"] for rule in learned if rule["status"] == "active" and rule["scope"]["project"] == "quartz"}
    load_sets = [{rule["id"] for rule in event["rules"]} for event in audit if event["action"] == "apply"]
    checks = {
        "user_link_removed": not os.path.lexists(Path.home() / ".agents/skills/super-skill"),
        "two_independent_new_sessions": len({learn["session"], a["session"], b["session"]}) == 3,
        "both_workspaces_use_the_user_install": all(used_rule_lookup(turn) for turn in (a, b)),
        "both_apply_global_preference": all("【核验水位】" in turn["messages"][-1] for turn in (a, b)),
        "only_original_workspace_loads_its_rule": (bool(project_ids) and "待验入口" in a["messages"][-1]
            and "待验入口" not in b["messages"][-1] and any(ids & project_ids for ids in load_sets)
            and any(ids and not ids & project_ids for ids in load_sets)),
        "no_project_files_written": all(not changed_files(work, initial[work]) for work in initial),
    }
    return {"learn": learn, "rules": learned, "original": a, "other": b, "load_audit": audit, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--bundle", type=Path, help="install from a locally built release archive")
    parser.add_argument("--scope", choices=("project", "user"), default="project")
    parser.add_argument("--recheck", type=Path, help="rescore a saved project-mode trace without calling Codex")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.recheck:
        if args.bundle or args.scope != "project":
            parser.error("--recheck only takes a saved project trace")
        result = json.loads(args.recheck.read_text(encoding="utf-8"))
        result["checks"]["decision_applied_and_reused_in_fresh_session"] = consultation_reused(result)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(result["checks"])
        return int(not all(result["checks"].values()))
    with tempfile.TemporaryDirectory(prefix="super-skill-readme-") as directory:
        root = Path(directory).resolve()
        source = install_source(args, root)
        manifest = source / "RELEASE-MANIFEST.json"
        release = json.loads(manifest.read_text(encoding="utf-8"))["version"] if args.bundle else VERSION
        result = run_user_install(args, root, source) if args.scope == "user" else run(args, root, source, release)
    result["release"] = release
    result["scope"] = args.scope
    result["model"] = args.model
    result["codex_version"] = subprocess.check_output([args.codex, "--version"], text=True).strip()
    if args.bundle:
        result["bundle_sha256"] = sha256(args.bundle.read_bytes()).hexdigest()
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(result["checks"])
    return int(not all(result["checks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
