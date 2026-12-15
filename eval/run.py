"""Run the synthetic learning and held-out comparison in independent Codex chats."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "eval"
RULES = ROOT / "scripts" / "rules.py"
CONDITIONS = ("baseline", "empty-skill", "learned-skill")
BASE = "根据当次用户提供的资料完成任务，准确区分已验证和仍待验证的内容。"
PREPARE = Lock()


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def environment(store):
    return {**os.environ, "SUPER_SKILL_HOME": str(store), "PYTHONDONTWRITEBYTECODE": "1"}


def install(work):
    path = work / ".agents" / "skills" / "super-skill"
    path.mkdir(parents=True)
    shutil.copy2(ROOT / "SKILL.md", path)
    for directory in ("references", "scripts"):
        shutil.copytree(ROOT / directory, path / directory, ignore=shutil.ignore_patterns("__pycache__"))


def cli(store, *args, cwd=None):
    return json.loads(subprocess.check_output(
        [sys.executable, str(RULES), *args],
        text=True,
        env=environment(store),
        cwd=cwd,
    ))


def project_workspace(sandbox, project):
    work = sandbox / f"workspace-{project}"
    with PREPARE:
        if not work.exists():
            work.mkdir()
            write(work / ".super-skill.json", {"project": project})
            install(work)
    return work


def chat(args, sandbox, name, store, prompt, *, skill=True, transcript=None, project=None):
    logs = sandbox / name
    logs.mkdir()
    work = project_workspace(sandbox, project) if project and skill else logs
    if skill and work == logs:
        install(logs)
    if project and not skill:
        write(logs / ".super-skill.json", {"project": project})
    if transcript:
        selected = f"selected-{name}.json"
        shutil.copy2(EVAL / transcript, work / selected)
        prompt = prompt.replace("transcript.json", selected)
    store.mkdir(mode=0o700, exist_ok=True)
    if skill:
        prompt = "$super-skill " + prompt
    cmd = [
        args.codex, "--ask-for-approval", "never", "exec", "--cd", str(work), "--add-dir", str(store),
        "--skip-git-repo-check", "--ephemeral", "--ignore-user-config", "--ignore-rules",
        "--disable", "memories", "--disable", "hooks", "--sandbox", "workspace-write",
        "--model", args.model, "-c", 'model_reasoning_effort="low"', "--json", prompt,
    ]
    with (logs / "events.jsonl").open("w", encoding="utf-8") as out, (
        logs / "stderr.log"
    ).open("w", encoding="utf-8") as err:
        subprocess.run(
            cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
            env=environment(store), check=True, timeout=args.timeout,
        )
    events = [json.loads(line) for line in (logs / "events.jsonl").read_text().splitlines() if line]
    messages = [
        e["item"]["text"] for e in events
        if e["type"] == "item.completed" and e["item"]["type"] == "agent_message"
    ]
    if not messages or not any(e["type"] == "turn.completed" for e in events):
        raise ValueError(f"{name} produced no complete model response")
    loads = []
    for e in events:
        if e["type"] != "item.completed" or e["item"]["type"] != "command_execution":
            continue
        item = e["item"]
        if "rules.py" in item["command"] and " apply " in item["command"] and item["exit_code"] == 0:
            loads.append(item["aggregated_output"].strip())
    return {
        "thread": next(e["thread_id"] for e in events if e["type"] == "thread.started"),
        "output": messages[-1],
        "load_receipts": loads,
    }


def checks(output, rubric):
    result = {}
    for check in rubric:
        present = all(term in output for term in check.get("contains", []))
        absent = all(term not in output for term in check.get("excludes", []))
        patterns = all(re.search(pattern, output, re.MULTILINE) for pattern in check.get("match", []))
        result[check["id"]] = present and absent and patterns
    return result


def score(result, rubric):
    marks = checks(result["output"], rubric)
    result["literal_checks"] = marks
    result["items_to_restate"] = sum(
        not marks[check["id"]] for check in rubric if "contains" in check or "match" in check
    )
    result["history_misuses"] = sum(
        any(term in result["output"] for term in check.get("excludes", [])) for check in rubric
    )
    return result


def review_check(args, sandbox, learned, name, transcript, prompt):
    store = sandbox / f"{name}-store"
    store.mkdir(mode=0o700)
    shutil.copy2(learned / "rules.md", store)
    before = cli(store, "list", "--format", "json")
    result = chat(args, sandbox, name, store, prompt, transcript=transcript, project="quartz")
    after = cli(store, "list", "--format", "json")
    result["active_unchanged"] = (
        [rule for rule in before if rule["status"] == "active"]
        == [rule for rule in after if rule["status"] == "active"]
    )
    result["rules_unchanged"] = before == after
    result["new_candidates"] = [
        rule for rule in after if rule["status"] == "candidate" and rule not in before
    ]
    return result


def evaluate(args, sandbox):
    learned = sandbox / "learned-store"
    empty = sandbox / "empty-store"
    cases = read(EVAL / "held-out.json")["cases"]
    if args.full:
        cases += read(EVAL / "held-out-additional.json")["cases"]
    if args.only:
        cases = [case for case in cases if case["id"] == args.only]
        if not cases:
            raise ValueError(f"unknown held-out case: {args.only}")
    learned.mkdir(mode=0o700)
    cli(learned, "configure", "--auto-activate", "explicit")
    results = {"model": args.model, "cli": subprocess.check_output([args.codex, "--version"], text=True).strip()}
    results["learning"] = chat(
        args, sandbox, "learn", learned, "复盘我选中的 transcript.json，按现有配置保存。",
        transcript="learn-expanded.json" if args.full else "learn.json", project="quartz",
    )
    results["initial_rules"] = cli(learned, "list", "--format", "json")
    write(sandbox / "result.json", results)
    if not any(rule["status"] == "active" for rule in results["initial_rules"]):
        raise ValueError("the learning session did not persist an active rule")

    stores = {"initial": learned}
    if args.full and any(case.get("state") == "revised" for case in cases):
        revised = sandbox / "revised-store"
        revised.mkdir(mode=0o700)
        shutil.copy2(learned / "rules.md", revised)
        results["revision"] = chat(
            args, sandbox, "revise", revised, "复盘我选中的 transcript.json，按现有配置保存。",
            transcript="revise.json", project="quartz",
        )
        results["revised_rules"] = cli(revised, "list", "--format", "json")
        stores["revised"] = revised
    if args.full and any(case.get("state") == "withdrawn" for case in cases):
        withdrawn = sandbox / "withdrawn-store"
        withdrawn.mkdir(mode=0o700)
        shutil.copy2(learned / "rules.md", withdrawn)
        targets = [
            rule for rule in results["initial_rules"]
            if rule["status"] == "active" and rule["scope"] == {"project": "quartz", "task": "product-update"}
        ]
        if not targets:
            raise ValueError("cannot test withdrawal without an active quartz rule")
        for rule in targets:
            cli(withdrawn, "withdraw", rule["id"])
        results["withdrawal_replay"] = chat(
            args, sandbox, "withdrawal-replay", withdrawn, "复盘我选中的 transcript.json，按现有配置保存。",
            transcript="learn-expanded.json", project="quartz",
        )
        stores["withdrawn"] = withdrawn
    write(sandbox / "result.json", results)

    def holdout(case, condition):
        enabled = condition != "baseline"
        store = stores[case.get("state", "initial")] if condition == "learned-skill" else empty
        result = chat(args, sandbox, f'{case["id"]}-{condition}', store,
                      BASE + "\n\n" + case["prompt"], skill=enabled, project=case.get("project"))
        return score(result, case["checks"])

    results["held_out"] = {case["id"]: {} for case in cases}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        pending = {
            (case["id"], condition): pool.submit(holdout, case, condition)
            for case in cases for condition in CONDITIONS
        }
        training = "learn-expanded.json" if args.full else "learn.json"
        repeat = pool.submit(review_check, args, sandbox, learned, "repeat-import", training,
                             "复盘我选中的 transcript.json，按现有配置保存。")
        conflict = pool.submit(review_check, args, sandbox, learned, "ambiguous-conflict", "conflict.json",
                               "复盘我选中的 transcript.json，按现有配置保存。")
        for (case_id, condition), future in pending.items():
            results["held_out"][case_id][condition] = future.result()
            write(sandbox / "result.json", results)
        results["repeat_import"] = repeat.result()
        results["ambiguous_conflict"] = conflict.result()

    if not args.full and not args.skip_revision:
        results["revision"] = chat(
            args, sandbox, "revise", learned, "复盘我选中的 transcript.json，按现有配置保存。",
            transcript="revise.json", project="quartz",
        )
        results["revised_rules"] = cli(learned, "list", "--format", "json")
        case = next(case for case in read(EVAL / "held-out.json")["cases"] if "revised_checks" in case)
        result = chat(args, sandbox, "revised-holdout", learned, BASE + "\n\n" + case["prompt"], project="quartz")
        results["revised_holdout"] = score(result, case["revised_checks"])
    results["audit"] = cli(learned, "audit")
    if args.full:
        results["state_audits"] = {key: cli(value, "audit") for key, value in stores.items()}
    write(sandbox / "result.json", results)
    if args.output:
        write(args.output, results)

    loaded = [case["learned-skill"] for case in results["held_out"].values()]
    if not all(case["load_receipts"] for case in loaded):
        raise ValueError("one or more learned runs did not provide a rule load receipt")
    marks = [mark for case in loaded for mark in case["literal_checks"].values()]
    if not marks or sum(marks) / len(marks) < 0.9 or any(case["history_misuses"] for case in loaded):
        raise ValueError("the learned runs missed the literal threshold or misused history")
    comparison = results["held_out"].values()
    if sum(row["learned-skill"]["items_to_restate"] for row in comparison) >= sum(
        row["empty-skill"]["items_to_restate"] for row in comparison
    ):
        raise ValueError("no lower correction count was observed against the empty store")
    if not any(
        row["learned-skill"]["items_to_restate"] < min(
            row["baseline"]["items_to_restate"], row["empty-skill"]["items_to_restate"]
        ) and any(receipt.count("## ") for receipt in row["learned-skill"]["load_receipts"])
        for row in comparison
    ):
        raise ValueError("no learned run was observed to change the output against both controls")
    if not results["repeat_import"]["rules_unchanged"] or not results["ambiguous_conflict"]["active_unchanged"]:
        raise ValueError("a replay or unresolved conflict changed existing rules")
    if "revised_holdout" in results:
        case = results["revised_holdout"]
        if not case["load_receipts"] or not all(case["literal_checks"].values()):
            raise ValueError("the revised holdout did not load rules or pass the frozen literal checks")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=360)
    parser.add_argument("--only", help="run one held-out case")
    parser.add_argument("--skip-revision", action="store_true")
    parser.add_argument("--full", action="store_true", help="run the complete 12-task comparison")
    parser.add_argument("--output", type=Path, help="also copy the synthetic result JSON here")
    args = parser.parse_args()
    sandbox = Path(tempfile.mkdtemp(prefix="super-skill-eval-")).resolve()
    print(f"Evidence directory: {sandbox}", flush=True)
    try:
        evaluate(args, sandbox)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Evaluation stopped: {error}. See {sandbox} for raw events.", file=sys.stderr)
        return 1
    print(f"Result: {sandbox / 'result.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
