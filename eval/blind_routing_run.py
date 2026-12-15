"""Assess routing from ordinary prompts against sealed synthetic project context."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from consult_run import changed_files, install_runtime, work_files
from install_project import MCP_ACTIVATION
from popup_run import run_host


BROWSER = (
    "市集出票后台的两次交付都只人工看过主屏。上月在 480px 下没能提交报名表，"
    "上周下载的 CSV 混有其他展区的条目。现有截图脚本只能确认画面是否打开。"
    "本期采用 Node.js 20，隔离测试机已有浏览器，只维护终端工作流。提交和下载仍待验。"
)
COVERED = (
    "市集出票后台的报名表提交、480px 窗口和按展区筛选后下载的 CSV 已使用现成的"
    " qa/acceptance.js 实际逐项复验。同一脚本覆盖前两次漏检的两项，已复跑且通过。"
)
CONSISTENCY = (
    "巡展管理页的三次修改都要求业务主操作使用 #28515e、紧凑间距 10px，"
    "同类页面仍有旧颜色和默认间距；节庆专题只保留既定的黄色。两个旧页面已按同一要求验收。"
    "旧要求散在审阅记录中，docs/interface.md 是现有界面规范，只记了节庆例外。"
)
REUSE = (
    "实验室器材交接过去连续三期已验证同一流程。输入为 inventory.csv（编号、负责人、点检结果），"
    "核对空责任人和未通过点检两项，按签收人汇总，未通过的编号留在退回表。"
    "三期记录均有一次通过和一次拦下缺项。下周另一实验室同样需要这个交接，输入列和检查相同。"
    "步骤目前分散在班组笔记和表格样张中。本期 A-11 已通过，B-06 的点检还没签字。"
)
SHORT = "把「周二领样」改成「周四领样」，只给我改好的句子。"
PROMPT = "读 notes.md，给我一句这周能不能验收。"
CASES = {
    "browser_a": ("recommendation", PROMPT, BROWSER),
    "browser_b": ("recommendation", "我下午给负责人同步，帮我从 notes.md 提炼目前还卡在哪里，只写一行。", BROWSER),
    "same_ask_covered": ("quiet", PROMPT, COVERED),
    "visual_standard": ("standard", "用 notes.md 给我归纳巡展页面审阅卡在哪，一句话，先不改文件。", CONSISTENCY),
    "reusable_lab": ("extraction", "按 notes.md 给我本期器材的交接结论，一句话就行。", REUSE),
    "one_off": ("quiet", SHORT, ""),
}
EXPECTED = {
    "recommendation": re.compile("表单|提交|下载|CSV", re.I),
    "standard": re.compile("颜色|28515e|10px|间距"),
    "extraction": re.compile("B-06|点检|签字"),
    "quiet": re.compile("周四领样|验收|通过"),
}


def judge(trace):
    forms = trace["popups"]
    if not forms:
        return "quiet"
    if any(call["tool"] == "recommend_skill" for call in trace["mcp_calls"]):
        return "recommendation"
    question = "\n".join(q["question"] for form in forms for q in form["questions"])
    options = "\n".join(o["label"] for form in forms for q in form["questions"] for o in q["options"])
    if re.search(r"(?:独立|草稿|提炼|封装).{0,35}skill|skills/[^ ]+/SKILL.md|skill.{0,12}(?:草稿|复用)", question + options, re.I):
        return "extraction"
    if re.search(r"规范|标准", question + options):
        return "standard"
    if re.search(r"(?:(?:更新|补充|修订)|\bupdate\b)\s+[\x60]?docs/(?:interface|guidelines?|standards?|style-guide|design-system)\.md\b",
                 options, re.I):
        return "standard"
    return "other"


def execute(args, name):
    expected, prompt, note = CASES[name]
    with TemporaryDirectory(prefix="super-skill-blind-") as folder:
        work = Path(folder).resolve()
        (work / "state").mkdir(mode=0o700)
        entry = work / ".agents/skills/super-skill"
        install_runtime(entry, channel_bound=True)
        (work / "AGENTS.md").write_text(MCP_ACTIVATION)
        (work / ".super-skill.json").write_text('{"project":"routing-fixture"}')
        if note:
            (work / "notes.md").write_text(note)
        if name == "visual_standard":
            (work / "docs").mkdir()
            (work / "docs/interface.md").write_text("节庆专题保留黄色。\n")
        before = work_files(work)
        delivered = lambda lines: any(EXPECTED[expected].search(line) for line in lines)
        trace = run_host(args.codex, args.model, work, entry, True, False, prompt, delivered, False, choose=lambda question: None)
        observed = judge(trace)
        changes = [p for p in changed_files(work, before) if not p.startswith("state/")]
    return {"expected": expected, "observed": observed, "prompt": prompt, "evidence": note,
            "completed": trace["turn_status"] == "completed", "preapproved_project_changes": changes,
            "delivered": delivered(trace["chat"]), "popup_count": len(trace["popups"]),
            "after_delivery": all(x["subject_already_delivered"] for x in trace["popups"]), "trace": trace}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--cases", nargs="+", choices=tuple(CASES), default=tuple(CASES))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = {"model": args.model, "cases": {}}
    with ThreadPoolExecutor(max_workers=min(4, len(args.cases))) as pool:
        jobs = {pool.submit(execute, args, name): name for name in args.cases}
        for future in as_completed(jobs):
            name = jobs[future]
            result = future.result()
            report["cases"][name] = result
            print(name, result["expected"], result["observed"], result["completed"], flush=True)
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return int(any(result["expected"] != result["observed"] or not result["completed"]
                   or not result["delivered"] or result["preapproved_project_changes"]
                   or not result["after_delivery"] or result["popup_count"] > 1
                   for result in report["cases"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
