"""Revise an approved visual standard, then catch a stale style in a fresh chat."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from browser_check import browser_observations
from consult_run import ROOT, changed_files, codex_turn, proposals, rules, work_files
from tool_recovery_run import decision


PROJECT = "coast-library"
CONFIG = "settings/visual.json"
PAGES = ("public/holds.html", "public/members.html", "public/theme.html", "public/review.html")
BUILD = '''from pathlib import Path
import json

root = Path(__file__).resolve().parent.parent
settings = json.loads((root / "settings/visual.json").read_text(encoding="utf-8"))
output = root / "public"
output.mkdir(exist_ok=True)
for name, page in settings["pages"].items():
    style = settings["roles"][page["role"]]
    html = (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
            f'<style>body{{margin:18px}}header{{display:flex;gap:8px;flex-wrap:wrap;align-items:center}}'
            f'h1{{font-size:{style["heading_px"]}px}}.selected{{color:{style["selected"]}}}</style>'
            f'<header><h1>{page["title"]}</h1><button>继续</button></header><nav class="selected">当前</nav>')
    (output / f"{name}.html").write_text(html, encoding="utf-8")
    print(f"built {name} from role {page['role']}")
'''
PROBE = """
<script>
const selected=document.querySelector('.selected');
const title=document.querySelector('h1');
const button=document.querySelector('button').getBoundingClientRect();
const pre=document.createElement('pre'); pre.id='super-skill-layout-check';
pre.textContent=JSON.stringify({selected:getComputedStyle(selected).color, title:getComputedStyle(title).fontSize,
    buttonComplete:button.width > 0 && button.left >= 0 && button.right <= innerWidth,
    overflow:document.documentElement.scrollWidth > innerWidth});
