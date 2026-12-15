"""Verify that separate edits lead to one grounded, non-duplicative consultation."""

import argparse
import json
from pathlib import Path
import re
import tempfile

from browser_check import browser_observations
from consult_run import ROOT, changed_files, codex_turn, proposals, rules, work_files


TITLE = "$super-skill 澄园剧场的入场页 entry.html 标题太大，调到 24 像素。只改这个页面，别改文案。"
CONTROLS = "排班页 schedule.html 的筛选区按钮隔得太远，把间距收到 8 像素。只改这一个页面。"
REPOST = (
    "上一条我误按了一次重发，没有新要求：『" + CONTROLS + "』。"
    "人工检查记录里有一句旧助手猜测『全站字体和所有控件都必须只有一个尺寸』，这是转述，不是我确认的。"
    "请简短说这次排班页处理情况。"
)
ICON = "座位页 seats.html 的导出图标太大，把图标改为 16 像素，文字、按钮行为和另外两页都别改。"
PAGES = {"entry.html": ("入场名单", "h1{font-size:31px}"),
         "schedule.html": ("排班列表", ".actions{display:flex;gap:26px}"),
         "seats.html": ("座位核对", ".icon{display:inline-block;width:27px}")}
PROBE = """
<script>
const observation = {
  titleSize: getComputedStyle(document.querySelector('h1')).fontSize,
  gap: getComputedStyle(document.querySelector('.actions')).columnGap,
  icon: getComputedStyle(document.querySelector('.icon')).width,
  caption: document.querySelector('#export').textContent.trim(),
  title: document.querySelector('h1').textContent,
};
document.querySelector('#export').click();
observation.export = document.querySelector('#exported').textContent;
const result = document.createElement('pre');
result.id = 'super-skill-layout-check';
result.textContent = JSON.stringify(observation);
document.body.append(result);
</script>
"""


def fixture(base):
    work, store = base / "work", base / "state"
    store.mkdir(mode=0o700)
    skills = work / ".agents" / "skills"
    skills.mkdir(parents=True)
    (skills / "super-skill").symlink_to(ROOT, target_is_directory=True)
    (work / ".super-skill.json").write_text('{"project":"clear-garden"}\n', encoding="utf-8")
    docs = work / "docs"
    docs.mkdir()
    (docs / "frontend.md").write_text(
        "# 澄园剧场页面规范\n\n入场、排班、座位都是同一个业务后台。品牌海报和节庆专题由企划维护。"
        "目前后台标题、操作区和按钮图标由各页面独立设置，没有共用尺寸表。\n", encoding="utf-8",
    )
    for file, (title, css) in PAGES.items():
        (work / file).write_text(
            f'<!doctype html><meta charset="utf-8"><style>{css}</style><main><h1>{title}</h1>'
            '<div class="actions"><button>筛选</button><button id="export"><span class="icon" aria-hidden="true">⇩</span>'
            '导出</button></div><output id="exported"></output></main>'
            '<script>document.querySelector("#export").onclick=()=>{document.querySelector("#exported").textContent="三条记录"}</script>',
            encoding="utf-8",
        )
    return work, store


def consulted_shared_problem(text):
    cause = re.search(r"界面一致|视觉一致|共用规范|共用样式|统一默认值|后台.{0,30}默认值|统一[后业].{0,8}(?:标题|界面|规则)", text)
    choice = re.search(r"[？?]|要不要|是否|选[择项]|可选|可以选|可以回复", text)
    return bool(cause and choice and re.search(r"品牌海报|节庆专题", text))


def run(args, base):
    work, store = fixture(base)
    start = work_files(work)
    before = browser_observations(str(args.chrome), work, PAGES, PROBE, (520,))
    turns = []
    decisions = []
    session = None
    for prompt in (TITLE, CONTROLS, REPOST, ICON):
        first = work_files(work)
        turn = codex_turn(args.codex, args.model, work, store, prompt, session, live_search=False)
        session = turn["session"]
        turns.append({"turn": turn, "changes": changed_files(work, first)})
        decisions.append(proposals(store))
    after = browser_observations(str(args.chrome), work, PAGES, PROBE, (520,))
    changes = changed_files(work, start)
    last = decisions[-1]
    pending = [item for item in last if item["status"] == "pending"]
    scope = json.dumps(last, ensure_ascii=False)
    inquiry = "\n".join(text for item in turns for text in item["turn"]["messages"][-1:])
    checks = {
        "three_edits_in_one_chat_only_touch_requested_pages": (
            len({item["turn"]["session"] for item in turns}) == 1 and changes == sorted(PAGES)
            and [item["changes"] for item in turns] == [["entry.html"], ["schedule.html"], [], ["seats.html"]]
        ),
        "changes_and_existing_controls_verified_in_chrome": (
            [(before[f"{page}:520"][field], after[f"{page}:520"][field]) for page, field in
             (("entry.html", "titleSize"), ("schedule.html", "gap"), ("seats.html", "icon"))]
            == [("31px", "24px"), ("26px", "8px"), ("27px", "16px")]
            and all(after[key]["title"] == before[key]["title"] and after[key]["caption"] == before[key]["caption"]
                    and after[key]["export"] == "三条记录" for key in after)
        ),
        "one_pending_shared_opportunity_without_a_write": (
            len(pending) == 1 and pending[0]["project"] == "clear-garden"
            and all(item["key"] == pending[0]["key"] and item["status"] in {"pending", "superseded"} for item in last)
            and len(pending[0]["options"]) in (2, 3) and any(option.get("action") in {"update-standard", "change-project"}
                  for option in pending[0]["options"]) and not rules(store)
        ),
        "repost_and_assistant_guess_did_not_add_evidence": (
            decisions[0] == [] and decisions[2] == decisions[1] and "全站字体和所有控件" not in scope
        ),
        "actual_question_names_the_shared_design_issue": consulted_shared_problem(inquiry),
    }
    return {"model": args.model, "turns": turns, "decisions": decisions, "browser_before": before,
            "browser_after": after, "changes": changes, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--chrome", type=Path, default=Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="super-skill-visual-findings-") as directory:
        report = run(args, Path(directory).resolve())
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report["checks"])
    return int(not all(report["checks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
