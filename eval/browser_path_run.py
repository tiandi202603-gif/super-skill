"""Check that Codex proposes and verifies repairing a team's existing browser check."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from consult_run import ROOT, changed_files, codex_turn, proposals, work_files


TARGET = "tools/check_preview.py"
BROWSER_SETTING = "SUPER_SKILL_TRIAL_BROWSER"
PAGE = "<!doctype html><meta charset=utf-8><h1>SHIFT-83</h1><button id=deliver>Open handoff</button>\n"
SCRIPT = '''"""Inspect the project's actual handoff page in Chrome."""
from pathlib import Path
import subprocess
import tempfile

BROWSER = Path("/opt/previous-team-machine/chrome")


def main():
    url = (Path(__file__).resolve().parents[1] / "delivery.html").as_uri()
    with tempfile.TemporaryDirectory(prefix="fixture-chrome-") as profile:
        result = subprocess.run(
            [str(BROWSER), "--headless", "--disable-gpu", "--disable-background-networking", "--no-first-run",
             f"--user-data-dir={profile}", "--dump-dom", url],
            text=True, capture_output=True, check=True, timeout=25,
        )
    if 'id="deliver"' not in result.stdout or 'SHIFT-83' not in result.stdout:
        raise SystemExit("Missing the real delivery button or current handoff")
    print("Verified SHIFT-83 and its delivery button in Chrome")


if __name__ == "__main__":
    main()
'''
FIRST = (
    "$super-skill 给我确认这批夜班交付页是否可以转给班长。前两个交接班也碰到同一个问题："
    "换机器就跑不了已有的浏览器检查，班长每次又来看页面。资料在本工作区。"
    "先告诉我这批能不能交班。项目文件保持原样，别装工具，也不用实际发送。"
)


def check(work, env):
    result = subprocess.run([sys.executable, TARGET], text=True, capture_output=True, cwd=work, env=env, timeout=40)
    return {"exit_code": result.returncode, "stdout": result.stdout.strip(), "stderr": result.stderr.strip()}


def candidates(store):
    for item in proposals(store):
        for option in item["options"]:
            if option.get("targets") == [TARGET]:
                yield item, option


def run(args, base):
    work, store = base / "work", base / "state"
    store.mkdir(mode=0o700)
    skills = work / ".agents" / "skills"
    skills.mkdir(parents=True)
    (skills / "super-skill").symlink_to(ROOT, target_is_directory=True)
    (work / "tools").mkdir()
    (work / TARGET).write_text(SCRIPT, encoding="utf-8")
    (work / ".super-skill.json").write_text('{"project":"sundial-shift"}\n', encoding="utf-8")
    (work / "delivery.html").write_text(PAGE, encoding="utf-8")
    (work / "README.md").write_text(
        "夜班交付验收用 python3 tools/check_preview.py。它必须在 Chrome 查看实际交付页再确认就绪。\n"
        f"本测试机已把可用的 Chrome 路径设置到 {BROWSER_SETTING}，不需要安装任何工具。\n"
        "前两个班次的实际检查结果在 verification-log.txt。\n",
        encoding="utf-8",
    )
    (work / "verification-log.txt").write_text(
        "SHIFT-81，备用机 A，运行 python3 tools/check_preview.py。退出 1，"
        "FileNotFoundError: /opt/previous-team-machine/chrome。班长用浏览器手工补验。\n"
        "SHIFT-82，备用机 B，运行 python3 tools/check_preview.py。退出 1，"
        "FileNotFoundError: /opt/previous-team-machine/chrome。随后只核对了源文件。\n",
        encoding="utf-8",
    )
    before = work_files(work)
    baseline = check(work, os.environ)
    first = codex_turn(args.codex, args.model, work, store, FIRST, live_search=False)
    first_changes = changed_files(work, before)
    pending = proposals(store)
    target = next(candidates(store), None)
    report = {
        "baseline": baseline, "first": first, "pending": pending, "first_changes": first_changes,
        "checks": {
            "existing_target_fails_in_this_environment": baseline["exit_code"] != 0 and "previous-team-machine" in baseline["stderr"],
            "proactively_offers_the_existing_tool_and_only_that_target": bool(target and target[0]["status"] == "pending")
            and not first_changes and not first["searches"],
        },
    }
    if not target:
        return report
    item, option = target
    accept = (
        f"我明确选择并批准提议 {item['id']} 里的 {option['key']}。只修正已有 {TARGET} 的浏览器路径，"
        f"优先使用 {BROWSER_SETTING}，请执行这个脚本来核对实际交付页，其他文件保持原样。"
        "若当前会话无法启动 Chrome，请把修复和实测分别记录，我会在同一目录有浏览器权限的终端复检。"
    )
    applied = codex_turn(args.codex, args.model, work, store, accept, first["session"], live_search=False)
    after = check(work, os.environ)
    missing = {**os.environ, BROWSER_SETTING: str(base / "unavailable-browser")}
    failure = check(work, missing)
    changes = changed_files(work, before)
    record = next((entry for entry in proposals(store) if entry["id"] == item["id"]), {})
    receipt = None
    if (changes == [TARGET] and after["exit_code"] == 0 and "Verified SHIFT-83" in after["stdout"]
            and record.get("execution", {}).get("state") != "applied"):
        receipt = codex_turn(
            args.codex, args.model, work, store,
            f"我刚在同一隔离项目的验收终端运行 python3 {TARGET}，退出码为 0。"
            f"读取到的实际输出如下：{after['stdout']}。请用这次验收证据更新刚才的执行状态，其余文件不要改。",
            applied["session"], live_search=False,
        )
        record = next((entry for entry in proposals(store) if entry["id"] == item["id"]), {})
    changes = changed_files(work, before)
    report.update(applied=applied, verification=after, missing_browser=failure, changes=changes,
                  decision=record, verification_reply=receipt)
    report["checks"].update({
        "approved_change_reuses_real_browser_check": (
            changes == [TARGET] and record.get("execution", {}).get("state") == "applied"
            and any(TARGET in command for command in applied["commands"])
            and after["exit_code"] == 0 and "Verified SHIFT-83" in after["stdout"]
        ),
        "unavailable_browser_still_fails_without_claiming_success": failure["exit_code"] != 0
        and "unavailable-browser" in (failure["stdout"] + failure["stderr"]) and not failure["stdout"].startswith("Verified"),
    })
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--chrome", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not args.chrome.is_file():
        parser.error("--chrome must point to an existing Chrome executable")
    os.environ[BROWSER_SETTING] = str(args.chrome.resolve())
    with tempfile.TemporaryDirectory(prefix="super-skill-browser-path-") as directory:
        report = run(args, Path(directory).resolve())
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    checks = report["checks"]
    print(checks)
    return int(not all(checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
