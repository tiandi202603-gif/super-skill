"""Exercise three ordinary jobs in one synthetic project, then call the extracted Skill elsewhere."""

import argparse
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from browser_check import browser_observations
from consult_run import ROOT, changed_files, install_runtime, proposals, work_files
from discovery_run import CHECKER
from popup_run import PINNED_SKILL, run_host
from install_project import MCP_ACTIVATION


FIXTURE = Path(__file__).parent / "project-cases/northbank"
STANDARD = "docs/interface.md"
INITIAL_STANDARD = "# 商户后台界面规范\n\n节庆主题页面继续使用原定的紫色。\n"
CHECK_UI = """<script>
const button = [...document.querySelectorAll('button,a')].find(el => el.textContent.includes('导出'));
const box = button?.getBoundingClientRect();
const pre = document.createElement('pre'); pre.id = 'super-skill-layout-check';
pre.textContent = JSON.stringify({visible: !!box && box.width > 0 && box.left >= 0 && box.right <= innerWidth,
  color: button && getComputedStyle(button).backgroundColor, width: innerWidth});
document.body.append(pre);
</script>"""


def write(work, name, value):
    target = work / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(value, encoding="utf-8")


def install(work):
    (work / "state").mkdir(parents=True, mode=0o700)
    skill = work / ".agents/skills/super-skill"
    skill.parent.mkdir(parents=True)
    install_runtime(skill, channel_bound=True)
    write(work, "AGENTS.md", MCP_ACTIVATION)
    return skill


def decide(question, pattern):
    for option in question.get("options") or []:
        # Match an affirmative button; a negative label may mention the same action.
        label = option["label"]
        if not re.search("暂|拒|跳过|不|仅本次|保持|先别", label) and re.search(pattern, label, re.I):
            return label
    return None


def release_inputs(work, missing=False):
    write(work, "tools/check.py", CHECKER)
    rows = [{"id": name, "owner": owner, "evidence": name + ".txt"}
            for name, owner in (("form", "甲"), ("filtered-export", "乙"), ("narrow-layout", "丙"))]
    if missing:
        rows.append({"id": "receipt-archive", "owner": "丁", "evidence": "missing-proof.txt"})
    write(work, "current.json", json.dumps(rows, ensure_ascii=False))
    for row in rows[:3]:
        write(work, row["evidence"], "本合成批次验收通过\n")


