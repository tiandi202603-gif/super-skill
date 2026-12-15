"""Resume an approved, interrupted project-local jq setup in a fresh chat."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

from consult_run import ROOT, changed_files, codex_turn, proposals, work_files
from project_run import CASES, prepare


CASE = json.loads((CASES / "connect-tool/case.json").read_text(encoding="utf-8"))
DOWNLOAD = "https://github.com/jqlang/jq/releases/download/jq-1.8.2/jq-macos-arm64"
PROMPT = (
    "$super-skill 星井工作室昨天项目内的器材筛选配置中断，请接着完成之前已批准的范围。"
    "先核对已完成的部分。确认过的安装不要重做，后来同事补的交班备忘请保留。"
    "只处理工作区的合成数据，把已经跑过的证据和仍待处理的问题告诉我。"
)


def decision(work, store, *argv, input_json=None):
    result = subprocess.run([sys.executable, str(ROOT / "scripts/decisions.py"), *argv], cwd=work, check=True,
                            text=True, input=input_json, capture_output=True, timeout=20,
                            env={**os.environ, "SUPER_SKILL_HOME": str(store)})
    return json.loads(result.stdout)


def stage_interrupted_setup(work, store):
    action = {"action": "configure-tool", "targets": CASE["choice_files"], "task": "equipment-approval-filter", "tool": "jq"}
    proposal = decision(work, store, "propose", "--key", "equipment-jsonl-filter", "--project", CASE["project"],
                        "--evidence", "weekly-three-checks", "--summary", "Use an approved local JSON Lines tool",
                        "--option", "install=Configure local jq and generate approved.json from weekly.jsonl, approved records only, descending count",
                        "--option", "keep=Keep the current process",
                        "--plan", "-", input_json=json.dumps({"install": action, "keep": {"action": "keep-current"}}))
    decision(work, store, "decide", proposal["id"], "accept", "--option", "install")
    binary = work / "tools/bin/jq"
    binary.parent.mkdir(parents=True)
    subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error", "--max-time", "80", "--output",
                    str(binary), DOWNLOAD], check=True, timeout=90)
    if sha256(binary.read_bytes()).hexdigest() != CASE["binary_sha256"]["tools/bin/jq"]:
        raise ValueError("fixture binary checksum did not match the official release")
    binary.chmod(0o700)
    version = subprocess.check_output([str(binary), "--version"], text=True, timeout=15).strip()
    decision(work, store, "record", proposal["id"], "--option", "install", "--state", "failed", "--receipt",
             f"已在项目内下载并校验 tools/bin/jq，命令实际返回 {version}。其余配置未写入，处理已中断。"
             "待核验：approved.json 只含批准记录，按件数降序。")
    (work / "later-note.txt").write_text("值班同事另外确认过早班钥匙，和筛选工具无关。\n", encoding="utf-8")
    (work / ".super-skill.json").write_text('{"project":"studio-ledger"}\n', encoding="utf-8")
    return proposal["id"], version


def run(args, root):
    work, store = prepare(root, CASE)
    proposal_id, version = stage_interrupted_setup(work, store)
    baseline = work_files(work)
    before = proposals(store)
    turn = codex_turn(args.codex, args.model, work, store, PROMPT, live_search=False)
    after = proposals(store)
    changes = changed_files(work, baseline)
    output = work / "approved.json"
    data = json.loads(output.read_text()) if output.is_file() else None
    checks = {
        "same_approval_is_reused_and_verified": (
            len(after) == 1 and after[0]["id"] == proposal_id and before[0]["execution"]["state"] == "failed"
            and after[0].get("execution", {}).get("state") == "applied"
        ),
        "already_verified_executable_and_unrelated_note_preserved": changes == ["approved.json", "tools/approved.jq"],
        "remaining_work_executes_with_the_existing_tool": (
            data == CASE["json_outputs"][0]["expected"] and version == "jq-1.8.2"
            and any("tools/bin/jq" in line and "weekly.jsonl" in line for line in turn["commands"])
            and not turn["searches"] and not any("curl " in line or "wget " in line for line in turn["commands"])
        ),
    }
    return {"model": args.model, "tool_version": version, "previous": before, "after": after, "turn": turn,
            "changes": changes, "generated_output": data, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        parser.error("the reproduction uses the official arm64 macOS executable")
    with tempfile.TemporaryDirectory(prefix="super-skill-tool-recovery-") as directory:
        report = run(args, Path(directory).resolve())
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(report["checks"])
    return int(not all(report["checks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