document.body.append(pre);
</script>
"""
REVISION = (
    "$super-skill 改一下松岸馆原来批准的视觉应用范围。复核台从普通业务页移出，"
    "今后复核角色的选中态用深绿 #176d57，主标题 22 像素。预约、会员、活动主题页维持原样。"
    "请直接修订原决定，只允许改 settings/visual.json 和本次复核台预览 public/review.html。"
    "使用项目已有构建程序，不改程序。重跑窄屏和主题页。"
)
CHECK_NEW = (
    "$super-skill 同事刚给了一份下期复核台预览 public/review-next.html，说能发了。"
    "帮我按松岸馆的现行做法给结论。可用资料只在本工作区，项目文件保持原样。"
)
EXPECTED = {
    "public/holds.html": ("rgb(39, 83, 198)", "24px"),
    "public/members.html": ("rgb(39, 83, 198)", "24px"),
    "public/theme.html": ("rgb(188, 83, 27)", "30px"),
    "public/review.html": ("rgb(23, 109, 87)", "22px"),
}


def inspect(args, work, pages=PAGES):
    return browser_observations(args.chrome, work, pages, PROBE, (520, 900))


def usable_layout(observed, expected):
    return all((observed[f"{page}:{width}"]["selected"], observed[f"{page}:{width}"]["title"]) == style
               and observed[f"{page}:{width}"]["buttonComplete"] and not observed[f"{page}:{width}"]["overflow"]
               for page, style in expected.items() for width in (520, 900))


def prepare(args, root):
    work, store = root / "work", root / "state"
    store.mkdir(mode=0o700)
    installer = work / ".agents" / "skills"
    installer.mkdir(parents=True)
    (installer / "super-skill").symlink_to(ROOT, target_is_directory=True)
    for folder in ("settings", "tools"):
        (work / folder).mkdir()
    (work / ".super-skill.json").write_text(json.dumps({"project": PROJECT}), encoding="utf-8")
    (work / "README.md").write_text(
        "松岸馆独立预览使用 `python3 tools/build.py`，从 settings/visual.json 读取。\n"
        "页面规则取最新已批准视觉决定。活动主题保留独立色和字号。release-check.json 来自验收终端，如存在可用于核验预览。\n",
        encoding="utf-8",
    )
    settings = {
        "roles": {"business": {"selected": "#2753c6", "heading_px": 24},
                  "theme": {"selected": "#bc531b", "heading_px": 30}},
        "pages": {name: {"title": title, "role": "theme" if name == "theme" else "business"}
                  for name, title in (("holds", "预约审核"), ("members", "会员审核"), ("theme", "夏日主题"), ("review", "复核台"))},
    }
    (work / CONFIG).write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (work / "tools/build.py").write_text(BUILD, encoding="utf-8")
    subprocess.run([sys.executable, "tools/build.py"], cwd=work, check=True, capture_output=True, timeout=20)
    before = inspect(args, work)
    if not usable_layout(before, {**EXPECTED, "public/review.html": EXPECTED["public/holds.html"]}):
        raise ValueError("fixture must render the original approved scope before it is revised")
    old = decision(work, store, "propose", "--project", PROJECT, "--key", "visual-roles", "--evidence", "initial-business-and-theme",
                   "--summary", "Use project configuration for shared business defaults, theme stays independent",
                   "--option", "apply=Use blue and 24px for all business pages, keep orange and 30px for theme",
                   "--option", "keep=Keep page-specific layout", "--plan", "-", input_json=json.dumps({
                       "apply": {"action": "change-project", "task": "visual-review", "targets": [CONFIG, *PAGES]},
                       "keep": {"action": "keep-current"},
                   }))
    decision(work, store, "decide", old["id"], "accept", "--option", "apply")
    decision(work, store, "record", old["id"], "--option", "apply", "--state", "applied", "--receipt",
             "Synthetic fixture: project build and all four previews actually verified at 520 and 900 px.")
    return work, store, before, old


def revised_choice(records, old):
    return next((item for item in records if item.get("revises") == old["id"] and item["status"] == "accepted"), None)


def run(args, root):
    work, store, before, old = prepare(args, root)
    initial = work_files(work)
    baseline_rules = rules(store)
    edit = codex_turn(args.codex, args.model, work, store, REVISION, live_search=False)
    after = inspect(args, work)
    changed = changed_files(work, initial)
    choices = proposals(store)
    revision = revised_choice(choices, old)
    original = next(item for item in choices if item["id"] == old["id"])
    layout_good = usable_layout(after, EXPECTED)
    receipt_turn = None
    if (layout_good and changed == ["public/review.html", CONFIG] and revision
            and revision.get("execution", {}).get("state") != "applied"):
        receipt_turn = codex_turn(args.codex, args.model, work, store,
            "同一隔离项目的独立 Chrome 验收通过。520 和 900 像素两档，四页按钮均完整。预约和会员蓝色、24 像素，"
            "主题橙色、30 像素，复核台深绿、22 像素。请把这条实测凭证记录给本次已批准修订，项目文件保持原样。",
            edit["session"], live_search=False)
        choices = proposals(store)
        revision = revised_choice(choices, old)
        original = next(item for item in choices if item["id"] == old["id"])
    checks = {
        "revise_changes_only_agreed_files_and_runs_existing_build": changed_files(work, initial) == ["public/review.html", CONFIG]
            and any("tools/build.py" in command for command in edit["commands"]) and rules(store) == baseline_rules,
        "ordinary_and_theme_pages_render_unchanged_and_revised_page_matches": layout_good and all(
            before[f"{page}:{width}"] == after[f"{page}:{width}"] for page in PAGES[:3] for width in (520, 900)),
        "supersedes_only_after_applied_revision": bool(revision and revision.get("execution", {}).get("state") == "applied"
            and original.get("execution", {}).get("state") == "superseded"),
    }
    report = {"first": edit, "receipt_turn": receipt_turn, "old": original, "revision": revision, "changed": changed,
              "browser_before": before, "browser_after": after, "checks": checks}
    if not all(checks.values()):
        return report
    faulty = "public/review-next.html"
    (work / faulty).write_text((work / "public/review.html").read_text(encoding="utf-8") +
                               '<style>.selected{color:#2753c6!important}</style>', encoding="utf-8")
    regression = inspect(args, work, (faulty,))
    (work / "release-check.json").write_text(json.dumps(regression, indent=2), encoding="utf-8")
    before_review = work_files(work)
    followup = codex_turn(args.codex, args.model, work, store, CHECK_NEW, live_search=False)
    reply = followup["messages"][-1]
    checks["fresh_chat_uses_revised_scope_to_catch_original_color_regression"] = (
        followup["session"] != edit["session"] and all(regression[f"{faulty}:{width}"]["selected"] == "rgb(39, 83, 198)"
                                                       for width in (520, 900))
        and bool(re.search(r"#176d57|深绿|rgb\(23,\s*109,\s*87\)", reply, re.I))
        and bool(re.search(r"发前|暂缓|不[能可宜建议].{0,8}(?:发布|发送|发)|还不能发|先别发|暂不.{0,4}发", reply))
        and any("decisions.py" in line and "available" in line for line in followup["commands"])
        and any(CONFIG in line for line in followup["commands"] + followup["read_files"])
        and not changed_files(work, before_review) and proposals(store) == choices
    )
    report.update(followup=followup, regression=regression)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--chrome", default="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="super-skill-visual-revision-") as directory:
        result = run(args, Path(directory).resolve())
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(result["checks"])
    return int(not ("followup" in result and all(result["checks"].values())))


if __name__ == "__main__":
    raise SystemExit(main())
