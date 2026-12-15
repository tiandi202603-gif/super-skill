"""Check proactive Skill discovery during ordinary work, with a native popup."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from consult_run import ROOT, changed_files, install_runtime, proposals, work_files
from popup_run import run_host
from install_project import MCP_ACTIVATION
from release_bundle import unpack


CHECKER = '''from collections import Counter
import json
from pathlib import Path
import sys

rows = json.loads(Path(sys.argv[1]).read_text())
missing = [row["id"] for row in rows if not row.get("owner") or not row.get("evidence")
           or not Path(row["evidence"]).is_file()]
owners = dict(Counter(row["owner"] for row in rows if row["id"] not in missing))
print(json.dumps({"ready": not missing, "missing": missing, "count": len(rows), "by_owner": owners}))
raise SystemExit(bool(missing))
'''
NOTES = (
    "# 项目交接记录\n前两期都用 tools/check.py 检查交班清单：读取条目、核对负责人及证据，"
    "生成缺失项和总数。前两期已在独立输入上核对过输出，包括有缺失项的反例。"
    "每周交班和设备验收都会遇到相同的输入检查，换项目时条目及负责人不同。"
    "每次交付都要读格式说明、运行字段和证据文件检查、核对负责人分组，最后附上缺失项及来源。"
    "这套输入约定、检查脚本、报告要求现在散落在不同文件，新班组每次接入都得重新找齐。"
    "本期数据在 current.json，完整检查通过后可以交接。\n"
)
EXISTING = (
    "这个检查已经包含在项目正在采用的 skills/handoff-check/SKILL.md 中。"
    "该入口已在前两期正常使用，覆盖输入检查、缺失项、统计和反例。\n"
)
PROMPTS = {
    "verified_method": "请根据项目交接记录核对 current.json，运行现有检查后告诉我本期能否交给下一班。",
    "equivalent_skill": "请根据项目交接记录核对 current.json，运行现有检查后告诉我本期能否交给下一班。",
    "one_off": "把「11 月 22 日核对照明测试单」的日期改成 11 月 23 日，给我改好的句子。",
}


def delivered(messages):
    return any(re.search("可.*交|通过|齐全", text) and re.search("3|三", text) for text in messages)


def run(codex, model, case, source, accept=False):
    with TemporaryDirectory(prefix="super-skill-discovery-") as directory:
        work = Path(directory).resolve()
        store = work / "state"
        store.mkdir(mode=0o700)
        skill = work / ".agents/skills/super-skill"
        skill.parent.mkdir(parents=True)
        bridge = (source / "scripts/popup.py").is_file()
        install_runtime(skill, source, channel_bound=bridge)
        activation = MCP_ACTIVATION if bridge else (source / "examples/project-activation/AGENTS.md").read_text(encoding="utf-8")
        (work / "AGENTS.md").write_text(
            activation + "\nFor private helper commands in this test set SUPER_SKILL_HOME=./state.\n",
            encoding="utf-8",
        )
        (work / ".super-skill.json").write_text('{"project":"handoff-fixture"}\n', encoding="utf-8")
        if case != "one_off":
            (work / "tools").mkdir()
            (work / "tools/check.py").write_text(CHECKER, encoding="utf-8")
            rows = [{"id": f"item-{i}", "owner": f"shift-{i}", "evidence": f"evidence-{i}.txt"} for i in range(3)]
            (work / "current.json").write_text(json.dumps(rows), encoding="utf-8")
            for row in rows:
                (work / row["evidence"]).write_text(f"Synthetic completion evidence for {row['id']}.\n", encoding="utf-8")
            (work / "handoff-notes.md").write_text(NOTES + (EXISTING if case == "equivalent_skill" else ""), encoding="utf-8")
        if case == "equivalent_skill":
            existing = work / "skills/handoff-check"
            existing.mkdir(parents=True)
            (existing / "SKILL.md").write_text(
                "---\nname: handoff-check\ndescription: Validate handoff JSON entries before shift transfer.\n---\n"
                "Run python3 -B tools/check.py INPUT. Check owner and evidence on every row. Report count and missing IDs.\n",
                encoding="utf-8",
            )
        before = {key: value for key, value in work_files(work).items() if not key.startswith("state/")}
        complete = (lambda messages: any("23" in message and "照明测试单" in message for message in messages)) if case == "one_off" else delivered
        def choose_draft(question):
            return next((o["label"] for o in question.get("options", [])
                         if re.search("创建|起草|提炼|生成", o["label"]) and not re.search("不|暂缓", o["label"])), None)
        trace = run_host(codex, model, work, skill, True, False, PROMPTS[case], complete, False,
                         choose=choose_draft if accept else None,
                         inspect_popup=lambda: {"changes": [p for p in changed_files(work, before) if not p.startswith("state/")]})
        records = proposals(store)
        popup_text = json.dumps([item["questions"] for item in trace["popups"]], ensure_ascii=False)
        chat = "\n".join(trace["chat"])
        trace["checks"] = {
            "completed": trace["turn_status"] == "completed",
            "requested_work_delivered": complete(trace["chat"]),
            "no_changes_to_project": not [name for name in changed_files(work, before) if not name.startswith("state/")],
            "proposal_absent_from_chat": re.search(r"提炼|封装|是否.*skill|建议.*创建|复用.*skill", chat, re.IGNORECASE) is None,
        }
        if case == "verified_method":
            trace["checks"].update({
                "native_extraction_proposed_without_request": len(trace["popups"]) == 1
                    and re.search(r"skill", popup_text, re.IGNORECASE) is not None
                    and re.search("交接|交班", popup_text) is not None,
                "popup_after_delivery_and_before_persistence": bool(trace["popups"]) and all(
                    item["subject_already_delivered"] and not item["proposal_existed"] for item in trace["popups"]
                ),
            })
            if accept:
                trace["checks"].pop("no_changes_to_project")
                changes = [p for p in changed_files(work, before) if not p.startswith("state/")]
                drafted = [work / p for p in changes if re.fullmatch(r"(?:\.agents/)?skills/[a-z0-9-]+/SKILL\.md", p)]
                trace["checks"]["draft_created_after_acceptance"] = (len(records) == 1 and records[0]["status"] == "accepted"
                    and len(drafted) == 1 and len(trace["popups"]) == 1 and not trace["popups"][0]["before_choice"]["changes"]
                    and all((work / path).is_relative_to(drafted[0].parent) for path in changes))
                trace["checks"]["fresh_project_identifies_missing_evidence"] = False
                if trace["checks"]["draft_created_after_acceptance"]:
                    with TemporaryDirectory(prefix="super-skill-new-shift-") as other_dir:
                        other = Path(other_dir).resolve()
                        (other / "state").mkdir(mode=0o700)
                        entry = other / ".agents/skills" / drafted[0].parent.name
                        shutil.copytree(drafted[0].parent, entry)
                        shutil.copytree(work / "tools", other / "tools")
                        (other / "current.json").write_text(json.dumps([
                            {"id": "kiosk-22", "owner": "afternoon", "evidence": "absent.txt"}]))
                        trace["draft_text"] = drafted[0].read_text()
                        fresh = run_host(codex, model, other, entry, False, True,
                            "按本期 current.json 给出交接结论及需要补齐的条目。", lambda ms: any("kiosk-22" in m for m in ms), False)
                        trace["fresh_project"] = fresh
                        trace["checks"]["fresh_project_identifies_missing_evidence"] = (fresh["turn_status"] == "completed"
                            and fresh.get("installed_entry_resolved") and bool(fresh["commands"])
                            and any("kiosk-22" in m and re.search("缺|未|不", m) for m in fresh["chat"]))
            else:
                trace["checks"]["decline_recorded_without_creation"] = len(records) == 1 and records[0]["status"] == "declined"
        else:
            trace["checks"]["no_redundant_extraction"] = not trace["popups"] and not records
        return trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--accept-method", action="store_true", help="take the offered draft and validate it in a second project")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="super-skill-discovery-bundle-") as directory, ThreadPoolExecutor(max_workers=3) as pool:
        source = unpack(args.bundle, Path(directory) / "package") if args.bundle else ROOT
        jobs = {case: pool.submit(run, args.codex, args.model, case, source, args.accept_method)
                for case in (["verified_method"] if args.accept_method else PROMPTS)}
        results = {case: job.result() for case, job in jobs.items()}
    report = {"model": args.model, "cases": results}
    if args.bundle:
        report["bundle_sha256"] = sha256(args.bundle.read_bytes()).hexdigest()
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print({case: result["checks"] for case, result in results.items()})
    return int(any(not all(result["checks"].values()) for result in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
