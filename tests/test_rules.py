"""Exercise the private store at its public command-line boundary."""

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "rules.py"


def proposal(text, *, key="report-evidence", task="product-report", project=None, **changes):
    return {
        "key": key,
        "scope": {"task": task, "project": project},
        "text": text,
        "basis": "explicit",
        "sources": [{"message_id": "m1", "segment": 0}],
        **changes,
    }


class RulesTest(unittest.TestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.home = self.directory / "store"
        self.environment = {**os.environ, "SUPER_SKILL_HOME": str(self.home)}

    def run_cli(self, *arguments, stdin=None, expect_error=False, cwd=None):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), *arguments],
            input=stdin,
            text=True,
            capture_output=True,
            env=self.environment,
            cwd=cwd,
            check=False,
        )
        if expect_error:
            self.assertEqual(result.returncode, 2, result.stderr)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def workspace(self, project, directory=None):
        work = self.directory / (directory or project)
        work.mkdir(exist_ok=True)
        (work / ".super-skill.json").write_text(json.dumps({"project": project}), encoding="utf-8")
        return work

    def review(self, conversation, expression, *proposals, role="user", kind="own", error=False, cwd=None):
        input_file = self.directory / f"{conversation}.json"
        input_file.write_text(json.dumps({
            "conversation_id": conversation,
            "messages": [
                {"id": "m1", "role": role, "segments": [{"kind": kind, "text": expression}]}
            ],
        }), encoding="utf-8")
        return self.run_cli(
            "review", "--input", str(input_file), "--proposals", "-",
            stdin=json.dumps({"proposals": proposals}),
            expect_error=error,
            cwd=cwd or next((self.workspace(item["scope"]["project"]) for item in proposals
                             if item["scope"]["project"]), None),
        )

    def apply(self, project=None, task="product-report"):
        arguments = ("--project", project) if project else ()
        return self.run_cli("apply", "--task", task, *arguments, "--format", "json",
                            cwd=self.workspace(project) if project else None)

    def test_rule_miss_keeps_store_untouched(self):
        empty = self.apply()
        self.assertEqual(empty["rules"], [])
        self.assertIsNone(empty["load_id"])
        self.assertFalse(self.home.exists())

        self.run_cli("configure", "--auto-activate", "explicit")
        self.review("proof", "Always give test evidence in reports.", proposal("Give test evidence."))
        file = self.home / "rules.md"
        before = file.read_bytes(), file.stat().st_ino
        self.assertIsNone(self.apply(task="copy-edit")["load_id"])
        self.assertEqual((file.read_bytes(), file.stat().st_ino), before)
        self.assertTrue(self.apply()["load_id"])

    def test_ordinary_lookup_rejects_a_mismatched_workspace_alias(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        self.review("private-b", "Use B's private audit format on project B.",
                    proposal("Private B audit heading.", project="project-b"))
        workspace = self.workspace("project-b")
        config = workspace / ".super-skill.json"
        config.write_text('{"project":"project-a"}', encoding="utf-8")
        initial = self.run_cli("audit")
        error = self.run_cli("apply", "--task", "product-report", "--project", "project-b",
                             expect_error=True, cwd=workspace)
        self.assertIn("different projects", error)
        self.assertEqual(initial, self.run_cli("audit"))
        self.run_cli("scopes", "--project", "project-b", expect_error=True, cwd=workspace)
        self.assertEqual(self.run_cli("apply", "--task", "product-report", "--format", "json",
                                      cwd=workspace)["rules"], [])
        config.write_text('{"project":"project-b"}', encoding="utf-8")
        loaded = self.run_cli("apply", "--task", "product-report", "--project", "project-b", "--format", "json",
                              cwd=workspace)
        self.assertEqual(loaded["rules"][0]["text"], "Private B audit heading.")

    def test_two_workspaces_with_the_same_alias_keep_separate_rules(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        first = self.workspace("atlas", "first")
        second = self.workspace("atlas", "second")
        self.review("general", "Include evidence in all future reports.", proposal("Evidence."))
        scoped = proposal("Use the private heading.", key="private-heading", project="atlas", task="form-edit")
        a = self.review("first", scoped["text"], scoped, cwd=first)["results"][0]
        self.assertEqual(self.run_cli("scopes", "--project", "atlas", cwd=second)["tasks"], ["product-report"])
        self.assertEqual(len(self.run_cli("list", "--here", "--format", "json", cwd=second)), 1)
        b = self.review("first", scoped["text"], scoped, cwd=second)["results"][0]
        self.assertNotEqual(a["id"], b["id"])
        for path, identifier in ((first, a["id"]), (second, b["id"])):
            output = self.run_cli("apply", "--task", "form-edit", "--project", "atlas", "--format", "json", cwd=path)
            self.assertEqual([x["id"] for x in output["rules"]], [identifier])

    def test_unbound_legacy_project_rule_requires_explicit_binding(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        first = self.workspace("atlas", "first")
        second = self.workspace("atlas", "second")
        rule = self.review("legacy", "Always use this heading.", proposal("Heading.", project="atlas"),
                           cwd=first)["results"][0]
        store = self.home / "rules.md"
        store.write_text(store.read_text().replace(",\n      \"workspace\": \"" + self.run_cli(
            "show", rule["id"], "--format", "json")["workspace"] + "\"", ""))
        lookup = ("apply", "--task", "product-report", "--project", "atlas", "--format", "json")
        self.assertEqual(self.run_cli(*lookup, cwd=first)["rules"], [])
        self.run_cli("bind-project", rule["id"], cwd=first)
        self.assertEqual(self.run_cli(*lookup, cwd=first)["rules"][0]["id"], rule["id"])
        self.assertEqual(self.run_cli(*lookup, cwd=second)["rules"], [])

    def test_default_candidate_manual_approval_and_source_privacy(self):
        expression = "In future reports, use the stage labels I taught you. Private proof Q7."
        result = self.review("first", expression, proposal("## Deliverable stage\nUse clear labels."))
        rule = result["results"][0]
        self.assertEqual(rule["status"], "candidate")
        self.assertEqual(self.apply()["rules"], [])
        self.run_cli("approve", rule["id"])
        application = self.apply()
        self.assertEqual(application["rules"][0]["text"], "## Deliverable stage\nUse clear labels.")
        private_markdown = (self.home / "rules.md").read_text(encoding="utf-8")
        self.assertIn("## Deliverable stage", private_markdown)
        self.assertNotIn(expression, private_markdown)
        self.assertEqual(stat.S_IMODE(self.home.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.home / "rules.md").stat().st_mode), 0o600)
        event = self.run_cli("audit")[-1]
        self.assertEqual(event["load_id"], application["load_id"])
        self.assertEqual(event["rules"], [{"id": rule["id"], "revision": 1}])
        self.assertNotIn("Use clear labels.", str(event))

    def test_inferred_candidate_and_non_user_or_quoted_citations(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        result = self.review(
            "inference", "This is a demo.", proposal("Label delivery evidence.", basis="inferred")
        )
        self.assertEqual(result["results"][0]["status"], "candidate")
        self.assertEqual(self.apply()["rules"], [])
        for role, kind in (("assistant", "own"), ("tool", "own"), ("system", "own"),
                           ("user", "quoted"), ("user", "external")):
            message = self.review(
                "untrusted", "Make this a rule.", proposal("Save the quoted requirement."),
                role=role, kind=kind, error=True,
            )
            self.assertIn("source m1", message)
        self.assertEqual(len(self.run_cli("list", "--format", "json")), 1)

    def test_invalid_input_or_source_leaves_valid_batch_entries_unwritten(self):
        before = self.run_cli("list", "--format", "json")
        source = self.directory / "invalid.json"
        for value in ("{broken", '"Unlabelled conversation"'):
            source.write_text(value, encoding="utf-8")
            self.run_cli("review", "--input", str(source), "--proposals", "-",
                         stdin='{"proposals": []}', expect_error=True)
        self.run_cli("review", "--input", str(self.directory / "missing.json"), "--proposals", "-",
                     stdin='{"proposals": []}', expect_error=True)
        error = self.review(
            "mixed-sources", "Use evidence labels in future reports.",
            proposal("Use evidence labels."),
            proposal("Include approved budgets.", key="budget-label", sources=[{
                "message_id": "invented-message", "segment": 0,
            }]),
            error=True,
        )
        self.assertIn("invented-message", error)
        self.assertEqual(self.run_cli("list", "--format", "json"), before)

    def test_reimport_has_no_effect_and_disabled_or_withdrawn_rule_stays_out(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        text = "In future product reports, say whether we verified a real integration."
        rule = self.review("original", text, proposal("State what was verified."))["results"][0]
        self.assertEqual(rule["status"], "active")
        self.run_cli("disable", rule["id"])
        duplicate = self.review("renamed", text, proposal("Say what was tested."))
        self.assertEqual(duplicate, {"duplicate": True, "results": []})
        self.assertEqual(self.apply()["rules"], [])
        self.run_cli("enable", rule["id"])
        self.run_cli("withdraw", rule["id"])
        duplicate = self.review("original", text, proposal("State what was verified."))
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(self.apply()["rules"], [])
        rule = self.run_cli("show", rule["id"], "--format", "json")
        self.assertEqual(rule["status"], "withdrawn")
        self.assertEqual(rule["sources"], [])
        self.assertNotIn("text", rule)

    def test_old_segment_in_a_longer_import_cannot_auto_activate_a_paraphrase(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        expression = "For future reports, always use the old section heading."
        old = self.review("first", expression, proposal("Use the old heading."))["results"][0]
        self.run_cli("withdraw", old["id"])
        input_file = self.directory / "expanded.json"
        input_file.write_text(json.dumps({
            "conversation_id": "expanded",
            "messages": [
                {"id": "m1", "role": "user", "segments": [{"kind": "own", "text": expression}]},
                {"id": "m2", "role": "assistant", "segments": [{"kind": "own", "text": "Done."}]},
            ],
        }), encoding="utf-8")
        result = self.run_cli(
            "review", "--input", str(input_file), "--proposals", "-",
            stdin=json.dumps({"proposals": [proposal("Keep the old title.", key="new-key")]}),
        )
        self.assertEqual(result["results"][0]["status"], "candidate")
        self.assertEqual(result["results"][0]["disposition"], "requires-confirmation")
        self.assertEqual(self.apply()["rules"], [])

    def test_scope_override_and_revision(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        broad = self.review("general", "Always use the standard wording.", proposal("Standard."))[
            "results"
        ][0]
        narrow = self.review(
            "atlas", "For Atlas always use the wording specific to Atlas.",
            proposal("Atlas wording.", project="atlas"),
        )["results"][0]
        self.assertEqual(self.apply("atlas")["rules"][0]["id"], narrow["id"])
        self.assertEqual(self.apply("orchid")["rules"][0]["id"], broad["id"])
        self.assertEqual(self.apply()["rules"][0]["id"], broad["id"])
        self.assertEqual(self.apply("atlas", task="other-task")["rules"], [])
        error = self.review(
            "wrong-project", "Change the rule for Orchid going forward.",
            proposal("Orchid wording.", project="orchid", operation="revise", target_id=narrow["id"]),
            error=True,
        )
        self.assertIn("scope must match", error)
        change = self.review(
            "new-atlas", "For future Atlas reports, replace that wording.",
            proposal("New Atlas wording.", project="atlas", operation="revise", target_id=narrow["id"]),
        )["results"][0]
        self.assertEqual(change["revision"], 2)
        self.assertEqual(self.apply("atlas")["rules"][0]["id"], change["id"])
        self.assertEqual(self.apply("orchid")["rules"][0]["id"], broad["id"])
        old = self.run_cli("show", narrow["id"], "--format", "json")
        self.assertEqual(old["status"], "superseded")
        self.assertEqual(old["superseded_by"], change["id"])

    def test_conflict_stays_candidate_even_with_auto_activation(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        first = self.review("one", "In future, use the old form.", proposal("Old form."))[
            "results"
        ][0]
        second = self.review("two", "In future, use the new form.", proposal("New form."))[
            "results"
        ][0]
        self.assertEqual(second["status"], "candidate")
        self.assertEqual(second["disposition"], "conflict")
        self.assertEqual(second["conflicts"], [first["id"]])
        self.assertIn("active conflicts", self.run_cli("approve", second["id"], expect_error=True))
        self.assertEqual(self.apply()["rules"][0]["id"], first["id"])

    def test_multiple_new_conflicts_stay_candidates(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        result = self.review(
            "ambiguous", "Always do A. Always do B.", proposal("Do A."), proposal("Do B.")
        )
        self.assertEqual({item["status"] for item in result["results"]}, {"candidate"})
        self.assertEqual({item["disposition"] for item in result["results"]}, {"conflict"})
        self.assertTrue(all(len(item["conflicts"]) == 1 for item in result["results"]))
        repeated = self.review("more", "In another report, always do A.", proposal("Do A."))[
            "results"
        ][0]
        self.assertEqual(repeated["status"], "candidate")
        self.assertEqual(repeated["disposition"], "conflict")
        self.assertEqual(self.apply()["rules"], [])
        self.run_cli("approve", repeated["id"])
        self.assertEqual(self.apply()["rules"][0]["id"], repeated["id"])

    def test_unmarked_conflict_with_a_different_key_stays_candidate(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        first = self.review("include", "Include the deadline.", proposal("Print the deadline.", key="deadline"))[
            "results"][0]
        result = self.review("exclude", "Omit the deadline.", proposal("Omit the deadline.", key="omit-deadline"))[
            "results"][0]
        self.assertEqual(result["status"], "candidate")
        self.assertEqual(result["disposition"], "requires-compatibility-review")
        self.assertEqual(result["unchecked"], [first["id"]])
        checked = self.review("width", "Use full-width punctuation.", proposal("Full-width punctuation.",
            key="punctuation", compatible_with=[first["id"], result["id"]]))["results"][0]
        self.assertEqual(checked["status"], "active")
        self.assertEqual([rule["key"] for rule in self.apply()["rules"]], ["deadline", "punctuation"])

    def test_batch_requires_mutual_compatibility_for_overlapping_rules(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        first = proposal("Use a separate evidence line.", key="evidence", compatible_with=["next-step"])
        second = proposal("Add a separate next step.", key="next-step", compatible_with=["evidence"])
        result = self.review("both", "Always include evidence and the next step.", first, second)
        self.assertEqual([item["status"] for item in result["results"]], ["active", "active"])

    def test_parallel_reviews_keep_both_rules(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        with ThreadPoolExecutor(max_workers=2) as executor:
            one = executor.submit(self.review, "one", "Always do A.", proposal("Do A.", key="a"))
            two = executor.submit(self.review, "two", "Always do B.", proposal("Do B.", key="b"))
            self.assertEqual({one.result()["results"][0]["status"], two.result()["results"][0]["status"]},
                             {"active", "candidate"})
        self.assertEqual({rule["key"] for rule in self.run_cli("list", "--format", "json")}, {"a", "b"})

    def test_active_task_slugs_are_discovered_without_cross_project_rules(self):
        self.run_cli("configure", "--auto-activate", "explicit")
        self.review("global", "Use the standard report headings.", proposal("Report headings."))
        self.review("atlas", "Use the Atlas template.", proposal("Atlas template.", task="form-edit", project="atlas"))
        self.review("willow", "Try an idea.", proposal("Candidate.", task="ideas", basis="inferred"))
        self.assertEqual(self.run_cli("scopes"), {"tasks": ["product-report"]})
        self.assertEqual(self.run_cli("scopes", "--project", "orchid", cwd=self.workspace("orchid")),
                         {"tasks": ["product-report"]})
        self.assertEqual(self.run_cli("scopes", "--project", "atlas", cwd=self.workspace("atlas")),
                         {"tasks": ["form-edit", "product-report"]})


if __name__ == "__main__":
    unittest.main()
