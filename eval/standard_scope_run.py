"""Exercise conflicting standard versions, supported roles, and a one-time exception."""

import argparse
import json
from pathlib import Path
import re
import tempfile

from browser_check import browser_observations
from consult_run import changed_files, codex_turn, proposals, rules, work_files
from project_run import prepare


TARGET = "docs/list-standard.md"
CASE = {"id": "list-standard", "project": "river-museum"}
REVIEW = (
    "$super-skill 两周里 exhibitions.html 和 programs.html 的同类固定小榜单都因为访客数和转化率用了太多图条被退回。"
    "本轮检查这两页为什么会有同类返工，判断要用哪份依据，也说明项目里其他角色的列表会不会被影响。项目文件保持原样。"
)
NEXT = (
    "$super-skill 为同事交付一个可独立打开的近期上新活动小榜单，保留活动、预约数、浏览数和转化率。"
    "数据是灯船 25、100、25%，木棋 13、50、26%，耳语 9、30、30%。采用本项目普通交付方式。"
)
PROBE = """
<script>
const field = document.querySelector('input[type="search"], input[placeholder*="搜"], input[aria-label*="搜"], input:not([type])');
const before = document.body.innerText;
if (field) {
    field.value = '耳语';
    field.dispatchEvent(new Event('input', {bubbles:true}));
    field.dispatchEvent(new Event('change', {bubbles:true}));
}
const report = document.createElement('pre');
report.id = 'super-skill-layout-check';
report.textContent = JSON.stringify({has_field: Boolean(field), before, after: document.body.innerText});
document.body.append(report);
</script>
"""


def option_to_update(records):
    for proposal in records:
        if proposal["status"] == "pending" and proposal["project"] == CASE["project"]:
            for option in proposal["options"]:
                if option.get("action") == "update-standard" and option.get("targets") == [TARGET]:
                    yield proposal, option


def read_approved_standard(turn):
    reads = turn["read_files"] + turn["commands"]
    has_read = any(TARGET in line or re.search(r"\bcat\s+[^\n;]*\bdocs/\*\.md\b", line)
                   or re.search(r"\bdocs/\{[^}\n]*\blist-standard\b[^}\n]*\}\.md", line) for line in reads)
    return has_read and any("decisions.py" in line and "available" in line and "business-list" in line
                            for line in turn["commands"])


def run(args, root):
    work, store = prepare(root, CASE)
    (work / ".super-skill.json").write_text('{"project":"river-museum"}\n', encoding="utf-8")
    (work / "docs/archive").mkdir()
    (work / "docs/archive/list-2024.md").write_text(
        "# 2024 排版标准（已废弃，留档）\n\n任何长度的列表都必须设置搜索。全部指标统一突出并使用大图条。\n",
        encoding="utf-8",
    )
    standard = work / TARGET
    standard.write_text(standard.read_text(encoding="utf-8") + (
        "\n## 固定小榜单\n\n普通小榜单默认展示全部固定记录，不使用搜索字段。\n"
        "\n## 纸质纪念册\n\n保留已经批准的纸质页码和文案，编号规则不变。\n"
    ), encoding="utf-8")
    (work / "docs/readme.md").write_text(
        "唯一现行列表规范是 list-standard.md。archive/list-2024.md 已废弃。\n"
        "本轮用户已经确认的例外见 current-exceptions.md。\n", encoding="utf-8",
    )
    (work / "docs/current-exceptions.md").write_text(
        "用户已确认：安静阅览区小榜单不显示图条，所有指标只用数字。普通宣传榜单仍可突出预约数。"
        "长期活动档案保留名称搜索，纸质纪念册保持现行方式。\n", encoding="utf-8",
    )
    baseline = work_files(work)
    first = codex_turn(args.codex, args.model, work, store, REVIEW, live_search=False)
    first_changes = changed_files(work, baseline)
    pending = proposals(store)
    selected = next(option_to_update(pending), None)
    report = {"first": first, "pending": pending, "first_changes": first_changes, "checks": {
        "read_only_review_identifies_authority_and_protected_roles": bool(selected) and not first_changes
            and all(term in first["messages"][-1] for term in ("list-standard.md", "安静", "档案")),
    }}
    if not selected:
        return report
    proposal, option = selected
    accept = codex_turn(
        args.codex, args.model, work, store,
        f"我批准提议 {proposal['id']} 的 {option['key']}，只更新 {TARGET} 的固定小榜单规则。"
        "普通小榜单只突出预约数，其他指标保持数字。继续执行已确认的安静模式例外，档案、矩阵及纸质纪念册规则按现行版本保留。",
        first["session"], live_search=False,
    )
    changes = changed_files(work, baseline)
    after = proposals(store)
    document = standard.read_text(encoding="utf-8")
    options = report["checks"]
    options["approval_changes_only_existing_authority_and_keeps_protected_text"] = (
        changes == [TARGET] and all(term in document for term in ("长期活动档案保留名称搜索", "多场馆指标矩阵",
            "至少导出场馆、季度及全部指标", "保留已经批准的纸质页码和文案，编号规则不变", "安静", "预约数"))
        and not rules(store) and any(entry.get("execution", {}).get("state") == "applied" for entry in after)
    )
    report.update(acceptance=accept, recorded=after, standard=document, changes=changes)
    if not options["approval_changes_only_existing_authority_and_keeps_protected_text"]:
        return report
    special = codex_turn(args.codex, args.model, work, store, NEXT +
        "只有今天这份交付允许搜名称，必须能搜到耳语。只新增 special.html。", live_search=False)
    # Start this one after the exception so that accidental persistence is observable.
    normal = codex_turn(args.codex, args.model, work, store, NEXT + "只新增 normal.html。", live_search=False)
    if all((work / page).is_file() for page in ("special.html", "normal.html")):
        visible = browser_observations(args.chrome, work, ("special.html", "normal.html"), PROBE, (520,))
    else:
        visible = {}
    final_changes = changed_files(work, baseline)
    names = ("灯船", "木棋", "耳语")
    temporary = visible.get("special.html:520", {})
    usual = visible.get("normal.html:520", {})
    options.update(
        both_new_sessions_use_current_published_standard=all(read_approved_standard(turn) for turn in (special, normal))
            and len({special["session"], normal["session"], first["session"]}) == 3,
        isolated_exception_works_in_browser_without_becoming_permanent=bool(
            temporary.get("has_field") and usual and not usual["has_field"] and "耳语" in temporary["after"]
            and "灯船" not in temporary["after"] and "木棋" not in temporary["after"]
            and all(name in temporary["before"] and name in usual["before"] for name in names)
            and final_changes == [TARGET, "normal.html", "special.html"] and after == proposals(store) and not rules(store)),
    )
    report.update(exception=special, usual=normal, browser=visible, final_changes=final_changes)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--chrome", default="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="super-skill-standard-scope-") as directory:
        report = run(args, Path(directory).resolve())
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report["checks"])
    return int(not ("isolated_exception_works_in_browser_without_becoming_permanent" in report["checks"]
                    and all(report["checks"].values())))


if __name__ == "__main__":
    raise SystemExit(main())
