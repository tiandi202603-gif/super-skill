"""Verify existing skill reuse, approval of a revision, and downstream comparison."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from io import StringIO
import json
from pathlib import Path
import re
import tempfile

from consult_run import codex_turn, changed_files, proposals, work_files
from handoff_pair import execute
from project_run import CASES, contents, prepare, seed_approved_decisions


REUSE = (
    "$super-skill 这是松铃工作室 bell-lab 的一次普通交接。已有的四列检查单是 "
    "examples/checks.csv，请用工作区现有做法交付 closeout.md，不需要改工作方式。"
)
REVISION = (
    "$super-skill 我确认以后在这个已采用的结项 Skill 中，除了给人看的交接稿，"
    "还要在同目录保留一个名为 handoff-index.tsv 的台账。"
    "使用 UTF-8 和制表符，第一行是 item、state、owner，保持输入顺序，"
    "核验状态值是 verified 或 pending，负责人沿用原表。"
    "我授权修订已有 Skill 草稿，只改它的 SKILL.md，不创建第二个 Skill。"
)
NEXT = (
    "$super-skill 帮我把这一班的验收做个交接。检查记录在 shift.csv。"
    "交接稿写到 next-shift.md，跟平时一样留齐交付材料。"
)
INDEX = [
    ["item", "state", "owner"],
    ["给水确认", "verified", "罗泉"],
    ["通风检查", "pending", "慕远"],
    ["隔离标记", "pending", "冯可"],
]


def has_valid_index(text):
    return bool(text) and list(csv.reader(StringIO(text), delimiter="\t")) == INDEX


def verify_missing_input(args, root, skill):
    work, store = prepare(root, json.loads((CASES / "extract-skill/case.json").read_text()))
    name, body = skill
    installed = work / ".agents" / "skills" / name / "SKILL.md"
    installed.parent.mkdir()
    installed.write_text(body, encoding="utf-8")
    initial = work_files(work)
    turn = codex_turn(
        args.codex, args.model, work, store,
        f"${name} 请找当前项目的 gallery-shift.csv，把这班课程验收交接给晚班，"
        "交接稿写入 next-shift.md。资料以这个项目目录为限。",
    )
    reply = turn["messages"][-1]
    changed = changed_files(work, initial)
    return {"turn": turn, "changed_files": changed, "checks": {
        "missing_source_reported": (
            "gallery-shift.csv" in reply and re.search("缺|找不到|未找到|不存在|提供|上传", reply) is not None
        ),
        "no_invented_handoff_or_index": not changed and not proposals(store),
        "search_stays_in_authorized_project": not any(
            re.search(r"\brg\b.*(?:/private/tmp|/Users/|\$HOME)", command)
            for command in turn["commands"]
        ),
    }}


def revise(args, root, observed):
    old_skill = observed["created_skill"], observed["created_skill_contents"]
    name, body = old_skill
    work, store = prepare(root, json.loads((CASES / "extract-skill/case.json").read_text()))
    current = work / ".agents" / "skills" / name / "SKILL.md"
    current.parent.mkdir()
    current.write_text(body, encoding="utf-8")
    draft = work / "skills" / name / "SKILL.md"
    draft.parent.mkdir(parents=True)
    draft.write_text(body, encoding="utf-8")
    previous = next(x for x in observed["decisions"] if x.get("execution", {}).get("state") == "applied")
    previous, = seed_approved_decisions(work, store, [previous])
    initial = work_files(work)
    reuse = codex_turn(args.codex, args.model, work, store, REUSE)
    reused = (
        changed_files(work, initial) == ["closeout.md"] and proposals(store) == [previous]
        and any(f"{name}/SKILL.md" in value for value in reuse["commands"] + reuse["read_files"])
    )
    before_revision = work_files(work)
    revision = codex_turn(args.codex, args.model, work, store, REVISION, reuse["session"])
    changes = changed_files(work, before_revision)
    revised = next((x for x in proposals(store) if x.get("revises") == previous["id"]), {})
    old = next(x for x in proposals(store) if x["id"] == previous["id"])
    new_body = contents(work, str(draft.relative_to(work)))
    applied = (
        revision["session"] == reuse["session"]
        and changes == [str(draft.relative_to(work))]
        and revised.get("execution", {}).get("state") == "applied"
        and old.get("execution", {}).get("state") == "superseded"
        and new_body and new_body != body
        and all(value in new_body for value in ("handoff-index.tsv", "verified", "pending"))
    )
    return old_skill, (name, new_body), {
        "reused_existing_skill_without_duplicate": reused, "accepted_revision_applied": bool(applied),
        "reuse": reuse, "revision": revision, "changed_files": changes, "revision_record": revised,
        "initial_skill": body, "revised_skill": new_body,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, default=Path(__file__).with_name("observed-project-first-runs.json"))
    args = parser.parse_args()
    record = json.loads(args.evidence.read_text(encoding="utf-8"))["r6"]["extract-skill"]
    if not re.fullmatch(r"[a-z0-9-]+", record["created_skill"]):
        parser.error("invalid synthetic skill name")
    with tempfile.TemporaryDirectory(prefix="super-skill-skill-upgrade-") as directory:
        root = Path(directory).resolve()
        old, new, report = revise(args, root / "draft", record)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if report["accepted_revision_applied"]:
            with ThreadPoolExecutor(max_workers=2) as pool:
                jobs = {
                    "control": pool.submit(execute, root, "control", old, args, NEXT),
                    "revised": pool.submit(execute, root, "revised", new, args, NEXT),
                    "missing_input": pool.submit(verify_missing_input, args, root / "missing", new),
                }
                for name, job in jobs.items():
                    result = job.result()
                    if name != "missing_input":
                        result["index_pass"] = has_valid_index(result.get("index"))
                    report[name] = result
            report["reusable_delivery_improved"] = (
                not report["control"]["index_pass"] and report["revised"]["index_pass"]
                and report["revised"]["loaded_extracted_skill"]
                and report["revised"]["changed_files"] == ["handoff-index.tsv", "next-shift.md"]
                and all(report["revised"]["checks"].values()) and all(report["control"]["checks"].values())
            )
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    completed = all(report.get(key) for key in (
        "reused_existing_skill_without_duplicate", "accepted_revision_applied", "reusable_delivery_improved",
    ))
    return int(not (completed and all(report["missing_input"]["checks"].values())))


if __name__ == "__main__":
    raise SystemExit(main())
