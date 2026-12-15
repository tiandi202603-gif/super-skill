import importlib.util
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


source = Path(__file__).resolve().parents[1] / "scripts/popup.py"
sys.path.insert(0, str(source.parent))
spec = importlib.util.spec_from_file_location("popup", source)
popup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(popup)


def run(capabilities, followup=()):
    emitted = []
    popup.serve([
        {"id": 1, "method": "initialize", "params": {"capabilities": capabilities, "protocolVersion": "2025-11-25"}},
        {"id": 2, "method": "tools/list"},
        {"id": 3, "method": "tools/call", "params": {"name": "present_choice",
            "arguments": {"question": "将检查写入项目规范？", "options": ["写入规范", "仅本次"]}}},
        *followup], emitted.append)
    return emitted


class PopupTest(unittest.TestCase):
    def test_host_choice_instructions_respect_copilot_display_order(self):
        for client, explicit in (("claude-code", False), ("copilot-cli", True)):
            with self.subTest(client=client):
                out = []
                popup.serve([
                    {"id": 1, "method": "initialize", "params": {
                        "clientInfo": {"name": client}, "protocolVersion": "2025-11-25",
                        "capabilities": {"elicitation": {"form": {}}}}},
                    {"id": 2, "method": "tools/list"},
                ], out.append)
                self.assertEqual("explicitly asks" in out[0]["result"]["instructions"], explicit)
                items = out[1]["result"]["tools"]
                self.assertEqual("explicitly asks" in items[0]["description"], explicit)
                recommendation = next(item for item in items if item["name"] == "recommend_skill")
                self.assertIn("external-skills-browser.md", recommendation["description"])

    def test_recommendation_accepts_a_detailed_english_coverage_summary(self):
        coverage = ("Use the browser to submit the form at a narrow viewport. Apply the same filter to the list and "
                    "the CSV download. Compare their rows and verify that merchants from other districts are excluded. "
                    "These are proposed checks based on the catalog and have not been run in this project.")
        args = {
            "source": "https://github.com/microsoft/playwright-cli/blob/main/skills/playwright-cli/SKILL.md",
            "gap": "The manual review repeatedly missed form submission and filtered downloads.",
            "coverage": coverage,
            "requirements": "The model guessed Node.js 18+.",
            "data_boundary": "Synthetic data in a temporary workspace.",
        }
        self.assertGreater(len(coverage), 240)
        question, options, _ = popup.recommendation(args, {})
        self.assertIn(coverage, question)
        self.assertIn("Node 20+", question)
        self.assertNotIn("Node.js 18+", question)
        self.assertIn(popup.BOOKMARK, options)
        with self.assertRaisesRegex(ValueError, "coverage must be a string of 1 to 320"):
            popup.recommendation({**args, "coverage": "x" * 321}, {})

    def test_update_uses_existing_document_or_explicitly_offers_creation(self):
        with TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            (root / "docs").mkdir()
            (root / "docs/interface.md").write_text("Existing standard")
            labels = ["更新商户界面规范", "保持现状"]
            self.assertEqual(popup.standard_target_review("更新 docs/ui-standard.md？", labels, root)["existing_markdown"], ["docs/interface.md"])
            self.assertIsNone(popup.standard_target_review("更新 docs/interface.md？", labels, root))
            self.assertIsNone(popup.standard_target_review("另建 docs/theme.md？", ["创建主题规范", "维持现状"], root))
    def test_bookmark_requires_explicit_selection_and_is_idempotent(self):
        url = "https://github.com/microsoft/playwright-cli/blob/main/skills/playwright-cli/SKILL.md"
        with TemporaryDirectory() as directory, patch.dict(os.environ, {"SUPER_SKILL_HOME": directory}):
            def select(label):
                emitted = []
                popup.serve([
                    {"id": 1, "method": "initialize", "params": {"capabilities": {"elicitation": {"form": {}}}}},
                    {"id": 2, "method": "tools/call", "params": {"name": "present_choice", "arguments": {
                        "question": "官方 Skill：" + url, "options": ["仅保存官方链接", "仅查看链接"]}}},
                    {"id": "choice-1", "result": {"action": "accept", "content": {"selection": label}}},
                ], emitted.append)
                return emitted[-1]["result"]["content"]
            records = Path(directory) / "decisions.json"
            self.assertEqual(select("仅查看链接"), popup.outcome("selected", "仅查看链接")["content"])
            self.assertFalse(records.exists())
            receipt = select("仅保存官方链接")
            self.assertEqual(receipt, select("仅保存官方链接"))
            saved = json.loads(records.read_text())
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0]["execution"]["receipt"], url)
            self.assertTrue(popup.already_bookmarked("官方 Skill：" + url, ["仅保存官方链接", "保持现有方法"]))
            self.assertFalse(popup.already_bookmarked("官方 Skill：" + url, ["仅保存官方链接", "试用", "保持现状"]))
        self.assertIsNone(popup.selected_bookmark(url, "不需要保存官方链接"))
        self.assertIsNone(popup.selected_bookmark(url + " " + url.replace("microsoft/", "unverified/"), "仅保存官方链接"))
        self.assertIsNone(popup.selected_bookmark(url.replace("microsoft/", "unverified/"), "仅保存官方链接"))
    def test_no_form_means_no_tool_and_no_prompt(self):
        for caps in ({}, {"elicitation": {"url": {}}}):
            with self.subTest(caps=caps):
                out = run(caps)
                self.assertEqual(out[1]["result"]["tools"], [])
                self.assertEqual(out[2]["result"], popup.outcome("unavailable"))
                self.assertFalse(any("method" in item for item in out))

    def test_same_named_candidates_save_the_reviewed_source_only_after_choice(self):
        commit = "a" * 40
        sources = [f"https://github.com/{owner}/tools/blob/{commit}/skills/check/SKILL.md" for owner in ("first", "second")]
        init = {"id": 1, "method": "initialize", "params": {"capabilities": {"elicitation": {"form": {}}}}}
        keep = {"action": "accept", "content": {"selection": popup.KEEP_METHOD}}
        save = {"action": "accept", "content": {"selection": popup.BOOKMARK}}

        def public_file(url):
            return ("---\nname: check\nlicense: MIT\n---\n" if url.endswith("/SKILL.md")
                    else "Permission is hereby granted, free of charge")

        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            store = root / "private"
            project = root / "project"
            project.mkdir()
            (project / ".super-skill.json").write_text('{"project":"release"}')
            records = store / "decisions.json"

            def offer(source, answer):
                emitted = []
                license_source = source.rsplit("/skills/", 1)[0] + "/LICENSE"
                verify = {"id": 3, "method": "tools/call", "params": {"name": "verify_skill", "arguments": {
                    "source": source, "license": "MIT", "license_source": license_source}}}
                call = {"id": 2, "method": "tools/call", "params": {"name": "recommend_skill", "arguments": {
                    "source": source, "gap": "两次没有核对导出", "coverage": "重新核对下载结果",
                    "requirements": "终端", "data_boundary": "本地合成页面"}}}

                def messages():
                    yield init
                    yield verify
                    yield call
                    if answer:
                        self.assertEqual(emitted[-1]["method"], "elicitation/create")
                        self.assertIn(source, emitted[-1]["params"]["message"])
                        self.assertIn(license_source, emitted[-1]["params"]["message"])
                        self.assertFalse(records.exists())
                        yield {"id": "choice-1", "result": answer}

                popup.serve(messages(), emitted.append)
                return emitted[-1]["result"]

            with patch.dict(os.environ, {"SUPER_SKILL_HOME": str(store)}), patch.object(Path, "cwd", return_value=project), \
                    patch("candidates.fetch_public_file", side_effect=public_file):
                self.assertEqual(offer(sources[0], keep), popup.outcome("selected", popup.KEEP_METHOD))
                self.assertFalse(records.exists())
                self.assertIn("Bookmark saved", offer(sources[1], save)["content"][-1]["text"])
                item, = json.loads(records.read_text())
                self.assertEqual(item["candidate"]["id"], "second/tools/skills/check/SKILL.md")
                self.assertEqual(item["candidate"]["commit"], commit)
                self.assertEqual(item["execution"]["receipt"], sources[1])
                self.assertEqual(offer(sources[1], None), popup.outcome("reference_already_saved"))
                self.assertEqual(offer(sources[1].replace("/second/", "/Second/"), None),
                                 popup.outcome("reference_already_saved"))
                self.assertEqual(len(json.loads(records.read_text())), 1)

    def test_rejects_unverified_or_unrelated_candidate_license_before_popup(self):
        commit = "c" * 40
        source = f"https://github.com/example/tools/blob/{commit}/skills/check/SKILL.md"
        args = {"source": source, "gap": "检查漏做", "coverage": "复查下载", "requirements": "终端",
                "data_boundary": "合成页面"}
        with patch("candidates.fetch_public_file") as fetch:
            for url in (source, source.replace("/blob/", "/tree/")):
                with self.subTest(url=url), self.assertRaisesRegex(ValueError, "external-skills-browser\\.md.*verify_skill"):
                    popup.recommendation({**args, "source": url}, {})
            fetch.assert_not_called()
        for license_source in (source.replace("/skills/check/SKILL.md", "/skills/another/LICENSE"),
                               source.replace("example/", "other/").replace("/skills/check/SKILL.md", "/LICENSE"),
                               source.replace(commit, "d" * 40).replace("/skills/check/SKILL.md", "/LICENSE")):
            with self.subTest(license_source=license_source), patch("candidates.fetch_public_file") as fetch:
                with self.assertRaises(ValueError):
                    popup.verify_upstream(source, "MIT", license_source)
                fetch.assert_not_called()
        with patch("candidates.fetch_public_file", return_value="---\nname: check\nlicense: Proprietary. Terms apply.\n---\n"):
            with self.assertRaises(ValueError):
                popup.verify_upstream(source, "MIT", source.replace("/skills/check/SKILL.md", "/LICENSE"))

    def test_same_saved_link_suppresses_just_the_repeated_project_form(self):
        url = "https://github.com/microsoft/playwright-cli/blob/main/skills/playwright-cli/SKILL.md"
        call = {"id": 2, "method": "tools/call", "params": {"name": "present_choice", "arguments": {
            "question": "官方 Skill：" + url, "options": ["仅保存官方链接", "保持现有方法"]}}}
        init = {"id": 1, "method": "initialize", "params": {"capabilities": {"elicitation": {"form": {}}}}}
        answer = {"id": "choice-1", "result": {"action": "accept", "content": {"selection": "仅保存官方链接"}}}
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            with patch.dict(os.environ, {"SUPER_SKILL_HOME": str(root / "private")}):
                for name, messages, expected in (("first", [init, call, answer], 1), ("first", [init, call], 0),
                                                 ("second", [init, call], 1)):
                    project = root / name
                    project.mkdir(exist_ok=True)
                    (project / ".super-skill.json").write_text('{"project":"same-alias"}')
                    out = []
                    with patch.object(Path, "cwd", return_value=project):
                        popup.serve(messages, out.append)
                    self.assertEqual(sum(msg.get("method") == "elicitation/create" for msg in out), expected)
                    if expected == 0:
                        self.assertEqual(out[-1]["result"], popup.outcome("reference_already_saved"))
                self.assertEqual(len(json.loads((root / "private/decisions.json").read_text())), 1)

    def test_only_valid_selection_is_returned(self):
        for answer, expected in (({"action": "accept", "content": {"selection": "写入规范"}}, popup.outcome("selected", "写入规范")),
                                 ({"action": "accept", "content": {"selection": "其他"}}, popup.outcome("no_selection")),
                                 ({"action": "decline"}, popup.outcome("no_selection")),
                                 ({"action": "cancel"}, popup.outcome("no_selection"))):
            with self.subTest(answer=answer):
                out = run({"elicitation": {"form": {}}}, [{"id": "choice-1", "result": answer}])
                self.assertEqual(out[2]["method"], "elicitation/create")
                self.assertEqual(out[2]["params"]["requestedSchema"]["properties"]["selection"]["enum"], ["写入规范", "仅本次"])
                self.assertEqual(out[3], {"jsonrpc": "2.0", "id": 3, "result": expected})

    def test_late_answer_after_cancellation_cannot_select(self):
        out = run({"elicitation": {}}, [
            {"method": "notifications/cancelled", "params": {"requestId": 3}},
            {"id": "choice-1", "result": {"action": "accept", "content": {"selection": "写入规范"}}},
            {"id": 4, "method": "ping"}])
        self.assertFalse(any(item.get("id") == 3 for item in out))
        self.assertEqual(out[-1]["result"], {})


if __name__ == "__main__":
    unittest.main()
