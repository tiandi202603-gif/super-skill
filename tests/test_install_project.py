import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from install_project import install


class ProjectInstallationTest(unittest.TestCase):
    def test_approved_rule_is_shared_by_hosts_only_in_the_same_project(self):
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            project, other = root / "project", root / "other"
            project.mkdir()
            other.mkdir()
            claude = install(project, with_popup=True, host="claude-code")
            copilot = install(project, with_popup=True, host="copilot-cli")
            second = install(other, with_popup=True, host="copilot-cli")
            project_id = json.loads((project / ".super-skill.json").read_text())["project"]
            (other / ".super-skill.json").write_text(json.dumps({"project": project_id}))
            fixture = root / "selected.json"
            text = "Always include a release evidence heading for this project."
            fixture.write_text(json.dumps({"conversation_id": "source", "messages": [
                {"id": "m1", "role": "user", "segments": [{"kind": "own", "text": text}]},
            ]}))
            env = {**os.environ, "SUPER_SKILL_HOME": str(root / "private")}

            def call(entry, cwd, *args, payload=None):
                result = subprocess.run([sys.executable, "-B", str(entry / "scripts/rules.py"), *args],
                                        cwd=cwd, env=env, input=payload, capture_output=True,
                                        text=True, check=True)
                return json.loads(result.stdout)

            call(claude, project, "configure", "--auto-activate", "explicit")
            request = {"proposals": [{"key": "release-evidence", "scope": {"task": "release-report", "project": project_id},
                                      "text": text, "basis": "explicit", "sources": [{"message_id": "m1", "segment": 0}]}]}
            call(claude, project, "review", "--input", str(fixture), "--proposals", "-", payload=json.dumps(request))
            arguments = ("apply", "--task", "release-report", "--project", project_id, "--format", "json")
            self.assertEqual([rule["text"] for rule in call(copilot, project, *arguments)["rules"]], [text])
            self.assertEqual(call(second, other, *arguments)["rules"], [])

    def test_new_hosts_use_project_files_and_share_the_mcp_entry(self):
        for order in (("claude-code", "copilot-cli"), ("copilot-cli", "claude-code")):
            with self.subTest(order=order), TemporaryDirectory() as folder:
                project = Path(folder).resolve()
                config = project / ".mcp.json"
                config.write_text(json.dumps({"mcpServers": {"existing": {"command": "other"}}}))
                instructions = project / "CLAUDE.md"
                instructions.write_text("# Keep these project instructions\n")
                entries = {host: install(project, with_popup=True, host=host) for host in order}
                self.assertEqual(entries["claude-code"], project / ".claude/skills/super-skill")
                self.assertEqual(entries["copilot-cli"], project / ".agents/skills/super-skill")
                self.assertFalse((project / ".codex").exists())
                self.assertTrue(instructions.read_text().startswith("# Keep these project instructions\n"))
                self.assertIn(".claude/skills/super-skill", instructions.read_text())
                self.assertIn("explicitly asks for a Super Skill suggestion", (project / "AGENTS.md").read_text())
                servers = json.loads(config.read_text())["mcpServers"]
                self.assertEqual(servers["existing"], {"command": "other"})
                self.assertEqual(Path(servers["super_skill_popup"]["args"][1]),
                                 entries[order[0]] / "scripts/popup.py")
                snapshot = config.read_bytes()
                install(project, with_popup=True, host="codex")
                for host in order:
                    self.assertEqual(entries[host], install(project, with_popup=True, host=host))
                self.assertEqual(snapshot, config.read_bytes())

    def test_copilot_keeps_existing_repository_mcp_file(self):
        with TemporaryDirectory() as folder:
            project = Path(folder).resolve()
            config = project / ".github/mcp.json"
            config.parent.mkdir()
            config.write_text('{"existing":{"command":"other"}}\n')
            install(project, with_popup=True, host="copilot-cli")
            self.assertFalse((project / ".mcp.json").exists())
            servers = json.loads(config.read_text())
            self.assertEqual(servers["existing"], {"command": "other"})
            self.assertEqual(servers["super_skill_popup"]["args"][-2:], ["--project-root", str(project)])

    def test_foreign_mcp_entry_is_preserved_and_installation_aborts(self):
        with TemporaryDirectory() as folder:
            project = Path(folder).resolve()
            config = project / ".mcp.json"
            original = '{"mcpServers":{"super_skill_popup":{"command":"different"}}}\n'
            config.write_text(original)
            with self.assertRaisesRegex(ValueError, "MCP entry differs"):
                install(project, with_popup=True, host="claude-code")
            self.assertEqual(config.read_text(), original)
            self.assertFalse((project / "CLAUDE.md").exists())
            self.assertFalse((project / ".claude").exists())

    def test_quiet_install_omits_optional_proposal_materials(self):
        with TemporaryDirectory() as folder:
            project = Path(folder).resolve()
            entry = install(project)
            self.assertEqual(sorted(p.name for p in (entry / "references").iterdir()), ["rules.md"])
            self.assertFalse((entry / "scripts/popup.py").exists())
            self.assertFalse((project / ".codex").exists())
            self.assertNotIn("Optional suggestions", (entry / "SKILL.md").read_text())
            self.assertIn("rules.md", (entry / "SKILL.md").read_text())
            self.assertFalse((project / ".super-skill.json").exists())

    def test_project_profile_binds_fresh_scope_and_preserves_existing_alias(self):
        with TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            for name in ("first", "second"):
                project = root / name
                project.mkdir()
                install(project, with_popup=True)
            first = root / "first/.super-skill.json"
            before = json.loads(first.read_text())["project"]
            self.assertNotEqual(before, json.loads((root / "second/.super-skill.json").read_text())["project"])
            install(first.parent, with_popup=True)
            self.assertEqual(before, json.loads(first.read_text())["project"])
            first.write_text('{"project":"chosen-by-owner"}\n')
            install(first.parent, with_popup=True)
            self.assertEqual(first.read_text(), '{"project":"chosen-by-owner"}\n')

    def test_preserves_project_instructions_and_installs_exactly_one_skill(self):
        with TemporaryDirectory() as folder:
            project = Path(folder).resolve()
            original = b"Existing project instructions.\r\n"
            instructions = project / "AGENTS.md"
            instructions.write_bytes(original)
            runtime = install(project, with_popup=True)
            snapshot = instructions.read_bytes()
            self.assertTrue(snapshot.startswith(original))
            self.assertEqual(list(runtime.rglob("SKILL.md")), [runtime / "SKILL.md"])
            self.assertTrue((runtime / "scripts/popup.py").is_file())
            self.assertIn(str(runtime / "scripts/popup.py"), (project / ".codex/config.toml").read_text())
            self.assertEqual(install(project, with_popup=True), runtime)
            self.assertEqual(instructions.read_bytes(), snapshot)
            (runtime / "SKILL.md").write_text("user edit")
            with self.assertRaisesRegex(ValueError, "different installation"):
                install(project, with_popup=True)
            self.assertEqual((runtime / "SKILL.md").read_text(), "user edit")

    def test_existing_configuration_is_preserved_before_any_install(self):
        with TemporaryDirectory() as folder:
            project = Path(folder).resolve()
            config = project / ".codex/config.toml"
            config.parent.mkdir()
            config.write_text('model = "my-model"\n')
            with self.assertRaisesRegex(ValueError, "manual merge"):
                install(project, with_popup=True)
            self.assertFalse((project / ".agents").exists())
            self.assertFalse((project / "AGENTS.md").exists())
            self.assertEqual(config.read_text(), 'model = "my-model"\n')