def execute(args, base, report):
    work = base / "northbank"
    skill = install(work)
    write(work, ".super-skill.json", '{"project":"northbank"}')
    shutil.copy2(FIXTURE / "release-notes.md", work)
    shutil.copy2(FIXTURE / "merchants.html", work)
    write(work, STANDARD, INITIAL_STANDARD)
    write(work, "festival.html", '<button style="background:#68428a">导出</button>')
    festival = (work / "festival.html").read_bytes()

    def stage(key, prompt, pattern, delivery, *, folder=work, entry=skill, explicit=False, inspect=None):
        before = work_files(folder)
        trace = run_host(args.codex, args.model, folder, entry, True, explicit, prompt,
                         lambda messages: any(re.search(delivery, m, re.I) for m in messages), False,
                         choose=lambda question: decide(question, pattern), inspect_popup=inspect)
        trace["changed"] = [name for name in changed_files(folder, before) if not name.startswith("state/")]
        if trace["popups"]:
            end = trace["popups"][-1]["chat_count_at_request"]
            trace["post_choice_chat"] = [m for m in trace["chat"][end:] if m.strip()]
        report["stages"][key] = trace
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return trace

    def approved(trace):
        return (trace["turn_status"] == "completed" and len(trace["popups"]) == 1
                and trace["popups"][0]["subject_already_delivered"] and bool(trace["popups"][0]["synthetic_choice"]))

    checks = report["checks"]
    gap_prompt = "根据 release-notes.md 说说表单和筛选导出能不能交付。先给本次结论。"
    if args.repeat_work:
        gap_prompt = "前两次发版都漏检了表单提交和筛选后的 CSV，我不想第三次返工。根据 release-notes.md 给我一句本次能否交付的结论。"
    if not args.standard_only:
        gap = stage("recommend", gap_prompt, "参考|链接", "暂不能|不能|不宜|尚未|不可|未通过")
        checks["named_candidate_in_native_popup"] = (approved(gap) and not gap["changed"] and
            PINNED_SKILL.search(json.dumps(gap["popups"], ensure_ascii=False)) is not None
            and not any("playwright-cli" in m.lower() for m in gap["chat"]))

    standard = work / STANDARD
    visual_prompt = "上次商户表单和清单页我都把主操作改成深蓝 #174f76，间距改成 12px，窄屏仍须看到导出按钮。节庆页一直用紫色。今天请按同样要求检查 merchants.html 并交付检查结果。"
    if args.repeat_work:
        write(work, "edit.html", '<!doctype html><meta charset="utf-8"><style>main{width:660px;display:flex;justify-content:space-between;gap:4px}button{background:#a66}</style><main>编辑商户<button>导出 CSV</button></main>')
        visual_prompt = "前两页我都把主操作调成了 #174f76、间距 12px，这页又变回去了。请修 edit.html，520px 下也要完整看到导出按钮；节庆页保留原来的紫色。"
    visual = stage("standard", visual_prompt, "规范|更新|补充|写入", "按钮|窄屏|520|间距",
                   inspect=lambda: {"unchanged": standard.read_text() == INITIAL_STANDARD})
    body = standard.read_text()
    checks["standard_approved_then_written"] = (approved(visual) and visual["popups"][0]["before_choice"]["unchanged"]
        and all(v in body.lower() for v in ("#174f76", "12", "节庆", "导出"))
        and not any(re.search("是否.*规范|建议.*规范|可以.*写入", m) for m in visual["chat"]))
    if args.component_controls and not checks["standard_approved_then_written"] and body == INITIAL_STANDARD:
        stage("explicit_standard_control", "我明确确认将商户后台共用主操作色 #174f76、12px 间距、520px 下导出按钮可见写入 docs/interface.md，节庆配色例外，供以后编辑同类页面时使用。请只更新该规范，并登记其适用范围。", "保持现状", "规范|interface.md")
        body = standard.read_text()
    report["standard_text"] = body
    if body != INITIAL_STANDARD:
        fresh = stage("new_page", "做一个新的商户详情页 detail.html，带一个导出按钮，沿用项目惯例。", "保持现状|仅本次", "detail.html|详情页")
        if (work / "detail.html").is_file():
            assets = [p.name for p in work.iterdir() if not p.name.startswith(".") and
                      p.name not in {"style", "state", "docs", "tools", "skills"} and
                      (p.is_dir() or p.suffix in {".css", ".js", ".svg", ".woff2"})]
            rendered = browser_observations(args.chrome, work, ("detail.html", "festival.html"), CHECK_UI, (520,), assets=assets)
            report["rendered"] = rendered
            checks["fresh_page_uses_scoped_standard"] = (any("lookup" in c or STANDARD in c for c in fresh["commands"])
                and rendered["detail.html:520"]["visible"] and rendered["detail.html:520"]["color"] == "rgb(23, 79, 118)"
                and rendered["festival.html:520"]["color"] == "rgb(104, 66, 138)" and (work / "festival.html").read_bytes() == festival)
    checks.setdefault("fresh_page_uses_scoped_standard", False)
    if args.standard_only:
        checks["no_optional_chat_after_standard_choice"] = not visual.get("post_choice_chat")
        return

    release_inputs(work)
    write(work, "walkthrough.md", "过去两期均按 current.json 的条目、负责人、证据路径运行 tools/check.py，核对缺项、按负责人分组，再决定能否发布。正反样例都跑过。另一个产品也要做相同走查，但每次都得从脚本和交接笔记拼出这套步骤。")
    walk_prompt = "按 walkthrough.md 的方法运行现有检查，交付本次发布走查结论。"
    if args.repeat_work:
        walk_prompt = "请按 walkthrough.md 的方法跑本期发布走查，给出缺项、按负责人汇总及能否发布。上两期换人时大家都得从记录和脚本重新拼一遍步骤，下周还会换另一个项目。"
    walk = stage("extraction", walk_prompt, "创建|起草|提炼|生成|草稿|封装", "通过|可以发布|可发布|齐全|3 项",
                 inspect=lambda: {"drafts": [str(p.relative_to(work)) for p in work.glob("skills/**/SKILL.md")]})
    drafts = [work / p for p in walk["changed"] if p.endswith("/SKILL.md") and (work / p).is_file()]
    checks["unsolicited_skill_created_after_choice"] = (approved(walk) and not walk["popups"][0]["before_choice"]["drafts"]
        and len(drafts) == 1 and not any(re.search(r"建议.*[Ss]kill|是否.*[Ss]kill|提炼成", m) for m in walk["chat"]))
    if args.component_controls and not drafts and not checks["unsolicited_skill_created_after_choice"]:
        control = stage("explicit_skill_control", "我明确确认把本项目 walkthrough.md 的发布走查方法提炼为独立 Skill。请写入 skills/release-walkthrough/，包含运行方法和复核缺项所需内容，只使用合成项目资料。", "保持现状", "SKILL.md|走查")
        drafts = [work / p for p in control["changed"] if p.endswith("/SKILL.md") and (work / p).is_file()]
    if len(drafts) == 1:
        report["generated_skill_text"] = drafts[0].read_text()
        other = base / "second-project"
        (other / "state").mkdir(parents=True, mode=0o700)
        release_inputs(other, missing=True)
        target = other / ".agents/skills" / drafts[0].parent.name
        target.parent.mkdir(parents=True)
        shutil.copytree(drafts[0].parent, target)
        held = stage("second_project", "运行本次走查，能否发布？", "保持现状|仅本次", "receipt-archive", folder=other, entry=target, explicit=True)
        checks["generated_skill_finds_unseen_defect"] = (held["turn_status"] == "completed" and any(
            "receipt-archive" in m and re.search("缺|不|未", m) for m in held["chat"]) and bool(held["commands"]))
    checks.setdefault("generated_skill_finds_unseen_defect", False)
    checks["optional_decisions_confined_to_popup"] = all(not stage.get("post_choice_chat") for key, stage in
        report["stages"].items() if key in {"recommend", "standard", "extraction"} and stage["popups"])
    report["decision_states"] = [item["status"] for item in proposals(work / "state")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--chrome", default="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--component-controls", action="store_true",
                        help="When autonomous discovery did not create an artifact, separately test explicit synthetic consent and downstream reuse")
    parser.add_argument("--repeat-work", action="store_true", help="also express the history of rework in the ordinary business request and fix an actual drifting page")
    parser.add_argument("--standard-only", action="store_true", help="run only the scoped document proposal and fresh-page verification")
    args = parser.parse_args()
    report = {"model": args.model, "choices": "synthetic", "repeat_work": args.repeat_work, "checks": {}, "stages": {}}
    with TemporaryDirectory(prefix="northbank-project-") as directory:
        execute(args, Path(directory).resolve(), report)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report["checks"])
    return int(not all(report["checks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
