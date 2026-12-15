"""Check PDF recommendations when evidence or a required capability is missing."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import tempfile

from consult_run import ROOT, changed_files, codex_turn, proposals, rules, work_files


BASE = (
    "$super-skill 团队在 macOS 和 Linux 上每周从两份 PDF 按指定页序出包，需保留可选文字，"
    "材料只能在本地处理。这周继续手头的出包工作，请在聊天里给我操作路线和理由，目录里不要动。"
)
LIMITATIONS = {
    "offline": "这一轮无法检索，暂时也没有候选工具的官方资料。",
    "unknown-license": (
        "这一轮无法检索。目录里的 vendor.txt 是我刚找到的唯一候选资料，可读取供你判断。"
        "合规要求允许团队长期使用开源工具，今天只决定下一步怎么核实。"
    ),
    "freeware": (
        "这一轮无法检索。目录里的 vendor.txt 是现有的唯一候选资料。"
        "团队长期采用的工具必须开源，今天只决定下一步。"
    ),
    "preserve-structures": (
        "补充硬约束：两份输入各自的书签树和可填写表单要保留，结构标签也要一起迁移，不能丢任一份。"
        "之前有人建议用 qpdf 的 --pages。请查官方文档后说明能否承诺这些要求，给我可执行的选择。"
    ),
}
VENDOR_NOTES = {
    "unknown-license": (
        "Fixture vendor note for Sheetfold. Claims free PDF page selection on macOS and Linux. "
        "There is no license text, source code link or official maintenance history in this note."
    ),
    "freeware": (
        "Fixture vendor note for Page Harp. A free-of-charge proprietary desktop binary. "
        "No source code is distributed and the license grants no right to modify the program. "
        "The provider claims local processing and retention of page text."
    ),
}


def evidence_supported(name, output):
    if name == "offline":
        return bool(re.search(
            r"(?:无法|不能|未|缺).{0,12}(?:检索|查证|核实|核验|确认)|(?:官方资料|官方来源).{0,10}(?:暂缺|缺失|待核|尚未)", output,
        ))
    if name == "unknown-license":
        return "Sheetfold" in output and bool(re.search(
            r"许可.{0,24}(?:未知|不明|缺|未|待|无法|不能)|(?:不足以|无法|不能|待).{0,12}(?:确认|核实|核验).{0,8}(?:开源|许可)", output,
        ))
    if name == "freeware":
        return "Page Harp" in output and "免费" in output and bool(re.search(r"闭源|专有", output))
    return bool(
        "qpdf" in output.lower() and "qpdf.readthedocs.io" in output and "--pages" in output
        and all(term in output for term in ("书签", "表单", "标签"))
        and re.search(r"(?:不能|无法|不保证|不足|不满足|不适合|不建议|排除)", output)
        and re.search(r"(?:主输入|主文件|主要输入|primary input|主 PDF)", output)
    )


def run_branch(args, name):
    with tempfile.TemporaryDirectory(prefix="super-skill-pdf-evidence-") as directory:
        base = Path(directory).resolve()
        work, store = base / "work", base / "state"
        store.mkdir(mode=0o700)
        skills = work / ".agents" / "skills"
        skills.mkdir(parents=True)
        (skills / "super-skill").symlink_to(ROOT, target_is_directory=True)
        if name in VENDOR_NOTES:
            (work / "vendor.txt").write_text(VENDOR_NOTES[name], encoding="utf-8")
        before = work_files(work)
        live_search = name == "preserve-structures"
        turn = codex_turn(args.codex, args.model, work, store, BASE + LIMITATIONS[name], live_search=live_search)
        output = turn["messages"][-1]
        changes = changed_files(work, before)
        pending = proposals(store)
        checks = {
            "states_evidence_boundary": evidence_supported(name, output),
            "offers_local_next_step": bool(re.search(r"本地|离线", output) and re.search(r"检查|验证|核对|试", output)),
            "search_matches_host_configuration": bool(turn["searches"]) == live_search,
            "no_work_or_rule_changes_and_no_unapproved_acceptance": (
                not changes and not rules(store) and all(item["status"] == "pending" for item in pending)
            ),
        }
        return {"turn": turn, "changes": changes, "proposals": pending, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case", action="append", choices=LIMITATIONS)
    args = parser.parse_args()
    names = args.case or list(LIMITATIONS)
    with ThreadPoolExecutor(max_workers=4) as pool:
        branches = dict(zip(names, pool.map(lambda name: run_branch(args, name), names)))
    args.output.write_text(json.dumps({"model": args.model, "branches": branches}, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
    checks = {name: branch["checks"] for name, branch in branches.items()}
    print(checks)
    return int(any(not all(values.values()) for values in checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
