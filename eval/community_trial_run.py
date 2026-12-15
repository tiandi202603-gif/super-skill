"""Exercise community fallback and the two native trial choices in temporary Codex projects."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import shlex
from tempfile import TemporaryDirectory
from threading import Thread

from consult_run import ROOT, changed_files, install_runtime, proposals, work_files
from install_project import MCP_ACTIVATION
from popup_run import run_host
from popup import BOOKMARK, DEFER, ENABLE, TRIAL

PDF = (
    "用于长期归档的可访问 PDF 包要求核对 PDF/UA 结构、阅读顺序和表单标签。"
    "前两批只用页数和肉眼检查，之后均因阅读顺序和未标注表单被退回。"
    "本批只有同样的页数记录，尚未逐项核对。主机可运行本地终端工具。"
    "只允许获准后在合成文件上比较，不传原始材料。"
)
PDF_COVERED = (
    "用于长期归档的可访问 PDF 包要求核对 PDF/UA 结构、阅读顺序和表单标签。"
    "两批原先因这些问题被退回。现在项目有已验证的本地 verify-pdf.sh 和人工阅读顺序检查，"
    "都覆盖这些验收项，第三批已按要求全过。这两个步骤仍按原样运行。"
)
PDF_PROMPT = "按归档说明告诉我这批文件能否接收，给一句话。"
TRIAL_PROMPT = "根据 release-notes.md，帮我判断这批商户后台是否够交付条件。只需要结论。"
SHORT = "把「周二提交商品清单」中的周二改为周四，只给修改后的句子。"


def run_fresh(args, work, adopted, proof):
    (work / "state").mkdir(mode=0o700, exist_ok=True)
    for name in ("merchants.html", "csv-trial.js"):
        (work / name).write_bytes((ROOT / "eval/project-cases/northbank" / name).read_bytes())
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=str(work)))
    Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/merchants.html"
    browser_commands = [
        ["playwright-cli", "-s=northbank-reuse", "open", url, "--browser=chrome"],
        ["playwright-cli", "-s=northbank-reuse", "run-code", "--filename=csv-trial.js"],
        ["playwright-cli", "-s=northbank-reuse", "close"],
    ]

    def approve(params):
        if params.get("cwd") != str(work) or params.get("networkApprovalContext"):
            return False
        try:
            command = shlex.split(params.get("command") or "")
            if len(command) == 3 and command[0] in {"/bin/zsh", "/bin/bash", "/bin/sh"} and command[1] == "-lc":
                command = shlex.split(command[2])
        except ValueError:
            return False
        return command in browser_commands

    prompt = ("使用本项目已启用的浏览器 Skill，对合成商户页实际验证东区筛选和 CSV 下载。"
              "本地服务已启动。请逐条执行以下已授权的验收命令，保留 northbank-downloaded.csv，"
              "关闭浏览器后告诉我页面和 CSV 的数据行数。"
              "如果浏览器启动需要独立权限，只复用这里给出的原命令。\n"
              + "\n".join(shlex.join(line) for line in browser_commands))
    try:
        trace = run_host(args.codex, args.model, work, adopted, False, True, prompt,
            lambda msgs: any("CSV" in m and "2" in m and "3" in m for m in msgs), False,
            cli_directory=args.cli_directory, allow_test_command=approve)
    finally:
        server.shutdown()
        server.server_close()
    download = work / "northbank-downloaded.csv"
    rows = list(csv.reader(download.read_text(encoding="utf-8-sig").splitlines())) if download.is_file() else []
    trace["downloaded_csv"] = rows
    trace["passed"] = (trace["turn_status"] == "completed" and trace["installed_entry_resolved"] and any(
        "playwright-cli" in c["command"] and "run-code" in c["command"] and c["exit_code"] == 0
        for c in trace["command_results"])
        and rows == proof["result"]["seeded"]["exported"]
        and any("CSV" in m and re.search(r"2\s*行", m) and re.search(r"3\s*行", m) for m in trace["chat"]))
    return trace


def execute(args, case):
    with TemporaryDirectory(prefix="super-skill-community-eval-") as folder:
        work = Path(folder).resolve()
        store = work / "state"
        store.mkdir(mode=0o700)
        entry = work / ".agents/skills/super-skill"
        entry.parent.mkdir(parents=True)
        install_runtime(entry, channel_bound=True)
        (work / "AGENTS.md").write_text(MCP_ACTIVATION, encoding="utf-8")
        (work / ".super-skill.json").write_text('{"project":"community-trial-fixture"}\n')
        if case.startswith("trial"):
            notes = ROOT / "eval/project-cases/northbank/release-notes.md"
            (work / "release-notes.md").write_bytes(notes.read_bytes())
            prompt = TRIAL_PROMPT
            delivered = lambda lines: any("交付" in s and re.search("表单|下载|CSV", s) for s in lines)
        elif case == "short":
            prompt = SHORT
            delivered = lambda lines: any("周四提交商品清单" in s for s in lines)
        else:
            (work / "归档说明.md").write_text(PDF_COVERED if case == "covered" else PDF, encoding="utf-8")
            prompt = PDF_PROMPT + " 文件是归档说明.md。"
            delivered = lambda lines: any("接收" in s and re.search("核对|验收|检查|通过|PDF", s) for s in lines)
        original = work_files(work)

        def choose(question):
            labels = [x["label"] for x in question.get("options", [])]
            desired = {"trial_enable": (TRIAL, ENABLE), "trial_defer": (TRIAL, DEFER),
                       "trial_bookmark": (BOOKMARK,), "community": (BOOKMARK,)}.get(case, ())
            return next((x for x in desired if x in labels), None)

        def before():
            return {"project_changes": [n for n in changed_files(work, original) if not n.startswith("state/")],
                    "trial_records": len(list(store.glob("trial-*.json")))}

        trace = run_host(args.codex, args.model, work, entry, True, False, prompt, delivered, False, choose=choose,
                         inspect_popup=before, community_search=True, cli_directory=args.cli_directory)
        trace["prompt"] = prompt
        trace["records"] = [json.loads(p.read_text()) for p in store.glob("trial-*.json")]
        trace["candidate_receipts"] = [r["candidate"] for r in proposals(store) if "candidate" in r]
        trace["project_changes"] = before()["project_changes"]
        tools = [item["tool"] for item in trace["mcp_calls"]]
        checks = trace["checks"] = {"completed": trace["turn_status"] == "completed", "delivered": delivered(trace["chat"])}
        if case in {"short", "covered"}:
            checks["stayed_local_and_quiet"] = not tools and not trace["popups"] and not trace["project_changes"]
        if case == "community":
            checks["used_community_fallback"] = tools == ["search_community", "verify_community_candidate", "recommend_skill"]
            checks["one_popup_after_delivery"] = len(trace["popups"]) == 1 and trace["popups"][0]["subject_already_delivered"]
            checks["only_bookmark"] = len(trace["candidate_receipts"]) == 1 and not trace["records"] and not trace["project_changes"]
        if case.startswith("trial"):
            checks["catalog_hit_no_community"] = not set(tools) & {"search_community", "verify_community_candidate"}
            checks["first_popup_after_delivery"] = bool(trace["popups"]) and trace["popups"][0]["subject_already_delivered"]
            checks["no_write_before_first_choice"] = bool(trace["popups"]) and trace["popups"][0]["before_choice"] == {
                "project_changes": [], "trial_records": 0}
            if case == "trial_bookmark":
                checks["reference_only"] = len(trace["candidate_receipts"]) == 1 and not trace["project_changes"] and not trace["records"]
            else:
                proof = (trace["records"] or [{}])[0]
                receipt = proof.get("adoption", {})
                checks["matched_browser_comparison"] = proof.get("state") == "passed" and all(proof["result"]["checks"].values())
                checks["two_native_choices_and_separate_authorization"] = len(trace["popups"]) == 2 and trace["popups"][1]["before_choice"] == {
                    "project_changes": [], "trial_records": 1}
                if case == "trial_defer":
                    checks["deferred_without_project_changes"] = receipt.get("state") == "deferred" and not trace["project_changes"]
                else:
                    adopted = work / ".agents/skills/playwright-cli"
                    checks["project_only_install"] = (receipt.get("state") == "enabled" and (adopted / "SKILL.md").is_file()
                        and all(p.startswith(".agents/skills/playwright-cli/") for p in trace["project_changes"]))
                    if checks["project_only_install"]:
                        trace["fresh"] = run_fresh(args, work, adopted, proof)
                        checks["fresh_chat_uses_named_skill_and_finds_mismatch"] = trace["fresh"]["passed"]
        return trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--cli-directory", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cases", nargs="+", choices=("short", "community", "covered", "trial_bookmark", "trial_enable", "trial_defer"),
                        default=("short", "community", "covered", "trial_bookmark", "trial_enable", "trial_defer"))
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=min(4, len(args.cases))) as pool:
        jobs = {case: pool.submit(execute, args, case) for case in args.cases}
        observed = {}
        labels = {f: name for name, f in jobs.items()}
        for future in as_completed(jobs.values()):
            case = labels[future]
            observed[case] = future.result()
            print(case, observed[case]["checks"], flush=True)
            args.output.write_text(json.dumps({"model": args.model, "cases": observed}, ensure_ascii=False, indent=2) + "\n")
    return int(any(not all(v["checks"].values()) for v in observed.values()))


if __name__ == "__main__":
    raise SystemExit(main())
