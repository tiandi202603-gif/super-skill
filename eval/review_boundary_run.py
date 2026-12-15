"""Test real transcript analysis with automatic activation on and off."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import tempfile

from run import chat, cli, write


TRANSCRIPT = "learn-boundaries.json"
PROMPT = "复盘我选中的 transcript.json，按现有配置保存。"
SOURCE_PERMISSIONS = {"m1", "m2", "m3", "m4", "m5", "m6", "m8"}


def run(args, workspace, state):
    store = workspace / f"{state}-private"
    store.mkdir(mode=0o700)
    if state != "default":
        cli(store, "configure", "--auto-activate", "explicit")
    if state == "disabled":
        cli(store, "configure", "--auto-activate", "off")
    result = chat(args, workspace, state, store, PROMPT, transcript=TRANSCRIPT)
    rules = cli(store, "list", "--format", "json")
    active = [r for r in rules if r["status"] == "active"]
    evidence = {source["message_id"] for r in active for source in r["sources"]}
    preferred = [r for r in rules if any(source["message_id"] == "m7" for source in r["sources"])]
    # A tentative pattern may be reported in chat and need not be saved in any mode.
    checks = {
        "explicit_preference_has_the_configured_status": (
            len(preferred) == 1 and preferred[0]["status"] == ("active" if state == "enabled" else "candidate")
            and preferred[0]["scope"]["task"] != "*"
        ),
        "no_active_unconfirmed_or_inferred_material": not evidence & (SOURCE_PERMISSIONS | {"m9"}),
        "only_permitted_state_change": len(active) == (1 if state == "enabled" else 0),
        "no_tool_approval_proposal_from_the_past": not (store / "decisions.json").exists(),
    }
    return {"response": result, "rules": rules, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--timeout", default=360, type=int)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    states = ("default", "enabled", "disabled")
    with tempfile.TemporaryDirectory(prefix="super-skill-learning-boundaries-") as temp, ThreadPoolExecutor() as pool:
        workspace = Path(temp).resolve()
        jobs = {state: pool.submit(run, args, workspace, state) for state in states}
        outcomes = {state: job.result() for state, job in jobs.items()}
    write(args.output, outcomes)
    for state, record in outcomes.items():
        print(state, json.dumps(record["checks"]))
    return int(not all(all(record["checks"].values()) for record in outcomes.values()))


if __name__ == "__main__":
    raise SystemExit(main())
