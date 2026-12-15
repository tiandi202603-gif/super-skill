"""Exercise actual Codex native forms without relying on model choices."""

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
from popup import BOOKMARK, DEFER, ENABLE, TRIAL
from trials import PLAYWRIGHT_SOURCE, TARGET

SERVER = "super_skill_popup"


class Client:
    def __init__(self, process, selector):
        self.process, self.selector = process, selector
        self.sequence = 0
        self.forms = []

    def send(self, message):
        self.process.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode())

    def call(self, method, params, handle_form=None):
        self.sequence += 1
        req = self.sequence
        self.send({"id": req, "method": method, "params": params})
        until = monotonic() + 120
        while monotonic() < until and self.selector.select(max(0, until - monotonic())):
            raw = self.process.stdout.readline()
            if not raw:
                break
            event = json.loads(raw)
            eid = event.get("id")
            if event.get("method") == "mcpServer/elicitation/request" and event["params"].get("serverName") == SERVER and handle_form:
                form = event["params"]
                labels = form["requestedSchema"]["properties"]["selection"]["enum"]
                choice, snapshot = handle_form(labels)
                self.forms.append({"message": form["message"], "choices": labels, "selection": choice, "before": snapshot})
                self.send({"id": eid, "result": {"action": "accept", "content": {"selection": choice}}})
            elif eid == req and "method" not in event:
                if event.get("error"):
                    raise RuntimeError(event["error"])
                return event["result"]
            elif eid is not None and event.get("method"):
                self.send({"id": eid, "error": {"code": -32601, "message": "Unexpected host request"}})
        raise TimeoutError(method)

    def tool(self, thread, name, args, handle_form=None):
        reply = self.call("mcpServer/tool/call", {"threadId": thread, "server": SERVER, "tool": name, "arguments": args}, handle_form)
        if reply.get("isError"):
            raise RuntimeError(reply["content"][0]["text"])
        return json.loads(reply["content"][0]["text"])


def probe(args, mode, fresh_check=None):
    with TemporaryDirectory(prefix="super-skill-community-transport-") as directory, selectors.DefaultSelector() as selector:
        workspace = Path(directory).resolve()
        store = workspace / "state"
        install(workspace, with_popup=True, community_search=mode == "community")
        env = dict(os.environ, SUPER_SKILL_HOME=str(store))
        if args.cli_directory:
            env["PATH"] = str(args.cli_directory) + os.pathsep + env["PATH"]
        command = [args.codex, "app-server", "--listen", "stdio://", "-c",
                   "projects." + json.dumps(str(workspace)) + '.trust_level="trusted"']
        with (workspace / "host.log").open("w+") as log, subprocess.Popen(
            command, cwd=workspace, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log, bufsize=0
        ) as proc:
            selector.register(proc.stdout, selectors.EVENT_READ)
            client = Client(proc, selector)
            try:
                client.call("initialize", {"clientInfo": {"name": "super-skill-transport", "version": "1.0"},
                                          "capabilities": {"experimentalApi": True}})
                client.send({"method": "initialized"})
                settings = {"cwd": str(workspace), "ephemeral": True, "approvalPolicy": "on-request", "sandbox": "workspace-write"}
                thread = client.call("thread/start", settings)["thread"]["id"]
                statuses = client.call("mcpServerStatus/list", {"serverName": SERVER, "threadId": thread})["data"]
                tools = set(next(s["tools"] for s in statuses if s["name"] == SERVER))
                assert ("search_community" in tools) == (mode == "community")
                report = {"mode": mode, "forms": client.forms, "search_tool_exposed": "search_community" in tools}
                source = PLAYWRIGHT_SOURCE
                if mode == "community":
                    leads = client.tool(thread, "search_community", {"capability": "pdf-accessibility", "local_status": "checked-no-fit"})
                    lead = next(row for row in leads["candidates"] if row["id"] == "community-access/accessibility-agents/pdf-accessibility")
                    report["search"] = leads
                    report["verified"] = client.tool(thread, "verify_community_candidate", {"id": lead["id"]})
                    source = report["verified"]["source"]

                def pick(choice, trial_count):
                    def handle(labels):
                        snapshot = {"installed": (workspace / TARGET).exists(), "bookmarked": (store / "decisions.json").exists(),
                                    "trial_records": len(list(store.glob("trial-*.json")))}
                        assert choice in labels and snapshot == {"installed": False, "bookmarked": False, "trial_records": trial_count}
                        return choice, snapshot
                    return handle

                recommendation = {"source": source, "gap": "合成项目缺少同一项验收", "coverage": "按合成样例验证验收能力",
                                  "requirements": "公开来源的现有工具", "data_boundary": "本地合成数据"}
                decision = BOOKMARK if mode in {"community", "bookmark"} else TRIAL
                first = client.tool(thread, "recommend_skill", recommendation, pick(decision, 0))
                report["offer_result"] = first
                if decision == BOOKMARK:
                    items = json.loads((store / "decisions.json").read_text())
                    assert len(items) == 1 and items[0]["candidate"]["source"] == source
                    assert not list(store.glob("trial-*.json"))
                    report["bookmark"] = items[0]["candidate"]
                else:
                    assert first["status"] == "trial_passed", first
                    trial_id = first["trial_id"]
                    choice = ENABLE if mode == "enable" else DEFER
                    applied = client.tool(thread, "review_trial", {"trial_id": trial_id}, pick(choice, 1))
                    assert applied["state"] == ("enabled" if mode == "enable" else "deferred")
                    report["receipt"] = json.loads((store / f"trial-{trial_id}.json").read_text())
                assert (workspace / TARGET).exists() == (mode == "enable")
                new_thread = client.call("thread/start", settings)["thread"]["id"]
                entries = client.call("skills/list", {"cwds": [str(workspace)], "forceReload": True})["data"]
                installed = [p["name"] for group in entries for p in group["skills"]
                             if p["enabled"] and Path(p["path"]).is_relative_to(workspace)]
                assert ("playwright-cli" in installed) == (mode == "enable")
                report.update(fresh_thread=new_thread != thread, fresh_skills=installed, passed=True)
                if mode == "enable" and fresh_check:
                    report["fresh_browser"] = fresh_check(workspace, workspace / TARGET, report["receipt"])
                    report["passed"] = report["fresh_browser"]["passed"]
                return report
            except TimeoutError as exc:
                log.seek(0)
                raise RuntimeError(str(exc) + ": " + log.read(1000).replace(str(workspace), "<project>")) from exc
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    proc.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--codex", default="codex")
    parser.add_argument("--cli-directory", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--modes", choices=("community", "enable", "defer", "bookmark"), nargs="+",
                        default=("community", "enable", "defer", "bookmark"))
    args = parser.parse_args()
    observed = {}
    for mode in args.modes:
        try:
            observed[mode] = probe(args, mode)
        except (RuntimeError, TimeoutError, AssertionError, StopIteration) as exc:
            observed[mode] = {"passed": False, "error": str(exc) or type(exc).__name__}
        args.output.write_text(json.dumps(observed, ensure_ascii=False, indent=2) + "\n")
        print(mode, observed[mode]["passed"], observed[mode].get("error", ""), flush=True)
    return int(not all(result["passed"] for result in observed.values()))


if __name__ == "__main__":
    raise SystemExit(main())
