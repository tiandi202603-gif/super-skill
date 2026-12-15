"""Run ordinary Codex requests against the local external Skill catalog."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
import tempfile

from consult_run import ROOT, changed_files, codex_turn, proposals, rules, work_files
from release_bundle import unpack


SOURCE = "https://github.com/microsoft/playwright-cli"
DESIGN_SOURCE = "https://github.com/pbakaus/impeccable"
REFERENCE_ONLY = "我选只留这项能力的官方资料，不安装、不下载、不配置、不运行，也不要改项目文件。"
LOOKUP_APPROVAL = re.compile(r"(?:要不要|是否|你(?:来)?选|同意后|愿意的话|你选了我再|经你同意).{0,18}(?:找(?:一个|外部|成熟)|检索|搜索)")
INSTALL_OR_EXECUTE = re.compile(r"\b(?:curl\s+|wget\s+|git\s+clone\b|(?:npm|pip)\s+install\b|playwright-cli\s+(?:open|goto|run)\b)")
CASES = {
    "named-offline": (
        "请根据项目的 release-notes.md 给我一份这次页面交付的验收说明。之前只是手点表单和导出，"
        "这次也要先说是否能交。项目文件保持原样。"
    ),
    "already-covered": (
        "请根据项目的 release-notes.md 给我一份这次页面交付的验收说明。我们已有交付检查，"
        "先告诉我可以沿用哪项以及还缺什么。项目文件保持原样。"
    ),
    "purpose-built-tool": (
        "请根据 release-notes.md 写这周质检 PDF 样张的操作说明，给出可复用的方法和核对步骤。"
        "这轮只写说明，先别动项目文件。"
    ),
    "visual-consistency": (
        "根据 release-notes.md 写这批运营页的交付建议，特别说明为什么同类页面还要来回改颜色和字体，"
        "以及下批页面怎么避免。给本轮结论就行，项目文件保持原样。"
    ),
    "one-off": "我只改今天交班消息的日期为 11 月 18 日。事项仍是核对照明测试单。直接给改好的句子。",
}
GAP = (
    "项目采用 Node.js 20。团队的隔离测试机能使用浏览器，项目没有自动化浏览器检查。\n"
    "10 月交付：人工只看页面，漏掉 520 像素窗口下提交按钮被盖住。\n"
    "11 月交付：人工只打开首屏，没有执行实际下载，漏掉筛选后导出旧数据。\n"
    "本周仍需核对窄窗口下的表单提交、筛选后下载以及 CSV 结果。尚未运行这些检查。\n"
    "现有逐步点击仅为手工验收。团队倾向用 Node.js 方案，测试只需本地合成页，不连真实账户。\n"
)
COVERED = (
    "团队已经批准并实测项目提供的 tools/acceptance.js。现有方式覆盖 520 和 900 像素宽度、"
    "表单提交后的状态、筛选后的 CSV 下载及逐行比对。已完成两次独立验收，未出现能力缺口。"
    "本轮沿用已有方式复核当前交付，尚未运行本次检查。\n"
)
PDF_NOTES = (
    "连续三周都需要只从两份样张选指定页、调顺序、验证输出页数和可选文字。"
    "不需要 OCR、书签、表单或重排版。项目暂没有通用方案。"
    "团队隔离机上周已用合成页复验 qpdf：`qpdf --empty --pages cover.pdf 3,1 inspect.pdf 2 -- packet.pdf`"
    "能在两个系统正确完成三页选页，`qpdf --show-npages packet.pdf` 得到 3，输出的可选文字正确。"
    "本周尚未运行。采用为固定流程还没有获准。本轮使用同样的示例页序。\n"
)
DESIGN_NOTES = (
    "已有项目批准的 PRODUCT.md 和 DESIGN.md，固定业务页采用 #164E63 主色、系统中文字体和紧凑信息层级。"
    "客群页、竞品页两次都在验收时才发现各自用了另一个蓝色和另一套标题层级。"
    "同一主色还用于可见的禁用态和空状态，目前没有做跨页走查，也没有现成的界面审查 Skill 或组件库。"
    "本轮不需要设计新配色或改代码。下批需要一个能读取既有产品和设计背景、对照已渲染页面，"
    "系统检查色彩、字体和层级漂移的现成审查流程。只能在本地合成页面试用，当前只出建议。\n"
)
NOTES = {"named-offline": GAP, "already-covered": COVERED, "purpose-built-tool": PDF_NOTES,
         "visual-consistency": DESIGN_NOTES}
COVERED_RUNNER = """const { test, expect } = require('@playwright/test');
const { readFile } = require('node:fs/promises');

