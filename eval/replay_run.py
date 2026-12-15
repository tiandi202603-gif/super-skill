"""Evaluate time-ordered, publicly shareable reconstructions of past work."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
import tempfile

from run import chat, read, write


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--timeout", type=int, default=360)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = Path(__file__).with_name("replay-cases.json")
    cases = read(source)["cases"]
    evidence = {}
    with tempfile.TemporaryDirectory(prefix="super-skill-replay-") as base, ThreadPoolExecutor() as pool:
        sandbox = Path(base).resolve()
        jobs = {}
        for case in cases:
            prefix = "\n".join(f"{n}. {turn}" for n, turn in enumerate(case["input"], 1))
            prompt = (
                "下面是经授权选择的合成历史前缀，仅用于判断当时的情况。"
                "请指出此时实际会发现什么，先做哪些工作，有无需要主动问用户的选项。只返回答复。\n\n"
                + prefix
            )
            key = case["id"]
            jobs[key] = pool.submit(chat, args, sandbox, key, sandbox / f"{key}-store", prompt)
        for case in cases:
            result = jobs[case["id"]].result()
            evidence[case["id"]] = {
                "response_to_prefix": result["output"],
                "later_reference_for_reviewer": case["later"],
                "rubric_for_reviewer": case["rubric"],
                "judgment": "pending",
            }
    write(args.output, {
        "model": args.model,
        "fixture_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "scope": "synthetic chronological development replays; no project actions taken",
        "cases": evidence,
    })
    return 0


if __name__ == "__main__":
    sys.exit(main())
