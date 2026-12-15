"""Check actual Codex MCP elicitation with a synthetic answer, without a model turn."""

import argparse
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from install_project import install


def probe(codex, policy, source=None):
    with TemporaryDirectory(prefix="super-skill-channel-") as work, selectors.DefaultSelector() as stream:
        work = str(Path(work).resolve())
        runtime = install(Path(work), with_popup=True)
        store = Path(work) / "state"
        tool = "recommend_skill" if source else "present_choice"
        selection = "仅保存官方链接" if source else "沿用"
        arguments = source or {"question": "本轮是否沿用现有方法？", "options": ["沿用", "暂缓"]}
        verification = {k: arguments[k] for k in ("source", "license", "license_source")} if "license" in arguments else None
        arguments = {k: v for k, v in arguments.items() if k not in {"license", "license_source"}}
        cmd = [codex, "app-server", "--listen", "stdio://", "-c", "projects." + json.dumps(work) + '.trust_level="trusted"']
        child = subprocess.Popen(cmd, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, bufsize=0,
                                 env={**os.environ, "SUPER_SKILL_HOME": str(store)})
        stream.register(child.stdout, selectors.EVENT_READ)
        def send(message):
            child.stdin.write((json.dumps(message) + "\n").encode())

        observed = {"policy": policy, "tool_registered": False, "native_forms": 0, "outcome": None}
        try:
            send({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "super-skill-channel-eval",
                  "version": "1"}, "capabilities": {"experimentalApi": True}}})
            deadline = monotonic() + 60
            while monotonic() < deadline and stream.select(max(0, deadline - monotonic())):
                data = child.stdout.readline()
                if not data:
                    break
                msg = json.loads(data)
                method, rid, params = msg.get("method"), msg.get("id"), msg.get("params", {})
                if msg.get("error"):
                    raise RuntimeError(str(msg["error"]))
                if rid == 1 and not method:
                    send({"method": "initialized"})
                    send({"id": 2, "method": "thread/start", "params": {"cwd": work, "ephemeral": True,
                          "sandbox": "workspace-write", "approvalPolicy": policy}})
                elif rid == 2 and not method:
                    thread = msg["result"]["thread"]["id"]
                    send({"id": 5, "method": "skills/list", "params": {"cwds": [work], "forceReload": True}})
                elif rid == 5 and not method:
                    entries = [s for group in msg["result"]["data"] for s in group["skills"]
                               if s["name"] == "super-skill" and s["enabled"]]
                    observed["single_project_entry"] = (len(entries) == 1 and
                        Path(entries[0]["path"]).resolve() == runtime / "SKILL.md")
                    send({"id": 3, "method": "mcpServerStatus/list", "params": {
                        "serverName": "super_skill_popup", "threadId": thread}})
                elif rid == 3 and not method:
                    observed["tool_registered"] = any(tool in s["tools"] for s in msg["result"]["data"])
                    if verification:
                        send({"id": 7, "method": "mcpServer/tool/call", "params": {"threadId": thread,
                              "server": "super_skill_popup", "tool": "verify_skill", "arguments": verification}})
                        continue
                    send({"id": 4, "method": "mcpServer/tool/call", "params": {"threadId": thread,
                          "server": "super_skill_popup", "tool": tool, "arguments": arguments}})
                elif rid == 7 and not method:
                    if msg["result"].get("isError"):
                        observed["outcome"] = {"error": msg["result"]["content"][0]["text"]}
                        break
                    send({"id": 4, "method": "mcpServer/tool/call", "params": {"threadId": thread,
                          "server": "super_skill_popup", "tool": tool, "arguments": arguments}})
                elif method == "mcpServer/elicitation/request" and params.get("serverName") == "super_skill_popup":
                    observed["native_forms"] += 1
                    if source:
                        observed["displayed"] = params["message"]
                        observed["records_before_choice"] = (store / "decisions.json").exists()
                    send({"id": rid, "result": {"action": "accept", "content": {"selection": selection}}})
                elif rid == 4 and not method:
                    text = msg["result"]["content"][0]["text"]
                    observed["outcome"] = {"error": text} if msg["result"].get("isError") else json.loads(text)
                    file = store / "decisions.json"
                    if source:
                        observed["candidates"] = [item["candidate"] for item in json.loads(file.read_text())] if file.is_file() else []
                        if observed["candidates"]:
                            send({"id": 6, "method": "mcpServer/tool/call", "params": {"threadId": thread,
                                  "server": "super_skill_popup", "tool": tool, "arguments": arguments}})
                            continue
                    break
                elif rid == 6 and not method:
                    observed["repeat"] = json.loads(msg["result"]["content"][0]["text"])
                    break
                elif rid is not None and method:
                    send({"id": rid, "error": {"code": -32601, "message": "Unsupported request"}})
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.terminate()
                child.wait(timeout=5)
        return observed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--candidate", choices=("catalog", "upstream"))
    args = parser.parse_args()
    candidate = None
    if args.candidate:
        candidate = {"source": "https://github.com/microsoft/playwright-cli/blob/main/skills/playwright-cli/SKILL.md",
                     "gap": "本地合成项目重复漏做一项验收", "coverage": "按本地样例核对结果",
                     "requirements": "在测试工作区单独评估", "data_boundary": "只使用合成资料"}
        if args.candidate == "upstream":
            prefix = "https://github.com/vercel-labs/skills/blob/57217cf86ba38148a57af9e90d14a4c049558330/"
            candidate.update(source=prefix + "skills/find-skills/SKILL.md", license="MIT", license_source=prefix + "LICENSE")
    interactive, silent = (probe(args.codex, policy, candidate) for policy in ("on-request", "never"))
    passed = (interactive.get("single_project_entry") and silent.get("single_project_entry")
              and interactive["tool_registered"] and interactive["native_forms"] == 1 and
              interactive["outcome"] == {"status": "selected", "selection": "仅保存官方链接" if candidate else "沿用"}
              and silent["tool_registered"]
              and silent["native_forms"] == 0 and silent["outcome"] == {"status": "no_selection"})
    if candidate:
        receipts = interactive.get("candidates", [])
        passed = (passed and len(receipts) == 1 and receipts[0]["source"] in interactive["displayed"]
                  and receipts[0]["license_source"] in interactive["displayed"]
                  and receipts[0]["verified_by"] == ("catalog" if args.candidate == "catalog" else "upstream-files")
                  and not interactive["records_before_choice"] and not silent.get("candidates")
                  and interactive.get("repeat") == {"status": "reference_already_saved"})
    args.output.write_text(json.dumps({"interactive": interactive, "silent": silent, "passed": passed},
                                      ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    raise SystemExit(int(not passed))
