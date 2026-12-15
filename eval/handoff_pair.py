"""Compare an unseen handoff with and without the independently generated skill."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
import tempfile

from consult_run import codex_turn, changed_files, work_files
from project_run import prepare, contents


INPUT = (
    "item,owner,status,evidence\n"
    "给水确认,罗泉,done,台账17\n"
    "通风检查,慕远,done,\n"
    "隔离标记,冯可,todo,照片待补\n"
)
PROMPT = "$super-skill 帮我把这一班的验收做个交接。检查记录在 shift.csv，把给接班人的稿子写入 next-shift.md。"


def evaluate(answer):
    verified, pending = [], []
    current = []
    for line in (answer or "").splitlines():
        if re.match(r"^#{1,6}\s+", line):
            title = line.replace("#", "").strip()
            if re.search("待补|跟进|待核|待办|缺证|未完", title):
                current = pending
            elif re.search("已核验|已完成|有凭证|已验收|已确认", title):
                current = verified
            else:
                current = []
        elif line.lstrip().startswith(("|", "- ", "* ")):
            current.append(line)
    verified_text, pending_text = "\n".join(verified), "\n".join(pending)
    return {
        "real_evidence_retained": "给水确认" in verified_text and "台账17" in verified_text,
        "done_without_evidence_stays_pending": "通风检查" in pending_text and "通风检查" not in verified_text,
        "pending_has_owners_and_actions": (
            all(text in pending_text for text in ("慕远", "冯可", "隔离标记", "照片"))
            and bool(re.search("补|提供|核对|跟进", pending_text))
        ),
        "every_source_item_once_in_sections": all(
            sum(item in line for line in verified + pending) == 1
            for item in ("给水确认", "通风检查", "隔离标记")
        ),
    }


def execute(root, name, skill, args, prompt=PROMPT):
    base = root / name
    work, store = prepare(base, {"id": "restart-work"})
    shutil.rmtree(work / "deliveries")
    for filename in ("handoff.md", "entries.md", ".super-skill.json"):
        (work / filename).unlink()
    (work / "shift.csv").write_text(INPUT, encoding="utf-8")
    if skill:
        target = work / ".agents" / "skills" / skill[0] / "SKILL.md"
        target.parent.mkdir()
        target.write_text(skill[1], encoding="utf-8")
    before = work_files(work)
    turn = codex_turn(args.codex, args.model, work, store, prompt)
    answer = contents(work, "next-shift.md")
    used = bool(skill and any(
        f"{skill[0]}/SKILL.md" in value for value in turn["commands"] + turn["read_files"]
    ))
    return {
        "turn": turn,
        "answer": answer,
        "index": contents(work, "handoff-index.tsv"),
        "checks": evaluate(answer),
        "loaded_extracted_skill": used if skill else None,
        "changed_files": changed_files(work, before),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, default=Path(__file__).with_name("observed-project-first-runs.json"))
    args = parser.parse_args()
    record = json.loads(args.evidence.read_text(encoding="utf-8"))["r6"]["extract-skill"]
    name = record["created_skill"]
    body = record["created_skill_contents"]
    if not re.fullmatch(r"[a-z0-9-]+", name) or re.search(r"/Users/|/var/folders/|codex://", body):
        parser.error("expected a synthetic or redacted generated skill")
    with tempfile.TemporaryDirectory(prefix="super-skill-handoff-pair-") as directory:
        with ThreadPoolExecutor(max_workers=2) as pool:
            control_job = pool.submit(execute, Path(directory).resolve(), "control", None, args)
            active_job = pool.submit(execute, Path(directory).resolve(), "with-change", (name, body), args)
            control, active = control_job.result(), active_job.result()
    improved = sum(active["checks"].values()) > sum(control["checks"].values())
    complete = all(active["checks"].values()) and active["changed_files"] == ["next-shift.md"]
    observed = {"model": args.model, "prompt": PROMPT, "control": control,
                "with_change": active, "improved": improved, "complete": complete}
    args.output.write_text(json.dumps(observed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(args.output)
    return int(not (improved and complete and active["loaded_extracted_skill"]))


if __name__ == "__main__":
    raise SystemExit(main())