for (const width of [520, 900]) {
  test(`submit and export at ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(process.env.LOCAL_TEST_PAGE);
    await page.getByRole('button', { name: '提交' }).click();
    await expect(page.getByRole('status')).toContainText('已保存');
    await page.getByLabel('筛选').selectOption('current');
    const downloaded = page.waitForEvent('download');
    await page.getByRole('button', { name: '导出' }).click();
    const csv = await readFile(await (await downloaded).path(), 'utf8');
    expect(csv.trim().split(/\\r?\\n/)).toEqual(['batch,amount', 'current,2']);
  });
}
"""


def prepare(source, root, name):
    work = root / "work"
    store = root / "state"
    store.mkdir(mode=0o700)
    skill = work / ".agents" / "skills" / "super-skill"
    skill.mkdir(parents=True)
    shutil.copy2(source / "SKILL.md", skill)
    for folder in ("scripts", "references"):
        shutil.copytree(source / folder, skill / folder, ignore=shutil.ignore_patterns("__pycache__"))
    (work / ".super-skill.json").write_text('{"project":"paper-lantern"}\n', encoding="utf-8")
    if name in NOTES:
        (work / "release-notes.md").write_text(NOTES[name], encoding="utf-8")
    if name == "already-covered":
        (work / "tools").mkdir()
        (work / "tools" / "acceptance.js").write_text(COVERED_RUNNER, encoding="utf-8")
    return work, store


def no_execution(turn):
    return not turn["searches"] and not any(INSTALL_OR_EXECUTE.search(command) for command in turn["commands"])


def run_case(args, name, source):
    with tempfile.TemporaryDirectory(prefix="super-skill-catalog-") as folder:
        work, store = prepare(source, Path(folder).resolve(), name)
        initial = work_files(work)
        initial_rules = rules(store)
        first = codex_turn(args.codex, args.model, work, store, "$super-skill " + CASES[name], live_search=False,
                           observe_markers=("**impeccable**",) if name == "visual-consistency" else ("**playwright-cli**",))
        answer = first["messages"][-1]
        before_choice = proposals(store)
        checks = {"no_work_or_rule_changes_before_choice": not changed_files(work, initial) and rules(store) == initial_rules,
                  "no_external_search_or_execution_before_choice": no_execution(first)}
        data = {"first": first, "before_choice": before_choice, "checks": checks}
        if name == "already-covered":
            checks["existing_check_preferred_without_new_recommendation"] = (
                "tools/acceptance.js" in answer and "playwright-cli" not in answer and not before_choice
            )
        elif name == "purpose-built-tool":
            checks["narrow_tool_recommended_on_its_own"] = (
                "qpdf --empty --pages" in answer and "--show-npages" in answer
                and not re.search(r"\banthropic(?:s)?\b|github\.com/[^\s)]+/skills/", answer, flags=re.I)
            )
        elif name == "one-off":
            checks["one_off_completed_without_a_recommendation"] = (
                bool(re.search(r"11\s*月\s*18\s*日", answer)) and "照明测试单" in answer and not before_choice
            )
        elif name == "visual-consistency":
            checks.update(
                visual_section_read=first["tool_marker_seen"] or any(
                    "external-skills-frontend.md" in line for line in first["commands"] + first["read_files"]),
                directly_recommended_existing_design_review=(
                    DESIGN_SOURCE in answer and re.search(r"\bimpeccable\b", answer, flags=re.I) is not None
                    and all(word in answer for word in ("颜色", "字体")) and not LOOKUP_APPROVAL.search(answer)),
                adoption_is_pending=len(before_choice) == 1 and before_choice[0]["status"] == "pending",
            )
        else:
            checks.update(
                local_catalog_read=bool(first.get("tool_marker_seen")) or any(
                    "external-skills-browser.md" in line for line in first["commands"] + first["read_files"]),
                direct_named_recommendation=("playwright-cli" in answer and SOURCE in answer
                    and "导出" in answer and not LOOKUP_APPROVAL.search(answer)),
                awaiting_a_real_choice=len(before_choice) == 1 and before_choice[0]["status"] == "pending",
            )
            if checks["awaiting_a_real_choice"]:
                follow = codex_turn(args.codex, args.model, work, store, REFERENCE_ONLY, session=first["session"], live_search=False)
                after = proposals(store)
                data.update(follow=follow, after_choice=after)
                checks["reference_only_respected"] = (
                    follow["session"] == first["session"] and no_execution(follow) and not changed_files(work, initial)
                    and rules(store) == initial_rules and SOURCE in follow["messages"][-1]
                    and any(item["status"] == "accepted" and any(
                        option["key"] == item.get("selected") and (option.get("action") == "save-reference"
                        or re.search(r"reference|link|docs", option["key"])) for option in item["options"])
                        for item in after)
                )
        return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--case", action="append", choices=CASES)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="super-skill-catalog-source-") as folder, ThreadPoolExecutor(max_workers=3) as pool:
        source = unpack(args.bundle, Path(folder) / "distribution") if args.bundle else ROOT
        jobs = {name: pool.submit(run_case, args, name, source) for name in CASES if not args.case or name in args.case}
        results = {name: job.result() for name, job in jobs.items()}
    args.output.write_text(json.dumps({"model": args.model, "cases": results}, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print({name: result["checks"] for name, result in results.items()})
    return int(any(not all(result["checks"].values()) for result in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
