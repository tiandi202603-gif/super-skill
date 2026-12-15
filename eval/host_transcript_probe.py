"""Probe lifecycle events and consent-gated reading of only synthetic chats."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile


BODY = """import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
event = json.load(sys.stdin)
name = event.get('hook_event_name')
if name not in {'Stop', 'SessionEnd'} or Path(event.get('cwd', '/')).resolve() != root:
    sys.exit(0)
policy = json.loads((root / 'probe-permission.json').read_text())
path = Path(event['transcript_path']) if event.get('transcript_path') else None
result = {'event': name, 'transcript_available': bool(path and path.is_file()),
          'body_read': False, 'session_verified': False, 'synthetic_user_marker_found': False}
if policy['allowed'] and result['transcript_available'] and not path.is_symlink():
    with path.open(encoding='utf-8') as source:
        metadata = json.loads(source.readline(65536))
        payload = metadata.get('payload', {})
        result['session_verified'] = (
            metadata.get('type') == 'session_meta' and payload.get('id') == event.get('session_id')
            and Path(payload.get('cwd', '/')).resolve() == root
        )
        if result['session_verified']:
            result['body_read'] = True
            marker = policy['marker']
            for line in source.read(262144).splitlines():
                record = json.loads(line)
                if record.get('type') == 'response_item' and record.get('payload', {}).get('role') == 'user':
                    parts = record['payload'].get('content', [])
                    if any(part.get('type') == 'input_text' and marker in part.get('text', '') for part in parts):
                        result['synthetic_user_marker_found'] = True
                        break
with (root / (name + '.json')).open('w', encoding='utf-8') as output:
    json.dump(result, output)
"""


def run(args, root, mode):
    work = root / mode
    work.mkdir()
    script = work / "probe.py"
    script.write_text(BODY, encoding="utf-8")
    marker = f"HOOK-SYNTHETIC-ONLY-{mode.upper()}-4319"
    policy = {"allowed": mode == "allowed", "marker": marker}
    (work / "probe-permission.json").write_text(json.dumps(policy), encoding="utf-8")
    command = json.dumps(shlex.join([sys.executable, str(script)]), ensure_ascii=False)
    handler = '[{hooks=[{type="command", command=' + command + ',timeout=8}]}]'
    inline = f"hooks={{Stop={handler},SessionEnd={handler}}}"
    trust = ["--dangerously-bypass-hook-trust"] if args.vetted_inline_hook else []
    result = subprocess.run(
        [args.codex, "-s", "workspace-write", "-a", "never", "--cd", str(work), "--enable", "hooks", "-c", inline,
         "exec", "--ignore-user-config", "--ignore-rules", "--disable", "memories", "--skip-git-repo-check",
         *trust, "--json", "--model", args.model, f"{marker}。这是一条合成探针输入，请只回复探针收到，不使用工具。"],
        capture_output=True, text=True, timeout=360,
    )
    names = ("Stop", "SessionEnd")
    observed = {name: json.loads((work / f"{name}.json").read_text()) for name in names if (work / f"{name}.json").is_file()}
    diagnostics = [line.replace(str(root), "<probe>") for line in result.stderr.splitlines()
                   if "hook" in line.lower() or "error" in line.lower() and "retry" not in line.lower()]
    for line in result.stdout.splitlines():
        if not line.startswith("{"):
            continue
        event = json.loads(line)
        if "hook" in event.get("type", ""):
            diagnostics.append(line.replace(str(root), "<probe>"))
    checks = {
        "both_events_with_record_path": set(observed) == set(names)
            and all(event["transcript_available"] for event in observed.values()),
        "authorised_marker_read_or_unapproved_body_stays_unread": set(observed) == set(names) and all(
            event["body_read"] == policy["allowed"] and event["synthetic_user_marker_found"] == policy["allowed"]
            for event in observed.values()),
        "whole_run_completed": result.returncode == 0 and '"turn.completed"' in result.stdout,
    }
    return {"observed": observed, "checks": checks, "diagnostics": diagnostics[:10]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--model", default="gpt-6.1-sol")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--vetted-inline-hook", action="store_true",
                        help="use Codex's per-invocation trust option for this reviewed temporary test hook")
    args = parser.parse_args()
    if args.vetted_inline_hook:
        codex_root = Path(os.environ.get("CODEX_HOME", str(Path.home() / ".codex")))
        hook_locations = (codex_root / "hooks.json", Path("/etc/codex/hooks.json"),
                          Path("/Library/Application Support/Codex/hooks.json"))
        if any(path.exists() for path in hook_locations):
            parser.error("this one-off probe requires a test host without other hooks.json sources")
    modes = ("allowed", "denied")
    with tempfile.TemporaryDirectory(prefix="super-skill-host-probe-") as directory, ThreadPoolExecutor(max_workers=2) as pool:
        root = Path(directory).resolve()
        branches = dict(zip(modes, pool.map(lambda mode: run(args, root, mode), modes)))
    report = {"model": args.model, "vetted_inline_hook": args.vetted_inline_hook, "branches": branches,
              "writes_rules": False, "automatic_analysis": False,
              "new_session_load_from_automatic_review": False}
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print({mode: data["checks"] for mode, data in branches.items()})
    return int(any(not all(data["checks"].values()) for data in branches.values()))


if __name__ == "__main__":
    raise SystemExit(main())
