import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "decisions.py"


class DecisionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="super-skill-decisions-")
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name) / "private"
        self.env = {**os.environ, "SUPER_SKILL_HOME": str(self.home), "PYTHONDONTWRITEBYTECODE": "1"}

    def workspace(self, project, directory=None):
        work = self.home.parent / (directory or project)
        work.mkdir(exist_ok=True)
        (work / ".super-skill.json").write_text(json.dumps({"project": project}), encoding="utf-8")
        return work

    def call(self, *args, ok=True, cwd=None):
        if cwd is None:
            project = args[args.index("--project") + 1] if "--project" in args else "quartz"
            cwd = self.workspace(project)
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            env=self.env, capture_output=True, text=True, cwd=cwd,
        )
        if not ok:
            self.assertNotEqual(result.returncode, 0)
            return result
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def proposal(self, evidence="repeated-correction", project="quartz", *, check=False):
        return self.call(
            "propose", "--key", "format", "--project", project,
            "--evidence", evidence, "--summary", "Preserve the reminder format",
            "--option", "save=Save the format", "--option", "skip=Leave as is",
            *(("--check",) if check else ()),
        )

    def test_proposal_check_leaves_no_state_and_suppresses_duplicates(self):
        self.assertEqual(self.proposal(check=True), {
            "ask": True, "next": "native_choice_tool_only", "without_tool": "end_turn_silently",
        })
        self.assertFalse(self.home.exists())
        item = self.proposal()
        path = self.home / "decisions.json"
        before = path.stat().st_ino, path.read_bytes()
        duplicate = self.proposal(check=True)
        self.assertFalse(duplicate["ask"])
        self.assertEqual(duplicate["id"], item["id"])
        self.assertEqual((path.stat().st_ino, path.read_bytes()), before)

    def test_pending_requires_explicit_choice_and_reuses_id(self):
        first = self.proposal()
        self.assertTrue(first["ask"])
        self.assertFalse(self.proposal("extra-correction")["ask"])
        self.call("decide", first["id"], "accept", "--option", "unknown", ok=False)
        self.assertEqual(self.call("show", first["id"])["status"], "pending")
        self.assertFalse((self.home / "rules.md").exists())

    def test_defer_and_explicit_accept_are_idempotent(self):
        first = self.proposal()
        self.assertEqual(self.call("decide", first["id"], "defer")["status"], "deferred")
        self.assertFalse(self.proposal()["ask"])
        accepted = self.call("decide", first["id"], "accept", "--option", "save")
        self.assertEqual(accepted["selected"], "save")
        self.assertEqual(accepted, self.call("decide", first["id"], "accept", "--option", "save"))
        self.call("decide", first["id"], "decline", ok=False)

    def test_decline_suppresses_same_evidence_in_its_project(self):
        first = self.proposal()
        self.call("decide", first["id"], "decline")
        self.assertFalse(self.proposal()["ask"])
        self.assertTrue(self.proposal(project="willow")["ask"])
        self.assertTrue(self.proposal("different-repeated-step")["ask"])

    def scoped(self, target="docs/lists.md", *extra, ok=True):
        plan = self.home.parent / "plan.json"
        plan.write_text(json.dumps({
            "update": {"action": "update-standard", "task": "business-list", "targets": [target]},
            "keep": {"action": "keep-current"},
        }), encoding="utf-8")
        return self.call(
            "propose", "--key", "listing-guidance", "--project", "quartz",
            "--evidence", "repeated-correction", "--summary", "Align the listing standard",
            "--option", "update=Update the standard", "--option", "keep=Leave as is",
            "--plan", str(plan), *extra, ok=ok,
        )

    def test_recorded_result_is_discoverable_by_project_and_task(self):
        item = self.scoped()
        proposal = item["id"]
        record = ("record", proposal, "--option", "update", "--receipt", "local check")
        lookup = ("available", "--project", "quartz", "--task", "business-list")
        self.call(*record, "--state", "applied", ok=False)
        self.call("decide", proposal, "accept", "--option", "update")
        self.assertEqual(self.call(*lookup), [])
        pending = ("pending", "--project", "quartz", "--include-retryable")
        self.assertEqual([x["id"] for x in self.call(*pending)], [proposal])
        self.assertEqual(self.call("pending", "--include-retryable"), [])
        self.call(*record, "--state", "failed")
        self.assertEqual(self.call(*lookup), [])
        self.assertEqual([x["id"] for x in self.call(*pending)], [proposal])
        applied = self.call(*record, "--state", "applied")
        self.assertEqual(self.call(*pending), [])
        self.assertEqual(applied, self.call(*record, "--state", "applied"))
        self.assertEqual(len(applied["execution_history"]), 2)
        self.assertEqual(self.call(*lookup)[0]["option"]["targets"], ["docs/lists.md"])
        self.assertEqual(self.call("available", "--project", "quartz"), [
            {"action": "update-standard", "task": "business-list"},
        ])
        self.assertEqual(self.call("available", "--project", "willow", "--task", "business-list"), [])
        self.assertEqual(self.call("available", "--project", "quartz", "--task", "business-email"), [])
        self.call(*record, "--state", "withdrawn")
        self.assertEqual(self.call(*lookup), [])
        self.call(*record, "--state", "applied", ok=False)

    def test_combined_lookup_is_scoped_and_does_not_create_state_on_a_miss(self):
        target = self.workspace("quartz")
        self.assertEqual(self.call("lookup", "--task", "business-email", cwd=target), {
            "project": "quartz", "task": "business-email", "rules": [], "available": [],
            "other_tasks": [], "load_id": None,
        })
        self.assertFalse(self.home.exists())

        item = self.scoped()
        standard = target / "docs/lists.md"
        standard.parent.mkdir()
        standard.write_text("Use the approved list standard.\n", encoding="utf-8")
        self.call("decide", item["id"], "accept", "--option", "update")
        self.call("record", item["id"], "--option", "update", "--state", "applied", "--receipt", "local check")
        self.assertEqual(self.call("lookup", "--task", "business-list", cwd=target)["available"][0]["id"], item["id"])
        self.assertEqual(self.call("lookup", "--task", "business-email", cwd=target)["other_tasks"], ["business-list"])
        self.assertEqual(self.call("lookup", "--task", "business-list", "--global-only", cwd=target)["available"], [])
        self.assertEqual(self.call("lookup", "--task", "business-list", cwd=self.workspace("quartz", "other"))["available"], [])

        before = (self.home / "decisions.json").read_bytes()
        standard.unlink()
        missing = self.call("lookup", "--task", "business-list", cwd=target)
        self.assertEqual(missing["available"], [])
        self.assertEqual(missing["unavailable"], [{"id": item["id"], "target": "docs/lists.md", "reason": "missing"}])
        elsewhere = self.home.parent / "external.md"
        elsewhere.write_text("Other project's instructions.\n", encoding="utf-8")
        standard.symlink_to(elsewhere)
        escaped = self.call("lookup", "--task", "business-list", cwd=target)
        self.assertEqual(escaped["available"], [])
        self.assertEqual(escaped["unavailable"][0]["reason"], "outside-project")
        self.assertEqual((self.home / "decisions.json").read_bytes(), before)

    def test_scope_replacement_requires_a_fresh_decision(self):
        old = self.scoped()
        new = self.scoped("docs/other.md", "--replace", old["id"])
        self.assertNotEqual(old["id"], new["id"])
        self.assertEqual(self.call("show", old["id"])["status"], "superseded")
        self.call("decide", old["id"], "accept", "--option", "update", ok=False)
        self.assertEqual(self.call("show", new["id"])["status"], "pending")
        self.scoped("docs/third.md", "--replace", old["id"], ok=False)

    def test_pending_is_scoped_and_referencing_leaves_other_choices_open(self):
        project = self.scoped()
        reference = self.call(
            "propose", "--key", "pdf-pages", "--evidence", "recurring-manual-work",
            "--summary", "Share official page selection instructions",
            "--option", "reference=Official documentation", "--option", "keep=Keep current method",
        )
        self.assertEqual([item["id"] for item in self.call("pending")], [reference["id"]])
        self.assertEqual([item["id"] for item in self.call("pending", "--project", "quartz")], [project["id"]])
        self.call("decide", reference["id"], "accept", "--option", "reference")
        self.assertEqual(self.call("pending"), [])
        self.assertEqual(self.call("show", project["id"])["status"], "pending")

    def test_scoped_plan_rejects_path_outside_project(self):
        plan = self.home.parent / "plan.json"
        for path in ("../outside.md", "/tmp/private.md", "docs/../outside.md"):
            plan.write_text(json.dumps({
                "update": {"action": "update-standard", "targets": [path]},
                "keep": {"action": "keep-current"},
            }), encoding="utf-8")
            self.call(
                "propose", "--key", "listing-guidance", "--project", "quartz",
                "--evidence", "repeated-correction", "--summary", "Update the listing",
                "--option", "update=Update the standard", "--option", "keep=Leave as is",
                "--plan", str(plan), ok=False,
            )
        self.assertEqual(self.call("list"), [])

    def test_context_discovers_project_without_creating_private_state(self):
        base = self.home.parent
        project = base / "work"
        nested = project / "nested"
        nested.mkdir(parents=True)
        (project / ".super-skill.json").write_text('{"project":"river-museum"}', encoding="utf-8")
        args = [sys.executable, str(SCRIPT), "context"]
        found = subprocess.check_output(args, cwd=nested, env=self.env, text=True)
        self.assertEqual(json.loads(found), {"project": "river-museum", "root": str(project.resolve())})
        (nested / ".git").mkdir()
        separate = subprocess.check_output(args, cwd=nested, env=self.env, text=True)
        self.assertEqual(json.loads(separate), {"project": None, "root": None})
        self.assertFalse(self.home.exists())

    def test_revision_replaces_applied_scope_only_after_verified_execution(self):
        old = self.scoped()
        self.call("decide", old["id"], "accept", "--option", "update")
        self.call("record", old["id"], "--option", "update", "--state", "applied", "--receipt", "checked")
        new = self.scoped("docs/new-lists.md", "--revise", old["id"])
        self.call("decide", new["id"], "accept", "--option", "update")
        blocked = self.scoped("docs/other-lists.md", "--revise", old["id"], ok=False)
        self.assertIn("resolve the existing revision proposal first", blocked.stderr)
        self.call("record", new["id"], "--option", "update", "--state", "failed", "--receipt", "failed")
        self.scoped("docs/other-lists.md", "--revise", old["id"], ok=False)
        lookup = ("available", "--project", "quartz", "--task", "business-list")
        self.assertEqual([x["id"] for x in self.call(*lookup)], [old["id"]])
        self.call("record", new["id"], "--option", "update", "--state", "applied", "--receipt", "verified")
        self.assertEqual([x["id"] for x in self.call(*lookup)], [new["id"]])
        self.assertEqual(self.call("show", old["id"])["execution"]["state"], "superseded")
        self.call("record", old["id"], "--option", "update", "--state", "applied", "--receipt", "old", ok=False)

    def test_abandoned_pending_execution_does_not_block_a_later_revision(self):
        prior = self.scoped()
        self.call("decide", prior["id"], "accept", "--option", "update")
        self.call("record", prior["id"], "--option", "update", "--state", "applied", "--receipt", "checked")
        new = self.scoped("docs/new-lists.md", "--revise", prior["id"])
        self.call("decide", new["id"], "accept", "--option", "update")
        self.call("record", new["id"], "--option", "update", "--state", "withdrawn", "--receipt", "user stopped before writing")
        later = self.scoped("docs/other-lists.md", "--revise", prior["id"])
        self.assertTrue(later["ask"])
        self.call("decide", later["id"], "accept", "--option", "keep")
        self.assertTrue(self.scoped("docs/future-lists.md", "--revise", prior["id"])["ask"])

    def test_accepted_targets_reject_wrong_workspace_and_symlink_escape(self):
        first = self.scoped()
        project = self.workspace("quartz")
        duplicate = self.workspace("quartz", "second-quartz")
        config = project / ".super-skill.json"
        self.assertEqual(self.call("pending", "--project", "quartz", cwd=duplicate), [])
        self.call("show", first["id"], cwd=duplicate, ok=False)
        self.call("decide", first["id"], "decline", cwd=duplicate, ok=False)
        self.call("check-targets", first["id"], cwd=project, ok=False)
        self.call("decide", first["id"], "accept", "--option", "update")
        self.call("check-targets", first["id"], cwd=duplicate, ok=False)
        self.assertEqual(self.call("check-targets", first["id"], cwd=project)["targets"], ["docs/lists.md"])
        outside = self.home.parent / "outside"
        outside.mkdir()
        (project / "docs").symlink_to(outside, target_is_directory=True)
        self.call("check-targets", first["id"], cwd=project, ok=False)
        config.write_text('{"project":"willow"}', encoding="utf-8")
        result = self.call("check-targets", first["id"], cwd=project, ok=False)
        self.assertIn("different projects", result.stderr)
        for command in ("available", "pending"):
            result = self.call(command, "--project", "quartz", cwd=project, ok=False)
            self.assertIn("different projects", result.stderr)
        self.call("record", first["id"], "--option", "update", "--state", "applied", "--receipt", "checked")
        self.assertEqual(self.call("available", "--project", "quartz", cwd=duplicate), [])

    def test_legacy_proposals_only_reappear_after_binding_to_a_workspace(self):
        first = self.scoped()
        path = self.home / "decisions.json"
        items = json.loads(path.read_text())
        items[0].pop("workspace")
        path.write_text(json.dumps(items))
        self.assertEqual(self.call("pending", "--project", "quartz"), [])
        self.call("decide", first["id"], "decline", ok=False)
        self.call("bind-project", first["id"])
        self.assertEqual(self.call("pending", "--project", "quartz")[0]["id"], first["id"])
        duplicate = self.workspace("quartz", "duplicate")
        self.assertEqual(self.call("pending", "--project", "quartz", cwd=duplicate), [])


if __name__ == "__main__":
    unittest.main()
