import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import community
import popup
import trials
from candidates import resolve_catalog
from install_project import install


class CommunitySearchTest(unittest.TestCase):
    def test_opt_in_and_only_controlled_query_reaches_the_provider(self):
        request = {"capability": "pdf-accessibility", "local_status": "checked-no-fit"}
        init = {"id": 1, "method": "initialize", "params": {"capabilities": {"elicitation": {"form": {}}}}}
        tool_list = {"id": 2, "method": "tools/list"}
        search = {"id": 3, "method": "tools/call", "params": {"name": "search_community", "arguments": request}}
        with patch("community.public_json", return_value={"skills": []}) as remote:
            for flag in ("0", "1"):
                with patch.dict(os.environ, {"SUPER_SKILL_COMMUNITY_SEARCH": flag}):
                    out = []
                    popup.serve([init, tool_list, search], out.append)
                    exposed = {t["name"] for t in out[1]["result"]["tools"]}
                    self.assertEqual("search_community" in exposed, flag == "1")
                    if flag == "0":
                        remote.assert_not_called()
                    else:
                        remote.assert_called_once_with("https://skills.sh/api/search?q=pdf+accessibility", 262144)
                        data = self.content(out[-1])
                        self.assertEqual(data, {"status": "no_match", "candidates": []})
            with self.assertRaises(ValueError):
                community.search({**request, "capability": "company private path"})
            with self.assertRaises(ValueError):
                community.search({**request, "local_status": "already-covered"})
            self.assertEqual(remote.call_count, 1)

    def test_rate_limit_offline_invalid_and_filtered_results(self):
        request = {"capability": "pdf-accessibility", "local_status": "checked-no-fit"}
        for error, reason in ((HTTPError("https://skills.sh", 429, "", {}, None), "rate_limited"),
                              (URLError("offline"), "provider_error")):
            with patch("community.public_json", side_effect=error):
                self.assertEqual(community.search(request), {"status": "unavailable", "reason": reason, "candidates": []})
        valid = {"source": "example/tools", "id": "example/tools/scoped-check", "installs": 10}
        malformed = {"source": "example/..", "id": "example/../fake"}
        with patch("community.public_json", return_value={"skills": [malformed, valid, valid]}):
            candidates = community.search(request)["candidates"]
            self.assertEqual([c["id"] for c in candidates], ["example/tools/scoped-check"])
        with patch("community.public_json", return_value={"other": []}):
            self.assertEqual(community.search(request)["reason"], "invalid_response")

    def test_nearest_license_takes_precedence_over_the_root(self):
        commit = "a" * 40
        data = [{"sha": commit, "commit": {"tree": {"sha": "b" * 40}}},
                {"truncated": False, "tree": [{"type": "blob", "path": path} for path in
                    ("skills/check/SKILL.md", "skills/check/LICENSE.txt", "LICENSE")]}]
        candidate = {"repository": "example/tools", "slug": "check"}
        with patch("community.public_json", side_effect=data), patch("community.fetch_public_file", return_value="Restricted") as files:
            with self.assertRaisesRegex(ValueError, "closest upstream license"):
                community.verify_discovered(candidate)
            files.assert_called_once_with(f"https://github.com/example/tools/blob/{commit}/skills/check/LICENSE.txt")

    @staticmethod
    def content(event):
        return json.loads(event["result"]["content"][0]["text"])


class TrialBoundaryTest(unittest.TestCase):
    def test_approved_snapshot_uses_the_claude_code_skill_directory(self):
        with TemporaryDirectory() as directory:
            project = Path(directory).resolve()
            install(project, with_popup=True, host="claude-code")
            candidate = resolve_catalog(trials.PLAYWRIGHT_SOURCE)
            self.assertTrue(trials.install_snapshot(project, candidate, ".claude/skills"))
            self.assertTrue((project / ".claude/skills/playwright-cli/SKILL.md").is_file())
            self.assertFalse((project / trials.TARGET).exists())
            self.assertFalse(trials.install_snapshot(project, candidate, ".claude/skills"))

    def test_private_trial_and_second_choice_are_distinct_project_permissions(self):
        for mode in ("bookmark", "enable", "defer"):
            with self.subTest(mode=mode), TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                project = root / "project"
                project.mkdir()
                install(project, with_popup=True)
                args = {"source": trials.PLAYWRIGHT_SOURCE, "gap": "CSV 验收缺失", "coverage": "核对下载",
                        "requirements": "已配置浏览器", "data_boundary": "仅合成文件"}
                init = {"id": 1, "method": "initialize", "params": {"capabilities": {"elicitation": {"form": {}}}}}
                rec = {"id": 2, "method": "tools/call", "params": {"name": "recommend_skill", "arguments": args}}
                outcome = {"checks": {"csv": True}, "seeded": {"exported": [[], [], [], []]},
                           "control": {"exported": [[], [], []]}, "cli_version": "0.1.25"}
                events = []
                target = project / trials.TARGET
                store = root / "private"

                def answer(call, label):
                    return {"id": call, "result": {"action": "accept", "content": {"selection": label}}}

                def messages():
                    yield init
                    yield rec
                    self.assertEqual(events[-1]["method"], "elicitation/create")
                    self.assertFalse(store.exists())
                    self.assertFalse(target.exists())
                    label = popup.BOOKMARK if mode == "bookmark" else popup.TRIAL
                    yield answer("choice-1", label)
                    if mode == "bookmark":
                        self.assertEqual(len(list(store.glob("trial-*.json"))), 0)
                        return
                    result = CommunitySearchTest.content(events[-1])
                    self.assertEqual(result["status"], "trial_passed")
                    self.assertFalse(target.exists())
                    yield {"id": 3, "method": "tools/call", "params": {"name": "review_trial",
                           "arguments": {"trial_id": result["trial_id"]}}}
                    self.assertEqual(events[-1]["method"], "elicitation/create")
                    self.assertIn("下载 3 行", events[-1]["params"]["message"])
                    self.assertFalse(target.exists())
                    yield answer("choice-2", popup.ENABLE if mode == "enable" else popup.DEFER)

                with patch.dict(os.environ, {"SUPER_SKILL_HOME": str(store)}), patch.object(Path, "cwd", return_value=project), \
                     patch("trials.shutil.which", return_value="/mock/playwright-cli"), patch("trials.compare", return_value=outcome) as comparison:
                    popup.serve(messages(), events.append)
                    self.assertEqual(comparison.call_count, 0 if mode == "bookmark" else 1)
                self.assertEqual(target.exists(), mode == "enable")
                records = list(store.glob("trial-*.json"))
                if mode != "bookmark":
                    record = json.loads(records[0].read_text())
                    self.assertEqual(record["project_changes"], [])
                    self.assertEqual(record["adoption"]["state"], "enabled" if mode == "enable" else "deferred")
                if mode == "enable":
                    external = resolve_catalog(trials.PLAYWRIGHT_SOURCE)
                    self.assertFalse(trials.install_snapshot(project, external))
                    main = target / "SKILL.md"
                    main.write_text("edited by the project owner")
                    with self.assertRaisesRegex(ValueError, "existing Playwright Skill"):
                        trials.install_snapshot(project, external)
                    self.assertEqual(main.read_text(), "edited by the project owner")
