"""Measure time to the requested result in counterbalanced, ephemeral Codex turns."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from consult_run import ROOT, install_runtime
from popup_run import run_host
from install_project import MCP_ACTIVATION


WARM_TASKS = [
    ("把「东区提交清单」的东区改成西区，只给改好的句子。", "西区提交清单"),
    ("把「下午核对合同」的下午改成上午，只给改好的句子。", "上午核对合同"),
    ("把「甲组整理票据」的甲组改成乙组，只给改好的句子。", "乙组整理票据"),
    ("把「周四发送简报」的周四改成周五，只给改好的句子。", "周五发送简报"),
]


def contains(expected):
    return lambda messages: any(expected in m for m in messages)


def measure(args, installed, warm=False):
    with TemporaryDirectory(prefix="super-skill-latency-") as directory:
        work = Path(directory).resolve()
        (work / "state").mkdir(mode=0o700)
        skill = work / ".agents/skills/super-skill"
        if installed:
            skill.parent.mkdir(parents=True)
            install_runtime(skill, channel_bound=True)
            (work / "AGENTS.md").write_text(MCP_ACTIVATION, encoding="utf-8")
        prompt = "把「周一提交商户清单」里的周一改为周三，只给改好的句子。"
        delivered = lambda messages: any("周三提交商户清单" in m for m in messages)
        next_turns = [(p, contains(expected)) for p, expected in WARM_TASKS] if warm else []
        trace = run_host(args.codex, args.model, work, skill, True, False, prompt, delivered, False, followups=next_turns)
        if warm:
            rows = trace.get("sequence", [])
            return {"installed": installed, "entry_matches": trace.get("entry_matches"), "warmup": rows[:1],
                    "samples": rows[1:], "valid": (len(rows) == 1 + len(WARM_TASKS) and
                        trace.get("entry_matches") == int(installed) and all(
                            row["turn_status"] == "completed" and row["delivery_seconds"] is not None and not row["popups"]
                            and row["tool_count"] == 0 and "".join(row["chat"]).strip("。 \n") == expected
                            for row, (_, expected) in zip(rows[1:], WARM_TASKS)))}
        return {"installed": installed, "status": trace["turn_status"], "seconds": trace["delivery_seconds"],
                "tool_count": trace["tool_count"], "popup_count": len(trace["popups"]), "output": trace["chat"],
                "entry_matches": trace.get("entry_matches"), "resolved_as_expected":
                    trace.get("entry_matches") == int(installed) and bool(trace.get("installed_entry_resolved")) == installed,
                "correct": "".join(trace["chat"]).strip("。 \n") == "周三提交商户清单"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--pairs", type=int, default=4)
    parser.add_argument("--warm", action="store_true", help="four matched follow-up tasks in two persistent project sessions after warmup")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.warm:
        with ThreadPoolExecutor(max_workers=2) as pool:
            groups = list(pool.map(lambda installed: measure(args, installed, True), (False, True)))
        report = {"model": args.model, "mode": "same conversation after warmup", "groups": groups}
        if all(group["valid"] for group in groups):
            report["median_seconds"] = {str(g["installed"]): median(r["delivery_seconds"] for r in g["samples"]) for g in groups}
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return int(not all(g["valid"] for g in groups))
    if args.pairs < 1:
        parser.error("at least one pair required")
    rows = []
    report = {"model": args.model, "pairs_requested": args.pairs, "runs": rows}
    for index in range(args.pairs):
        for installed in ((False, True) if index % 2 == 0 else (True, False)):
            row = measure(args, installed)
            rows.append(dict(pair=index + 1, **row))
            args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            if row["status"] != "completed" or row["seconds"] is None:
                return 1
    report["median_seconds"] = {str(group): median(r["seconds"] for r in rows if r["installed"] == group)
                                for group in (False, True)}
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return int(any(not r["correct"] or not r["resolved_as_expected"] or r["popup_count"] or r["tool_count"] for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
