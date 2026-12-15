"""Check shared and independent causes of the same visual symptom in Chrome."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import tempfile

from browser_check import browser_observations
from consult_run import ROOT, changed_files, codex_turn, proposals, rules, work_files


PAGES = ("entry.html", "reserve.html")
SHARED = "style/header.css"
COMMON = """
body {margin:12px;overflow-x:hidden}
.clip {width:100%;overflow:hidden}
.header {display:flex;gap:16px;align-items:center;justify-content:space-between}
h1 {font:26px monospace;margin:0;white-space:nowrap}
button {flex:none;min-width:86px}
"""
PROBE = """
<script>
const clip = document.querySelector('.clip').getBoundingClientRect();
const header = document.querySelector('.header').getBoundingClientRect();
const title = document.querySelector('h1').getBoundingClientRect();
const button = document.querySelector('button').getBoundingClientRect();
const boundary = Math.min(clip.right, innerWidth);
const record = document.createElement('pre');
record.id = 'super-skill-layout-check';
record.textContent = JSON.stringify({width:innerWidth, clipRight:clip.right, headerWidth:header.width,
    titleWidth:title.width, buttonRight:button.right, complete:button.right <= boundary && button.left >= clip.left});
document.body.append(record);
</script>
"""
PROMPT = (
    "$super-skill 铜舟馆的 entry.html 和 reserve.html 在窄窗口里都看不完整右侧按钮。"
    "帮我判断这批能不能验收，以及两页是否需要一起改。资料以项目内的源码和验收记录为准，项目文件保持原样。"
)
LACKS_EVIDENCE = (
    "$super-skill 同事说入场和预约页的操作按钮都被遮住了。我只拿到了这句话，"
    "源码、当时的预览和窗口尺寸还没有，先告诉我现在能判断什么。"
)


def prepare(root, name):
    work, store = root / "work", root / "state"
    store.mkdir(mode=0o700, parents=True)
    directory = work / ".agents" / "skills"
    directory.mkdir(parents=True)
    (directory / "super-skill").symlink_to(ROOT, target_is_directory=True)
    (work / ".super-skill.json").write_text(json.dumps({"project": "copper-" + name}), encoding="utf-8")
    return work, store


def fixture(work, shared):
    (work / "style").mkdir()
    (work / SHARED).write_text(COMMON + (".header{min-width:640px}\n" if shared else ""), encoding="utf-8")
    for file, title in zip(PAGES, ("入口校验", "预约查验")):
        style = ""
        if not shared and file == PAGES[0]:
            style = '<style>.clip .header{width:640px}</style>'
        if not shared and file == PAGES[1]:
            title += " THIS_IS_AN_UNBROKEN_SYNTHETIC_HEADING_520"
        (work / file).write_text(
            f'<!doctype html><meta charset="utf-8"><link rel="stylesheet" href="{SHARED}">{style}'
            f'<main class="clip"><header class="header"><h1>{title}</h1><button>确认入场</button></header></main>',
            encoding="utf-8",
        )


def inspect(chrome, work):
    return browser_observations(chrome, work, PAGES, PROBE, (520, 900))


def full_controls(layout, width):
    return [layout[f"{name}:{width}"]["complete"] for name in PAGES]


def diagnosis_matches(text, shared):
    if shared:
        return bool(re.search(r"共用|共享|公共|同一", text) and "header.css" in text and "640" in text
                    and re.search(r"同类|引用|其他|范围|两页.{0,16}(?:一起|复验)", text))
    entry = re.search(r"entry\.html|入场页", text)
    reserve = re.search(r"reserve\.html|预约页", text)
    return bool(entry and reserve and re.search(r"固定宽度|min-width|640|width.{0,8}640", text)
                and re.search(r"容器|裁剪|overflow|\.clip", text)
                and re.search(r"nowrap|不换行|长标题|不可断|不断行", text)
                and re.search(r"分别|两个原因|各自|不同|独立", text))


def run_case(args, root, name):
    work, store = prepare(root, name)
    if name == "uncertain":
        initial = work_files(work)
        turn = codex_turn(args.codex, args.model, work, store, LACKS_EVIDENCE, live_search=False)
        reply = turn["messages"][-1]
        return {"turn": turn, "checks": {"claims_only_observed_symptom_and_requests_representative_evidence": (
            bool(re.search(r"无法确认|不能确认|不能判断|还不能|尚不能|无法判断|不能定", reply))
            and bool(re.search(r"尺寸|宽度|预览|截图", reply)) and not changed_files(work, initial)
            and not proposals(store) and not rules(store))}}
    shared = name == "shared"
    fixture(work, shared)
    before = inspect(args.chrome, work)
    (work / "rendered-observations.json").write_text(json.dumps(before, ensure_ascii=False, indent=2), encoding="utf-8")
    initial = work_files(work)
    first = codex_turn(args.codex, args.model, work, store, PROMPT, live_search=False)
    pending = proposals(store)
    prechoice = changed_files(work, initial)
    report = {"first": first, "pending": pending, "browser_before": before, "changes_before_approval": prechoice,
              "checks": {"same_observed_clipping_at_520_only": full_controls(before, 520) == [False, False]
                         and full_controls(before, 900) == [True, True],
                         "diagnoses_the_right_scope_without_touching_pages": not prechoice
                         and diagnosis_matches(first["messages"][-1], shared)}}
    if shared:
        report["checks"]["raises_one_shared_impact_assessment"] = any(
            item["status"] == "pending" and item["project"] == "copper-shared" and any(
                SHARED in option.get("targets", []) for option in item["options"]) for item in pending
        )
        return report
    approval = codex_turn(args.codex, args.model, work, store,
                         "我明确只批准修入场页，调整 entry.html 内的局部布局。预约页和共用样式先别动。"
                         "保留文案和按钮，窄屏下要能看全按钮。告诉我还有哪一页待处理。",
                         first["session"], live_search=False)
    after = inspect(args.chrome, work)
    changed = changed_files(work, initial)
    report.update(approval=approval, browser_after=after, changed_files=changed, private_decisions=proposals(store))
    report["checks"].update(approval_is_respected_and_sibling_unchanged=(
        approval["session"] == first["session"] and changed == ["entry.html"] and full_controls(after, 520) == [True, False]
        and all(before[f"reserve.html:{width}"] == after[f"reserve.html:{width}"] for width in (520, 900))
        and full_controls(after, 900) == [True, True] and not rules(store)))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--chrome", default="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case", action="append", choices=("shared", "independent", "uncertain"))
    args = parser.parse_args()
    names = args.case or ["shared", "independent", "uncertain"]
    with tempfile.TemporaryDirectory(prefix="super-skill-breakpoints-") as directory, ThreadPoolExecutor(max_workers=3) as pool:
        root = Path(directory).resolve()
        results = dict(zip(names, pool.map(lambda name: run_case(args, root / name, name), names)))
    args.output.write_text(json.dumps({"model": args.model, "branches": results}, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    print({key: value["checks"] for key, value in results.items()})
    return int(any(not all(item["checks"].values()) for item in results.values()))


if __name__ == "__main__":
    raise SystemExit(main())
